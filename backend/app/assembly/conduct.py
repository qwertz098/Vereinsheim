"""The meeting itself (right "assembly.minutes": the board and the secretary; applying an election to the offices is
the board's): the check-in list on a phone (present, guardians voting for minors, proxies up to the body's limit,
guests), the quorum, votes per item (counts only, never who voted how), elections with candidates, and after a
confirm step the office holders."""

import json
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Annotated, Literal

from pydantic import Field, StringConstraints
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..archive import check_not_archived
from ..commands import CommandError, Context, NotFound, command
from ..dates import shown
from ..members import member_current
from ..models import Member, utcnow
from ..schemas import ById, In, Name, Out
from . import core, rules
from .bodies import TermOut, term_outs
from .meetings import MeetingFull, counts_abstentions, full
from .models import AsmAttendee, AsmBody, AsmCandidate, AsmItem, AsmMeeting, AsmOffice, AsmTerm

TAG = "assembly"
RIGHT = "assembly.minutes"
Count = Annotated[int, Field(ge=0, le=1_000_000)]


# --- check-in --------------------------------------------------------------------------------------------------------

class CheckinRow(Out):
    member_id: int
    name: str
    right: str  # vote | guardian (a guardian votes for the minor)
    guardians: list[str]  # guardian names (to choose who votes for a minor)
    state: str  # absent | present | left | proxy (represented) | guardian (a guardian votes)
    attendee_id: int | None
    holder_name: str  # proxy: who carries the vote; guardian: who votes
    carries: int  # proxies this member carries


class GuestRow(Out):
    attendee_id: int
    name: str
    left: bool


class OtherRow(GuestRow):
    member_id: int | None  # None: deleted for good since
    role: str  # member | guardian | proxy


class Checkin(Out):
    meeting_id: int
    status: str
    locked: bool
    entitled: int
    present_votes: int
    quorum_needed: int
    quorum_met: bool
    proxies: bool
    proxy_limit: int
    people: list[CheckinRow]
    guests: list[GuestRow]
    others: list[OtherRow]  # checked in, but no longer entitled (a birth date corrected, a department left)


def checkin_out(s: Session, m: AsmMeeting, b: AsmBody | None = None, c: core.Circle | None = None) -> Checkin:
    """The list; pass the body and the circle when the command has them already (reading all members is the slow
    part of a tap)."""
    b = b or core.meeting_body(s, m)
    c = c or core.circle(s, b, m.day)
    rows = list(s.scalars(select(AsmAttendee).where(AsmAttendee.meeting_id == m.id)))
    by_member = {a.member_id: a for a in rows if a.member_id is not None and a.role != "guest"}
    by_id = {a.id: a for a in rows}
    carries: dict[int, int] = {}
    for a in rows:
        if a.role == "proxy" and a.holder_id is not None:
            carries[a.holder_id] = carries.get(a.holder_id, 0) + 1
    people = []
    listed = set()
    for v in c.voters:
        listed.add(v.member_id)
        found = by_member.get(v.member_id)
        state, holder = "absent", ""
        if found is not None:
            if found.role == "proxy":
                state = "proxy"
                holder = by_id[found.holder_id].name if found.holder_id in by_id else ""
            elif found.role == "guardian":
                state = "guardian" if found.left_at is None else "left"
                holder = found.name
            else:
                state = "present" if found.left_at is None else "left"
        people.append(CheckinRow(member_id=v.member_id, name=v.name, right=v.right,
                                 guardians=[g.name for g in v.guardians], state=state,
                                 attendee_id=found.id if found else None, holder_name=holder,
                                 carries=carries.get(found.id, 0) if found else 0))
    guests = [GuestRow(attendee_id=x.id, name=x.name, left=x.left_at is not None) for x in rows if x.role == "guest"]
    others = [OtherRow(attendee_id=x.id, name=x.name, left=x.left_at is not None, member_id=x.member_id, role=x.role)
              for x in rows if x.role != "guest" and x.member_id not in listed]
    present = core.present_votes(s, m.id)
    entitled = m.entitled_count or len(c.voters)
    needed = core.quorum_needed(m, b, entitled)
    return Checkin(meeting_id=m.id, status=m.status, locked=m.locked_at is not None, entitled=entitled,
                   present_votes=present, quorum_needed=needed, quorum_met=present >= needed, proxies=b.proxies,
                   proxy_limit=b.proxy_limit, people=people, guests=guests, others=others)


