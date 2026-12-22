"""Switching to Vereinsheim with a setup file (Kristian, 2026-12-20: "ein KI-Prompt, was dem Verein hilft, auf
Vereinsheim zu wechseln und Vereinsheim zu brandlabeln").

An AI assistant reads the club's website, flyers, fee rules and statutes (the prompt is in `setup_prompt.py` and the
guide) and writes one JSON setup file. Vereinsheim never lets the AI in: the board uploads the file, sees a preview
(`setup_preview`: what would be created, changed or skipped, and every problem; nothing is written) and then applies
it (`setup_apply`). Every section of the file is optional ("Alles optional, kann, nicht muss").

Applying goes through the existing commands (`commands.run`, so their checks and the audit log apply) in one
transaction; every step runs in a savepoint of its own, so an invalid value is reported and skipped while the rest is
applied. The preview runs exactly the same steps and rolls everything back, so it shows what applying will do.
Applying the same file again changes nothing: departments, groups and categories are found by name, rates by kind,
department, category and start day. Consent texts never go live from a file: they become drafts the board reads,
edits and publishes (`setup_draft_publish`).
"""

import hashlib
import json
import re
from collections.abc import Callable
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Any, ClassVar, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationError,
    model_validator,
)
from pydantic_core import PydanticCustomError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import fees as fee_rules
from . import iban, money
from . import letterhead as club_letterhead
from . import modules as club_modules
from . import settings as club_settings
from .commands import CommandError, Context, FileResult, NotFound, command, run
from .config import settings
from .consents import TERMS_TOPIC, Topic, Wording, current_texts
from .dates import today
from .db import fold
from .feeruns import fee_settings
from .i18n import LANGUAGES, message, validation_text
from .members import member_current
from .models import ConsentText, Department, FeeCategory, FeeRate, Member, SportGroup
from .owntexts import ClubAddress
from .schemas import Empty, In, Out
from .settings import Colour
from .structure import ClubContacts
from .terms import is_link

FORMAT = "vereinsheim-setup"
VERSION = 1
MAX_FILE = 1_000_000  # characters; a setup file is a few kilobytes

Text = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]

# Values of the example in the prompt: an AI that copies them has not read the club's material. The bank data are
# refused, names only flagged (a real Mustermann exists).
EXAMPLE_REFUSED = {"DE02120300000000202051", "DE98ZZZ09999999999"}
EXAMPLE_FLAGGED = ("erika mustermann", "max mustermann", "beispielstadt", "tsv-beispiel.de")


def _year(day: date) -> date:
    if not 1900 <= day.year <= 2100:
        raise PydanticCustomError("vh_year", "the year must be between 1900 and 2100")
    return day


Day = Annotated[date, AfterValidator(_year)]


def _web(value: str) -> str:
    if not re.match(r"^https?://[^\s/]+\.[^\s]+$", value, re.IGNORECASE):
        raise PydanticCustomError("vh_web_address", "not a web address (https://…)")
    return value


WebAddress = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000), AfterValidator(_web)]


def _amount(value: Any) -> Any:
    """The amount as written: a text ("60.00", "1.200,50 €", "CHF 25.–") or a JSON number. It is read with
    `money.parse` once the club's currency is known (`Runner.rate`), so "1.200" is 1200 in euros and more decimals
    than the currency has are refused, never rounded."""
    if isinstance(value, bool):
        return value  # refused by the type below
    if isinstance(value, int | float):
        return format(Decimal(str(value)), "f")
    return value


def _looks_like_amount(value: str) -> str:
    """Refused at once what is no amount in any currency (negative, letters inside); the digits are checked against
    the club's currency later."""
    if money.parse(value, "EUR") is None and money.parse(value, "KWD") is None:
        raise PydanticCustomError("vh_amount", "not an amount")
    return value


Amount = Annotated[str, BeforeValidator(_amount), StringConstraints(strip_whitespace=True, min_length=1,
                                                                     max_length=40), AfterValidator(_looks_like_amount)]


# --- the file format (version 1). Every section and field is optional, except the name of a thing. ----------------

class Part(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # Fields whose invalid value is left out while the rest of the item is kept; None: every field. An invalid value
    # in any other field drops the whole item (a rate without its department would be the base fee).
    lenient: ClassVar[frozenset[str] | None] = None


class SourcePart(Part):
    """Where the AI took the data from (for the board's check)."""

    website: WebAddress | None = None
    documents: list[Text] = Field(default=[], max_length=50)
    made_on: Day | None = None


class ClubPart(Part):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)] | None = None
    short_name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)] | None = None
    primary: Colour | None = Field(default=None, description="Main colour of the club, #rrggbb")
    accent: Colour | None = Field(default=None, description="Second colour of the club, #rrggbb")
    logo_url: WebAddress | None = Field(default=None, description="Where the logo is found, http(s) (the board "
                                        "downloads it and uploads it)")
    currency: Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, pattern=r"^[A-Za-z]{3}$")] | None \
        = Field(default=None, description="The club's currency, ISO 4217 (EUR, CHF, GBP, USD, …)")
    address_form: Literal["sie", "du"] | None = Field(
        default=None, description="How the club's German texts address members: formally (sie) or informally (du)")


class LetterheadPart(Part):
    sender: Annotated[str, StringConstraints(strip_whitespace=True, max_length=600)] | None = Field(
        default=None, description="The club's postal address and contact for the letterhead, one line each (\\n)")
    footer: list[Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]] | None = Field(
        default=None, max_length=3, description="Up to 3 footer columns (board, bank, register and tax number), lines "
        "separated by \\n")


class TermsPart(Part):
    lenient: ClassVar[frozenset[str] | None] = None
    terms_url: WebAddress | None = Field(default=None, description="The club's terms of use on its website (https)")
    privacy_url: WebAddress | None = Field(default=None, description="The club's privacy notice (https)")
    imprint_url: WebAddress | None = Field(default=None, description="The club's imprint (https)")


class ContactsPart(Part):
    contact: Name | None = Field(default=None, description="Main contact person, \"First Last\"")
    deputy: Name | None = Field(default=None, description="Deputy, \"First Last\"")


class GroupPart(ContactsPart):
    lenient: ClassVar[frozenset[str] | None] = frozenset({"description", "contact", "deputy"})
    name: Name
    description: Description | None = None


class DepartmentPart(ContactsPart):
    lenient: ClassVar[frozenset[str] | None] = frozenset({"description", "contact", "deputy"})
    name: Name
    description: Description | None = None
    groups: list[GroupPart] = Field(default=[], max_length=200)


