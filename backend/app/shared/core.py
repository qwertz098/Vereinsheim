"""What this computer does with the shared folder (see the package).

It **works** or only **reads**. While it works, it says so in the folder, writes a state soon after a change and when it
closes. While it only reads, `commands` refuses every change, no background job runs (or two computers would send the
same reminder), and new states are taken over as they come. `decide` compares the folder with this computer's data and
is the only place where that is judged.

What this computer took its data from is kept in `shared.json` in the data folder, not in the database: that one is
replaced as a whole. An intention is noted there before it is carried out, so a computer switched off in between knows
at its next start what it had done.
"""

import contextlib
import ctypes
import hashlib
import json
import logging
import os
import shutil
import socket
import sqlite3
import sys
import threading
import time
import uuid
from collections.abc import Callable, Iterable, Iterator
from dataclasses import asdict, dataclass, field, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from .. import __version__, backup, backupfile, commands, crypto, db, localdata, migrations, sqlitefile, worker
from ..backupfile import BackupFileError
from ..commands import CommandError
from ..config import settings
from ..models import AuditLog, Job
from . import folder
from .documents import Checked, Documents, fetch, plan, remove, send, sweep
from .folder import Seen, State, Worker

log = logging.getLogger("vereinsheim.shared")

LOOK_SECONDS = 60.0  # how often the folder is looked at
SAY_MINUTES = 5  # how often a computer says that it is still working
QUIET_MINUTES = 2  # a state is written when nothing changed for so long …
LONGEST_MINUTES = 15  # … and at the latest so long after the last one
STALE_MINUTES = 15  # a computer not heard of for so long was probably switched off
CHECK_MINUTES = 60  # how often every document in the folder is looked at
HALF_MINUTES = 30  # so long the rest of a half state is waited for; its computer may have given up on it
NOTE_MINUTES = 2  # a note that somebody works is waited for so long when only half of it is there
EAGER_MINUTES = 5  # so long after opening this computer begins to work by itself once the other one has finished
SOON_SECONDS = 10.0  # how often the folder is looked at then
BUSY_SECONDS = 60.0  # how long a task waits for a backup that runs
REACH_SECONDS = 20.0  # a folder that does not answer for so long when the program closes is not there
CLOSE_SECONDS = 600.0  # and so long the last state may take

Mode = Literal["off", "working", "reading"]
# why this computer only reads: another one works | nobody works, it may begin | the folder cannot be reached | the
# newest state is still coming | two states | the key does not fit | made by a newer version | the state is damaged |
# the folder is empty
Reason = Literal["", "busy", "free", "offline", "arriving", "conflict", "key", "too_new", "damaged", "empty"]
UNREADABLE = ("key", "too_new", "damaged")  # this computer's data can be chosen instead


# --- what is kept -----------------------------------------------------------------------------------------------------

@dataclass
class Kept:
    folder: str = ""  # "" : not shared
    picked: str = ""  # what was picked in the menu then; `folder` may be the club's folder in it
    left: str = ""  # sharing through this folder was ended on this computer
    computer: str = ""
    computer_id: str = ""
    base: str = ""  # the state this computer's data comes from
    ancestors: list[str] = field(default_factory=list)
    discarded: list[str] = field(default_factory=list)
    number: int = 0
    at: str = ""
    by: str = ""  # the computer that wrote it
    content: str = ""  # hash of the data then
    audit: list[Any] = field(default_factory=lambda: [0, "", ""])  # the newest entry of the audit log then
    writing: dict[str, Any] | None = None  # these fields, once the state named in it lies in the folder whole
    adopting: str = ""  # this state was about to replace the data
    joining: bool = False  # taking part for the first time is not finished
    key_enc: str = ""  # the key given for that, until the data with its own copy of it is here
    readable: bool = True  # documents lie readable in the folder
    lang: str = "de"  # of their names
    changes: int = 0  # how many changes people had made in the data of `base` since it was shared
    changed_at: str = ""
    jobs: dict[str, str] = field(default_factory=dict)  # how the background jobs stood in it
    elsewhere: list[int] = field(default_factory=list)  # jobs cut off on another computer
    leftover: list[str] = field(default_factory=list)  # own files that could not be deleted yet (open in a program)


def _file(name: str) -> Path:
    return settings().data_dir / name


def _load() -> Kept:
    try:
        data = json.loads(_file("shared.json").read_text(encoding="utf-8"))
        return Kept(**{k: v for k, v in data.items() if k in Kept.__dataclass_fields__})
    except (OSError, ValueError, TypeError, AttributeError):
        return Kept()


def _write(name: str, text: str) -> None:
    folder.put(settings().data_dir, _file(name), text.encode())


@dataclass
class View:
    """What the page shows; made anew at every look."""

    mode: Mode = "off"
    reason: Reason = ""
    busy: str = ""  # start | join | take | choose | leave | documents: runs in the background
    problem: tuple[str, tuple[Any, ...]] | None = None  # of the last look
    failed: tuple[str, tuple[Any, ...]] | None = None  # of the last task; goes once something else is the case
    failed_when: tuple[Any, ...] = ()
    unreachable: bool = False  # while working: the folder is not there, states wait
    held: Reason = ""  # while working: why this computer's changes do not go into the folder although it is there
    replacing: bool = False  # another computer's data is just taking the place of this one's: nobody may write
    other: Worker | None = None
    choices: list[State] = field(default_factory=list)
    own_choice: bool = False  # this computer's data is one of the choices
    waiting: int = 0  # documents that have not arrived yet
    unsent: dict[str, str] = field(default_factory=dict)  # documents that cannot be written into the folder
    found: State | None = None  # before setting up: the newest state in the chosen folder …
    found_at: float = 0.0  # … when it was last looked for
    replaced: int = 0  # how often another computer's state replaced the data since the start


