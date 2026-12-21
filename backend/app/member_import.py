"""Member list import (Kristian, 2026-12-20: "Mitgliederliste" when switching to Vereinsheim; "so ein Excel-Template
… wo man das dann bequem am Rechner reinkopieren kann").

The board uploads a CSV file (UTF-8, UTF-16 or Windows-1252, separated by ; or , or tab; Excel's `sep=;` line is
honoured) or an Excel file (XLSX; LibreOffice and OpenOffice save it too), maps the columns (guessed from German and
English headers), sees a preview with the problems of every row, the families and the unknown departments, and imports
the good rows. Every member is made by `member_create` (its checks and the audit log apply), each row in a savepoint of
its own, and is tagged with the import (`import_batch`, `import_line`), so the members of one import can be listed and
a batch sent twice (a retry after a lost answer) never makes anyone twice.

The import is stateless: each call sends the file again with the same mapping; the web app imports in batches of rows
(`start`, `count`) and shows the progress, so no request runs for long and nothing waits on the server. Rows already
in Vereinsheim count as duplicates; exact matches (same name, birthday and member number, or this import's own row)
are never imported again, even with duplicates=import. Families (rows with the same value in the family column) are
made after the last batch, only of members of this import (or existing members confirmed by birthday or member
number), and only with at least two members.

Personal data stays here: the AI that writes the setup file never sees the member list.

`member_import_template` gives an XLSX template (its example row is on the notes sheet) and a CSV template (its example
row starts with the exact marker "#Example (skipped)" and is the only row skipped that way).
"""

import base64
import binascii
import csv
import hashlib
import io
import re
import zipfile
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Annotated, Any, Literal, NamedTuple

from pydantic import Field, StringConstraints, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import demoguard, iban
from . import settings as club_settings
from .commands import CommandError, Context, FileResult, command, run
from .db import fold
from .feeruns import uses_sepa
from .i18n import LANGUAGES, message, validation_text
from .members import ACCOUNT_MAX, Day, MemberCreate, account_text
from .models import Department, Member, SportGroup
from .schemas import In, Out

MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 10_000  # each batch reads the whole file again: 10 000 rows stay well under a second per call
MAX_UNPACKED = 25 * 1024 * 1024  # an XLSX is a zip: refuse one that unpacks to more (zip bomb)
MAX_SHARED_STRINGS = 10 * 1024 * 1024  # the shared strings are held in memory even in read-only mode
MAX_EMPTY_RUN = 1000  # this many empty rows in a row end the sheet (formatted but empty rows down to 1 048 576)
PREVIEW_ROWS = 500  # rows with problems shown in the preview; the counts cover all
OK_SAMPLES = 5  # rows without problems shown in the preview
PREVIEW_FAMILIES = 200
MAX_FAMILY = 30  # members of one family (family_create)
NOTES_MAX = 4000

# The importable fields, in the order of the template. Labels and help texts are in i18n.py (import_col_*,
# import_help_*); the labels of every language are also recognised as headers.
FIELDS = ("member_no", "first_name", "last_name", "birth_date", "gender", "street", "postcode", "city", "country",
          "phone", "mobile", "email", "joined_on", "left_on", "departments", "groups", "family", "account_holder",
          "iban", "account_details", "bic", "mandate_ref", "mandate_signed_on", "notes")
EXTRA_FIELDS = ("full_name",)  # only by mapping or a header such as "Name" without a first-name column
REQUIRED = ("first_name", "last_name", "joined_on")
DATE_FIELDS = ("birth_date", "joined_on", "left_on", "mandate_signed_on")
# text cells in the template
TEXT_FIELDS = ("member_no", "postcode", "phone", "mobile", "iban", "account_details", "bic", "mandate_ref")
ONE_LINE_FIELDS = ("member_no", "first_name", "last_name", "full_name", *DATE_FIELDS)  # a line break: open quote
WIDTHS = {"street": 26, "email": 28, "iban": 28, "account_details": 30,
          "notes": 40, "account_holder": 22, "departments": 20, "groups": 20,
          "family": 26}

# Further headers seen in lists and exports of other club software (folded: lower case, no accents, letters and
# digits only).
ALIASES: dict[str, tuple[str, ...]] = {
    "member_no": ("mitgliedsnummer", "mitgliedsnr", "mitgliednr", "mitglnr", "mglnr", "nr", "nummer", "memberno",
                  "membernumber", "memberid", "mitgliedernummer"),
    "first_name": ("vorname", "vornamen", "firstname", "givenname", "forename"),
    "last_name": ("nachname", "familienname", "zuname", "lastname", "surname", "familyname"),
    "full_name": ("vollername", "fullname", "mitglied", "member", "name"),
    "birth_date": ("geburtsdatum", "geboren", "gebdatum", "geburtstag", "gebam", "birthdate", "dateofbirth", "dob",
                   "birthday", "born"),
    "gender": ("geschlecht", "gender", "sex", "anrede", "salutation"),
    "street": ("strasse", "strassehausnummer", "strassenr", "adresse", "anschrift", "street", "address",
               "streetaddress"),
    "postcode": ("plz", "postleitzahl", "postcode", "zip", "zipcode", "postalcode"),
    "city": ("ort", "wohnort", "stadt", "city", "town", "place"),
    "country": ("land", "country"),
    "phone": ("telefon", "tel", "telefonnummer", "festnetz", "phone", "telephone", "phonenumber", "landline"),
    "mobile": ("mobil", "handy", "mobilnummer", "handynummer", "mobiltelefon", "mobile", "cell", "cellphone",
               "mobilephone"),
    "email": ("email", "emailadresse", "mail", "emailaddress"),
    "joined_on": ("eintritt", "eintrittsdatum", "mitgliedseit", "beitritt", "beitrittsdatum", "joined", "joinedon",
                  "joindate", "membersince", "entrydate", "dateofentry"),
    "left_on": ("austritt", "austrittsdatum", "left", "lefton", "leavingdate", "exitdate", "enddate"),
    "departments": ("abteilung", "abteilungen", "bereich", "bereiche", "sparte", "sparten", "department",
                    "departments", "section", "sections"),
    "groups": ("gruppe", "gruppen", "kurs", "kurse", "trainingsgruppe", "group", "groups", "team", "mannschaft"),
    "family": ("familie", "familiennr", "familiennummer", "familienid", "family", "familyid", "household",
               "haushalt"),
    "account_holder": ("kontoinhaber", "inhaber", "kontoinhaberin", "accountholder", "accountowner", "accountname"),
    "iban": ("iban", "ibannr", "kontonummeriban"),
    "bic": ("bic", "swift", "swiftbic"),
    "account_details": ("kontoverbindung", "bankverbindung", "kontoangaben", "accountdetails", "bankdetails",
                        "bankaccount", "accountnumber", "kontonummer"),
    "mandate_ref": ("mandatsreferenz", "mandatsref", "mandatsnummer", "mandatereference", "mandateref", "mandateid"),
    "mandate_signed_on": ("mandatsdatum", "mandatvom", "unterschriftsdatum", "datumdesmandats", "mandatedate",
                          "mandatesignedon", "dateofsignature", "signedon"),
    "notes": ("bemerkung", "bemerkungen", "notiz", "notizen", "kommentar", "hinweis", "notes", "note", "comment",
              "comments", "remarks"),
}


