"""The club's files in the shared folder: each lies there once, new ones are sent, deleted ones go.

What people want to read (receipts, minutes, donation receipts) lies there as the normal file in a folder per year
(Kristian, 2026-12-22: „Lesbarkeit geht vor. Zumindest optional“): `2026/Barkasse/2026-03-12 Beleg 12 Bälle.pdf`. SEPA
files, bank statements and what members and coaches handed in (bank details, signatures) never do, nor the pictures of
the website, which nobody looks for there; with the switch off, nothing does. Those lie encrypted with the club's data
key under a name that says nothing.

Which file lies where travels inside the encrypted state (`Documents`). Every computer keeps its own copy, encrypted
like before, and the checksum in the database decides: a file somebody changed or deleted in the folder is put back.
Copies of the club's documents that lie elsewhere in its folders go (`sweep`), a file that never was one stays.
"""

import contextlib
import hashlib
import json
import logging
import re
import sqlite3
import time
import unicodedata
from collections.abc import Iterator
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from zoneinfo import ZoneInfo

from .. import crypto, filestore
from ..config import settings
from . import folder

log = logging.getLogger("vereinsheim.shared")

SEALED_FOLDER = f"{folder.STATES}/documents"
# What a file belongs to (StoredFile.owner before the colon). Every kind is in one of the two sets (a test asks).
# What members and coaches handed in is readable too: the club chose that (decisions 2026-12-22).
READABLE = {"pc_entry", "asm_meeting", "don_receipt", "member", "cp_declaration", "qual_record"}
SEALED = {"fee_run", "cp_run", "payment_import", "hp_photo", "hp_event", "tr_exercise"}
GIVE_UP = 10  # so many files that cannot be written in one go: the rest waits for the next look
KEEP_SUMS = 5000  # checksums of deleted documents that are remembered

_NAMES = {
    "pc_entry": {"de": "Barkasse", "en": "Petty cash"},
    "asm_meeting": {"de": "Versammlungen", "en": "Assemblies"},
    "don_receipt": {"de": "Spenden", "en": "Donations"},
    "member": {"de": "Mitglieder", "en": "Members"},
    "cp_declaration": {"de": "Übungsleiter", "en": "Coaches"},
    "qual_record": {"de": "Qualifikationen", "en": "Qualifications"},
    "receipt": {"de": "Beleg", "en": "Receipt"},
    "application": {"de": "Aufnahmeantrag", "en": "Application"},
    "cancellation": {"de": "Kündigung", "en": "Cancellation"},
    "withdrawal": {"de": "Rücktritt", "en": "Withdrawal"},
    "declaration": {"de": "Erklärung", "en": "Declaration"},
}
# day and words of a file's name, per kind; `f` is the row of stored_file, `:id` what it belongs to
_WORDS = {
    "pc_entry": "SELECT day, 'receipt', label, text FROM pc_entry WHERE id = :id",
    "asm_meeting": "SELECT day, title, :stem FROM asm_meeting WHERE id = :id",
    "don_receipt": "SELECT issued_on, :stem, donor_name FROM don_receipt WHERE id = :id",
    "member": "SELECT d.created_at, d.kind, m.first_name, m.last_name FROM member_document d "
              "JOIN member m ON m.id = d.member_id WHERE d.file_id = :file",
    "cp_declaration": "SELECT d.declared_on, 'declaration', d.year, m.first_name, m.last_name FROM cp_declaration d "
                      "LEFT JOIN member m ON m.id = d.member_id WHERE d.id = :id",
    "qual_record": "SELECT q.obtained_on, t.name, m.first_name, m.last_name FROM qual_record q "
                   "JOIN qual_type t ON t.id = q.type_id JOIN member m ON m.id = q.member_id WHERE q.id = :id",
}

_OURS = ("pc_entry", "member", "cp_declaration")  # their first word is one of ours, not the club's


@dataclass
class Documents:
    readable: bool = True
    lang: str = "de"  # of the names; the club's folder keeps the one it was set up with
    paths: dict[str, str] = field(default_factory=dict)  # location in the file store -> path in the shared folder
    gone: list[str] = field(default_factory=list)  # still to be removed from the folder
    sums: dict[str, str] = field(default_factory=dict)  # location -> SHA-256 of the content
    old: list[str] = field(default_factory=list)  # checksums of documents that were deleted

    def forget_branch(self, other: "Documents") -> None:
        """Another version of the data does not count: what only that one put into the folder goes."""
        self.gone = [*self.gone, *other.gone, *other.paths.values()]
        self.old = [*self.old, *other.old, *other.sums.values()]

    @classmethod
    def load(cls, path: Path) -> "Documents":
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return cls(bool(data["readable"]), str(data["lang"]), dict(data["paths"]), list(data["gone"]),
                       dict(data["sums"]), list(data["old"]))
        except (OSError, ValueError, KeyError, TypeError):
            return cls(readable=False)  # not known: rather nothing readable

    def dump(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)


