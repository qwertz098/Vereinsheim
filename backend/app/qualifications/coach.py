"""A coach's own qualifications on their link (read only): their current licences, cards and courses with the
valid-until days and traffic lights, and when their police certificate (or self-declaration) is due again. Nothing
of other people, no notes of the board, no certificate details beyond the day it counts until."""

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import coachlinks
from ..coachlinks import CoachIn
from ..commands import CommandError, Context, command
from ..dates import parse, today
from ..db import fold
from ..schemas import Out
from . import core
from .models import QualRecord, QualType


class OwnRecord(Out):
    type_name: str
    kind: str
    obtained_on: date
    valid_until: date | None
    number: str
    issuer: str
    hours: int | None
    renewal_hours: int | None
    state: str  # valid | due | expired


class OwnProof(Out):
    needed: str  # declaration | certificate
    state: str  # valid | due | expired | missing | talk ("please talk to the board", nothing more: links open easily)
    until: date | None


class CoachQualifications(Out):
    today: date
    days_ahead: int
    records: list[OwnRecord]
    proof: OwnProof | None  # only when the person needs one


@command("coach_qualifications", "The coach's own qualifications (read only): current licences and cards with their "
         "valid-until days and state, and when the police certificate or self-declaration they need is due again.",
         input=CoachIn, output=CoachQualifications, method="POST", path="/public/coach/qualifications",
         access="link", tag=core.TAG, write=False, audit=True)
def coach_qualifications(ctx: Context, p: CoachIn) -> CoachQualifications:
    s = core.require(ctx)
    coach = coachlinks.resolve(ctx, p.token, p.pin)
    if not coach.qualifications:
        raise CommandError("link_invalid", 404)
    mid = coach.member.id
    cfg = core.load_settings(s)
    day = today()
    rows = core.current_records(s, [mid])
    types = {t.id: t for t in s.scalars(select(QualType).where(QualType.id.in_({r.type_id for r in rows})))}
    records = [OwnRecord(type_name=types[r.type_id].name, kind=types[r.type_id].kind,
                         obtained_on=date.fromisoformat(r.obtained_on), valid_until=parse(r.valid_until),
                         number=r.number, issuer=r.issuer, hours=r.hours,
                         renewal_hours=types[r.type_id].renewal_hours, state=core.record_state(r, cfg, day))
               for r in sorted(rows, key=lambda r: (types[r.type_id].sort, fold(types[r.type_id].name)))]
    pr = core.proofs(s, [mid], day)[mid]
    proof = None
    if pr.needed != "none":
        talk = pr.state == "entries"
        proof = OwnProof(needed=pr.needed, state="talk" if talk else pr.state, until=None if talk else pr.until)
    return CoachQualifications(today=day, days_ahead=cfg.days_ahead, records=records, proof=proof)


def has_own(s: Session, member_id: int) -> bool:
    """The member holds a qualification (coachlinks.resolve opens the part for them)."""
    return s.scalar(select(QualRecord.id).where(QualRecord.member_id == member_id).limit(1)) is not None