def _key(header: str) -> str:
    return re.sub(r"[^a-z0-9]", "", fold(header))


def _label(name: str, lang: str) -> str:
    return message(f"import_col_{name}", lang)


def example_marker(lang: str) -> str:
    return "#" + message("import_example", lang)


EXAMPLE_MARKERS = {example_marker(lang) for lang in LANGUAGES}


def _header_index() -> dict[str, str]:
    out: dict[str, str] = {}
    for name in (*FIELDS, *EXTRA_FIELDS):
        for lang in ("en", "de"):
            out.setdefault(_key(_label(name, lang)), name)
    for name, keys in ALIASES.items():
        for k in keys:
            out.setdefault(k, name)
    return out


def guess(headers: list[str]) -> list[str]:
    """The field of each column ("" = not imported); a field goes to its first column only."""
    index = _header_index()
    out: list[str] = []
    taken: set[str] = set()
    for h in headers:
        name = index.get(_key(h), "")
        if name in taken:
            name = ""
        if name:
            taken.add(name)
        out.append(name)
    # "Name" next to "Vorname" is the last name
    if "full_name" in out and "first_name" in out and "last_name" not in out:
        out[out.index("full_name")] = "last_name"
    return out


# --- reading the file ----------------------------------------------------------------------------------------------

@dataclass
class Table:
    kind: Literal["csv", "xlsx"]
    encoding: str
    separator: str
    headers: list[str]
    rows: list[tuple[int, list[Any]]]  # (line or row number in the file, cells)
    examples: int = 0  # example rows of the template, skipped


def _cell_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return str(value).strip()


def _empty(cells: list[Any]) -> bool:
    return not any(_cell_text(c) for c in cells)


def _example(cells: list[Any]) -> bool:
    """The template's example row: its first filled cell is exactly the marker. Other rows that start with "#"
    (#NV, #N/A, #12) are read like any row."""
    first = next((t for t in (_cell_text(c) for c in cells) if t), "")
    return first in EXAMPLE_MARKERS


def _decode(raw: bytes) -> tuple[str, str]:
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw[3:].decode("utf-8", errors="replace"), "UTF-8"
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):  # Excel's "Unicode text" is UTF-16 with a BOM
        return raw.decode("utf-16", errors="replace"), "UTF-16"
    try:
        return raw.decode("utf-8"), "UTF-8"
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace"), "Windows-1252"


_SEP_LINE = re.compile(r'^\s*"?sep=(.)"?\s*$', re.IGNORECASE)


def _separator(text: str) -> tuple[str, str]:
    """The separator and the text to read: Excel's `sep=;` first line is honoured and removed; otherwise the
    separator found most often on the first non-empty line (the headers)."""
    lines = text.splitlines(keepends=True)
    first = next((i for i, line in enumerate(lines) if line.strip()), None)
    if first is None:
        return ";", text
    m = _SEP_LINE.match(lines[first])
    if m and m.group(1) in ";,\t|":
        return m.group(1), "".join(lines[first + 1:])
    head = lines[first]
    counts = {sep: head.count(sep) for sep in (";", ",", "\t")}
    best = max(counts, key=lambda k: counts[k])
    return (best if counts[best] else ";"), text


def _read_csv(raw: bytes) -> Table:
    text, encoding = _decode(raw)
    separator, text = _separator(text)
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=separator)
    headers: list[str] | None = None
    rows: list[tuple[int, list[Any]]] = []
    examples = 0
    try:
        for cells in reader:
            if headers is None:
                if any(c.strip() for c in cells):
                    headers = [c.strip() for c in cells]
                continue
            if _empty(cells):
                continue
            if _example(cells):
                examples += 1
                continue
            rows.append((reader.line_num, cells))
            if len(rows) > MAX_ROWS:
                raise CommandError("import_too_many_rows", 400, MAX_ROWS)
    except csv.Error as exc:  # a field larger than the limit: nearly always a quotation mark that is not closed
        raise CommandError("import_bad_csv", 400, reader.line_num) from exc
    if headers is None:
        raise CommandError("import_empty", 400)
    return Table("csv", encoding, separator, headers, rows, examples)


def _read_xlsx(raw: bytes) -> Table:
    from openpyxl import load_workbook  # loaded on the first import only

    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            names = z.namelist()
            if "mimetype" in names and b"opendocument" in z.read("mimetype"):
                raise CommandError("import_ods", 400)
            infos = z.infolist()
            if sum(i.file_size for i in infos) > MAX_UNPACKED or any(
                    i.filename.lower() == "xl/sharedstrings.xml" and i.file_size > MAX_SHARED_STRINGS for i in infos):
                raise CommandError("import_unpacked_too_large", 400)
        # Python's XML parser (expat >= 2.4.1) is not open to entity expansion attacks; openpyxl never loads
        # external entities.
        book = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    except CommandError:
        raise
    except Exception as exc:  # noqa: BLE001 - any broken file is the same answer for the board
        raise CommandError("import_bad_file", 400) from exc
    headers: list[str] | None = None
    rows: list[tuple[int, list[Any]]] = []
    examples = empty_run = 0
    try:
        sheet = book.worksheets[0]
        for number, cells in enumerate(sheet.iter_rows(values_only=True), start=1):
            values = list(cells)
            if headers is None:
                if not _empty(values):
                    headers = [_cell_text(c) for c in values]
                continue
            if _empty(values):
                empty_run += 1
                if empty_run >= MAX_EMPTY_RUN:
                    break
                continue
            empty_run = 0
            if _example(values):
                examples += 1
                continue
            rows.append((number, values))
            if len(rows) > MAX_ROWS:
                raise CommandError("import_too_many_rows", 400, MAX_ROWS)
    except CommandError:
        raise
    except Exception as exc:  # noqa: BLE001 - a broken sheet (bad XML, bad cell) is the same answer
        raise CommandError("import_bad_file", 400) from exc
    finally:
        book.close()
    if headers is None:
        raise CommandError("import_empty", 400)
    while headers and not headers[-1]:
        headers.pop()
    return Table("xlsx", "", "", headers, rows, examples)


