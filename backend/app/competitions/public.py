"""Results on the website: a competition linked to a public date of the website's calendar, with "results on the
website" ticked, shows its started entries on that date's page. A member is named only with consent to the topic
chosen in the settings (template "results_public") and while not archived; everybody else is "participant", a
deleted person too (decisions 2026-12-21). Review of competitions, finding 2: a team's name (free text, often names
of people) only when every member of the team agreed, else "Team"; an age class only when it is one of the settings'
(a class typed by hand could say anything); disqualified entries are left out (the consent text covers place, time,
points, age class and team). Finding 13: values come raw with their measure and decimals, the browser writes them in
the reader's language, and the answer is not cached (a withdrawn consent shows at once). Under /public/ like the
website; 404 while either module is off or the date is not public."""

from sqlalchemy import select

from .. import consents, modules
from ..commands import Context, NotFound, command
from ..db import fold
from ..models import Member
from ..schemas import In, Out
from . import core
from .models import CompDiscipline, CompEvent, CompTeamMember
from .settings import load as load_settings
from .settings import results_topic

TAG = "competitions"


class EventId(In):
    id: int  # the website's date


class PublicResult(Out):
    name: str  # "" when the person or team is not named ("participant", "team")
    team: bool
    discipline: str
    measure: str  # time | distance | points | number | place ("" without discipline)
    decimals: int
    unit: str
    category: str
    age_class: str  # "" unless one of the settings' classes
    place: int | None
    value: int | None  # thousandths of the unit (time: milliseconds); the browser writes it
    medal: int


class PublicResults(Out):
    shown: bool  # the date has results to show
    name: str  # the competition's
    items: list[PublicResult]


@command("competition_public_results", "The results of the competition linked to a public date of the website, if "
         "the club shows them there; members named only with their consent.", input=EventId, output=PublicResults,
         method="GET", path="/public/competitions/results/{id}", access="public", tag=TAG)
def competition_public_results(ctx: Context, p: EventId) -> PublicResults:
    s = ctx.session
    on = modules.enabled(s)
    if not (on.get("competitions") and on.get("homepage")):
        raise NotFound()
    from ..homepage.public import _public_event

    _public_event(s, p.id)  # 404 unless the date is published and public
    e = s.scalar(select(CompEvent).where(CompEvent.hp_event_id == p.id))
    if e is None or not e.results_public:
        return PublicResults(shown=False, name="", items=[])
    entries = [x for x in core.sorted_entries(s, e.id) if x.state == "started"]
    outs = core.entry_outs(s, entries, ctx.lang)
    team_people: dict[int, set[int]] = {}
    tids = [x.team_id for x in outs if x.team_id]
    if tids:
        for tid, mid in s.execute(select(CompTeamMember.team_id, CompTeamMember.member_id).where(
                CompTeamMember.team_id.in_(tids))):
            team_people.setdefault(tid, set()).add(mid)
    ids = {x.member_id for x in outs if x.member_id} | {m for ms in team_people.values() for m in ms}
    archived = set(s.scalars(select(Member.id).where(Member.id.in_(ids), Member.archived_on.is_not(None))))
    agreed = {m for m, state in consents.topic_consent(s, ids - archived, results_topic(s)).items() if state == "yes"}
    shipped = {fold(c.name) for c in load_settings(s).age_classes}
    disciplines = {d.id: d for d in s.scalars(select(CompDiscipline).where(
        CompDiscipline.id.in_({x.discipline_id for x in outs if x.discipline_id})))}
    items = []
    for x in outs:
        if x.team_id is not None:
            people = team_people.get(x.team_id, set())
            named = bool(people) and people <= agreed  # every member agreed (a deleted one left the team)
        else:
            named = x.member_id is not None and x.member_id in agreed
        d = disciplines.get(x.discipline_id) if x.discipline_id else None
        items.append(PublicResult(name=x.name if named else "", team=x.team_id is not None,
                                  discipline=x.discipline_name, measure=x.measure, decimals=d.decimals if d else 0,
                                  unit=x.unit, category=x.category,
                                  age_class=x.age_class if fold(x.age_class) in shipped else "", place=x.place,
                                  value=x.value, medal=x.medal))
    return PublicResults(shown=True, name=e.name, items=items)
