"""Settings of assemblies (stored setting "assembly"): how the invitation's deadline is counted (holidays, the working
day before, days a letter travels) and how early expiring terms are shown."""

from datetime import date

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import settings as club_settings
from ..commands import Context, command
from ..schemas import Empty, In, Out
from . import core

KEY = "assembly"
TAG = "assembly"


class AssemblySettings(BaseModel):
    national_holidays: bool = True  # Germany's nationwide public holidays count as no working day
    extra_holidays: list[date] = Field(default_factory=list)  # the state's and the town's own holidays
    workday: bool = True  # a last day on a weekend or holiday moves to the working day before
    post_days: int = 3  # days a letter travels: added to the deadline for invitations by post
    remind_days: int = 90  # terms ending within this many days are shown as expiring


def load(s: Session) -> AssemblySettings:
    return club_settings.load(s, KEY, AssemblySettings)


class SettingsOut(Out):
    national_holidays: bool
    extra_holidays: list[date]
    workday: bool
    post_days: int
    remind_days: int


class SettingsIn(In):
    national_holidays: bool | None = None
    extra_holidays: list[date] | None = Field(default=None, max_length=200)
    workday: bool | None = None
    post_days: int | None = Field(default=None, ge=0, le=14)
    remind_days: int | None = Field(default=None, ge=0, le=730)


def _out(cfg: AssemblySettings) -> SettingsOut:
    return SettingsOut(**cfg.model_dump())


@command("assembly_settings", "How the invitation's deadline is counted (holidays, the working day before, days a "
         "letter travels) and how early expiring terms are shown.", input=Empty, output=SettingsOut, method="GET",
         path="/assembly/settings", tag=TAG)
def assembly_settings(ctx: Context, _: Empty) -> SettingsOut:
    return _out(load(core.require(ctx)))


@command("assembly_settings_update", "Change the settings of assemblies.", input=SettingsIn, output=SettingsOut,
         method="PATCH", path="/assembly/settings", tag=TAG)
def assembly_settings_update(ctx: Context, p: SettingsIn) -> SettingsOut:
    s = core.require(ctx)
    changes = p.model_dump(exclude_none=True)
    if "extra_holidays" in changes:
        changes["extra_holidays"] = sorted(set(changes["extra_holidays"]))
    cfg = load(s).model_copy(update=changes)
    club_settings.store(s, KEY, cfg)
    return _out(cfg)
