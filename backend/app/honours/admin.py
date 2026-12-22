"""The commands of honours (module "honours", right "honours": board and membership role; birthdays "honours.birthdays":
the board): settings with the certificate's text, honour types, the year's anniversaries and round birthdays, honours
given, certificates as PDF and the list for the general assembly."""

import json
from dataclasses import replace
from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import archive, consent_templates, consents, letterhead, modules, pdfs, sheets
from .. import settings as club_settings
from ..commands import CommandError, Context, FileResult, NotFound, command, run
from ..dates import parse, shown
from ..db import fold
from ..i18n import message
from ..models import ConsentText, Member, MemberPause, MemberPeriod
from ..schemas import ById, Empty, In, Line, Ok, Out
from . import rules
from .models import HoHonour, HoType

MODULE = "honours"
TAG = "honours"
KEY = "honours"
TEMPLATE = "congratulations_public"
BIRTHDAYS = "honours.birthdays"
PLACEHOLDERS = ("name", "honour", "years", "date", "club", "reason")
Year = Annotated[int, Field(ge=1900, le=2100)]


def require(ctx: Context) -> None:
    modules.require(ctx, MODULE)


class HonourSettings(BaseModel):
    milestones: list[int] = Field(default_factory=lambda: [10, 25, 40, 50, 60, 70])
    birthdays: list[int] = Field(default_factory=lambda: [50, 60, 70, 75, 80, 85, 90, 95, 100])
    yearly_from: int | None = None  # every birthday from this age on
    count_paused: bool = True  # times in which the membership rests count as years of membership
    topic: str | None = None  # consent topic for congratulations in public
    certificate_title: str = ""  # "" = "Certificate" in the reader's language
    # "" = the shipped text in the reader's language; placeholders {name} …; one text per occasion
    certificate_text: str = ""  # anniversaries
    certificate_text_birthday: str = ""
    certificate_text_other: str = ""  # without {years}
    signers: list[str] = Field(default_factory=list)  # lines under the signatures; empty: two unnamed lines
    place: str = ""  # printed before the date ("Musterstadt, 1 June 2026")


def load(s: Session) -> HonourSettings:
    return club_settings.load(s, KEY, HonourSettings)


def topic(s: Session) -> str | None:
    t = load(s).topic
    return t if t and t in {x.topic for x in consents.current_texts(s)} else None


# --- settings ---------------------------------------------------------------------------------------------------------

class TopicChoice(Out):
    topic: str
    title: str


class SettingsOut(Out):
    milestones: list[int]
    birthdays: list[int]
    yearly_from: int | None
    count_paused: bool
    topic: str | None
    topic_ok: bool
    choices: list[TopicChoice]
    certificate_title: str
    certificate_text: str
    certificate_text_birthday: str
    certificate_text_other: str
    default_title: str  # in the reader's language, shown when the own is empty
    default_text: str
    default_text_birthday: str
    default_text_other: str
    signers: list[str]
    place: str
    placeholders: list[str]


def settings_out(s: Session, lang: str) -> SettingsOut:
    cfg = load(s)
    current = {t.topic: t for t in consents.current_texts(s)}
    return SettingsOut(**cfg.model_dump(), topic_ok=bool(cfg.topic and cfg.topic in current),
                       choices=[TopicChoice(topic=k, title=consents.wording(v, lang).title)
                                for k, v in current.items()],
                       default_title=message("ho_certificate", lang), default_text=message("ho_certificate_text", lang),
                       default_text_birthday=message("ho_certificate_text_birthday", lang),
                       default_text_other=message("ho_certificate_text_other", lang),
                       placeholders=list(PLACEHOLDERS))


@command("honours_settings", "Settings of honours: anniversaries and birthdays listed, the consent topic for "
         "congratulations in public, the certificate's title, text, signatures and place.", input=Empty,
         output=SettingsOut, method="GET", path="/honours/settings", tag=TAG)
def honours_settings(ctx: Context, _: Empty) -> SettingsOut:
    require(ctx)
    return settings_out(ctx.session, ctx.lang)


Text = Annotated[str, StringConstraints(max_length=2000)]


def _check_text(text: str) -> None:
    import re

    for name in re.findall(r"{([^{}]*)}", text):
        if name not in PLACEHOLDERS:
            raise CommandError("ho_unknown_placeholder", 400, name)


