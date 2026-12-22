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
import hashlib
import json
import logging
import shutil
import socket
import sqlite3
import threading
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import __version__, backup, backupfile, commands, db, localdata, migrations, sqlitefile, worker
from ..backupfile import BackupFileError
from ..commands import CommandError
from ..config import settings
from ..models import AuditLog, Job
from . import folder
from .documents import Checked, Documents, fetch, plan, remove, send
from .folder import Seen, State, Worker

log = logging.getLogger("vereinsheim.shared")

LOOK_SECONDS = 60.0  # how often the folder is looked at
SAY_MINUTES = 5  # how often a computer says that it is still working
QUIET_MINUTES = 2  # a state is written when nothing changed for so long …
LONGEST_MINUTES = 15  # … and at the latest so long after the last one
STALE_MINUTES = 15  # a computer not heard of for so long was probably switched off
CHECK_MINUTES = 60  # how often every document in the folder is looked at

Mode = Literal["off", "working", "reading"]
# why this computer only reads: another one works | nobody works, it may begin | the folder cannot be reached | the
# newest state is still coming | two states | the key does not fit | made by a newer version | the folder is empty
Reason = Literal["", "busy", "free", "offline", "arriving", "conflict", "key", "too_new", "empty"]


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
    failed: tuple[str, tuple[Any, ...]] | None = None  # of the last task
    unreachable: bool = False  # while working: the folder is not there, states wait
    other: Worker | None = None
    choices: list[State] = field(default_factory=list)
    own_choice: bool = False  # this computer's data is one of the choices
    waiting: int = 0  # documents that have not arrived yet
    replaced: int = 0  # how often another computer's state replaced the data since the start


kept = Kept()
view = View()
_since = ""  # when this computer began to work
_said = ""  # when it last said so
_written = ""  # when it last wrote a state
_checked = ""  # when every document was last looked at
_seen_files: tuple[Any, ...] = ()  # size and time of the database files at the last comparison
_eager = False  # just opened: begin to work as soon as nobody else does and the newest state is here
_turn = threading.RLock()  # one look or task at a time
_stop = threading.Event()
_thread: threading.Thread | None = None


def _save() -> None:
    _write("shared.json", json.dumps(asdict(kept), ensure_ascii=False, indent=1))


def documents() -> Documents:
    return Documents.load(_file("shared-documents.json"))


def _ago(at: str, minutes: float) -> bool:
    """Whether that is longer ago (also when nothing is noted)."""
    try:
        return datetime.now(UTC) - datetime.fromisoformat(at) > timedelta(minutes=minutes)
    except ValueError:
        return True


def stale(w: Worker) -> bool:
    return _ago(w.seen, STALE_MINUTES)


# --- the guard: a computer that only reads changes nothing ------------------------------------------------------------

# they change nothing of the club's data: the folder itself, this computer's password, its own backups
_ALWAYS = {"local_password", "backup_run", "backup_keep", "backup_delete", "backup_test", "backup_file",
           "backup_download_prepare", "backup_download_get"}
_NO_CHANGE = {"sign_in", "sign_in_failed", *_ALWAYS}


def may_write() -> bool:
    return view.mode != "reading"


def _guard(cmd: commands.Command) -> None:
    if view.mode == "reading" and cmd.name not in _ALWAYS and not cmd.name.startswith("shared_"):
        if view.reason == "busy" and view.other:
            raise CommandError("shared_busy_elsewhere", 409, view.other.computer)
        raise CommandError("shared_reading", 409)


# --- comparing --------------------------------------------------------------------------------------------------------

def content_of(database: Path) -> str:
    """A hash of everything in the database but the sign-ins of this computer. `database` is a copy nobody writes."""
    sha = hashlib.sha256()
    conn = sqlite3.connect(sqlitefile.uri(database, "mode=ro&immutable=1"), uri=True)
    try:
        tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE "
                                             "'sqlite_%' AND name <> 'admin_session' ORDER BY name")]
        for table in tables:
            sha.update(f"\n{table}\n".encode())
            for row in conn.execute(f'SELECT * FROM "{table}" ORDER BY rowid'):  # noqa: S608 (from sqlite_master)
                sha.update(repr(row).encode())
    finally:
        conn.close()
    return sha.hexdigest()


def newest_entry(s: Session) -> list[Any]:
    row = s.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(1)).first()
    return [row.id, row.at, row.command] if row else [0, "", ""]