kept = Kept()
view = View()
_since = ""  # when this computer began to work
_said = ""  # when it last said so
_written = ""  # when it last wrote a state
_checked = ""  # when every document was last looked at
_seen_files: tuple[Any, ...] = ()  # size and time of the database files at the last comparison
_eager = ""  # opened then: begin to work as soon as nobody else does and the newest state is here
_fetched = ""  # when this computer's own copies of the documents were last counted
_halves: dict[str, str] = {}  # halves of states -> when they were first seen
_notes: dict[str, str] = {}  # notes that cannot be read -> when they were first seen
_unreadable: dict[tuple[Any, ...], Exception] = {}  # states that were tried in vain, so nobody tries every minute
handed_over = True  # after closing: the last changes are in the folder (desktop.py tells the window)
_owed = False  # this computer was told to stop before its last changes were in the folder
_tries, _next_try = 0, 0.0  # after a failure the next attempt to write a state waits longer and longer
_turn = threading.RLock()  # one look or task at a time
_stop = threading.Event()
_thread: threading.Thread | None = None


def _save() -> None:
    _write("shared.json", json.dumps(asdict(kept), ensure_ascii=False, indent=1))


def documents() -> Documents:
    """The list of the files in the folder. A damaged one is made anew, which changes nothing of the choice."""
    docs = Documents.load(_file("shared-documents.json"))
    docs.readable, docs.lang = kept.readable, kept.lang
    return docs


def _ago(at: str, minutes: float) -> bool:
    """Whether that is longer ago (also when nothing is noted, or the clock was set back since)."""
    try:
        return abs(datetime.now(UTC) - datetime.fromisoformat(at)) > timedelta(minutes=minutes)
    except ValueError:
        return True


def stale(w: Worker) -> bool:
    return _ago(w.seen, STALE_MINUTES) and not clock_differs(w)


def clock_differs(w: Worker) -> bool:
    """Its times lie in the future, so they say little here."""
    with contextlib.suppress(ValueError):
        return datetime.fromisoformat(w.seen) - datetime.now(UTC) > timedelta(minutes=2)
    return False


# --- the guard: a computer that only reads changes nothing ------------------------------------------------------------

# they change nothing of the club's data: the folder itself, this computer's password, its own backups
_ALWAYS = {"local_password", "backup_run", "backup_keep", "backup_delete", "backup_test", "backup_file",
           "backup_download_prepare", "backup_download_get"}
_NO_CHANGE = {"sign_in", "sign_in_failed", *_ALWAYS}


def may_write() -> bool:
    return view.mode != "reading"


def _guard(cmd: commands.Command) -> None:
    # A command that writes holds the database's write lock by now (commands.run), so `_hold` waits for it.
    if view.replacing and cmd.name not in _ALWAYS:
        raise CommandError("shared_replacing", 409)
    if view.mode == "reading" and cmd.name not in _ALWAYS and not cmd.name.startswith("shared_"):
        if view.reason == "busy" and view.other:
            raise CommandError("shared_busy_elsewhere", 409, view.other.computer)
        raise CommandError("shared_reading", 409)


# --- comparing --------------------------------------------------------------------------------------------------------

def _counts(command: str, actor: str) -> bool:
    """Whether an entry of the audit log is a change a person made to the club's data. What the daily jobs do by
    themselves is not: the other computer's do the same."""
    known = commands.REGISTRY.get(command)
    return actor != "system" and not _noise(command) and not (known and not known.write)


def _noise(command: str) -> bool:
    return command in _NO_CHANGE or command.startswith("shared_")


def content_of(database: Path) -> str:
    """A hash of everything in the database but the sign-ins of this computer and what was only looked at. `database` is
    a copy nobody writes."""
    sha = hashlib.sha256()
    conn = sqlite3.connect(sqlitefile.uri(database, "mode=ro&immutable=1"), uri=True)
    try:
        tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE "
                                             "'sqlite_%' AND name <> 'admin_session' ORDER BY name")]
        for table in tables:
            sha.update(f"\n{table}\n".encode())
            if table == "audit_log":
                rows: Iterable[Any] = (r for r in conn.execute("SELECT id, at, actor, command, target, detail FROM "
                                                               "audit_log ORDER BY id")
                                       if not _noise(r[3]) and not ((c := commands.REGISTRY.get(r[3])) and not c.write))
            else:
                rows = conn.execute(f'SELECT * FROM "{table}" ORDER BY rowid')  # noqa: S608 (from sqlite_master)
            for row in rows:
                sha.update(repr(row).encode())
    finally:
        conn.close()
    return sha.hexdigest()


def newest_entry(s: Session) -> list[Any]:
    row = s.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(1)).first()
    return [row.id, row.at, row.command] if row else [0, "", ""]


def _job_states(s: Session) -> dict[str, str]:
    """How the jobs people started stand. Not by their time: the clocks of two computers differ. One that was cut off
    counts like one that runs, for taking its state over is what cuts it off."""
    return {str(j.id): f"{'open' if j.status in ('queued', 'running', 'interrupted') else j.status} "
                       f"{j.done} {j.failed}" for j in s.scalars(select(Job).where(Job.actor != "system"))}


def changes_since(s: Session, since: Kept) -> tuple[int, str]:
    """How many changes people made here after the state this data comes from, and when the newest one was."""
    entries = [at for name, actor, at in s.execute(select(AuditLog.command, AuditLog.actor, AuditLog.at)
                                                   .where(AuditLog.id > since.audit[0]).order_by(AuditLog.id))
               if _counts(name, actor)]
    return len(entries), entries[-1] if entries else ""


def changed_here(s: Session, since: Kept) -> bool:
    """Whether somebody changed the club's data on this computer after the state it comes from."""
    number, at, command = since.audit
    if number:
        row = s.get(AuditLog, number)
        if row is None or [row.at, row.command] != [at, command]:
            return True  # another database altogether: a backup was restored
    if changes_since(s, since)[0]:
        return True
    # messages go out after the command that sent them
    return any(since.jobs.get(n, "open 0 0") != how for n, how in _job_states(s).items())


@dataclass(frozen=True)
class Verdict:
    what: Literal["same", "adopt", "conflict", "arriving", "empty"]
    states: tuple[State, ...] = ()


