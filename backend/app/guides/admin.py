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
    left_on: date | None  # last day in the club, once known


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


class GroupGiven(Out):
    group_id: int
    name: str
    role: str  # of the one who takes over or is new
    first_day: date | None
    last_day: date | None
    afterwards: str


class RunRow(Out):
    id: int
    kind: str
    leaving: list[PersonOut]
    joining: list[PersonOut]
    done: int | None  # done or skipped; not worked out for finished runs in the list
    steps_total: int | None
    created_by: str
    created_on: date
    finished_on: date | None


class RunOut(RunRow):
    steps: list[StepOut]
    leads: list[GroupLead]  # a change of coach: the groups the leaving person can still hand over
    given: list[GroupGiven]  # groups assigned or handed over in this run: the days can be corrected
    people_fixed: bool  # groups were assigned to them: only a missing successor can still be added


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
        may = steps.may(case.ctx, step)  # what the data says is only for those who may see that data
        fact = step.check(case) if step.check else steps.Fact()
        mark = marks.get(step.key)
        state = mark["state"] if mark else "done" if fact.done else "waiting" if fact.waiting else "open"
        out.append(StepOut(key=step.key, state=state, auto=not mark and fact.done, detail=fact.detail if may else "",
                           by=mark["by"] if mark else "", on=parse(mark["on"]) if mark else None, may=may,
                           right=step.right))
    return out


def _people(members: list[Member]) -> list[PersonOut]:
    return [PersonOut(member_id=m.id, name=steps.name_of(m), left_on=parse(m.left_on)) for m in members]


def _row(case: steps.Case, found: list[StepOut] | None) -> dict[str, Any]:
    r = case.run
    return {"id": r.id, "kind": r.kind, "leaving": _people(case.leaving), "joining": _people(case.joining),
            "done": sum(x.state in ("done", "skipped") for x in found) if found is not None else None,
            "steps_total": len(found) if found is not None else None,
            "created_by": r.created_by, "created_on": parse(r.created_at[:10]), "finished_on": parse(r.finished_on)}


def _out(ctx: Context, r: GuideRun) -> RunOut:
    case = steps.case_of(ctx, r)
    found = _steps(case)
    leads = []
    if r.kind == "coach_change":
        taken = {*case.groups, *(g for m in case.leaving for g in steps.elsewhere(ctx.session, r, m.id))}
        leads = [GroupLead(group_id=row.group_id, name=name, role=row.role, since=date.fromisoformat(row.since),
                           until=parse(row.until))
                 for m in case.leaving for row, name in steps.lead_rows(ctx.session, m.id, today().isoformat())
                 if row.group_id not in taken]
    names = ctx.session.execute(select(SportGroup.id, SportGroup.name).where(SportGroup.id.in_(case.groups))
                                .order_by(SportGroup.sort, SportGroup.name.collate("vh_fold"))).all()
    given = [GroupGiven(group_id=gid, name=name, role=g["role"], first_day=parse(g["first"] or None),
                        last_day=parse(g["last"] or None), afterwards=g["afterwards"])
             for gid, name in names for g in [case.groups[gid]]]
    return RunOut(**_row(case, found), steps=found, leads=leads, given=given, people_fixed=_fixed(case))


def _fixed(case: steps.Case) -> bool:
    return bool(case.joining) and any(g["first"] for g in case.groups.values())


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
            items.append(RunRow(**_row(case, None if r.finished_on else _steps(case))))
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
    before = {side: set(s.scalars(select(GuidePerson.member_id).where(GuidePerson.run_id == r.id,
                                                                     GuidePerson.side == side)))
              for side in ("leaving", "joining")}
    day = today().isoformat()
    for mid in {*leaving} - before["leaving"] | {*joining} - before["joining"]:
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


@command("guide_people", "Change who a run is about (a successor found later, one more board member). Coaches stay "
         "once groups were assigned to them in the run; a successor can still be added.",
         input=PeopleUpdate, output=RunOut, method="PUT",
         path="/guides/{id}/people", tag=TAG)
def guide_people(ctx: Context, p: PeopleUpdate) -> RunOut:
    r = _run(ctx, p.id, open_only=True)
    case = steps.case_of(ctx, r)
    if _fixed(case) or (case.groups and [m.id for m in case.leaving] != p.leaving):
        raise CommandError("guide_people_fixed", 409)
    _set_people(ctx.session, r, p)
    r.updated_at = utcnow()
    return _out(ctx, r)