@command("assembly_checkin_list", "The check-in list of a meeting: everyone entitled on its day with their state "
         "(present, left, represented by proxy, a guardian votes), guests, the votes present and the quorum.",
         input=ById, output=Checkin, method="GET", path="/assembly/meetings/{id}/checkin", tag=TAG, right=RIGHT)
def assembly_checkin_list(ctx: Context, p: ById) -> Checkin:
    s = core.require(ctx)
    return checkin_out(s, core.meeting_for(s, p.id))


class CheckinIn(In):
    id: int  # the meeting
    member_id: int
    state: Literal["present", "absent", "left", "proxy", "guardian"]
    holder_member_id: int | None = None  # proxy: the present member who carries the vote
    guardian_name: Annotated[str, StringConstraints(max_length=200)] = ""  # guardian: who votes for the minor


@command("assembly_checkin", "Check a member in or out: present, left (the vote no longer counts, nor the proxies "
         "they carry), absent (the line goes), represented by a present member (proxy, if the body allows it, up to "
         "its limit per person), or a minor whose guardian votes (bodies with \"guardians vote\").", input=CheckinIn,
         output=Checkin, method="POST", path="/assembly/meetings/{id}/checkin", tag=TAG, right=RIGHT)
def assembly_checkin(ctx: Context, p: CheckinIn) -> Checkin:
    s = core.require(ctx)
    m = core.meeting_for(s, p.id)
    core.check_running(m)
    core.unsign(m)
    b = core.meeting_body(s, m)
    c = core.circle(s, b, m.day)
    v = next((x for x in c.voters if x.member_id == p.member_id), None)
    a = s.scalar(select(AsmAttendee).where(AsmAttendee.meeting_id == m.id, AsmAttendee.member_id == p.member_id))
    if v is None and (a is None or p.state not in ("absent", "left")):  # who is on the list can always be taken off
        raise CommandError("asm_not_entitled", 409)
    if p.state == "absent":
        if a is not None:
            if s.scalar(select(AsmAttendee.id).where(AsmAttendee.holder_id == a.id).limit(1)) is not None:
                raise CommandError("asm_carries_proxies", 409)
            s.delete(a)
        s.flush()
        return checkin_out(s, m, b, c)
    if p.state == "left":
        if a is None or a.role not in ("member", "guardian"):
            raise CommandError("asm_not_present", 409)
        a.left_at = a.left_at or utcnow()
        s.flush()
        return checkin_out(s, m, b, c)
    assert v is not None  # noqa: S101 - refused above
    if p.state == "present" and v.right == "guardian":
        raise CommandError("asm_minor_guardian", 409)
    if p.state == "guardian" and v.right != "guardian":
        raise CommandError("asm_not_minor", 409)
    if p.state == "guardian" and not p.guardian_name:
        raise CommandError("asm_guardian_name", 400)
    holder: AsmAttendee | None = None
    if p.state == "proxy":
        if not b.proxies:
            raise CommandError("asm_no_proxies", 409)
        if p.holder_member_id is None or p.holder_member_id == p.member_id:
            raise CommandError("asm_proxy_holder", 400)
        holder = s.scalar(select(AsmAttendee).where(AsmAttendee.meeting_id == m.id,
                                                    AsmAttendee.member_id == p.holder_member_id))
        if holder is None or holder.role != "member" or holder.left_at is not None:
            raise CommandError("asm_proxy_holder", 400)
        carried = s.scalar(select(func.count()).select_from(AsmAttendee).where(
            AsmAttendee.holder_id == holder.id, AsmAttendee.member_id != p.member_id)) or 0
        if carried >= b.proxy_limit:
            raise CommandError("asm_proxy_limit", 409, b.proxy_limit)
    if a is not None and a.role == "member" and p.state in ("proxy", "guardian") and s.scalar(
            select(AsmAttendee.id).where(AsmAttendee.holder_id == a.id).limit(1)) is not None:
        raise CommandError("asm_carries_proxies", 409)
    if a is None:
        a = AsmAttendee(meeting_id=m.id, member_id=p.member_id, name=v.name)
        s.add(a)
    a.left_at = None
    a.holder_id = holder.id if holder is not None else None
    if p.state == "guardian":
        a.role, a.name, a.for_name = "guardian", p.guardian_name, v.name
    else:
        a.role, a.name, a.for_name = ("proxy" if p.state == "proxy" else "member"), v.name, ""
    a.arrived_at = utcnow()
    s.flush()
    return checkin_out(s, m, b, c)


