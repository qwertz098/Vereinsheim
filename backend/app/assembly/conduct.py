"""The meeting itself (right "assembly.minutes": the board and the secretary; applying an election to the offices is
the board's): the check-in list on a phone (present, guardians voting for minors, proxies up to the body's limit,
guests), the quorum, votes per item (counts only, never who voted how), elections with candidates, and after a
confirm step the office holders."""

import json
from datetime import date, timedelta
from typing import Annotated, Literal

from pydantic import Field, StringConstraints
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..commands import CommandError, Context, NotFound, command
from ..models import Member, utcnow
from ..schemas import ById, In, Name, Out
from . import core, rules
from .bodies import TermOut, term_outs
from .meetings import MeetingFull, counts_abstentions, full
from .models import AsmAttendee, AsmCandidate, AsmItem, AsmMeeting, AsmOffice, AsmTerm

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
    others: list[GuestRow]  # present without being on the list today (entitled when the list was made)


def checkin_out(s: Session, m: AsmMeeting) -> Checkin:
    b = core.body_for(s, m.body_id)
    c = core.circle(s, b, m.day)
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
    others = [GuestRow(attendee_id=x.id, name=x.name, left=x.left_at is not None) for x in rows
              if x.role != "guest" and x.member_id not in listed]
    present = core.present_votes(s, m.id)
    entitled = m.entitled_count or len(c.voters)
    needed = rules.quorum_needed(b.quorum_kind, b.quorum_value, entitled)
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
    b = core.body_for(s, m.body_id)
    voters = {v.member_id: v for v in core.circle(s, b, m.day).voters}
    v = voters.get(p.member_id)
    if v is None:
        raise CommandError("asm_not_entitled", 409)
    a = s.scalar(select(AsmAttendee).where(AsmAttendee.meeting_id == m.id, AsmAttendee.member_id == p.member_id))
    if a is not None and a.role == "guest":
        raise CommandError("asm_is_guest", 409)
    if p.state == "absent":
        if a is not None:
            if s.scalar(select(AsmAttendee.id).where(AsmAttendee.holder_id == a.id).limit(1)) is not None:
                raise CommandError("asm_carries_proxies", 409)
            s.delete(a)
        s.flush()
        return checkin_out(s, m)
    if p.state == "left":
        if a is None or a.role not in ("member", "guardian"):
            raise CommandError("asm_not_present", 409)
        a.left_at = a.left_at or utcnow()
        s.flush()
        return checkin_out(s, m)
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
    return checkin_out(s, m)


class GuestIn(In):
    id: int  # the meeting
    name: Name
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
    if p.attendee_id is not None:
        a = s.get(AsmAttendee, p.attendee_id)
        if a is None or a.meeting_id != m.id or a.role != "guest":
            raise NotFound()
        if p.remove:
            s.delete(a)
        else:
            a.left_at = utcnow() if p.left else None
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
    present_votes: Count | None = None  # left out: the votes present now
    resolution: Annotated[str, StringConstraints(max_length=20000)] | None = None
    clear: bool = False  # take the result back (counted wrongly)


def _check_counts(total: int, present: int) -> None:
    if present and total > present:
        raise CommandError("asm_more_votes", 409, total, present)


@command("assembly_item_vote", "Record the result of a vote: yes, no, abstentions, invalid (counts only, also for "
         "an open vote) and the wording decided; the outcome follows from the item's majority (abstentions count "
         "only if the item or body says so; a tie is rejected). More votes than present are refused.", input=VoteIn,
         output=MeetingFull, method="POST", path="/assembly/items/{id}/vote", tag=TAG, right=RIGHT)
def assembly_item_vote(ctx: Context, p: VoteIn) -> MeetingFull:
    s = core.require(ctx)
    item, m = core.item_for(s, p.id)
    core.check_running(m)
    if item.kind == "election":
        raise CommandError("asm_use_election", 409)
    if item.kind == "info":
        raise CommandError("asm_no_vote", 409)
    if p.clear:
        item.yes = item.no = item.abstain = item.invalid = item.present_votes = None
        item.outcome, item.voted_at = "", None
        s.flush()
        return full(s, m)
    b = core.body_for(s, m.body_id)
    present = core.present_votes(s, m.id) if p.present_votes is None else p.present_votes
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