class SettingsUpdate(In):
    milestones: list[Annotated[int, Field(ge=1, le=100)]] | None = Field(default=None, max_length=30)
    birthdays: list[Annotated[int, Field(ge=1, le=120)]] | None = Field(default=None, max_length=40)
    yearly_from: int | None = Field(default=None, ge=1, le=120)
    count_paused: bool | None = None
    certificate_title: Line | None = None
    certificate_text: Text | None = None
    certificate_text_birthday: Text | None = None
    certificate_text_other: Text | None = None
    signers: list[Line] | None = Field(default=None, max_length=4)
    place: Line | None = None

    @model_validator(mode="after")
    def _check(self) -> "SettingsUpdate":
        for name in ("milestones", "birthdays"):
            values = getattr(self, name)
            if values is not None:
                setattr(self, name, sorted(set(values)))
        for text in (self.certificate_text, self.certificate_text_birthday, self.certificate_text_other):
            _check_text(text or "")
        if "{years}" in (self.certificate_text_other or ""):
            raise CommandError("ho_no_years", 400)
        return self


@command("honours_settings_update", "Change the settings of honours; fields left out stay (null: no yearly "
         "birthdays). The certificate's texts (anniversary, birthday, other occasion) take the "
         "placeholders {name}, {honour}, {years}, {date}, {club} and {reason}.",
         input=SettingsUpdate, output=SettingsOut, method="PATCH", path="/honours/settings", tag=TAG)
def honours_settings_update(ctx: Context, p: SettingsUpdate) -> SettingsOut:
    require(ctx)
    s = ctx.session
    changes = {k: getattr(p, k) for k in p.model_fields_set if getattr(p, k) is not None or k == "yearly_from"}
    club_settings.store(s, KEY, load(s).model_copy(update=changes))
    return settings_out(s, ctx.lang)


class TopicIn(In):
    topic: str | None = None


@command("honours_topic_update", "Choose the consent topic that lets the club congratulate members in public (null: "
         "none). Needs the right to manage consents.", input=TopicIn, output=SettingsOut, method="PATCH",
         path="/honours/settings/topic", tag=TAG, right="members")
def honours_topic_update(ctx: Context, p: TopicIn) -> SettingsOut:
    require(ctx)
    s = ctx.session
    if p.topic is not None and p.topic not in {t.topic for t in consents.current_texts(s)}:
        raise CommandError("ho_unknown_topic", 400)
    club_settings.store(s, KEY, load(s).model_copy(update={"topic": p.topic}))
    return settings_out(s, ctx.lang)


@command("honours_topic_from_template", "Publish the shipped consent text \"congratulations on birthdays and "
         "anniversaries\" (or ask an existing one again) and let the lists follow it.", input=Empty,
         output=SettingsOut, method="POST", path="/honours/settings/topic/from-template", tag=TAG, right="members")
def honours_topic_from_template(ctx: Context, _: Empty) -> SettingsOut:
    require(ctx)
    s = ctx.session
    rows = list(s.scalars(select(ConsentText).where(ConsentText.topic == TEMPLATE)))
    if rows:
        for t in rows:
            t.retired_at = None
    else:
        texts = dict(consent_templates.TEMPLATES)[TEMPLATE]
        content = {lang: {"title": title, "body": body} for lang, (title, body) in texts.items()}
        s.add(ConsentText(topic=TEMPLATE, version=1, content=json.dumps(content, ensure_ascii=False)))
    s.flush()
    club_settings.store(s, KEY, load(s).model_copy(update={"topic": TEMPLATE}))
    return settings_out(s, ctx.lang)


# --- honour types -----------------------------------------------------------------------------------------------------

class TypeOut(Out):
    id: int
    name: str
    kind: str
    years: int | None
    fee_exempt: bool
    active: bool
    sort: int
    used: int  # honours of this type


class TypeList(Out):
    items: list[TypeOut]


def _types(s: Session) -> list[TypeOut]:
    used = dict(s.execute(select(HoHonour.type_id, func.count()).group_by(HoHonour.type_id)).all())
    return [TypeOut(id=t.id, name=t.name, kind=t.kind, years=t.years, fee_exempt=t.fee_exempt, active=t.active,
                    sort=t.sort, used=used.get(t.id, 0))
            for t in s.scalars(select(HoType).order_by(HoType.sort, HoType.years, HoType.name))]


