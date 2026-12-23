"""Backups (Kristian, 2026-12-20: "Backup-Möglichkeit. Alle Einstellungen, alle Daten so exportiert zum direkten
Download oder optional in ein Git-Repo." and "Dazu noch regelmäßige Backups auf dem Server. Ebenso regelmäßig aufs
Repo."). Only accounts with the backup role may use any of it ("Nein, nur Rolle Sicherung"; roles.py).

- **Server folder** (`VH_BACKUP_DIR`, default <data>/backups; may be a mounted NAS path, which is never created when
  it is missing): every night from the set hour (club time) an encrypted backup (`backupfile.py`), a test restore of
  it, and, only when that passed, the clean-up: kept are the newest passed backup of each of the last 14 days with a
  backup and of each of the last 12 months ("Täglich, 14 Tage + 12 Monate"), backups made by hand for 30 days, and
  every backup marked "keep" (the one made before a restore is). Beside each backup a small JSON file with what the
  list shows. A failed night is tried again on the next hourly wake (`jobs.py` asks `tick`).
- **Git repository** (optional, `backupgit.py`): after the nightly backup the folder's backups are pushed.
- **Download**: encrypted, or (Kristian: "Download wahlweise offen") unencrypted, or as a readable export (CSV per
  table in a zip) or all documents, decrypted (`docexport.py`). Each is
  built by a background job into <data>/.tmp (files only the app may read) and fetched once.
- **Restore**: from an encrypted backup in the folder (command) or any backup file (`python -m app.cli restore`).

Scratch data (snapshots, unpacked restores, downloads) lives in <data>/.tmp, never in the backup folder; only the
finished encrypted file is moved there. The state of the runs lives in the data folder (`backup-state.json`,
`backup-repo.json`), so it survives a restore and an unmounted NAS. The backup key (passphrase) is stored encrypted
with the data key so the night can use it; the person who sets it keeps it outside the server too. One job at a time
(an in-process lock and a file lock in the data folder, which keeps a command-line run and the app apart).
"""

import contextlib
import csv
import errno
import io
import json
import logging
import os
import re
import secrets
import shutil
import sqlite3
import threading
import time
import uuid
import zipfile
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated, Any, Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import (
    __version__,
    backupfile,
    backupgit,
    crypto,
    db,
    docexport,
    filestore,
    keyrotation,
    localdata,
    migrations,
    sheets,
    sqlitefile,
    worker,
)
from . import settings as club_settings
from .backupfile import BackupFileError
from .commands import CommandError, Context, FileResult, NotFound, audit, command
from .config import settings
from .i18n import message
from .models import AuditLog, StoredFile, utcnow
from .schemas import Empty, In, Ok, Out

log = logging.getLogger("vereinsheim")

TAG = "backup"
MIN_KEY = 12
PROBE = "vereinsheim data key probe"
NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,120}\.vhbak$")
KINDS = ("nightly", "manual", "before-restore", "copied")
MANUAL_DAYS = 30  # backups made by hand stay at least this long
OVERDUE_DAYS = 2  # the app warns every administrator when the last good backup is older
CLOSING_SECONDS = 240  # how long closing the desktop app waits for a job (desktop/src-tauri/src/server.rs: longer)
RETRY_MINUTES = 55  # a failed night is tried again at the next hourly wake
DOWNLOAD_HOURS = 1  # a prepared download not fetched is removed after this


def _nice() -> int:
    try:
        return int(os.environ.get("VH_WORKER_NICE", "10"))
    except ValueError:
        return 10


# --- stored settings --------------------------------------------------------------------------------------------------

class BackupConfig(BaseModel):
    """Settings of the backups (stored setting "backup"; the secrets in it are encrypted with the data key)."""

    key_enc: str = ""  # the backup passphrase
    key_set_at: str = ""
    nightly: bool = True
    hour: int = 2  # club time
    keep_daily: int = 14
    keep_monthly: int = 12
    repo_url: str = ""
    repo_branch: str = "vereinsheim-backup"
    repo_auth: Literal["ssh", "https"] = "ssh"  # follows the address
    repo_user: str = ""
    repo_token_enc: str = ""
    ssh_private_enc: str = ""
    ssh_public: str = ""
    repo_nightly: bool = True


def load_config(s: Session) -> BackupConfig:
    return club_settings.load(s, "backup", BackupConfig)


def _read_config() -> BackupConfig:
    with db.session() as s:
        return load_config(s)


def _secret(token: str) -> str:
    try:
        return crypto.decrypt(token)
    except crypto.InvalidToken as exc:
        raise CommandError("data_key_wrong", 500) from exc


def passphrase() -> str:
    """The backup key in clear text."""
    cfg = _read_config()
    if not cfg.key_enc:
        raise CommandError("backup_no_key", 409)
    return _secret(cfg.key_enc)


def _target(cfg: BackupConfig) -> backupgit.Target:
    kind = backupgit.url_kind(cfg.repo_url, settings().dev)
    if not cfg.repo_url or kind is None:
        raise CommandError("repo_not_set", 409)
    if kind == "ssh" and not cfg.ssh_private_enc:
        raise CommandError("repo_no_ssh_key", 409)
    return backupgit.Target(url=cfg.repo_url, branch=cfg.repo_branch, auth=kind, user=cfg.repo_user,
                            token=_secret(cfg.repo_token_enc), ssh_private=_secret(cfg.ssh_private_enc))


# --- places -----------------------------------------------------------------------------------------------------------

def folder() -> Path:
    return settings().backup_dir


def ensure_folder() -> Path:
    """The backup folder, for writing. A folder named in VH_BACKUP_DIR is never made here: missing, it is most likely
    a NAS that is not mounted, and backups written beside the mount point would fill the server's own disk."""
    path = folder()
    if not path.is_dir():
        if settings().backup_dir_env is not None:
            raise CommandError("backup_dir_missing", 409, str(path))
        path.mkdir(parents=True, exist_ok=True)
    return path


def scratch_folder() -> Path:
    path = settings().data_dir / ".tmp"
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    return path


def _ssh_dir() -> Path:
    return settings().data_dir / ".ssh"


def _state_file() -> Path:
    return settings().data_dir / "backup-state.json"


def _repo_state_file() -> Path:
    return settings().data_dir / "backup-repo.json"


