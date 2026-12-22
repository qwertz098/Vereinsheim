"""Commands of the guided procedures (tag "guides", right "members": board and membership role; first set-up and change
of the board need "club" too). A run is started with the people it is about, its steps are ticked or skipped by hand or
show as done from the data (steps.py), and the groups of a coach are assigned or handed over in one go here
(`guide_groups`), through `member_update` and `group_update`, so their checks, hooks and audit entries apply."""

import json
from datetime import date, timedelta
from typing import Any, Literal

from pydantic import Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .. import archive
from ..commands import CommandError, Context, NotFound, command, run
from ..dates import parse, shown, today
from ..members import Day
from ..models import AdminUser, Member, MemberGroup, SportGroup, utcnow
from ..schemas import ById, Empty, In, Ok, Out
from . import steps
from .models import GuidePerson, GuideRun

TAG = "guides"
Kind = Literal["setup", "coach_new", "coach_change", "board_change"]
KINDS: tuple[Kind, ...] = ("setup", "coach_new", "coach_change", "board_change")
BOARD_ONLY = {"setup", "board_change"}
KEEP_FINISHED = 365  # days a finished run stays in the list; it is a working aid, no record
KEEP_IDLE = 2 * 365  # days without a change after which one about people goes too


class PersonOut(Out):
    member_id: int
    name: str


class StepOut(Out):
    key: str
    state: Literal["open", "waiting", "done", "skipped"]
    auto: bool  # done by what the data shows, not ticked by somebody
    detail: str  # what the data says, in the reader's language
    by: str  # who ticked or skipped it
    on: date | None
    may: bool  # the caller may do what the step needs (else somebody with that right does it)
    right: str


class GroupLead(Out):
    group_id: int
    name: str
    role: str  # coach | helper
    since: date
    until: date | None


class RunRow(Out):
    id: int
    kind: str
    leaving: list[PersonOut]
    joining: list[PersonOut]
    done: int
    steps_total: int
    created_by: str
    created_on: date
    finished_on: date | None


class RunOut(RunRow):
    steps: list[StepOut]
    leads: list[GroupLead]  # a change of coach: the groups the leaving person can still hand over


class Guides(Out):
    kinds: list[str]  # which procedures the caller may start
    items: list[RunRow]  # under way first, then finished ones, the latest first


def _allowed(ctx: Context, kind: str) -> bool:
    return kind not in BOARD_ONLY or ctx.rights is None or "club" in ctx.rights


def _run(ctx: Context, run_id: int, open_only: bool = False) -> GuideRun:
    row = ctx.session.get(GuideRun, run_id)
    if row is None:
        raise NotFound()
    if not _allowed(ctx, row.kind):
        raise CommandError("forbidden", 403)
    if open_only and row.finished_on:
        raise CommandError("guide_finished", 409)
    return row


def _steps(case: steps.Case) -> list[StepOut]:
    marks: dict[str, dict[str, Any]] = json.loads(case.run.marks)
    out = []
    for step in steps.of(case):
        fact = step.check(case) if step.check else steps.Fact()
        mark = marks.get(step.key)
        state = mark["state"] if mark else "done" if fact.done else "waiting" if fact.waiting else "open"
        out.append(StepOut(key=step.key, state=state, auto=not mark and fact.done, detail=fact.detail,
                           by=mark["by"] if mark else "", on=parse(mark["on"]) if mark else None,
                           may=steps.may(case.ctx, step), right=step.right))
    return out


def _people(members: list[Member]) -> list[PersonOut]:
    return [PersonOut(member_id=m.id, name=steps.name_of(m)) for m in members]


def _row(case: steps.Case, found: list[StepOut]) -> dict[str, Any]:
    r = case.run
    return {"id": r.id, "kind": r.kind, "leaving": _people(case.leaving), "joining": _people(case.joining),
            "done": sum(x.state in ("done", "skipped") for x in found), "steps_total": len(found),
            "created_by": r.created_by, "created_on": parse(r.created_at[:10]), "finished_on": parse(r.finished_on)}


def _out(ctx: Context, r: GuideRun) -> RunOut:
    case = steps.case_of(ctx, r)
    found = _steps(case)
    leads = []
    if r.kind == "coach_change":
        leads = [GroupLead(group_id=row.group_id, name=name, role=row.role, since=date.fromisoformat(row.since),
                           until=parse(row.until))
                 for m in case.leaving for row, name in steps.lead_rows(ctx.session, m.id, today().isoformat())
                 if row.group_id not in case.groups]
    return RunOut(**_row(case, found), steps=found, leads=leads)