def changed_here(s: Session, since: Kept) -> bool:
    """Whether somebody changed the club's data on this computer after the state it comes from. What the daily jobs do
    by themselves does not count: the other computer's do the same."""
    number, at, command = since.audit
    if number:
        row = s.get(AuditLog, number)
        if row is None or [row.at, row.command] != [at, command]:
            return True  # another database altogether: a backup was restored
    for name, actor in s.execute(select(AuditLog.command, AuditLog.actor).where(AuditLog.id > number)):
        known = commands.REGISTRY.get(name)
        if actor != "system" and name not in _NO_CHANGE and not name.startswith("shared_") \
                and not (known and not known.write):
            return True
    # messages go out after the command that sent them
    return bool(s.scalar(select(func.count()).select_from(Job).where(Job.status.in_(("done", "failed", "cancelled")),
                                                                    Job.finished_at > since.at)))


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


# --- writing a state --------------------------------------------------------------------------------------------------

def publish(seen: Seen, *, force: bool = False, discarded: tuple[State, ...] = (), look_at_all: bool = False) -> bool:
    """Write this computer's data as a new state that comes from its base and every newest state in the folder; the
    caller decided that it may. Returns whether there was anything to write."""
    global _seen_files, _written, _checked
    root, cfg = _root(), settings()
    key = backup.passphrase()
    scratch = backup.scratch_folder() / f"shared-{uuid.uuid4().hex[:8]}"
    with backup.folder_lock():
        scratch.mkdir(mode=0o700)
        try:
            files_now = _files_now()
            snap, listed, archive = scratch / "db.sqlite3", scratch / "documents.json", scratch / "state"
            backupfile.snapshot(cfg.db_path, snap)
            backup.drop_temporary(snap)
            content = content_of(snap)
            before = documents()
            conn = sqlite3.connect(sqlitefile.uri(snap, "mode=ro"), uri=True)
            try:
                docs = plan(conn, before)
                fresh = content != kept.content or force or docs.paths != before.paths
                if fresh or look_at_all:
                    send(root, conn, docs, cfg.data_dir / "files", Checked(_file("shared-checked.json")),
                         skip=None if look_at_all else before.paths)
                    if look_at_all:
                        _checked = folder.now()
                newest = conn.execute("SELECT id, at, command FROM audit_log ORDER BY id DESC LIMIT 1").fetchone()
            finally:
                conn.close()
            if not fresh:
                _seen_files = files_now
                folder.prune(root, seen)
                if before.gone:
                    before.gone = remove(root, before.gone)
                    _write("shared-documents.json", before.dump())
                return False
            listed.write_text(docs.dump(), encoding="utf-8")
            version, _ = backupfile.check_database(snap)
            manifest = backupfile.Manifest(app_version=__version__, schema_version=version, created_at=folder.now(),
                                           data_key_probe=backup.probe(), data_key=",".join(cfg.data_keys))
            with backupfile.private_file(archive) as raw:
                sink = backupfile.EncryptingWriter(raw, key)
                backupfile.write_archive(sink, snap, scratch / "none", manifest, extra={"db/documents.json": listed})  # type: ignore[arg-type]
                sink.close()
            heads = seen.heads
            ancestors = [x for x in dict.fromkeys(
                [kept.base, *(h.id for h in heads), *kept.ancestors, *(a for h in heads for a in h.ancestors)]) if x]
            own = {kept.base, *kept.ancestors}
            lost = [x for d in discarded for x in (d.id, *d.ancestors) if x not in own]
            state = State(id=folder.new_id(), number=max(seen.top, kept.number) + 1,
                          ancestors=tuple(ancestors[: folder.ANCESTORS]),
                          discarded=tuple([*lost, *kept.discarded][: folder.ANCESTORS]),
                          at=folder.now(), computer=kept.computer, computer_id=kept.computer_id,
                          sha256=backupfile.sha256_of(archive), size=archive.stat().st_size, schema_version=version)
            kept.writing = {"base": state.id, "ancestors": list(state.ancestors),
                            "discarded": list(state.discarded), "number": state.number,
                            "at": state.at, "by": state.computer, "content": content,
                            "audit": list(newest or (0, "", ""))}
            _save()
            folder.write_state(root, state, archive)
            _settle(kept.writing)
            seen.states[state.id] = state
            _seen_files, _written = files_now, folder.now()
            docs.gone = remove(root, docs.gone)
            _write("shared-documents.json", docs.dump())
            folder.prune(root, seen)
            return True
        finally:
            shutil.rmtree(scratch, ignore_errors=True)


def _settle(fields: dict[str, Any]) -> None:
    for name, value in fields.items():
        setattr(kept, name, value)
    kept.writing, kept.adopting = None, ""
    _save()


