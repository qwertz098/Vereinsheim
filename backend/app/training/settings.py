"""Settings of the training plan (stored setting "training"): the lists of exercise categories and plan phases,
what coaches may do through their link and for which days, and the participants' anonymous feedback (off by default:
who it is meant for, how long a link stays open, from how many answers the results are shown)."""

from typing import Literal

from pydantic import BaseModel, Field, model_validator
from sqlalchemy.orm import Session

from .. import modules
from .. import settings as club_settings
from ..commands import CommandError, Context, command
from ..schemas import Empty, In, Line, Out

TAG = "training"
KEY = "training"
# Shipped keys: the web app shows them in the reader's language; any other entry is the club's own name.
CATEGORIES = ("warmup", "technique", "tactics", "fitness", "coordination", "game", "cooldown")
PHASES = ("warmup", "main", "cooldown")
Who = Literal["participants", "parents", "both"]


class TrainingSettings(BaseModel):
    categories: list[str] = Field(default_factory=lambda: list(CATEGORIES))
    phases: list[str] = Field(default_factory=lambda: list(PHASES))
    coach_access: bool = True  # coaches plan and report their groups' sessions through their link
    coach_days_back: int = 7  # coaches change plans and give feedback this many days back
    coach_days_ahead: int = 14  # and plan this many days ahead
    participant_feedback: bool = False  # anonymous feedback of participants through a short link per session
    feedback_who: Who = "both"
    feedback_min_age: int = 14  # participants from this age (the page says so; nothing can check it)
    feedback_days: int = 7  # a link stays open until this many days after the session
    min_answers: int = 3  # averages and comments are shown from this many answers on


def load(s: Session) -> TrainingSettings:
    return club_settings.load(s, KEY, TrainingSettings)


class SettingsOut(Out, TrainingSettings):
    pass


@command("training_settings", "Settings of the training plan: categories and phases, what coaches may do, the "
         "participants' anonymous feedback.", input=Empty, output=SettingsOut, method="GET", path="/training/settings",
         tag=TAG)
def training_settings(ctx: Context, _: Empty) -> SettingsOut:
    modules.require(ctx, "training")
    return SettingsOut(**load(ctx.session).model_dump())


def _clean_list(values: list[str] | None) -> None:
    if values is None:
        return
    folded = [v.casefold() for v in values]
    if not values or any(not v or len(v) > 60 for v in values) or len(set(folded)) != len(folded):
        raise CommandError("tr_bad_list", 400)


class SettingsUpdate(In):
    categories: list[Line] | None = Field(default=None, max_length=40)
    phases: list[Line] | None = Field(default=None, max_length=12)
    coach_access: bool | None = None
    coach_days_back: int | None = Field(default=None, ge=0, le=60)
    coach_days_ahead: int | None = Field(default=None, ge=0, le=60)
    participant_feedback: bool | None = None
    feedback_who: Who | None = None
    feedback_min_age: int | None = Field(default=None, ge=6, le=21)
    feedback_days: int | None = Field(default=None, ge=1, le=30)
    min_answers: int | None = Field(default=None, ge=2, le=20)

    @model_validator(mode="after")
    def _check(self) -> "SettingsUpdate":
        _clean_list(self.categories)
        _clean_list(self.phases)
        return self


@command("training_settings_update", "Change the settings of the training plan; fields left out stay. Switching the "
         "participants' feedback off closes no link that is open, but no new ones are made and no answers taken.",
         input=SettingsUpdate, output=SettingsOut, method="PATCH", path="/training/settings", tag=TAG)
def training_settings_update(ctx: Context, p: SettingsUpdate) -> SettingsOut:
    modules.require(ctx, "training")
    s = ctx.session
    club_settings.store(s, KEY, load(s).model_copy(update=p.model_dump(exclude_none=True)))
    return SettingsOut(**load(s).model_dump())