class FeeSettingsPart(Part):
    period_months: Literal[1, 3, 6, 12] | None = None
    year_start_month: int | None = Field(default=None, ge=1, le=12)
    notice_weeks: int | None = Field(default=None, ge=0, le=52)
    proration: Literal["month", "period"] | None = None
    family_cap: bool | None = Field(default=None, description="A family pays at most what its members would pay "
                                    "alone (per base fee and department)")
    creditor_name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=70)] | None = None
    creditor_iban: Annotated[str, StringConstraints(strip_whitespace=True, max_length=42)] | None = None
    creditor_bic: Annotated[str, StringConstraints(strip_whitespace=True, max_length=11)] | None = None
    creditor_id: Annotated[str, StringConstraints(strip_whitespace=True, max_length=35)] | None = None
    remittance: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=140)] | None = None
    admission_from: Day | None = None
    direct_debit: bool | None = Field(default=None, description="Collects fees by SEPA direct debit (euro only)")
    account_details: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] | None = Field(
        default=None, description="The club's account for transfers when it has no IBAN (e.g. a US account and "
        "routing number)")


class CategoryPart(Part):
    lenient: ClassVar[frozenset[str] | None] = frozenset({"sort"})
    name: Name
    age_from: int | None = Field(default=None, ge=0, le=120)
    age_to: int | None = Field(default=None, ge=0, le=120)
    sort: int | None = None


Per = Literal["period", "month", "quarter", "half_year", "year", "once"]
PER_MONTHS = {"month": 1, "quarter": 3, "half_year": 6, "year": 12}


class RatePart(Part):
    lenient: ClassVar[frozenset[str] | None] = frozenset()
    kind: Literal["person", "family", "admission"] = Field(
        default="person", description="person: fee of one member; family: fee of a whole family (instead of the "
        "single fees); admission: one-off fee on joining")
    department: Name | None = Field(default=None, description="Department name; none: the club's base fee. A "
                                    "department fee comes on top of the base fee.")
    category: Name | None = Field(default=None, description="Fee category name (person and admission rates)")
    amount: Amount = Field(description="In the club's currency (major units, e.g. 60.00)")
    per: Per | None = Field(
        default=None, description="What the amount is for: one fee period (default), a month, a quarter, a half "
        "year or a year; admission fees: once (default)")
    valid_from: Day | None = Field(default=None, description="First day; left out: the start of the current fee "
                                   "period")

    @model_validator(mode="after")
    def _per_fits_kind(self) -> "RatePart":
        if self.kind == "admission" and self.per not in (None, "once"):
            raise PydanticCustomError("vh_per_admission", "an admission fee is paid once")
        if self.kind != "admission" and self.per == "once":
            raise PydanticCustomError("vh_per_once", "\"once\" only for admission fees")
        return self


class FeesPart(Part):
    settings: FeeSettingsPart | None = None
    categories: list[CategoryPart] = Field(default=[], max_length=50)
    rates: list[RatePart] = Field(default=[], max_length=500)


class ConsentPart(Part):
    lenient: ClassVar[frozenset[str] | None] = frozenset()
    topic: Topic | None = Field(default=None, description="privacy, rules, data_use, photos, …; left out: made from "
                                "the title")
    required: bool = False
    content: dict[str, Wording] = Field(min_length=1, description="Per language (de, en): title and body (Markdown)")


class GuessPart(Part):
    lenient: ClassVar[frozenset[str] | None] = frozenset({"note"})
    path: Text = Field(description="Which value was guessed, e.g. fees.rates[0].amount")
    note: Text = ""


class SetupFile(Part):
    """A setup file for Vereinsheim (written by an AI assistant from the club's material, checked by the board)."""

    model_config = ConfigDict(extra="forbid", title="Vereinsheim setup file")

    format: Literal["vereinsheim-setup"] = "vereinsheim-setup"
    version: Literal[1] = 1
    source: SourcePart | None = None
    club: ClubPart | None = None
    modules: dict[str, bool] | None = Field(default=None, description="fees, portal, attendance, messages: on/off")
    contacts: ContactsPart | None = Field(default=None, description="The club's contact person and deputy")
    departments: list[DepartmentPart] = Field(default=[], max_length=100)
    groups: list[GroupPart] = Field(default=[], max_length=200, description="Groups without a department")
    fees: FeesPart | None = None
    consents: list[ConsentPart] = Field(default=[], max_length=20)
    letterhead: LetterheadPart | None = None
    terms: TermsPart | None = None
    notes: list[Text] = Field(default=[], max_length=100)
    open_questions: list[Text] = Field(default=[], max_length=100)
    guesses: list[GuessPart] = Field(default=[], max_length=200)


# --- what the board sees -------------------------------------------------------------------------------------------

Action = Literal["create", "update", "unchanged", "draft", "error", "skip"]


class Step(Out):
    section: str  # club, modules, contacts, department, group, fee_settings, category, rate, consent
    path: str  # where in the file, e.g. departments[0].groups[1]
    name: str
    action: Action
    before: dict[str, str] = {}
    after: dict[str, str] = {}
    text: str = ""  # the reason of an error or a skip, or a remark
    guesses: list[str] = []  # the AI's guesses about this step ("path: note")


class Problem(Out):
    path: str
    text: str


class OpenContact(BaseModel):
    where: str  # "Club", a department or "Department › Group"
    role: Literal["contact", "deputy"]
    name: str
    reason: Literal["not_found", "ambiguous"]


class Guess(BaseModel):
    path: str
    note: str


class Draft(BaseModel):
    topic: str
    required: bool
    content: dict[str, Wording]


class Memory(BaseModel):
    """What the last applied file left for the board: notes, open questions, contacts not yet found, drafts."""

    applied_at: str = ""
    website: str = ""
    documents: list[str] = []
    logo_url: str = ""
    notes: list[str] = []
    open_questions: list[str] = []
    guesses: list[Guess] = []
    open_contacts: list[OpenContact] = []
    drafts: list[Draft] = []


class SetupResult(Out):
    applied: bool
    steps: list[Step]
    problems: list[Problem]  # parts of the file that were not understood and are left out
    open_contacts: list[OpenContact]
    logo_url: str
    website: str
    notes: list[str]
    open_questions: list[str]
    guesses: list[Guess]
    counts: dict[str, int]  # per action


class SetupIn(In):
    text: Annotated[str, StringConstraints(max_length=MAX_FILE, strip_whitespace=False)] = Field(
        description="The setup file as it is (JSON; text around it, such as a Markdown code fence, is ignored)")


# --- reading the file ----------------------------------------------------------------------------------------------