def decide(base: str, ancestors: list[str], changed: bool, seen: Seen) -> Verdict:
    """How the folder stands to this computer's data: `base` is the state it comes from, `changed` whether somebody
    worked on it since."""
    if seen.arriving:
        return Verdict("arriving")
    heads = seen.heads
    if not heads:
        return Verdict("empty")
    # states this computer's data already holds: somebody brought an older copy of the folder back
    news = [h for h in heads if h.id != base and h.id not in ancestors]
    if not news:
        return Verdict("same")
    if len(news) == 1 and not changed and all(h in news for h in heads):
        return Verdict("adopt", (news[0],))
    return Verdict("conflict", tuple(h for h in heads if h in news))


def _root() -> Path:
    return Path(kept.folder)


def _verdict(seen: Seen) -> Verdict:
    with db.session() as s:
        return decide(kept.base, kept.ancestors, changed_here(s, kept), seen)


def _files_now() -> tuple[Any, ...]:
    found: list[Any] = []
    for ending in ("", "-wal"):
        try:
            st = Path(str(settings().db_path) + ending).stat()
            found += [st.st_size, st.st_mtime_ns]
        except OSError:
            found += [0, 0]
    return tuple(found)


# --- looking at the folder --------------------------------------------------------------------------------------------

def _look_there() -> Seen:
    """What lies in the folder. Halves of states are waited for only a while: the computer that wrote one may have been
    switched off for good, and nobody could go on."""
    root = _root()
    given_up = frozenset(h for h, at in _halves.items() if _ago(at, HALF_MINUTES))
    try:
        seen = folder.look(root, given_up)
    except FileNotFoundError:
        # the club's folder in the one that was picked is not there, but that one is: nothing has arrived yet
        if not kept.picked or root.parent != _plain(Path(kept.picked)) or not root.parent.is_dir():
            raise
        seen = Seen()
    now = folder.now()
    known = {h: _halves.get(h, now) for h in seen.halves}
    _halves.clear()
    _halves.update(known)
    return seen


@contextlib.contextmanager
def _lock() -> Iterator[None]:
    """The lock of the backups. A look tries again a minute later, a person's task waits for a running backup."""
    end = time.monotonic() + _patience()
    while True:
        lock = backup.folder_lock()
        try:
            lock.__enter__()
            break
        except CommandError as exc:
            if exc.code != "backup_busy" or time.monotonic() > end:
                raise
            time.sleep(0.2)
    try:
        yield
    finally:
        lock.__exit__(None, None, None)


def _patience() -> float:
    return BUSY_SECONDS if view.busy or _stop.is_set() else 0.0


# --- writing a state --------------------------------------------------------------------------------------------------

def publish(seen: Seen, *, force: bool = False, discarded: tuple[State, ...] = (), look_at_all: bool = False) -> bool:
    """Write this computer's data as a new state that comes from its base and every newest state in the folder; the
    caller decided that it may. Returns whether there was anything to write."""
    global _seen_files, _written, _checked
    root, cfg = _root(), settings()
    if not root.is_dir() and kept.picked and root.parent == _plain(Path(kept.picked)) and root.parent.is_dir():
        root.mkdir(exist_ok=True)
    key = backup.passphrase()
    scratch = backup.scratch_folder() / f"shared-{uuid.uuid4().hex[:8]}"
    with _lock():
        scratch.mkdir(mode=0o700)
        try:
            files_now = _files_now()
            snap, archive = scratch / "db.sqlite3", scratch / "state"
            listed, inside = scratch / "documents.json", scratch / "state.json"
            backupfile.snapshot(cfg.db_path, snap)
            backup.drop_temporary(snap)
            content = content_of(snap)
            before = documents()
            for lost_one in discarded:
                if other := _documents_of(lost_one, key):
                    before.forget_branch(other)
            conn = sqlite3.connect(sqlitefile.uri(snap, "mode=ro"), uri=True)
            try:
                docs = plan(conn, before)
                fresh = content != kept.content or force or docs.paths != before.paths
                if fresh or look_at_all or view.unsent:
                    done = {k: v for k, v in before.paths.items() if k not in view.unsent}
                    view.unsent = send(root, conn, docs, cfg.data_dir / "files", Checked(_file("shared-checked.json")),
                                       skip=None if look_at_all else done)
                    if look_at_all:
                        _checked = folder.now()
            finally:
                conn.close()
            docs.gone = remove(root, docs.gone)
            if look_at_all or discarded:
                sweep(root, docs, {*docs.sums.values(), *docs.old})
            if not fresh:
                _seen_files = files_now
                folder.prune(root, seen)
                _write("shared-documents.json", docs.dump())
                return False
            with _reading(snap) as s:
                more, changed_at = changes_since(s, kept)
                newest, jobs = newest_entry(s), _job_states(s)
            listed.write_text(docs.dump(), encoding="utf-8")
            version, _ = backupfile.check_database(snap)
            manifest = backupfile.Manifest(app_version=__version__, schema_version=version, created_at=folder.now(),
                                           data_key_probe=backup.probe(), data_key=",".join(cfg.data_keys))
            heads = seen.heads
            ancestors = [x for x in dict.fromkeys(
                [kept.base, *(h.id for h in heads), *kept.ancestors, *(a for h in heads for a in h.ancestors)]) if x]
            own = {kept.base, *kept.ancestors}
            lost = [x for d in discarded for x in (d.id, *d.ancestors) if x not in own]
            state = State(id=folder.new_id(), number=max(seen.top, kept.number) + 1,
                          ancestors=tuple(ancestors[: folder.ANCESTORS]),
                          discarded=tuple([*lost, *kept.discarded][: folder.ANCESTORS]),
                          at=folder.now(), computer=kept.computer, computer_id=kept.computer_id,
                          sha256="", size=0, schema_version=version,
                          changes=kept.changes + more, changed_at=changed_at or kept.changed_at)
            inside.write_text(json.dumps(state.inside, ensure_ascii=False), encoding="utf-8")
            with backupfile.private_file(archive) as raw:
                sink = backupfile.EncryptingWriter(raw, key)
                backupfile.write_archive(sink, snap, scratch / "none", manifest,  # type: ignore[arg-type]
                                         extra={"db/documents.json": listed, "db/state.json": inside})
                sink.close()
            state = replace(state, sha256=backupfile.sha256_of(archive), size=archive.stat().st_size)
            kept.writing = {"base": state.id, "ancestors": list(state.ancestors),
                            "discarded": list(state.discarded), "number": state.number,
                            "at": state.at, "by": state.computer, "content": content, "audit": newest, "jobs": jobs,
                            "changes": state.changes, "changed_at": state.changed_at}
            _save()
            folder.write_state(root, state, archive)
            _settle(kept.writing)
            seen.states[state.id] = state
            _seen_files, _written = files_now, folder.now()
            _write("shared-documents.json", docs.dump())
            folder.prune(root, seen)
            return True
        finally:
            shutil.rmtree(scratch, ignore_errors=True)


