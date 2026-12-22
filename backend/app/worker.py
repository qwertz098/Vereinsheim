"""Background work: long tasks (sending a message to many) run in one worker thread of the server process, so a click
is answered at once and the page shows the progress (conventions, section 6). SQLite and one process need no broker:
the job table holds status and progress, the web app polls `job_get`.

- A handler is registered per kind (`handler`). It is a generator: before each unit of work (one recipient) it
  yields a `Step` naming its lane (what is throttled together, e.g. "email") and the pause that lane needs after it.
  The worker resumes the handler when the lane is free, so several jobs take turns (round robin) and share the
  throttle of a lane, and there is no pause after the last unit. A handler opens its own short database sessions and
  never holds the write lock while it waits for the network; it reads the cancel flag in its own transaction.
- On start of the server, jobs that were queued or running when it stopped are marked `interrupted` (`recover`);
  whatever they did not finish can be continued by hand (for messages: "Continue").
- At start, when the worker becomes idle and at least every hour, it runs the housekeeping registered with
  `housekeeping` (retention of message texts).
- `shutdown` (the server's lifespan end) stops the handlers at their next step and waits for the thread.
"""

import json
import logging
import queue
import threading
import time
from collections import deque
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel
from sqlalchemy import event, update
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from . import db, demoguard
from .commands import Context, NotFound, address_form, command
from .i18n import ADDRESS, MESSAGES
from .i18n import message as text_of
from .models import Job, utcnow
from .schemas import ById, Out

log = logging.getLogger("vereinsheim")

ACTIVE = ("queued", "running")
HOUSEKEEPING_EVERY = 3600.0
THROTTLE_SCALE = 1.0  # tests set 0: no throttling pauses


class JobFailed(Exception):
    """Raised by a handler that cannot go on (wrong password, no connection). `code` and `args` are an i18n message
    (`i18n.MESSAGES`); the job stores them and answers them in the reader's language."""

    def __init__(self, code: str, *args: Any):
        super().__init__(code, *args)
        self.code = code
        self.args_ = [a if not isinstance(a, str) else a[:300] for a in args]


@dataclass(frozen=True)
class Step:
    lane: str  # units of the same lane are throttled together across jobs ("email", "whatsapp")
    interval: float  # seconds the lane waits after this unit before its next one may start


@dataclass
class Run:
    job_id: int
    target_id: int | None

    @staticmethod
    def stopping() -> bool:
        """True once the server is stopping."""
        return _stop.is_set()


Handler = Callable[[Run], Iterator[Step]]
_HANDLERS: dict[str, Handler] = {}
_HOUSEKEEPING: list[Callable[[], None]] = []
_HOUSEKEEP, _STOP = -1, -2  # queue items besides job ids
_queue: queue.Queue[int] = queue.Queue()
_stop = threading.Event()
_idle = threading.Event()
_lock = threading.Lock()
_thread: threading.Thread | None = None


def handler(kind: str) -> Callable[[Handler], Handler]:
    def deco(fn: Handler) -> Handler:
        _HANDLERS[kind] = fn
        return fn

    return deco


def housekeeping(fn: Callable[[], None]) -> Callable[[], None]:
    _HOUSEKEEPING.append(fn)
    return fn


def write(fn: Callable[[Session], Any], attempts: int = 5) -> Any:
    """Run `fn` in a write transaction of its own; on "database is locked" (a long writer beyond busy_timeout) try
    again a few times, so a status written after a send is not lost."""
    for attempt in range(1, attempts + 1):
        try:
            with db.session(write=True) as s:
                return fn(s)
        except OperationalError as exc:
            if "locked" not in str(exc).lower() or attempt == attempts:
                raise
            time.sleep(0.5 * attempt)
    return None


def create(ctx: Context, kind: str, target_id: int | None, total: int) -> Job:
    """A queued job in the caller's transaction; it is started after the commit (the worker must see the rows)."""
    if demoguard.building():  # its id would point into the live database, not into the demo club built aside
        raise RuntimeError("no background jobs while the demo club is built")
    job = Job(kind=kind, target_id=target_id, total=total, actor=ctx.actor)
    ctx.session.add(job)
    ctx.session.flush()
    job_id = job.id

    @event.listens_for(ctx.session, "after_commit", once=True)
    def _go(_session) -> None:
        _put(job_id)

    return job


def start() -> None:
    """Start the worker thread (if it does not run) and let it do its housekeeping once."""
    _put(_HOUSEKEEP)