def read_state() -> dict[str, Any]:
    try:
        data = json.loads(_state_file().read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{uuid.uuid4().hex[:6]}.tmp")
    tmp.write_text(json.dumps(data, indent=1))
    tmp.replace(path)


_STATE_LOCK = threading.Lock()


def _update_state(**changes: Any) -> None:
    with _STATE_LOCK:
        state = read_state()
        state.update(changes)
        _write_json(_state_file(), state)


def _result(code: str, *args: Any, ok: bool = True, **extra: Any) -> dict[str, Any]:
    return {"at": utcnow(), "ok": ok, "code": code, "args": [str(a) for a in args], **extra}


# --- the list ---------------------------------------------------------------------------------------------------------

def _parse_time(text: Any) -> datetime:
    try:
        at = datetime.fromisoformat(str(text))
    except (TypeError, ValueError):
        return datetime.fromtimestamp(0, UTC)
    return at if at.tzinfo else at.replace(tzinfo=UTC)


@dataclass
class Info:
    name: str
    path: Path
    created_at: str
    size: int
    kind: str
    keep: bool
    key_set_at: str
    schema_version: int
    test: dict[str, Any] | None
    encrypted: bool

    def created(self, tz: ZoneInfo) -> datetime:
        return _parse_time(self.created_at).astimezone(tz)


def _sidecar(path: Path) -> Path:
    return path.with_name(path.name + ".json")


def _info(path: Path) -> Info:
    try:
        meta = json.loads(_sidecar(path).read_text())
        if not isinstance(meta, dict):
            meta = {}
    except (OSError, ValueError):
        meta = {}
    stat = path.stat()
    created = str(meta.get("created_at") or "")
    if _parse_time(created).year < 2000:  # missing or unreadable: the file's time
        created = datetime.fromtimestamp(stat.st_mtime, UTC).replace(microsecond=0).isoformat()
    test = meta.get("test") if isinstance(meta.get("test"), dict) else None
    try:
        schema = int(meta.get("schema_version", 0))
    except (TypeError, ValueError):
        schema = 0
    kind = meta.get("kind")
    return Info(name=path.name, path=path, created_at=created, size=stat.st_size,
                kind=kind if kind in KINDS else "copied", keep=bool(meta.get("keep", False)),
                key_set_at=str(meta.get("key_set_at", "")), schema_version=schema, test=test,
                encrypted=backupfile.is_encrypted(path))


def _set_meta(path: Path, **changes: Any) -> None:
    side = _sidecar(path)
    try:
        meta = json.loads(side.read_text())
        if not isinstance(meta, dict):
            raise ValueError
    except (OSError, ValueError):
        meta = {"kind": "copied", "created_at": _info(path).created_at}
    meta.update(changes)
    _write_json(side, meta)


def backups() -> list[Info]:
    """The backups in the folder, newest first (links are not followed)."""
    root = folder()
    if not root.is_dir():
        return []
    found = []
    for p in root.iterdir():
        if NAME.match(p.name) and not p.is_symlink() and p.is_file():
            with contextlib.suppress(OSError):
                found.append(_info(p))
    return sorted(found, key=lambda i: (i.created_at, i.name), reverse=True)


def _find(name: str) -> Path:
    if not NAME.match(name):
        raise NotFound()
    path = folder() / name
    if path.is_symlink() or not path.is_file():
        raise NotFound()
    return path


def select_keep(items: list[tuple[str, datetime, bool, bool]], daily: int, monthly: int) -> set[str]:
    """Names to keep of (name, local creation time, marked keep, test passed): the newest passed backup of each of
    the last `daily` days that have one, the newest passed of each of the last `monthly` months, every marked one."""
    keep = {name for name, _, pinned, _ in items if pinned}
    newest = sorted((i for i in items if i[3]), key=lambda i: i[1], reverse=True)
    for size, key in ((daily, lambda t: t.date()), (monthly, lambda t: (t.year, t.month))):
        seen: list[object] = []
        for name, at, _, _ in newest:
            k = key(at)
            if k in seen:
                continue
            if len(seen) >= size:
                break
            seen.append(k)
            keep.add(name)
    return keep


def prune(cfg: BackupConfig) -> list[str]:
    """Delete what the retention does not keep. Only Vereinsheim's own nightly and manual backups are pruned (manual
    ones not before MANUAL_DAYS); files copied in by hand and backups marked "keep" stay."""
    tz = ZoneInfo(settings().timezone)
    now = datetime.now(tz)
    own = [i for i in backups() if i.kind in ("nightly", "manual")]
    items = [(i.name, i.created(tz),
              i.keep or (i.kind == "manual" and now - i.created(tz) < timedelta(days=MANUAL_DAYS)),
              bool(i.test and i.test.get("ok"))) for i in own]
    keep = select_keep(items, cfg.keep_daily, cfg.keep_monthly)
    gone = []
    for i in own:
        if i.name not in keep:
            i.path.unlink(missing_ok=True)
            _sidecar(i.path).unlink(missing_ok=True)
            gone.append(i.name)
    # sidecars whose backup is gone (a crash between writing the two) and half-moved files
    for p in folder().iterdir():
        with contextlib.suppress(OSError):
            old = time.time() - p.stat().st_mtime > 86400
            if p.name.endswith(".vhbak.json") and not p.with_name(p.name[:-5]).exists() and old:
                p.unlink(missing_ok=True)
            elif p.name.startswith(".") and p.name.endswith(".partial") and old:
                p.unlink(missing_ok=True)
    return gone


# --- one job at a time ------------------------------------------------------------------------------------------------

class Job(BaseModel):
    kind: str = ""  # backup | test | push | restore | download
    running: bool = False
    started_at: str = ""
    finished_at: str = ""
    phase: str = ""  # snapshot | files | test | prune | push | restore | export | documents
    done: int = 0
    total: int = 0
    ok: bool = True
    code: str = ""
    args: list[str] = []
    name: str = ""
    download: str = ""  # a prepared download: its name under /backup/downloads/


_JOB = Job()
_JOB_LOCK = threading.Lock()


def _lock_path() -> Path:
    return settings().data_dir / ".backup.lock"


_IN_PROCESS = threading.Lock()
PATIENCE = 5.0  # seconds to wait for the folder: files being turned over give it free every second


@contextlib.contextmanager
def _folder_lock(patience: float | None = None) -> Iterator[None]:
    """One at a time, also of what is no job (app/shared), and also where the system has no file locks."""
    end = time.monotonic() + (PATIENCE if patience is None else patience)
    if not _IN_PROCESS.acquire(timeout=max(end - time.monotonic(), 0)):
        raise CommandError("backup_busy", 409)
    try:
        with _file_lock(end):
            yield
    finally:
        _IN_PROCESS.release()


@contextlib.contextmanager
def _file_lock(end: float = 0.0) -> Iterator[None]:
    """Keeps a command-line run and the app (or two app processes) from working at once. The lock file lives in the
    data folder (an unmounted NAS must not stop the lock). Only "would block" means busy."""
    path = _lock_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        try:
            import fcntl
        except ImportError:  # not on Linux: only the in-process lock
            yield
            return
        while True:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError as exc:
                if exc.errno not in (errno.EWOULDBLOCK, errno.EAGAIN, errno.EACCES):
                    raise
                if time.monotonic() >= end:
                    raise CommandError("backup_busy", 409) from exc
            time.sleep(0.05)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def folder_lock() -> contextlib.AbstractContextManager[None]:
    """The lock of the backup folder, for others that replace the data underneath (the demo's reset)."""
    return _folder_lock()


def current_job() -> Job:
    return _JOB


def forget_job() -> None:
    """Forget the last job's result (the demo's reset: it was about the old club)."""
    global _JOB
    with _JOB_LOCK:
        if not _JOB.running:
            _JOB = Job()


def _progress(phase: str, total: int = 0) -> Callable[[int], None]:
    job = _JOB
    job.phase, job.done, job.total = phase, 0, total

    def report(done: int) -> None:
        job.done = min(done, job.total) if job.total else done

    return report


def start_job(kind: str, work: Callable[[], dict[str, Any]], wait: bool = False) -> Job:
    """Run `work` in a background thread (one job at a time); it returns the result dict for the job."""
    global _JOB
    with _JOB_LOCK:
        if _JOB.running:
            raise CommandError("backup_busy", 409)
        _JOB = Job(kind=kind, running=True, started_at=utcnow())
        job = _JOB

    def body() -> None:
        with contextlib.suppress(OSError, AttributeError):
            os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), _nice())  # clicks before background work
        try:
            with _folder_lock():
                result = work()
        except CommandError as exc:
            result = _result(exc.code, *exc.args_, ok=False)
        except BackupFileError as exc:
            result = _result(exc.code, ok=False)
        except Exception as exc:  # recorded for the page; the log has the trace
            log.exception("backup job %s failed", kind)
            result = _result("backup_failed", type(exc).__name__, ok=False)
        job.ok, job.code, job.args = bool(result["ok"]), result["code"], result["args"]
        job.name = str(result.get("name", ""))
        job.download = str(result.get("download", ""))
        job.finished_at = utcnow()
        job.running = False
        _follow_files()

    thread = threading.Thread(target=body, name=f"vh-backup-{kind}", daemon=True)
    thread.start()
    if wait:
        thread.join()
    return job.model_copy()


