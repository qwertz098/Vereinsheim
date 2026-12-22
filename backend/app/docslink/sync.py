"""Keeps the copies in Docs in step with the club's documents, in a thread of its own: once a minute, and at once when
the board changed something. Everything is found by comparing tables (`kinds.py` with `docs_copy`), so no module has to
tell when it stores or deletes a document, a restart loses nothing, and a kind switched on takes in what is there.

The order "first the file into Docs, then the confirmation" (`bind`) is Docs' rule: what is not confirmed within a day
it clears away by itself. No database lock is held while Docs is asked."""

import contextlib
import threading
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from .. import crypto, db, demoguard, filestore, modules, worker
from ..dates import today
from ..models import Setting, StoredFile, utcnow
from . import core
from .client import UPLOAD_TIMEOUT, Client, DocsError, Refused
from .kinds import KINDS
from .models import DocsCopy

EVERY = 60.0  # seconds
LONGEST_PAUSE = timedelta(minutes=30)  # between tries while Docs does not answer
LONGEST_WAIT = timedelta(days=1)  # between tries for one document
MAX_REASON = 300
REMOVE_EVERY = 25  # documents sent before looking again at what must go
DAILY_TRIES = 10  # a refused document is sent again with the daily comparison, this often

_stop = threading.Event()
_wake = threading.Event()  # ends the thread's pause
_changed = threading.Event()  # the board changed something: a run under way ends, the next one begins with it
_running = threading.Lock()  # one run at a time (the thread, and the command line or tests)
_thread: threading.Thread | None = None


# --- the thread ------------------------------------------------------------------------------------------------------

def start() -> None:
    global _thread
    if _thread is not None and _thread.is_alive():
        return
    _stop.clear()
    _thread = threading.Thread(target=_loop, name="vh-docs", daemon=True)
    _thread.start()


def shutdown(timeout: float = 20.0) -> None:
    _stop.set()
    _wake.set()
    if _thread is not None:
        _thread.join(timeout)


def wake() -> None:
    """Look now instead of within a minute (does nothing where the thread does not run)."""
    _changed.set()
    _wake.set()


def _loop() -> None:
    while not _stop.is_set():
        try:
            run()
        except Exception:  # the database itself fails: run() could not even note it
            core.log.exception("the run of the link to Docs failed")
        _wake.wait(EVERY)
        _wake.clear()


@contextlib.contextmanager
def held(timeout: float = UPLOAD_TIMEOUT + 30) -> Iterator[None]:
    """No run meanwhile (a restore swaps the database): the one under way ends after its document."""
    _changed.set()
    got = _running.acquire(timeout=timeout)
    try:
        yield
    finally:
        if got:
            _running.release()


# --- one run ---------------------------------------------------------------------------------------------------------

def _now() -> datetime:
    return datetime.now(UTC).replace(microsecond=0)


def run() -> None:
    """Remove what must go, send what is new. Does nothing without a link, while it is paused, or shortly after Docs did
    not answer."""
    if demoguard.active() or not _running.acquire(blocking=False):
        return
    try:
        _changed.clear()
        with db.session() as s:
            cfg, state = core.load(s), core.load_state(s)
        if not cfg.url or cfg.paused or state.next_try_at > _now().isoformat():
            return
        try:
            docs = core.client(cfg)
            _remove(docs, cfg)
            if cfg.leaving:
                with contextlib.suppress(Refused):  # whoever connects next starts with no group reading
                    docs.let_groups_read(False)
                worker.write(_forget_if_done)
                return
            day = today().isoformat()
            if state.checked_on != day:
                compare(docs)
                _refresh_titles(docs, cfg)
                worker.write(_refused_again)
                _note_state(checked_on=day)
            _find_new()
            _send(docs, cfg)
        except (DocsError, Refused) as exc:
            _note_failure(exc)
            return
        except Exception as exc:
            core.log.exception("the run of the link to Docs failed")
            _note_failure(DocsError("docs_internal", type(exc).__name__))
            return
        _note_state(last_ok_at=utcnow(), error="", detail="", failures=0, next_try_at="")
    finally:
        _running.release()


def _note_state(**changes: object) -> None:
    def note(s: Session) -> None:
        if core.load(s).url:  # not after the link was forgotten meanwhile
            core.store_state(s, core.load_state(s).model_copy(update=changes))

    worker.write(note)


def _note_failure(exc: DocsError | Refused) -> None:
    if isinstance(exc, DocsError):
        code, detail = exc.code, exc.detail
    elif exc.status == 403:
        code, detail = "docs_wrong_app", ""
    else:
        code, detail = "docs_refused", exc.reason or f"HTTP {exc.status}"
    core.log.warning("Docs: %s %s", code, detail)

    def note(s: Session) -> None:
        if not core.load(s).url:
            return
        state = core.load_state(s)
        failures = state.failures + 1
        pause = min(timedelta(minutes=2 ** min(failures - 1, 10)), LONGEST_PAUSE)
        core.store_state(s, state.model_copy(update={"error": code, "detail": detail, "failures": failures,
                                                     "next_try_at": (_now() + pause).isoformat()}))

    worker.write(note)


