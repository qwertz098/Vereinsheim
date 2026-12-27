"""Names people can read for the files of the file store, as in a paper folder: year, kind, then day and what it is
(`2026/Barkasse/2026-03-12 Beleg 0012 Bälle.pdf`). In the store itself the names say nothing.

Used by the export of all documents (`docexport.py`) and by the shared folder of the desktop app
(`shared/documents.py`), so a document is called the same everywhere. A changed name moves every such file in the
clubs' shared folders. Works on a plain connection to a copy of the
database, not on a session.
"""

import hashlib
import re
import sqlite3
import unicodedata
from collections.abc import Collection, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from . import filestore
from .config import settings

# Folder per kind of file (StoredFile.owner before the colon). A test asks that every kind stored has one.
FOLDERS = {
    "member": {"de": "Mitglieder", "en": "Members"},
    "cp_declaration": {"de": "Übungsleiter", "en": "Coaches"},
    "cp_run": {"de": "SEPA-Dateien", "en": "SEPA files"},
    "fee_run": {"de": "SEPA-Dateien", "en": "SEPA files"},
    "qual_record": {"de": "Qualifikationen", "en": "Qualifications"},
    "pc_entry": {"de": "Barkasse", "en": "Petty cash"},
    "asm_meeting": {"de": "Versammlungen", "en": "Assemblies"},
    "don_receipt": {"de": "Spenden", "en": "Donations"},
    "hp_photo": {"de": "Website-Bilder", "en": "Website pictures"},
    "hp_event": {"de": "Termine", "en": "Events"},
    "message": {"de": "Nachrichten", "en": "Messages"},
    "tr_exercise": {"de": "Übungen", "en": "Exercises"},
}
OTHER = {"de": "Sonstiges", "en": "Other"}
# the first word of a name, where the kind of document is not clear from its folder
_WORDS = {
    "receipt": {"de": "Beleg", "en": "Receipt"},
    "application": {"de": "Aufnahmeantrag", "en": "Application"},
    "cancellation": {"de": "Kündigung", "en": "Cancellation"},
    "withdrawal": {"de": "Rücktritt", "en": "Withdrawal"},
    "declaration": {"de": "Erklärung", "en": "Declaration"},
    "debits": {"de": "Lastschriften", "en": "Direct debits"},
    "transfers": {"de": "Überweisungen Übungsleiter", "en": "Coach transfers"},
}
_OURS = ("pc_entry", "member", "cp_declaration", "cp_run", "fee_run")  # their first word is one of ours, not the club's
# the day (or time) and the words of a name, per kind. `:id` is what the file belongs
# to, `:file` the row of stored_file, `:stem` its own name without the ending
_QUERIES = {
    "member": "SELECT d.created_at, d.kind, m.first_name, m.last_name "
              "FROM member_document d JOIN member m ON m.id = d.member_id WHERE d.file_id = :file",
    "cp_declaration": "SELECT d.declared_on, 'declaration', d.year, m.first_name, m.last_name "
                      "FROM cp_declaration d LEFT JOIN member m ON m.id = d.member_id WHERE d.id = :id",
    "cp_run": "SELECT coalesce(pay_on, created_at), 'transfers', period_start, period_end "
              "FROM cp_run WHERE id = :id",
    "fee_run": "SELECT coalesce(collection_date, created_at), 'debits', period_start, period_end "
               "FROM fee_run WHERE id = :id",
    "qual_record": "SELECT r.obtained_on, t.name, m.first_name, m.last_name FROM qual_record r "
                   "JOIN qual_type t ON t.id = r.type_id JOIN member m ON m.id = r.member_id WHERE r.id = :id",
    "pc_entry": "SELECT day, 'receipt', label, text FROM pc_entry WHERE id = :id",
    "asm_meeting": "SELECT day, title, :stem FROM asm_meeting WHERE id = :id",
    "don_receipt": "SELECT issued_on, :stem, donor_name FROM don_receipt WHERE id = :id",
    "hp_photo": "SELECT coalesce(b.post_date, e.start_date, p.created_at), coalesce(b.title, e.title), p.caption, "
                "CASE WHEN coalesce(b.title, e.title) IS NULL AND p.caption = '' THEN p.id END FROM hp_photo p "
                "LEFT JOIN hp_post b ON b.id = p.post_id LEFT JOIN hp_event_photo x ON x.photo_id = p.id "
                "LEFT JOIN hp_event e ON e.id = x.event_id WHERE p.id = :id",
    "hp_event": "SELECT start_date, title, :stem FROM hp_event WHERE id = :id",
    "message": "SELECT created_at, subject, :stem FROM message WHERE id = :id",
    "tr_exercise": "SELECT created_at, title FROM tr_exercise WHERE id = :id",
}