def _follow_files() -> None:
    """After a job: turn over the files that could not be while it ran, or that a restore brought the other way."""
    try:
        with db.session() as s:
            waiting = filestore.waiting(s)
        if waiting:
            worker.housekeep_if_running()
    except Exception:
        log.exception("could not look for files to turn over")


def wait_for_job(timeout: float = 120.0) -> Job:
    """Wait until the running job ends (tests and the command line)."""
    end = time.monotonic() + timeout
    while _JOB.running and time.monotonic() < end:
        time.sleep(0.05)
    return _JOB.model_copy()


# --- making a backup --------------------------------------------------------------------------------------------------

def probe() -> str:
    return crypto.encrypt(PROBE)


def probe_fits(token: str, own_keys: str = "") -> bool | None:
    """Whether the data key fits a backup; `own_keys`: the keys the backup brings itself (Manifest.data_key)."""
    if not token:
        return None
    try:
        with crypto.extra_keys(tuple(k for k in own_keys.split(",") if k)):
            return crypto.decrypt(token) == PROBE
    except crypto.InvalidToken:
        return False


def write_backup(out_path: Path, passphrase: str | None, progress: Callable[[str, int], Callable[[int], None]]
                 | None = None) -> backupfile.Manifest:
    """Write a backup of the live data to `out_path` (encrypted with `passphrase`, or a plain tar.gz with None);
    the file is readable by the app only."""
    cfg = settings()
    snap = scratch_folder() / f"snapshot-{uuid.uuid4().hex}.sqlite3"
    try:
        if progress:
            progress("snapshot", 0)
        backupfile.snapshot(cfg.db_path, snap)
        drop_temporary(snap)
        version, _ = backupfile.check_database(snap)
        files_root = cfg.data_dir / "files"
        manifest = backupfile.Manifest(app_version=__version__, schema_version=version, created_at=utcnow(),
                                       data_key_probe=probe(), missing_files=_missing_files(snap, files_root),
                                       data_key=",".join(cfg.data_keys) if cfg.local and passphrase else "")
        total = snap.stat().st_size + _tree_size(files_root)
        report = progress("files", total) if progress else None
        with backupfile.private_file(out_path) as raw:
            sink: Any = backupfile.EncryptingWriter(raw, passphrase) if passphrase else raw
            backupfile.write_archive(sink, snap, files_root, manifest, report)
            if passphrase:
                sink.close()
            raw.flush()
            os.fsync(raw.fileno())
        return manifest
    except BaseException:
        out_path.unlink(missing_ok=True)
        raise
    finally:
        snap.unlink(missing_ok=True)


def drop_temporary(snap: Path) -> None:
    """Prepared downloads (member exports and payment requests, fetched once, deleted within the hour) are not part
    of a backup: their rows go from the snapshot; their files lie in the hidden folder the archive skips."""
    conn = sqlite3.connect(snap)
    try:
        with conn:
            conn.execute("DELETE FROM member_export")
            conn.execute("DELETE FROM fee_request_file")
            conn.execute(f"DELETE FROM stored_file WHERE location LIKE '{filestore.TEMPORARY}/%'")  # noqa: S608
    finally:
        conn.close()


def _tree_size(root: Path) -> int:
    total = 0
    if root.is_dir():
        for dirpath, _, names in os.walk(root):
            for n in names:
                with contextlib.suppress(OSError):
                    total += (Path(dirpath) / n).stat().st_size
    return total


def _missing_files(snap: Path, files_root: Path) -> list[str]:
    """Files the database names (folder store) that are not on disk: reported, so nobody trusts a backup blindly."""
    conn = sqlite3.connect(sqlitefile.uri(snap, "mode=ro"), uri=True)
    try:
        rows = conn.execute("SELECT location FROM stored_file WHERE store = 'folder'").fetchall()
    except sqlite3.DatabaseError:
        rows = []
    finally:
        conn.close()
    return sorted(loc for (loc,) in rows if not (files_root / loc).is_file())


def _new_name(root: Path) -> str:
    stamp = datetime.now(UTC).strftime("%Y-%m-%dT%H%M%SZ")
    name = f"vereinsheim-{stamp}.vhbak"
    n = 1
    while (root / name).exists():
        n += 1
        name = f"vereinsheim-{stamp}-{n}.vhbak"
    return name


def make_backup(kind: str, passphrase: str, key_set_at: str = "", keep: bool = False) -> Path:
    """A new encrypted backup in the folder. Written in the scratch folder; the JSON beside it comes first, then the
    finished file is moved in (across disks when the folder is a NAS) and renamed in one step."""
    root = ensure_folder()
    name = _new_name(root)
    partial = scratch_folder() / (name + ".partial")
    try:
        manifest = write_backup(partial, passphrase, _progress)
        final = root / name
        _write_json(_sidecar(final), {"kind": kind, "created_at": manifest.created_at, "keep": keep,
                                      "key_set_at": key_set_at, "schema_version": manifest.schema_version,
                                      "app_version": manifest.app_version, "sha256": backupfile.sha256_of(partial),
                                      "missing_files": len(manifest.missing_files)})
        moving = root / f".{name}.partial"
        shutil.move(partial, moving)
        moving.replace(final)
        return final
    finally:
        partial.unlink(missing_ok=True)


def test_restore(path: Path, passphrase: str | None, require_encrypted: bool = True) -> dict[str, Any]:
    """Decrypt and unpack a backup into a scratch folder, check every part, open the database and check it."""
    scratch = scratch_folder() / f"restore-test-{uuid.uuid4().hex[:8]}"
    try:
        manifest = backupfile.extract(path, passphrase, scratch, _progress("test", path.stat().st_size),
                                      require_encrypted=require_encrypted)
        version, integrity = backupfile.check_database(scratch / backupfile.DB_NAME)
        if integrity != "ok":
            return _result("backup_test_bad_db", integrity[:200], ok=False)
        if version > len(migrations.MIGRATIONS):
            return _result("backup_too_new", ok=False)
        if migrations.gaps(scratch / backupfile.DB_NAME):
            return _result("backup_too_old", ok=False)
        if probe_fits(manifest.data_key_probe, manifest.data_key) is False:
            return _result("backup_test_key_mismatch", ok=False)
        if manifest.missing_files:
            return _result("backup_test_missing_files", len(manifest.missing_files), ok=False)
        return _result("backup_test_ok", len(manifest.parts) - 1)
    except BackupFileError as exc:
        return _result(exc.code, ok=False)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def push_repo(cfg: BackupConfig, force: bool = False) -> dict[str, Any]:
    try:
        target = _target(cfg)
        files = [i.path for i in backups() if i.encrypted]
        if not files:
            result = _result("repo_nothing", ok=False)
        else:
            report = _progress("push", sum(p.stat().st_size for p in files))
            commit = backupgit.push(target, files, _repo_state_file(), _ssh_dir(), force=force,
                                    progress=lambda done, _total: report(done))
            result = _result("repo_pushed", len(files), commit=commit)
    except backupgit.RepoError as exc:
        result = _result(exc.code, exc.detail, ok=False)
    except CommandError as exc:
        result = _result(exc.code, *exc.args_, ok=False)
    finally:
        backupgit.clean_keys(_ssh_dir())
    _update_state(repo=result)
    return result


