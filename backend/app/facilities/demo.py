"""The halls of the demo club: the school-street hall in thirds (with the left two thirds as a part of its own),
closed in the school holidays, the pitch behind the clubhouse and the club room (the attendance plan's places, so
the groups' trainings show at once; one training linked to a third), a league match and a weekly external renter, a
coach's request to decide, some inventory with an item overdue, and keys, one held by a coach and one lost."""

from datetime import timedelta

from sqlalchemy import select

from ..commands import Context, run
from ..dates import today
from ..demo import _signature
from ..members import group_current
from ..models import MemberGroup, SportGroup
from .models import FacBooking

NAMES = {
    "de": {"hall": "Halle Schulstraße", "a": "Drittel A", "b": "Drittel B", "c": "Drittel C", "ab": "Drittel A+B",
           "pitch": "Platz hinter dem Vereinsheim", "room": "Clubraum", "address": "Schulstraße 12, Musterstadt",
           "match": "Punktspiel Knirpse gegen SV Nachbardorf", "rental": "Rückenschule der Volkshochschule",
           "renter": "Volkshochschule Musterstadt", "request": "Zusatztraining vor dem Turnier",
           "holidays": "Herbstferien (Demo)", "closure": "Hallenboden wird versiegelt",
           "balls": "Fußbälle Größe 4", "bibs": "Leibchen", "pump": "Ballpumpe", "beamer": "Beamer",
           "trampoline": "Minitrampolin", "cones": "Hütchen", "ball_cat": "Bälle", "wear": "Kleidung",
           "tech": "Technik", "gym": "Turngeräte", "shelf": "Geräteraum, Regal 2", "cupboard": "Schrank im Clubraum",
           "main": "Haupteingang Halle, Geräteraum", "club": "Vereinsheim, Clubraum", "store": "Container am Platz",
           "spare": "Ersatz Haupteingang"},
    "en": {"hall": "School Street hall", "a": "Third A", "b": "Third B", "c": "Third C", "ab": "Thirds A+B",
           "pitch": "Pitch behind the clubhouse", "room": "Club room", "address": "12 School Street, Sampleton",
           "match": "League match Little Kickers v Neighbourton", "rental": "Back school of the adult college",
           "renter": "Sampleton adult college", "request": "Extra training before the tournament",
           "holidays": "Autumn half term (demo)", "closure": "Hall floor being sealed",
           "balls": "Footballs size 4", "bibs": "Training bibs", "pump": "Ball pump", "beamer": "Projector",
           "trampoline": "Mini trampoline", "cones": "Cones", "ball_cat": "Balls", "wear": "Clothing",
           "tech": "Technology", "gym": "Gym equipment", "shelf": "Equipment room, shelf 2",
           "cupboard": "Cupboard in the club room", "main": "Hall main door, equipment room",
           "club": "Clubhouse, club room", "store": "Container at the pitch", "spare": "Spare for the main door"},
}


