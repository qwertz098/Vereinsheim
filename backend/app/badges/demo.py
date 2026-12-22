"""The Sports Badge of the demo club: the children of the parent with an access (memberarea/demo.py) on their way to a
badge, a few others at different stages, and badges of earlier years."""

from datetime import date, timedelta

from sqlalchemy import select

from ..commands import Context, run
from ..dates import today
from ..memberarea import access
from ..memberarea.demo import demo_account
from ..models import Member
from . import rules
from .messages import DISCIPLINES

# area, which of the suggestions, what was written down, points
Try = tuple[rules.Area, int, str, int]
TRIES: list[list[Try]] = [
    [("endurance", 1, "4:55 min", 2), ("strength", 4, "1,35 m", 1), ("speed", 0, "7,1 s", 0)],
    [("endurance", 5, "8:30 min", 3), ("strength", 0, "14,50 m", 2), ("speed", 0, "6,4 s", 2),
     ("coordination", 1, "2,35 m", 2), ("coordination", 5, "12", 1)],
    [("endurance", 0, "17:20 min", 3), ("strength", 2, "7,40 m", 3), ("speed", 1, "21,8 s", 3),
     ("coordination", 0, "1,15 m", 2)],
    [("endurance", 4, "62:00 min", 1), ("strength", 1, "8,25 m", 1), ("speed", 2, "20,1 s", 1),
     ("coordination", 3, "24,00 m", 1)],
]


def seed(ctx: Context, lang: str) -> None:
    s, t = ctx.session, today()
    run(ctx, "club_modules_update", {"badges": True})
    account = demo_account(s)
    holder = access.holder_of(s, account) if account else None
    children = [m.id for m in holder.children] if holder else []
    grown = [m.id for m in s.scalars(select(Member).where(
        Member.archived_on.is_(None), Member.left_on.is_(None), Member.birth_date < f"{t.year - 20}-01-01",
        Member.joined_on < f"{t.year}-01-01").order_by(Member.id).limit(6))][-2:]
    people = [m for m in (s.get(Member, i) for i in [*children[:2], *grown]) if m is not None]
    people = [m for m in people if (rules.age_in(m.birth_date, t.year) or 0) >= rules.MIN_AGE]
    first = date(t.year, 1, 1)
    for n, (m, tries) in enumerate(zip(people, TRIES, strict=False)):
        for i, (area, which, result, points) in enumerate(tries):
            name = DISCIPLINES[area][which]
            run(ctx, "badge_result_save", {
                "member_id": m.id, "day": max(first, t - timedelta(days=70 - 9 * i)).isoformat(), "area": area,
                "discipline": name.get(lang, name["en"]), "points": points,
                "result": result if lang == "de" else result.replace(",", ".")})
        if n:
            run(ctx, "badge_swim_save", {"member_id": m.id, "day": max(first, t - timedelta(days=40)).isoformat(),
                                         "how": "25 m" if n == 1 else "200 m"})
        if n >= 2:
            for back in range(1, 5 if n == 2 else 2):
                run(ctx, "badge_award_save", {"member_id": m.id, "year": t.year - back,
                                              "level": "gold" if back == 1 and n == 2 else "silver"})
    if len(people) > 2:
        run(ctx, "badge_award_save", {"member_id": people[2].id, "year": t.year, "level": "gold"})
