"""Released first: a fee run with direct debits and messages to many can wait before they leave the house (Kristian,
2026-12-23: "Karenzzeit oder Freigabe, würde ich sagen", "Dann könnte man natürlich noch eine Freigabe mit einer
Karenzzeit kombinieren. Und die sollte halt dann einstellbar sein.").

For each of the two the board chooses the way: `none` (at once), `delay` (a grace period, then it goes by itself),
`approval` (somebody releases it), `both` (somebody releases it, then the grace period runs). Until it goes it can be
taken back or changed, and nothing has happened yet:

- A fee run that waits is still a draft; the collection date is kept with the hold. The release makes it final
  (feeruns.finalize_released), which writes the SEPA file and sends the pre-notifications. If the data changed
  meanwhile it is refused and the run is a plain draft again, never something nobody has seen.
- A message that waits has its recipients but no job (messages.start_job asks `hold_message`). Only what a person sends
  from the administration waits, from the number of addresses set; e-mails the club sends by itself, sign-in links and
  coaches' messages to their groups (a training is off) go at once.

A hold (`ReleaseHold`) is one version of what waits: a change ends it and starts a new one, and an approval names the
one it was given for, so nobody releases a text they have not seen. An API token never releases: the point is that a
person looks. `loop` looks every half minute for grace periods that have ended; one that ended long ago (the server
was off) and everything in a restored backup asks again instead of going out.
"""

import asyncio
import json
import logging
import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from functools import partial
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import commands, db, demoguard, modules, roles, worker
from . import settings as club_settings
from .commands import CommandError, Context, command
from .i18n import ADDRESS, MESSAGES
from .i18n import message as text_of
from .models import AdminUser, FeeRun, Message, MessageRecipient, MessageSignature, ReleaseHold, utcnow
from .schemas import Empty, In, Out

log = logging.getLogger("vereinsheim.releases")
Way = Literal["none", "delay", "approval", "both"]
State = Literal["waiting", "counting", "released", "withdrawn", "failed"]
ACTIVE = ("waiting", "counting")  # waiting: for somebody; counting: the grace period runs
TICK_SECONDS = 30.0
LATE = timedelta(days=1)  # a grace period that ended longer ago asks again
MAX_MINUTES = 14 * 24 * 60


# --- settings --------------------------------------------------------------------------------------------------------

class ReleaseSettings(BaseModel):
    """Stored under "releases"."""

    runs: Way = "none"  # fee runs with direct debits
    runs_minutes: int = 24 * 60
    messages: Way = "none"
    messages_minutes: int = 60
    messages_from: int = 20  # messages to fewer addresses go at once
    other_person: bool = False  # released by somebody else than who asked for it


class ReleaseSettingsUpdate(In):
    runs: Way | None = None
    runs_minutes: int | None = Field(default=None, ge=1, le=MAX_MINUTES)
    messages: Way | None = None
    messages_minutes: int | None = Field(default=None, ge=1, le=MAX_MINUTES)
    messages_from: int | None = Field(default=None, ge=1, le=100_000)
    other_person: bool | None = None


class ReleaseSettingsOut(Out, ReleaseSettings):
    pass


def load(s: Session) -> ReleaseSettings:
    return club_settings.load(s, "releases", ReleaseSettings)


@command("release_settings", "Whether fee runs with direct debits and messages to many wait for a release, a grace "
         "period or both before they go out.", input=Empty, output=ReleaseSettingsOut, method="GET",
         path="/releases/settings", tag="releases")
def release_settings(ctx: Context, _: Empty) -> ReleaseSettingsOut:
    return ReleaseSettingsOut(**load(ctx.session).model_dump())


@command("release_settings_update", "Change how fee runs with direct debits and messages to many are released. Fields "
         "left out stay. What waits already keeps its way. other_person needs a second account that may release.",
         input=ReleaseSettingsUpdate, output=ReleaseSettingsOut, method="PATCH", path="/releases/settings",
         tag="releases")