@dataclass(frozen=True)
class Row:
    id: int
    location: str
    owner: str
    name: str
    size: int
    sha256: str
    encrypted: bool
    created_at: str


def rows(conn: sqlite3.Connection) -> Iterator[Row]:
    for r in conn.execute("SELECT id, location, owner, name, size, sha256, encrypted, created_at FROM stored_file "
                          "WHERE store = 'folder' ORDER BY id"):
        if not r[1].startswith(f"{filestore.TEMPORARY}/"):
            yield Row(r[0], r[1], r[2], r[3], r[4], r[5], bool(r[6]), r[7])


# --- where a file lies ------------------------------------------------------------------------------------------------

def _clean(text: str) -> str:
    """A name every system takes: Windows allows the fewest characters, and no dot or space at the end."""
    text = unicodedata.normalize("NFC", re.sub(r'[<>:"/\\|?*\x00-\x1f\x7f]+', " ", text))
    text = " ".join(text.split())[:100]
    while len(text.encode()) > 200:  # most systems count a name's bytes, and take 255
        text = text[:-1]
    return text.rstrip(". ")


def _day(value: str) -> str:
    """The club's day of a time that is kept in UTC; a day stays as it is."""
    if len(value) <= 10:
        return value
    at = datetime.fromisoformat(value)
    return (at if at.tzinfo else at.replace(tzinfo=UTC)).astimezone(ZoneInfo(settings().timezone)).date().isoformat()


def _readable_path(conn: sqlite3.Connection, row: Row, lang: str) -> str:
    kind, _, number = row.owner.partition(":")
    ending = Path(row.name).suffix.lower()
    words = conn.execute(_WORDS[kind], {"id": number, "file": row.id, "stem": Path(row.name).stem}).fetchone()
    day, *rest = words or (row.created_at, Path(row.name).stem)
    day = _day(day or row.created_at)
    ours = words is not None and kind in _OURS  # a word the club typed stays as it is
    named = [_NAMES[w][lang] if n == 0 and ours and w in _NAMES else str(w) for n, w in enumerate(rest) if w]
    return f"{day[:4]}/{_NAMES[kind][lang]}/{_clean(' '.join([day, *named]))}{ending}"


def plan(conn: sqlite3.Connection, before: Documents) -> Documents:
    """Where every file of this database belongs in the folder."""
    after = Documents(before.readable, before.lang if before.lang in ("de", "en") else "en")
    taken: set[str] = set()
    for row in rows(conn):
        mark = hashlib.sha256(row.location.encode()).hexdigest()
        if after.readable and row.owner.partition(":")[0] in READABLE:
            path = _readable_path(conn, row, after.lang)
            if path.casefold() in taken:
                stem, dot, ending = path.rpartition(".")
                path = f"{stem} ({mark[:6]}){dot}{ending}" if dot else f"{path} ({mark[:6]})"
        else:
            path = f"{SEALED_FOLDER}/{mark[:32]}"
        taken.add(path.casefold())
        after.paths[row.location] = path
        after.sums[row.location] = row.sha256
    now = set(after.sums.values())
    after.old = [x for x in dict.fromkeys([*before.old, *before.sums.values()]) if x not in now][-KEEP_SUMS:]
    after.gone = sorted({p for p in [*before.gone, *before.paths.values()] if p.casefold() not in taken})
    return after


def _inside(root: Path, path: str) -> Path:
    parts = path.split("/")
    if not path or any(p in ("", ".", "..") or "\\" in p or ":" in p for p in parts):
        raise ValueError("outside the shared folder")
    folder_ = root
    for part in parts[:-1]:
        folder_ = folder_ / part
        if folder_.is_symlink():
            raise ValueError("outside the shared folder")
    return folder_ / parts[-1]


# --- sending and fetching ---------------------------------------------------------------------------------------------

def _is(row: Row, content: bytes) -> bool:
    return len(content) == row.size and hashlib.sha256(content).hexdigest() == row.sha256


def _sealed(path: str) -> bool:
    return path.startswith(SEALED_FOLDER + "/")


def _read(row: Row, path: str, full: Path) -> bytes | None:
    """The file's content from the shared folder, if it is whole and the right one."""
    try:
        content = full.read_bytes()
        if _sealed(path):
            content = crypto.decrypt_bytes(content)
    except (OSError, crypto.InvalidToken):
        return None
    return content if _is(row, content) else None