_FENCE = re.compile(r"```[a-zA-Z]*[ \t]*\r?\n(.*?)```", re.DOTALL)


def _json(text: str) -> Any:
    """The JSON object of the text: inside a Markdown code fence if there is one (the AI's prose around it may hold
    braces too), else from the first "{" to the last "}"."""
    text = text.lstrip("\ufeff")
    offset = 0
    fence = next((m for m in _FENCE.finditer(text) if "{" in m.group(1)), None)
    if fence is not None:
        offset, text = text[:fence.start(1)].count("\n"), fence.group(1)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise CommandError("setup_not_json", 400, offset + 1, 1)
    try:
        data = json.loads(text[start:end + 1])
    except json.JSONDecodeError as exc:
        line = offset + text[:start].count("\n") + exc.lineno
        raise CommandError("setup_not_json", 400, line, exc.colno) from exc
    except (RecursionError, ValueError) as exc:  # nested too deep, a number too long
        raise CommandError("setup_not_json", 400, offset + 1, 1) from exc
    if _too_deep(data):
        # Newer Pythons parse deep nesting without a RecursionError; the walks below are recursive.
        raise CommandError("setup_not_json", 400, offset + 1, 1)
    return data


MAX_DEPTH = 32  # a setup file needs about 5 levels


def _too_deep(data: Any) -> bool:
    """Whether the parsed JSON nests deeper than MAX_DEPTH (checked without recursion)."""
    stack: list[tuple[Any, int]] = [(data, 1)]
    while stack:
        value, depth = stack.pop()
        if depth > MAX_DEPTH:
            return True
        if isinstance(value, dict):
            stack.extend((v, depth + 1) for v in value.values())
        elif isinstance(value, list):
            stack.extend((v, depth + 1) for v in value)
    return False


def _where(loc: tuple[Any, ...]) -> str:
    out = ""
    for x in loc:
        out += f"[{x}]" if isinstance(x, int) else (f".{x}" if out else str(x))
    return out


def _lenient[T: Part](model: type[T], data: Any, path: str, problems: list[Problem], lang: str) -> T | None:
    """Validate `data` as `model`. Invalid values of the model's lenient fields are reported and left out (the rest
    is kept); an invalid value elsewhere, or a missing name, drops the whole item (reported too)."""
    if not isinstance(data, dict):
        problems.append(Problem(path=path, text=message("setup_not_object", lang)))
        return None
    data = dict(data)
    while True:
        try:
            return model.model_validate(data)
        except ValidationError as exc:
            bad: set[str] = set()
            whole = False
            for e in exc.errors():
                loc = tuple(e.get("loc", ()))
                where = _where(loc)
                problems.append(Problem(path=f"{path}.{where}" if where else path,
                                        text=message("setup_value_left_out", lang, validation_text(e, lang))))
                if loc:
                    bad.add(str(loc[0]))
                else:
                    whole = True
            required = {n for n in bad if n in model.model_fields and model.model_fields[n].is_required()}
            strict = bad - model.lenient if model.lenient is not None else set()
            if whole or not bad or required or strict or not bad & set(data):
                if bad or whole:
                    problems.append(Problem(path=path, text=message("setup_item_left_out", lang)))
                return None
            for name in bad:
                data.pop(name, None)


def _flag_examples(data: Any, path: str, problems: list[Problem], lang: str) -> Any:
    """A copy of the data without the example's bank data (refused), with the example's names flagged."""
    if isinstance(data, dict):
        out = {}
        for key, value in data.items():
            where = f"{path}.{key}" if path else str(key)
            if isinstance(value, str) and iban.normalise(value) in EXAMPLE_REFUSED:
                problems.append(Problem(path=where, text=message("setup_example_refused", lang)))
                continue
            out[key] = _flag_examples(value, where, problems, lang)
        return out
    if isinstance(data, list):
        return [_flag_examples(v, f"{path}[{i}]", problems, lang) for i, v in enumerate(data)]
    if isinstance(data, str) and any(x in fold(data) for x in EXAMPLE_FLAGGED):
        problems.append(Problem(path=path, text=message("setup_example_flagged", lang, data[:80])))
    return data


def _items[T: Part](model: type[T], data: Any, path: str, problems: list[Problem], lang: str,
                         limit: int) -> list[tuple[str, T]]:
    if data is None:
        return []
    if not isinstance(data, list):
        problems.append(Problem(path=path, text=message("setup_not_list", lang)))
        return []
    out = []
    for i, raw in enumerate(data[:limit]):
        item = _lenient(model, raw, f"{path}[{i}]", problems, lang)
        if item is not None:
            out.append((f"{path}[{i}]", item))
    if len(data) > limit:
        problems.append(Problem(path=path, text=message("setup_too_many", lang, limit)))
    return out


class Parsed(BaseModel):
    present: set[str] = set()  # the sections the file has
    source: SourcePart | None = None
    club: ClubPart | None = None
    modules: dict[str, bool] = {}
    contacts: ContactsPart | None = None
    departments: list[tuple[str, DepartmentPart, list[tuple[str, GroupPart]]]] = []
    groups: list[tuple[str, GroupPart]] = []
    fee_settings: FeeSettingsPart | None = None
    categories: list[tuple[str, CategoryPart]] = []
    rates: list[tuple[str, RatePart]] = []
    consents: list[tuple[str, ConsentPart]] = []
    letterhead: LetterheadPart | None = None
    terms: TermsPart | None = None
    notes: list[str] = []
    open_questions: list[str] = []
    guesses: list[Guess] = []