# --- what must go ----------------------------------------------------------------------------------------------------

def unwanted(s: Session, cfg: core.DocsConfig) -> list[int]:
    """Copies whose document is gone, is no longer referenced as such, or whose kind is switched off."""
    if cfg.leaving:
        return list(s.scalars(select(DocsCopy.id)))
    out: list[int] = []
    for key in s.scalars(select(DocsCopy.kind).distinct()).all():
        q = select(DocsCopy.id).where(DocsCopy.kind == key)
        if key in KINDS and cfg.on(key):
            q = q.where(DocsCopy.file_id.not_in(KINDS[key].files()))
        out += s.scalars(q)
    return out


def _remove(docs: Client, cfg: core.DocsConfig) -> None:
    with db.session() as s:
        ids = unwanted(s, cfg)
    for copy_id in ids:
        if _stop.is_set() or _changed.is_set():
            return
        with db.session() as s:
            row = s.get(DocsCopy, copy_id)
            if row is None:
                continue
            document_id, ref, tried = row.document_id, row.ref, row.attempts > 0
        if document_id:
            docs.delete(document_id)
        elif tried:  # perhaps Docs took it and only its answer got lost
            for found in list(docs.documents(ref)):
                docs.delete(found.id)
        _drop(copy_id)


def _drop(copy_id: int) -> None:
    worker.write(lambda s: s.execute(delete(DocsCopy).where(DocsCopy.id == copy_id)))


def _forget_if_done(s: Session) -> None:
    """The end of disconnecting: no copy left, so the link goes too."""
    if core.load(s).leaving and not s.scalar(select(func.count()).select_from(DocsCopy)):
        forget(s)


def forget(s: Session) -> None:
    s.execute(delete(DocsCopy))
    s.execute(delete(Setting).where(Setting.key.in_((core.KEY, core.STATE_KEY))))


# --- comparing both sides --------------------------------------------------------------------------------------------

def unknown(docs: Client) -> list[str]:
    """Documents of ours in Docs that this database does not know (ids)."""
    with db.session() as s:
        known = set(s.scalars(select(DocsCopy.ref)))
    return [d.id for d in docs.documents() if d.ref not in known]


def compare(docs: Client) -> None:
    """Both sides may have gone back to a backup: what Docs lost is sent again, what we no longer know leaves Docs."""
    with db.session() as s:
        refs = {ref: (copy_id, state) for copy_id, ref, state in
                s.execute(select(DocsCopy.id, DocsCopy.ref, DocsCopy.state))}
        before = {copy_id: (state, document_id) for copy_id, state, document_id in
                  s.execute(select(DocsCopy.id, DocsCopy.state, DocsCopy.document_id))}
    remote = list(docs.documents())
    there = {d.ref: d for d in remote if d.ref in refs}
    for d in remote:
        if d.ref not in refs:
            docs.delete(d.id)
    lost = [copy_id for ref, (copy_id, state) in refs.items() if state in ("sent", "stored") and ref not in there]
    found = {}  # what differs only: usually nothing
    for ref, d in there.items():
        now = ("stored" if d.bound else "sent", d.id)
        if before.get(refs[ref][0]) != now:
            found[refs[ref][0]] = now

    def save(s: Session) -> None:
        for copy_id in lost:
            s.execute(update(DocsCopy).where(DocsCopy.id == copy_id)
                      .values(state="waiting", document_id="", attempts=0, next_try_at=""))
        for copy_id, (state, document_id) in found.items():
            s.execute(update(DocsCopy).where(DocsCopy.id == copy_id).values(state=state, document_id=document_id))

    if lost or found:
        worker.write(save)


def _refused_again(s: Session) -> None:
    """Docs refuses for passing reasons too (its virus scan does not answer): once a day again, not for ever."""
    s.execute(update(DocsCopy).where(DocsCopy.state == "refused", DocsCopy.attempts < DAILY_TRIES)
              .values(state="waiting", next_try_at=""))


def _refresh_titles(docs: Client, cfg: core.DocsConfig) -> None:
    """A corrected receipt text, a new name, a cancelled donation receipt: Docs' title follows."""
    with db.session() as s:
        rows = s.execute(select(DocsCopy.id, DocsCopy.kind, DocsCopy.file_id, DocsCopy.document_id, DocsCopy.title)
                         .where(DocsCopy.state == "stored")).all()
        changed = []
        for copy_id, kind, file_id, document_id, before in rows:
            if s.scalar(KINDS[kind].files().where(KINDS[kind].file_id == file_id)) is not None:
                title = KINDS[kind].title(s, file_id, cfg.lang)
                if title != before:
                    changed.append((copy_id, document_id, title))
    for copy_id, document_id, title in changed:
        if _stop.is_set() or _changed.is_set():
            return
        try:
            docs.rename(document_id, title)
        except Refused as exc:
            if exc.status != 404:
                raise
            continue
        _change(copy_id, title=title)