def housekeep_if_running() -> None:
    """Do the housekeeping now where this process has a worker (not on the command line, nor on a computer that only
    reads)."""
    with _lock:  # one look: a worker that is stopping, or has just stopped, is not started again
        if _thread is not None and _thread.is_alive() and not _stop.is_set():
            _idle.clear()
            _queue.put(_HOUSEKEEP)


def pause(seconds: float) -> bool:
    """For long housekeeping: let others have their turn; True once the server is stopping."""
    return _stop.wait(seconds)


def housekeep_after_commit(s: Session) -> None:
    """Do the housekeeping now, not within the hour: a setting it follows has changed."""

    @event.listens_for(s, "after_commit", once=True)
    def _go(_session) -> None:
        _put(_HOUSEKEEP)


def _put(item: int) -> None:
    global _thread
    with _lock:
        _idle.clear()
        if _thread is None or not _thread.is_alive():
            _stop.clear()
            _thread = threading.Thread(target=_work, name="vh-worker", daemon=True)
            _thread.start()
        _queue.put(item)


def running() -> bool:
    """Whether the worker thread runs in this process."""
    with _lock:
        return _thread is not None and _thread.is_alive()


def wait(timeout: float = 10.0) -> bool:
    """Wait until every queued job is done and the worker is idle (tests); True if it is in time."""
    with _lock:
        if _thread is None or not _thread.is_alive():
            return _queue.empty()
    return _idle.wait(timeout)


def shutdown(timeout: float = 30.0) -> None:
    """Stop the handlers at their next step (their jobs are marked interrupted) and wait for the thread."""
    global _thread
    with _lock:
        thread = _thread
        if thread is None or not thread.is_alive():
            return
        _stop.set()
        _queue.put(_STOP)
    thread.join(timeout)
    with _lock:
        if not thread.is_alive():
            _thread = None
            _stop.clear()
            # The loop may have ended at the stop flag without reading its marker; left in the queue, it would end
            # the next start of the worker at once, with everything queued after it undone.
            kept = []
            while True:
                try:
                    item = _queue.get_nowait()
                except queue.Empty:
                    break
                if item not in (_STOP, _HOUSEKEEP):  # the next start does its housekeeping anyway
                    kept.append(item)
            for item in kept:
                _queue.put(item)


def recover() -> int:
    """Mark jobs that were queued or running when the server stopped as interrupted; returns how many."""
    with db.session(write=True) as s:
        result = s.execute(update(Job).where(Job.status.in_(ACTIVE))
                           .values(status="interrupted", finished_at=utcnow()))
        # cancelled, but the server stopped before the job saw it
        s.execute(update(Job).where(Job.finished_at.is_(None)).values(finished_at=utcnow()))
        return int(getattr(result, "rowcount", 0) or 0)


# --- the thread ------------------------------------------------------------------------------------------------------

@dataclass
class _Active:
    job_id: int
    gen: Iterator[Step]
    want: Step


def _work() -> None:
    active: deque[_Active] = deque()
    free_at: dict[str, float] = {}  # when each lane may take its next unit
    last_housekeeping = float("-inf")
    while not _stop.is_set():
        now = time.monotonic()
        if not active and now - last_housekeeping >= HOUSEKEEPING_EVERY:
            _housekeeping()
            last_housekeeping = time.monotonic()
            continue
        ready = next((a for a in active if free_at.get(a.want.lane, 0.0) <= now), None)
        if ready is not None:
            timeout = 0.0
        elif active:
            timeout = min(free_at.get(a.want.lane, 0.0) for a in active) - now
        else:
            timeout = last_housekeeping + HOUSEKEEPING_EVERY - now
            with _lock:
                if _queue.empty():
                    _idle.set()
        try:
            item = _queue.get(timeout=max(timeout, 0.0)) if timeout > 0 else _queue.get_nowait()
        except queue.Empty:
            item = None
        if item is not None:
            if item == _STOP:
                break
            if item == _HOUSEKEEP:
                _housekeeping()
                last_housekeeping = time.monotonic()
            else:
                started = _begin(item)
                if started is not None:
                    active.append(started)
            continue
        if ready is None:
            continue
        # round robin: the job that just had its turn goes to the back
        active.remove(ready)
        free_at[ready.want.lane] = time.monotonic() + max(ready.want.interval, 0.0) * THROTTLE_SCALE
        if _advance(ready):
            active.append(ready)
        elif not active and _queue.empty():
            _housekeeping()
            last_housekeeping = time.monotonic()
    for a in active:  # stopping: end the handlers where they wait; the jobs count as interrupted
        _close(a.gen)
        _finish(a.job_id, "interrupted")
    with _lock:
        _idle.set()