def run_backup(kind: str, push: bool) -> dict[str, Any]:
    """A backup into the folder, its test restore, the clean-up (only after a passed test) and, if wanted and set,
    the push. Every outcome is recorded in the state; a night counts as done only when the backup passed."""
    from .shared import core as shared

    cfg = BackupConfig()
    last_change = 0
    try:
        cfg = _read_config()
        last_change = _last_change()
        if not cfg.key_enc:
            raise CommandError("backup_no_key", 409)
        passphrase = _secret(cfg.key_enc)
        path = make_backup(kind, passphrase, cfg.key_set_at)
        test = test_restore(path, passphrase)
        _set_meta(path, test=test)
        if not test["ok"]:
            result = {**test, "name": path.name}
        else:
            _progress("prune")
            pruned = prune(cfg)
            result = _result("backup_made", path.name, name=path.name, pruned=len(pruned))
    except CommandError as exc:
        result = _result(exc.code, *exc.args_, ok=False)
    except BackupFileError as exc:
        result = _result(exc.code, ok=False)
    except Exception as exc:
        log.exception("backup failed")
        result = _result("backup_failed", type(exc).__name__ + (f": {exc}" if isinstance(exc, OSError) else ""),
                         ok=False)
    changes: dict[str, Any] = {"backup": result}
    if result["ok"]:
        changes["last_good_at"] = result["at"]
        changes["last_change"] = last_change
        if kind == "nightly":
            changes["last_success_day"] = datetime.now(ZoneInfo(settings().timezone)).date().isoformat()
    _update_state(**changes)
    if result["ok"] and push and cfg.repo_url and cfg.repo_nightly and shared.may_write():  # one computer pushes
        push_repo(cfg)
    return result


def health() -> tuple[str | None, bool]:
    """(time of the last good backup, whether it is overdue) for the banner every administrator sees."""
    last = read_state().get("last_good_at")
    if not isinstance(last, str) or not last:
        return None, True
    return last, datetime.now(UTC) - _parse_time(last) > timedelta(days=OVERDUE_DAYS)


# --- restore ----------------------------------------------------------------------------------------------------------

@dataclass
class Restored:
    manifest: backupfile.Manifest
    data_key_fits: bool | None
    before: str  # name of the backup of the state before, "" if there was nothing
    session_kept: bool = False


def _pause_docs(live: Path, new: Path) -> None:
    from .docslink import core as docslink

    def stored(path: Path) -> str | None:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=30)
        try:
            row = conn.execute("SELECT value FROM setting WHERE key = ?", (docslink.KEY,)).fetchone()
            return row[0] if row else None
        finally:
            conn.close()

    value = docslink.after_restore(stored(new), stored(live) if live.exists() else None)
    dst = sqlite3.connect(new)
    try:
        with dst:
            dst.execute("DELETE FROM setting WHERE key IN (?, ?)", (docslink.KEY, docslink.STATE_KEY))
            if value is not None:
                dst.execute("INSERT INTO setting (key, value) VALUES (?, ?)", (docslink.KEY, value))
    finally:
        dst.close()


def _ask_again(new: Path) -> None:
    """Fee runs and messages that waited when the backup was made do not go out by themselves (releases.py)."""
    from . import releases

    dst = sqlite3.connect(new)
    try:
        with dst:
            releases.after_restore(dst)
    finally:
        dst.close()


def _carry_over(live: Path, new: Path, since: str, keep_session: str | None) -> bool:
    """Into the restored (and already migrated) database: this server's backup settings, the audit entries written
    after the backup was made, and the acting administrator's sign-in when the account exists in the backup too.
    The link to Docs is this server's own too, and paused (docslink.core.after_restore).
    So is the VPN (vpn.core.carry_over).
    Returns whether the sign-in was kept."""
    from .vpn import core as vpn

    _pause_docs(live, new)
    _ask_again(new)
    if not live.exists():
        return False
    src = sqlite3.connect(sqlitefile.uri(live, "mode=ro"), uri=True, timeout=30)
    dst = sqlite3.connect(new)
    kept = False
    try:
        with dst:
            for key in ("backup", "files"):  # how this server backs up, and whether it encrypts its files
                dst.execute("DELETE FROM setting WHERE key = ?", (key,))
                if row := src.execute("SELECT key, value FROM setting WHERE key = ?", (key,)).fetchone():
                    dst.execute("INSERT INTO setting (key, value) VALUES (?, ?)", row)
            vpn.carry_over(src, dst)
            # newer than the backup: written at or after its time and after its last entry (ids only grow)
            last_id = dst.execute("SELECT coalesce(max(id), 0) FROM audit_log").fetchone()[0]
            for r in src.execute("SELECT at, actor, command, target, detail FROM audit_log WHERE at >= ? AND id > ? "
                                 "ORDER BY id", (since, last_id)):
                dst.execute("INSERT INTO audit_log (at, actor, command, target, detail) VALUES (?, ?, ?, ?, ?)", r)
            if keep_session:
                found = src.execute("SELECT s.created_at, s.expires_at, u.login FROM admin_session s "
                                    "JOIN admin_user u ON u.id = s.user_id WHERE s.token_hash = ?",
                                    (keep_session,)).fetchone()
                if found:
                    user = dst.execute("SELECT id FROM admin_user WHERE login = ? AND disabled = 0",
                                       (found[2],)).fetchone()
                    if user is None and not dst.execute(
                            "SELECT 1 FROM admin_user WHERE disabled = 0 AND password_hash <> ?",
                            (localdata.NO_PASSWORD,)).fetchone():
                        # a backup of the desktop app has no account anybody can sign in with: keep the acting one
                        row = src.execute("SELECT login, name, email, password_hash, language, roles, created_at "
                                          "FROM admin_user WHERE login = ?", (found[2],)).fetchone()
                        user = (dst.execute("INSERT INTO admin_user (login, name, email, password_hash, language, "
                                            "roles, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)", row).lastrowid,)
                    if user:
                        dst.execute("DELETE FROM admin_session WHERE token_hash = ?", (keep_session,))
                        dst.execute("INSERT INTO admin_session (token_hash, user_id, created_at, expires_at) "
                                    "VALUES (?, ?, ?, ?)", (keep_session, user[0], found[0], found[1]))
                        kept = True
    finally:
        dst.close()
        src.close()
    return kept


def unpack(path: Path, passphrase: str | None, scratch: Path, *, require_encrypted: bool = True
           ) -> backupfile.Manifest:
    """A backup unpacked into `scratch`, checked, and its database brought to this version."""
    manifest = backupfile.extract(path, passphrase, scratch, _progress("restore", path.stat().st_size),
                                  require_encrypted=require_encrypted)
    new_db = scratch / backupfile.DB_NAME
    version, integrity = backupfile.check_database(new_db)
    if integrity != "ok":
        raise BackupFileError("backup_damaged", integrity)
    if version > len(migrations.MIGRATIONS):
        raise CommandError("backup_too_new", 409)
    if migrations.gaps(new_db):  # made before 0.1.0 by a state without today's tables
        raise CommandError("backup_too_old", 409)
    db.make_engine(new_db).dispose()  # migrated like the app would at its next start
    _, integrity = backupfile.check_database(new_db)
    if integrity != "ok":
        raise BackupFileError("backup_damaged", integrity)
    return manifest


