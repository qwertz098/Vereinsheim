"""Settings of assemblies (stored setting "assembly"): how the invitation's deadline is counted (holidays, the working
day before, days a letter travels) and how early expiring terms are shown."""

from datetime import date

from pydantic import Field

from .. import settings as club_settings
from ..commands import Context, command
from ..schemas import Empty, In, Out
from . import core, rules

TAG = "assembly"


class SettingsOut(Out):
    national_holidays: bool
    state: rules.State
    extra_holidays: list[date]
    workday: bool
    post_days: int
    remind_days: int


class SettingsIn(In):
    national_holidays: bool | None = None
    state: rules.State | None = None  # a German state's own holidays, "" for none
    extra_holidays: list[date] | None = Field(default=None, max_length=200)
    workday: bool | None = None
    post_days: int | None = Field(default=None, ge=0, le=14)
    remind_days: int | None = Field(default=None, ge=0, le=730)


def _out(cfg: core.AssemblySettings) -> SettingsOut:
    return SettingsOut(**cfg.model_dump())


@command("assembly_settings", "How the invitation's deadline is counted (holidays, the working day before, days a "
         "letter travels) and how early expiring terms are shown.", input=Empty, output=SettingsOut, method="GET",
         path="/assembly/settings", tag=TAG)
def assembly_settings(ctx: Context, _: Empty) -> SettingsOut:
    return _out(core.load_settings(core.require(ctx)))


@command("assembly_settings_update", "Change the settings of assemblies.", input=SettingsIn, output=SettingsOut,
         method="PATCH", path="/assembly/settings", tag=TAG)
def assembly_settings_update(ctx: Context, p: SettingsIn) -> SettingsOut:
    s = core.require(ctx)
    changes = p.model_dump(exclude_none=True)
    if "extra_holidays" in changes:
        changes["extra_holidays"] = sorted(set(changes["extra_holidays"]))
    cfg = core.load_settings(s).model_copy(update=changes)
    club_settings.store(s, core.MODULE, cfg)
    return _out(cfg)
