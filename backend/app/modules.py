"""Optional parts of Vereinsheim (Kristian, 2026-12-20: "mache alle pakete optional"). The member list with
families, departments and groups is the core; every module can be switched off, and then its commands refuse with
409 `module_off` and the app hides it. New modules are added to MODULES with their default."""

from pydantic import BaseModel, create_model
from sqlalchemy.orm import Session

from . import settings as club_settings
from .commands import CommandError, Context, command
from .config import settings
from .schemas import Empty, In, Out

# key: on by default
MODULES: dict[str, bool] = {
    "fees": True,  # fees, fee runs and SEPA direct debit
    "portal": True,  # sign-up portal for new members and consents
    "attendance": True,  # attendance lists for coaches
    "messages": True,  # messages by e-mail and WhatsApp
    "exports": True,  # member list exports, statistics and the federation report
    "mail": False,  # the club's own mail server (Stalwart container, compose.mail.yaml)
    "homepage": False,  # the club's website: pages, calendar, blog with photos
    # petty cash: cash books of several boxes with receipts; off, so a club that updates gets no new menu
    # (decisions 2026-12-21, Fable's review)
    "pettycash": False,
    # coach payments from the attendance lists: off, like the petty cash (decisions 2026-12-21)
    "coachpay": False,
    # competitions: entries, results, records and evaluations; off like the petty cash (decisions 2026-12-21)
    "competitions": False,
    # training plan: exercises, session plans, feedback and statistics; off like the petty cash (decisions 2026-12-21)
    "training": False,
    # donations and receipts (Zuwendungsbestätigungen): off like the petty cash (decisions 2026-12-21)
    "donations": False,
    # work hours with shift lists and the substitute fee; honours with anniversaries, birthdays and certificates; off
    # like the petty cash (decisions 2026-12-21)
    "workhours": False,
    "honours": False,
    # assemblies and bodies: invitations, check-in, votes, elections, minutes, offices; off like the petty cash
    # (decisions 2026-12-21)
    "assembly": False,
    # halls and inventory: occupancy, bookings, items and keys; off like the petty cash (decisions 2026-12-21)
    "facilities": False,
    # qualifications: licences, extended police certificates (§ 72a SGB VIII), reminders; off like the petty cash
    "qualifications": False,
    # members' area: members and parents sign in on the public site; off, so no club gets a sign-in there unasked
    "memberarea": False,
    # the German Sports Badge: results, what is missing, badges given; off like the petty cash (decisions 2026-12-22)
    "badges": False,
}

# These need a server that members and coaches reach from outside: always off in the desktop app (VH_LOCAL).
SERVER_ONLY = ("portal", "mail", "homepage", "memberarea")

Modules = create_model("Modules", **{k: (bool, v) for k, v in MODULES.items()})  # type: ignore[call-overload]
ModulesUpdate = create_model("ModulesUpdate", __base__=In,
                             **{k: (bool | None, None) for k in MODULES})  # type: ignore[call-overload]
ModulesOut = create_model("ModulesOut", __base__=Out, **{k: (bool, v) for k, v in MODULES.items()})  # type: ignore[call-overload]


def enabled(s: Session) -> dict[str, bool]:
    stored: BaseModel = club_settings.load(s, "modules", Modules)
    on = stored.model_dump()
    return on | dict.fromkeys(SERVER_ONLY, False) if settings().local else on


def require(ctx: Context, module: str) -> None:
    """Refuse when `module` is switched off. Every command of a module calls this first."""
    if not enabled(ctx.session).get(module, False):
        raise CommandError("module_off", 409, module)


@command("club_modules", "Which optional modules are switched on (public: the app shows only those).", input=Empty,
         output=ModulesOut, method="GET", path="/public/club/modules", access="public", tag="settings")
def club_modules(ctx: Context, _: Empty) -> BaseModel:
    return ModulesOut(**enabled(ctx.session))


@command("club_modules_update", "Switch optional modules on or off. Data of a module switched off stays and is "
         "back when it is switched on again.", input=ModulesUpdate, output=ModulesOut, method="PATCH",
         path="/club/modules", tag="settings")
def club_modules_update(ctx: Context, p: BaseModel) -> BaseModel:
    current = club_settings.load(ctx.session, "modules", Modules)
    club_settings.store(ctx.session, "modules", current.model_copy(update=p.model_dump(exclude_none=True)))
    return ModulesOut(**enabled(ctx.session))
