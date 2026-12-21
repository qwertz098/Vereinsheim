"""Settings of competitions (stored setting "competitions"): the lists of kinds and levels, the age classes and how
the age is counted, when a season begins, what coaches may do through their link, and the consent topic that lets
the website name a member in published results (template "results_public"; unset or retired: nobody is named)."""

import json
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import consent_templates, consents, modules
from .. import settings as club_settings
from ..commands import CommandError, Context, command
from ..dates import today
from ..models import ConsentText
from ..schemas import Empty, In, Line, Out
from . import rules

TAG = "competitions"
KEY = "competitions"
RESULTS_TEMPLATE = "results_public"
# Shipped keys: the web app and the files show them in the reader's language; any other entry is the club's own name.
KINDS = ("league", "tournament", "championship", "race", "friendly")
LEVELS = ("club", "district", "state", "national", "international")


class AgeClassModel(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
    min_age: int | None = Field(default=None, ge=0, le=120)
    max_age: int | None = Field(default=None, ge=0, le=120)


class CompetitionSettings(BaseModel):
    kinds: list[str] = Field(default_factory=lambda: list(KINDS))
    levels: list[str] = Field(default_factory=lambda: list(LEVELS))
    age_basis: rules.Basis = "year"
    age_classes: list[AgeClassModel] = Field(default_factory=lambda: [
        AgeClassModel(name=c.name, min_age=c.min_age, max_age=c.max_age) for c in rules.DEFAULT_CLASSES])
    season_start: int = 1  # month the season begins (1: the calendar year)
    coach_entries: bool = True  # coaches enter participation and results of their groups' competitions
    coach_events: bool = True  # coaches may add competitions for their groups
    coach_days: int = 30  # coaches may change entries until this many days after the competition's last day
    results_topic: str | None = None


def load(s: Session) -> CompetitionSettings:
    return club_settings.load(s, KEY, CompetitionSettings)


def classes(cfg: CompetitionSettings) -> list[rules.AgeClass]:
    return [rules.AgeClass(c.name, c.min_age, c.max_age) for c in cfg.age_classes]


def results_topic(s: Session) -> str | None:
    t = load(s).results_topic
    return t if t and t in {x.topic for x in consents.current_texts(s)} else None


class TopicChoice(Out):
    topic: str
    title: str


class SettingsOut(Out):
    kinds: list[str]
    levels: list[str]
    age_basis: str
    age_classes: list[AgeClassModel]
    season_start: int
    coach_entries: bool
    coach_events: bool
    coach_days: int
    results_topic: str | None
    results_ok: bool  # a topic is set and asked (not retired)
    choices: list[TopicChoice]


def out(s: Session, lang: str) -> SettingsOut:
    cfg = load(s)
    current = {t.topic: t for t in consents.current_texts(s)}
    return SettingsOut(**cfg.model_dump(exclude={"results_topic"}), results_topic=cfg.results_topic,
                       results_ok=bool(cfg.results_topic and cfg.results_topic in current),
                       choices=[TopicChoice(topic=k, title=consents.wording(v, lang).title)
                                for k, v in current.items()])


@command("competition_settings", "Settings of competitions: kinds and levels, age classes and how the age is counted, "
         "the start of a season, what coaches may do, the consent topic for results on the website.", input=Empty,
         output=SettingsOut, method="GET", path="/competitions/settings", tag=TAG)
def competition_settings(ctx: Context, _: Empty) -> SettingsOut:
    modules.require(ctx, "competitions")
    return out(ctx.session, ctx.lang)


class SettingsUpdate(In):
    kinds: list[Line] | None = Field(default=None, max_length=30)
    levels: list[Line] | None = Field(default=None, max_length=30)
    age_basis: Literal["year", "day"] | None = None
    age_classes: list[AgeClassModel] | None = Field(default=None, max_length=40)
    season_start: int | None = Field(default=None, ge=1, le=12)
    coach_entries: bool | None = None
    coach_events: bool | None = None
    coach_days: int | None = Field(default=None, ge=0, le=365)

    @model_validator(mode="after")
    def _check(self) -> "SettingsUpdate":
        for values in (self.kinds, self.levels):
            if values is None:
                continue
            folded = [v.casefold() for v in values]
            if any(not v for v in values) or len(set(folded)) != len(folded) or any(len(v) > 60 for v in values):
                raise CommandError("comp_bad_list", 400)
        if self.age_classes is not None:
            names = [c.name.casefold() for c in self.age_classes]
            if len(set(names)) != len(names):
                raise CommandError("comp_bad_classes", 400)
            for c in self.age_classes:
                if c.min_age is not None and c.max_age is not None and c.min_age > c.max_age:
                    raise CommandError("comp_bad_classes", 400)
        return self


@command("competition_settings_update", "Change the settings of competitions; fields left out stay. When the age "
         "classes or how the age is counted change, the classes worked out from birth dates follow for competitions "
         "from today on (earlier ones keep theirs; classes set by hand stay).",
         input=SettingsUpdate, output=SettingsOut, method="PATCH", path="/competitions/settings", tag=TAG)
def competition_settings_update(ctx: Context, p: SettingsUpdate) -> SettingsOut:
    modules.require(ctx, "competitions")
    s = ctx.session
    changes = p.model_dump(exclude_none=True)
    before = load(s)
    club_settings.store(s, KEY, before.model_copy(update={
        k: ([AgeClassModel(**c) for c in v] if k == "age_classes" else v) for k, v in changes.items()}))
    after = load(s)
    if (after.age_classes, after.age_basis) != (before.age_classes, before.age_basis):
        from .core import refresh_from

        refresh_from(s, today().isoformat())
    return out(s, ctx.lang)


class TopicIn(In):
    results_topic: str | None = None


@command("competition_topic_update", "Choose the consent topic that lets the website name members in published "
         "results (null: none, everybody is shown as \"participant\"). Needs the right to manage consents.",
         input=TopicIn, output=SettingsOut, method="PATCH", path="/competitions/settings/topic", tag=TAG,
         right="members")
def competition_topic_update(ctx: Context, p: TopicIn) -> SettingsOut:
    modules.require(ctx, "competitions")
    s = ctx.session
    if p.results_topic is not None and p.results_topic not in {t.topic for t in consents.current_texts(s)}:
        raise CommandError("comp_unknown_topic", 400)
    club_settings.store(s, KEY, load(s).model_copy(update={"results_topic": p.results_topic}))
    return out(s, ctx.lang)


@command("competition_topic_from_template", "Publish the shipped consent text \"results on the website\" (or ask an "
         "existing one again) and let published results follow it.", input=Empty, output=SettingsOut,
         method="POST", path="/competitions/settings/topic/from-template", tag=TAG, right="members")
def competition_topic_from_template(ctx: Context, _: Empty) -> SettingsOut:
    modules.require(ctx, "competitions")
    s = ctx.session
    rows = list(s.scalars(select(ConsentText).where(ConsentText.topic == RESULTS_TEMPLATE)))
    if rows:
        for t in rows:
            t.retired_at = None
    else:
        texts = dict(consent_templates.TEMPLATES)[RESULTS_TEMPLATE]
        content = {lang: {"title": title, "body": body} for lang, (title, body) in texts.items()}
        version = (s.scalar(select(func.max(ConsentText.version))
                            .where(ConsentText.topic == RESULTS_TEMPLATE)) or 0) + 1
        s.add(ConsentText(topic=RESULTS_TEMPLATE, version=version, content=json.dumps(content, ensure_ascii=False)))
    s.flush()
    club_settings.store(s, KEY, load(s).model_copy(update={"results_topic": RESULTS_TEMPLATE}))
    return out(s, ctx.lang)
