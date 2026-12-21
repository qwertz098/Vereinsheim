"""The competitions part of the demo club: a few disciplines, competitions of the last months with results (two town
runs, so the second shows personal bests), a kids' gymnastics festival with medals, a football tournament with a team,
a chess tournament and one coming up with registrations."""

from datetime import timedelta

from sqlalchemy import select

from ..commands import Context, run
from ..dates import today
from ..members import group_current
from ..models import MemberGroup, SportGroup
from .core import eligible

NAMES = {
    "de": {"sprint": "60 m Lauf", "run": "5 km Lauf", "gym": "Gerätturnen Vierkampf", "chess": "Schnellschach",
           "match": "Fußballturnier", "town": "Stadtlauf Musterstadt", "town2": "Herbstlauf Musterstadt",
           "fest": "Kinderturnfest des Turngaus", "cup": "Knirpse-Cup", "blitz": "Vereinsmeisterschaft Schnellschach",
           "district": "Bezirksmeisterschaft Turnen", "team": "Vereinsheimer Knirpse", "hall": "Sporthalle Nord",
           "park": "Stadtpark", "club": "Clubraum"},
    "en": {"sprint": "60 m sprint", "run": "5 km run", "gym": "Gymnastics all-round", "chess": "Rapid chess",
           "match": "Football tournament", "town": "Sampleton town run", "town2": "Sampleton autumn run",
           "fest": "District kids' gymnastics festival", "cup": "Little Kickers Cup",
           "blitz": "Club rapid chess championship", "district": "District gymnastics championship",
           "team": "Sporting Chance Kickers", "hall": "North sports hall", "park": "Town park", "club": "Club room"},
}


def _people(ctx: Context, group_id: int, since_days: int = 0) -> list[int]:
    """The group's participants today who were members `since_days` ago already (so they may start then)."""
    day = today().isoformat()
    ids = list(ctx.session.scalars(select(MemberGroup.member_id).where(
        MemberGroup.group_id == group_id, MemberGroup.role == "participant", group_current(day))
        .order_by(MemberGroup.id)))
    ok = eligible(ctx.session, (today() - timedelta(days=since_days)).isoformat(), ids)
    return [i for i in ids if i in ok]


def seed(ctx: Context, lang: str) -> None:
    n = NAMES.get(lang, NAMES["en"])
    t = today()
    run(ctx, "club_modules_update", {"competitions": True})
    groups = list(ctx.session.scalars(select(SportGroup).order_by(SportGroup.sort, SportGroup.id)))
    if len(groups) < 5:
        return
    football, volley, kidsgym, fit, chess = (g.id for g in groups[:5])

    def discipline(name: str, measure: str, **kw: object) -> int:
        return int(run(ctx, "competition_discipline_save", {"name": name, "measure": measure, **kw}).id)

    sprint = discipline(n["sprint"], "time", decimals=2)
    five = discipline(n["run"], "time", decimals=0)
    gym = discipline(n["gym"], "points", unit="P", decimals=2)
    rapid = discipline(n["chess"], "points", unit="P", decimals=1)
    match = discipline(n["match"], "place", team=True)

    def event(name: str, days: int, group: int, kind: str, level: str, place: str) -> int:
        day = (t + timedelta(days=days)).isoformat()
        return int(run(ctx, "competition_save", {"name": name, "start_date": day, "group_id": group, "kind": kind,
                                                 "level": level, "place": place}).id)

    def entry(event_id: int, member_id: int, discipline_id: int, **kw: object) -> None:
        run(ctx, "competition_entry_save", {"event_id": event_id, "member_id": member_id,
                                            "discipline_id": discipline_id, **kw})

    runners = [*_people(ctx, fit, 200), *_people(ctx, volley, 200)][:3]
    first = event(n["town"], -200, fit, "race", "club", n["park"])
    second = event(n["town2"], -30, fit, "race", "district", n["park"])
    times = [("27:40", "26:55"), ("31:12", "31:30"), ("29:05", "28:10")]
    for mid, (before, after) in zip(runners, times, strict=False):
        entry(first, mid, five, state="started", result=before, fee=800)
        entry(second, mid, five, state="started", result=after, fee=1000)

    kids = _people(ctx, kidsgym, 60)[:4]
    fest = event(n["fest"], -60, kidsgym, "championship", "district", n["hall"])
    for i, mid in enumerate(kids):
        entry(fest, mid, gym, state="started", place=i + 1 if i < 3 else 5, result=f"{38.5 - i * 1.25:.2f}",
              fee=500)
        if i < 2:
            entry(fest, mid, sprint, state="started", result=f"{10.8 + i * 0.4:.2f}", place=i + 2)
    district = event(n["district"], 20, kidsgym, "championship", "district", n["hall"])
    for mid in kids[:2]:
        entry(district, mid, gym, state="registered", fee=600)

    kickers = _people(ctx, football, 45)
    cup = event(n["cup"], -45, football, "tournament", "club", n["park"])
    team = run(ctx, "competition_team_save", {"event_id": cup, "name": n["team"], "group_id": football,
                                              "member_ids": kickers[:6]})
    run(ctx, "competition_entry_save", {"event_id": cup, "team_id": team.teams[0].id, "discipline_id": match,
                                        "state": "started", "place": 2})

    players = _people(ctx, chess, 20)[:3]
    blitz = event(n["blitz"], -20, chess, "tournament", "club", n["club"])
    for i, mid in enumerate(players):
        entry(blitz, mid, rapid, state="started", place=i + 1, result=f"{5.5 - i:.1f}")
    run(ctx, "competition_topic_from_template", {})