def release_settings_update(ctx: Context, p: ReleaseSettingsUpdate) -> ReleaseSettingsOut:
    s = ctx.session
    cfg = load(s).model_copy(update=p.model_dump(exclude_none=True))
    if cfg.other_person:
        accounts = [roles.parse(r) for r in s.scalars(select(AdminUser.roles).where(AdminUser.disabled.is_(False)))]
        for way, right in ((cfg.runs, "fees"), (cfg.messages, "messages")):
            able = sum(1 for held in accounts if any(right in roles.RIGHTS_OF_ROLE[r] for r in held))
            if way in ("approval", "both") and able < 2:
                raise CommandError("release_one_account", 409)
    club_settings.store(s, "releases", cfg)
    return ReleaseSettingsOut(**cfg.model_dump())


# --- holds -----------------------------------------------------------------------------------------------------------

class RunPlan(BaseModel):
    """What a fee run is made final with (`ReleaseHold.params`), and the creditor it was planned for: money must not go
    to another account than the one somebody released."""

    collection_date: str | None = None
    due_on: str | None = None
    creditor: list[str] = []


class ReleaseOut(Out):
    id: int
    state: State
    way: Way
    minutes: int  # the grace period
    created_at: str
    created_by: str
    approved_at: str | None
    approved_by: str
    due_at: str | None  # counting: goes out then
    ended_at: str | None
    ended_by: str
    error: str  # failed, or asked again: why (in the reader's language)
    may_approve: bool  # waiting, and the caller may release it
    other_person: bool  # waiting, but somebody else than the caller has to release it
    collection_date: str | None  # a fee run: what it is made final with
    due_on: str | None


def later(minutes: int = 0) -> str:
    """The time so many minutes from now, as `utcnow` writes it."""
    return (datetime.now(UTC) + timedelta(minutes=minutes)).replace(microsecond=0).isoformat()


def latest(s: Session, *, run_id: int | None = None, message_id: int | None = None) -> ReleaseHold | None:
    which = ReleaseHold.run_id == run_id if run_id is not None else ReleaseHold.message_id == message_id
    return s.scalar(select(ReleaseHold).where(which).order_by(ReleaseHold.id.desc()).limit(1))


def active(s: Session, *, run_id: int | None = None, message_id: int | None = None) -> ReleaseHold | None:
    h = latest(s, run_id=run_id, message_id=message_id)
    return h if h is not None and h.state in ACTIVE else None


def _by_token(ctx: Context) -> bool:
    return ctx.actor.startswith("token:")


def _same_person(ctx: Context, h: ReleaseHold) -> bool:
    return load(ctx.session).other_person and ctx.user_id is not None and ctx.user_id == h.user_id


def _error(h: ReleaseHold, lang: str) -> str:
    if not h.error:
        return ""
    code, *args = json.loads(h.error)
    return text_of(code, lang, *args) if code in MESSAGES else text_of("internal", lang)


def out(ctx: Context, h: ReleaseHold | None) -> ReleaseOut | None:
    if h is None:
        return None
    waiting, same = h.state == "waiting", _same_person(ctx, h)
    plan = RunPlan.model_validate_json(h.params)
    return ReleaseOut(id=h.id, state=h.state, way=h.way, minutes=h.minutes, created_at=h.created_at,
                      created_by=h.created_by, approved_at=h.approved_at, approved_by=h.approved_by, due_at=h.due_at,
                      ended_at=h.ended_at, ended_by=h.ended_by, error=_error(h, ctx.lang),
                      may_approve=waiting and not same and not _by_token(ctx), other_person=waiting and same,
                      collection_date=plan.collection_date, due_on=plan.due_on)


def _hold(ctx: Context, way: str, minutes: int, *, run_id: int | None = None, message_id: int | None = None,
          params: str = "{}") -> ReleaseHold:
    counting = way == "delay"
    h = ReleaseHold(run_id=run_id, message_id=message_id, way=way, minutes=minutes, params=params, lang=ctx.lang,
                    state="counting" if counting else "waiting", due_at=later(minutes) if counting else None,
                    created_by=ctx.actor, user_id=ctx.user_id)
    ctx.session.add(h)
    ctx.session.flush()
    return h


def _end(h: ReleaseHold, state: State, by: str) -> None:
    h.state, h.ended_at, h.ended_by, h.due_at = state, utcnow(), by, None


def hold_run(ctx: Context, run_id: int, plan: RunPlan) -> bool:
    """Whether the fee run waits now (else it is made final at once)."""
    cfg = load(ctx.session)
    if cfg.runs == "none":
        return False
    _hold(ctx, cfg.runs, cfg.runs_minutes, run_id=run_id, params=plan.model_dump_json())
    return True


