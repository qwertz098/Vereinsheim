"""Encrypt everything again with the first data key: every column named `*_enc`, every `*_enc` value in the stored
settings, and every encrypted file. The columns are found by their name, so a new module needs no entry here."""

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from . import crypto, db, filestore, worker
from .models import Base, StoredFile

log = logging.getLogger("vereinsheim.keys")


@dataclass
class Rotated:
    values: int = 0
    files: int = 0
    unreadable: int = 0  # left as they are: no key given can read them (or the file is missing)

    def again(self, token: str) -> str:
        try:
            new = crypto.reencrypt(token)
        except crypto.InvalidToken:
            self.unreadable += 1
            return token
        self.values += 1
        return new

    def settings(self, value: Any) -> Any:
        if isinstance(value, dict):
            return {k: self.again(v) if k.endswith("_enc") and isinstance(v, str) and v else self.settings(v)
                    for k, v in value.items()}
        return [self.settings(v) for v in value] if isinstance(value, list) else value


def _rotate(s: Session, store: filestore.FileStore) -> Rotated:
    done = Rotated()
    for name, table in Base.metadata.tables.items():
        for column in [c.name for c in table.columns if c.name.endswith("_enc")]:
            rows = s.execute(text(f'SELECT rowid, "{column}" FROM "{name}" WHERE "{column}" <> \'\''))  # noqa: S608
            for rowid, value in rows.all():
                s.execute(text(f'UPDATE "{name}" SET "{column}" = :v WHERE rowid = :id'),  # noqa: S608
                          {"v": done.again(value), "id": rowid})
    for key, value in s.execute(text("SELECT key, value FROM setting WHERE value LIKE '%_enc\"%'")).all():
        before = json.loads(value)
        after = done.settings(before)
        if after != before:
            s.execute(text("UPDATE setting SET value = :v WHERE key = :k"),
                      {"v": json.dumps(after, ensure_ascii=False), "k": key})
    for row in s.scalars(select(StoredFile).where(StoredFile.encrypted.is_(True))):
        try:
            store.rewrite(row, store.read(row))
        except (crypto.InvalidToken, FileNotFoundError):
            done.unreadable += 1
        else:
            done.files += 1
    if done.unreadable:
        log.warning("%d encrypted values or files cannot be read with any data key and stay as they are",
                    done.unreadable)
    return done


@worker.housekeeping
def encrypt_open_files() -> None:
    """Files stored before every file was encrypted (pictures of the website and of exercises, attachments of events),
    also from a restored backup. Each gets a new place, so an interrupted run leaves the row and its file as they
    were; one short transaction per file."""
    with db.session() as s:
        waiting = list(s.scalars(select(StoredFile.id).where(StoredFile.encrypted.is_(False))))
    for file_id in waiting:
        try:
            with db.session(write=True) as s:
                if (row := s.get(StoredFile, file_id)) is not None and not row.encrypted:
                    filestore.store_of(row).encrypt(s, row)
        except (OSError, ValueError) as exc:  # missing, or not to be written now: tried again within the hour
            log.warning("file %s is not encrypted yet: %s", file_id, type(exc).__name__)


def rotate() -> Rotated:
    """The club's data, in one transaction. Both keys read a file, so an interrupted run is simply done again."""
    with db.session(write=True) as s:
        return _rotate(s, filestore.store())


def rotate_copy(db_path: Path, files: Path) -> Rotated:
    """A database and its files that are not in use (a backup being restored), before they become the club's data."""
    engine = db.make_engine(db_path)
    try:
        with db.session_for(engine, write=True) as s:
            done = _rotate(s, filestore.FolderStore(files))
            s.commit()
            return done
    finally:
        engine.dispose()
