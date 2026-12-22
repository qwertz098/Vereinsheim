"""Where Vereinsheim keeps files it makes or receives (SEPA files, later receipts and photos).

Two ways (decisions 2026-12-20): without Docs a folder in the data volume (`FolderStore`, the default); later Docs
through its app link. Callers only use `save`, `read` and `delete` with the `StoredFile` row; each row names the store
that holds it, so files stay readable when a club changes the way later.
Every file is encrypted at rest with the data key (Kristian, 2026-12-22: „Unterlagen bei Serverbetrieb
verschlüsseln“), pictures of the website too: many show people who have not agreed yet, or lie there unpublished.

Files and rows move together: a file written in a transaction that is rolled back is removed again, and a file is
only removed from the folder once the deletion of its row is committed.
"""

import hashlib
import re
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

from sqlalchemy import event
from sqlalchemy.orm import Session

from . import crypto
from .config import settings
from .models import StoredFile

TEMPORARY = ".temporary"  # under the store's folder; backups skip folders starting with a dot
_WRITTEN = "filestore_written"
_DOOMED = "filestore_doomed"


class FileStore(Protocol):
    name: str

    def save(self, s: Session, name: str, media_type: str, data: bytes, owner: str,
             temporary: bool = False) -> StoredFile: ...

    def read(self, row: StoredFile) -> bytes: ...

    def rewrite(self, row: StoredFile, data: bytes) -> None: ...

    def encrypt(self, s: Session, row: StoredFile) -> None: ...

    def delete(self, s: Session, row: StoredFile) -> None: ...


def _safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", name)[:80] or "file"


class FolderStore:
    """Files under <data>/files/<year>/<random>-<name>; the path is relative to the folder."""

    name = "folder"

    def __init__(self, root: Path):
        self.root = root

    def _write(self, target: Path, content: bytes) -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(target.suffix + ".tmp")
        tmp.write_bytes(content)
        tmp.replace(target)  # never a half-written file under the real name

    def _new(self, s: Session, folder: str, name: str, data: bytes) -> str:
        relative = Path(folder) / f"{uuid.uuid4().hex}-{_safe(name)}"
        target = self.root / relative
        self._write(target, crypto.encrypt_bytes(data))
        s.info.setdefault(_WRITTEN, []).append(target)
        return relative.as_posix()

    def save(self, s: Session, name: str, media_type: str, data: bytes, owner: str,
             temporary: bool = False) -> StoredFile:
        # temporary files (prepared downloads) go to a hidden folder that backups leave out
        location = self._new(s, TEMPORARY if temporary else str(datetime.now(UTC).year), name, data)
        row = StoredFile(store=self.name, owner=owner, name=name, media_type=media_type, size=len(data),
                         sha256=hashlib.sha256(data).hexdigest(), location=location, encrypted=True)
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

    def encrypt(self, s: Session, row: StoredFile) -> None:
        """Encrypt a file that lies open (stored before every file was encrypted), under a new location."""
        old = self._path(row.location)
        row.location = self._new(s, Path(row.location).parent.as_posix(), row.name, self.read(row))
        row.encrypted = True
        s.info.setdefault(_DOOMED, []).append(old)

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
    return store_of(row).read(row)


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