def parse(text: str, lang: str) -> tuple[Parsed, list[Problem]]:
    """The file, section by section: a section or item that does not fit is reported and left out, never the
    whole file (except for a file that is no JSON, no setup file or of a newer version)."""
    data = _json(text)
    if not isinstance(data, dict):
        raise CommandError("setup_not_object_file", 400)
    problems: list[Problem] = []
    if "format" in data and data["format"] != FORMAT:
        raise CommandError("setup_wrong_format", 400, str(data["format"])[:60])
    version = data.get("version")
    if version is None:
        problems.append(Problem(path="version", text=message("setup_no_version", lang, VERSION)))
    elif not isinstance(version, int) or isinstance(version, bool) or version > VERSION or version < 1:
        raise CommandError("setup_version", 400, str(version)[:20], VERSION)
    for key in sorted(set(data) - set(SetupFile.model_fields)):
        problems.append(Problem(path=key, text=message("setup_unknown_section", lang)))
    data = _flag_examples(data, "", problems, lang)

    p = Parsed(present={k for k, v in data.items() if v is not None})
    if data.get("source") is not None:
        p.source = _lenient(SourcePart, data["source"], "source", problems, lang)
    if data.get("club") is not None:
        p.club = _lenient(ClubPart, data["club"], "club", problems, lang)
    if data.get("contacts") is not None:
        p.contacts = _lenient(ContactsPart, data["contacts"], "contacts", problems, lang)
    raw_modules = data.get("modules")
    if isinstance(raw_modules, dict):
        for key, value in raw_modules.items():
            if key not in club_modules.MODULES:
                problems.append(Problem(path=f"modules.{key}", text=message(
                    "setup_unknown_module", lang, ", ".join(club_modules.MODULES))))
            elif not isinstance(value, bool):
                problems.append(Problem(path=f"modules.{key}", text=message("setup_not_bool", lang)))
            elif settings().local and key in club_modules.SERVER_ONLY:
                if value:
                    problems.append(Problem(path=f"modules.{key}", text=message("setup_not_here", lang)))
            else:
                p.modules[key] = value
    elif raw_modules is not None:
        problems.append(Problem(path="modules", text=message("setup_not_object", lang)))

    raw_departments = data.get("departments")
    if isinstance(raw_departments, list):
        if len(raw_departments) > 100:
            problems.append(Problem(path="departments", text=message("setup_too_many", lang, 100)))
        for i, raw in enumerate(raw_departments[:100]):
            path = f"departments[{i}]"
            groups = raw.get("groups") if isinstance(raw, dict) else None
            plain = {k: v for k, v in raw.items() if k != "groups"} if isinstance(raw, dict) else raw
            dep = _lenient(DepartmentPart, plain, path, problems, lang)
            if dep is not None:
                p.departments.append((path, dep, _items(GroupPart, groups, f"{path}.groups", problems, lang, 200)))
    elif raw_departments is not None:
        problems.append(Problem(path="departments", text=message("setup_not_list", lang)))
    p.groups = _items(GroupPart, data.get("groups"), "groups", problems, lang, 200)

    fees_raw = data.get("fees")
    if isinstance(fees_raw, dict):
        for key in sorted(set(fees_raw) - set(FeesPart.model_fields)):
            problems.append(Problem(path=f"fees.{key}", text=message("setup_unknown_section", lang)))
        if fees_raw.get("settings") is not None:
            p.fee_settings = _lenient(FeeSettingsPart, fees_raw["settings"], "fees.settings", problems, lang)
        p.categories = _items(CategoryPart, fees_raw.get("categories"), "fees.categories", problems, lang, 50)
        p.rates = _items(RatePart, fees_raw.get("rates"), "fees.rates", problems, lang, 500)
    elif fees_raw is not None:
        problems.append(Problem(path="fees", text=message("setup_not_object", lang)))
    p.consents = _items(ConsentPart, data.get("consents"), "consents", problems, lang, 20)
    if data.get("letterhead") is not None:
        p.letterhead = _lenient(LetterheadPart, data["letterhead"], "letterhead", problems, lang)
    if data.get("terms") is not None and settings().local:  # they stand on pages for members, which are not there
        problems.append(Problem(path="terms", text=message("setup_not_here", lang)))
    elif data.get("terms") is not None:
        p.terms = _lenient(TermsPart, data["terms"], "terms", problems, lang)

    for key in ("notes", "open_questions"):
        values = data.get(key)
        if isinstance(values, str):
            values = [values]
        if isinstance(values, list):
            texts = [str(v).strip() for v in values if v is not None and str(v).strip()]
            if len(texts) > 100:
                problems.append(Problem(path=key, text=message("setup_too_many", lang, 100)))
            for i, t in enumerate(texts[:100]):
                if len(t) > 1000:
                    problems.append(Problem(path=f"{key}[{i}]", text=message("setup_text_cut", lang, 1000)))
            setattr(p, key, [t[:1000] for t in texts[:100]])
        elif values is not None:
            problems.append(Problem(path=key, text=message("setup_not_list", lang)))
    p.guesses = [Guess(path=g.path, note=g.note)
                 for _, g in _items(GuessPart, data.get("guesses"), "guesses", problems, lang, 200)]
    return p, problems


# --- people named in the file --------------------------------------------------------------------------------------

class People:
    """Finds today's members by a name as the AI wrote it ("Erika Mustermann", "Mustermann, Erika"); case and
    accents do not count. Namesakes are never guessed: the board picks the right one (open contact person)."""

    def __init__(self, s: Session):
        self.by_name: dict[str, set[int]] = {}
        for mid, first, last in s.execute(select(Member.id, Member.first_name, Member.last_name).where(
                member_current(today().isoformat()))).all():
            for key in (f"{first} {last}", f"{last} {first}"):
                self.by_name.setdefault(self._key(key), set()).add(mid)

    @staticmethod
    def _key(name: str) -> str:
        return " ".join(fold(name).replace(",", " ").split())

    def find(self, name: str) -> tuple[int | None, Literal["", "not_found", "ambiguous"]]:
        hits = self.by_name.get(self._key(name), set())
        if len(hits) == 1:
            return next(iter(hits)), ""
        return None, "ambiguous" if hits else "not_found"


# --- applying ------------------------------------------------------------------------------------------------------

def _money(minor: int, currency: str) -> str:
    return money.plain(minor, currency)