@contextlib.contextmanager
def _reading(database: Path) -> Iterator[Session]:
    """The models on a copy of the database."""
    from sqlalchemy import create_engine

    engine = create_engine("sqlite://", creator=lambda: sqlite3.connect(sqlitefile.uri(database, "mode=ro"), uri=True))
    try:
        with Session(engine) as s:
            yield s
    finally:
        engine.dispose()


def _documents_of(state: State, key: str) -> Documents | None:
    """Which files a state put into the folder; None when it cannot be read here."""
    scratch = backup.scratch_folder() / f"shared-{uuid.uuid4().hex[:8]}"
    try:
        backupfile.extract(folder.archive_of(_root(), state), key, scratch, require_encrypted=True)
        return Documents.load(scratch / "db" / "documents.json")
    except (BackupFileError, OSError) as exc:
        log.info("the documents of state %s are not known: %s", state.stem, exc)
        return None
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def _settle(fields: dict[str, Any]) -> None:
    for name, value in fields.items():
        setattr(kept, name, value)
    kept.writing, kept.adopting, kept.joining, kept.key_enc = None, "", False, ""
    _save()


# --- taking a state over ----------------------------------------------------------------------------------------------

class Arriving(Exception):
    """The state is not here completely."""


class Changed(Exception):
    """Somebody changed something here while the other data was being unpacked."""


def adopt(state: State, passphrase: str = "", *, asked: bool = True, safe: bool = False) -> None:
    """Replace this computer's data with a state of the folder. What is in no state this one comes from is backed up
    first. `asked`: a person wants it so; else nothing may have changed here. `safe`: that backup exists already."""
    root, cfg = _root(), settings()
    archive = folder.archive_of(root, state)
    key = passphrase or (crypto.decrypt(kept.key_enc) if kept.key_enc else "") or backup.passphrase()
    if state.schema_version > len(migrations.MIGRATIONS):
        raise CommandError("shared_too_new", 409, state.computer)
    st = archive.stat()
    attempt = (state.id, state.sha256, st.st_size, st.st_mtime_ns, key)
    if attempt in _unreadable:
        raise _unreadable[attempt]
    with _lock():
        scratch = backup.scratch_folder() / f"shared-{uuid.uuid4().hex[:8]}"
        try:
            try:
                manifest = backup.unpack(archive, key, scratch)
                _check_inside(state, scratch)
            except BackupFileError as exc:
                if backupfile.sha256_of(archive) != state.sha256:
                    raise Arriving from exc
                _unreadable[attempt] = exc
                raise
            new_db = scratch / backupfile.DB_NAME
            localdata.add_keys(cfg.data_dir, [k for k in manifest.data_key.split(",") if k])
            settings.cache_clear()
            docs = Documents.load(scratch / "db" / "documents.json")
            waiting = _fetch(new_db, docs)
            with _hold():
                missed = _missed(state)
                if not asked and not safe:
                    with db.session() as s:
                        if changed_here(s, kept):
                            raise Changed
                if missed and not safe:
                    backup.make_backup("before-restore", key, keep=True)
                before, mine = _locations(cfg.db_path), documents()
                kept.adopting = state.id
                _save()
                backup.copy_db(new_db, cfg.db_path)
                db.open_db(cfg.db_path)
                kept.readable, kept.lang = docs.readable, docs.lang
                if missed:  # what this computer had put into the folder for its own version
                    gone = {*mine.paths.values(), *mine.gone} - set(docs.paths.values())
                    docs.gone = sorted({*docs.gone, *gone})
                    docs.old = [*docs.old, *(x for x in mine.sums.values() if x not in docs.sums.values())]
                _write("shared-documents.json", docs.dump())
                kept.leftover = [*kept.leftover, *(before - _locations(cfg.db_path))]
                _note_base(state, scratch)
                view.waiting, view.held = waiting, ""
                view.replaced += 1
            _tidy()
        finally:
            shutil.rmtree(scratch, ignore_errors=True)