@dataclass(frozen=True)
class Row:
    """One file of the store, without temporary downloads."""

    id: int
    location: str
    owner: str
    name: str
    size: int
    sha256: str
    encrypted: bool
    created_at: str

    @property
    def kind(self) -> str:
        return self.owner.partition(":")[0]


def rows(conn: sqlite3.Connection) -> Iterator[Row]:
    for r in conn.execute("SELECT id, location, owner, name, size, sha256, encrypted, created_at FROM stored_file "
                          "WHERE store = 'folder' ORDER BY id"):
        if not r[1].startswith(f"{filestore.TEMPORARY}/"):
            yield Row(r[0], r[1], r[2], r[3], r[4], r[5], bool(r[6]), r[7])


_DIRECTION = re.compile(r"[\u200e\u200f\u202a-\u202e\u2066-\u2069]")  # marks that show a name in another order


def clean(text: str) -> str:
    """A name every system takes: Windows allows the fewest characters, and no dot or space at the end."""
    text = unicodedata.normalize("NFC", re.sub(r'[<>:"/\\|?*\x00-\x1f\x7f]+', " ", _DIRECTION.sub("", text)))
    text = " ".join(text.split())[:100]
    while len(text.encode()) > 200:  # most systems count a name's bytes, and take 255
        text = text[:-1]
    return text.rstrip(". ")


def day_of(value: str) -> str:
    """The club's day of a time that is kept in UTC; a day stays as it is."""
    if len(value) <= 10:
        return value
    at = datetime.fromisoformat(value)
    return (at if at.tzinfo else at.replace(tzinfo=UTC)).astimezone(ZoneInfo(settings().timezone)).date().isoformat()


def readable(conn: sqlite3.Connection, row: Row, lang: str) -> str:
    """The path of a file for people, with `/` between the folders."""
    stem, ending = Path(row.name).stem, Path(row.name).suffix.lower()
    query = _QUERIES.get(row.kind)
    found = conn.execute(query, {"id": row.owner.partition(":")[2], "file": row.id, "stem": stem}).fetchone() \
        if query else None
    day, *words = found or (None, stem)
    day = day_of(day or row.created_at)
    ours = found is not None and row.kind in _OURS  # a word the club typed stays as it is
    named = [_WORDS[w][lang] if n == 0 and ours and w in _WORDS else str(w) for n, w in enumerate(words) if w]
    return f"{day[:4]}/{FOLDERS.get(row.kind, OTHER)[lang]}/{clean(' '.join([day, *named]))}{clean(ending)}"


def mark(location: str) -> str:
    """Tells a file apart without saying anything about it."""
    return hashlib.sha256(location.encode()).hexdigest()


def unique(path: str, location: str, taken: Collection[str]) -> str:
    """`path`, or with a mark in brackets when another file has it (`taken`: casefolded paths; Windows and Macs do not
    tell upper from lower case)."""
    if path.casefold() not in taken:
        return path
    stem, dot, ending = path.rpartition(".")
    note = mark(location)[:6]
    return f"{stem} ({note}){dot}{ending}" if dot and "/" not in ending else f"{path} ({note})"