@command("assembly_candidates", "Set the candidates of an election (members or names); before the ballot only.",
         input=CandidatesIn, output=MeetingFull, method="POST", path="/assembly/items/{id}/candidates", tag=TAG,
         right=RIGHT)
def assembly_candidates(ctx: Context, p: CandidatesIn) -> MeetingFull:
    s = core.require(ctx)
    item, m = core.item_for(s, p.id)
    core.check_changeable(m)
    if item.kind != "election":
        raise CommandError("asm_not_election", 409)
    if item.voted_at is not None:
        raise CommandError("asm_item_voted", 409)
    seen: set[str] = set()
    rows = []
    for n, c in enumerate(p.candidates):
        name = c.name
        if c.member_id is not None:
            member = s.get(Member, c.member_id)
            if member is None:
                raise CommandError("unknown_member", 400, c.member_id)
            if member.archived_on is not None:
                raise CommandError("member_archived", 409, member.archived_on)
            name = core.name_of(member)
        if not name:
            raise CommandError("asm_candidate_name", 400)
        key = f"m{c.member_id}" if c.member_id is not None else name.casefold()
        if key in seen:
            raise CommandError("asm_candidate_twice", 409, name)
        seen.add(key)
        rows.append(AsmCandidate(item_id=item.id, member_id=c.member_id, name=name, sort=n))
    for old in s.scalars(select(AsmCandidate).where(AsmCandidate.item_id == item.id)):
        s.delete(old)
    s.flush()
    s.add_all(rows)
    s.flush()
    return full(s, m)


class BallotIn(In):
    id: int  # the item
    votes: dict[int, Count] = Field(max_length=50)  # candidate id -> votes
    no: Count = 0  # votes against (a single candidate)
    abstain: Count = 0
    invalid: Count = 0
    ballots: Count | None = None  # valid ballots with abstentions (several votes per ballot); left out: the sum
    present_votes: Count | None = None
    new_round: bool = False  # keep the earlier ballot (a tie) and count again
    clear: bool = False


@command("assembly_election_vote", "Record the ballot of an election: votes per candidate, against, abstentions, "
         "invalid; who is elected follows from the majority and the seats (equal votes for the last seat elect "
         "nobody: a further round). new_round keeps the earlier ballot in the minutes.", input=BallotIn,
         output=MeetingFull, method="POST", path="/assembly/items/{id}/election", tag=TAG, right=RIGHT)
def assembly_election_vote(ctx: Context, p: BallotIn) -> MeetingFull:
    s = core.require(ctx)
    item, m = core.item_for(s, p.id)
    core.check_running(m)
    if item.kind != "election":
        raise CommandError("asm_not_election", 409)
    if item.applied_at is not None:
        raise CommandError("asm_applied", 409)
    cands = list(s.scalars(select(AsmCandidate).where(AsmCandidate.item_id == item.id).order_by(AsmCandidate.sort)))
    if p.new_round and item.voted_at is not None:
        rounds = json.loads(item.rounds or "[]")
        rounds.append({"candidates": [{"name": c.name, "votes": c.votes or 0} for c in cands], "no": item.no or 0,
                       "abstain": item.abstain or 0, "invalid": item.invalid or 0, "outcome": item.outcome})
        item.rounds = json.dumps(rounds, ensure_ascii=False)
    if p.clear:
        for c in cands:
            c.votes, c.elected, c.accepted = None, False, False
        item.no = item.abstain = item.invalid = item.ballots = item.present_votes = None
        item.outcome, item.voted_at = "", None
        s.flush()
        return full(s, m)
    if not cands:
        raise CommandError("asm_no_candidates", 409)
    known = {c.id for c in cands}
    if set(p.votes) - known:
        raise NotFound()
    b = core.body_for(s, m.body_id)
    present = core.present_votes(s, m.id) if p.present_votes is None else p.present_votes
    votes = {c.id: p.votes.get(c.id, 0) for c in cands}
    ballots = p.ballots
    if ballots is None:
        _check_counts(sum(votes.values()) + p.no + p.abstain + p.invalid, present * max(item.seats, 1))
    else:
        _check_counts(ballots + p.invalid, present)
        if any(v > ballots for v in votes.values()):
            raise CommandError("asm_more_than_ballots", 409)
    result = rules.elect(votes, item.seats, item.majority, no=p.no, abstain=p.abstain, ballots=ballots,
                         present=present, abstentions_count=counts_abstentions(item, b))
    for c in cands:
        c.votes = votes[c.id]
        was = c.elected
        c.elected = c.id in result.elected
        if not c.elected or not was:
            c.accepted = False
    item.no, item.abstain, item.invalid, item.ballots, item.present_votes = (p.no, p.abstain, p.invalid, ballots,
                                                                             present)
    item.outcome = result.outcome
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
    start_on: date | None = None  # left out: the meeting's day
    confirm: bool = False  # false: only show what would change