def restore(path: Path, passphrase: str | None, before_passphrase: str | None, *, key_set_at: str = "",
            require_encrypted: bool = True, keep_session: str | None = None) -> Restored:
    """Replace the data with the backup at `path`:
    1. unpack and check it in the scratch folder, migrate that copy to this version and check it again, carry this
       server's backup settings, newer audit entries and the acting sign-in into it;
    2. back up the current state (when there is a database), marked keep;
    3. swap the file folder (renames), then copy the database in with SQLite's backup API (safe while the app runs);
       if that fails, the old file folder is put back and the error names the backup of the state before.
    Nothing has changed when it fails in step 1 or 2."""
    from .docslink import sync as docs_sync
    from .vpn import core as vpn

    cfg = settings()
    scratch = cfg.data_dir / f".restore-{uuid.uuid4().hex[:8]}"  # same disk as data/files: the swap is a rename
    try:
        manifest = unpack(path, passphrase, scratch, require_encrypted=require_encrypted)
        new_db = scratch / backupfile.DB_NAME
        fits = _adopt_key(manifest, new_db, scratch / "files")  # before the swap: never data here without its key
        kept = _carry_over(cfg.db_path, new_db, manifest.created_at, keep_session)
        before = ""
        if cfg.db_path.exists():
            if not before_passphrase:
                raise CommandError("backup_no_key", 409)
            before = make_backup("before-restore", before_passphrase, key_set_at, keep=True).name
        _progress("restore")
        files = cfg.data_dir / "files"
        old = cfg.data_dir / f".files-before-restore-{uuid.uuid4().hex[:8]}"
        new_files = scratch / "files"
        if not new_files.exists():
            new_files.mkdir(mode=0o700)
        moved_old = False
        try:
            if files.exists():
                files.rename(old)
                moved_old = True
            new_files.rename(files)
            with docs_sync.held():  # no run of the link to Docs goes on with the ids of the database before
                copy_db(new_db, cfg.db_path)
        except Exception as exc:
            log.exception("restore failed half-way; putting the file folder back")
            if moved_old:
                if files.exists():
                    files.rename(scratch / "files-failed")
                old.rename(files)
            raise CommandError("backup_restore_failed", 500, before or "–") from exc
        shutil.rmtree(old, ignore_errors=True)
        db.open_db(cfg.db_path)  # a fresh engine on the restored file
        vpn.try_apply()
        return Restored(manifest, fits, before, kept)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def finish_restore() -> bool:
    """At the start: a restore that was cut off between the file folder and the database (power cut, killed) leaves
    the folder of before beside the new one. SQLite takes the database whole or not at all, so the folder that has
    more of the files it names is the right one. Returns whether the folder of before was put back."""
    cfg = settings()
    left = sorted(cfg.data_dir.glob(".files-before-restore-*"))
    if not left or not cfg.db_path.exists():
        return False
    files, back = cfg.data_dir / "files", False
    try:
        with _folder_lock():  # else a restore on the command line is at it right now
            for old in left:
                missing_before, missing_now = (len(_missing_files(cfg.db_path, x)) for x in (old, files))
                if not files.exists() or missing_before < missing_now:
                    if files.exists():
                        files.rename(cfg.data_dir / f".restore-{uuid.uuid4().hex[:8]}")
                    old.rename(files)
                    back = True
                    log.warning("a restore was cut off: the file folder of before it is back")
                else:
                    shutil.rmtree(old, ignore_errors=True)
            for scratch in cfg.data_dir.glob(".restore-*"):
                shutil.rmtree(scratch, ignore_errors=True)
    except CommandError:
        pass
    return back


def _adopt_key(manifest: backupfile.Manifest, new_db: Path, new_files: Path) -> bool | None:
    """A backup of the desktop app brings its data key. Another desktop keeps it beside its own; a server, whose keys
    are in .env, encrypts the unpacked data with its own key instead. Returns whether the bank data can be read now
    (None: the backup does not say)."""
    fits = probe_fits(manifest.data_key_probe)
    if fits is not False or not probe_fits(manifest.data_key_probe, manifest.data_key):
        return fits
    keys = tuple(k for k in manifest.data_key.split(",") if k)
    if settings().local:
        localdata.add_keys(settings().data_dir, keys)
        settings.cache_clear()
    else:
        with crypto.extra_keys(keys):
            keyrotation.rotate_copy(new_db, new_files)
    return True