class Runner:
    def __init__(self, ctx: Context):
        self.ctx = ctx
        self.s = ctx.session
        self.steps: list[Step] = []
        self.open_contacts: list[OpenContact] = []
        self.named: set[tuple[str, str]] = set()  # (where, role) the file names a contact person for
        self.people = People(self.s)

    def attempt(self, step: Step, work: Callable[[], Any]) -> Any:
        """Run `work` in a savepoint; an error of a command is reported on the step and its changes vanish."""
        self.steps.append(step)
        try:
            with self.s.begin_nested():
                return work()
        except CommandError as exc:
            step.action = "error"
            step.text = exc.text(self.ctx.lang)
            return None

    def keep(self, step: Step) -> None:
        self.steps.append(step)

    def skip(self, step: Step, code: str, *args: Any) -> None:
        step.action = "skip"
        step.text = message(code, self.ctx.lang, *args)
        self.steps.append(step)

    def contacts(self, part: ContactsPart, where: str, current: tuple[int | None, int | None]) -> dict[str, int]:
        """The member ids of the contact persons named in `part` that differ from `current`; names not found are
        listed as open (and the setting stays as it is)."""
        out: dict[str, int] = {}
        roles: tuple[tuple[Literal["contact", "deputy"], str | None, int | None], ...] = (
            ("contact", part.contact, current[0]), ("deputy", part.deputy, current[1]))
        for role, name, now in roles:
            if not name:
                continue
            self.named.add((where, role))
            member_id, reason = self.people.find(name)
            if member_id is None:
                self.open_contacts.append(OpenContact(where=where, role=role, name=name,
                                                      reason="ambiguous" if reason == "ambiguous" else "not_found"))
            elif member_id != now:
                out[f"{role}_member_id"] = member_id
        return out

    def person(self, member_id: int | None) -> str:
        """The name with member number and year of birth, so the board sees which namesake is meant."""
        m = self.s.get(Member, member_id) if member_id else None
        if m is None:
            return ""
        lang = self.ctx.lang
        extra = [message("setup_member_no", lang, m.member_no)] if m.member_no else []
        if m.birth_date:
            extra.append(message("setup_born", lang, m.birth_date[:4]))
        return f"{m.first_name} {m.last_name}" + (f" ({', '.join(extra)})" if extra else "")

    def shown_contacts(self, ids: dict[str, int], target: Any = None) -> tuple[dict[str, str], dict[str, str]]:
        before = {k.removesuffix("_member_id"): self.person(getattr(target, k)) for k in ids} if target else {}
        after = {k.removesuffix("_member_id"): self.person(v) for k, v in ids.items()}
        return before, after

    def change(self, step: Step, work: Callable[[], Any]) -> None:
        if step.action == "unchanged":
            self.keep(step)
        else:
            self.attempt(step, work)

    # -- sections --

    def club(self, part: ClubPart) -> None:
        if part.currency is not None:
            self.currency(part.currency)
        if part.address_form is not None:
            self.address_form(part.address_form)
        look = club_settings.load(self.s, "look", club_settings.ClubLook)
        given = part.model_dump(exclude_none=True, exclude={"logo_url", "currency", "address_form"})
        if not given:
            return
        changes = {k: v for k, v in given.items() if getattr(look, k) != v}
        step = Step(section="club", path="club", name=part.name or look.name,
                    action="update" if changes else "unchanged",
                    before={k: str(getattr(look, k)) for k in changes}, after={k: str(v) for k, v in changes.items()})
        self.change(step, lambda: run(self.ctx, "club_look_update", changes))

    def address_form(self, form: str) -> None:
        now = club_settings.load(self.s, "address", ClubAddress).form
        step = Step(section="club", path="club.address_form", name=form, action="update" if form != now else
                    "unchanged", before={"address_form": now} if form != now else {},
                    after={"address_form": form} if form != now else {})
        self.change(step, lambda: run(self.ctx, "own_texts_update", {"address": form}))

    def letterhead(self, part: LetterheadPart) -> None:
        now = club_letterhead.settings_of(self.s)
        wanted: dict[str, Any] = {}
        if part.sender is not None and part.sender != now.sender:
            wanted["sender"] = part.sender
        if part.footer is not None and part.footer != now.footer:
            wanted["footer"] = part.footer
        step = Step(section="letterhead", path="letterhead", name="", action="update" if wanted else "unchanged",
                    before={k: "\n".join(getattr(now, k)) if k == "footer" else getattr(now, k) for k in wanted},
                    after={k: "\n".join(v) if k == "footer" else v for k, v in wanted.items()})
        self.change(step, lambda: run(self.ctx, "letterhead_settings_update", wanted))

    def terms(self, part: TermsPart, drafts: dict[str, Draft]) -> None:
        """Privacy notice and imprint are links the pages show; the terms of use, which bind people, become a draft
        the board publishes."""
        if part.terms_url is not None:
            if not is_link(part.terms_url):
                step = Step(section="terms", path="terms.terms_url", name=message("terms_title_terms", self.ctx.lang),
                            action="error", text=message("terms_bad_link", self.ctx.lang))
                self.keep(step)
            else:
                self.consent("terms.terms_url", ConsentPart(topic=TERMS_TOPIC, required=True, content={
                    lang: Wording(title=message("terms_title_terms", lang), body=part.terms_url)
                    for lang in LANGUAGES}), drafts, section="terms")
        published = {d.doc: d for d in run(self.ctx, "terms_settings", {}).items}
        for doc in ("privacy", "imprint"):
            url = getattr(part, f"{doc}_url")
            if url is None:
                continue
            now = published[doc]
            same = now.mode == "link" and now.url == url
            step = Step(section="terms", path=f"terms.{doc}_url", name=message(f"terms_title_{doc}", self.ctx.lang),
                        action="unchanged" if same else "update", before={} if same else {"url": now.url},
                        after={} if same else {"url": url})
            body = {"doc": doc, "mode": "link", "url": url}
            self.change(step, lambda body=body: run(self.ctx, "terms_publish", body))  # type: ignore[misc]

    def currency(self, code: str) -> None:
        now = club_settings.currency(self.s)
        step = Step(section="club", path="club.currency", name=code, action="update" if code != now else "unchanged",
                    before={"currency": now} if code != now else {}, after={"currency": code} if code != now else {})
        self.change(step, lambda: run(self.ctx, "club_currency_update", {"currency": code}))

    def modules(self, wanted: dict[str, bool]) -> None:
        now = club_modules.enabled(self.s)
        changes = {k: v for k, v in wanted.items() if now.get(k) != v}
        step = Step(section="modules", path="modules", name="", action="update" if changes else "unchanged",
                    before={k: str(now[k]).lower() for k in changes},
                    after={k: str(v).lower() for k, v in changes.items()})
        self.change(step, lambda: run(self.ctx, "club_modules_update", changes))

    def club_contacts(self, part: ContactsPart) -> None:
        now = club_settings.load(self.s, "contacts", ClubContacts)
        ids = self.contacts(part, message("setup_the_club", self.ctx.lang),
                            (now.contact_member_id, now.deputy_member_id))
        before, after = self.shown_contacts(ids, now)
        step = Step(section="contacts", path="contacts", name="", action="update" if ids else "unchanged",
                    before=before, after=after)
        self.change(step, lambda: run(self.ctx, "club_contacts_update", ids))

    def _level(self, step: Step, found: Any, part: DepartmentPart | GroupPart, ids: dict[str, int]) -> dict[str, Any]:
        changes: dict[str, Any] = dict(ids)
        if part.description is not None and part.description != found.description:
            changes["description"] = part.description
        step.before, step.after = self.shown_contacts(ids, found)
        if "description" in changes:
            step.before["description"], step.after["description"] = found.description, changes["description"]
        step.action = "update" if changes else "unchanged"
        return changes

    def department(self, path: str, part: DepartmentPart) -> int | None:
        found = self.s.scalar(select(Department).where(func.vh_fold(Department.name) == fold(part.name)))
        ids = self.contacts(part, part.name, (found.contact_member_id, found.deputy_member_id) if found
                            else (None, None))
        if found is None:
            body: dict[str, Any] = {"name": part.name, "description": part.description or "", **ids}
            step = Step(section="department", path=path, name=part.name, action="create",
                        after={"description": part.description or "", **self.shown_contacts(ids)[1]})
            made = self.attempt(step, lambda: run(self.ctx, "department_create", body))
            return made.id if made is not None else None
        step = Step(section="department", path=path, name=found.name, action="unchanged")
        changes = self._level(step, found, part, ids)
        self.change(step, lambda: run(self.ctx, "department_update", {"id": found.id, **changes}))
        return found.id

    def group(self, path: str, part: GroupPart, department_id: int | None, department: str) -> None:
        place = SportGroup.department_id.is_(None) if department_id is None else (
            SportGroup.department_id == department_id)
        found = self.s.scalar(select(SportGroup).where(place, func.vh_fold(SportGroup.name) == fold(part.name)))
        where = f"{department} › {part.name}" if department else part.name
        ids = self.contacts(part, where, (found.contact_member_id, found.deputy_member_id) if found else (None, None))
        if found is None:
            body: dict[str, Any] = {"name": part.name, "department_id": department_id,
                                    "description": part.description or "", **ids}
            step = Step(section="group", path=path, name=where, action="create",
                        after={"description": part.description or "", **self.shown_contacts(ids)[1]})
            self.attempt(step, lambda: run(self.ctx, "group_create", body))
            return
        step = Step(section="group", path=path, name=where, action="unchanged")
        changes = self._level(step, found, part, ids)
        self.change(step, lambda: run(self.ctx, "group_update", {"id": found.id, **changes}))

    def fee_settings(self, part: FeeSettingsPart) -> None:
        now = fee_settings(self.s)
        given = part.model_dump(exclude_none=True)  # a setup file never clears a value
        if not given:
            return
        # compared as the command stores them, so the same file again is "unchanged"
        if given.get("creditor_iban"):
            given["creditor_iban"] = iban.normalise(given["creditor_iban"])
        if given.get("creditor_bic"):
            given["creditor_bic"] = iban.normalise_bic(given["creditor_bic"])
        if given.get("creditor_id"):
            given["creditor_id"] = given["creditor_id"].replace(" ", "").upper()
        changes = {k: v for k, v in given.items() if getattr(now, k) != v}

        def shown(k: str, v: Any) -> str:
            # the club's own IBAN in full: the board checks it digit by digit before applying
            return "" if v is None else str(v)

        step = Step(section="fee_settings", path="fees.settings", name="",
                    action="update" if changes else "unchanged",
                    before={k: shown(k, getattr(now, k)) for k in changes},
                    after={k: shown(k, v) for k, v in changes.items()})
        body = {k: (v.isoformat() if isinstance(v, date) else v) for k, v in changes.items()}
        if step.action == "unchanged":
            self.keep(step)
            return
        self.attempt(step, lambda: run(self.ctx, "fee_settings_update", body))
        if step.action != "error" or len(body) == 1:
            return
        # One value was refused (a wrong IBAN, say): apply the others one by one and report the refused ones.
        step.action, step.text = "update", ""
        refused: list[str] = []
        for key, value in body.items():
            try:
                with self.s.begin_nested():
                    run(self.ctx, "fee_settings_update", {key: value})
            except CommandError as exc:
                refused.append(exc.text(self.ctx.lang))
                step.before.pop(key, None)
                step.after.pop(key, None)
        step.text = " ".join(refused)
        if not step.after:
            step.action = "error"

    def category(self, path: str, part: CategoryPart) -> None:
        found = self.s.scalar(select(FeeCategory).where(func.vh_fold(FeeCategory.name) == fold(part.name)))
        given = part.model_dump(exclude_unset=True, exclude={"name"})
        if found is None:
            body = {"name": part.name, **{k: v for k, v in given.items() if v is not None}}
            step = Step(section="category", path=path, name=part.name, action="create",
                        after={k: str(v) for k, v in given.items() if v is not None})
            self.attempt(step, lambda: run(self.ctx, "fee_category_create", body))
            return
        current: dict[str, int | None] = {"age_from": found.age_from, "age_to": found.age_to, "sort": found.sort}
        changes = {k: v for k, v in given.items() if current[k] != v and not (k == "sort" and v is None)}
        step = Step(section="category", path=path, name=found.name, action="update" if changes else "unchanged",
                    before={k: "" if current[k] is None else str(current[k]) for k in changes},
                    after={k: "" if v is None else str(v) for k, v in changes.items()})
        update = {"id": found.id, "name": found.name, **current, **changes}
        self.change(step, lambda: run(self.ctx, "fee_category_update", update))

    def rate(self, path: str, part: RatePart) -> None:
        lang = self.ctx.lang
        name = " · ".join(x for x in (message(f"setup_rate_{part.kind}", lang), part.department or "",
                                      part.category or "") if x)
        step = Step(section="rate", path=path, name=name, action="create")
        department_id = category_id = None
        if part.department:
            department_id = self.s.scalar(select(Department.id).where(
                func.vh_fold(Department.name) == fold(part.department)))
            if department_id is None:
                self.skip(step, "setup_unknown_department", part.department)
                return
        if part.category:
            category_id = self.s.scalar(select(FeeCategory.id).where(
                func.vh_fold(FeeCategory.name) == fold(part.category)))
            if category_id is None:
                self.skip(step, "setup_unknown_category", part.category)
                return
        settings = fee_settings(self.s)
        months = settings.period_months
        valid_from = part.valid_from
        if valid_from is None:
            valid_from = fee_rules.period_of(today(), months, settings.year_start_month).start
            step.text = message("setup_valid_from_default", lang, valid_from.isoformat())
        currency = club_settings.currency(self.s)
        given = money.parse(part.amount, currency)
        if given is None or given > money.from_decimal(Decimal(100_000_000), currency):
            step.action = "error"
            step.text = message("setup_bad_amount", lang, part.amount, currency, money.minor_units(currency))
            self.steps.append(step)
            return
        per = part.per or "period"
        converted = part.kind != "admission" and per in PER_MONTHS and PER_MONTHS[per] != months
        cents = given
        if converted:  # in minor units, rounded half up
            cents = int((Decimal(given) * months / PER_MONTHS[per]).quantize(Decimal(1), rounding=ROUND_HALF_UP))
        step.after = {"amount": _money(cents, currency), "valid_from": valid_from.isoformat()}
        if converted:
            step.after["converted"] = message(f"setup_per_{per}", lang, money.format_amount(given, currency, lang),
                                              months)
        body: dict[str, Any] = {"kind": part.kind, "department_id": department_id, "category_id": category_id,
                                "amount_cents": cents, "valid_from": valid_from.isoformat()}
        found = self.s.scalar(select(FeeRate).where(
            FeeRate.kind == part.kind, FeeRate.valid_from == valid_from.isoformat(),
            FeeRate.department_id.is_(None) if department_id is None else FeeRate.department_id == department_id,
            FeeRate.category_id.is_(None) if category_id is None else FeeRate.category_id == category_id))
        if found is None:
            self.attempt(step, lambda: run(self.ctx, "fee_rate_create", body))
        elif found.amount_cents == cents:
            step.action, step.after = "unchanged", {}
            self.keep(step)
        else:
            step.action = "update"
            step.before = {"amount": _money(found.amount_cents, currency)}
            self.attempt(step, lambda: run(self.ctx, "fee_rate_update", {"id": found.id, **body}))

    def consent(self, path: str, part: ConsentPart, drafts: dict[str, Draft], section: str = "consent") -> None:
        lang = self.ctx.lang
        unknown = set(part.content) - set(LANGUAGES)
        topic = part.topic or topic_of(part.content)
        required = part.required or topic == TERMS_TOPIC
        if topic == TERMS_TOPIC:  # as terms_publish will store them, so the same file changes nothing twice
            part = part.model_copy(update={"content": {
                k: Wording(title=message("terms_title_terms", k), body=w.body.strip())
                for k, w in part.content.items()}})
        step = Step(section=section, path=path, name=topic, action="draft",
                    after={"languages": ", ".join(sorted(part.content)), "required": str(required).lower()})
        if part.topic is None:
            step.after["topic"] = topic
        if unknown:
            step.action = "error"
            step.text = message("unknown_language", lang, ", ".join(sorted(unknown)))
        else:
            published = next((t for t in current_texts(self.s) if t.topic == topic), None)
            draft = Draft(topic=topic, required=required, content=part.content)
            if (published is not None and _same_text(published, draft)) or drafts.get(topic) == draft:
                step.action, step.after = "unchanged", {}
            else:
                remarks = []
                if topic in drafts:
                    remarks.append(message("setup_draft_replaced", lang))
                if published is not None:
                    remarks.append(message("setup_draft_over_live", lang, published.version))
                step.text = " ".join(remarks)
                drafts[topic] = draft
        self.keep(step)