@command("honour_types", "Kinds of honours (silver and gold pin, honorary member …) with the anniversary each is for.",
         input=Empty, output=TypeList, method="GET", path="/honours/types", tag=TAG)
def honour_types(ctx: Context, _: Empty) -> TypeList:
    require(ctx)
    return TypeList(items=_types(ctx.session))


class TypeIn(In):
    name: Annotated[str, StringConstraints(min_length=1, max_length=80)]
    kind: Literal["pin", "honorary", "other"] = "pin"
    years: int | None = Field(default=None, ge=1, le=100)
    fee_exempt: bool = False
    active: bool = True
    sort: int = Field(default=0, ge=0, le=1000)


def _unique_name(s: Session, name: str, own: int | None = None) -> None:
    for t in s.scalars(select(HoType)):
        if t.id != own and fold(t.name) == fold(name):
            raise CommandError("ho_type_exists", 409, name)


@command("honour_type_create", "Add a kind of honour.", input=TypeIn, output=TypeOut, method="POST",
         path="/honours/types", tag=TAG)
def honour_type_create(ctx: Context, p: TypeIn) -> TypeOut:
    require(ctx)
    s = ctx.session
    _unique_name(s, p.name)
    t = HoType(**p.model_dump())
    s.add(t)
    s.flush()
    return next(x for x in _types(s) if x.id == t.id)


class TypeUpdate(In):
    id: int
    name: Annotated[str, StringConstraints(min_length=1, max_length=80)] | None = None
    kind: Literal["pin", "honorary", "other"] | None = None
    years: int | None = Field(default=None, ge=1, le=100)
    fee_exempt: bool | None = None
    active: bool | None = None
    sort: int | None = Field(default=None, ge=0, le=1000)


@command("honour_type_update", "Change a kind of honour (null takes the anniversary away); honours given keep it.",
         input=TypeUpdate, output=TypeOut, method="PATCH", path="/honours/types/{id}", tag=TAG)
def honour_type_update(ctx: Context, p: TypeUpdate) -> TypeOut:
    require(ctx)
    s = ctx.session
    t = s.get(HoType, p.id)
    if t is None:
        raise NotFound()
    for k in p.model_fields_set - {"id"}:
        value = getattr(p, k)
        if value is None and k != "years":
            continue
        if k == "name":
            _unique_name(s, value, t.id)
        setattr(t, k, value)
    s.flush()
    return next(x for x in _types(s) if x.id == t.id)


@command("honour_type_delete", "Delete a kind of honour nobody received (else switch it off).", input=ById, output=Ok,
         method="DELETE", path="/honours/types/{id}", tag=TAG)
def honour_type_delete(ctx: Context, p: ById) -> Ok:
    require(ctx)
    s = ctx.session
    t = s.get(HoType, p.id)
    if t is None:
        raise NotFound()
    if s.scalar(select(HoHonour.id).where(HoHonour.type_id == t.id).limit(1)) is not None:
        raise CommandError("ho_type_used", 409)
    s.delete(t)
    return Ok()


# --- who is due ------------------------------------------------------------------------------------------------------

def _periods(s: Session, members: list[Member]) -> dict[int, rules.Periods]:
    ids = [m.id for m in members]
    out: dict[int, list[tuple[date, date | None]]] = {m.id: [] for m in members}
    for mid, joined, left in s.execute(select(MemberPeriod.member_id, MemberPeriod.joined_on, MemberPeriod.left_on)
                                       .where(MemberPeriod.member_id.in_(ids))):
        out[mid].append((date.fromisoformat(joined), date.fromisoformat(left)))
    for m in members:
        if m.withdrawn_on is None:
            out[m.id].append((date.fromisoformat(m.joined_on), parse(m.left_on)))
    if not load(s).count_paused:
        rests: dict[int, list[tuple[date, date | None]]] = {}
        for mid, first, last in s.execute(select(MemberPause.member_id, MemberPause.first_day, MemberPause.last_day)
                                          .where(MemberPause.member_id.in_(ids))):
            rests.setdefault(mid, []).append((date.fromisoformat(first), parse(last)))
        return {k: rules.without(tuple(sorted(v)), rests.get(k, [])) for k, v in out.items()}
    return {k: tuple(sorted(v)) for k, v in out.items()}