class Checked:
    """What was found right in the folder, with size and time, so that nothing is read twice."""

    def __init__(self, file: Path):
        self.file = file
        try:
            data = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        self.known: dict[str, list[str | int]] = data if isinstance(data, dict) else {}

    def note(self, path: str, location: str, full: Path) -> None:
        with contextlib.suppress(OSError):
            st = full.stat()
            self.known[path] = [location, st.st_size, st.st_mtime_ns]

    def right(self, path: str, location: str, full: Path) -> bool:
        try:
            st = full.stat()
        except OSError:
            return False
        return self.known.get(path) == [location, st.st_size, st.st_mtime_ns]

    def save(self, paths: set[str]) -> None:
        self.known = {p: v for p, v in self.known.items() if p in paths}
        tmp = self.file.with_name(self.file.name + ".new")
        tmp.write_text(json.dumps(self.known, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.file)


def send(root: Path, conn: sqlite3.Connection, docs: Documents, files: Path, checked: Checked,
         skip: dict[str, str] | None = None) -> dict[str, str]:
    """Put every file into the folder that is not there as it should be. `skip`: where files lay at the last look, those
    are not looked at again. Returns the files that could not be written (location -> path): one name the drive does not
    take must not keep back everything else."""
    store = filestore.FolderStore(files)
    failed: dict[str, str] = {}
    for row in rows(conn):
        path = docs.paths[row.location]
        if skip is not None and skip.get(row.location) == path:
            continue
        if len(failed) >= GIVE_UP:
            failed[row.location] = path
            continue
        full = _inside(root, path)
        if checked.right(path, row.location, full):
            continue
        if _read(row, path, full) is None:
            try:
                stored = store.root.joinpath(row.location).read_bytes()
                if _sealed(path):
                    content = stored if row.encrypted else crypto.encrypt_bytes(stored)
                else:
                    content = crypto.decrypt_bytes(stored) if row.encrypted else stored
            except (FileNotFoundError, crypto.InvalidToken):
                log.warning("file %s cannot be read here, so it is not sent", row.id)
                continue
            try:
                folder.put(root, full, content)
            except OSError as exc:
                if not root.is_dir():  # not this file's fault
                    raise
                log.warning("document %s could not be written into the shared folder: %s", row.id, exc)
                failed[row.location] = path
                continue
        checked.note(path, row.location, full)
    checked.save(set(docs.paths.values()))
    return failed


def fetch(root: Path, conn: sqlite3.Connection, docs: Documents, files: Path, checked: Checked | None = None) -> int:
    """Fetch what this computer lacks; returns how many files have not arrived in the folder yet."""
    store = filestore.FolderStore(files)
    waiting = 0
    for row in rows(conn):
        target = store.root / row.location
        if target.is_file():
            continue
        path = docs.paths.get(row.location, "")
        try:
            full = _inside(root, path)
            content = _read(row, path, full) if path else None
        except ValueError:
            content = None
        if content is None:
            waiting += 1
            continue
        store.put(row.location, crypto.encrypt_bytes(content) if row.encrypted else content)
        if checked is not None:
            checked.note(path, row.location, full)
    return waiting


def remove(root: Path, gone: list[str]) -> list[str]:
    """Delete files that no longer belong to the club, and folders that are empty then; returns what stayed (open in a
    program, for example), to be tried again."""
    left = []
    for path in gone:
        try:
            full = _inside(root, path)
            folder.patiently(partial(full.unlink, missing_ok=True))
        except OSError:
            left.append(path)
            continue
        except ValueError:
            continue
        for parent in list(full.parents)[: len(path.split("/")) - 1]:
            try:
                parent.rmdir()
            except OSError:  # not empty
                break
    return left


def _same(path: str) -> str:
    """Macs and some drives write ä as a and two dots, Windows ignores upper case."""
    return unicodedata.normalize("NFC", path).casefold()


def sweep(root: Path, docs: Documents, sums: set[str]) -> int:
    """Remove copies of the club's documents that lie where none belongs: renamed by somebody, doubled by the cloud,
    left by a version of the data that does not count. `sums`: the checksums that make a file one of the club's; any
    other file somebody put there stays. Encrypted files nobody knows go after a while."""
    known = {_same(p) for p in docs.paths.values()}
    names = {_same(n) for words in _NAMES.values() for n in words.values()}
    removed = 0
    for year in root.iterdir() if root.is_dir() else ():
        if not re.fullmatch(r"\d{4}", year.name) or year.is_symlink() or not year.is_dir():
            continue
        for kind in list(year.iterdir()):
            if _same(kind.name) not in names or kind.is_symlink() or not kind.is_dir():
                continue
            for p in list(kind.iterdir()):
                if _same(f"{year.name}/{kind.name}/{p.name}") in known or p.is_symlink() or not p.is_file():
                    continue
                with contextlib.suppress(OSError):
                    if hashlib.sha256(p.read_bytes()).hexdigest() in sums:
                        p.unlink()
                        removed += 1
            for empty in (kind, year):
                with contextlib.suppress(OSError):
                    empty.rmdir()
    sealed = root / SEALED_FOLDER
    for p in list(sealed.iterdir()) if sealed.is_dir() else ():
        with contextlib.suppress(OSError):
            if _same(f"{SEALED_FOLDER}/{p.name}") not in known and p.is_file() \
                    and time.time() - p.stat().st_mtime > folder.KEEP_DAYS * 86400:
                p.unlink()
                removed += 1
    return removed