def read_table(data: str) -> Table:
    try:
        raw = base64.b64decode(data, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise CommandError("import_bad_file", 400) from exc
    if len(raw) > MAX_BYTES:
        raise CommandError("import_too_large", 400, "5 MB")
    if not raw.strip():
        raise CommandError("import_empty", 400)
    if raw.startswith(b"PK\x03\x04"):
        return _read_xlsx(raw)
    if raw.startswith(b"\xd0\xcf\x11\xe0"):
        raise CommandError("import_xls_old", 400)
    return _read_csv(raw)


# --- one row -------------------------------------------------------------------------------------------------------

_DE_DATE = re.compile(r"^(\d{1,2})\.(\d{1,2})\.(\d{2}|\d{4})$")
_ISO_DATE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})(?:[ T].*)?$")
GENDERS = {"f": "f", "w": "f", "weiblich": "f", "female": "f", "frau": "f", "woman": "f", "mrs": "f", "ms": "f",
           "m": "m", "mannlich": "m", "maennlich": "m", "male": "m", "herr": "m", "man": "m", "mr": "m",
           "d": "d", "divers": "d", "diverse": "d", "x": "d"}
COUNTRIES = {"deutschland": "DE", "germany": "DE", "osterreich": "AT", "oesterreich": "AT", "austria": "AT",
             "schweiz": "CH", "switzerland": "CH", "niederlande": "NL", "netherlands": "NL", "frankreich": "FR",
             "france": "FR", "belgien": "BE", "belgium": "BE", "luxemburg": "LU", "luxembourg": "LU",
             "danemark": "DK", "denmark": "DK", "polen": "PL", "poland": "PL", "italien": "IT", "italy": "IT"}
_PHONE = re.compile(r"^[0-9+()/ .-]*$")
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_SPLIT = re.compile(r"[;,/\n]")
_IBAN_LIKE = re.compile(r"^[A-Za-z]{2}\d{2}[A-Za-z0-9 ]{8,}$")
YEARS = (1900, 2100)


def _date(value: Any) -> date | None | Literal["bad", "short"]:
    if isinstance(value, datetime):
        day: date = value.date()
    elif isinstance(value, date):
        day = value
    else:
        text = _cell_text(value)
        if not text:
            return None
        try:
            if m := _DE_DATE.match(text):
                d, month, year = m.groups()
                if len(year) == 2:
                    return "short"
                day = date(int(year), int(month), int(d))
            elif m := _ISO_DATE.match(text):
                day = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            else:
                return "bad"
        except ValueError:
            return "bad"
    return day if YEARS[0] <= day.year <= YEARS[1] else "bad"


def compatible(a: str | None, b: str | None) -> bool:
    """Two birthdays that may belong to one person: equal, or one of them not known. The same rule for rows of the
    file and for members in Vereinsheim."""
    return not a or not b or a == b


class Known(NamedTuple):
    id: int
    birth: str | None
    no: str | None
    first: str
    last: str
    archived: bool = False  # an archived former member: they come back by joining again, not by an import


@dataclass
class Row:
    line: int
    name: str
    payload: dict[str, Any] = field(default_factory=dict)
    text: dict[str, str] = field(default_factory=dict)  # the cells as text, by field
    family: str = ""
    problems: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    duplicate_of: int | None = None  # an existing member
    duplicate_row: int | None = None  # an earlier row of the file
    confirmed: bool = False  # the existing member has the same birthday or member number (not only the name)
    exact: bool = False  # already in Vereinsheim: never imported again
    unknown_departments: list[str] = field(default_factory=list)
    unknown_groups: list[str] = field(default_factory=list)
    no_mandate_date: bool = False

    @property
    def status(self) -> Literal["ok", "problem", "duplicate", "warning"]:
        if self.problems:
            return "problem"
        if self.duplicate_of is not None or self.duplicate_row is not None:
            return "duplicate"
        return "warning" if self.warnings else "ok"


class Lookup:
    """What rows are checked against: departments, groups and today's members (for duplicates, member numbers and
    mandate references); with an import batch also the members that batch has made, by line."""

    def __init__(self, s: Session, batch: str | None = None):
        self.sepa = uses_sepa(s)  # the club collects by direct debit: SEPA IBANs and mandates
        self.departments = {fold(n): i for i, n in s.execute(select(Department.id, Department.name)).all()}
        self.groups: dict[str, list[int]] = {}
        for gid, name in s.execute(select(SportGroup.id, SportGroup.name)).all():
            self.groups.setdefault(fold(name), []).append(gid)
        self.by_name: dict[tuple[str, str], list[Known]] = {}
        self.by_no: dict[str, Known] = {}
        self.by_ref: dict[str, int] = {}
        self.by_line: dict[int, int] = {}
        self.archived: set[int] = set()
        for mid, no, first, last, birth, ref, their_batch, line, archived in s.execute(
                select(Member.id, Member.member_no, Member.first_name, Member.last_name, Member.birth_date,
                       Member.mandate_ref, Member.import_batch, Member.import_line, Member.archived_on)).all():
            known = Known(mid, birth, no, fold(first), fold(last), archived is not None)
            if archived is not None:
                self.archived.add(mid)
            self.by_name.setdefault((known.first, known.last), []).append(known)
            if no:
                self.by_no[no.lower()] = known
            if ref:
                self.by_ref[ref.lower()] = mid
            if batch and their_batch == batch and line is not None:
                self.by_line[line] = mid

    def same_person(self, first: str, last: str, birth: str | None) -> Known | None:
        candidates = self.by_name.get((fold(first), fold(last)), [])
        return next((k for k in candidates if birth and k.birth == birth), None) or next(
            (k for k in candidates if compatible(birth, k.birth)), None)