def _members(s: Session) -> list[Member]:
    return list(s.scalars(select(Member).where(Member.archived_on.is_(None))))


def _agreed(s: Session, ids: set[int]) -> set[int]:
    t = topic(s)
    if t is None or not ids:
        return set()
    return {m for m, state in consents.topic_consent(s, ids, t).items() if state == "yes"}


class DueOut(Out):
    member_id: int
    name: str
    years: int
    day: str
    joined_on: str  # the first joining day
    honour_id: int | None  # the honour given for this anniversary
    honour_name: str
    suggested_type_id: int | None  # an active type for these years
    may_publish: bool  # agreed to congratulations in public


class DueList(Out):
    year: int
    items: list[DueOut]


class YearIn(In):
    year: Year


def _given(s: Session, ids: set[int], occasion: str) -> dict[tuple[int, int | None], tuple[int, str]]:
    """The honours these members received for anniversaries or birthdays: (member, years) -> (honour, its name)."""
    if not ids:
        return {}
    return {(mid, years): (hid, name) for mid, years, hid, name in s.execute(
        select(HoHonour.member_id, HoHonour.years, HoHonour.id, HoType.name).join(HoType).where(
            HoHonour.member_id.in_(ids), HoHonour.occasion == occasion))}


def due(s: Session, year: int) -> list[DueOut]:
    cfg = load(s)
    members = _members(s)
    periods = _periods(s, members)
    found: list[tuple[Member, int, date]] = []
    for m in members:
        for n, day in rules.anniversaries_in(periods[m.id], cfg.milestones, year):
            found.append((m, n, day))
    ids = {m.id for m, _, _ in found}
    given = _given(s, ids, "anniversary")
    types = list(s.scalars(select(HoType).where(HoType.active.is_(True)).order_by(HoType.sort, HoType.id)))
    agreed = _agreed(s, ids)
    out = []
    for m, n, day in sorted(found, key=lambda x: (x[2], fold(x[0].last_name))):
        honour_id, honour_name = given.get((m.id, n), (None, ""))
        suggestion = next((t.id for t in types if t.years == n), None)
        out.append(DueOut(member_id=m.id, name=f"{m.first_name} {m.last_name}", years=n, day=day.isoformat(),
                          joined_on=periods[m.id][0][0].isoformat(), honour_id=honour_id,
                          honour_name=honour_name, suggested_type_id=suggestion,
                          may_publish=m.id in agreed))
    return out


@command("honours_due", "Anniversaries of a year: members who reach one of the settings' numbers of years (all "
         "memberships together, breaks move the day on), with the honour given or suggested.", input=YearIn,
         output=DueList, method="GET", path="/honours/due", tag=TAG)
def honours_due(ctx: Context, p: YearIn) -> DueList:
    require(ctx)
    return DueList(year=p.year, items=due(ctx.session, p.year))


class BirthdayOut(Out):
    member_id: int
    name: str
    age: int
    day: str
    honour_id: int | None  # the honour given for this birthday
    honour_name: str
    may_publish: bool


class BirthdayList(Out):
    year: int
    items: list[BirthdayOut]


@command("honours_birthdays", "Round birthdays of a year (the settings' ages) of today's members, with whether they "
         "agreed to congratulations in public. The board only: it shows birth dates.", input=YearIn,
         output=BirthdayList, method="GET", path="/honours/birthdays", tag=TAG, right=BIRTHDAYS, audit=True,
         write=False)