# --- taking a state over ----------------------------------------------------------------------------------------------

class Arriving(Exception):
    """The state is not here completely."""


def adopt(state: State, passphrase: str = "", *, keep: bool) -> None:
    """Replace this computer's data with a state of the folder. `keep`: back it up first, for it is in no state."""
    root, cfg = _root(), settings()
    if state.schema_version > len(migrations.MIGRATIONS):
        raise CommandError("shared_too_new", 409, state.computer)
    archive = folder.archive_of(root, state)
    key = passphrase or backup.passphrase()
    with backup.folder_lock():
        if backupfile.sha256_of(archive) != state.sha256:
            raise Arriving
        scratch = backup.scratch_folder() / f"shared-{uuid.uuid4().hex[:8]}"
        try:
            manifest = backup.unpack(archive, key, scratch)
            new_db = scratch / backupfile.DB_NAME
            localdata.add_keys(cfg.data_dir, [k for k in manifest.data_key.split(",") if k])
            settings.cache_clear()
            if keep:
                backup.make_backup("before-restore", key, keep=True)
            docs = Documents.load(scratch / "db" / "documents.json")
            view.waiting = _fetch(new_db, docs)
            before = _locations(cfg.db_path)
            kept.adopting = state.id
            _save()
            backup.copy_db(new_db, cfg.db_path)
            db.open_db(cfg.db_path)
            for location in before - _locations(cfg.db_path):
                (cfg.data_dir / "files" / location).unlink(missing_ok=True)
            _write("shared-documents.json", docs.dump())
            _note_base(state, scratch)
            view.replaced += 1
        finally:
            shutil.rmtree(scratch, ignore_errors=True)


def _note_base(state: State, scratch: Path) -> None:
    snap = scratch / "after.sqlite3"
    backupfile.snapshot(settings().db_path, snap)
    backup.drop_temporary(snap)
    with db.session() as s:
        audit = newest_entry(s)
    _settle({"base": state.id, "ancestors": list(state.ancestors), "discarded": list(state.discarded),
             "number": state.number, "at": state.at,
             "by": state.computer, "content": content_of(snap), "audit": audit})


def _locations(database: Path) -> set[str]:
    conn = sqlite3.connect(sqlitefile.uri(database, "mode=ro"), uri=True)
    try:
        return {r[0] for r in conn.execute("SELECT location FROM stored_file WHERE store = 'folder'")}
    finally:
        conn.close()


def _fetch(database: Path, docs: Documents) -> int:
    conn = sqlite3.connect(sqlitefile.uri(database, "mode=ro"), uri=True)
    try:
        checked = Checked(_file("shared-checked.json"))
        waiting = fetch(_root(), conn, docs, settings().data_dir / "files", checked)
        checked.save(set(docs.paths.values()))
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
    global _since, _said, _eager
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
    _since, _said, _eager = since, now, False
    was = view.mode
    view.mode, view.reason, view.other, view.choices, view.own_choice = "working", "", None, [], False
    if was == "reading":
        worker.recover()
        worker.start()


def _only_read(reason: Reason, other: Worker | None = None) -> None:
    """Stop working: no change and no background job from here on."""
    was = view.mode
    view.mode, view.reason, view.other = "reading", reason, other
    view.choices, view.own_choice = [], False
    if was != "reading":
        with db.session(write=True) as s:  # a change that is being written comes first
            s.scalar(select(func.count()).select_from(AuditLog))
        worker.shutdown()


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
            kept.writing = None
            _save()


def look() -> None:
    """One look at the folder and what follows from it."""
    view.problem = None
    try:
        seen = folder.look(_root())
        others = _others()
    except OSError:
        if view.mode == "working":
            view.unreachable = True
        else:
            _only_read("offline")
        return
    view.unreachable = False
    try:
        _resume(seen)
        if view.mode == "working":
            _look_working(seen, others)
        else:
            _look_reading(seen, others)
    except Arriving:
        _only_read("arriving", others[0] if others else None)
    except BackupFileError as exc:
        _only_read("key" if exc.code == "backup_wrong_key" else "arriving")
    except CommandError as exc:
        if exc.code == "backup_busy":  # at the next look
            if view.mode != "working":
                _only_read(view.reason or "arriving")
            return
        if exc.code in ("shared_too_new", "backup_too_new"):
            _only_read("too_new")
        elif view.mode != "working":
            _only_read(view.reason or "arriving")
        view.problem = (exc.code, exc.args_)
    except OSError as exc:
        log.warning("shared folder: %s", exc)
        view.unreachable = view.mode == "working"
        if view.mode != "working":
            _only_read("offline")