class StepIn(In):
    id: int
    step: str = Field(max_length=40)
    state: Literal["open", "done", "skipped"]  # open: take the tick back (what the data shows stays)


@command("guide_step", "Tick a step as done, skip it, or open it again. Whoever may open the run may tick every "
         "step, also one somebody else does; what the tick says changes nothing else.",
         input=StepIn, output=RunOut, method="PATCH",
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
    contact: bool = False  # the new person becomes the groups' contact (where the other one was, or nobody is)


Rows = list[dict[str, Any]]
Given = dict[str, Any]  # what this run did with a group before: first, role, last, afterwards (guide_run.groups)


def _given(row: MemberGroup, **changes: Any) -> dict[str, Any]:
    return {"id": row.id, "group_id": row.group_id, "role": row.role, "since": row.since, "until": row.until, **changes}


def _shift(day: str, days: int) -> str:
    return (date.fromisoformat(day) + timedelta(days=days)).isoformat()


def taken_on(rows: Rows, group_id: int, role: str, first: str, before: Given | None = None) -> tuple[Rows, Given]:
    """The memberships of a person who leads a group from `first` on, and what was done to them (`made`, `cut`, see
    schema.py): a participant's (or other role's) time there ends the day before; one that begins on that day or later
    becomes this one. `before`: assigned in this run already, the day or role is corrected."""
    mine: dict[str, Any] = {}
    if before and before["first"] and before["made"]:
        leads = sorted((r for r in rows if r["group_id"] == group_id and r["role"] in steps.LEAD_ROLES),
                       key=lambda x: x["since"])
        # as entered; changed on the member's page since: the latest one
        mine = next((r for r in leads if (r["since"], r["role"]) == (before["first"], before["role"])),
                    leads[-1] if leads else {})
    if mine:
        rows = [r for r in rows if r is not mine]
        if before and before["cut"]:  # the time before gets the end back that it had
            rows = [{**r, **before["cut"]} if r["group_id"] == group_id and r["until"] == _shift(mine["since"], -1)
                    else r for r in rows]
    out: Rows = []
    covered = False
    done: Given = {"made": True, "cut": None}
    for row in sorted(rows, key=lambda x: x["since"]):
        if row["group_id"] != group_id or (row["until"] is not None and row["until"] < first):
            out.append(row)
        elif row["since"] < first and row["role"] == role:
            out.append({**row, "until": None})  # leads it already, now without an end
            covered, done["made"] = True, False
        elif row["since"] < first:
            out.append({**row, "until": _shift(first, -1)})
            done["cut"] = {"until": row["until"]}
        elif not covered:
            out.append({**row, "role": role, "since": first, "until": None})
            covered = True
        # else: a later time in the group, now part of this one
    if not covered:
        out.append({"id": mine.get("id"), "group_id": group_id, "role": role, "since": first, "until": None})
    return out, done


def handed_over(rows: Rows, lead: dict[str, Any], last: str, afterwards: str, before: Given | None = None) -> Rows:
    """The memberships of a person whose lead of a group (`lead`, one of `rows`) ends on `last`, and who is `afterwards`
    something else there. Later leads of the group go; a time as participant planned for later stays, after the last
    day. `before`: handed over in this run already, the days are corrected."""
    group_id, next_day = lead["group_id"], _shift(last, 1)
    entered = _shift(lead["until"], 1) if before and lead["until"] else ""  # what this run entered before begins then
    out: Rows = []
    later: Rows = []
    gone: list[int] = []
    for row in sorted(rows, key=lambda x: x["since"]):
        if row["group_id"] != group_id or row["since"] < lead["since"]:
            out.append(row)
        elif row is lead:
            out.append({**row, "until": last})
        elif before and row["since"] == entered and row["role"] == before["afterwards"]:
            gone.append(row["id"])
        elif row["role"] not in steps.LEAD_ROLES and (row["until"] is None or row["until"] >= next_day):
            later.append({**row, "since": max(row["since"], next_day)})
    if afterwards != "none":
        # in place of a row that goes (without its id the member's page would keep that one's end)
        ids = [*gone, *(x["id"] for x in later), None]
        later = [{"id": ids[0], "group_id": group_id, "role": afterwards, "since": next_day, "until": None}]
    return out + later


def _save(ctx: Context, m: Member, rows: Rows) -> None:
    run(ctx, "member_update", {"id": m.id, "groups": rows})
    ctx.session.flush()


@command("guide_groups", "Assign the groups in one go. A new coach: they lead `groups` from `first_day` on. A change "
         "of coach: the leaving person leads them until `last_day` (`afterwards`: none, participant or helper of the "
         "group), the joining one from `first_day` on; without a successor only the lead ends. `contact`: the new "
         "person becomes contact person of the groups at once (a handover: where the leaving one was contact or "
         "deputy; else: where a group has none). Again for a group of the same run: corrects the days.",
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
    for m, day in ((new, first), (old, last if p.afterwards == "none" else _shift(last, 1) if last else "")):
        if m and m.left_on and day > m.left_on:
            raise CommandError("guide_member_until", 400, steps.name_of(m), shown(m.left_on, ctx.lang))
    given = dict(case.groups)
    for g in {x.group_id: x for x in p.groups}.values():
        group = s.get(SportGroup, g.group_id)
        if group is None:
            raise CommandError("unknown_group", 400, g.group_id)
        before = given.get(g.group_id)
        if old:
            rows = [_given(x) for x in old.groups]
            lead = _lead(ctx, r, old, group, rows, before)
            if last < lead["since"]:
                raise CommandError("guide_last_day_early", 400, steps.name_of(old), group.name,
                                   shown(lead["since"], ctx.lang))
            _save(ctx, old, handed_over(rows, lead, last, p.afterwards, before))
        done: Given = {"made": False, "cut": None}
        if new:
            rows, done = taken_on([_given(x) for x in new.groups], g.group_id, g.role, first, before)
            _save(ctx, new, rows)
            if p.contact:
                _name_contact(ctx, group, old, new)
        given[g.group_id] = {"first": first if new else "", "role": g.role, "last": last if old else "",
                             "afterwards": p.afterwards, **done}
    r.groups, r.updated_at = json.dumps(given), utcnow()
    return _out(ctx, r)


def _lead(ctx: Context, r: GuideRun, old: Member, group: SportGroup, rows: Rows,
          before: Given | None) -> dict[str, Any]:
    """The row of `rows` with the lead that is handed over: the current or next one. Handed over in this run already:
    the one that ended then, or the current one if the member's page changed it since."""
    leads = sorted((x for x in rows if x["group_id"] == group.id and x["role"] in steps.LEAD_ROLES),
                   key=lambda x: x["since"])
    day = today().isoformat()
    found = next((x for x in leads if x["until"] is None or x["until"] >= day), None)
    if before:
        found = next((x for x in leads if x["until"] == before["last"]), found or (leads[-1] if leads else None))
    elif found and group.id in steps.elsewhere(ctx.session, r, old.id):
        raise CommandError("guide_given_elsewhere", 409, group.name)
    if found is None:
        raise CommandError("guide_not_led", 409, steps.name_of(old), group.name)
    return found


def _name_contact(ctx: Context, group: SportGroup, old: Member | None, new: Member) -> None:
    """Contact person of the group: in place of the leaving one (as contact or deputy), or where a new
    coach's group has none."""
    change: dict[str, int | None] = {}
    if old is None:
        if group.contact_member_id is None:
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

@archive.on_archive
@archive.on_forget
def forget_member(s: Session, member_id: int) -> None:
    """A member archived or deleted for good leaves the runs. One about a single coach goes with them; a change of the
    board stays, its other steps are about the club."""
    of_member = select(GuidePerson.run_id).where(GuidePerson.member_id == member_id)
    s.execute(delete(GuideRun).where(GuideRun.id.in_(of_member), GuideRun.kind == "coach_new"))
    s.execute(delete(GuideRun).where(GuideRun.id.in_(of_member.where(GuidePerson.side == "leaving")),
                                     GuideRun.kind == "coach_change"))
    # their groups can go to somebody else in the same run
    for r in s.scalars(select(GuideRun).where(GuideRun.id.in_(of_member), GuideRun.kind == "coach_change")):
        r.groups = json.dumps({g: {**x, "first": ""} for g, x in json.loads(r.groups).items()})
    s.execute(delete(GuidePerson).where(GuidePerson.member_id == member_id))


@archive.on_daily
def daily(s: Session, years: int, day: date) -> None:
    """Every night: finished runs go after a year, those about people that nobody touched for two years as well."""
    del years
    s.execute(delete(GuideRun).where(GuideRun.kind != "setup", GuideRun.finished_on
                                     < (day - timedelta(days=KEEP_FINISHED)).isoformat()))
    s.execute(delete(GuideRun).where(GuideRun.kind != "setup", GuideRun.updated_at
                                     < (day - timedelta(days=KEEP_IDLE)).isoformat()))
