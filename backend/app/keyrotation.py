"""Encrypt everything again with the first data key: every column named `*_enc`, every `*_enc` value in the stored
settings, and every encrypted file. The columns are found by their name, so a new module needs no entry here."""

import json
from typing import Any

from sqlalchemy import select, text

from . import crypto, db, filestore
from .models import Base, StoredFile


def _settings(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: crypto.reencrypt(v) if k.endswith("_enc") and isinstance(v, str) else _settings(v)
                for k, v in value.items()}
    return [_settings(v) for v in value] if isinstance(value, list) else value


def rotate() -> tuple[int, int]:
    """(values, files) encrypted again, in one transaction."""
    count = files = 0
    with db.session(write=True) as s:
        for name, table in Base.metadata.tables.items():
            for column in [c.name for c in table.columns if c.name.endswith("_enc")]:
                rows = s.execute(text(f'SELECT rowid, "{column}" FROM "{name}" WHERE "{column}" <> \'\''))  # noqa: S608
                for rowid, value in rows.all():
                    s.execute(text(f'UPDATE "{name}" SET "{column}" = :v WHERE rowid = :id'),  # noqa: S608
                              {"v": crypto.reencrypt(value), "id": rowid})
                    count += 1
        for key, value in s.execute(text("SELECT key, value FROM setting WHERE value LIKE '%_enc\"%'")).all():
            before = json.loads(value)
            after = _settings(before)
            if after != before:
                s.execute(text("UPDATE setting SET value = :v WHERE key = :k"),
                          {"v": json.dumps(after, ensure_ascii=False), "k": key})
                count += 1
        for row in s.scalars(select(StoredFile).where(StoredFile.encrypted.is_(True))):
            store = filestore.store_of(row)
            store.rewrite(row, store.read(row))
            files += 1
    return count, files