def honours_birthdays(ctx: Context, p: YearIn) -> BirthdayList:
    require(ctx)
    s = ctx.session
    cfg = load(s)
    ctx.audit_target = str(p.year)
    found = []
    for m in s.scalars(select(Member).where(Member.archived_on.is_(None), Member.birth_date.is_not(None))):
        birth = date.fromisoformat(m.birth_date or "")
        hit = rules.birthday_in(birth, p.year, cfg.birthdays, cfg.yearly_from)
        if hit is not None:
            found.append((m, hit))
    # members on the birthday itself
    found = [(m, hit) for m, hit in found if m.withdrawn_on is None and m.joined_on <= hit[1].isoformat()
             and (m.left_on is None or m.left_on >= hit[1].isoformat())]
    ids = {m.id for m, _ in found}
    agreed, given = _agreed(s, ids), _given(s, ids, "birthday")
    items = []
    for m, (age, day) in sorted(found, key=lambda x: x[1][1]):
        honour_id, honour_name = given.get((m.id, age), (None, ""))
        items.append(BirthdayOut(member_id=m.id, name=f"{m.first_name} {m.last_name}", age=age, day=day.isoformat(),
                                 honour_id=honour_id, honour_name=honour_name, may_publish=m.id in agreed))
    return BirthdayList(year=p.year, items=items)


# --- honours given ---------------------------------------------------------------------------------------------------

class HonourOut(Out):
    id: int
    member_id: int
    name: str
    type_id: int
    type_name: str
    kind: str
    occasion: str
    years: int | None
    honoured_on: str
    reason: str
    created_by: str


class HonourList(Out):
    items: list[HonourOut]


def _honours_out(s: Session, rows: list[HoHonour]) -> list[HonourOut]:
    members = {m.id: m for m in s.scalars(select(Member).where(Member.id.in_({h.member_id for h in rows})))}
    types = {t.id: t for t in s.scalars(select(HoType))}
    return [HonourOut(id=h.id, member_id=h.member_id,
                      name=f"{members[h.member_id].first_name} {members[h.member_id].last_name}",
                      type_id=h.type_id, type_name=types[h.type_id].name, kind=types[h.type_id].kind,
                      occasion=h.occasion, years=h.years, honoured_on=h.honoured_on, reason=h.reason,
                      created_by=h.created_by) for h in rows if h.member_id in members]


class HonourFilter(In):
    year: Year | None = None
    member_id: int | None = None


@command("honours_list", "Honours given: of a year, of a member, or all (archived members left out).",
         input=HonourFilter, output=HonourList, method="GET", path="/honours", tag=TAG)
def honours_list(ctx: Context, p: HonourFilter) -> HonourList:
    require(ctx)
    s = ctx.session
    q = select(HoHonour).join(Member, Member.id == HoHonour.member_id).where(Member.archived_on.is_(None))
    if p.year is not None:
        q = q.where(HoHonour.honoured_on >= f"{p.year}-01-01", HoHonour.honoured_on <= f"{p.year}-12-31")
    if p.member_id is not None:
        q = q.where(HoHonour.member_id == p.member_id)
    return HonourList(items=_honours_out(s, list(s.scalars(q.order_by(HoHonour.honoured_on.desc(), HoHonour.id)))))


class HonourIn(In):
    member_id: int
    type_id: int
    occasion: Literal["anniversary", "birthday", "other"] = "anniversary"
    years: int | None = Field(default=None, ge=1, le=150)  # the anniversary's years or the age
    honoured_on: date
    reason: Annotated[str, StringConstraints(max_length=500)] = ""
    fee_exempt: bool = False  # with a type that offers it: exempt the member from fees from now on (right "fees")


def _check_honour(s: Session, member_id: int, occasion: str, years: int | None, own: int = 0) -> None:
    """An anniversary or a birthday needs its years and is honoured once."""
    if occasion == "other":
        return
    if years is None:
        raise CommandError("ho_years_needed", 400)
    if s.scalar(select(HoHonour.id).where(HoHonour.member_id == member_id, HoHonour.occasion == occasion,
                                          HoHonour.years == years, HoHonour.id != own)) is not None:
        raise CommandError("ho_honoured_already" if occasion == "anniversary" else "ho_birthday_already", 409, years)


@command("honour_create", "Honour a member: kind, occasion (anniversary or birthday with the years, or another "
         "reason), day and reason. With a kind that offers it, fee_exempt also exempts the member from fees (needs the "
         "right \"fees\").", input=HonourIn, output=HonourOut, method="POST", path="/honours", tag=TAG)