class ApplyOut(Out):
    applied: bool
    start_on: str
    end_on: str | None
    new_terms: list[str]  # names of the elected (accepted) candidates
    ending: list[TermOut]  # terms that end the day before (the seats are taken by the new holders)
    meeting: MeetingFull | None


def _apply_plan(s: Session, item: AsmItem, m: AsmMeeting, start: date) -> tuple[AsmOffice, list[AsmCandidate],
                                                                                 list[AsmTerm]]:
    office = s.get(AsmOffice, item.office_id) if item.office_id else None
    if office is None:
        raise CommandError("asm_election_office", 409)
    if item.voted_at is None or item.outcome not in ("elected", "tie"):
        raise CommandError("asm_nobody_elected", 409)
    chosen = list(s.scalars(select(AsmCandidate).where(AsmCandidate.item_id == item.id,
                                                       AsmCandidate.elected.is_(True))))
    if any(not c.accepted for c in chosen):
        raise CommandError("asm_not_accepted", 409)
    if not chosen:
        raise CommandError("asm_nobody_elected", 409)
    if any(c.member_id is None for c in chosen):
        raise CommandError("asm_candidate_not_member", 409)
    day = start.isoformat()
    running = core.holders(s, office.id, day)
    chosen_ids = {c.member_id for c in chosen}
    # the new holders take seats; the longest-serving others give theirs up (re-elected holders continue)
    others = [t for t in running if t.member_id not in chosen_ids]
    over = max(len(others) + len(chosen) - office.seats, 0)
    ending = [t for t in running if t.member_id in chosen_ids] + others[:over]
    return office, chosen, ending


@command("assembly_election_apply", "After an election: make the terms of the elected candidates who accepted (from "
         "the meeting's day, for the office's years) and end the terms whose seats they take, the day before "
         "(re-elected holders get a new term). Without confirm only shows what would change.", input=ApplyIn,
         output=ApplyOut, method="POST", path="/assembly/items/{id}/apply", tag=TAG)
def assembly_election_apply(ctx: Context, p: ApplyIn) -> ApplyOut:
    s = core.require(ctx)
    item, m = core.item_for(s, p.id)
    if item.applied_at is not None:
        raise CommandError("asm_applied", 409)
    if m.status not in ("open", "closed"):
        raise CommandError("asm_not_open", 409)
    start = p.start_on or date.fromisoformat(m.day)
    office, chosen, ending = _apply_plan(s, item, m, start)
    end = rules.term_end(start, office.term_years)
    previews = term_outs(s, ending)
    if not p.confirm:
        return ApplyOut(applied=False, start_on=start.isoformat(), end_on=end.isoformat() if end else None,
                        new_terms=[c.name for c in chosen], ending=previews, meeting=None)
    before = (start - timedelta(days=1)).isoformat()
    for t in ending:
        if t.start_on > before:  # began on the same day: entered by mistake for this seat
            raise CommandError("asm_term_overlap", 409)
        t.ended_on, t.end_reason = before, "replaced"
    for c in chosen:
        s.add(AsmTerm(office_id=office.id, member_id=c.member_id, name=c.name, start_on=start.isoformat(),
                      end_on=end.isoformat() if end else None, meeting_id=m.id, item_id=item.id))
    item.applied_at = utcnow()
    s.flush()
    return ApplyOut(applied=True, start_on=start.isoformat(), end_on=end.isoformat() if end else None,
                    new_terms=[c.name for c in chosen], ending=previews, meeting=full(s, m))
