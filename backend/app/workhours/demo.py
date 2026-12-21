"""The work hours' part of the demo club: the rules (10 hours per adult, families together), a summer festival ahead
with its shift list (some places taken, one shift full with a waiting list), a working day that has been with
confirmed shifts, and a few hours booked by hand and one reported by a member."""

from datetime import timedelta

from sqlalchemy import select

from ..commands import Context, run
from ..dates import today
from ..members import member_current
from ..models import Member

NAMES = {
    "de": {"fest": "Sommerfest", "place": "Vereinsheim und Platz", "setup": "Aufbau", "grill": "Grill",
           "cake": "Kuchenstand", "bar": "Getränke", "clean": "Abbau", "work": "Arbeitseinsatz am Platz",
           "hedge": "Hecke schneiden", "paint": "Zaun streichen", "laundry": "Trikots gewaschen",
           "kiosk": "Kiosk beim Heimspiel", "note": "Bitte festes Schuhwerk mitbringen."},
    "en": {"fest": "Summer festival", "place": "Clubhouse and pitch", "setup": "Setting up", "grill": "Barbecue",
           "cake": "Cake stall", "bar": "Drinks", "clean": "Clearing up", "work": "Working day at the pitch",
           "hedge": "Cutting the hedge", "paint": "Painting the fence", "laundry": "Washed the shirts",
           "kiosk": "Kiosk at the home match", "note": "Please bring sturdy shoes."},
}


def seed(ctx: Context, lang: str) -> None:
    n = NAMES.get(lang, NAMES["en"])
    t = today()
    s = ctx.session
    run(ctx, "club_modules_update", {"workhours": True})
    run(ctx, "workhours_settings_update", {"minutes": 600, "age_from": 18, "age_to": 70, "rate": 1500,
                                           "family": True, "family_cap": 1200})
    adults = [m.id for m in s.scalars(select(Member).where(Member.archived_on.is_(None),
                                                         member_current(t.isoformat()),
                                                         Member.birth_date <= (t - timedelta(days=18 * 366))
                                                         .isoformat()).order_by(Member.id))]
    if len(adults) < 6:
        return
    fest_day = (t + timedelta(days=40)).isoformat()
    fest = run(ctx, "workhours_task_create", {
        "name": n["fest"], "day": fest_day, "place": n["place"], "lead_member_id": adults[0], "slots": [
            {"label": n["setup"], "start_time": "09:00", "end_time": "12:00", "needed": 4},
            {"label": n["grill"], "start_time": "12:00", "end_time": "15:00", "needed": 2},
            {"label": n["cake"], "start_time": "14:00", "end_time": "17:00", "needed": 2},
            {"label": n["bar"], "start_time": "15:00", "end_time": "18:30", "needed": 3},
            {"label": n["clean"], "start_time": "18:30", "end_time": "20:30", "needed": 4}]})
    slots = fest.slots
    for slot, people in ((slots[0], adults[1:3]), (slots[1], adults[2:5]), (slots[3], adults[5:6])):
        for mid in people:
            run(ctx, "workhours_signup_add", {"id": slot.id, "member_id": mid})
    work_day = (t - timedelta(days=21)).isoformat()
    if work_day[:4] == str(t.year):
        work = run(ctx, "workhours_task_create", {
            "name": n["work"], "day": work_day, "lead_member_id": adults[0], "note": n["note"], "open": False,
            "slots": [{"label": n["hedge"], "start_time": "09:00", "end_time": "13:00", "needed": 3},
                      {"label": n["paint"], "start_time": "10:00", "end_time": "14:00", "needed": 2}]})
        hedge, paint = work.slots
        for mid in adults[1:4]:
            run(ctx, "workhours_signup_add", {"id": hedge.id, "member_id": mid})
        for mid in adults[3:5]:
            run(ctx, "workhours_signup_add", {"id": paint.id, "member_id": mid})
        signed = run(ctx, "workhours_task", {"id": work.id}).slots
        run(ctx, "workhours_slot_confirm", {"id": hedge.id, "outcomes": {
            x.id: ("absent" if i == 2 else "done") for i, x in enumerate(signed[0].signups)}})
        run(ctx, "workhours_slot_confirm", {"id": paint.id, "outcomes": {x.id: "done" for x in signed[1].signups}})
    day = max(t - timedelta(days=50), t.replace(month=1, day=1)).isoformat()
    run(ctx, "workhours_booking_create", {"member_id": adults[4], "day": day, "minutes": 180, "note": n["kiosk"]})
    run(ctx, "workhours_booking_create", {"member_id": adults[6 % len(adults)], "day": day, "minutes": 120,
                                          "note": n["kiosk"]})
    from .core import book

    book(s, adults[5], t.isoformat(), 90, "demo", note=n["laundry"], state="proposed")