def honour_create(ctx: Context, p: HonourIn) -> HonourOut:
    require(ctx)
    s = ctx.session
    m = s.get(Member, p.member_id)
    if m is None:
        raise CommandError("unknown_member", 400, p.member_id)
    archive.check_not_archived(m)
    t = s.get(HoType, p.type_id)
    if t is None:
        raise CommandError("ho_unknown_type", 400)
    years = p.years if p.occasion != "other" else None
    _check_honour(s, m.id, p.occasion, years)
    if p.fee_exempt:
        if not t.fee_exempt:
            raise CommandError("ho_no_exempt", 400)
        run(ctx, "member_fee_update", {"id": m.id, "exempt": True})  # needs the module and the right "fees"
    h = HoHonour(member_id=m.id, type_id=t.id, occasion=p.occasion, years=years, honoured_on=p.honoured_on.isoformat(),
                 reason=p.reason, created_by=ctx.actor)
    s.add(h)
    s.flush()
    return _honours_out(s, [h])[0]


class HonourUpdate(In):
    id: int
    type_id: int | None = None
    occasion: Literal["anniversary", "birthday", "other"] | None = None
    years: int | None = Field(default=None, ge=1, le=150)
    honoured_on: date | None = None
    reason: Annotated[str, StringConstraints(max_length=500)] | None = None


def _honour(s: Session, honour_id: int) -> HoHonour:
    h = s.get(HoHonour, honour_id)
    if h is None:
        raise NotFound()
    return h


@command("honour_update", "Change an honour; fields left out stay.", input=HonourUpdate, output=HonourOut,
         method="PATCH", path="/honours/{id}", tag=TAG)
def honour_update(ctx: Context, p: HonourUpdate) -> HonourOut:
    require(ctx)
    s = ctx.session
    h = _honour(s, p.id)
    archive.check_not_archived(s.get(Member, h.member_id))
    given = p.model_fields_set
    if "type_id" in given and p.type_id is not None:
        if s.get(HoType, p.type_id) is None:
            raise CommandError("ho_unknown_type", 400)
        h.type_id = p.type_id
    if "occasion" in given and p.occasion is not None:
        h.occasion = p.occasion
    if "years" in given:
        h.years = p.years
    if "honoured_on" in given and p.honoured_on is not None:
        h.honoured_on = p.honoured_on.isoformat()
    if "reason" in given and p.reason is not None:
        h.reason = p.reason
    if h.occasion == "other":
        h.years = None
    with s.no_autoflush:  # the check answers before the unique index does
        _check_honour(s, h.member_id, h.occasion, h.years, own=h.id)
    s.flush()
    return _honours_out(s, [h])[0]


@command("honour_delete", "Delete an honour given by mistake (a fee exemption it set stays).", input=ById, output=Ok,
         method="DELETE", path="/honours/{id}", tag=TAG)
def honour_delete(ctx: Context, p: ById) -> Ok:
    require(ctx)
    s = ctx.session
    h = _honour(s, p.id)
    archive.check_not_archived(s.get(Member, h.member_id))
    s.delete(h)
    return Ok()


# --- certificates and the list for the general assembly --------------------------------------------------------------

def fill(text: str, values: dict[str, str]) -> str:
    """The placeholders of the settings' text, replaced one by one (never str.format: the text is the club's)."""
    out = text
    for key in PLACEHOLDERS:
        out = out.replace("{" + key + "}", values.get(key, ""))
    return out


def certificate(s: Session, h: HonourOut, lang: str) -> pdfs.Document:
    """With the club's name, logo and colour, but none of a letter's parts (address, fold marks, footer, page number):
    it is framed or hung up."""
    cfg = load(s)
    head = replace(letterhead.head(s), sender=[], sender_line="", window="", footer_columns=[], page_numbers=False)
    title = cfg.certificate_title or message("ho_certificate", lang)
    kind = "" if h.occasion == "anniversary" else f"_{h.occasion}"  # each occasion has its own text
    text = getattr(cfg, f"certificate_text{kind}") or message(f"ho_certificate_text{kind}", lang)
    years = str(h.years) if h.years else ""
    values = {"name": h.name, "honour": h.type_name, "years": years, "date": shown(h.honoured_on, lang),
              "club": head.name, "reason": h.reason}
    body = fill(text, values)
    rows: list[pdfs.Row] = [("", part) for part in body.split("\n\n") if part.strip()]
    where = f"{cfg.place}, {shown(h.honoured_on, lang)}" if cfg.place else shown(h.honoured_on, lang)
    signers = cfg.signers or ["", ""]
    signatures = [pdfs.Signature(strokes=[], ratio=3.0, signed_by=label, signed_at=where) for label in signers]
    sections = [pdfs.Section("", rows), pdfs.Section("", signatures=signatures, keep_together=True)]
    doc = letterhead.document(s, lang, title, head_=head, transliteration_note=message("doc_transliterated", lang))
    doc.sections, doc.footer = sections, ""
    return doc


