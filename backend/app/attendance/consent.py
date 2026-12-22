"""Missing consents on the coach's list (plan, "Zustimmungen verwalten"): who has not answered a current text is marked
in the session's list; the coach tells them about it and records what they say. Stored like every answer
(`consents.record`), way "coach", with the coach's name, the time, and who answered if it was somebody else (for a
minor always: a parent or guardian).

Only whoever leads the group as coach (not as helper) sees and records it, for people in the group today, and only
where the club allows it (`coach_consents`). An answer already given is never shown nor replaced, a "no" neither. The
topic that opens phone and e-mail in the coaches' address book is left out: a coach (or whoever found the link) would
open other people's contact details for themselves. It is asked by the member's own link or by the board.
"""

from typing import Annotated

from pydantic import Field, StringConstraints
from sqlalchemy.orm import Session

from .. import coachlinks, consents
from ..coachlinks import CoachIn
from ..commands import CommandError, Context, command
from ..dates import age_on, parse, today
from ..i18n import message
from ..models import Member
from ..schemas import Out
from . import core
from .settings import contact_topic
from .settings import load as load_settings

TAG = "attendance"


def _may(s: Session, coach: coachlinks.Coach, group_id: int) -> bool:
    return coach.groups.get(group_id) == "coach" and load_settings(s).coach_consents


def missing(s: Session, coach: coachlinks.Coach, group_id: int, people: list[core.PersonRow]) -> list[int]:
    """Those of a list whom the coach can ask: in the group today and without an answer to a current text."""
    if not _may(s, coach, group_id):
        return []
    here = core.roster(s, group_id, today().isoformat())
    ids = [p.member_id for p in people if p.member_id is not None and p.member_id in here]
    return consents.unanswered_by(s, ids, contact_topic(s))


class MemberIn(CoachIn):
    group_id: int
    member_id: int


class OpenConsents(Out):
    member_id: int
    name: str
    minor: bool  # a parent or guardian answers: their name is required
    texts: list[consents.PublicText]  # without an answer


def _member(ctx: Context, p: MemberIn) -> tuple[coachlinks.Coach, Member]:
    s = ctx.session
    coach = coachlinks.resolve(ctx, p.token, p.pin)
    if not coach.groups:
        raise CommandError("module_off", 409, "attendance")
    if p.group_id not in coach.groups:
        raise CommandError("att_not_own_group", 403)
    if not _may(s, coach, p.group_id):
        raise CommandError("att_no_consents", 403)
    m = s.get(Member, p.member_id)
    if m is None or m.id not in core.roster(s, p.group_id, today().isoformat()):
        raise CommandError("att_not_in_group_today", 400)
    ctx.audit_target = str(m.id)
    return coach, m


def _open(ctx: Context, m: Member) -> OpenConsents:
    s = ctx.session
    birth = parse(m.birth_date)
    return OpenConsents(member_id=m.id, name=f"{m.first_name} {m.last_name}",
                        minor=birth is not None and age_on(birth, today()) < 18,
                        texts=consents.unanswered_texts(s, m.id, ctx.lang, contact_topic(s)))


@command("coach_consents", "The consent texts somebody in the coach's group has not answered yet, to ask them in "
         "person.", input=MemberIn, output=OpenConsents, method="POST", path="/public/coach/consents", access="link",
         tag=TAG, write=False, audit=True)
def coach_consents(ctx: Context, p: MemberIn) -> OpenConsents:
    _coach, m = _member(ctx, p)
    return _open(ctx, m)


class RecordIn(MemberIn):
    answers: dict[int, bool] = Field(max_length=100)  # text id -> agreed; texts left out stay open
    # who answered, if not the member; required for a minor
    answered_by: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] = ""


@command("coach_consents_record", "Record what somebody in the coach's group answered in person to consent texts they "
         "had not answered yet, with the coach's name and the time. Returns the texts still open.", input=RecordIn,
         output=OpenConsents, method="POST", path="/public/coach/consents/record", access="link", tag=TAG)
def coach_consents_record(ctx: Context, p: RecordIn) -> OpenConsents:
    s = ctx.session
    coach, m = _member(ctx, p)
    before = _open(ctx, m)
    if not p.answers:
        raise CommandError("nothing_answered", 400)
    if before.minor and not p.answered_by:
        raise CommandError("att_consent_guardian", 400)
    texts = {t.id: t for t in before.texts}
    for text_id, agreed in p.answers.items():
        text = texts.get(text_id)
        if text is None:  # answered meanwhile, a new version, or a topic coaches do not ask about
            raise CommandError("att_consent_changed", 409)
        if text.required and not agreed:
            raise CommandError("att_consent_required", 400, text.title)
    by = f"{coach.member.first_name} {coach.member.last_name}"
    if p.answered_by:
        by = message("att_consent_by", ctx.lang, by, p.answered_by)
    consents.record(s, m.id, p.answers, "coach", by)
    s.flush()
    return _open(ctx, m)