class GuestIn(In):
    id: int  # the meeting
    name: Name | None = None  # a new guest
    attendee_id: int | None = None  # with left: the guest leaves; with remove: the line goes
    left: bool = False
    remove: bool = False


@command("assembly_guest", "Add a guest without a vote (a speaker, a member of the press, a member not entitled), "
         "mark one as left or remove the line.", input=GuestIn, output=Checkin, method="POST",
         path="/assembly/meetings/{id}/guests", tag=TAG, right=RIGHT)
def assembly_guest(ctx: Context, p: GuestIn) -> Checkin:
    s = core.require(ctx)
    m = core.meeting_for(s, p.id)
    core.check_running(m)
    core.unsign(m)
    if p.attendee_id is not None:
        a = s.get(AsmAttendee, p.attendee_id)
        if a is None or a.meeting_id != m.id or a.role != "guest":
            raise NotFound()
        if p.remove:
            s.delete(a)
        else:
            a.left_at = utcnow() if p.left else None
    elif p.name is None:
        raise CommandError("asm_guest_name", 400)
    else:
        s.add(AsmAttendee(meeting_id=m.id, name=p.name, role="guest"))
    s.flush()
    return checkin_out(s, m)


# --- votes -----------------------------------------------------------------------------------------------------------

class VoteIn(In):
    id: int  # the item
    yes: Count = 0
    no: Count = 0
    abstain: Count = 0
    invalid: Count = 0
    present_votes: Count | None = None  # left out: the votes present now (a body without check-in states them)
    quorum_ok: bool = False  # record although the quorum is missed (the minutes say so)
    resolution: Annotated[str, StringConstraints(max_length=20000)] | None = None
    clear: bool = False  # take the result back (counted wrongly)


def _check_counts(total: int, present: int) -> None:
    if total > present:
        raise CommandError("asm_more_votes", 409, total, present)


def _present(s: Session, m: AsmMeeting, b: AsmBody, given: int | None, quorum_ok: bool) -> int:
    """The votes present at a vote; below the quorum only when confirmed."""
    present = core.present_votes(s, m.id) if given is None else given
    needed = core.quorum_needed(m, b)
    if present < needed and not quorum_ok:
        raise CommandError("asm_no_quorum", 409, present, needed)
    return present


@command("assembly_item_vote", "Record the result of a vote: yes, no, abstentions, invalid (counts only, also for "
         "an open vote) and the wording decided; the outcome follows from the item's majority (abstentions count "
         "only if the item or body says so; a tie is rejected). More votes than present are refused, and a vote "
         "without the quorum unless quorum_ok.", input=VoteIn,
         output=MeetingFull, method="POST", path="/assembly/items/{id}/vote", tag=TAG, right=RIGHT)
def assembly_item_vote(ctx: Context, p: VoteIn) -> MeetingFull:
    s = core.require(ctx)
    item, m = core.item_for(s, p.id)
    core.check_running(m)
    core.unsign(m)
    if item.kind == "election":
        raise CommandError("asm_use_election", 409)
    if item.kind == "info":
        raise CommandError("asm_no_vote", 409)
    if p.clear:
        item.yes = item.no = item.abstain = item.invalid = item.present_votes = None
        item.outcome, item.voted_at = "", None
        s.flush()
        return full(s, m)
    b = core.meeting_body(s, m)
    present = _present(s, m, b, p.present_votes, p.quorum_ok)
    _check_counts(p.yes + p.no + p.abstain + p.invalid, present)
    item.yes, item.no, item.abstain, item.invalid, item.present_votes = p.yes, p.no, p.abstain, p.invalid, present
    item.outcome = rules.decide(item.majority, p.yes, p.no, p.abstain, present=present,
                                abstentions_count=counts_abstentions(item, b))
    if p.resolution is not None:
        item.resolution = p.resolution
    item.voted_at = utcnow()
    s.flush()
    return full(s, m)


class CandidateIn(In):
    member_id: int | None = None
    name: Annotated[str, StringConstraints(max_length=200)] = ""  # someone not in the member list


class CandidatesIn(In):
    id: int  # the item
    candidates: list[CandidateIn] = Field(max_length=50)
    new_round: bool = False  # after a ballot: keep it as an earlier one, the next is between these