def _follow(verdict: Verdict) -> bool:
    """Take the newest state over or ask which one counts; False when it is up to the person now."""
    if verdict.what == "adopt":
        adopt(verdict.states[0], keep=_missed(verdict.states[0]))
        return True
    if verdict.what == "conflict":
        with db.session() as s:
            here = changed_here(s, kept)
        _only_read("conflict")
        view.choices = list(verdict.states)
        view.own_choice = here or kept.base in {h.id for h in folder.look(_root()).heads}
        return False
    return True


def _look_working(seen: Seen, others: list[Worker]) -> None:
    global _said
    overruled = next((w for w in others if w.since > _since), None)
    if overruled:
        _only_read("busy", overruled)
    verdict = _verdict(seen)
    if verdict.what == "same" or (verdict.what == "empty" and kept.base):
        due = _files_now() != _seen_files and (overruled or _quiet() or _ago(_written, LONGEST_MINUTES))
        every = _ago(_checked, CHECK_MINUTES)
        if due or every or verdict.what == "empty":
            publish(seen, force=verdict.what == "empty", look_at_all=every)
    elif verdict.what != "arriving":
        if not _follow(verdict):
            _sign_off()
            return
    if overruled:
        _sign_off()
    elif _ago(_said, SAY_MINUTES):
        folder.say_working(_root(), kept.computer, kept.computer_id, _since)
        _said = folder.now()
    if view.waiting:
        view.waiting = _fetch(settings().db_path, documents())


def _quiet() -> bool:
    newest = max(_files_now()[1::2])
    return datetime.now(UTC).timestamp() - newest / 1e9 > QUIET_MINUTES * 60


def _look_reading(seen: Seen, others: list[Worker]) -> None:
    global _eager
    if kept.adopting and kept.adopting in seen.states:
        # switched off while the data was being replaced: it was backed up before if it had to be
        adopt(seen.states[kept.adopting], keep=False)
    verdict = _verdict(seen)
    if not _follow(verdict):
        _eager = False
        return
    other = others[0] if others else None
    if verdict.what in ("arriving", "empty"):
        _only_read(verdict.what, other)
    elif other:
        _eager = False
        _only_read("busy", other)
    elif _eager:
        _begin_work()
    else:
        _only_read("free")
    if view.waiting:
        view.waiting = _fetch(settings().db_path, documents())


# --- what a person asks for (admin.py) --------------------------------------------------------------------------------

def start(computer: str, readable: bool, lang: str) -> None:
    """Share this computer's data through the chosen folder, which holds no club yet."""
    root = chosen()
    root.mkdir(parents=True, exist_ok=True)
    seen = folder.look(root)
    if seen.states or seen.arriving:
        raise CommandError("shared_not_empty", 409)
    _enter(root, computer)
    _write("shared-documents.json", Documents(readable=readable, lang=lang).dump())
    try:
        publish(seen, force=True, look_at_all=True)
    except BaseException:
        _forget()
        raise
    folder.put(root, root / _README[lang][0], _README[lang][1].encode())
    _begin_work()


def join(computer: str, passphrase: str) -> None:
    """Take the club of the chosen folder over. What was on this computer is backed up when anybody worked with it."""
    global _eager
    root = Path(kept.folder) if kept.folder else chosen()
    seen = folder.look(root)
    if seen.arriving or not seen.heads:
        raise CommandError("shared_not_arrived", 409)
    first = not kept.folder
    if first:
        _enter(root, computer)
        _only_read("arriving")
    try:
        newest = seen.heads[0]
        adopt(newest, passphrase, keep=_missed(newest))
    except BaseException as exc:
        if first and not kept.adopting:
            _stop_sharing()
        if isinstance(exc, Arriving):
            raise CommandError("shared_not_arrived", 409) from exc
        raise
    _eager = True
    look()


def take() -> None:
    """Work here from now on, whoever else says to be working."""
    try:
        seen = folder.look(_root())
        verdict = _verdict(seen)
    except OSError:  # work without the folder; what comes of it is judged when it is back
        _begin_work(alone=True)
        return
    if verdict.what == "arriving":  # with the newest one that is here
        with db.session() as s:
            verdict = decide(kept.base, kept.ancestors, changed_here(s, kept), Seen(seen.states, False, seen.top))
    if not _follow(verdict):
        raise CommandError("shared_choose_first", 409)
    _begin_work(alone=True)


