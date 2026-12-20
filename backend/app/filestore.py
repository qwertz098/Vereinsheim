"""Where Vereinsheim keeps files it makes or receives (SEPA files, later receipts and photos).

Two ways (decisions 2026-12-20): without Docs a folder in the data volume (`FolderStore`, the default); later Docs
through its app link. Callers only use `store()` and the `StoredFile` row, so the second way needs no change in them.
Files with personal data (a SEPA file holds IBANs) are encrypted at rest with the data key.
"""

import hashlib
import re
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

from sqlalchemy.orm import Session

from . import crypto
from .config import settings
from .models import StoredFile


class FileStore(Protocol):
    def save(self, s: Session, name: str, media_type: str, data: bytes, encrypt: bool) -> StoredFile: ...

    def read(self, row: StoredFile) -> bytes: ...

    def delete(self, s: Session, row: StoredFile) -> None: ...


def _safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", name)[:80] or "file"


class FolderStore:
    """Files under <data>/files/<year>/<random>-<name>; the path is relative to the folder."""

    def __init__(self, root: Path):
        self.root = root

    def save(self, s: Session, name: str, media_type: str, data: bytes, encrypt: bool) -> StoredFile:
        relative = Path(str(datetime.now(UTC).year)) / f"{uuid.uuid4().hex}-{_safe(name)}"
        target = self.root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        content = crypto.encrypt_bytes(data) if encrypt else data
        tmp = target.with_suffix(target.suffix + ".tmp")
        tmp.write_bytes(content)
        tmp.replace(target)  # never a half-written file under the real name
        row = StoredFile(store="folder", name=name, media_type=media_type, size=len(data),
                         sha256=hashlib.sha256(data).hexdigest(), location=str(relative), encrypted=encrypt)
        s.add(row)
        s.flush()
        return row

    def _path(self, row: StoredFile) -> Path:
        path = (self.root / row.location).resolve()
        if not path.is_relative_to(self.root.resolve()):
            raise ValueError("file outside the store")
        return path

    def read(self, row: StoredFile) -> bytes:
        content = self._path(row).read_bytes()
        return crypto.decrypt_bytes(content) if row.encrypted else content

    def delete(self, s: Session, row: StoredFile) -> None:
        self._path(row).unlink(missing_ok=True)
        s.delete(row)


def store() -> FileStore:
    return FolderStore(settings().data_dir / "files")