def message_way(s: Session, addresses: int) -> Way:
    """The way a message to so many addresses takes."""
    cfg = load(s)
    return cfg.messages if addresses >= cfg.messages_from else "none"


def by_person(ctx: Context) -> bool:
    """Sent by a person (or their token) in the administration."""
    return ctx.actor.startswith(("admin:", "token:"))


def hold_message(ctx: Context, m: Message) -> bool:
    """Whether the message waits now (else its job is started)."""
    s = ctx.session
    if not by_person(ctx) or demoguard.building():
        return False
    s.flush()
    addresses = s.scalar(select(func.count()).select_from(MessageRecipient).where(
        MessageRecipient.message_id == m.id, MessageRecipient.status.in_(("pending", "open")))) or 0
    way = message_way(s, addresses)
    if way == "none" or not addresses:
        return False
    if s.scalar(select(MessageSignature.id).join(
            MessageRecipient, MessageRecipient.id == MessageSignature.recipient_id).where(
            MessageRecipient.message_id == m.id).limit(1)) is not None:
        return False  # signed on screen for this one e-mail: a signature is a look already, and it does not keep
    _hold(ctx, way, load(s).messages_minutes, message_id=m.id)
    return True


def renew(ctx: Context, h: ReleaseHold) -> ReleaseHold:
    """What waits was changed: earlier approvals do not count for it, the grace period begins again."""
    _end(h, "withdrawn", ctx.actor)
    ctx.session.flush()
    return _hold(ctx, h.way, h.minutes, run_id=h.run_id, message_id=h.message_id, params=h.params)


# --- release and withdraw --------------------------------------------------------------------------------------------

class ApproveIn(In):
    id: int  # the fee run or the message
    release_id: int = Field(description="The release as shown (its id): refused if what waits was changed since.")


def approve(ctx: Context, h: ReleaseHold | None, release_id: int) -> None:
    if h is None or h.state != "waiting":
        raise CommandError("release_not_waiting", 409)
    if h.id != release_id:
        raise CommandError("release_changed", 409)
    if _by_token(ctx):
        raise CommandError("release_by_token", 403)
    if _same_person(ctx, h):
        raise CommandError("release_other_person", 409)
    h.approved_at, h.approved_by, h.error = utcnow(), ctx.actor, ""
    if h.way == "both":
        h.state, h.due_at = "counting", later(h.minutes)
        ctx.session.flush()
    else:
        _release(ctx, h)


def _release(ctx: Context, h: ReleaseHold) -> None:
    from . import feeruns, messages

    _end(h, "released", ctx.actor)
    ctx.session.flush()
    if h.run_id is not None:
        feeruns.finalize_released(ctx, h.run_id, RunPlan.model_validate_json(h.params))
    elif h.message_id is not None:
        messages.start_released(ctx, h.message_id)


def withdraw(ctx: Context, h: ReleaseHold | None) -> None:
    if h is None or h.state not in ACTIVE:
        raise CommandError("release_over", 409)
    _end(h, "withdrawn", ctx.actor)
    ctx.session.flush()


# What a module notes about an e-mail when it is sent (invited on, told on) is put right when the e-mail waited:
# `mail_ref` kind -> told with the numbers of its references once they go out (True) or were taken back (False)
MAIL_WAITED: dict[str, Callable[[Session, list[int], bool], None]] = {}


def tell_modules(s: Session, message_id: int, went: bool) -> None:
    refs: dict[str, list[int]] = {}
    for ref in s.scalars(select(MessageRecipient.mail_ref).where(
            MessageRecipient.message_id == message_id, MessageRecipient.mail_ref != "")):
        kind, _, ident = ref.partition(":")
        refs.setdefault(kind, []).append(int(ident))
    for kind, ids in refs.items():
        if tell := MAIL_WAITED.get(kind):
            tell(s, sorted(set(ids)), went)


# --- the grace period ends -------------------------------------------------------------------------------------------