def _who(ctx: Context) -> str:
    user = ctx.session.get(AdminUser, ctx.user_id) if ctx.user_id else None
    return (user.name or user.login) if user else ctx.actor


@command("guide_list", "The guided procedures: which ones the caller may start (first set-up, welcoming a coach, a "
         "change of coach, a change of the board) and the runs under way and finished.", input=Empty, output=Guides,
         method="GET", path="/guides", tag=TAG)
def guide_list(ctx: Context, _: Empty) -> Guides:
    rows = ctx.session.scalars(select(GuideRun).order_by(GuideRun.finished_on.is_not(None), GuideRun.finished_on.desc(),
                                                         GuideRun.updated_at.desc(), GuideRun.id.desc()))
    items = []
    for r in rows:
        if _allowed(ctx, r.kind):
            case = steps.case_of(ctx, r)
            items.append(RunRow(**_row(case, _steps(case))))
    return Guides(kinds=[k for k in KINDS if _allowed(ctx, k)], items=items)


@command("guide_get", "One run of a guided procedure with its people and steps: open, waiting, done (ticked by "
         "somebody or shown by the data) or skipped.", input=ById, output=RunOut, method="GET", path="/guides/{id}",
         tag=TAG)
def guide_get(ctx: Context, p: ById) -> RunOut:
    return _out(ctx, _run(ctx, p.id))


class PeopleIn(In):
    leaving: list[int] = Field(default_factory=list, max_length=30)  # member ids: who hands over
    joining: list[int] = Field(default_factory=list, max_length=30)  # member ids: who takes over or is new


def _set_people(s: Session, r: GuideRun, p: PeopleIn) -> None:
    leaving, joining = list(dict.fromkeys(p.leaving)), list(dict.fromkeys(p.joining))
    if set(leaving) & set(joining):
        raise CommandError("guide_same_person", 400)
    if r.kind in ("coach_new", "coach_change"):
        if len(joining) > 1 or len(leaving) > 1:
            raise CommandError("guide_one_person", 400)
        if not (leaving if r.kind == "coach_change" else joining):
            raise CommandError("guide_people_needed", 400)
    if r.kind == "coach_new":
        leaving = []
    if r.kind == "setup":
        leaving = joining = []
    before = set(s.scalars(select(GuidePerson.member_id).where(GuidePerson.run_id == r.id)))
    day = today().isoformat()
    for mid in {*leaving, *joining} - before:
        m = s.get(Member, mid)
        if m is None:
            raise CommandError("unknown_member", 400, mid)
        archive.check_not_archived(m)
        # who takes over must be (or become) a member; who hands over may have left the club already
        if mid in joining and (m.withdrawn_on or (m.left_on and m.left_on < day)):
            raise CommandError("guide_not_member", 400, steps.name_of(m))
    s.execute(delete(GuidePerson).where(GuidePerson.run_id == r.id))
    s.add_all([GuidePerson(run_id=r.id, member_id=mid, side=side)
               for side, ids in (("leaving", leaving), ("joining", joining)) for mid in ids])
    s.flush()


class StartIn(PeopleIn):
    kind: Kind


@command("guide_start", "Start a guided procedure. A new coach needs `joining` (one member), a change of coach "
         "`leaving` (one) and, once known, `joining` (one); a change of the board takes any number on both sides. The "
         "first set-up exists once: starting it again opens it.", input=StartIn, output=RunOut, method="POST",
         path="/guides", tag=TAG)
def guide_start(ctx: Context, p: StartIn) -> RunOut:
    if not _allowed(ctx, p.kind):
        raise CommandError("forbidden", 403)
    s = ctx.session
    if p.kind == "setup" and (old := s.scalar(select(GuideRun).where(GuideRun.kind == "setup"))) is not None:
        return _out(ctx, old)
    r = GuideRun(kind=p.kind, created_by=_who(ctx))
    s.add(r)
    s.flush()
    _set_people(s, r, p)
    if p.kind == "coach_change" and not steps.lead_rows(s, p.leaving[0], today().isoformat()):
        raise CommandError("guide_leads_nothing", 400, steps.name_of(s.get_one(Member, p.leaving[0])))
    return _out(ctx, r)


class PeopleUpdate(PeopleIn):
    id: int


@command("guide_people", "Change who a run is about (a successor found later, one more board member). Not for coaches "
         "once groups were assigned in the run.", input=PeopleUpdate, output=RunOut, method="PUT",
         path="/guides/{id}/people", tag=TAG)