def topic_of(content: dict[str, Wording]) -> str:
    """A topic key from the title (English first): "Photo consent" -> "photo_consent"."""
    wording = content.get("en") or content.get("de") or next(iter(content.values()))
    key = re.sub(r"[^a-z0-9]+", "_", fold(wording.title)).strip("_")[:31].strip("_")
    if not re.match(r"^[a-z][a-z0-9_]{1,30}$", key):
        key = "text_" + hashlib.sha256(wording.title.encode()).hexdigest()[:8]
    return key


def _same_text(t: ConsentText, d: Draft) -> bool:
    return t.required == d.required and json.loads(t.content) == {k: v.model_dump() for k, v in d.content.items()}


def _run_all(ctx: Context, p: Parsed, problems: list[Problem], apply: bool) -> SetupResult:
    s = ctx.session
    r = Runner(ctx)
    if p.club is not None:
        r.club(p.club)
    if p.modules:
        r.modules(p.modules)
    if p.contacts is not None:
        r.club_contacts(p.contacts)
    for path, dep, groups in p.departments:
        department_id = r.department(path, dep)
        for gpath, group in groups:
            if department_id is None:
                r.skip(Step(section="group", path=gpath, name=f"{dep.name} › {group.name}", action="skip"),
                       "setup_department_failed", dep.name)
            else:
                r.group(gpath, group, department_id, dep.name)
    for path, group in p.groups:
        r.group(path, group, None, "")
    if p.fee_settings is not None or p.categories or p.rates:
        if not club_modules.enabled(s).get("fees"):
            parts = ([("fees.settings", "", "fee_settings")] if p.fee_settings else []) + [
                (x, c.name, "category") for x, c in p.categories] + [(x, "", "rate") for x, _ in p.rates]
            for path, name, section in parts:
                r.skip(Step(section=section, path=path, name=name, action="skip"), "module_off", "fees")
        else:
            if p.fee_settings is not None:
                r.fee_settings(p.fee_settings)
            for path, cat in p.categories:
                r.category(path, cat)
            for path, rate in p.rates:
                r.rate(path, rate)
    memory = club_settings.load(s, "setup", Memory)
    drafts = {d.topic: d for d in memory.drafts}
    for path, consent in p.consents:
        r.consent(path, consent, drafts)
    if p.letterhead is not None:
        r.letterhead(p.letterhead)
    if p.terms is not None:
        r.terms(p.terms, drafts)
    logo_url = (p.club.logo_url or "") if p.club else ""
    website = (p.source.website or "") if p.source else ""
    if apply:
        # what an earlier file left stays, unless this file has the same part
        memory.applied_at = datetime.now(UTC).isoformat(timespec="seconds")
        if p.source is not None:
            memory.website, memory.documents = website, p.source.documents
        if p.club is not None and "logo_url" in p.club.model_fields_set:
            memory.logo_url = logo_url
        for key in ("notes", "open_questions", "guesses"):
            if key in p.present:
                setattr(memory, key, getattr(p, key))
        memory.open_contacts = [c for c in memory.open_contacts if (c.where, c.role) not in r.named] + (
            r.open_contacts)
        memory.drafts = list(drafts.values())
        club_settings.store(s, "setup", memory)
    counts: dict[str, int] = {}
    for step in r.steps:
        counts[step.action] = counts.get(step.action, 0) + 1
        step.guesses = [f"{g.path}: {g.note}" if g.note else g.path for g in p.guesses
                        if g.path == step.path or g.path.startswith((f"{step.path}.", f"{step.path}["))]
    return SetupResult(applied=apply, steps=r.steps, problems=problems, open_contacts=r.open_contacts,
                       logo_url=logo_url, website=website, notes=p.notes, open_questions=p.open_questions,
                       guesses=p.guesses, counts=counts)