def release() -> None:
    """Let the others work; this computer goes on reading."""
    _only_read("free")
    if not _last_state():
        _begin_work()
        raise CommandError("shared_not_released", 409)


def choose(state_id: str) -> None:
    """Of two states one counts from now on; the other stays as a backup where it was made."""
    seen = folder.look(_root())
    heads = seen.heads
    others = tuple(h for h in heads if h.id != kept.base)
    if state_id:
        chosen_one = next((h for h in heads if h.id == state_id), None)
        if chosen_one is None:
            raise CommandError("shared_changed", 409)
        adopt(chosen_one, keep=_missed(chosen_one))
        others = tuple(h for h in heads if h is not chosen_one)
    if others:
        publish(seen, force=True, discarded=others)
    _begin_work(alone=True)


def change(computer: str, readable: bool) -> None:
    """The computer's name, and whether documents lie readable in the folder."""
    kept.computer = computer
    _save()
    docs = documents()
    if docs.readable != readable:
        docs.readable = readable
        _write("shared-documents.json", docs.dump())
        seen = folder.look(_root())
        if _verdict(seen).what != "same":
            raise CommandError("shared_changed", 409)
        publish(seen, force=True)


def leave() -> None:
    """This computer keeps its data and goes on alone; the folder stays as it is."""
    if view.mode == "working":
        _last_state()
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
    global kept
    kept = Kept(left=kept.folder if left else "", computer=kept.computer, computer_id=kept.computer_id)
    _save()
    for name in ("shared-documents.json", "shared-checked.json"):
        _file(name).unlink(missing_ok=True)
    view.mode, view.reason, view.other, view.choices, view.waiting = "off", "", None, [], 0


def chosen() -> Path:
    """The folder picked in the window's menu, as it is used."""
    picked = settings().shared_dir
    if picked is None:
        raise CommandError("shared_no_folder", 409)
    if not picked.is_dir():
        raise CommandError("shared_offline", 409, str(picked))
    root, data = folder.root_of(picked).resolve(), settings().data_dir.resolve()
    if root.is_relative_to(data) or data.is_relative_to(root):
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
        except CommandError as exc:
            problem = (exc.code, exc.args_)
        except BackupFileError as exc:
            problem = ("shared_wrong_key" if exc.code == "backup_wrong_key" else exc.code, ())
        except OSError as exc:
            log.exception("shared folder: %s failed", what)
            problem = ("shared_folder_failed", (exc.strerror or type(exc).__name__,))
        except Exception as exc:
            log.exception("shared folder: %s failed", what)
            problem = ("shared_folder_failed", (type(exc).__name__,))
        view.failed = problem
        view.busy = ""

    threading.Thread(target=body, name="vh-shared-task", daemon=True).start()


# --- with the app -----------------------------------------------------------------------------------------------------

def open_folder() -> None:
    """At the start, before anything else may change the data."""
    global kept, view, _seen_files, _written, _checked, _eager
    commands.write_guard = _guard
    kept, view = _load(), View()
    _seen_files, _written, _checked = (), "", ""
    _stop.clear()
    picked = settings().shared_dir
    if not kept.folder or picked is None:
        return
    if str(picked) != kept.picked:
        with contextlib.suppress(CommandError):  # not there right now
            root = chosen()
            if str(root) != kept.folder and not _same_club(root):  # another club's folder, or an empty one
                _forget()
                return
            kept.folder, kept.picked = str(root), str(picked)  # moved, or another drive letter
            _save()
    view.mode, _eager = "reading", True
    with _turn:
        look()


def _same_club(root: Path) -> bool:
    try:
        states = folder.look(root).states
    except OSError:
        return False
    return kept.base in states or any(kept.base in s.ancestors for s in states.values())


def follow() -> None:
    """Look at the folder every minute from now on."""
    global _thread

    def body() -> None:
        while not _stop.wait(LOOK_SECONDS):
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


def _last_state() -> bool:
    """Before this computer stops working: what is not in the folder yet. Returns whether the others have it all."""
    try:
        seen = folder.look(_root())
        # with somebody else's state in between nothing is written: the next start asks which one counts
        if _verdict(seen).what in ("same", "empty") and _files_now() != _seen_files:
            publish(seen)
        _sign_off()
    except (OSError, CommandError) as exc:
        log.warning("the last state could not be written into the shared folder: %s", exc)
        return False
    return True


def on_closing() -> None:
    _stop.set()
    with _turn:
        if view.mode == "working":
            backup.wait_for_job(backup.CLOSING_SECONDS)
            _last_state()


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
