"""The honours' part of the demo club: the usual kinds of honours, two of the demo's members with an earlier
membership (so the club has long-standing members without adding people): one with 25 years this year, honoured
already, one with 40 years still to honour; and the consent topic for congratulations."""

from datetime import date, timedelta

from sqlalchemy import select

from ..commands import Context, run
from ..dates import today
from ..members import member_current
from ..models import Member, MemberPeriod

NAMES = {
    "de": {"silver": "Silberne Ehrennadel", "gold": "Goldene Ehrennadel", "honorary": "Ehrenmitgliedschaft",
           "diamond": "Diamantene Ehrennadel", "reason": "25 Jahre Mitglied, davon zehn als Kassenprüfer/in"},
    "en": {"silver": "Silver pin", "gold": "Gold pin", "honorary": "Honorary membership", "diamond": "Diamond pin",
           "reason": "25 years a member, ten of them as auditor"},
}


def _earlier(ctx: Context, m: Member, first: date) -> None:
    """An earlier membership from `first` that ended a year before the current one began (a year away)."""
    left = date.fromisoformat(m.joined_on) - timedelta(days=366)
    ctx.session.add(MemberPeriod(member_id=m.id, joined_on=first.isoformat(), left_on=left.isoformat()))
    ctx.session.flush()


def seed(ctx: Context, lang: str) -> None:
    n = NAMES.get(lang, NAMES["en"])
    t = today()
    s = ctx.session
    run(ctx, "club_modules_update", {"honours": True})
    silver = run(ctx, "honour_type_create", {"name": n["silver"], "years": 25, "sort": 1}).id
    run(ctx, "honour_type_create", {"name": n["gold"], "years": 40, "sort": 2})
    run(ctx, "honour_type_create", {"name": n["diamond"], "years": 50, "sort": 3})
    run(ctx, "honour_type_create", {"name": n["honorary"], "kind": "honorary", "fee_exempt": True, "sort": 4})
    adults = list(s.scalars(select(Member).where(
        Member.archived_on.is_(None), member_current(t.isoformat()),
        Member.birth_date <= date(t.year - 60, 1, 1).isoformat()).order_by(Member.birth_date, Member.id)))
    if len(adults) < 2:
        return
    # a year away: the anniversary moves on by it, so the first joining lies 26 (41) years back
    _earlier(ctx, adults[0], date(t.year - 26, 3, 1))
    _earlier(ctx, adults[1], date(t.year - 41, 6, 1))
    due = run(ctx, "honours_due", {"year": t.year}).items
    first = next((d for d in due if d.member_id == adults[0].id and d.years == 25), None)
    if first is not None:
        run(ctx, "honour_create", {"member_id": adults[0].id, "type_id": silver, "occasion": "anniversary",
                                   "years": 25, "honoured_on": first.day, "reason": n["reason"]})
    run(ctx, "honours_topic_from_template", {})