def copy_db(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    src = sqlite3.connect(sqlitefile.uri(source, "mode=ro"), uri=True)
    dst = sqlite3.connect(target, timeout=60)
    try:
        dst.execute("PRAGMA busy_timeout = 60000")
        src.backup(dst)
    finally:
        dst.close()
        src.close()


# --- readable export --------------------------------------------------------------------------------------------------

SKIP_TABLES = {"admin_session", "api_token", "personal_link", "sqlite_sequence", "job", "member_export",
               "fee_request_file", "message_signature"}
SKIP_SUFFIX = "_hash"  # columns with the hash of a password or token; no other column is named so (a test asks)


def write_export(out_path: Path, lang: str, progress: Callable[[int], None] | None = None, note: str = "") -> None:
    """A zip with one CSV per table (UTF-8 with BOM for Excel; ';' as separator in German, ',' else): encrypted
    columns (IBAN, applications) in plain text, without passwords and tokens, without the backup secrets. The files
    of the file folder (SEPA files, documents) are not in it."""
    snap = scratch_folder() / f"export-{uuid.uuid4().hex}.sqlite3"
    delimiter = ";" if lang == "de" else ","
    try:
        backupfile.snapshot(settings().db_path, snap)
        conn = sqlite3.connect(sqlitefile.uri(snap, "mode=ro"), uri=True)
        try:
            tables = [r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
            with backupfile.private_file(out_path) as raw, zipfile.ZipFile(raw, "w", zipfile.ZIP_DEFLATED) as z:
                for n, table in enumerate(tables):
                    if table in SKIP_TABLES:
                        continue
                    cur = conn.execute(f'SELECT * FROM "{table}"')  # noqa: S608 (names from sqlite_master)
                    columns = [c[0] for c in cur.description]
                    shown = [i for i, c in enumerate(columns) if not c.endswith(SKIP_SUFFIX)]
                    buf = io.StringIO()
                    buf.write("\ufeff")
                    writer = csv.writer(buf, delimiter=delimiter, lineterminator="\r\n")
                    writer.writerow([columns[i].removesuffix("_enc") for i in shown])
                    for row in cur:
                        if table == "setting" and str(row[0]).startswith("backup"):
                            continue
                        cells = []
                        for i in shown:
                            value = row[i]
                            if columns[i].endswith("_enc") and isinstance(value, str):
                                try:
                                    value = crypto.decrypt(value)
                                except crypto.InvalidToken:
                                    value = ""
                            cells.append(sheets.defuse(value))  # no formulas in Excel
                        writer.writerow(cells)
                    z.writestr(f"{table}.csv", buf.getvalue().encode("utf-8"))
                    if progress:
                        progress(n + 1)
                z.writestr("README.txt", message("backup_export_readme", lang) + (f"\r\n{note}\r\n" if note else ""))
        finally:
            conn.close()
    except BaseException:
        out_path.unlink(missing_ok=True)
        raise
    finally:
        snap.unlink(missing_ok=True)


def write_documents(out_path: Path, lang: str) -> dict[str, Any]:
    """All documents, decrypted and with readable names (docexport.py); the result of the job."""
    snap = scratch_folder() / f"documents-{uuid.uuid4().hex}.sqlite3"
    job = _JOB
    job.phase, job.done, job.total = "documents", 0, 0

    def report(done: int, total: int) -> None:
        job.done, job.total = done, total

    def deleted(file_id: int) -> bool:
        with db.session() as s:
            return s.get(StoredFile, file_id) is None

    try:
        backupfile.snapshot(settings().db_path, snap)
        if docexport.space(snap) > shutil.disk_usage(out_path.parent).free - backupfile.DISK_RESERVE:
            raise CommandError("docexport_no_room", 409)
        done = docexport.write(out_path, snap, settings().data_dir / "files", lang, report, deleted)
    finally:
        snap.unlink(missing_ok=True)
    if done.unreadable:
        return _result("docexport_unreadable", done.files, len(done.unreadable), ok=False)
    return _result("docexport_ready", done.files)


# --- scheduler (asked by jobs.py on every wake) -----------------------------------------------------------------------

def nightly_due(now: datetime, cfg: BackupConfig, state: dict[str, Any]) -> bool:
    """Due from the set hour until a nightly backup of the day passed; after a failure again RETRY_MINUTES later. The
    desktop app runs when somebody works with it, so there the hour does not count."""
    if not cfg.nightly or (now.hour < cfg.hour and not settings().local):
        return False
    if state.get("last_success_day") == now.date().isoformat():
        return False
    tried = state.get("last_attempt")
    if not isinstance(tried, str) or not tried:
        return True
    return now - _parse_time(tried).astimezone(now.tzinfo) >= timedelta(minutes=RETRY_MINUTES)


def _clean_scratch() -> None:
    """Leftovers of runs that were killed (scratch older than a day, downloads not fetched, key files); only when no
    job holds the lock, so a running command-line backup keeps its files."""
    if _JOB.running:
        return
    try:
        with _folder_lock(patience=0):
            now = time.time()
            root = settings().data_dir / ".tmp"
            if root.is_dir():
                for p in root.iterdir():
                    age = now - p.stat().st_mtime
                    if age > 86400 or (p.name.startswith("download-") and age > DOWNLOAD_HOURS * 3600):
                        if p.is_dir():
                            shutil.rmtree(p, ignore_errors=True)
                        else:
                            p.unlink(missing_ok=True)
            backupgit.clean_keys(_ssh_dir(), older_than=3600)
    except CommandError:
        pass


def tick() -> bool:
    """Run the nightly backup if it is due; True when it was started."""
    _clean_scratch()
    if _JOB.running:
        return False
    now = datetime.now(ZoneInfo(settings().timezone))
    if not nightly_due(now, _read_config(), read_state()):
        return False
    _update_state(last_attempt=now.isoformat())
    try:
        start_job("backup", lambda: run_backup("nightly", push=True))
    except CommandError:
        return False
    return True


def _last_change() -> int:
    """The newest entry of the audit log: every change of the data writes one."""
    with db.session() as s:
        return s.scalar(select(func.max(AuditLog.id))) or 0


def on_closing() -> None:
    """The desktop app is being closed: let a running job end (a backup or restore must not be cut off), then back up
    what changed since the last backup, for the daily one was made when the app was opened."""
    wait_for_job(CLOSING_SECONDS)
    cfg = _read_config()
    if _JOB.running or not cfg.nightly or not cfg.key_enc or read_state().get("last_change") == _last_change():
        return
    with contextlib.suppress(CommandError):
        start_job("backup", lambda: run_backup("nightly", push=False))
        wait_for_job(CLOSING_SECONDS)


# --- commands ---------------------------------------------------------------------------------------------------------

class ResultOut(Out):
    at: str
    ok: bool
    code: str
    text: str


def _result_out(raw: Any, lang: str) -> ResultOut | None:
    if not isinstance(raw, dict) or not raw:
        return None
    found = raw.get("args")
    args: list[Any] = found if isinstance(found, list) else []
    return ResultOut(at=str(raw.get("at", "")), ok=bool(raw.get("ok")), code=str(raw.get("code", "")),
                     text=message(str(raw.get("code", "")), lang, *args))


class BackupOut(Out):
    name: str
    created_at: str
    day: str  # the day it was made, club time (yyyy-mm-dd): what a restore asks to confirm
    size: int
    kind: str
    keep: bool
    key_set_at: str  # made with the backup key set at that time ("" unknown)
    earlier_key: bool  # made with an earlier backup key than the current one
    encrypted: bool  # False: an unencrypted file copied in (only the command line restores it)
    schema_version: int
    test: ResultOut | None


class JobOut(Out):
    kind: str
    running: bool
    started_at: str
    finished_at: str
    phase: str
    done: int
    total: int
    download: str  # a prepared download, fetched once at /backup/downloads/<download>
    result: ResultOut | None


def _job_out(job: Job, lang: str) -> JobOut:
    result = None if job.running or not job.finished_at else _result_out(
        {"at": job.finished_at, "ok": job.ok, "code": job.code, "args": job.args}, lang)
    return JobOut(kind=job.kind, running=job.running, started_at=job.started_at, finished_at=job.finished_at,
                  phase=job.phase, done=min(job.done, job.total) if job.total else job.done, total=job.total,
                  download="" if job.running else job.download, result=result)


class SettingsOut(Out):
    has_key: bool
    key_set_at: str
    nightly: bool
    hour: int
    keep_daily: int
    keep_monthly: int
    folder: str  # VH_BACKUP_DIR (set in .env, not here)
    folder_ok: bool  # False: VH_BACKUP_DIR is set but missing (a NAS not mounted)
    repo_url: str
    repo_branch: str
    repo_auth: str
    repo_user: str
    has_token: bool
    ssh_public: str
    repo_nightly: bool


def _settings_out(cfg: BackupConfig) -> SettingsOut:
    return SettingsOut(has_key=bool(cfg.key_enc), key_set_at=cfg.key_set_at, nightly=cfg.nightly, hour=cfg.hour,
                       keep_daily=cfg.keep_daily, keep_monthly=cfg.keep_monthly, folder=str(folder()),
                       folder_ok=folder().is_dir() or settings().backup_dir_env is None,
                       repo_url=cfg.repo_url, repo_branch=cfg.repo_branch, repo_auth=cfg.repo_auth,
                       repo_user=cfg.repo_user, has_token=bool(cfg.repo_token_enc), ssh_public=cfg.ssh_public,
                       repo_nightly=cfg.repo_nightly)


class Overview(Out):
    settings: SettingsOut
    mail_note: str  # with the mail module on: the mail is not in this backup (mailserver.mail_backup_note); else ""
    backups: list[BackupOut]
    last_backup: ResultOut | None
    last_repo: ResultOut | None
    last_good_at: str | None
    job: JobOut
    free_bytes: int | None  # free space where the backups go


def _backup_out(i: Info, lang: str, key_set_at: str) -> BackupOut:
    tz = ZoneInfo(settings().timezone)
    return BackupOut(name=i.name, created_at=i.created_at, day=i.created(tz).date().isoformat(), size=i.size,
                     kind=i.kind, keep=i.keep, key_set_at=i.key_set_at,
                     earlier_key=bool(i.key_set_at and key_set_at and i.key_set_at != key_set_at),
                     encrypted=i.encrypted, schema_version=i.schema_version, test=_result_out(i.test, lang))


def _mail_note(ctx: Context) -> str:
    """With the mail module on, the mailboxes are not in Vereinsheim's backup (their own volumes)."""
    from . import mailserver

    note = mailserver.mail_backup_note(ctx.session)
    return message(note["code"], ctx.lang, ", ".join(note["volumes"])) if note else ""


@command("backup_overview", "Backup settings (without secrets), the backups in the server folder, the last results "
         "and the running job.", input=Empty, output=Overview, method="GET", path="/backup", tag=TAG)
def backup_overview(ctx: Context, _: Empty) -> Overview:
    state = read_state()
    cfg = load_config(ctx.session)
    try:
        free: int | None = shutil.disk_usage(folder() if folder().is_dir() else settings().data_dir).free
    except OSError:
        free = None
    return Overview(settings=_settings_out(cfg), mail_note=_mail_note(ctx),
                    backups=[_backup_out(i, ctx.lang, cfg.key_set_at) for i in backups()],
                    last_backup=_result_out(state.get("backup"), ctx.lang),
                    last_repo=_result_out(state.get("repo"), ctx.lang), last_good_at=health()[0],
                    job=_job_out(_JOB, ctx.lang), free_bytes=free)


@command("backup_status", "Progress of the running backup job (poll while `running`).", input=Empty, output=JobOut,
         method="GET", path="/backup/status", tag=TAG)
def backup_status(ctx: Context, _: Empty) -> JobOut:
    return _job_out(_JOB, ctx.lang)


class SettingsUpdate(In):
    nightly: bool | None = None
    hour: Annotated[int, Field(ge=0, le=23)] | None = None
    keep_daily: Annotated[int, Field(ge=1, le=366)] | None = None
    keep_monthly: Annotated[int, Field(ge=0, le=600)] | None = None
    repo_url: Annotated[str, StringConstraints(max_length=500)] | None = None
    """https://… (with user name and token), ssh://… or git@host:path (with the deploy key); "" removes it. The way
    of access follows the address. No password in the address."""
    repo_branch: Annotated[str, StringConstraints(min_length=1, max_length=100,
                                                  pattern=r"^[A-Za-z0-9][A-Za-z0-9._/-]*$")] | None = None
    repo_user: Annotated[str, StringConstraints(max_length=200)] | None = None
    repo_token: Annotated[str, StringConstraints(max_length=2000)] | None = None
    """Access token for HTTPS (stored encrypted, never shown again); "" removes it."""
    repo_nightly: bool | None = None


@command("backup_settings_update", "Change the schedule, the retention or the Git repository of the backups. The "
         "folder is VH_BACKUP_DIR in .env.", input=SettingsUpdate, output=SettingsOut, method="PATCH",
         path="/backup/settings", tag=TAG)
def backup_settings_update(ctx: Context, p: SettingsUpdate) -> SettingsOut:
    cfg = load_config(ctx.session)
    changes = p.model_dump(exclude_none=True, exclude={"repo_token"})
    if p.repo_url:
        if backupgit.has_password(p.repo_url):
            raise CommandError("repo_url_password", 400)
        kind = backupgit.url_kind(p.repo_url, settings().dev)
        if kind is None:
            raise CommandError("repo_bad_url", 400)
        if kind != "local":
            changes["repo_auth"] = kind
    if p.repo_token is not None:
        changes["repo_token_enc"] = crypto.encrypt(p.repo_token) if p.repo_token else ""
    cfg = cfg.model_copy(update=changes)
    club_settings.store(ctx.session, "backup", cfg)
    return _settings_out(cfg)


class KeyIn(In):
    passphrase: Annotated[str, StringConstraints(strip_whitespace=False, max_length=1024)] = ""
    """At least 12 characters; left empty, Vereinsheim makes one and shows it once."""


class KeyOut(Out):
    passphrase: str  # the generated one (shown only now), or "" when it was given
    key_set_at: str


def generate_passphrase() -> str:
    alphabet = "abcdefghijkmnopqrstuvwxyz23456789"  # no l, 0, 1: easy to copy by hand
    return "-".join("".join(secrets.choice(alphabet) for _ in range(5)) for _ in range(6))


@command("backup_key_set", "Set the backup key (passphrase) that encrypts the backups on the server and in the "
         "repository. Keep it outside the server: without it no backup can be read. Earlier backups keep the old "
         "key.", input=KeyIn, output=KeyOut, method="POST", path="/backup/key", tag=TAG)
def backup_key_set(ctx: Context, p: KeyIn) -> KeyOut:
    generated = not p.passphrase
    passphrase = generate_passphrase() if generated else p.passphrase
    if len(passphrase) < MIN_KEY:
        raise CommandError("weak_backup_key", 400, MIN_KEY)
    cfg = load_config(ctx.session)
    cfg = cfg.model_copy(update={"key_enc": crypto.encrypt(passphrase), "key_set_at": utcnow()})
    club_settings.store(ctx.session, "backup", cfg)
    return KeyOut(passphrase=passphrase if generated else "", key_set_at=cfg.key_set_at)


class SshKeyOut(Out):
    ssh_public: str


@command("backup_ssh_key_create", "Make a new SSH deploy key for the repository; paste the public key into the "
         "repository's deploy keys with write access. The old key stops working.", input=Empty, output=SshKeyOut,
         method="POST", path="/backup/ssh-key", tag=TAG)
def backup_ssh_key_create(ctx: Context, _: Empty) -> SshKeyOut:
    private, public = backupgit.new_ssh_key()
    cfg = load_config(ctx.session).model_copy(update={"ssh_private_enc": crypto.encrypt(private),
                                                       "ssh_public": public})
    club_settings.store(ctx.session, "backup", cfg)
    return SshKeyOut(ssh_public=public)


class RepoTestOut(Out):
    ok: bool
    branch_exists: bool
    text: str
    host_keys: list[str]  # SSH: fingerprints of the server's host key as remembered (compare with the host's page)


@command("backup_repo_test", "Try to reach the Git repository with the stored access (nothing is written).",
         input=Empty, output=RepoTestOut, method="POST", path="/backup/repo/test", tag=TAG, audit=False)
def backup_repo_test(ctx: Context, _: Empty) -> RepoTestOut:
    target = _target(load_config(ctx.session))

    def keys() -> list[str]:
        return backupgit.host_fingerprints(_ssh_dir(), backupgit.host_of(target.url)) if target.auth == "ssh" else []

    try:
        exists = backupgit.test(target, _ssh_dir())
    except backupgit.RepoError as exc:
        return RepoTestOut(ok=False, branch_exists=False, text=message(exc.code, ctx.lang, exc.detail),
                           host_keys=keys())
    finally:
        backupgit.clean_keys(_ssh_dir())
    return RepoTestOut(ok=True, branch_exists=exists, host_keys=keys(),
                       text=message("repo_reached" if exists else "repo_reached_new", ctx.lang, target.branch))


class RunIn(In):
    push: bool = True  # also push to the repository when one is set


@command("backup_run", "Make a backup in the server folder now (in the background; progress: backup_status), test "
         "it, clean up, and push it to the repository when one is set.", input=RunIn, output=JobOut, method="POST",
         path="/backup/run", tag=TAG)
def backup_run(ctx: Context, p: RunIn) -> JobOut:
    cfg = load_config(ctx.session)
    if not cfg.key_enc:
        raise CommandError("backup_no_key", 409)
    ensure_folder()
    return _job_out(start_job("backup", lambda: run_backup("manual", p.push)), ctx.lang)


class PushIn(In):
    force: bool = False
    """Replace the branch even if it holds a push not made from here, or many fewer backups than the last push."""


@command("backup_push", "Push the backups of the folder to the repository now (in the background). Refused when "
         "the branch was changed elsewhere or the number of backups dropped by half, unless `force`.", input=PushIn,
         output=JobOut, method="POST", path="/backup/repo/push", tag=TAG)
def backup_push(ctx: Context, p: PushIn) -> JobOut:
    cfg = load_config(ctx.session)
    _target(cfg)
    return _job_out(start_job("push", lambda: push_repo(cfg, force=p.force)), ctx.lang)


class NameIn(In):
    name: Annotated[str, StringConstraints(max_length=200)]


def _stream(path: Path, media_type: str, filename: str, temporary: bool) -> FileResult:
    return FileResult(b"", media_type, uuid.uuid4().hex, filename=filename, path=path, delete_after=temporary,
                      headers={"Content-Encoding": "identity"})  # already compressed: GZip middleware skips it


@command("backup_file", "Download a backup of the server folder (as it is). Written to the audit log.",
         input=NameIn, output=None, method="GET", path="/backup/files/{name}", tag=TAG, audit=False, write=True)
def backup_file(ctx: Context, p: NameIn) -> FileResult:
    path = _find(p.name)
    audit(ctx, "backup_file", p.name)
    return _stream(path, "application/octet-stream", path.name, temporary=False)


class KeepIn(NameIn):
    keep: bool


@command("backup_keep", "Mark a backup of the folder to keep (the clean-up leaves it) or not.", input=KeepIn,
         output=Ok, method="PATCH", path="/backup/files/{name}", tag=TAG, audit=False)
def backup_keep(ctx: Context, p: KeepIn) -> Ok:
    _set_meta(_find(p.name), keep=p.keep)
    audit(ctx, "backup_keep", p.name, ["keep"])
    return Ok()


@command("backup_delete", "Delete a backup from the server folder (not from the repository: the next push leaves "
         "it out).", input=NameIn, output=Ok, method="DELETE", path="/backup/files/{name}", tag=TAG, audit=False)
def backup_delete(ctx: Context, p: NameIn) -> Ok:
    path = _find(p.name)
    if _JOB.running:
        raise CommandError("backup_busy", 409)
    path.unlink(missing_ok=True)
    _sidecar(path).unlink(missing_ok=True)
    audit(ctx, "backup_delete", p.name)
    return Ok()


class OldKeyIn(NameIn):
    passphrase: Annotated[str, StringConstraints(strip_whitespace=False, max_length=1024)] = ""
    """The backup key the file was made with, if it is not the current one."""


@command("backup_test", "Test restore of an encrypted backup in the folder: decrypt, unpack, check every part and "
         "open the database (nothing of the current data changes). In the background.", input=OldKeyIn,
         output=JobOut, method="POST", path="/backup/files/{name}/test", tag=TAG, audit=False)
def backup_test(ctx: Context, p: OldKeyIn) -> JobOut:
    path = _find(p.name)
    cfg = load_config(ctx.session)
    passphrase = p.passphrase or (_secret(cfg.key_enc) if cfg.key_enc else None)
    audit(ctx, "backup_test", p.name, sorted(p.model_fields_set - {"name"}))

    def work() -> dict[str, Any]:
        result = test_restore(path, passphrase)
        _set_meta(path, test=result)
        return {**result, "name": path.name}

    return _job_out(start_job("test", work), ctx.lang)


class RestoreIn(OldKeyIn):
    confirm: Annotated[str, StringConstraints(max_length=200)] = ""
    """The day the backup was made (yyyy-mm-dd, club time) or its name: a restore replaces every member, setting and
    file of now."""


@command("backup_restore", "Replace all current data with an encrypted backup of the folder. First a backup of the "
         "current state is made (marked keep). This server's backup settings, newer audit entries and your sign-in "
         "are kept. In the background.", input=RestoreIn, output=JobOut, method="POST",
         path="/backup/files/{name}/restore", tag=TAG, audit=False)
def backup_restore(ctx: Context, p: RestoreIn) -> JobOut:
    path = _find(p.name)
    info = _info(path)
    day = info.created(ZoneInfo(settings().timezone)).date().isoformat()
    if p.confirm not in (p.name, day):
        raise CommandError("backup_confirm", 400)
    if not info.encrypted:
        raise CommandError("backup_not_encrypted", 400)
    cfg = load_config(ctx.session)
    if not cfg.key_enc:
        raise CommandError("backup_no_key", 409)
    current = _secret(cfg.key_enc)
    passphrase = p.passphrase or current
    actor, session_hash = ctx.actor, ctx.session_hash
    audit(ctx, "backup_restore", p.name, sorted(p.model_fields_set - {"name", "confirm"}))

    def work() -> dict[str, Any]:
        done = restore(path, passphrase, current, key_set_at=cfg.key_set_at, keep_session=session_hash)
        with db.session(write=True) as s:
            s.add(AuditLog(actor=actor, command="backup_restored", target=path.name,
                           detail=json.dumps({"fields": [], "before": done.before})))
        code = "backup_restored_key_mismatch" if done.data_key_fits is False else "backup_restored"
        return _result(code, path.name, done.before or "–", ok=done.data_key_fits is not False, name=path.name)

    return _job_out(start_job("restore", work), ctx.lang)


DownloadKind = Literal["encrypted", "plain", "export", "documents"]
_EXT = {"encrypted": ".vhbak", "plain": ".tar.gz", "export": "-export.zip", "documents": "-documents.zip"}
_MEDIA = {".vhbak": "application/octet-stream", ".tar.gz": "application/gzip", "-export.zip": "application/zip",
          "-documents.zip": "application/zip"}
_DOWNLOAD = re.compile(r"^download-[0-9a-f]{24}(\.vhbak|\.tar\.gz|-export\.zip|-documents\.zip)$")


class DownloadIn(In):
    kind: DownloadKind
    understood: bool = False
    """Must be true for everything but "encrypted": those files are not encrypted."""


@command("backup_download_prepare", "Build a download in the background: a fresh backup encrypted with the backup "
         "key, an UNENCRYPTED backup (tar.gz; the documents in it as they lie on the server), a readable "
         "export (CSV per table, IBANs in plain text) or all documents, decrypted (zip). The job's `download` "
         "names the file for backup_download_get. Written to the audit log.", input=DownloadIn,
         output=JobOut, method="POST", path="/backup/downloads", tag=TAG, audit=False)
def backup_download_prepare(ctx: Context, p: DownloadIn) -> JobOut:
    cfg = load_config(ctx.session)
    if p.kind != "encrypted" and not p.understood:
        raise CommandError("backup_understood", 400)
    if p.kind == "encrypted" and not cfg.key_enc:
        raise CommandError("backup_no_key", 409)
    passphrase = _secret(cfg.key_enc) if p.kind == "encrypted" else None
    audit(ctx, f"backup_download_{p.kind}", "", ["kind", "understood"])
    lang = ctx.lang
    note = _mail_note(ctx)

    def work() -> dict[str, Any]:
        name = f"download-{secrets.token_hex(12)}{_EXT[p.kind]}"
        out = scratch_folder() / name
        if p.kind == "export":
            write_export(out, lang, _progress("export", 1), note)
        elif p.kind == "documents":
            return {**write_documents(out, lang), "name": name, "download": name}
        else:
            write_backup(out, passphrase, _progress)
        return _result("backup_download_ready", name=name, download=name)

    return _job_out(start_job("download", work), ctx.lang)


@command("backup_download_get", "Fetch a prepared download once (then it is deleted). Written to the audit log.",
         input=NameIn, output=None, method="GET", path="/backup/downloads/{name}", tag=TAG, audit=False, write=True)
def backup_download_get(ctx: Context, p: NameIn) -> FileResult:
    m = _DOWNLOAD.match(p.name)
    path = scratch_folder() / p.name
    if m is None or not path.is_file():
        raise NotFound()
    audit(ctx, "backup_download_get", p.name)
    ext = m.group(1)
    stamp = datetime.fromtimestamp(path.stat().st_mtime, UTC).strftime("%Y-%m-%dT%H%M%SZ")
    return _stream(path, _MEDIA[ext], f"vereinsheim-{stamp}{ext}", temporary=True)