def guide_people(ctx: Context, p: PeopleUpdate) -> RunOut:
    r = _run(ctx, p.id, open_only=True)
    if r.kind.startswith("coach_") and json.loads(r.groups):
        raise CommandError("guide_people_fixed", 409)
    _set_people(ctx.session, r, p)
    r.updated_at = utcnow()
    return _out(ctx, r)


class StepIn(In):
    id: int
    step: str = Field(max_length=40)
    state: Literal["open", "done", "skipped"]  # open: take the tick back (what the data shows stays)


@command("guide_step", "Tick a step as done, skip it, or open it again.", input=StepIn, output=RunOut, method="PATCH",
         path="/guides/{id}/steps/{step}", tag=TAG)
def guide_step(ctx: Context, p: StepIn) -> RunOut:
    r = _run(ctx, p.id, open_only=True)
    if p.step not in {x.key for x in steps.of(steps.case_of(ctx, r))}:
        raise CommandError("guide_unknown_step", 404)
    marks = json.loads(r.marks)
    marks.pop(p.step, None)
    if p.state != "open":
        marks[p.step] = {"state": p.state, "by": _who(ctx), "on": today().isoformat()}
    r.marks, r.updated_at = json.dumps(marks), utcnow()
    return _out(ctx, r)


class FinishIn(In):
    id: int
    finished: bool


@command("guide_finish", "Finish a run (open steps stay as they are) or open it again. Finished runs leave the list "
         "after a year.", input=FinishIn, output=RunOut, method="PATCH", path="/guides/{id}", tag=TAG)
def guide_finish(ctx: Context, p: FinishIn) -> RunOut:
    r = _run(ctx, p.id)
    r.finished_on, r.updated_at = today().isoformat() if p.finished else None, utcnow()
    return _out(ctx, r)


@command("guide_delete", "Delete a run. What was done in its steps stays.", input=ById, output=Ok, method="DELETE",
         path="/guides/{id}", tag=TAG)
def guide_delete(ctx: Context, p: ById) -> Ok:
    ctx.session.delete(_run(ctx, p.id))
    return Ok()


# --- the groups of a coach -------------------------------------------------------------------------------------------

class GroupIn(In):
    group_id: int
    role: Literal["coach", "helper"] = "coach"


class GroupsIn(In):
    id: int
    groups: list[GroupIn] = Field(min_length=1, max_length=50)
    first_day: Day | None = None  # of the one who takes over or is new
    last_day: Day | None = None  # of the one who hands over
    afterwards: Literal["none", "participant", "helper"] = "none"  # what the leaving person is in the groups afterwards
    contact: bool = False  # the new person becomes the groups' contact (a handover: only where the other one was)


Rows = list[dict[str, Any]]


def _given(row: MemberGroup, **changes: Any) -> dict[str, Any]:
    return {"id": row.id, "group_id": row.group_id, "role": row.role, "since": row.since, "until": row.until, **changes}


def _day_before(day: str, days: int = 1) -> str:
    return (date.fromisoformat(day) - timedelta(days=days)).isoformat()


def taken_on(rows: list[MemberGroup], group_id: int, role: str, first: str) -> Rows:
    """The memberships of a person who leads a group from `first` on: a participant's (or other role's) time there ends
    the day before; one that begins on that day or later becomes this one."""
    out: Rows = []
    covered = False
    for row in sorted(rows, key=lambda x: x.since):
        if row.group_id != group_id or (row.until is not None and row.until < first):
            out.append(_given(row))
        elif row.since < first and row.role == role:
            out.append(_given(row, until=None))  # leads it already, now without an end
            covered = True
        elif row.since < first:
            out.append(_given(row, until=_day_before(first)))
        elif not covered:
            out.append(_given(row, role=role, since=first, until=None))
            covered = True
        # else: a later time in the group, now part of this one
    if not covered:
        out.append({"group_id": group_id, "role": role, "since": first, "until": None})
    return out


def handed_over(rows: list[MemberGroup], group_id: int, last: str, then: str) -> Rows:
    """The memberships of a person whose lead of a group ends on `last`, and who is `then` something else there."""
    out: Rows = []
    for row in sorted(rows, key=lambda x: x.since):
        if row.group_id != group_id or (row.until is not None and row.until <= last):
            out.append(_given(row))
        elif row.since <= last:
            out.append(_given(row, until=last))
        # else: begins only after the last day, dropped
    if then != "none":
        out.append({"group_id": group_id, "role": then, "since": _day_before(last, -1), "until": None})
    return out


