"""The attendance part of the demo club: a weekly plan for every group (the times their descriptions name), a break,
about a month of attendance, the coach-contact consent topic and a coach's link."""

from datetime import timedelta

from sqlalchemy import select

from ..commands import Context, run
from ..dates import today
from ..models import SportGroup
from . import plan
from .models import AttSchedule

# by the groups' order in the demo club: football, volleyball, kids' gym, fit over 50, chess
TIMES = [(5, "10:00", "11:00"), (1, "19:00", "21:00"), (0, "16:00", "17:00"), (3, "10:00", "11:00"),
         (4, "18:00", "20:00")]
PLACES = {"de": ["Platz hinter dem Vereinsheim", "Halle Schulstraße", "Halle Schulstraße", "Halle Schulstraße",
                 "Clubraum"],
          "en": ["Pitch behind the clubhouse", "School Street hall", "School Street hall", "School Street hall",
                 "Club room"]}


def seed(ctx: Context, lang: str) -> None:
    s = ctx.session
    t = today()
    run(ctx, "club_modules_update", {"attendance": True})
    groups = list(s.scalars(select(SportGroup).order_by(SportGroup.sort, SportGroup.id)))
    for g, (weekday, start, end), place in zip(groups, TIMES, PLACES.get(lang, PLACES["en"]), strict=False):
        run(ctx, "attendance_schedule_save", {"group_id": g.id, "weekday": weekday, "start_time": start,
                                              "end_time": end, "place": place,
                                              "valid_from": (t - timedelta(days=120)).isoformat()})
    run(ctx, "attendance_break_save", {"first_day": (t - timedelta(days=80)).isoformat(),
                                       "last_day": (t - timedelta(days=70)).isoformat(),
                                       "label": "Ferien" if lang == "de" else "Holidays"})
    # about a month of attendance: everybody of the day's list, a few excused or absent
    n = 0
    first = t - timedelta(days=31)
    for g in groups:
        for rule in s.scalars(select(AttSchedule).where(AttSchedule.group_id == g.id)):
            for day in plan.days(plan.Rule(rule.id, rule.weekday, first, None), first, t):
                ref = {"group_id": g.id, "schedule_id": rule.id, "day": day.isoformat()}
                detail = run(ctx, "attendance_session", ref)
                entries = []
                for person in detail.people:
                    n += 1
                    status = "present" if person.role != "participant" or n % 7 not in (0, 3) else \
                        ("excused" if n % 7 == 0 else "absent")
                    entries.append({"member_id": person.member_id, "status": status})
                if entries:
                    run(ctx, "attendance_session_save", {**ref, "entries": entries})
    run(ctx, "attendance_topic_update", {"contact_topic": "coach_contact"})
    # a coach's link, so the list is not empty (the demo makes no new public links: demoguard.REFUSED)
    rows = run(ctx, "coach_links", {}).items
    if rows and not any(r.link for r in rows):
        run(ctx, "coach_link_create", {"member_id": next(r.member_id for r in rows if r.candidate)})
