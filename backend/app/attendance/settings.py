"""Settings of the attendance lists (stored setting "attendance"): how many days back coaches may enter attendance,
whether coaches may add sessions of their own (and how many per group and day), which messages coaches and helpers
may send, whether coaches record what people answer to consent texts in person, and which consent topic opens phone
and e-mail of a member in the coaches' address book (template "coach_contact"; unset or retired: coaches see names
only)."""

import json

from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import consent_templates, consents, modules
from .. import settings as club_settings
from ..commands import CommandError, Context, command
from ..models import ConsentText
from ..schemas import Empty, In, Out

TAG = "attendance"
KEY = "attendance"
CONTACT_TEMPLATE = "coach_contact"


class AttendanceSettings(BaseModel):
    back_days: int = 3
    coach_sessions: bool = True  # coaches may add a session that is not in the plan (a match, an extra training)
    coach_sessions_per_day: int = 2  # at most this many added sessions per group and day (they count for payment)
    coach_duty: bool = False  # coaches may send "club duty" messages (reach those who opted out of information)
    helper_messages: bool = False  # helpers may send messages too (else only coaches)
    member_absence: bool = True  # members (and parents) may say in the members' area that they will not come
    coach_consents: bool = True  # coaches see who has not answered a consent text, and record the answer (consent.py)
    contact_topic: str | None = None


def load(s: Session) -> AttendanceSettings:
    return club_settings.load(s, KEY, AttendanceSettings)


def contact_topic(s: Session) -> str | None:
    t = load(s).contact_topic
    return t if t and t in {x.topic for x in consents.current_texts(s)} else None


class TopicChoice(Out):
    topic: str
    title: str


class SettingsOut(Out):
    back_days: int
    coach_sessions: bool
    coach_sessions_per_day: int
    coach_duty: bool
    helper_messages: bool
    member_absence: bool
    coach_consents: bool
    contact_topic: str | None
    contact_ok: bool  # set and asked (not retired)
    choices: list[TopicChoice]


def _out(s: Session, lang: str) -> SettingsOut:
    cfg = load(s)
    current = {t.topic: t for t in consents.current_texts(s)}
    return SettingsOut(back_days=cfg.back_days, coach_sessions=cfg.coach_sessions,
                       coach_sessions_per_day=cfg.coach_sessions_per_day, coach_duty=cfg.coach_duty,
                       helper_messages=cfg.helper_messages, member_absence=cfg.member_absence,
                       coach_consents=cfg.coach_consents, contact_topic=cfg.contact_topic,
                       contact_ok=bool(cfg.contact_topic and cfg.contact_topic in current),
                       choices=[TopicChoice(topic=k, title=consents.wording(v, lang).title)
                                for k, v in current.items()])


@command("attendance_settings", "Settings of the attendance lists: days back coaches may enter, own sessions of "
         "coaches (and how many per group and day), club duty messages of coaches, messages of helpers, consents asked "
         "by coaches, the consent topic for the coaches' address book.", input=Empty, output=SettingsOut, method="GET",
         path="/attendance/settings", tag=TAG)
def attendance_settings(ctx: Context, _: Empty) -> SettingsOut:
    modules.require(ctx, "attendance")
    return _out(ctx.session, ctx.lang)


class SettingsUpdate(In):
    back_days: int | None = Field(default=None, ge=0, le=60)
    coach_sessions: bool | None = None
    coach_sessions_per_day: int | None = Field(default=None, ge=1, le=10)
    coach_duty: bool | None = None
    helper_messages: bool | None = None
    member_absence: bool | None = None
    coach_consents: bool | None = None


@command("attendance_settings_update", "Change the settings of the attendance lists; fields left out stay.",
         input=SettingsUpdate, output=SettingsOut, method="PATCH", path="/attendance/settings", tag=TAG)
def attendance_settings_update(ctx: Context, p: SettingsUpdate) -> SettingsOut:
    modules.require(ctx, "attendance")
    s = ctx.session
    club_settings.store(s, KEY, load(s).model_copy(update=p.model_dump(exclude_none=True)))
    return _out(s, ctx.lang)


class TopicIn(In):
    contact_topic: str | None = None


@command("attendance_topic_update", "Choose the consent topic that lets coaches see phone and e-mail in their "
         "address book (null: none, names only). Needs the right to manage consents.", input=TopicIn,
         output=SettingsOut, method="PATCH", path="/attendance/settings/topic", tag=TAG, right="members")
def attendance_topic_update(ctx: Context, p: TopicIn) -> SettingsOut:
    modules.require(ctx, "attendance")
    s = ctx.session
    if p.contact_topic is not None and p.contact_topic not in {t.topic for t in consents.current_texts(s)}:
        raise CommandError("att_unknown_topic", 400)
    club_settings.store(s, KEY, load(s).model_copy(update={"contact_topic": p.contact_topic}))
    return _out(s, ctx.lang)


@command("attendance_topic_from_template", "Publish the shipped consent text \"contact details for coaches\" (or ask "
         "an existing one again) and let the address book follow it.", input=Empty, output=SettingsOut,
         method="POST", path="/attendance/settings/topic/from-template", tag=TAG, right="members")
def attendance_topic_from_template(ctx: Context, _: Empty) -> SettingsOut:
    modules.require(ctx, "attendance")
    s = ctx.session
    rows = list(s.scalars(select(ConsentText).where(ConsentText.topic == CONTACT_TEMPLATE)))
    if rows:
        for t in rows:
            t.retired_at = None
    else:
        texts = dict(consent_templates.TEMPLATES)[CONTACT_TEMPLATE]
        content = {lang: {"title": title, "body": body} for lang, (title, body) in texts.items()}
        version = (s.scalar(select(func.max(ConsentText.version))
                            .where(ConsentText.topic == CONTACT_TEMPLATE)) or 0) + 1
        s.add(ConsentText(topic=CONTACT_TEMPLATE, version=version, content=json.dumps(content, ensure_ascii=False)))
    s.flush()
    club_settings.store(s, KEY, load(s).model_copy(update={"contact_topic": CONTACT_TEMPLATE}))
    return _out(s, ctx.lang)
