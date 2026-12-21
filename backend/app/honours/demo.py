"""The honours' part of the demo club: the usual kinds of honours, two long-standing members (one with 25 years this
year, honoured already, one with 40 years still to honour, whose membership had a break) and the consent topic for
congratulations."""

from datetime import date

from ..commands import Context, run
from ..dates import today

NAMES = {
    "de": {"silver": "Silberne Ehrennadel", "gold": "Goldene Ehrennadel", "honorary": "Ehrenmitgliedschaft",
           "diamond": "Diamantene Ehrennadel", "a": ("Hannelore", "Treu"), "b": ("Herbert", "Lange"),
           "reason": "25 Jahre Mitglied, davon zehn als Kassenprüferin"},
    "en": {"silver": "Silver pin", "gold": "Gold pin", "honorary": "Honorary membership", "diamond": "Diamond pin",
           "a": ("Hannah", "Loyal"), "b": ("Herbert", "Long"), "reason": "25 years a member, ten of them as auditor"},
}


def seed(ctx: Context, lang: str) -> None:
    n = NAMES.get(lang, NAMES["en"])
    t = today()
    run(ctx, "club_modules_update", {"honours": True})
    silver = run(ctx, "honour_type_create", {"name": n["silver"], "years": 25, "sort": 1}).id
    run(ctx, "honour_type_create", {"name": n["gold"], "years": 40, "sort": 2})
    run(ctx, "honour_type_create", {"name": n["diamond"], "years": 50, "sort": 3})
    run(ctx, "honour_type_create", {"name": n["honorary"], "kind": "honorary", "fee_exempt": True, "sort": 4})
    first, last = n["a"]
    day = date(t.year - 25, max(1, t.month - 2), 1)
    a = run(ctx, "member_create", {"first_name": first, "last_name": last, "birth_date": f"{t.year - 70}-02-29"
                                   if (t.year - 70) % 4 == 0 else f"{t.year - 70}-05-14",
                                   "joined_on": day.isoformat(), "language": lang}).id
    run(ctx, "honour_create", {"member_id": a, "type_id": silver, "occasion": "anniversary", "years": 25,
                               "honoured_on": date(t.year, day.month, 1).isoformat(), "reason": n["reason"]})
    first, last = n["b"]
    # 41 years ago, away for one year: the 40th anniversary falls in this year
    b = run(ctx, "member_create", {"first_name": first, "last_name": last, "birth_date": f"{t.year - 80}-09-03",
                                   "joined_on": date(t.year - 41, 11, 1).isoformat(), "language": lang}).id
    _add_break(ctx, b, date(t.year - 41, 11, 1), date(t.year - 21, 10, 31), date(t.year - 20, 11, 1))
    run(ctx, "honours_topic_from_template", {})


def _add_break(ctx: Context, member_id: int, first: date, left: date, again: date) -> None:
    """An earlier membership `first`..`left` and the current one from `again` (as joining again does)."""
    from ..models import Member, MemberPeriod

    s = ctx.session
    m = s.get(Member, member_id)
    if m is None:
        return
    s.add(MemberPeriod(member_id=m.id, joined_on=first.isoformat(), left_on=left.isoformat()))
    m.joined_on = again.isoformat()
    s.flush()