def execute(ctx: Context, p: Parsed, problems: list[Problem], *, apply: bool) -> SetupResult:
    """Every step through the commands, in a savepoint; the preview rolls it back at the end."""
    outer = ctx.session.begin_nested()
    try:
        result = _run_all(ctx, p, problems, apply)
    except BaseException:
        outer.rollback()
        raise
    if apply:
        outer.commit()
    else:
        outer.rollback()
    return result


@command("setup_preview", "Check a setup file: what applying it would create, change or skip, and every problem. "
         "Nothing is written.", input=SetupIn, output=SetupResult, method="POST", path="/setup/preview",
         write=True, audit=False, tag="setup")
def setup_preview(ctx: Context, p: SetupIn) -> SetupResult:
    parsed, problems = parse(p.text, ctx.lang)
    return execute(ctx, parsed, problems, apply=False)


@command("setup_apply", "Apply a setup file through the usual commands, in one transaction. Invalid values are "
         "reported and left out; applying the same file again changes nothing. Consent texts become drafts.",
         input=SetupIn, output=SetupResult, method="POST", path="/setup/apply", tag="setup")
def setup_apply(ctx: Context, p: SetupIn) -> SetupResult:
    parsed, problems = parse(p.text, ctx.lang)
    return execute(ctx, parsed, problems, apply=True)


