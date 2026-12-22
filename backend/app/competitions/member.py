"""The results page of the members' area (module "memberarea", part "competitions"): one's own starts, or one's
child's, with places, results and personal bests. Entry fees, the board's notes and other people never appear; a team
start shows the team's name."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import modules
from ..commands import Context, command
from ..dates import today
from ..memberarea import access
from ..models import Member
from ..schemas import In, Out
from . import core, evaluations
from .models import CompEntry, CompEvent, CompTeamMember

MODULE = TAG = "competitions"


@access.part(MODULE)
def _has_starts(s: Session, m: Member) -> bool:
    teams = select(CompTeamMember.team_id).where(CompTeamMember.member_id == m.id)
    return s.scalar(select(CompEntry.id).where((CompEntry.member_id == m.id) | CompEntry.team_id.in_(teams))
                    .limit(1)) is not None


class PersonIn(In):
    member_id: int


class MyStart(core.EntryBase):
    event_name: str
    start_date: str
    end_date: str | None
    place_name: str  # where
    via_team: bool


class MyResults(Out):
    member_id: int
    coming: list[MyStart]  # planned or entered, the next first
    results: list[MyStart]  # the newest first
    bests: list[evaluations.Best]
    starts: int
    medals: list[int]


@command("my_results", "The competitions of a person the signed-in one may see (themselves, or their child under 18): "
         "coming starts, results, places and personal bests.", input=PersonIn, output=MyResults, method="GET",
         path="/public/my/competitions/{member_id}", access="member", tag=TAG)
def my_results(ctx: Context, p: PersonIn) -> MyResults:
    modules.require(ctx, MODULE)
    m = access.viewer(ctx).person(p.member_id)
    s = ctx.session
    h = evaluations.history(s, m.id, ctx.lang)
    events = {e.id: e for e in s.scalars(select(CompEvent).where(CompEvent.id.in_({x.event_id for x in h.items})))}
    rows = [MyStart(**x.model_dump(include=set(core.EntryBase.model_fields)), event_name=x.event_name,
                    start_date=x.start_date, end_date=events[x.event_id].end_date,
                    place_name=events[x.event_id].place, via_team=x.via_team) for x in h.items]
    day = today().isoformat()

    def ahead(x: MyStart) -> bool:
        return x.state in ("planned", "registered") and (x.end_date or x.start_date) >= day

    return MyResults(member_id=m.id, coming=[x for x in reversed(rows) if ahead(x)],
                     results=[x for x in rows if x.state not in ("planned", "registered")], bests=h.bests,
                     starts=h.starts, medals=h.medals)
