"""Results on the website: a competition linked to a public date of the website's calendar, with "results on the
website" ticked, shows its started entries on that date's page. A member is named only with consent to the topic
chosen in the settings (template "results_public") and while not archived; everybody else is "participant", a
deleted person too (decisions 2026-12-21). Teams are shown by their name. Under /public/ like the website; 404 while
either module is off or the date is not public."""

from sqlalchemy import select

from .. import consents, modules
from ..commands import Context, NotFound, command
from ..models import Member
from ..schemas import In, Out
from . import core
from .models import CompEvent
from .settings import results_topic

TAG = "competitions"


class EventId(In):
    id: int  # the website's date


class PublicResult(Out):
    name: str  # "" when the person is not named ("participant")
    team: bool
    discipline: str
    unit: str
    category: str
    age_class: str
    state: str  # started | dsq
    place: int | None
    result: str
    medal: int


class PublicResults(Out):
    shown: bool  # the date has results to show
    name: str  # the competition's
    items: list[PublicResult]


@command("competition_public_results", "The results of the competition linked to a public date of the website, if "
         "the club shows them there; members named only with their consent.", input=EventId, output=PublicResults,
         method="GET", path="/public/competitions/results/{id}", access="public", tag=TAG, cache=60)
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
    entries = [x for x in core.sorted_entries(s, e.id) if x.state in ("started", "dsq")]
    outs = core.entry_outs(s, entries, ctx.lang)
    ids = {x.member_id for x in outs if x.member_id}
    archived = set(s.scalars(select(Member.id).where(Member.id.in_(ids), Member.archived_on.is_not(None))))
    agreed = consents.topic_consent(s, ids - archived, results_topic(s))
    items = []
    for x in outs:
        named = x.team_id is not None or (x.member_id is not None and agreed.get(x.member_id) == "yes")
        items.append(PublicResult(name=x.name if named else "", team=x.team_id is not None,
                                  discipline=x.discipline_name, unit=x.unit, category=x.category,
                                  age_class=x.age_class, state=x.state, place=x.place, result=x.result,
                                  medal=x.medal))
    return PublicResults(shown=True, name=e.name, items=items)