def _close(gen: Iterator[Step]) -> None:
    try:
        gen.close()  # type: ignore[attr-defined]
    except Exception:
        log.exception("closing a background job failed")


def _housekeeping() -> None:
    for fn in _HOUSEKEEPING:
        try:
            fn()
        except Exception:
            log.exception("housekeeping %s failed", fn.__name__)


def _begin(job_id: int) -> _Active | None:
    def mark(s: Session) -> str | None:
        job = s.get(Job, job_id)
        if job is None or job.status != "queued":
            if job is not None and job.finished_at is None:
                job.finished_at = utcnow()  # cancelled before it started
            return None
        job.status, job.started_at = "running", utcnow()
        return job.kind

    try:
        kind = write(mark)
        if kind is None:
            return None
        with db.session() as s:
            target_id = s.get(Job, job_id).target_id  # type: ignore[union-attr]
            # texts the job makes (e-mails, PDFs) address members in the club's form; one setting for every job, so
            # the worker thread keeps it until the next job begins
            ADDRESS.set(address_form(s))
        fn = _HANDLERS.get(kind)
        if fn is None:
            raise RuntimeError(f"no handler for job kind {kind}")
        active = _Active(job_id, fn(Run(job_id, target_id)), Step("", 0.0))
    except Exception:
        log.exception("starting background job %s failed", job_id)
        _finish(job_id, "failed", ["internal"])
        return None
    return active if _advance(active) else None


def _advance(a: _Active) -> bool:
    """Let the handler do its next unit; False once it has ended (the job is finished then)."""
    try:
        a.want = next(a.gen)
        return True
    except StopIteration:
        _finish(a.job_id, "interrupted" if _stop.is_set() else "done")
    except JobFailed as exc:
        _finish(a.job_id, "failed", [exc.code, *exc.args_])
    except Exception:
        log.exception("background job %s failed", a.job_id)
        _finish(a.job_id, "failed", ["internal"])
    return False


def _finish(job_id: int, status: str, error: list[Any] | None = None) -> None:
    def save(s: Session) -> None:
        job = s.get(Job, job_id)
        if job is not None:
            if job.status == "running":  # cancelled stays cancelled
                job.status = status
            job.error = json.dumps(error, ensure_ascii=False) if error else ""
            job.finished_at = utcnow()

    try:
        write(save)
    except Exception:
        log.exception("could not record the end of background job %s", job_id)


# --- command ---------------------------------------------------------------------------------------------------------

class JobOut(Out):
    id: int
    kind: str
    target_id: int | None
    status: str
    total: int
    done: int
    failed: int
    error: str  # why the whole job failed, in the reader's language ("" if it did not)
    error_code: str
    created_at: str
    started_at: str | None
    finished_at: str | None
    elsewhere: bool  # cut off on another computer (app/shared): it may have got further than is known here


def error_of(job: Job, lang: str) -> tuple[str, str]:
    """(code, text) of a job's stored error."""
    if not job.error:
        return "", ""
    try:
        code, *args = json.loads(job.error)
    except (ValueError, TypeError):
        return "internal", text_of("internal", lang)
    shown = [text_of(a, lang) if isinstance(a, str) and a in MESSAGES else a for a in args]
    return str(code), text_of(str(code), lang, *shown)


def job_out(job: Job, lang: str = "en") -> JobOut:
    from .shared import core as shared

    code, text = error_of(job, lang)
    return JobOut(id=job.id, kind=job.kind, target_id=job.target_id, status=job.status, total=job.total,
                  done=job.done, failed=job.failed, error=text, error_code=code, created_at=job.created_at,
                  started_at=job.started_at, finished_at=job.finished_at,
                  elsewhere=job.id in shared.kept.elsewhere)


# The module a job kind belongs to: reading a job needs that module switched on.
MODULE_OF: dict[str, str] = {"message": "messages"}


@command("job_get", "Status and progress of a background job (poll it while it runs).", input=ById, output=JobOut,
         method="GET", path="/jobs/{id}", tag="jobs")
def job_get(ctx: Context, p: ById) -> BaseModel:
    from . import modules

    job = ctx.session.get(Job, p.id)
    if job is None:
        raise NotFound()
    if job.kind in MODULE_OF:
        modules.require(ctx, MODULE_OF[job.kind])
    return job_out(job, ctx.lang)