@dataclass
class Options:
    joined_default: date | None = None
    ignore_unknown: bool = False
    separator: str = ""
    width: int = 0


def _put_in_notes(row: Row, notes: list[str], field_name: str, value: str, lang: str) -> None:
    notes.append(f"{_label(field_name, lang)}: {value}")
    row.warnings.append(message("import_kept_in_notes", lang, _label(field_name, lang), value))


def _names(cell: str, known: dict[str, Any]) -> list[str]:
    """Department or group names of a cell: the whole cell first ("Rehasport, Herz" may be one name), else split at
    ; , / and line breaks."""
    whole = cell.strip()
    if fold(whole) in known:
        return [whole]
    return [n.strip() for n in _SPLIT.split(cell) if n.strip()]


def _open_quote(cells: list[Any], columns: list[str], o: Options) -> bool:
    """A quotation mark that is not closed makes one cell swallow the following lines: a line break in a name, number
    or date, or a cell that holds a row's worth of separators across lines."""
    for name, cell in zip(columns, cells, strict=False):
        if isinstance(cell, str) and "\n" in cell:
            if name in ONE_LINE_FIELDS:
                return True
            if o.separator and cell.count(o.separator) >= max(2, o.width // 2):
                return True
    return False


def parse_row(line: int, cells: list[Any], columns: list[str], lookup: Lookup, lang: str, o: Options) -> Row:
    values: dict[str, Any] = {}
    for name, cell in zip(columns, cells, strict=False):
        if name and name not in values:
            values[name] = cell
    text = {k: _cell_text(v) for k, v in values.items()}
    first, last = text.get("first_name", ""), text.get("last_name", "")
    if text.get("full_name") and not (first and last):
        full = text["full_name"]
        if "," in full:
            last, first = (x.strip() for x in full.split(",", 1))
        elif " " in full:
            first, last = full.rsplit(" ", 1)
    row = Row(line=line, name=f"{first} {last}".strip(), text=text)
    if o.separator and _open_quote(cells, columns, o):
        row.problems.append(message("import_quote", lang, line))
    p: dict[str, Any] = {"first_name": first, "last_name": last}
    notes: list[str] = [text["notes"]] if text.get("notes") else []

    for name in REQUIRED[:2]:
        if not p[name]:
            row.problems.append(message("import_required", lang, _label(name, lang)))

    for name in DATE_FIELDS:
        day = _date(values.get(name))
        if day == "short":
            row.problems.append(message("import_short_year", lang, _label(name, lang), text.get(name, "")))
        elif day == "bad":
            row.problems.append(message("import_bad_date", lang, _label(name, lang), text.get(name, "")))
        elif day is not None:
            p[name] = day.isoformat()
    if "joined_on" not in p:
        if o.joined_default is not None and not text.get("joined_on"):
            p["joined_on"] = o.joined_default.isoformat()
        elif not text.get("joined_on"):
            row.problems.append(message("import_required", lang, _label("joined_on", lang)))

    for name in ("member_no", "street", "city", "account_holder", "mandate_ref"):
        if text.get(name):
            p[name] = text[name]
    if text.get("gender"):
        gender = GENDERS.get(_key(text["gender"]))
        if gender:
            p["gender"] = gender
        else:
            _put_in_notes(row, notes, "gender", text["gender"], lang)
    country = ""
    if text.get("country"):
        raw = text["country"]
        country = (raw.upper() if re.fullmatch(r"[A-Za-z]{2}", raw) else COUNTRIES.get(_key(raw))) or ""
        if country:
            p["country"] = country
        else:
            _put_in_notes(row, notes, "country", raw, lang)
    if text.get("postcode"):
        code = text["postcode"]
        # Excel drops the leading zero of German postcodes (01067 -> 1067)
        p["postcode"] = code.zfill(5) if code.isdigit() and len(code) == 4 and country in ("", "DE") else code
    phone, mobile = text.get("phone", ""), text.get("mobile", "")
    for name, value in (("phone", phone), ("mobile", mobile)):
        if value and not _PHONE.match(value):
            _put_in_notes(row, notes, name, value, lang)
    phone = phone if _PHONE.match(phone) else ""
    mobile = mobile if _PHONE.match(mobile) else ""
    if mobile:
        # the mobile number is the one for WhatsApp and text messages; a landline goes to the notes
        p["phone"] = mobile
        if phone and phone != mobile:
            notes.append(f"{_label('phone', lang)}: {phone}")
            row.warnings.append(message("import_landline_in_notes", lang, phone))
    elif phone:
        p["phone"] = phone
    if text.get("email"):
        if _EMAIL.match(text["email"]):
            p["email"] = text["email"]
        else:
            _put_in_notes(row, notes, "email", text["email"], lang)

    details = account_text(text.get("account_details", ""))
    if text.get("iban"):
        value = iban.normalise(text["iban"])
        problem = iban.problem(value, sepa_only=lookup.sepa)
        if problem == "format" and not lookup.sepa and not details:
            details = account_text(text["iban"])  # outside SEPA: account details that are no IBAN
            row.warnings.append(message("import_iban_as_account", lang))
        elif problem:
            row.problems.append(message(f"bad_iban_{problem}", lang, iban.masked(value) or value[:4]))
        elif not demoguard.iban_allowed(value):
            row.problems.append(message("demo_iban", lang, demoguard.TEST_IBANS[0]))
        else:
            p["iban"] = value
            if not p.get("account_holder"):
                p["account_holder"] = row.name
                row.warnings.append(message("import_holder_default", lang, row.name))
            if not p.get("mandate_signed_on") and lookup.sepa:
                row.no_mandate_date = True
                row.warnings.append(message("import_no_mandate_date", lang))
    if details:
        if "iban" in p:
            row.problems.append(message("account_both", lang))
        elif len(details) > ACCOUNT_MAX:
            row.problems.append(message("import_account_long", lang, ACCOUNT_MAX))
        else:
            p["account_details"] = details
            if not p.get("account_holder"):
                p["account_holder"] = row.name
                row.warnings.append(message("import_holder_default", lang, row.name))
    if text.get("bic"):
        bic = iban.normalise_bic(text["bic"])
        if iban.bic_ok(bic):
            p["bic"] = bic
        else:
            row.problems.append(message("bad_bic", lang, bic))
    if (text.get("mandate_ref") or text.get("mandate_signed_on")) and not lookup.sepa:
        p.pop("mandate_ref", None)
        p.pop("mandate_signed_on", None)
        row.warnings.append(message("import_mandate_ignored", lang))
    elif (text.get("mandate_ref") or text.get("mandate_signed_on")) and "iban" not in p and not row.problems:
        row.warnings.append(message("import_mandate_without_iban", lang))

    if text.get("departments"):
        deps: list[dict[str, Any]] = []
        for name in _names(text["departments"], lookup.departments):
            did = lookup.departments.get(fold(name))
            if did is None:
                row.unknown_departments.append(name)
                if o.ignore_unknown:
                    row.warnings.append(message("import_unknown_department_left_out", lang, name))
                else:
                    row.problems.append(message("import_unknown_department", lang, name))
            elif p.get("joined_on") and all(d["department_id"] != did for d in deps):
                deps.append({"department_id": did, "joined_on": p["joined_on"]})
        p["departments"] = deps
    if text.get("groups"):
        groups: list[dict[str, Any]] = []
        for name in _names(text["groups"], lookup.groups):
            ids = lookup.groups.get(fold(name), [])
            if not ids:
                row.unknown_groups.append(name)
                if o.ignore_unknown:
                    row.warnings.append(message("import_unknown_group_left_out", lang, name))
                else:
                    row.problems.append(message("import_unknown_group", lang, name))
            elif len(ids) > 1:
                row.problems.append(message("import_group_ambiguous", lang, name))
            elif all(g["group_id"] != ids[0] for g in groups):
                groups.append({"group_id": ids[0]})
        p["groups"] = groups
    row.family = text.get("family", "")
    if notes:
        joined = "\n".join(notes)
        if len(joined) > NOTES_MAX:
            row.warnings.append(message("import_notes_cut", lang, NOTES_MAX))
        p["notes"] = joined[:NOTES_MAX]

    if not row.problems:
        try:
            MemberCreate.model_validate(p)
        except ValidationError as exc:
            for e in exc.errors():
                name = str(e["loc"][0]) if e.get("loc") else ""
                label = _label(name, lang) if name in FIELDS else name
                row.problems.append(message("import_invalid", lang, label, validation_text(e, lang)))
        birth, joined_on, left = p.get("birth_date"), p.get("joined_on"), p.get("left_on")
        if birth and joined_on and birth > joined_on:
            row.problems.append(message("born_after_joined", lang))
        if left and joined_on and left < joined_on:
            row.problems.append(message("left_before_joined", lang))
    row.payload = p

    if first and last:
        no = p.get("member_no")
        known = lookup.same_person(first, last, p.get("birth_date"))
        by_no = lookup.by_no.get(no.lower()) if no else None
        if known is None and by_no is not None and (by_no.first, by_no.last) == (fold(first), fold(last)):
            known = by_no
        if by_no is not None and (known is None or by_no.id != known.id):
            row.problems.append(message("member_no_taken", lang, no))
        if known is not None:
            row.duplicate_of = known.id
            if known.archived:
                row.warnings.append(message("import_duplicate_archived", lang, known.no or known.id))
            same_no = bool(no and known.no and no.lower() == known.no.lower())
            row.confirmed = bool(p.get("birth_date") and p.get("birth_date") == known.birth) or same_no
            row.exact = same_no and p.get("birth_date") == known.birth
        ref = p.get("mandate_ref")
        owner = lookup.by_ref.get(ref.lower()) if ref else None
        if owner is not None and owner != row.duplicate_of:
            row.problems.append(message("mandate_ref_taken", lang, ref))
    return row


def parse_rows(s: Session, table: Table, columns: list[str], lang: str, o: Options,
               batch: str | None = None) -> list[Row]:
    lookup = Lookup(s, batch)
    o.separator = table.separator
    o.width = len(table.headers)
    rows: list[Row] = []
    names: dict[tuple[str, str], list[tuple[int, str | None]]] = {}
    numbers: dict[str, int] = {}
    refs: dict[str, int] = {}
    for line, cells in table.rows:
        row = parse_row(line, cells, columns, lookup, lang, o)
        mine = lookup.by_line.get(line)
        if mine is not None:  # made by this import in an earlier call: a retry never makes it again
            row.duplicate_of, row.exact, row.confirmed = mine, True, True
        no, ref = row.payload.get("member_no"), row.payload.get("mandate_ref")
        if no and mine is None:
            if no.lower() in numbers:
                row.problems.append(message("import_no_twice", lang, no, numbers[no.lower()]))
            numbers.setdefault(no.lower(), line)
        if ref and mine is None:
            if ref.lower() in refs:
                row.problems.append(message("import_ref_twice", lang, ref, refs[ref.lower()]))
            refs.setdefault(ref.lower(), line)
        key = (fold(row.payload.get("first_name", "")), fold(row.payload.get("last_name", "")))
        birth = row.payload.get("birth_date")
        if key[0] and key[1]:
            earlier = next((n for n, b in names.get(key, []) if compatible(b, birth)), None)
            if earlier is not None and row.duplicate_of is None:
                row.duplicate_row = earlier
            names.setdefault(key, []).append((line, birth))
        rows.append(row)
    return rows


# --- families ------------------------------------------------------------------------------------------------------

def _joins(r: Row, duplicates: str) -> bool:
    """Whether the row's member can be put into a family of this import: a member it makes, or an existing member
    confirmed by birthday or member number (a namesake never)."""
    if r.problems or not r.family:
        return False
    if r.duplicate_of is not None:
        return r.confirmed or (duplicates == "import" and not r.exact)
    if r.duplicate_row is not None:
        return duplicates == "import"
    return True


def family_rows(rows: list[Row], duplicates: str) -> list[tuple[str, list[Row]]]:
    out: dict[str, tuple[str, list[Row]]] = {}
    for r in rows:
        if _joins(r, duplicates):
            out.setdefault(fold(" ".join(r.family.split())), (r.family, []))[1].append(r)
    return list(out.values())


class FamilyOut(Out):
    name: str
    members: list[str]
    payer: str  # "" nobody (no IBAN)
    made: bool  # False: not made (one member, too many)
    texts: list[str]


def _family_preview(name: str, rows: list[Row], lang: str) -> FamilyOut:
    texts: list[str] = []
    payer = next((r for r in rows if r.payload.get("iban")), None)
    made = MAX_FAMILY >= len(rows) >= 2
    if len(rows) < 2:
        texts.append(message("import_family_single", lang))
    elif len(rows) > MAX_FAMILY:
        texts.append(message("import_family_too_big", lang, len(rows), MAX_FAMILY))
    if made and payer is None:
        texts.append(message("import_family_no_payer", lang))
    if made and payer is not None:
        for r in rows:
            if r is not payer and r.payload.get("iban") and r.payload["iban"] != payer.payload["iban"]:
                texts.append(message("import_family_other_iban", lang, payer.name, r.name))
    return FamilyOut(name=name, members=[r.name for r in rows], payer=payer.name if payer else "", made=made,
                     texts=texts)


# --- commands ------------------------------------------------------------------------------------------------------

FileData = Annotated[str, StringConstraints(max_length=MAX_BYTES * 4 // 3 + 16, strip_whitespace=True)]


class ImportIn(In):
    file: FileData = Field(description="The file (CSV or XLSX), base64")
    mapping: dict[str, str] | None = Field(default=None, description="Column number (from 0) -> field; \"\" skips the "
                                    "column. Left out: guessed from the headers.")
    joined_default: Day | None = Field(default=None, description="Joining day for rows without one")
    duplicates: Literal["skip", "import"] = Field(
        default="skip", description="Possible duplicates: skipped (default) or imported anyway. Exact matches (same "
        "name, birthday and member number, or a row this import has made) are never imported again.")
    ignore_unknown: bool = Field(default=False, description="Unknown departments and groups: left out of the row "
                                 "(with a warning) instead of a problem that skips the row")


class ColumnOut(Out):
    index: int
    header: str
    field: str
    samples: list[str]


class RowOut(Out):
    line: int
    name: str
    status: Literal["ok", "problem", "duplicate", "warning"]
    texts: list[str]
    duplicate_of: int | None
    duplicate_row: int | None
    exact: bool


class SampleOut(Out):
    line: int
    name: str
    values: dict[str, str]  # field -> text as read (IBANs masked)


class ImportPreview(Out):
    kind: str
    encoding: str
    separator: str
    columns: list[ColumnOut]
    fields: list[str]  # every field a column can be mapped to
    total: int
    counts: dict[str, int]  # ok, warning, duplicate, problem
    rows: list[RowOut]  # rows that are not plainly ok (at most PREVIEW_ROWS)
    rows_more: int  # such rows beyond PREVIEW_ROWS
    samples: list[SampleOut]  # the first rows without problems, as they will be imported
    families: list[FamilyOut]  # at most PREVIEW_FAMILIES
    families_total: int  # families the import makes
    unknown_departments: dict[str, int]  # name -> rows
    unknown_groups: dict[str, int]
    notices: list[str]  # remarks about the whole file
    names_missing: bool  # no column holds the names yet: map one first
    one_column: bool  # the file has one column only: perhaps another separator


def _columns(table: Table, mapping: dict[str, str] | None) -> list[str]:
    if mapping is None:
        return guess(table.headers)
    width = max([len(table.headers), *(len(c) for _, c in table.rows[:1])])
    columns = [""] * width
    for key, name in mapping.items():
        if not key.isdigit() or int(key) >= width:
            raise CommandError("import_bad_column", 400, key)
        if name and name not in (*FIELDS, *EXTRA_FIELDS):
            raise CommandError("import_unknown_field", 400, name)
        columns[int(key)] = name
    used = [c for c in columns if c]
    if len(used) != len(set(used)):
        twice = next(c for c in used if used.count(c) > 1)
        raise CommandError("import_field_twice", 400, twice)
    return columns


def _need_names(columns: list[str]) -> None:
    if not ({"first_name", "last_name"} <= set(columns) or "full_name" in columns):
        raise CommandError("import_no_names", 400)


def _texts(r: Row, lang: str) -> list[str]:
    if r.problems:
        return list(r.problems)
    if r.exact:
        return [message("import_already_there", lang)]
    return list(r.warnings)


def _row_out(r: Row, lang: str) -> RowOut:
    return RowOut(line=r.line, name=r.name, status=r.status, texts=_texts(r, lang), duplicate_of=r.duplicate_of,
                  duplicate_row=r.duplicate_row, exact=r.exact)


def _mask(value: str) -> str:
    """IBAN-like values are masked in every column, whatever it is mapped to: the preview may be on a shared
    screen."""
    if _IBAN_LIKE.match(value.strip()):
        normal = iban.normalise(value)
        return iban.masked(normal) or normal[:4]
    return value


def _sample(r: Row) -> dict[str, str]:
    """The row's cells as read (IBANs masked); the phone as it will be stored (the mobile wins)."""
    out = {k: _mask(v) if k not in ("iban", "account_details") or _IBAN_LIKE.match(v.strip()) else "••••"
           for k, v in r.text.items() if v and k not in ("phone", "mobile")}
    if r.payload.get("phone"):
        out["phone"] = r.payload["phone"]
    return out


def _options(p: ImportIn) -> Options:
    return Options(joined_default=p.joined_default, ignore_unknown=p.ignore_unknown)


def _count(names: list[list[str]]) -> dict[str, int]:
    out: dict[str, int] = {}
    shown: dict[str, str] = {}
    for row in names:
        for name in dict.fromkeys(fold(n) for n in row):
            out[name] = out.get(name, 0) + 1
        for n in row:
            shown.setdefault(fold(n), n)
    return {shown[k]: v for k, v in sorted(out.items(), key=lambda kv: (-kv[1], kv[0]))}


@command("member_import_preview", "Read a member list (CSV or XLSX) and check every row: problems (missing names "
         "or joining day, bad dates or IBAN, unknown departments, member numbers or mandate references taken or "
         "twice in the file), possible duplicates of members (same name and birthday, or one of them without "
         "birthday) and of earlier rows, and the families the import would make. Nothing is written.",
         input=ImportIn, output=ImportPreview, method="POST", path="/members/import/preview", write=False,
         audit=False, tag="members")
def member_import_preview(ctx: Context, p: ImportIn) -> ImportPreview:
    lang = ctx.lang
    table = read_table(p.file)
    columns = _columns(table, p.mapping)
    names = {"first_name", "last_name"} <= set(columns) or "full_name" in columns
    rows = parse_rows(ctx.session, table, columns, lang, _options(p)) if names else []
    counts = {"ok": 0, "warning": 0, "duplicate": 0, "problem": 0}
    for r in rows:
        counts[r.status] += 1
    not_ok = [r for r in rows if r.status != "ok"]
    samples: list[list[str]] = [[] for _ in table.headers]
    for _, cells in table.rows[:3]:
        for i in range(len(table.headers)):
            samples[i].append(_mask(_cell_text(cells[i])) if i < len(cells) else "")
    good = [SampleOut(line=r.line, name=r.name, values=_sample(r)) for r in rows
            if r.status in ("ok", "warning")][:OK_SAMPLES]
    families = [(name, members) for name, members in family_rows(rows, p.duplicates)]
    notices: list[str] = []
    if table.examples:
        notices.append(message("import_examples_skipped", lang, table.examples))
    without_date = sum(1 for r in rows if r.no_mandate_date and not r.problems)
    if without_date:
        notices.append(message("import_no_mandate_date_count", lang, without_date))
    one_column = len(table.headers) == 1 and table.kind == "csv"
    if one_column:
        notices.append(message("import_one_column", lang))
    return ImportPreview(
        kind=table.kind, encoding=table.encoding, separator=table.separator,
        columns=[ColumnOut(index=i, header=h, field=columns[i] if i < len(columns) else "", samples=samples[i])
                 for i, h in enumerate(table.headers)],
        fields=[*FIELDS, *EXTRA_FIELDS], total=len(rows), counts=counts,
        rows=[_row_out(r, lang) for r in not_ok[:PREVIEW_ROWS]], rows_more=max(0, len(not_ok) - PREVIEW_ROWS),
        samples=good,
        families=[_family_preview(name, members, lang) for name, members in families[:PREVIEW_FAMILIES]],
        families_total=sum(1 for _, m in families if MAX_FAMILY >= len(m) >= 2),
        unknown_departments=_count([r.unknown_departments for r in rows]),
        unknown_groups=_count([r.unknown_groups for r in rows]),
        notices=notices, names_missing=not names, one_column=one_column)


class ImportRun(ImportIn):
    batch: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{4,40}$")] = Field(
        description="The same id for every call of one import (e.g. the time it began); imported members are "
        "tagged with it and the file line, so a call sent twice makes nobody twice")
    start: int = Field(default=0, ge=0, description="First row of this batch (counted from 0 among the data rows)")
    count: int = Field(default=250, ge=1, le=1000, description="Rows in this batch")


class ImportError_(Out):
    line: int
    name: str
    text: str


class FamilyError(Out):
    name: str
    text: str


class ImportResult(Out):
    total: int
    done: int  # rows handled so far (start + this batch)
    next: int | None  # start of the next batch; None: finished
    imported: int
    skipped_problems: int
    skipped_duplicates: int
    errors: list[ImportError_]
    families_created: int
    families_unchanged: int
    family_errors: list[FamilyError]


def _reserve_numbers(s: Session, rows: list[Row]) -> None:
    """Members without a number get the next free one: first move the counter past the plain numbers in the file,
    so a row imported earlier never takes the number a later row asks for (also one with a problem now, which the
    board may fix and import later)."""
    numbers = [int(n) for r in rows if (n := r.payload.get("member_no")) and n.isascii() and n.isdigit()
               and len(n) <= 9]
    if not numbers:
        return
    counter = club_settings.load(s, "counters", club_settings.Counters)
    if counter.member_no < max(numbers):
        club_settings.store(s, "counters", club_settings.Counters(member_no=max(numbers)))


@command("member_import", "Import the good rows of a member list (same file and mapping as the preview) through "
         "member_create, in batches: call again with `start` = `next` and the same `batch` until `next` is null. "
         "Rows with problems are skipped, duplicates too (unless duplicates=import); exact matches are never "
         "imported again. After the last batch, rows with the same family value become a family (at least two "
         "members of this import).", input=ImportRun, output=ImportResult, method="POST", path="/members/import",
         audit=False, tag="members")
def member_import(ctx: Context, p: ImportRun) -> ImportResult:
    s = ctx.session
    table = read_table(p.file)
    columns = _columns(table, p.mapping)
    _need_names(columns)
    rows = parse_rows(s, table, columns, ctx.lang, _options(p), p.batch)
    _reserve_numbers(s, rows)
    batch = rows[p.start:p.start + p.count]
    result = ImportResult(total=len(rows), done=min(len(rows), p.start + p.count), next=None, imported=0,
                          skipped_problems=0, skipped_duplicates=0, errors=[], families_created=0,
                          families_unchanged=0, family_errors=[])
    for r in batch:
        if r.problems:
            result.skipped_problems += 1
            continue
        duplicate = r.duplicate_of is not None or r.duplicate_row is not None
        if r.exact or (duplicate and p.duplicates == "skip"):
            result.skipped_duplicates += 1
            continue
        try:
            with s.begin_nested():
                made = run(ctx, "member_create", r.payload)
                member = s.get(Member, made.id)
                assert member is not None  # noqa: S101 - just made
                member.import_batch, member.import_line = p.batch, r.line
                s.flush()
            result.imported += 1
        except CommandError as exc:
            result.errors.append(ImportError_(line=r.line, name=r.name, text=exc.text(ctx.lang)))
    if p.start + p.count < len(rows):
        result.next = p.start + p.count
    else:
        s.flush()
        _families(ctx, rows, p, result)
    return result


def _families(ctx: Context, rows: list[Row], p: ImportRun, result: ImportResult) -> None:
    """Rows with the same family value whose members this import made (or confirmed): one new family of that name;
    the first of them with an IBAN pays. A family that is already made (the same import again) stays as it is."""
    s = ctx.session
    lang = ctx.lang
    lookup = Lookup(s, p.batch)
    for name, members in family_rows(rows, p.duplicates):
        ids: list[int] = []
        for r in members:
            mid = lookup.by_line.get(r.line)
            if mid is None and r.duplicate_of is not None and r.confirmed and r.duplicate_of not in lookup.archived:
                mid = r.duplicate_of
            if mid is not None and mid not in ids:
                ids.append(mid)
        if len(ids) < 2:
            if len(members) >= 2:  # rows failed on import
                result.family_errors.append(FamilyError(name=name, text=message("import_family_single", lang)))
            continue
        if len(ids) > MAX_FAMILY:
            result.family_errors.append(FamilyError(name=name, text=message(
                "import_family_too_big", lang, len(ids), MAX_FAMILY)))
            continue
        found = {m.id: m for m in s.scalars(select(Member).where(Member.id.in_(ids)))}
        people = [found[i] for i in ids]
        families = {m.family_id for m in people}
        if len(families) == 1 and None not in families:
            result.families_unchanged += 1
            continue
        elsewhere = [f"{m.first_name} {m.last_name}" for m in people if m.family_id is not None]
        if elsewhere:
            result.family_errors.append(FamilyError(name=name, text=message(
                "import_family_elsewhere", lang, ", ".join(elsewhere))))
            continue
        payer = next((m.id for m in people if m.iban_enc), None)
        try:
            with s.begin_nested():
                run(ctx, "family_create", {"name": " ".join(name.split())[:200], "member_ids": ids,
                                           "payer_member_id": payer})
            result.families_created += 1
        except CommandError as exc:
            result.family_errors.append(FamilyError(name=name, text=exc.text(lang)))


# --- the template --------------------------------------------------------------------------------------------------

class TemplateQuery(In):
    format: Literal["xlsx", "csv"] = "xlsx"
    lang: Literal["en", "de"] | None = None  # default: the request's language


def _example_row(lang: str) -> dict[str, str]:
    de = lang == "de"
    return {
        "member_no": "", "first_name": "Erika", "last_name": "Mustermann",
        "birth_date": "15.04.2012" if de else "2012-04-15", "gender": "w" if de else "f",
        "street": "Musterweg 1", "postcode": "01067", "city": "Dresden", "country": "DE",
        "phone": "0351 123456", "mobile": "0170 1234567", "email": "erika@example.org",
        "joined_on": "01.01.2020" if de else "2020-01-01", "left_on": "",
        "departments": "Turnen" if de else "Gymnastics", "groups": "",
        "family": "Mustermann, Musterweg 1",
        "account_holder": "Max Mustermann", "iban": "DE02120300000000202051", "account_details": "", "bic": "",
        "mandate_ref": "", "mandate_signed_on": "01.01.2020" if de else "2020-01-01",
        "notes": "",
    }


def _xlsx_template(lang: str) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.datavalidation import DataValidation

    last = 1_048_576  # Excel's last row: formats and checks hold for the whole column
    book = Workbook()
    sheet = book.active
    assert sheet is not None  # noqa: S101 - a new workbook always has a sheet
    sheet.title = message("import_sheet_members", lang)
    head_font, head_fill = Font(bold=True), PatternFill("solid", fgColor="DDE6F0")
    date_format = "DD.MM.YYYY" if lang == "de" else "YYYY-MM-DD"
    for col, name in enumerate(FIELDS, start=1):
        letter = get_column_letter(col)
        cell = sheet.cell(row=1, column=col, value=_label(name, lang))
        cell.font, cell.fill = head_font, head_fill
        dim = sheet.column_dimensions[letter]
        dim.width = max(WIDTHS.get(name, 14), len(_label(name, lang)) + 3)
        if name in TEXT_FIELDS:
            dim.number_format = "@"
        elif name in DATE_FIELDS:
            dim.number_format = date_format
    sheet.freeze_panes = "A2"
    genders = '"w,m,d"' if lang == "de" else '"f,m,d"'
    gender_col = get_column_letter(FIELDS.index("gender") + 1)
    gender = DataValidation(type="list", formula1=genders, allow_blank=True, errorStyle="warning")
    sheet.add_data_validation(gender)
    gender.add(f"{gender_col}2:{gender_col}{last}")
    for name in DATE_FIELDS:
        letter = get_column_letter(FIELDS.index(name) + 1)
        # a warning only: a date typed as text (01.02.2020) is read by the import as well
        check = DataValidation(type="date", operator="between", formula1="DATE(1900,1,1)",
                               formula2="DATE(2100,12,31)", allow_blank=True, showErrorMessage=True,
                               errorStyle="warning", errorTitle=_label(name, lang),
                               error=message("import_hint_date", lang))
        sheet.add_data_validation(check)
        check.add(f"{letter}2:{letter}{last}")

    notes = book.create_sheet(message("import_sheet_notes", lang))
    notes.column_dimensions["A"].width = 22
    notes.column_dimensions["B"].width = 14
    notes.column_dimensions["C"].width = 90
    notes.append([message("import_notes_title", lang)])
    notes["A1"].font = Font(bold=True, size=13)
    for line in ("import_notes_intro", "import_notes_example", "import_notes_family", "import_notes_paste",
                 "import_hint_date"):
        notes.append([message(line, lang)])
    notes.append([])
    notes.append([message("import_notes_column", lang), message("import_notes_needed", lang),
                  message("import_notes_meaning", lang), message("import_notes_example_value", lang)])
    for c in notes[notes.max_row]:
        c.font, c.fill = head_font, head_fill
    notes.column_dimensions["D"].width = 30
    example = _example_row(lang)
    for name in FIELDS:
        needed = message("import_required_yes" if name in REQUIRED else "import_required_no", lang)
        notes.append([_label(name, lang), needed, message(f"import_help_{name}", lang), example[name]])
        notes.cell(row=notes.max_row, column=3).alignment = Alignment(wrap_text=True, vertical="top")
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def _csv_template(lang: str) -> bytes:
    out = io.StringIO()
    writer = csv.writer(out, delimiter=";" if lang == "de" else ",", lineterminator="\r\n")
    writer.writerow([_label(n, lang) for n in FIELDS])
    example = _example_row(lang)
    example["member_no"] = example_marker(lang)
    writer.writerow([example[n] for n in FIELDS])
    return "\ufeff".encode() + out.getvalue().encode("utf-8")  # the BOM makes Excel read UTF-8


@command("member_import_template", "A template for the member list, as XLSX (Excel, LibreOffice, OpenOffice; the "
         "example row is on the notes sheet) or CSV (the example row starts with the marker \"#Example (skipped)\" "
         "and is skipped), with the headers the import recognises without mapping.",
         input=TemplateQuery, output=None, method="GET", path="/members/import/template", tag="members")
def member_import_template(ctx: Context, p: TemplateQuery) -> FileResult:
    lang = p.lang or ("de" if ctx.lang == "de" else "en")
    if p.format == "csv":
        content, media = _csv_template(lang), "text/csv; charset=utf-8"
    else:
        content = _xlsx_template(lang)
        media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    name = message("import_template_file", lang)
    return FileResult(content, media, hashlib.sha256(content).hexdigest()[:16], filename=f"{name}.{p.format}")
