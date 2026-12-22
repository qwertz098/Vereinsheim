"""Where Vereinsheim keeps files it makes or receives (SEPA files, later receipts and photos).

Two ways (decisions 2026-12-20): without Docs a folder in the data volume (`FolderStore`, the default); later Docs
through its app link. Callers only use `save`, `read` and `delete` with the `StoredFile` row; each row names the store
that holds it, so files stay readable when a club changes the way later.
Every file is encrypted at rest with the data key (Kristian, 2026-12-22: „Unterlagen bei Serverbetrieb
verschlüsseln“), pictures of the website too: many show people who have not agreed yet, or lie there unpublished.
A club may switch that off on its server („verschlüssung auch auf Server optional“; `encrypts`); each row says how its
file lies there, and `fileencryption.follow_setting` turns the files over that lie the other way.

Files and rows move together: a file written in a transaction that is rolled back is removed again, and a file is
only removed from the folder once the deletion of its row is committed.
"""

import contextlib
import hashlib
import json
import os
import re
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

from sqlalchemy import ColumnElement, and_, event, func, not_, select
from sqlalchemy.orm import Session

from . import crypto, db
from . import settings as club_settings
from .config import settings
from .models import StoredFile

TEMPORARY = ".temporary"  # under the store's folder; backups skip folders starting with a dot
JOURNAL = ".files-turned"  # beside the store's folder: the places of files being turned over
_WRITTEN = "filestore_written"
_DOOMED = "filestore_doomed"


class FileStore(Protocol):
    name: str

    def save(self, s: Session, name: str, media_type: str, data: bytes, owner: str,
             temporary: bool = False) -> StoredFile: ...

    def read(self, row: StoredFile) -> bytes: ...

    def rewrite(self, row: StoredFile, data: bytes) -> None: ...

    def turn(self, s: Session, row: StoredFile) -> None: ...

    def tidy(self, s: Session) -> None: ...

    def delete(self, s: Session, row: StoredFile) -> None: ...


def encrypts(s: Session) -> bool:
    """Whether new files are encrypted. The desktop app has no such switch: what others may read there is decided by
    its shared folder."""
    return settings().local or club_settings.load(s, "files", club_settings.FileSettings).encrypted


def other_way(encrypted: bool) -> ColumnElement[bool]:
    """The files that lie the other way than `encrypted` says; prepared downloads stay as they are."""
    return and_(StoredFile.encrypted.is_not(encrypted), not_(StoredFile.location.startswith(TEMPORARY)))


def waiting(s: Session) -> int:
    """How many files still lie the other way than the club wants."""
    return s.scalar(select(func.count()).select_from(StoredFile).where(other_way(encrypts(s)))) or 0


def all_encrypted(s: Session) -> bool:
    """What the club may say of its files: not before the last one is encrypted."""
    return encrypts(s) and not waiting(s)