@command("assembly_candidates", "Set the candidates of an election (members or names) before the ballot; with "
         "new_round for a further one after a tie (the ballot counted is kept, whoever is elected already stays).",
         input=CandidatesIn, output=MeetingFull, method="POST", path="/assembly/items/{id}/candidates", tag=TAG,
         right=RIGHT)
def assembly_candidates(ctx: Context, p: CandidatesIn) -> MeetingFull:
    s = core.require(ctx)
    item, m = core.item_for(s, p.id)
    core.check_changeable(m)
    core.unsign(m)
    if item.kind != "election":
        raise CommandError("asm_not_election", 409)
    if item.applied_at is not None:
        raise CommandError("asm_applied", 409)
    if item.voted_at is not None and not p.new_round:
        raise CommandError("asm_item_voted", 409)
    olds = _candidates(s, item)
    seen: set[str] = set()
    rows = []
    first = len(olds)  # after those who stay
    for n, c in enumerate(p.candidates, start=first):
        name = c.name
        if c.member_id is not None:
            member = s.get(Member, c.member_id)
            if member is None:
                raise CommandError("unknown_member", 400, c.member_id)
            check_not_archived(member)
            name = core.name_of(member)
        if not name:
            raise CommandError("asm_candidate_name", 400)
        key = _key(c.member_id, name)
        if key in seen:
            raise CommandError("asm_candidate_twice", 409, name)
        seen.add(key)
        rows.append(AsmCandidate(item_id=item.id, member_id=c.member_id, name=name, sort=n))
    if item.voted_at is not None:
        _keep_round(item, olds)
        _clear_ballot(item, olds)
    # who is elected already keeps the seat with the votes of their ballot, named again or not
    stay = {_key(old.member_id, old.name) for old in olds if old.elected_in is not None}
    rows = [r for r in rows if _key(r.member_id, r.name) not in stay]
    for old in olds:
        if old.elected_in is None:
            s.delete(old)
    s.flush()
    s.add_all(rows)
    s.flush()
    return full(s, m)


def _key(member_id: int | None, name: str) -> str:
    """The same candidate: the member, or the name of somebody not in the member list."""
    return f"m{member_id}" if member_id is not None else name.casefold()


def _candidates(s: Session, item: AsmItem) -> list[AsmCandidate]:
    return list(s.scalars(select(AsmCandidate).where(AsmCandidate.item_id == item.id).order_by(AsmCandidate.sort)))


def _keep_round(item: AsmItem, cands: list[AsmCandidate]) -> None:
    """The ballot counted becomes an earlier one (the minutes show every ballot). While a seat is still open, those
    it elected keep theirs and the further ballot is between the others; with every seat filled it is held again as a
    whole (contested)."""
    rounds = json.loads(item.rounds or "[]")
    standing = [c for c in cands if c.elected_in is None]
    rounds.append({"candidates": [{"name": c.name, "votes": c.votes or 0} for c in standing], "no": item.no or 0,
                   "abstain": item.abstain or 0, "invalid": item.invalid or 0, "ballots": item.ballots,
                   "present_votes": item.present_votes, "outcome": item.outcome})
    item.rounds = json.dumps(rounds, ensure_ascii=False)
    if sum(c.elected for c in cands) < item.seats:
        for c in standing:
            if c.elected:
                c.elected_in = len(rounds)


def _clear_ballot(item: AsmItem, cands: list[AsmCandidate]) -> None:
    """Take the running ballot back; who an earlier one elected stays."""
    for c in cands:
        if c.elected_in is None:
            c.votes, c.elected, c.accepted = None, False, False
    item.no = item.abstain = item.invalid = item.ballots = item.present_votes = None
    item.outcome, item.voted_at = "", None


class BallotIn(In):
    id: int  # the item
    votes: dict[int, Count] = Field(default={}, max_length=50)  # candidate id -> votes
    no: Count = 0  # votes against (a single candidate)
    abstain: Count = 0
    invalid: Count = 0
    ballots: Count | None = None  # valid ballots with abstentions (several votes per ballot); left out: the sum
    present_votes: Count | None = None
    quorum_ok: bool = False
    new_round: bool = False  # keep the earlier ballot (a tie) and count again
    clear: bool = False


