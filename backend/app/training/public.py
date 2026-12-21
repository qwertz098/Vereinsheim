"""The participants' anonymous feedback on a session (setting `participant_feedback`, off by default): a short link
per session (`/feedback#<token>`, a personal link of kind "feedback", hashed like every link), opened by the coach or
the board and shared with the group (participants from the set age, or parents).

Anonymous by construction (decisions 2026-12-21): no name, e-mail or address is asked or stored, nor the address of the
sender or the time of day (only the day; so sending writes no entry in the audit log, whose time would tell). One
answer per device: the page keeps a random key of its own in the browser; the server stores it only hashed together
with the session, so answers to different sessions cannot be put together. Sending again changes the device's answer.
Spam guard: a field people never see (bots fill it: the answer is thrown away, the page looks the same), no links in
comments, at most `MAX_ANSWERS` answers per session and `PER_ADDRESS` sends per link, address and hour (in memory, like
the sign-in's; a whole group may answer from the hall's Wi-Fi). The page is open from the session's day on and while
the session is not cancelled. Averages and comments are shown to coaches and the board only from `min_answers` answers
on.
"""

import hashlib
import re
from typing import Annotated

from pydantic import Field, StringConstraints
from sqlalchemy import delete, func, or_, select

from .. import db, links, modules, worker
from ..auth import Throttle
from ..commands import CommandError, Context, command
from ..dates import today
from ..models import PersonalLink, SportGroup, utcnow
from ..schemas import Ok, Out
from . import core
from .models import TrAnswer, TrPlan
from .settings import load as load_settings

TAG = "training"
MAX_ANSWERS = 200
PER_ADDRESS = 100
SENDS = Throttle(window=3600.0)
_LINK = re.compile(r"(https?://|www\.|\b[a-z0-9-]+\.(com|de|net|org|ru|io|ch|at)\b)", re.IGNORECASE)
Device = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{16,64}$")]


def _plan(ctx: Context, token: str) -> tuple[PersonalLink, TrPlan]:
    modules.require(ctx, "training")
    s = ctx.session
    if not load_settings(s).participant_feedback:
        raise CommandError("link_invalid", 404)
    link = links.resolve(s, core.FEEDBACK_KIND, token, ctx.client_ip)
    plan = s.scalar(select(TrPlan).where(TrPlan.feedback_link_id == link.id))
    if plan is None or plan.day > today().isoformat() or core.cancelled(s, plan):
        raise CommandError("link_invalid", 404)
    ctx.actor = links.actor(link)
    return link, plan


def _hash(plan_id: int, device: str) -> str:
    return hashlib.sha256(f"{plan_id}:{device}".encode()).hexdigest()


class PageIn(links.TokenIn):
    device: Device | None = None


class FeedbackPage(Out):
    group_name: str
    day: str
    start_time: str
    who: str  # participants | parents | both
    min_age: int
    rating: int | None  # this device's answer, if it gave one
    comment: str


@command("training_feedback_page", "The participants' feedback page of a session: which group and day, who is "
         "asked, and this device's earlier answer.", input=PageIn, output=FeedbackPage, method="POST",
         path="/public/training/feedback/page", access="link", tag=TAG, write=False)
def training_feedback_page(ctx: Context, p: PageIn) -> FeedbackPage:
    _, plan = _plan(ctx, p.token)
    s = ctx.session
    cfg = load_settings(s)
    mine = s.scalar(select(TrAnswer).where(TrAnswer.plan_id == plan.id,
                                           TrAnswer.device_hash == _hash(plan.id, p.device))) if p.device else None
    g = s.get(SportGroup, plan.group_id)
    slot = core.slot_of(s, plan)
    return FeedbackPage(group_name=g.name if g else "", day=plan.day,
                        start_time=slot.start_time if slot else plan.start_time, who=cfg.feedback_who,
                        min_age=cfg.feedback_min_age, rating=mine.rating if mine else None,
                        comment=mine.comment if mine else "")


class SendIn(links.TokenIn):
    device: Device
    rating: int = Field(ge=1, le=5)
    comment: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] = ""
    website: Annotated[str, StringConstraints(max_length=200)] = ""  # never shown to people: filled only by bots


@command("training_feedback_send", "Send (or change) this device's anonymous answer: a rating 1–5 and an optional "
         "comment without links.", input=SendIn, output=Ok, method="POST", path="/public/training/feedback",
         access="link", tag=TAG, audit=False)
def training_feedback_send(ctx: Context, p: SendIn) -> Ok:
    link, plan = _plan(ctx, p.token)
    s = ctx.session
    if p.website:
        return Ok()  # a bot: looks accepted, nothing is stored
    if _LINK.search(p.comment):
        raise CommandError("tr_feedback_no_links", 400)
    # counted per link and address of the sender over HTTP; the demo's seed (command line, in process) is not counted
    key = f"tr-feedback:{link.id}:{links._guess_key(ctx.client_ip)}"  # noqa: SLF001 - the same address grouping as links
    if ctx.via in ("api", "ui") and (wait := SENDS.attempt({key: PER_ADDRESS})):
        raise CommandError("tr_feedback_wait", 429, (wait + 59) // 60, retry_after=wait)
    digest = _hash(plan.id, p.device)
    mine = s.scalar(select(TrAnswer).where(TrAnswer.plan_id == plan.id, TrAnswer.device_hash == digest))
    if mine is None:
        count = s.scalar(select(func.count()).select_from(TrAnswer).where(TrAnswer.plan_id == plan.id)) or 0
        if count >= MAX_ANSWERS:
            raise CommandError("tr_feedback_full", 409)
        mine = TrAnswer(plan_id=plan.id, device_hash=digest, rating=p.rating, created_on=today().isoformat())
        s.add(mine)
    mine.rating, mine.comment = p.rating, " ".join(p.comment.split())
    return Ok()


@worker.housekeeping
def drop_ended_links() -> None:
    """Delete the participants' links that were stopped or are over (answers stay with their plans)."""
    with db.session(write=True) as s:
        s.execute(delete(PersonalLink).where(PersonalLink.kind == core.FEEDBACK_KIND, or_(
            PersonalLink.revoked_at.is_not(None), PersonalLink.expires_at < utcnow())))