@command("honour_certificate", "The certificate of an honour as PDF (the settings' text with the member's name, the "
         "honour, years, day and reason; lines for the signatures).", input=ById, output=None, method="GET",
         path="/honours/{id}/certificate", tag=TAG, audit=True, write=True)
def honour_certificate(ctx: Context, p: ById) -> FileResult:
    require(ctx)
    s = ctx.session
    row = _honour(s, p.id)
    m = s.get(Member, row.member_id)
    if m is None or m.archived_on is not None:  # archived former members are hidden everywhere
        raise NotFound()
    h = _honours_out(s, [row])
    data = pdfs.render(certificate(s, h[0], ctx.lang)).data
    return FileResult(data, "application/pdf", "", filename=f"{message('ho_file_certificate', ctx.lang)}-{p.id}.pdf")


class AssemblyIn(In):
    year: Year
    format: Literal["pdf", "xlsx"] = "pdf"


@command("honours_assembly", "The year's list for the general assembly as PDF or Excel: honours given in the year, "
         "and anniversaries of the year not honoured yet.", input=AssemblyIn, output=None, method="GET",
         path="/honours/assembly", tag=TAG, audit=True, write=True)
def honours_assembly(ctx: Context, p: AssemblyIn) -> FileResult:
    require(ctx)
    s = ctx.session
    lang = ctx.lang
    ctx.audit_target = str(p.year)
    given = _honours_out(s, list(s.scalars(
        select(HoHonour).join(Member, Member.id == HoHonour.member_id).where(
            Member.archived_on.is_(None), HoHonour.honoured_on >= f"{p.year}-01-01",
            HoHonour.honoured_on <= f"{p.year}-12-31").order_by(HoHonour.honoured_on, HoHonour.id))))
    open_ones = [d for d in due(s, p.year) if d.honour_id is None]
    head = [message(f"ho_col_{c}", lang) for c in ("name", "honour", "occasion", "day", "reason")]

    def occasion(o: str, years: int | None) -> str:
        return message(f"ho_occasion_{o}", lang, years or "") if o != "other" else message("ho_occasion_other", lang)

    rows = [[h.name, h.type_name, occasion(h.occasion, h.years), shown(h.honoured_on, lang), h.reason] for h in given]
    rest = [[d.name, message("ho_not_yet", lang), occasion("anniversary", d.years), shown(d.day, lang), ""]
            for d in open_ones]
    stem = f"{message('ho_file_assembly', lang)}-{p.year}"
    if p.format == "xlsx":
        x = sheets.XlsxWriter(lang)
        x.add_sheet(message("ho_sheet_honours", lang), head)
        for r in rows + rest:
            x.row(r)
        return FileResult(x.bytes(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "",
                          filename=f"{stem}.xlsx")
    from reportlab.lib.units import mm

    cols = [(42 * mm, "l"), (34 * mm, "l"), (34 * mm, "l"), (22 * mm, "l"), (34 * mm, "l")]
    table = pdfs.Table(cols, head, [pdfs.TableRow(r) for r in rows])
    sections = [pdfs.Section(message("ho_pdf_given", lang), table=table)]
    if rest:
        sections.append(pdfs.Section(message("ho_pdf_open", lang),
                                     table=pdfs.Table(cols, head, [pdfs.TableRow(r) for r in rest])))
    doc = letterhead.document(s, lang, message("ho_pdf_assembly", lang, p.year),
                              transliteration_note=message("doc_transliterated", lang))
    doc.sections = sections
    letterhead.add_to_footer(doc, message("ho_pdf_footer", lang))
    return FileResult(pdfs.render(doc).data, "application/pdf", "", filename=f"{stem}.pdf")
