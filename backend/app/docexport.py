"""All documents of the club in one zip, readable without Vereinsheim (Kristian, 2026-12-22: „Unterlagen bei
Serverbetrieb verschlüsseln. Backup bzw. Export ermöglichen unverschlüsselt.“).

In the data volume every file is encrypted with VH_DATA_KEY; the zip holds them decrypted, in a folder per year and
kind with names people can read (`filenames.py`), a table of contents (`index.csv`) and a note. Built like the other
unencrypted downloads by a background job of `backup.py` (backup role only, asked for with "understood", audited) or
on the server with `python -m app.cli export-documents <file.zip>`.
"""

import csv
import hashlib
import io
import sqlite3
import zipfile
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from . import backupfile, crypto, filenames, filestore, sheets, sqlitefile
from .i18n import message

PACKED = {".pdf", ".jpg", ".jpeg", ".png", ".webp", ".zip", ".xlsx"}  # compressed already: only stored


@dataclass
class Exported:
    files: int = 0
    unreadable: list[str] = field(default_factory=list)  # missing, damaged, or no data key fits


def write(out_path: Path, db_file: Path, files: Path, lang: str,
          progress: Callable[[int, int], None] | None = None) -> Exported:
    """`db_file`: a snapshot of the database, `files`: the folder of the file store. A file that cannot be read is
    named in the zip and in the result; it does not keep back the others."""
    lang = lang if lang in ("de", "en") else "en"
    done = Exported()
    store = filestore.FolderStore(files)
    delimiter = ";" if lang == "de" else ","
    index = io.StringIO()
    index.write("\ufeff")  # Excel reads UTF-8 only with it
    table = csv.writer(index, delimiter=delimiter, lineterminator="\r\n")
    table.writerow(message("docexport_columns", lang).split("|"))
    taken: set[str] = set()
    conn = sqlite3.connect(sqlitefile.uri(db_file, "mode=ro"), uri=True)
    try:
        with backupfile.private_file(out_path) as raw, zipfile.ZipFile(raw, "w", zipfile.ZIP_DEFLATED) as z:
            found = list(filenames.rows(conn))
            for n, row in enumerate(found, 1):
                if row.kind == "hp_photo" and row.name == "thumb.jpg":
                    continue  # the small copy of a picture that is in the zip already
                path = filenames.unique(filenames.readable(conn, row, lang), row.location, taken)
                taken.add(path.casefold())
                try:
                    content = store.content(row.location, row.encrypted)
                except (OSError, crypto.InvalidToken):
                    content = None
                if content is None or hashlib.sha256(content).hexdigest() != row.sha256:
                    done.unreadable.append(path)
                else:
                    how = zipfile.ZIP_STORED if Path(path).suffix in PACKED else zipfile.ZIP_DEFLATED
                    z.writestr(path, content, how)
                    done.files += 1
                    table.writerow([sheets.defuse(path), row.created_at[:10], len(content), row.sha256])
                if progress:
                    progress(n, len(found))
            z.writestr("index.csv", index.getvalue().encode())
            note = message("docexport_readme", lang)
            if done.unreadable:
                note += "\r\n" + message("docexport_readme_unreadable", lang) + "\r\n" + "\r\n".join(done.unreadable)
            z.writestr("README.txt", note + "\r\n")
    except BaseException:
        out_path.unlink(missing_ok=True)
        raise
    finally:
        conn.close()
    return done