@command("assembly_election_vote", "Record the ballot of an election: votes per candidate, against, abstentions, "
         "invalid; who is elected follows from the majority and the seats (equal votes for the last seat elect "
         "nobody: a further round). new_round keeps the earlier ballot in the minutes; who it elected keeps the seat, "
         "the further ballot fills the seats still open and takes no votes for them.", input=BallotIn,
         output=MeetingFull, method="POST", path="/assembly/items/{id}/election", tag=TAG, right=RIGHT)
def assembly_election_vote(ctx: Context, p: BallotIn) -> MeetingFull:
    s = core.require(ctx)
    item, m = core.item_for(s, p.id)
    core.check_running(m)
    core.unsign(m)
    if item.kind != "election":
        raise CommandError("asm_not_election", 409)
    if item.applied_at is not None:
        raise CommandError("asm_applied", 409)
    cands = _candidates(s, item)
    if p.new_round and item.voted_at is not None:
        _keep_round(item, cands)
    if p.clear:
        _clear_ballot(item, cands)
        s.flush()
        return full(s, m)
    stay = {c.id: c for c in cands if c.elected_in is not None}
    standing = [c for c in cands if c.id not in stay]
    if not standing:
        raise CommandError("asm_no_candidates", 409)
    if set(p.votes) - {c.id for c in cands}:
        raise NotFound()
    for cid in p.votes:
        if cid in stay:
            raise CommandError("asm_elected_stays", 409, stay[cid].name)
    seats = max(item.seats - len(stay), 1)
    b = core.meeting_body(s, m)
    present = _present(s, m, b, p.present_votes, p.quorum_ok)
    votes = {c.id: p.votes.get(c.id, 0) for c in standing}
    ballots = p.ballots
    if ballots is None:
        _check_counts(sum(votes.values()) + p.no + p.abstain + p.invalid, present * seats)
    else:
        _check_counts(ballots + p.invalid, present)
        if any(v > ballots for v in votes.values()):
            raise CommandError("asm_more_than_ballots", 409)
    result = rules.elect(votes, seats, item.majority, no=p.no, abstain=p.abstain, ballots=ballots,
                         present=present, abstentions_count=counts_abstentions(item, b))
    for c in standing:
        c.votes = votes[c.id]
        was = c.elected
        c.elected = c.id in result.elected
        if not c.elected or not was:
            c.accepted = False
    item.no, item.abstain, item.invalid, item.ballots, item.present_votes = (p.no, p.abstain, p.invalid, ballots,
                                                                             present)
    item.outcome = result.outcome
    office = s.get(AsmOffice, item.office_id) if item.office_id else None
    item.office_name = office.name if office is not None else item.office_name
    item.voted_at = utcnow()
    s.flush()
    return full(s, m)


class AcceptIn(In):
    id: int  # the candidate
    accepted: bool


@command("assembly_candidate_accept", "Record that an elected candidate accepts the election (or not).",
         input=AcceptIn, output=MeetingFull, method="POST", path="/assembly/candidates/{id}/accept", tag=TAG,
         right=RIGHT)
def assembly_candidate_accept(ctx: Context, p: AcceptIn) -> MeetingFull:
    s = core.require(ctx)
    c = s.get(AsmCandidate, p.id)
    if c is None:
        raise NotFound()
    item, m = core.item_for(s, c.item_id)
    core.check_changeable(m)
    core.unsign(m)
    if item.applied_at is not None:
        raise CommandError("asm_applied", 409)
    if p.accepted and not c.elected:
        raise CommandError("asm_not_elected", 409)
    c.accepted = p.accepted
    s.flush()
    return full(s, m)


# --- applying an election to the offices -----------------------------------------------------------------------------

class ApplyIn(In):
    id: int  # the election item
    start_on: date | None = None  # left out: the meeting's day (from then on, at most a year later)
    end_terms: list[int] | None = Field(default=None, max_length=50)  # which terms make room; left out: the longest
    confirm: bool = False  # false: only show what would change


class ApplyOut(Out):
    applied: bool
    start_on: str
    end_on: str | None
    new_terms: list[str]  # names of the elected (accepted) candidates
    ending: list[TermOut]  # terms that end the day before (the seats are taken by the new holders)
    running: list[TermOut]  # the terms of those not elected anew: `must_end` of them make room
    must_end: int
    meeting: MeetingFull | None