def _check_inside(state: State, scratch: Path) -> None:
    """The description beside the archive can be written by anybody who reaches the folder: an old state under a new
    number would bring old data back."""
    try:
        inside = json.loads((scratch / "db" / "state.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise BackupFileError("backup_damaged", "no description inside") from exc
    if inside != state.inside:
        raise BackupFileError("backup_damaged", "the description does not belong to this state")


@contextlib.contextmanager
def _hold() -> Iterator[None]:
    """While the data is replaced nobody writes: what is being written comes first, what comes later is refused."""
    view.replacing = True
    try:
        _stop_worker()
        yield
    finally:
        view.replacing = False
        if view.mode == "working":
            worker.recover()
            worker.start()


def _stop_worker() -> None:
    try:
        worker.write(lambda s: s.scalar(select(func.count()).select_from(AuditLog)))
    except OperationalError:
        log.warning("a change takes long; the shared folder does not wait for it any longer")
        raise CommandError("backup_busy", 409) from None
    finally:
        if worker.running():
            worker.shutdown()
    if worker.running():  # at a slow recipient; it stops after that one
        raise CommandError("backup_busy", 409)


def _tidy() -> None:
    """Delete own copies of documents that no longer belong to the club."""
    if not kept.leftover:
        return
    left, now = [], _locations(settings().db_path)
    for location in kept.leftover:
        if location in now:
            continue
        try:
            (settings().data_dir / "files" / location).unlink(missing_ok=True)
        except OSError:
            left.append(location)
    kept.leftover = left
    _save()


def _note_base(state: State, scratch: Path) -> None:
    snap = scratch / "after.sqlite3"
    backupfile.snapshot(settings().db_path, snap)
    backup.drop_temporary(snap)
    with db.session() as s:
        audit, jobs = newest_entry(s), _job_states(s)
        still = list(s.scalars(select(Job.id).where(Job.status.in_(("queued", "running", "interrupted")))))
    elsewhere = [n for n in still if n in kept.elsewhere or state.computer_id != kept.computer_id]
    _settle({"base": state.id, "ancestors": list(state.ancestors), "discarded": list(state.discarded),
             "number": state.number, "at": state.at, "by": state.computer, "content": content_of(snap),
             "audit": audit, "jobs": jobs, "changes": state.changes, "changed_at": state.changed_at,
             "elsewhere": elsewhere})


def _locations(database: Path) -> set[str]:
    conn = sqlite3.connect(sqlitefile.uri(database, "mode=ro"), uri=True)
    try:
        return {r[0] for r in conn.execute("SELECT location FROM stored_file WHERE store = 'folder'")}
    finally:
        conn.close()


def _fetch(database: Path, docs: Documents) -> int:
    global _fetched
    conn = sqlite3.connect(sqlitefile.uri(database, "mode=ro"), uri=True)
    try:
        checked = Checked(_file("shared-checked.json"))
        waiting = fetch(_root(), conn, docs, settings().data_dir / "files", checked)
        checked.save(set(docs.paths.values()))
        _fetched = folder.now()
        return waiting
    finally:
        conn.close()


def _missed(state: State) -> bool:
    """Whether this computer's data is in no state the given one comes from."""
    if kept.base and kept.base != state.id and (kept.base not in state.ancestors or kept.base in state.discarded):
        return True
    with db.session() as s:
        return changed_here(s, kept)


# --- working and reading ----------------------------------------------------------------------------------------------

def _begin_work(*, alone: bool = False) -> None:
    """From now on this computer works. `alone`: whoever else says so was overruled."""
    global _since, _said, _eager, _owed
    now = since = folder.now()
    try:
        if alone:
            for w in _others():
                folder.stop_working(_root(), w.computer_id)
                if w.since >= since:  # its clock is ahead: the one that began last is the one that counts
                    since = (datetime.fromisoformat(w.since) + timedelta(seconds=1)).isoformat(timespec="seconds")
        folder.say_working(_root(), kept.computer, kept.computer_id, since)
        view.unreachable = False
    except OSError:
        view.unreachable = True
    if kept.adopting:  # from here on this data counts
        kept.adopting = ""
        _save()
    _since, _said, _eager, _owed = since, now, "", False
    was = view.mode
    view.mode, view.reason, view.held = "working", "", ""
    view.other, view.choices, view.own_choice = None, [], False
    if was == "reading":
        worker.recover()
        worker.start()


def _only_read(reason: Reason, other: Worker | None = None) -> None:
    """Stop working: no change and no background job from here on."""
    view.mode, view.reason, view.other = "reading", reason, other
    view.choices, view.own_choice, view.held = [], False, ""
    if worker.running():
        with contextlib.suppress(CommandError):  # else at the next look
            _stop_worker()


def _cannot(reason: Reason, other: Worker | None = None) -> None:
    """The newest state cannot be taken over. That is no reason to stop somebody who is working: the changes wait here,
    and the page says so."""
    if view.mode == "working":
        view.held = reason
    else:
        _only_read(reason, other)


def _sign_off() -> None:
    with contextlib.suppress(OSError):
        folder.stop_working(_root(), kept.computer_id)


def _others() -> list[Worker]:
    return [w for w in folder.workers(_root()) if w.computer_id != kept.computer_id]


def _resume(seen: Seen) -> None:
    """Finish in the notes what a switched-off computer had done in the folder."""
    if kept.writing:
        if kept.writing["base"] in seen.states:
            _settle(kept.writing)
        else:
            stem = f"state-{kept.writing['number']:06d}-{kept.writing['base']}"
            if stem in seen.halves:  # its own half: nobody else would ever finish it
                folder.drop_state(_root(), stem)
                seen.halves = tuple(h for h in seen.halves if h != stem)
                _halves.pop(stem, None)
                seen.arriving = folder.look(_root(), frozenset(h for h, at in _halves.items()
                                                               if _ago(at, HALF_MINUTES))).arriving
            kept.writing = None
            _save()


def _sorted_out(exc: Exception, other: Worker | None = None) -> None:
    """What an exception means for this computer."""
    code, args = getattr(exc, "code", ""), getattr(exc, "args_", ())
    if isinstance(exc, Arriving):
        _cannot("arriving", other)
    elif isinstance(exc, BackupFileError):
        _cannot("key" if code == "backup_wrong_key" else "damaged", other)
    elif code in ("shared_too_new", "backup_too_new", "backup_too_old"):
        _cannot("too_new", other)
        view.problem = (code, args)
    elif code == "backup_no_key":
        _cannot("key", other)
    elif code == "backup_busy" or isinstance(exc, (OperationalError, Changed)):  # at the next look
        if view.mode != "working":
            _only_read(view.reason or "arriving", other)
    elif isinstance(exc, OSError):
        log.warning("shared folder: %s", exc)
        view.unreachable = view.mode == "working"
        if view.mode != "working":
            _only_read("offline", other)
    else:
        if view.mode != "working":
            _only_read(view.reason or "arriving", other)
        view.problem = (code, args) if code else ("shared_folder_failed", (type(exc).__name__,))


def look() -> None:
    """One look at the folder and what follows from it."""
    view.problem = None
    try:
        seen = _look_there()
        others = _others()
    except OSError:
        if view.mode == "working":
            view.unreachable = True
        else:
            _only_read("offline")
        _forget_failure()
        return
    view.unreachable = False
    try:
        _resume(seen)
        if view.mode == "working":
            _look_working(seen, others)
        else:
            _look_reading(seen, others)
    except (Arriving, Changed, BackupFileError, CommandError, OSError, OperationalError) as exc:
        _sorted_out(exc, others[0] if others and view.mode == "reading" else None)
        if (view.held or view.reason) in UNREADABLE:
            view.choices = [h for h in seen.heads if h.id != kept.base and h.id not in kept.ancestors]
    _forget_failure()


def _forget_failure() -> None:
    """What went wrong with a task is said until something else is the case."""
    if view.failed and view.failed_when != _case():
        view.failed = None


def _case() -> tuple[Any, ...]:
    return view.mode, view.reason, kept.base, view.unreachable


def _follow(verdict: Verdict) -> bool:
    """Take the newest state over or ask which one counts; False when it is up to the person now."""
    if verdict.what == "adopt":
        try:
            adopt(verdict.states[0], asked=False)
            return True
        except Changed:
            verdict = _verdict(_look_there())
    if verdict.what == "conflict":
        with db.session() as s:
            here = changed_here(s, kept)
        _only_read("conflict")
        view.choices = list(verdict.states)
        view.own_choice = here or kept.base in {h.id for h in _look_there().heads}
        return False
    return True


def _look_working(seen: Seen, others: list[Worker]) -> None:
    global _said, _owed, _tries, _next_try
    overruled = next((w for w in others if (w.since, w.computer_id) > (_since, kept.computer_id)), None)
    if overruled:
        _only_read("busy", overruled)
        _owed = True
        _look_reading(seen, others)
        return
    verdict = _verdict(seen)
    view.choices = []
    view.held = "arriving" if verdict.what == "arriving" else ""
    if verdict.what == "same" or (verdict.what == "empty" and kept.base):
        due = _files_now() != _seen_files and (_quiet() or _ago(_written, LONGEST_MINUTES))
        every = _ago(_checked, CHECK_MINUTES)
        if (due or every or verdict.what == "empty") and time.monotonic() >= _next_try:
            try:
                publish(seen, force=verdict.what == "empty", look_at_all=every)
                _tries, _next_try = 0, 0.0
            except OSError:  # a full cloud gets the same data again and again, each time a little later
                _tries += 1
                _next_try = time.monotonic() + min(2 ** (_tries - 1), 15) * 60 - LOOK_SECONDS / 2
                raise
            finally:
                _say_so()
    elif verdict.what != "arriving":
        try:
            if not _follow(verdict):
                _sign_off()
                return
        finally:
            if view.mode == "working":
                _say_so()
    _say_so()
    _look_after_files()


def _say_so() -> None:
    global _said
    if _ago(_said, SAY_MINUTES):
        folder.say_working(_root(), kept.computer, kept.computer_id, _since)
        _said = folder.now()


def _look_after_files() -> None:
    if view.waiting or _ago(_fetched, CHECK_MINUTES):
        view.waiting = _fetch(settings().db_path, documents())
    _tidy()


def _quiet() -> bool:
    newest = max(_files_now()[1::2])
    return datetime.now(UTC).timestamp() - newest / 1e9 > QUIET_MINUTES * 60


def _note_arriving() -> bool:
    now = folder.now()
    there = {n: _notes.get(n, now) for n in folder.unclear(_root()) if n != kept.computer_id}
    _notes.clear()
    _notes.update(there)
    return any(not _ago(at, NOTE_MINUTES) for at in there.values())


def _pay(seen: Seen) -> None:
    """This computer was told to stop: its last changes go into the folder before anything else."""
    global _owed
    if _verdict(seen).what in ("same", "empty") and _files_now() != _seen_files:
        with db.session() as s:
            changed = changed_here(s, kept)
        if changed:  # else it was only looked at, or did what the other computer does too
            publish(seen)
    _sign_off()
    _owed = False


def _look_reading(seen: Seen, others: list[Worker]) -> None:
    global _eager
    if worker.running():
        _stop_worker()
    if kept.adopting and kept.adopting in seen.states:
        # switched off while the data was being replaced: it was backed up before if it had to be
        adopt(seen.states[kept.adopting], safe=True)
    if _owed:
        _pay(seen)
    verdict = _verdict(seen)
    if not _follow(verdict):
        _eager = ""
        return
    other = others[0] if others else None
    _sign_off()  # a note of its own is left when it was switched off while it worked
    if verdict.what in ("arriving", "empty"):
        _only_read(verdict.what, other)
    elif other:
        _only_read("busy", other)
        if _ago(_eager, EAGER_MINUTES):
            _eager = ""
    elif _eager and _note_arriving():
        _only_read("arriving")
    elif _eager:
        _begin_work()
    else:
        _only_read("free")
    _look_after_files()


# --- what a person asks for (admin.py) --------------------------------------------------------------------------------

def start(computer: str, readable: bool, lang: str) -> None:
    """Share this computer's data through the chosen folder, which holds no club yet."""
    root = chosen()
    root.mkdir(parents=True, exist_ok=True)
    seen = folder.look(root)
    if seen.states or seen.arriving:
        raise CommandError("shared_not_empty", 409)
    _enter(root, computer)
    kept.readable, kept.lang = readable, lang
    _save()
    try:
        publish(seen, force=True, look_at_all=True)
        folder.put(root, root / _README[lang][0], _README[lang][1].encode())
    except BaseException:
        _clear(root)
        _forget()
        raise
    _begin_work()


def _clear(root: Path) -> None:
    """Take back what a start that failed had put into the folder."""
    with contextlib.suppress(OSError, sqlite3.Error):
        conn = sqlite3.connect(sqlitefile.uri(settings().db_path, "mode=ro"), uri=True)
        try:
            docs = plan(conn, Documents(kept.readable, kept.lang))
        finally:
            conn.close()
        remove(root, [p for p in docs.paths.values() if p.startswith(folder.STATES)])
        sweep(root, Documents(), set(docs.sums.values()))
        for stem in folder.look(root).halves:
            folder.drop_state(root, stem)
        for s in folder.look(root).states.values():
            folder.drop_state(root, s.stem)
        (root / folder.STATES).rmdir()


def join(computer: str, passphrase: str) -> None:
    """Take the club of the chosen folder over, or open it again with a new key. What was on this computer is backed up
    when anybody worked with it."""
    global _eager
    first = not kept.folder
    root = chosen() if first else _root()
    seen = folder.look(root) if first else _look_there()
    if seen.arriving or not seen.heads:
        raise CommandError("shared_not_arrived", 409)
    if first:
        _enter(root, computer)
        kept.joining, kept.key_enc = True, crypto.encrypt(passphrase)
        _save()
        _only_read("arriving")
        _eager = ""  # to work is asked for: the other computer's note may still be on its way
    else:
        verdict = _verdict(seen)
        if verdict.what == "conflict":  # two versions, and the key fits one of them: `choose` takes it
            _follow(verdict)
            raise CommandError("shared_choose_first", 409)
    try:
        adopt(seen.heads[0], passphrase)
    except BaseException:
        if first and not kept.adopting:
            _stop_sharing()
        raise
    if not first:
        _eager = _eager or folder.now()
    look()


def take() -> None:
    """Work here from now on, whoever else says to be working."""
    try:
        seen = _look_there()
        verdict = _verdict(seen)
    except OSError:  # work without the folder; what comes of it is judged when it is back
        _begin_work(alone=True)
        return
    if verdict.what == "arriving":  # with the newest one that is here
        with db.session() as s:
            verdict = decide(kept.base, kept.ancestors, changed_here(s, kept), Seen(seen.states, top=seen.top))
    if not _follow(verdict):
        raise CommandError("shared_choose_first", 409)
    _begin_work(alone=True)


def release() -> None:
    """Let the others work; this computer goes on reading."""
    _only_read("free")
    if not _last_state():
        _begin_work()
        raise CommandError("shared_not_released", 409)


def choose(state_id: str, shown: list[str] | None = None, passphrase: str = "") -> None:
    """Of two states one counts from now on; the other stays as a backup where it was made. `shown`: the states the
    person chose among; one that came later is not thrown away unseen."""
    seen = _look_there()
    heads = seen.heads
    others = tuple(h for h in heads if h.id != kept.base and h.id not in kept.ancestors)
    if shown is not None and {h.id for h in others} != set(shown):
        look()
        raise CommandError("shared_changed", 409)
    if state_id:
        chosen_one = next((h for h in heads if h.id == state_id), None)
        if chosen_one is None:
            raise CommandError("shared_changed", 409)
        adopt(chosen_one, passphrase)
        others = tuple(h for h in heads if h is not chosen_one)
    if others:
        publish(seen, force=True, discarded=others)
    _begin_work(alone=True)


def change(computer: str, readable: bool) -> None:
    """The computer's name, and whether documents lie readable in the folder."""
    kept.computer = computer
    _save()
    if kept.readable != readable:
        seen = _look_there()
        if _verdict(seen).what != "same":
            raise CommandError("shared_changed", 409)
        was, kept.readable = kept.readable, readable
        try:
            publish(seen, force=True, look_at_all=True)
        except BaseException:
            kept.readable = was
            raise
    with contextlib.suppress(OSError):  # else with the next note
        folder.say_working(_root(), kept.computer, kept.computer_id, _since)


def leave(anyway: bool = False) -> None:
    """This computer keeps its data and goes on alone; the folder stays as it is. `anyway`: also when the others do not
    get its last changes and go on seeing it at work."""
    if view.mode == "working" and not _last_state() and not anyway:
        raise CommandError("shared_not_left", 409)
    _stop_sharing(left=True)


def _stop_sharing(*, left: bool = False) -> None:
    was = view.mode
    _forget(left=left)
    if was == "reading":
        worker.recover()
        worker.start()


def _enter(root: Path, computer: str) -> None:
    kept.folder, kept.picked, kept.left, kept.computer = str(root), str(settings().shared_dir), "", computer
    kept.computer_id = kept.computer_id or folder.new_id()
    _save()


def _forget(*, left: bool = False) -> None:
    global kept, _owed
    kept = Kept(left=kept.folder if left else "", computer=kept.computer, computer_id=kept.computer_id,
                leftover=kept.leftover)
    _save()
    for name in ("shared-documents.json", "shared-checked.json"):
        _file(name).unlink(missing_ok=True)
    _halves.clear()
    _notes.clear()
    _unreadable.clear()
    _owed = False
    view.mode, view.reason, view.held, view.other, view.choices = "off", "", "", None, []
    view.waiting, view.unsent, view.unreachable = 0, {}, False


def _plain(path: Path) -> Path:
    """One way to write a folder. Not `resolve`: that turns a drive letter into the server's name."""
    return Path(os.path.abspath(path))


def chosen() -> Path:
    """The folder picked in the window's menu, as it is used."""
    picked = settings().shared_dir
    if picked is None:
        raise CommandError("shared_no_folder", 409)
    try:
        if not picked.is_dir():
            raise CommandError("shared_offline", 409, str(picked))
        root, data = _plain(folder.root_of(picked)), settings().data_dir.resolve()
        real = root.resolve()
    except OSError as exc:
        raise CommandError("shared_offline", 409, str(picked)) from exc
    if real.is_relative_to(data) or data.is_relative_to(real):
        raise CommandError("shared_own_folder", 409)
    return root


def computer_name() -> str:
    return kept.computer or socket.gethostname().split(".")[0]


def in_background(what: str, work: Callable[[], None]) -> None:
    """A task of the page: it may take minutes on a slow drive."""
    if view.busy:
        raise CommandError("shared_task_running", 409)
    view.busy, view.failed = what, None

    def body() -> None:
        problem: tuple[str, tuple[Any, ...]] | None = None
        try:
            with _turn:
                backup.wait_for_job()
                work()
        except Arriving:
            problem = ("shared_not_arrived", ())
        except Changed:
            problem = ("shared_changed", ())
        except CommandError as exc:
            problem = (exc.code, exc.args_)
        except BackupFileError as exc:
            problem = ({"backup_wrong_key": "shared_wrong_key", "backup_damaged": "shared_damaged"}.get(
                exc.code, exc.code), ())
        except OSError as exc:
            log.exception("shared folder: %s failed", what)
            problem = ("shared_folder_failed", (exc.strerror or type(exc).__name__,))
        except Exception as exc:
            log.exception("shared folder: %s failed", what)
            problem = ("shared_folder_failed", (type(exc).__name__,))
        view.failed, view.failed_when = problem, _case()
        view.busy = ""

    threading.Thread(target=body, name="vh-shared-task", daemon=True).start()


# --- with the app -----------------------------------------------------------------------------------------------------

def open_folder() -> None:
    """At the start, before anything else may change the data. Whatever is wrong with the folder: the app starts."""
    global kept, view, _seen_files, _written, _checked, _eager, _fetched, _owed, _tries, _next_try, handed_over
    commands.write_guard = _guard
    kept, view = _load(), View()
    _seen_files, _written, _checked, _fetched, _eager = (), "", "", "", ""
    _owed, _tries, _next_try, handed_over = False, 0, 0.0, True
    _halves.clear()
    _notes.clear()
    _unreadable.clear()
    _stop.clear()
    picked = settings().shared_dir
    if not kept.folder or picked is None:
        return
    if kept.joining and not kept.adopting:  # switched off before anything was taken over: as if not asked for
        _forget()
        return
    try:
        if str(picked) != kept.picked and not _moved(picked):
            _forget()
            return
        view.mode, _eager = "reading", folder.now()
        with _turn:
            look()
    except Exception as exc:
        log.exception("the shared folder could not be opened")
        view.mode, view.reason = "reading", view.reason or "arriving"
        view.problem = ("shared_folder_failed", (type(exc).__name__,))


def _moved(picked: Path) -> bool:
    """Another folder was picked: the same club at a new place or with a new drive letter. False: another club's."""
    try:
        root = chosen()
        if str(root) != kept.folder and not _same_club(root):
            return False
    except (CommandError, OSError):  # not there right now
        return True
    kept.folder, kept.picked = str(root), str(picked)
    _save()
    return True


def _same_club(root: Path) -> bool:
    """Also an empty folder: after OneDrive was set up anew its files arrive later. The page says that it is empty."""
    if not root.is_dir():
        return True
    seen = folder.look(root)
    return not seen.states or kept.base in seen.states or any(kept.base in s.ancestors for s in seen.states.values())


def follow() -> None:
    """Look at the folder every minute from now on."""
    global _thread

    def body() -> None:
        _step_back()
        while not _stop.wait(SOON_SECONDS if _eager and view.mode == "reading" else LOOK_SECONDS):
            if view.mode == "off" or not _turn.acquire(blocking=False):
                continue
            try:
                look()
            except Exception:
                log.exception("looking at the shared folder failed")
            finally:
                _turn.release()

    if settings().shared_dir is not None:
        _thread = threading.Thread(target=body, name="vh-shared", daemon=True)
        _thread.start()


def _step_back() -> None:
    """This thread packs and compares while somebody works: it lets the others go first."""
    with contextlib.suppress(Exception):
        if sys.platform == "win32":
            kernel = ctypes.windll.kernel32
            kernel.GetCurrentThread.restype = ctypes.c_void_p
            kernel.SetThreadPriority(ctypes.c_void_p(kernel.GetCurrentThread()), -1)
        elif sys.platform == "linux":  # there every thread has its own; on a Mac it would be the whole program
            os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), 5)