def _save(ctx: Context, m: Member, rows: Rows) -> None:
    run(ctx, "member_update", {"id": m.id, "groups": rows})
    ctx.session.flush()


@command("guide_groups", "Assign the groups in one go. A new coach: they lead `groups` from `first_day` on. A change "
         "of coach: the leaving person leads them until `last_day` (`then`: none, participant or helper of the group), "
         "the joining one from `first_day` on; without a successor only the lead ends. `contact`: the new person "
         "becomes contact person of the groups at once (a handover: where the leaving one was contact or deputy).",
         input=GroupsIn, output=RunOut, method="POST", path="/guides/{id}/groups", tag=TAG)
def guide_groups(ctx: Context, p: GroupsIn) -> RunOut:
    s = ctx.session
    r = _run(ctx, p.id, open_only=True)
    if not r.kind.startswith("coach_"):
        raise CommandError("guide_unknown_step", 404)
    case = steps.case_of(ctx, r)
    new = case.joining[0] if case.joining else None
    old = case.leaving[0] if case.leaving else None
    if (new and not p.first_day) or (old and not p.last_day):
        raise CommandError("guide_days_needed", 400)
    first, last = (d.isoformat() if d else "" for d in (p.first_day, p.last_day))
    if new and first < new.joined_on:
        raise CommandError("guide_first_day_early", 400, steps.name_of(new), shown(new.joined_on, ctx.lang))
    led = {row.group_id: (row, name) for row, name in reversed(
        steps.lead_rows(s, old.id, today().isoformat()))} if old else {}
    for g in {x.group_id: x for x in p.groups}.values():
        group = s.get(SportGroup, g.group_id)
        if group is None:
            raise CommandError("unknown_group", 400, g.group_id)
        if old:
            if g.group_id not in led:
                raise CommandError("guide_not_led", 409, steps.name_of(old), group.name)
            if last < led[g.group_id][0].since:
                raise CommandError("guide_last_day_early", 400, steps.name_of(old), group.name,
                                   shown(led[g.group_id][0].since, ctx.lang))
            _save(ctx, old, handed_over(old.groups, g.group_id, last, p.afterwards))
        if new:
            _save(ctx, new, taken_on(new.groups, g.group_id, g.role, first))
            if p.contact:
                _name_contact(ctx, group, old, new)
    r.groups = json.dumps(sorted({*case.groups, *(x.group_id for x in p.groups)}))
    r.updated_at = utcnow()
    return _out(ctx, r)


def _name_contact(ctx: Context, group: SportGroup, old: Member | None, new: Member) -> None:
    """Contact person of the group: in place of the leaving one (as contact or deputy), or for a new coach."""
    change: dict[str, int | None] = {}
    if old is None:
        change["contact_member_id"] = new.id
    else:
        for role in ("contact_member_id", "deputy_member_id"):
            if getattr(group, role) == old.id:
                change[role] = new.id
    if not change:
        return
    if "contact_member_id" in change and group.deputy_member_id == new.id:
        change["deputy_member_id"] = None  # nobody is their own deputy
    elif "deputy_member_id" in change and group.contact_member_id == new.id:
        change["deputy_member_id"] = None
    run(ctx, "group_update", {"id": group.id, **change})


# --- forgetting ------------------------------------------------------------------------------------------------------

@archive.on_forget
def forget_member(s: Session, member_id: int) -> None:
    """A member deleted for good leaves the runs; one that has lost whom it was about goes."""
    of_member = select(GuidePerson.run_id).where(GuidePerson.member_id == member_id)
    s.execute(delete(GuideRun).where(GuideRun.id.in_(of_member), GuideRun.kind == "coach_new"))
    s.execute(delete(GuideRun).where(GuideRun.id.in_(of_member.where(GuidePerson.side == "leaving")),
                                     GuideRun.kind == "coach_change"))
    s.execute(delete(GuidePerson).where(GuidePerson.member_id == member_id))


@archive.on_daily
def daily(s: Session, years: int, day: date) -> None:
    """Every night: finished runs go after a year, those about people that nobody touched for two years as well."""
    del years
    s.execute(delete(GuideRun).where(GuideRun.kind != "setup", GuideRun.finished_on
                                     < (day - timedelta(days=KEEP_FINISHED)).isoformat()))
    s.execute(delete(GuideRun).where(GuideRun.kind != "setup", GuideRun.updated_at
                                     < (day - timedelta(days=KEEP_IDLE)).isoformat()))