def schema(*, local: bool = False) -> dict[str, Any]:
    out = SetupFile.model_json_schema()
    if local:  # the desktop app: no pages on the internet
        del out["properties"]["terms"], out["$defs"]["TermsPart"]
        out["properties"]["modules"]["description"] = "fees, attendance, messages: on/off"
    out["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    return out


def schema_file(*, local: bool = False) -> FileResult:
    content = json.dumps(schema(local=local), ensure_ascii=False, indent=2).encode()
    return FileResult(content, "application/schema+json", hashlib.sha256(content).hexdigest()[:16],
                      filename="vereinsheim-setup.schema.json")


@command("setup_schema", "The JSON Schema of the setup file (version 1), as a file.", input=Empty, output=None,
         method="GET", path="/setup/schema", tag="setup")
def setup_schema(ctx: Context, _: Empty) -> FileResult:
    return schema_file(local=settings().local)


# --- what the last file left: notes, open questions, drafts ---------------------------------------------------------

class DraftOut(Out):
    topic: str
    required: bool
    content: dict[str, Wording]
    published_version: int | None  # the version that is live now, if any


class SetupState(Out):
    applied_at: str
    website: str
    documents: list[str]
    logo_url: str
    notes: list[str]
    open_questions: list[str]
    guesses: list[Guess]
    open_contacts: list[OpenContact]
    drafts: list[DraftOut]


def _state(s: Session) -> SetupState:
    memory = club_settings.load(s, "setup", Memory)
    live = {t.topic: t.version for t in current_texts(s)}
    return SetupState(**memory.model_dump(exclude={"drafts"}), drafts=[
        DraftOut(topic=d.topic, required=d.required, content=d.content, published_version=live.get(d.topic))
        for d in memory.drafts])


@command("setup_state", "What the last applied setup file left: notes and open questions of the AI, guessed values, "
         "contact persons not found among the members, the logo address and consent text drafts.", input=Empty,
         output=SetupState, method="GET", path="/setup", tag="setup")
def setup_state(ctx: Context, _: Empty) -> SetupState:
    return _state(ctx.session)


class DraftPublish(In):
    topic: Topic
    required: bool | None = None  # left out: as in the draft
    ask_members: bool = False  # the terms of use: ask existing members too, not only who signs up
    content: dict[str, Wording] | None = Field(default=None, min_length=1)  # the board's edited wording


@command("setup_draft_publish", "Publish a consent text draft (as it is or edited) as the new version of its topic; "
         "the draft is then gone.", input=DraftPublish, output=SetupState, method="POST",
         path="/setup/drafts/{topic}/publish", tag="setup")
def setup_draft_publish(ctx: Context, p: DraftPublish) -> SetupState:
    s = ctx.session
    memory = club_settings.load(s, "setup", Memory)
    draft = next((d for d in memory.drafts if d.topic == p.topic), None)
    if draft is None:
        raise NotFound()
    content = p.content or draft.content
    if draft.topic == TERMS_TOPIC:  # published as the terms of use: a link, or the text per language
        bodies = {lang: w.body.strip() for lang, w in content.items() if w.body.strip()}
        url = next((b for b in bodies.values() if is_link(b)), "")
        run(ctx, "terms_publish", {"doc": "terms", "mode": "link" if url else "text", "url": url,
                                   "text": {} if url else bodies, "ask_members": p.ask_members})
    else:
        run(ctx, "consent_text_publish", {
            "topic": draft.topic, "required": draft.required if p.required is None else p.required,
            "content": {k: v.model_dump() for k, v in content.items()}})
    memory.drafts = [d for d in memory.drafts if d.topic != p.topic]
    club_settings.store(s, "setup", memory)
    return _state(s)


class DraftRef(In):
    topic: Topic


@command("setup_draft_delete", "Throw a consent text draft away (nothing published changes).", input=DraftRef,
         output=SetupState, method="DELETE", path="/setup/drafts/{topic}", tag="setup")
def setup_draft_delete(ctx: Context, p: DraftRef) -> SetupState:
    s = ctx.session
    memory = club_settings.load(s, "setup", Memory)
    if not any(d.topic == p.topic for d in memory.drafts):
        raise NotFound()
    memory.drafts = [d for d in memory.drafts if d.topic != p.topic]
    club_settings.store(s, "setup", memory)
    return _state(s)


@command("setup_notes_clear", "Hide the notes, open questions, guesses and open contact persons of the last setup "
         "file (drafts stay).", input=Empty, output=SetupState, method="DELETE", path="/setup/notes", tag="setup")
def setup_notes_clear(ctx: Context, _: Empty) -> SetupState:
    s = ctx.session
    memory = club_settings.load(s, "setup", Memory)
    club_settings.store(s, "setup", Memory(applied_at=memory.applied_at, drafts=memory.drafts))
    return _state(s)


# --- the prompt for an AI assistant --------------------------------------------------------------------------------

class PromptQuery(In):
    lang: Literal["en", "de"] | None = None  # default: the request's language


class PromptOut(Out):
    lang: str
    text: str


@command("setup_prompt", "The ready-to-copy prompt for an AI assistant that writes the setup file from the club's "
         "website and material.", input=PromptQuery, output=PromptOut, method="GET", path="/setup/prompt",
         tag="setup")
def setup_prompt(ctx: Context, p: PromptQuery) -> PromptOut:
    from .setup_prompt import prompt

    lang = p.lang or ("de" if ctx.lang == "de" else "en")
    return PromptOut(lang=lang, text=prompt(lang, local=settings().local))