def seed(ctx: Context, lang: str) -> None:
    n = NAMES.get(lang, NAMES["en"])
    s = ctx.session
    t = today()
    run(ctx, "club_modules_update", {"facilities": True})
    groups = list(s.scalars(select(SportGroup).order_by(SportGroup.sort, SportGroup.id)))
    if len(groups) < 5:
        return
    football, volley, kidsgym = groups[0].id, groups[1].id, groups[2].id
    run(ctx, "facility_settings_update", {"state": "NI" if lang == "de" else "BY", "lending_days": 14,
                                          "key_deposit": 2000})
    weekdays = {str(d): [["08:00", "22:00"]] for d in range(5)} | {"5": [["09:00", "20:00"]]}
    hall = run(ctx, "facility_save", {"name": n["hall"], "kind": "hall", "owner": "municipal", "capacity": 200,
                                      "address": n["address"], "hours": weekdays, "holiday_closed": True,
                                      "public": True}).id
    a = run(ctx, "facility_save", {"name": n["a"], "kind": "part", "parent_id": hall, "sort": 1}).id
    b = run(ctx, "facility_save", {"name": n["b"], "kind": "part", "parent_id": hall, "sort": 2}).id
    c = run(ctx, "facility_save", {"name": n["c"], "kind": "part", "parent_id": hall, "sort": 3}).id
    run(ctx, "facility_save", {"name": n["ab"], "kind": "part", "parent_id": hall, "covers": [a, b], "sort": 4})
    pitch = run(ctx, "facility_save", {"name": n["pitch"], "kind": "pitch", "owner": "own", "public": True}).id
    room = run(ctx, "facility_save", {"name": n["room"], "kind": "room", "owner": "own", "capacity": 30}).id
    # the attendance plan's places name the facilities; the kids' gym trains in the first third only
    matched = run(ctx, "facility_schedules_match", {})
    if matched.linked:
        for row in run(ctx, "facility_schedules", {}).items:
            if row.group_id == kidsgym:
                run(ctx, "facility_schedule_link", {"id": row.schedule_id, "facility_id": a})
    state = "NI" if lang == "de" else "BY"
    run(ctx, "facility_closure_save", {"kind": "holiday", "state": state, "label": n["holidays"],
                                       "first_day": (t + timedelta(days=40)).isoformat(),
                                       "last_day": (t + timedelta(days=53)).isoformat()})
    run(ctx, "facility_closure_save", {"facility_id": c, "label": n["closure"],
                                       "first_day": (t + timedelta(days=20)).isoformat(),
                                       "last_day": (t + timedelta(days=21)).isoformat()})
    saturday = t + timedelta(days=(5 - t.weekday()) % 7 or 7)
    run(ctx, "facility_booking_save", {"facility_id": pitch, "title": n["match"], "kind": "match",
                                       "group_id": football, "first_day": saturday.isoformat(),
                                       "start_time": "14:00", "end_time": "16:00"})
    wednesday = t + timedelta(days=(2 - t.weekday()) % 7 or 7)
    run(ctx, "facility_booking_save", {"facility_id": c, "title": n["rental"], "kind": "rental",
                                       "renter": n["renter"], "contact": "+44 7700 900999",
                                       "first_day": wednesday.isoformat(),
                                       "last_day": (wednesday + timedelta(days=12 * 7)).isoformat(),
                                       "start_time": "18:00", "end_time": "19:30", "repeat": "weekly"})
    coach = s.scalar(select(MemberGroup.member_id).where(MemberGroup.group_id == volley, MemberGroup.role == "coach",
                                                         group_current(t.isoformat())))
    coach = coach or s.scalar(select(MemberGroup.member_id).where(MemberGroup.role == "coach",
                                                                  group_current(t.isoformat())))
    friday = t + timedelta(days=(4 - t.weekday()) % 7 or 7)
    s.add(FacBooking(facility_id=b, title=n["request"], kind="training", group_id=volley,
                     first_day=friday.isoformat(), last_day=friday.isoformat(), start_time="17:00", end_time="18:30",
                     status="requested", member_id=coach, requested_by="link:coach:demo", created_by="link:coach:demo"))
    s.flush()

    def item(**kw: object) -> int:
        return int(run(ctx, "facility_item_save", kw).id)

    balls = item(name=n["balls"], category=n["ball_cat"], stock=True, quantity=20, facility_id=pitch,
                 location=n["store"], value=2500, purchase_date=(t - timedelta(days=400)).isoformat())
    item(name=n["bibs"], category=n["wear"], stock=True, quantity=30, facility_id=hall, location=n["shelf"],
         value=400)
    item(name=n["cones"], category=n["gym"], stock=True, quantity=40, facility_id=pitch, location=n["store"])
    pump = item(name=n["pump"], category=n["ball_cat"], number="INV-0003", facility_id=pitch, location=n["store"],
                value=1999, condition="worn")
    beamer = item(name=n["beamer"], category=n["tech"], number="INV-0001", facility_id=room, location=n["cupboard"],
                  value=54900, purchase_date=(t - timedelta(days=900)).isoformat())
    item(name=n["trampoline"], category=n["gym"], number="INV-0002", facility_id=hall, location=n["shelf"],
         value=18900, purchase_date=(t - timedelta(days=1500)).isoformat(), condition="damaged")
    run(ctx, "facility_lend", {"item_id": balls, "quantity": 8, "group_id": football,
                               "lent_on": (t - timedelta(days=3)).isoformat()})
    if coach:
        run(ctx, "facility_lend", {"item_id": beamer, "member_id": coach,
                                   "lent_on": (t - timedelta(days=20)).isoformat(),
                                   "due_on": (t - timedelta(days=6)).isoformat()})
        run(ctx, "facility_lend", {"item_id": pump, "member_id": coach,
                                   "lent_on": (t - timedelta(days=2)).isoformat()})

    def key(number: str, doors: str, facility: int | None, **kw: object) -> int:
        return int(run(ctx, "facility_key_save", {"number": number, "doors": doors, "facility_id": facility,
                                                  **kw}).id)

    k1 = key("K-01", n["main"], hall, deposit=2000)
    key("K-02", n["club"], room, deposit=2000)
    key("K-03", n["spare"], hall)
    k4 = key("K-04", n["club"], room)
    if coach:
        run(ctx, "facility_key_issue", {"id": k1, "member_id": coach, "signature": _signature(3), "deposit_paid": True,
                                        "issued_on": (t - timedelta(days=200)).isoformat()})
        issued = run(ctx, "facility_key_issue", {"id": k4, "member_id": coach, "signature": _signature(5),
                                                 "issued_on": (t - timedelta(days=100)).isoformat()})
        run(ctx, "facility_key_lost", {"id": issued.issue_id, "lost_on": (t - timedelta(days=10)).isoformat()})