def _to_disk(folder: Path) -> None:
    """The names in a folder too (no such thing on Windows)."""
    with contextlib.suppress(OSError):
        fd = os.open(folder, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def _safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", name)[:80] or "file"


class FolderStore:
    """Files under <data>/files/<year>/<random>-<name>; the path is relative to the folder."""

    name = "folder"

    def __init__(self, root: Path):
        self.root = root

    @staticmethod
    def _half(target: Path) -> Path:
        return target.with_suffix(target.suffix + ".tmp")

    def _write(self, target: Path, content: bytes, durable: bool = False) -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._half(target)
        try:
            with tmp.open("wb") as f:
                f.write(content)
                if durable:
                    f.flush()
                    os.fsync(f.fileno())
            tmp.replace(target)  # never a half-written file under the real name
        except BaseException:  # the disk is full: leave no half behind
            with contextlib.suppress(OSError):
                tmp.unlink(missing_ok=True)
            raise
        if durable:
            _to_disk(target.parent)

    @staticmethod
    def _place(folder: str, name: str) -> str:
        return (Path(folder) / f"{uuid.uuid4().hex}-{_safe(name)}").as_posix()

    def _new(self, s: Session, location: str, data: bytes, encrypt: bool, durable: bool = False) -> None:
        target = self.root / location
        self._write(target, crypto.encrypt_bytes(data) if encrypt else data, durable)
        s.info.setdefault(_WRITTEN, []).append(target)

    def save(self, s: Session, name: str, media_type: str, data: bytes, owner: str,
             temporary: bool = False) -> StoredFile:
        # temporary files (prepared downloads) go to a hidden folder that backups leave out, always encrypted
        encrypt = temporary or encrypts(s)
        location = self._place(TEMPORARY if temporary else str(datetime.now(UTC).year), name)
        self._new(s, location, data, encrypt)
        row = StoredFile(store=self.name, owner=owner, name=name, media_type=media_type, size=len(data),
                         sha256=hashlib.sha256(data).hexdigest(), location=location, encrypted=encrypt)
        s.add(row)
        s.flush()
        return row

    def _path(self, location: str) -> Path:
        path = (self.root / location).resolve()
        if not path.is_relative_to(self.root.resolve()):
            raise ValueError("file outside the store")
        return path

    def content(self, location: str, encrypted: bool) -> bytes:
        """What a file says, for who has its row from a copy of the database."""
        stored = self._path(location).read_bytes()
        return crypto.decrypt_bytes(stored) if encrypted else stored

    def read(self, row: StoredFile) -> bytes:
        return self.content(row.location, row.encrypted)

    def put(self, location: str, content: bytes) -> None:
        """Lay a file of another computer down where its row says (app/shared); `content` as it is stored."""
        self._write(self._path(location), content)

    def rewrite(self, row: StoredFile, data: bytes) -> None:
        """Write the same content again (with the current data key)."""
        self._write(self._path(row.location), crypto.encrypt_bytes(data) if row.encrypted else data)

    def turn(self, s: Session, row: StoredFile) -> None:
        """Encrypt a file that lies open, or the other way round, under a new location: until the commit, the row and
        its file stay as they were. Both places are noted first, so `tidy` removes the one left over when the
        server is stopped in between: no readable copy may stay behind, and the old file goes only once the new one
        is on the disk."""
        old, data = self._path(row.location), self.read(row)
        location = self._place(Path(row.location).parent.as_posix(), row.name)
        with self._journal().open("a", encoding="utf-8") as f:
            f.write(json.dumps([row.location, location]) + "\n")
            f.flush()
            os.fsync(f.fileno())
        self._new(s, location, data, not row.encrypted, durable=True)
        row.location, row.encrypted = location, not row.encrypted
        s.info.setdefault(_DOOMED, []).append(old)

    def _journal(self) -> Path:
        return self.root.with_name(JOURNAL)

    def tidy(self, s: Session) -> None:
        """Remove what turned files left behind: of the noted places those that no row names. Nobody may turn files
        meanwhile."""
        journal = self._journal()
        if not journal.exists():
            return
        places: set[str] = set()
        for line in journal.read_text(encoding="utf-8").splitlines():
            with contextlib.suppress(ValueError):  # cut off while it was written: its file was not begun
                places.update(json.loads(line))
        for place in places:
            if s.scalar(select(StoredFile.id).where(StoredFile.location == place)) is None:
                self._path(place).unlink(missing_ok=True)
            self._half(self._path(place)).unlink(missing_ok=True)
        journal.unlink()

    def delete(self, s: Session, row: StoredFile) -> None:
        s.info.setdefault(_DOOMED, []).append(self._path(row.location))
        s.delete(row)


def _folder() -> FolderStore:
    return FolderStore(settings().data_dir / "files")


def store() -> FileStore:
    """The store new files go to."""
    return _folder()


def store_of(row: StoredFile) -> FileStore:
    """The store that holds an existing file."""
    if row.store == "folder":
        return _folder()
    raise ValueError(f"unknown file store {row.store!r}")


def read(row: StoredFile) -> bytes:
    try:
        return store_of(row).read(row)
    except FileNotFoundError:
        # turned over since the row was read: it says now where the file lies
        with db.session() as s:
            now = s.get(StoredFile, row.id) if row.id is not None else None
            if now is None or now.location == row.location:
                raise
            return store_of(now).read(now)


def delete(s: Session, row: StoredFile) -> None:
    store_of(row).delete(s, row)


@event.listens_for(Session, "after_commit")
def _after_commit(s: Session) -> None:
    s.info.pop(_WRITTEN, None)
    for path in s.info.pop(_DOOMED, []):
        path.unlink(missing_ok=True)


@event.listens_for(Session, "after_soft_rollback")
def _after_rollback(s: Session, previous_transaction: object) -> None:
    if getattr(previous_transaction, "nested", False):
        return
    s.info.pop(_DOOMED, None)
    for path in s.info.pop(_WRITTEN, []):
        path.unlink(missing_ok=True)