# --- what is new -----------------------------------------------------------------------------------------------------

def _find_new() -> None:
    def missing(s: Session) -> dict[int, str]:
        """{file: kind}. Not of a module switched off: nobody could open them."""
        cfg, on = core.load(s), modules.enabled(s)
        return {file_id: key for key, kind in KINDS.items() if cfg.on(key) and (not kind.module or on.get(kind.module))
                for file_id in s.scalars(kind.files().where(kind.file_id.not_in(select(DocsCopy.file_id))))}

    def add(s: Session) -> None:
        for file_id, key in missing(s).items():
            s.add(DocsCopy(file_id=file_id, kind=key, ref=uuid.uuid4().hex))

    with db.session() as s:
        if not missing(s):  # the usual minute: no write lock
            return
    worker.write(add)


def _change(copy_id: int, **values: object) -> None:
    worker.write(lambda s: s.execute(update(DocsCopy).where(DocsCopy.id == copy_id).values(**values)))


def _send(docs: Client, cfg: core.DocsConfig) -> None:
    now = _now().isoformat()
    with db.session() as s:
        waiting = s.execute(select(DocsCopy.id, DocsCopy.state).where(
            DocsCopy.state.in_(("waiting", "sent")), DocsCopy.next_try_at <= now).order_by(DocsCopy.id)).all()
    for n, (copy_id, state) in enumerate(waiting, 1):
        if n % REMOVE_EVERY == 0:  # a deleted document does not wait for the end of a long first run
            _remove(docs, cfg)
        # a kind may be switched off or the link ended while many documents are being sent
        if _stop.is_set() or _changed.is_set():
            return
        if state == "waiting" and not _upload(docs, cfg, copy_id):
            continue
        _confirm(docs, copy_id)


def _upload(docs: Client, cfg: core.DocsConfig, copy_id: int) -> bool:
    with db.session() as s:
        row = s.get(DocsCopy, copy_id)
        file = s.get(StoredFile, row.file_id) if row is not None else None
        if row is None or file is None:
            return False  # gone meanwhile: the next run removes the row
        kind, ref, attempts = row.kind, row.ref, row.attempts + 1
        if s.scalar(KINDS[kind].files().where(KINDS[kind].file_id == file.id)) is None:
            return False
        title = KINDS[kind].title(s, file.id, cfg.lang)
        name, media_type, reason = file.name, file.media_type, ""
        try:
            data = filestore.read(file)
        except FileNotFoundError:
            data, reason = None, "file_missing"
        except OSError:
            core.log.exception("the file %s for Docs could not be read", file.id)
            data, reason = None, "docs_unreadable"
        except crypto.InvalidToken as exc:
            raise DocsError("data_key_wrong") from exc
    if data is None and reason == "file_missing" and attempts == 1:
        # it may just be written anew under another name (encryption switched, key rotated): look again before giving up
        _change(copy_id, attempts=attempts, next_try_at=(_now() + timedelta(minutes=5)).isoformat())
        return False
    if data is None:
        _change(copy_id, state="refused", attempts=attempts, reason=reason)
        return False
    _change(copy_id, attempts=attempts)  # before the call: if its answer gets lost, _remove knows to look
    try:
        document_id = docs.upload(name=name, media_type=media_type, title=title, kind=kind, ref=ref, data=data)
    except Refused as exc:
        if exc.status == 403:  # not this document's fault: the token may not do this
            raise
        if exc.status >= 500:  # Docs stumbled over this one: later again, the others go on
            wait = min(timedelta(minutes=5 * 2 ** min(attempts, 10)), LONGEST_WAIT)
            _change(copy_id, next_try_at=(_now() + wait).isoformat())
        else:
            _change(copy_id, state="refused", reason=(exc.reason or f"HTTP {exc.status}")[:MAX_REASON])
        return False
    _change(copy_id, state="sent", document_id=document_id, title=title, reason="", next_try_at="")
    return True


def _confirm(docs: Client, copy_id: int) -> None:
    with db.session() as s:
        row = s.get(DocsCopy, copy_id)
        document_id = row.document_id if row is not None else ""
    if not document_id:
        return
    try:
        docs.bind(document_id)
    except Refused as exc:
        if exc.status not in (404, 409):
            raise
        _change(copy_id, state="waiting", document_id="")  # gone from Docs meanwhile: send it again
        return
    _change(copy_id, state="stored", attempts=0)


def try_again(s: Session) -> None:
    """The board asks: refused documents once more, everything now, both sides compared."""
    s.execute(update(DocsCopy).where(DocsCopy.state == "refused").values(state="waiting", reason=""))
    s.execute(update(DocsCopy).values(next_try_at=""))
    core.store_state(s, core.load_state(s).model_copy(update={"checked_on": "", "next_try_at": "", "failures": 0,
                                                        "error": "", "detail": ""}))