def _due_one(s: Session, hold_id: int) -> None:
    h = s.get(ReleaseHold, hold_id)
    if h is None or h.state != "counting" or h.due_at is None or h.due_at > later():
        return
    if not modules.enabled(s).get("fees" if h.run_id is not None else "messages"):
        return  # switched off: nothing of it goes out; switched on again much later it asks (LATE)
    if datetime.fromisoformat(h.due_at) < datetime.now(UTC) - LATE:
        h.state, h.due_at, h.error = "waiting", None, json.dumps(["release_late"])
        return
    token = ADDRESS.set(commands.address_form(s))
    try:
        ctx = Context(session=s, actor="system", via="system", lang=h.lang)
        _release(ctx, h)
        commands.audit(ctx, "release_due", str(h.run_id if h.run_id is not None else h.message_id))
    finally:
        ADDRESS.reset(token)


def _failed(s: Session, hold_id: int, error: list) -> None:
    h = s.get(ReleaseHold, hold_id)
    if h is not None and h.state == "counting":
        _end(h, "failed", "system")
        h.error = json.dumps(error, ensure_ascii=False)


def run_due() -> int:
    """Let everything go whose grace period has ended; returns how many were looked at. Each in a transaction of its
    own: one that is refused (the fees changed meanwhile) is noted and stops no other."""
    with db.session() as s:
        due = list(s.scalars(select(ReleaseHold.id).where(
            ReleaseHold.state == "counting", ReleaseHold.due_at <= later()).order_by(ReleaseHold.id)))
    for hold_id in due:
        error: list
        try:
            worker.write(partial(_due_one, hold_id=hold_id))
            continue
        except CommandError as exc:
            error = [exc.code, *exc.args_]
        except Exception:
            log.exception("releasing %s failed", hold_id)
            error = ["internal"]
        worker.write(partial(_failed, hold_id=hold_id, error=error))
    return len(due)


async def loop() -> None:
    from .shared import core as shared

    while True:
        await asyncio.sleep(TICK_SECONDS)
        try:
            if shared.may_write():  # else the computer that works does it
                await asyncio.to_thread(run_due)
        except Exception:
            log.exception("looking for grace periods that ended failed")


def after_restore(database: sqlite3.Connection) -> None:
    """A restored backup: what waited then may have gone out since, so nothing goes by itself."""
    database.execute("UPDATE release_hold SET state = 'waiting', due_at = NULL, error = ? "
                     "WHERE state IN ('waiting', 'counting')", (json.dumps(["release_restored"]),))


# --- what waits ------------------------------------------------------------------------------------------------------

class WaitingOut(Out):
    kind: Literal["run", "message"]
    id: int  # the fee run or the message
    title: str  # a message's subject
    period_start: str | None  # a fee run
    period_end: str | None
    release: ReleaseOut


class WaitingList(Out):
    items: list[WaitingOut]


@command("release_list", "What waits for a release or for its grace period to end, and fee runs whose release failed: "
         "of the areas the caller may use.", input=Empty, output=WaitingList, method="GET", path="/releases",
         tag="releases")
def release_list(ctx: Context, _: Empty) -> WaitingList:
    s, on = ctx.session, modules.enabled(ctx.session)
    items: list[WaitingOut] = []

    def may(right: str) -> bool:
        return bool(on.get(right)) and (ctx.rights is None or roles.allows(ctx.rights, right))

    if may("fees"):
        newest = select(func.max(ReleaseHold.id)).where(ReleaseHold.run_id.is_not(None)).group_by(ReleaseHold.run_id)
        for h, run in s.execute(select(ReleaseHold, FeeRun).join(FeeRun, FeeRun.id == ReleaseHold.run_id).where(
                ReleaseHold.id.in_(newest), ReleaseHold.state.in_((*ACTIVE, "failed")), FeeRun.status == "draft")
                .order_by(ReleaseHold.id)):
            if (release := out(ctx, h)) is not None:
                items.append(WaitingOut(kind="run", id=run.id, title="", period_start=run.period_start,
                                        period_end=run.period_end, release=release))
    if may("messages"):
        for h, m in s.execute(select(ReleaseHold, Message).join(Message, Message.id == ReleaseHold.message_id).where(
                ReleaseHold.state.in_(ACTIVE)).order_by(ReleaseHold.id)):
            if (release := out(ctx, h)) is not None:
                title = text_of(m.subject, ctx.lang) if m.subject.startswith("automail_log_") else m.subject
                items.append(WaitingOut(kind="message", id=m.id, title=title, period_start=None, period_end=None,
                                        release=release))
    return WaitingList(items=items)