@dataclass
class _Plan:
    office: AsmOffice
    new: list[AsmCandidate]  # elected, without a term of this election yet
    ending: list[AsmTerm]
    running: list[AsmTerm]
    must_end: int


def _apply_plan(s: Session, item: AsmItem, m: AsmMeeting, start: date, end_terms: list[int] | None,
                lang: str) -> _Plan:
    office = s.get(AsmOffice, item.office_id) if item.office_id else None
    if office is None:
        raise CommandError("asm_election_office", 409)
    held_on = date.fromisoformat(m.day)
    if not held_on <= start <= held_on + timedelta(days=366):
        raise CommandError("asm_bad_start", 400)
    # also while a further ballot is open: whoever an earlier one elected holds the seat already
    chosen = [c for c in _candidates(s, item) if c.elected]
    if any(not c.accepted for c in chosen):
        raise CommandError("asm_not_accepted", 409)
    if not chosen:
        raise CommandError("asm_nobody_elected", 409)
    day = start.isoformat()
    # applied before and one of the terms removed since: only that one is made again, not one that has ended
    terms = s.execute(select(AsmTerm.member_id, AsmTerm.ended_on).where(AsmTerm.item_id == item.id)).all()
    have = {mid for mid, _ in terms}
    ended = have - {mid for mid, end in terms if end is None}
    new = [c for c in chosen if c.member_id is None or c.member_id not in have]
    for c in new:
        member = s.get(Member, c.member_id) if c.member_id is not None else None
        if member is None:
            raise CommandError("asm_candidate_not_member", 409)
        check_not_archived(member)
        if s.scalar(select(Member.id).where(Member.id == member.id, member_current(day))) is None:
            raise CommandError("asm_candidate_gone", 409, c.name, shown(day, lang))
    if not new:
        raise CommandError("asm_applied", 409)
    running = core.holders(s, office.id, day)
    chosen_ids, new_ids = {c.member_id for c in chosen} - ended, {c.member_id for c in new}
    # the new holders take seats; others give theirs up, the longest-serving unless named (re-elected holders continue)
    others = [t for t in running if t.member_id not in chosen_ids and t.item_id != item.id]
    over = max(len(others) + len(chosen_ids) - office.seats, 0)
    leaving = others[:over]
    if end_terms is not None:
        leaving = [t for t in others if t.id in end_terms]
        if len(leaving) != over or len(set(end_terms)) != over:
            raise CommandError("asm_pick_terms", 400, over)
    return _Plan(office, new, [t for t in running if t.member_id in new_ids] + leaving, others, over)


@command("assembly_election_apply", "After an election: make the terms of the elected candidates who accepted (from "
         "the meeting's day, for the office's years) and end the terms whose seats they take, the day before "
         "(re-elected holders get a new term; end_terms names others than the longest-serving). "
         "Without confirm only shows what would change.", input=ApplyIn,
         output=ApplyOut, method="POST", path="/assembly/items/{id}/apply", tag=TAG)
def assembly_election_apply(ctx: Context, p: ApplyIn) -> ApplyOut:
    s = core.require(ctx)
    item, m = core.item_for(s, p.id)
    if item.applied_at is not None:
        raise CommandError("asm_applied", 409)
    if m.status not in ("open", "closed"):
        raise CommandError("asm_not_open", 409)
    start = p.start_on or date.fromisoformat(m.day)
    plan = _apply_plan(s, item, m, start, p.end_terms, ctx.lang)
    end = rules.term_end(start, plan.office.term_years)
    out = ApplyOut(applied=False, start_on=start.isoformat(), end_on=end.isoformat() if end else None,
                   new_terms=[c.name for c in plan.new], ending=term_outs(s, plan.ending),
                   running=term_outs(s, plan.running), must_end=plan.must_end, meeting=None)
    if not p.confirm:
        return out
    before = (start - timedelta(days=1)).isoformat()
    for t in plan.ending:
        if t.start_on > before:  # began on the same day: entered by mistake for this seat
            raise CommandError("asm_term_overlap", 409)
        t.ended_on, t.end_reason = before, "replaced"
    for c in plan.new:
        s.add(AsmTerm(office_id=plan.office.id, member_id=c.member_id, name=c.name, start_on=start.isoformat(),
                      end_on=end.isoformat() if end else None, meeting_id=m.id, item_id=item.id))
    item.applied_at = utcnow()
    s.flush()
    out.applied, out.meeting = True, full(s, m)
    return out