def _last_state() -> bool:
    """Before this computer stops working: what is not in the folder yet. Returns whether the others have it all."""
    try:
        seen = _look_there()
        _resume(seen)
        # with somebody else's state in between nothing is written: the next start asks which one counts
        if _verdict(seen).what in ("same", "empty") and _files_now() != _seen_files:
            publish(seen)
        _sign_off()
        return True
    except Exception as exc:
        log.warning("the last state could not be written into the shared folder: %s", exc)
        return False


def on_closing() -> None:
    """Notes in `handed_over` whether the others have everything that was entered here. A drive that hangs does not
    keep the program open: what could not be written is written at the next start."""
    global handed_over
    _stop.set()
    if view.mode == "off":
        return
    done: list[bool] = []

    def body() -> None:
        with _turn:
            if view.mode == "working":
                backup.wait_for_job(backup.CLOSING_SECONDS)
                done.append(_last_state())
            else:
                done.append(True)

    def reach() -> None:
        with contextlib.suppress(OSError):
            there.append(_root().is_dir())

    there: list[bool] = []
    probe = threading.Thread(target=reach, name="vh-shared-reach", daemon=True)
    probe.start()
    probe.join(REACH_SECONDS)
    if probe.is_alive():
        log.warning("the shared folder does not answer; the last changes stay on this computer for now")
        handed_over = view.mode != "working"
        return
    last = threading.Thread(target=body, name="vh-shared-last", daemon=True)
    last.start()
    last.join(CLOSE_SECONDS)
    handed_over = bool(done and done[0])


_README = {
    "de": ("LIES MICH.txt",
           "Dieser Ordner gehört zu Vereinsheim.\r\n\r\nDie Dokumente in den Jahresordnern sind zum Lesen da. "
           "Änderungen an ihnen macht\r\nVereinsheim rückgängig, neue Dokumente kommen über das Programm "
           "hinein.\r\n\r\n"
           f"Bitte nichts im Ordner „{folder.STATES}“ ändern oder löschen: Dort liegen die\r\nverschlüsselten Daten "
           "des Vereins.\r\n"),
    "en": ("README.txt",
           "This folder belongs to Vereinsheim.\r\n\r\nThe documents in the folders of the years are for reading. "
           "Vereinsheim undoes changes to\r\nthem; new documents come in through the program.\r\n\r\n"
           f"Please change or delete nothing in the folder “{folder.STATES}”: the club's encrypted\r\ndata lies "
           "there.\r\n"),
}
