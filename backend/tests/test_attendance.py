"""Attendance lists: the plan's rules, sessions and who is on them by the day's memberships, entering and correcting,
the coach's link (window back, PIN, roles), address book by consent, messages to the own groups, statistics, the
export, deleting members and groups, rights and the module switch."""

from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app import db, outbox, worker
from app.attendance import plan
from app.attendance.models import AttEntry, AttSession
from app.coachlinks import PIN_THROTTLE
from app.dates import today
from app.models import Message, PersonalLink

from .conftest import make_client

PUBLIC = {"X-Vereinsheim-Site": "public"}
PW = "long enough pass"


def ok(r, status=200):
    assert r.status_code == status, r.text
    return r.json()


@pytest.fixture(autouse=True)
def no_mail(monkeypatch):
    class FakeSmtp:
        def __init__(self, cfg, password):
            pass

        def send_message(self, msg):
            pass

        def quit(self):
            pass

    monkeypatch.setattr(outbox, "smtp_connect", FakeSmtp)
    monkeypatch.setattr(worker, "THROTTLE_SCALE", 0.0)
    PIN_THROTTLE.clear()
    yield
    assert worker.wait(10)


def member(admin, first, last="Muster", **kw):
    return ok(admin.post("/api/v1/members", json={"first_name": first, "last_name": last,
                                                  "joined_on": "2020-01-01", **kw}))["id"]


def iso(d: date) -> str:
    return d.isoformat()


class Club:
    def __init__(self, admin):
        self.admin = admin
        self.u12 = ok(admin.post("/api/v1/groups", json={"name": "U12"}))["id"]
        self.chess = ok(admin.post("/api/v1/groups", json={"name": "Chess"}))["id"]
        self.coach = member(admin, "Carla", "Coach", phone="0170 1234567", email="carla@example.org",
                            groups=[{"group_id": self.u12, "role": "coach", "since": "2020-01-01"}])
        self.kid = member(admin, "Kim", "Kid", groups=[{"group_id": self.u12, "role": "participant",
                                                       "since": "2020-01-01"}],
                          contacts=[{"kind": "guardian", "name": "Paula Parent", "phone": "0171 7654321",
                                     "email": "paula@example.org"}])
        self.adult = member(admin, "Ada", "Adult", phone="0172 1112223", email="ada@example.org",
                            groups=[{"group_id": self.u12, "role": "participant", "since": "2020-01-01"}])
        self.other = member(admin, "Otto", "Other", groups=[{"group_id": self.chess, "role": "participant",
                                                            "since": "2020-01-01"}])
        t = today()
        for wd in range(7):  # every weekday, so every day has a session
            ok(admin.post("/api/v1/attendance/schedules", json={
                "group_id": self.u12, "weekday": wd, "start_time": "17:00", "end_time": "18:30",
                "place": "Hall", "valid_from": iso(t - timedelta(days=60))}))
        self.schedule = {s["weekday"]: s["id"] for s in ok(admin.get(
            "/api/v1/attendance/schedules", params={"group_id": self.u12}))["items"]}

    def ref(self, d: date) -> dict:
        return {"group_id": self.u12, "schedule_id": self.schedule[d.weekday()], "day": iso(d)}

    def link(self, member_id=None, **kw) -> str:
        made = ok(self.admin.post("/api/v1/coaches", json={"member_id": member_id or self.coach, **kw}))
        assert made["path"].startswith("/coach#")
        return made["path"].split("#", 1)[1]


@pytest.fixture
def club(admin):
    return Club(admin)


def caller(token, pin=""):
    c = make_client()

    def call(path, **body):
        payload = {"token": token, **body}
        if pin:
            payload["pin"] = pin
        return c.post(f"/api/v1/public/coach/{path}", json=payload, headers=PUBLIC)
    return call


def db_entry(member_id):
    with db.session() as s:
        row = s.scalar(select(AttEntry).where(AttEntry.member_id == member_id))
        s.expunge_all()
        return row


# --- pure rules ------------------------------------------------------------------------------------------------------

def test_plan_days_breaks_and_lengths():
    rule = plan.Rule(1, 6, date(2026, 3, 1), date(2026, 4, 5))  # Sundays
    days = list(plan.days(rule, date(2026, 3, 20), date(2026, 12, 31)))
    assert days == [date(2026, 3, 22), date(2026, 3, 29), date(2026, 4, 5)]  # 29 March: summer time begins
    # wall-clock times: the session on the day the clocks change lasts as its clock says
    assert plan.minutes("01:30", "03:00") == 90
    assert plan.minutes("22:00", "00:30") == 150  # past midnight
    assert plan.paused(date(2026, 3, 29), 5, [plan.Pause(None, date(2026, 3, 28), date(2026, 3, 30))])
    assert not plan.paused(date(2026, 3, 29), 5, [plan.Pause(6, date(2026, 3, 28), date(2026, 3, 30))])
    assert plan.month_bounds("2026-02") == (date(2026, 2, 1), date(2026, 2, 28))
    assert plan.month_bounds("2028-02") == (date(2028, 2, 1), date(2028, 2, 29))
    t = date(2026, 3, 30)
    assert plan.editable(t, t, 3) and plan.editable(t - timedelta(days=3), t, 3)
    assert not plan.editable(t - timedelta(days=4), t, 3) and not plan.editable(t + timedelta(days=1), t, 3)


def test_summer_time_keeps_the_clock(admin):
    g = ok(admin.post("/api/v1/groups", json={"name": "Sunday"}))["id"]
    ok(admin.post("/api/v1/attendance/schedules", json={"group_id": g, "weekday": 6, "start_time": "10:00",
                                                        "end_time": "11:30", "valid_from": "2026-03-01"}))
    items = ok(admin.get("/api/v1/attendance/sessions", params={"group_id": g, "month": "2026-03"}))["items"]
    assert [(x["day"], x["start_time"], x["end_time"]) for x in items][-2:] == [
        ("2026-03-22", "10:00", "11:30"), ("2026-03-29", "10:00", "11:30")]
    autumn = ok(admin.get("/api/v1/attendance/sessions", params={"group_id": g, "month": "2026-10"}))["items"]
    assert ("2026-10-25", "10:00") in [(x["day"], x["start_time"]) for x in autumn]
    bad = admin.post("/api/v1/attendance/schedules", json={"group_id": g, "weekday": 6, "start_time": "25:00",
                                                           "end_time": "11:30"})
    assert bad.status_code == 422


# --- plan, breaks and lists ------------------------------------------------------------------------------------------

def test_breaks_cancel_planned_sessions(club):
    a = club.admin
    t = today()
    yesterday = t - timedelta(days=1)
    ok(a.post("/api/v1/attendance/breaks", json={"first_day": iso(t), "last_day": iso(t), "label": "Holiday"}))
    ok(a.post("/api/v1/attendance/breaks", json={"group_id": club.chess, "first_day": iso(yesterday),
                                                 "last_day": iso(yesterday)}))
    items = {x["day"]: x for x in ok(a.get("/api/v1/attendance/sessions",
                                           params={"group_id": club.u12, "month": t.strftime("%Y-%m")}))["items"]}
    assert items[iso(t)]["cancelled"] and items[iso(t)]["break_label"] == "Holiday"
    detail = ok(a.get("/api/v1/attendance/session", params=club.ref(yesterday)))
    assert not detail["session"]["cancelled"]  # the chess group's break is not the U12's
    r = a.post("/api/v1/attendance/session", json={**club.ref(t), "entries": [{"member_id": club.kid,
                                                                                "status": "present"}]})
    assert r.status_code == 409 and r.json()["code"] == "att_cancelled"
    # ... unless the board holds it anyway
    held = ok(a.post("/api/v1/attendance/session", json={**club.ref(t), "cancelled": False, "entries": [
        {"member_id": club.kid, "status": "present"}]}))
    assert not held["session"]["cancelled"] and held["session"]["present"] == 1
    r = a.post("/api/v1/attendance/breaks", json={"first_day": iso(t), "last_day": iso(yesterday)})
    assert r.status_code == 400 and r.json()["code"] == "att_bad_dates"


def test_list_follows_group_membership_of_the_day(club):
    a = club.admin
    t = today()
    joined = t - timedelta(days=2)
    newbie = member(a, "Nina", "New", groups=[{"group_id": club.u12, "role": "participant", "since": iso(joined)}])
    leaver = member(a, "Leo", "Left", groups=[{"group_id": club.u12, "role": "participant", "since": "2020-01-01",
                                               "until": iso(joined - timedelta(days=1))}])
    left_club = member(a, "Lia", "Gone", groups=[{"group_id": club.u12, "role": "participant",
                                                  "since": "2020-01-01"}])
    ok(a.patch(f"/api/v1/members/{left_club}", json={"left_on": iso(t - timedelta(days=1))}))

    def names(d):
        detail = ok(a.get("/api/v1/attendance/session", params=club.ref(d)))
        return {p["member_id"]: p["role"] for p in detail["people"]}

    before = names(joined - timedelta(days=1))
    assert leaver in before and newbie not in before and left_club in before
    on = names(joined)  # the first day in the group counts, the day after leaving does not
    assert newbie in on and leaver not in on
    assert left_club not in names(t)
    assert list(names(t))[0] == club.coach and names(t)[club.coach] == "coach"
    # whoever was entered stays on that day's list after leaving the group
    ok(a.post("/api/v1/attendance/session", json={**club.ref(joined - timedelta(days=1)),
                                                  "entries": [{"member_id": leaver, "status": "present"}]}))
    r = a.post("/api/v1/attendance/session", json={**club.ref(t), "entries": [{"member_id": leaver,
                                                                                "status": "present"}]})
    assert r.status_code == 400 and r.json()["code"] == "att_not_in_group"
    future = a.post("/api/v1/attendance/session", json={**club.ref(t + timedelta(days=1)),
                                                         "entries": [{"member_id": club.kid, "status": "present"}]})
    assert future.status_code == 400 and future.json()["code"] == "att_future"


def test_board_corrects_any_day_and_month_table(club):
    a = club.admin
    t = today()
    old = t - timedelta(days=40)
    ok(a.post("/api/v1/attendance/session", json={**club.ref(old), "entries": [
        {"member_id": club.kid, "status": "present"}, {"member_id": club.coach, "status": "present"},
        {"member_id": club.adult, "status": "excused"}]}))
    rec_id = ok(a.get("/api/v1/attendance/session", params=club.ref(old)))["session"]["session_id"]
    changed = ok(a.post("/api/v1/attendance/session", json={
        "group_id": club.u12, "day": iso(old), "session_id": rec_id, "start_time": "16:00", "note": "Rain",
        "entries": [{"member_id": club.adult, "status": "absent"}, {"member_id": club.kid, "status": None}]}))
    assert {p["member_id"]: p["status"] for p in changed["people"]} == {
        club.coach: "present", club.kid: None, club.adult: "absent"}
    assert changed["session"]["start_time"] == "16:00" and changed["session"]["note"] == "Rain"
    table = ok(a.get("/api/v1/attendance/month", params={"group_id": club.u12, "month": old.strftime("%Y-%m")}))
    col = [x["day"] for x in table["sessions"]].index(iso(old))
    rows = {r["member_id"]: r for r in table["rows"]}
    assert rows[club.adult]["cells"][col] == "absent" and rows[club.adult]["absent"] == 1
    assert table["rows"][0]["member_id"] == club.coach
    # an ad-hoc session (a match) and deleting it
    extra = ok(a.post("/api/v1/attendance/session", json={"group_id": club.u12, "day": iso(t),
                                                          "start_time": "09:00", "end_time": "12:00",
                                                          "place": "Away"}))
    assert extra["session"]["schedule_id"] is None
    ok(a.delete(f"/api/v1/attendance/session/{extra['session']['session_id']}"))
    r = a.post("/api/v1/attendance/session", json={"group_id": club.u12, "day": iso(t)})
    assert r.json()["code"] == "att_times_required"
    # a session of another day or group is not found under this one
    assert a.get("/api/v1/attendance/session", params={"group_id": club.chess, "day": iso(old),
                                                       "session_id": rec_id}).status_code == 404


def test_export_is_defused(club):
    a = club.admin
    t = today()
    evil = member(a, "=HYPERLINK(1)", groups=[{"group_id": club.u12, "role": "participant", "since": "2020-01-01"}])
    ok(a.post("/api/v1/attendance/session", json={**club.ref(t), "entries": [{"member_id": evil,
                                                                               "status": "present"}]}))
    r = a.get("/api/v1/attendance/export", params={"group_id": club.u12, "month": t.strftime("%Y-%m"),
                                                   "format": "csv"})
    assert r.status_code == 200
    text = r.content.decode("utf-8-sig")
    assert "'=HYPERLINK(1) Muster" in text
    x = a.get("/api/v1/attendance/export", params={"group_id": club.u12, "month": t.strftime("%Y-%m")})
    assert x.status_code == 200 and x.content[:2] == b"PK"


# --- the coach's link ------------------------------------------------------------------------------------------------

def test_coach_link_window_and_own_groups(club):
    a = club.admin
    t = today()
    call = caller(club.link())
    start = ok(call("start"))
    assert start["attendance"] and [g["id"] for g in start["groups"]] == [club.u12] and start["back_days"] == 3
    assert not start["website"] and start["first_name"] == "Carla"
    sessions = ok(call("sessions"))["items"]
    days = {x["day"] for x in sessions}
    assert iso(t) in days and iso(t - timedelta(days=3)) in days and iso(t - timedelta(days=4)) not in days
    assert all(x["editable"] == (x["day"] <= iso(t)) for x in sessions)
    detail = ok(call("session", **club.ref(t)))
    assert {p["name"] for p in detail["people"]} == {"Carla Coach", "Kim Kid", "Ada Adult"}
    assert set(detail["people"][0]) == {"member_id", "name", "role", "status", "in_group",
                                        "resting", "told"}  # names only
    saved = ok(call("session/save", **club.ref(t), entries=[{"member_id": club.kid, "status": "present"},
                                                            {"member_id": club.coach, "status": "present"}]))
    assert saved["session"]["present"] == 2
    assert db_entry(club.kid).recorded_by.startswith("link:coach:")
    old = call("session/save", **club.ref(t - timedelta(days=4)), entries=[])
    assert old.status_code == 403 and old.json()["code"] == "att_too_old"
    assert call("session", **club.ref(t - timedelta(days=4))).status_code == 403
    ahead = call("session/save", **club.ref(t + timedelta(days=1)), entries=[{"member_id": club.kid,
                                                                             "status": "present"}])
    assert ahead.status_code == 400 and ahead.json()["code"] == "att_future"
    assert call("session", group_id=club.chess, day=iso(t)).json()["code"] == "att_not_own_group"
    r = call("session/save", **club.ref(t), entries=[{"member_id": club.other, "status": "present"}])
    assert r.json()["code"] == "att_not_in_group"
    # the coach cancels today's session; its entries stay (holding it again brings them back)
    cancelled = ok(call("session/save", **club.ref(t), cancelled=True))
    assert cancelled["session"]["cancelled"] and cancelled["session"]["recorded"] == 2
    assert ok(call("session/save", **club.ref(t), cancelled=False))["session"]["present"] == 2
    # the setting widens the window; the coach may not add sessions when the club says so
    ok(a.patch("/api/v1/attendance/settings", json={"back_days": 5, "coach_sessions": False}))
    ok(call("session/save", **club.ref(t - timedelta(days=4)), entries=[]))
    r = call("session/save", group_id=club.u12, day=iso(t), start_time="09:00", end_time="10:00",
             client_key="phone-key-0001")
    assert r.status_code == 403 and r.json()["code"] == "att_no_own_sessions"
    # the coach changes no times of a planned session
    ok(call("session/save", **club.ref(t), start_time="05:00"))
    assert ok(call("session", **club.ref(t)))["session"]["start_time"] == "17:00"


def test_offline_queue_sends_twice_without_doubles(club):
    t = today()
    call = caller(club.link())
    body = {**club.ref(t), "entries": [{"member_id": club.kid, "status": "present"}]}
    first = ok(call("session/save", **body))
    again = ok(call("session/save", **body))
    assert first["session"]["session_id"] == again["session"]["session_id"]
    extra = {"group_id": club.u12, "day": iso(t), "client_key": "phone-abc-123", "start_time": "09:00",
             "end_time": "10:00", "entries": [{"member_id": club.kid, "status": "excused"}]}
    one = ok(call("session/save", **extra))
    two = ok(call("session/save", **extra))
    assert one["session"]["session_id"] == two["session"]["session_id"]
    with db.session() as s:
        assert len(list(s.scalars(select(AttSession)))) == 2
        assert len(list(s.scalars(select(AttEntry)))) == 2
    r = call("session/save", **{**extra, "day": iso(t - timedelta(days=1))})
    assert r.status_code == 409 and r.json()["code"] == "att_key_reused"


def test_link_ends_with_the_role_and_is_blocked_and_renewed(club):
    a = club.admin
    t = today()
    call = caller(club.link())
    ok(call("start"))
    row = next(r for r in ok(a.get("/api/v1/coaches"))["items"] if r["member_id"] == club.coach)
    assert row["link"]["state"] == "active" and [g["id"] for g in row["groups"]] == [club.u12] and row["candidate"]
    group_row = next(g for g in ok(a.get(f"/api/v1/members/{club.coach}"))["groups"] if g["group_id"] == club.u12)
    # the coach role ended yesterday: the link stops (the row stays as history)
    ok(a.patch(f"/api/v1/members/{club.coach}", json={"groups": [{
        "id": group_row["id"], "group_id": club.u12, "role": "coach", "since": "2020-01-01",
        "until": iso(t - timedelta(days=1))}]}))
    assert call("start").status_code == 404
    r = a.post("/api/v1/coaches", json={"member_id": club.coach})
    assert r.status_code == 400 and r.json()["code"] == "coach_not_candidate"
    # and comes back with a role (a helper now)
    ok(a.patch(f"/api/v1/members/{club.coach}", json={"groups": [
        {"group_id": club.u12, "role": "helper", "since": iso(t)}]}))
    assert ok(call("start"))["groups"][0]["role"] == "helper"
    # leaving the club
    ok(a.patch(f"/api/v1/members/{club.coach}", json={"left_on": iso(t - timedelta(days=1))}))
    assert call("start").status_code == 404
    ok(a.patch(f"/api/v1/members/{club.coach}", json={"left_on": None}))
    # blocked by the board, then renewed: only the newest link works
    ok(a.delete(f"/api/v1/coaches/links/{row['link']['id']}"))
    assert call("start").status_code == 404
    assert next(r for r in ok(a.get("/api/v1/coaches"))["items"]
                if r["member_id"] == club.coach)["link"]["state"] == "blocked"
    new = caller(club.link())
    ok(new("start"))
    second = caller(club.link())
    assert new("start").status_code == 404 and second("start").status_code == 200
    assert caller("x" * 43)("start").status_code == 404
    with db.session() as s:  # only hashes are stored
        assert all(len(x.token_hash) == 64 for x in s.scalars(select(PersonalLink)))


def test_pin_and_its_throttle(club):
    a = club.admin
    token = club.link(pin="4711")
    r = caller(token)("start")
    assert r.status_code == 401 and r.json()["code"] == "coach_pin_required"
    wrong = caller(token, "0000")
    for _ in range(5):
        r = wrong("start")
        assert r.status_code == 401 and r.json()["code"] == "coach_pin_wrong"
    assert caller(token, "4711")("start").status_code == 429  # even the right PIN waits now
    link = next(r for r in ok(a.get("/api/v1/coaches"))["items"] if r["member_id"] == club.coach)["link"]
    assert link["pin"]
    ok(a.put(f"/api/v1/coaches/links/{link['id']}/pin", json={"pin": None}))  # the board helps: no PIN now
    ok(caller(token)("start"))
    assert a.put(f"/api/v1/coaches/links/{link['id']}/pin", json={"pin": "12"}).status_code == 422
    ok(a.put(f"/api/v1/coaches/links/{link['id']}/pin", json={"pin": "123456"}))
    ok(caller(token, "123456")("start"))
    with db.session() as s:
        stored = s.get(PersonalLink, link["id"]).pin_hash
        assert "123456" not in stored and "$" in stored


# --- address book ----------------------------------------------------------------------------------------------------

def test_address_book_follows_consent(club):
    a = club.admin
    call = caller(club.link())
    book = ok(call("book"))
    assert not book["topic_set"]
    people = {p["member_id"]: p for p in book["groups"][0]["people"]}
    assert all(not p["phone"] and not p["email"] and not p["contacts"] for p in people.values())
    assert call("vcard").json()["code"] == "att_no_contacts"
    settings = ok(a.post("/api/v1/attendance/settings/topic/from-template", json={}))
    assert settings["contact_topic"] == "coach_contact" and settings["contact_ok"]
    text_id = next(t["id"] for t in ok(a.get("/api/v1/consents/texts"))["items"] if t["topic"] == "coach_contact")
    ok(a.post(f"/api/v1/members/{club.kid}/consents", json={"answers": {str(text_id): True}}))
    ok(a.post(f"/api/v1/members/{club.adult}/consents", json={"answers": {str(text_id): False}}))
    people = {p["member_id"]: p for p in ok(call("book"))["groups"][0]["people"]}
    assert people[club.kid]["shared"] and people[club.kid]["contacts"][0]["phone"] == "0171 7654321"
    assert not people[club.adult]["shared"] and people[club.adult]["phone"] == ""
    assert people[club.coach]["phone"] == ""  # the coach did not agree either
    card = call("vcard")
    assert card.status_code == 200 and card.headers["content-type"].startswith("text/vcard")
    text = card.content.decode()
    assert "FN:Paula Parent" in text and "0171 7654321" in text and "Ada" not in text
    assert "Guardian of Kim Kid" in text
    assert call("vcard", group_id=club.chess).status_code == 403
    # a topic no longer asked closes the book again
    ok(a.patch("/api/v1/attendance/settings/topic", json={"contact_topic": None}))
    assert all(not p["phone"] for p in ok(call("book"))["groups"][0]["people"])
    r = a.patch("/api/v1/attendance/settings/topic", json={"contact_topic": "nothing"})
    assert r.status_code == 400 and r.json()["code"] == "att_unknown_topic"


def test_vcard_escapes():
    from app.attendance.coach import vcard

    card = vcard("A;B", "B,", "A\nX", "", "a@b.c", "", "")
    assert "FN:A\\;B" in card and "N:B\\,;A\\nX;;;" in card and "TEL" not in card


# --- messages --------------------------------------------------------------------------------------------------------

def test_coach_messages_reach_own_groups_by_consent(club, monkeypatch):
    a = club.admin
    ok(a.patch("/api/v1/messages/settings", json={"smtp_host": "mail.example.org",
                                                  "sender_address": "info@example.org"}))
    ok(a.patch(f"/api/v1/members/{club.adult}", json={"info_opt_out": True, "whatsapp_on": "2024-01-01"}))
    call = caller(club.link())
    body = {"group_ids": [club.u12], "subject": "No training", "body": "Hall closed today.", "route": "email"}
    look = ok(call("message/text", text="**Hall** closed <b>today</b>"))["html"]
    assert "<strong>Hall</strong>" in look and "<b>" not in look
    preview = ok(call("message/preview", **body, kind="info"))
    names = {p["name"]: p for p in preview["people"]}
    assert "Otto Other" not in names and "info_opt_out" in names["Ada Adult"]["missing"]
    assert "Paula Parent" in names  # the guardian receives club messages
    assert all(isinstance(p["email"], bool) for p in preview["people"])  # no addresses for the coach
    assert call("message/preview", **body, kind="duty").json()["code"] == "att_no_duty"
    ok(a.patch("/api/v1/attendance/settings", json={"coach_duty": True}))
    duty = ok(call("message/preview", **body, kind="duty"))
    assert not {p["name"]: p for p in duty["people"]}["Ada Adult"]["missing"]
    assert call("message/preview", **{**body, "group_ids": [club.chess]}).json()["code"] == "att_not_own_group"
    sent = ok(call("message/send", **body, kind="info"))
    assert sent["emails"] >= 2 and sent["by_hand"] == []
    with db.session() as s:
        m = s.scalar(select(Message))
        assert m.created_by.startswith("link:coach:") and m.reply_to == "carla@example.org"
    # WhatsApp from the coach's phone: only who agreed to WhatsApp and to the address book's consent topic
    ok(a.post("/api/v1/attendance/settings/topic/from-template", json={}))
    text_id = next(t["id"] for t in ok(a.get("/api/v1/consents/texts"))["items"] if t["topic"] == "coach_contact")
    ok(a.post(f"/api/v1/members/{club.adult}/consents", json={"answers": {str(text_id): True}}))
    wa = ok(call("message/send", **{**body, "route": "whatsapp"}, kind="duty"))
    assert [x["name"] for x in wa["by_hand"]] == ["Ada Adult"]
    assert wa["by_hand"][0]["url"].startswith("https://wa.me/49172") and "text=" in wa["by_hand"][0]["url"]
    monkeypatch.setattr("app.attendance.coach.MESSAGES_PER_DAY", 2)
    r = call("message/send", **body, kind="info")
    assert r.status_code == 429 and r.json()["code"] == "att_message_limit"
    ok(a.patch("/api/v1/club/modules", json={"messages": False}))
    assert not ok(call("start"))["messages"]
    assert call("message/preview", **body, kind="info").json()["code"] == "module_off"


# --- statistics ------------------------------------------------------------------------------------------------------

def test_statistics_hours_and_rates(club):
    a = club.admin
    t = today()
    days = [t - timedelta(days=1), t]
    for d in days:
        ok(a.post("/api/v1/attendance/session", json={**club.ref(d), "entries": [
            {"member_id": club.coach, "status": "present"}, {"member_id": club.kid, "status": "present"},
            {"member_id": club.adult, "status": "absent" if d == t else "present"}]}))
    if days[0].year != t.year:
        pytest.skip("on 1 January the day before is in another year")
    stats = ok(caller(club.link())("statistics", year=t.year))
    assert stats["hours"]["sessions"] == 2 and stats["hours"]["minutes"] == 180
    month = next(m for m in stats["hours"]["months"] if m["month"] == t.strftime("%Y-%m"))
    assert month["minutes"] >= 90
    g = stats["groups"][0]
    rates = {m["member_id"]: m["rate"] for m in g["members"]}
    assert rates[club.kid] == 100 and rates[club.adult] == 50 and g["held"] == 2
    assert g["average_present"] == 1.5
    board = ok(a.get("/api/v1/attendance/statistics", params={"year": t.year}))
    assert [x["member_id"] for x in board["leaders"]] == [club.coach]
    assert {x["group_id"] for x in board["groups"]} == {club.u12, club.chess}


# --- deleting --------------------------------------------------------------------------------------------------------

def test_deleting_keeps_attendance_without_the_name(club):
    a = club.admin
    t = today()
    ok(a.post("/api/v1/attendance/session", json={**club.ref(t), "entries": [
        {"member_id": club.kid, "status": "present"}, {"member_id": club.coach, "status": "present"}]}))
    assert a.delete(f"/api/v1/members/{club.kid}").json()["code"] == "delete_confirm"  # the archive's rule
    ok(a.request("DELETE", f"/api/v1/members/{club.kid}", json={"confirm": "Kim Kid"}))
    detail = ok(a.get("/api/v1/attendance/session", params=club.ref(t)))
    gone = [p for p in detail["people"] if p["member_id"] is None]
    assert len(gone) == 1 and gone[0]["name"] == "(deleted person)" and gone[0]["status"] == "present"
    assert detail["session"]["present"] == 2
    de = ok(a.get("/api/v1/attendance/session", params=club.ref(t), headers={"Accept-Language": "de"}))
    assert any(p["name"] == "(gelöschte Person)" for p in de["people"])
    month = ok(a.get("/api/v1/attendance/month", params={"group_id": club.u12, "month": t.strftime("%Y-%m")}))
    assert sum(r["present"] for r in month["rows"]) == 2
    # a group with attendance is not deleted; one with only a plan (or cancelled sessions) is
    r = a.delete(f"/api/v1/groups/{club.u12}")
    assert r.status_code == 409 and r.json()["code"] == "att_group_has_attendance"
    ok(a.post("/api/v1/attendance/session", json={"group_id": club.chess, "day": iso(t), "start_time": "18:00",
                                                  "end_time": "19:00", "cancelled": True}))
    ok(a.delete(f"/api/v1/groups/{club.chess}"))


# --- module and rights -----------------------------------------------------------------------------------------------

def test_module_off(club):
    a = club.admin
    token = club.link()
    ok(a.patch("/api/v1/club/modules", json={"attendance": False}))
    r = a.get("/api/v1/attendance/schedules")
    assert r.status_code == 409 and r.json()["code"] == "module_off"
    assert caller(token)("start").json()["code"] == "module_off"
    assert a.get("/api/v1/coaches").json()["code"] == "module_off"
    # with the website on, the link opens only a website part, and this coach has none
    ok(a.patch("/api/v1/club/modules", json={"homepage": True}))
    assert caller(token)("start").status_code == 404
    assert caller(token)("sessions").status_code == 404


def test_rights(club):
    a = club.admin

    def account(login, roles):
        ok(a.post("/api/v1/admin-users", json={"login": login, "password": PW, "roles": roles}))
        c = make_client()
        ok(c.post("/api/v1/auth/login", json={"login": login, "password": PW}))
        c.headers["X-Vereinsheim"] = "1"
        return c

    membership = account("mitglieder", ["members"])
    assert membership.get("/api/v1/attendance/schedules").status_code == 200
    assert membership.post("/api/v1/coaches", json={"member_id": club.coach}).status_code == 200
    web = account("web", ["homepage"])
    assert web.get("/api/v1/attendance/schedules").status_code == 403
    assert web.get("/api/v1/coaches").status_code == 200
    r = web.post("/api/v1/coaches", json={"member_id": club.coach})
    assert r.status_code == 403 and r.json()["code"] == "forbidden"
    cash = account("kasse", ["treasurer"])
    assert cash.get("/api/v1/attendance/month", params={"group_id": club.u12, "month": "2026-01"}).status_code == 403
    # without attendance the editors choose departments, but the links stay with who manages attendance (review 3:
    # a link made while the module was off would open whole groups once it is on)
    ok(a.patch("/api/v1/club/modules", json={"attendance": False, "homepage": True}))
    dep = ok(a.post("/api/v1/departments", json={"name": "Football"}))["id"]
    ok(a.patch(f"/api/v1/groups/{club.u12}", json={"department_id": dep}))
    ok(web.put(f"/api/v1/homepage/coaches/{club.coach}", json={"department_ids": [dep]}))
    r = web.post("/api/v1/coaches", json={"member_id": club.coach})
    assert r.status_code == 403 and r.json()["code"] == "forbidden"
    made = ok(membership.post("/api/v1/coaches", json={"member_id": club.coach}))
    start = ok(caller(made["path"].split("#", 1)[1])("start"))
    assert start["website"] and not start["attendance"] and start["groups"] == []
    link_id = made["id"]
    assert web.put(f"/api/v1/coaches/links/{link_id}/pin", json={"pin": "1234"}).status_code == 403
    assert web.delete(f"/api/v1/coaches/links/{link_id}").status_code == 403
    ok(web.delete(f"/api/v1/homepage/coaches/{club.coach}"))  # the editors keep their part


def test_coach_page_installs_as_an_app(client, tmp_path, monkeypatch):
    from app import pwa

    look = ok(client.get("/api/v1/public/club/look"))
    m = ok(client.get("/coach.webmanifest"))
    assert m["start_url"] == "/coach" and m["scope"] == "/coach" and m["display"] == "standalone"
    assert m["name"] == look["name"] and m["icons"]
    assert pwa.with_manifest("<html><head></head></html>").count(pwa.MANIFEST_LINK) == 1
    (tmp_path / "index.html").write_text("<html><head><title>x</title></head><body></body></html>")
    monkeypatch.setenv("VH_WEB_DIR", str(tmp_path))
    from app import config

    config.settings.cache_clear()
    web = make_client()
    assert pwa.MANIFEST_LINK in web.get("/coach").text
    assert pwa.MANIFEST_LINK not in web.get("/admin").text and pwa.MANIFEST_LINK not in web.get("/join").text


# --- review of the attendance lists (Fable) --------------------------------------------------------------------------

def link_row(admin, member_id):
    return next(r for r in ok(admin.get("/api/v1/coaches"))["items"] if r["member_id"] == member_id)["link"]


def test_review_4_wrong_pins_lock_the_link_counted_before_comparing(club, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor

    from app import coachlinks
    from app.commands import CommandError, run_new

    a = club.admin
    token = club.link(pin="4711")
    monkeypatch.setattr(coachlinks, "PIN_LIMIT", 1000)  # the 15-minute throttle aside: the count on the row
    for _ in range(3):
        assert caller(token, "0000")("start").status_code == 401
    assert link_row(a, club.coach)["pin_failures"] == 3
    ok(caller(token, "4711")("start"))  # a right PIN forgives
    assert link_row(a, club.coach)["pin_failures"] == 0
    compared: list[str] = []
    real = coachlinks.pin_ok

    def counting(stored, pin):
        compared.append(pin)
        return real(stored, pin)

    monkeypatch.setattr(coachlinks, "pin_ok", counting)

    def guess(i):  # 40 guesses at once: each is counted before it is compared, so only PIN_BLOCK are compared
        try:
            run_new("coach_start", {"token": token, "pin": f"{1000 + i}"}, actor="anonymous", client_ip="10.0.0.2")
        except CommandError as exc:
            return exc.status
        return 200

    with ThreadPoolExecutor(max_workers=40) as pool:
        answers = list(pool.map(guess, range(40)))
    assert len(compared) == coachlinks.PIN_BLOCK
    assert answers.count(401) == coachlinks.PIN_BLOCK - 1 and answers.count(423) == 40 - answers.count(401)
    r = caller(token, "4711")("start")  # locked: not even the right PIN, and nothing is compared any more
    assert r.status_code == 423 and r.json()["code"] == "coach_pin_locked"
    assert caller(token)("start").status_code == 423 and len(compared) == coachlinks.PIN_BLOCK
    row = link_row(a, club.coach)
    assert row["state"] == "locked" and row["pin_failures"] == coachlinks.PIN_BLOCK
    ok(a.put(f"/api/v1/coaches/links/{row['id']}/pin", json={"pin": "2468"}))  # the board opens it with a new PIN
    ok(caller(token, "2468")("start"))
    assert link_row(a, club.coach)["state"] == "active"


def test_review_4_parallel_audited_reads_with_a_pin_do_not_lock_the_database(club):
    from concurrent.futures import ThreadPoolExecutor

    from app.commands import run_new

    token = club.link(pin="4711")
    ok(club.admin.post("/api/v1/attendance/settings/topic/from-template", json={}))

    def one(i):
        name = ("coach_book", "coach_sessions", "coach_statistics", "coach_start")[i % 4]
        body = {"token": token, "pin": "4711", **({"year": today().year} if name == "coach_statistics" else {})}
        run_new(name, body, actor="anonymous", client_ip="10.0.0.1", lang="en")
        return name

    with ThreadPoolExecutor(max_workers=40) as pool:
        done = list(pool.map(one, range(80)))
    assert len(done) == 80
    # and while an audited read runs, a writer gets the lock at once (it used to wait for the whole read)
    import sqlite3

    from app.attendance import coach

    real_book = coach.book
    free: list[bool] = []

    def book_and_try_to_write(s, group_ids):
        other = sqlite3.connect(db.engine().url.database, timeout=0, isolation_level=None)
        try:
            other.execute("BEGIN IMMEDIATE")
            other.execute("ROLLBACK")
            free.append(True)
        except sqlite3.OperationalError:
            free.append(False)
        finally:
            other.close()
        return real_book(s, group_ids)

    coach.book = book_and_try_to_write
    try:
        one(0)
    finally:
        coach.book = real_book
    assert free == [True]
    with db.session() as s:  # every read was audited
        from app.models import AuditLog

        assert len(list(s.scalars(select(AuditLog).where(AuditLog.command.in_(
            ["coach_book", "coach_sessions", "coach_statistics", "coach_start"]))))) == 81


def test_review_5_message_limit_is_24_hours_per_coach(club, monkeypatch):
    from datetime import UTC, datetime

    from app.attendance import coach

    a = club.admin
    ok(a.patch("/api/v1/messages/settings", json={"smtp_host": "mail.example.org",
                                                  "sender_address": "info@example.org"}))
    monkeypatch.setattr(coach, "MESSAGES_PER_DAY", 2)
    body = {"group_ids": [club.u12], "subject": "Hi", "body": "Training", "route": "email", "kind": "info"}
    call = caller(club.link())
    ok(call("message/send", **body))
    ok(call("message/send", **body))
    assert call("message/send", **body).json()["code"] == "att_message_limit"
    renewed = caller(club.link())  # a new link of the same coach starts no new count
    assert renewed("message/send", **body).json()["code"] == "att_message_limit"
    now = datetime.now(UTC)
    monkeypatch.setattr(coach, "_now", lambda: now + timedelta(hours=23))  # past local midnight, but not 24 hours
    assert renewed("message/send", **body).status_code == 429
    assert ok(renewed("message/preview", **body))["left_today"] == 0
    monkeypatch.setattr(coach, "_now", lambda: now + timedelta(hours=24, minutes=1))
    assert ok(renewed("message/preview", **body))["left_today"] == 2
    ok(renewed("message/send", **body))


def test_review_6_coaches_send_information_helpers_only_when_allowed(club):
    a = club.admin
    ok(a.patch("/api/v1/messages/settings", json={"smtp_host": "mail.example.org",
                                                  "sender_address": "info@example.org"}))
    helper = member(a, "Hanna", "Helper", email="h@example.org",
                    groups=[{"group_id": club.u12, "role": "helper", "since": "2020-01-01"}])
    body = {"group_ids": [club.u12], "subject": "Hi", "body": "Training", "route": "email"}
    coach_call = caller(club.link())
    start = ok(coach_call("start"))
    assert start["messages"] and start["message_groups"] == [club.u12] and not start["message_duty"]
    assert coach_call("message/send", **body, kind="duty").json()["code"] == "att_no_duty"
    ok(coach_call("message/preview", **body, kind="info"))
    help_call = caller(club.link(helper))
    start = ok(help_call("start"))
    assert not start["messages"] and start["message_groups"] == []
    r = help_call("message/preview", **body, kind="info")
    assert r.status_code == 403 and r.json()["code"] == "att_helper_messages"
    ok(a.patch("/api/v1/attendance/settings", json={"helper_messages": True, "coach_duty": True}))
    assert ok(help_call("start"))["message_duty"]
    ok(help_call("message/preview", **body, kind="duty"))


def test_review_7_whatsapp_by_hand_only_with_coach_contact_consent(club):
    a = club.admin
    ok(a.patch("/api/v1/messages/settings", json={"smtp_host": "mail.example.org",
                                                  "sender_address": "info@example.org"}))
    ok(a.patch(f"/api/v1/members/{club.adult}", json={"whatsapp_on": "2024-01-01"}))
    body = {"group_ids": [club.u12], "subject": "Hi", "body": "Training", "route": "whatsapp", "kind": "info"}
    call = caller(club.link())
    preview = ok(call("message/preview", **body))  # no topic chosen: nobody's number goes to the coach's phone
    ada = next(p for p in preview["people"] if p["name"] == "Ada Adult")
    assert not ada["whatsapp"] and "coach_contact" in ada["missing"] and preview["whatsapp_count"] == 0
    sent = ok(call("message/send", **body))
    assert sent["by_hand"] == [] and sent["not_reached"] == ["Ada Adult"]
    with db.session() as s:
        from app.models import MessageRecipient

        row = s.scalar(select(MessageRecipient).where(MessageRecipient.channel == "whatsapp"))
        assert row.status == "skipped" and row.error == "coach_contact" and row.address == ""
    ok(a.post("/api/v1/attendance/settings/topic/from-template", json={}))
    text_id = next(t["id"] for t in ok(a.get("/api/v1/consents/texts"))["items"] if t["topic"] == "coach_contact")
    ok(a.post(f"/api/v1/members/{club.adult}/consents", json={"answers": {str(text_id): True}}))
    assert ok(call("message/preview", **body))["whatsapp_count"] == 1
    assert [x["name"] for x in ok(call("message/send", **body))["by_hand"]] == ["Ada Adult"]


def test_review_8_9_added_sessions_need_a_key_are_capped_and_marked(club):
    a = club.admin
    t = today()
    call = caller(club.link())
    extra = {"group_id": club.u12, "day": iso(t), "start_time": "09:00", "end_time": "10:00"}
    r = call("session/save", **extra)
    assert r.status_code == 400 and r.json()["code"] == "att_key_required"
    same = call("session/save", **extra, client_key="phone-key-same")
    assert same.status_code == 200
    r = call("session/save", **{**extra, "end_time": "09:00"}, client_key="phone-key-zero")
    assert r.status_code == 400 and r.json()["code"] == "att_bad_times"
    r = a.post("/api/v1/attendance/session", json={**extra, "end_time": "09:00"})
    assert r.status_code == 400 and r.json()["code"] == "att_bad_times"
    rec = ok(a.get("/api/v1/attendance/session", params=club.ref(t)))["session"]
    r = a.post("/api/v1/attendance/session", json={"group_id": club.u12, "day": iso(t),
                                                   "schedule_id": rec["schedule_id"], "end_time": "17:00"})
    assert r.json()["code"] == "att_bad_times"  # a change to equal times too
    ok(call("session/save", **extra, client_key="phone-key-two"))
    r = call("session/save", **extra, client_key="phone-key-three")  # default: two per group and day
    assert r.status_code == 409 and r.json()["code"] == "att_added_limit"
    ok(call("session/save", **extra, client_key="phone-key-two"))  # sending one again is no new one
    ok(a.patch("/api/v1/attendance/settings", json={"coach_sessions_per_day": 3}))
    ok(call("session/save", **extra, client_key="phone-key-three"))
    ok(a.post("/api/v1/attendance/session", json=extra))  # the board is not capped
    items = ok(a.get("/api/v1/attendance/sessions", params={"group_id": club.u12, "month": t.strftime("%Y-%m")}))
    added = [x for x in items["items"] if x["day"] == iso(t) and x["schedule_id"] is None]
    assert sorted(x["added_by_coach"] for x in added) == [False, True, True, True]


def test_review_12_cancelling_ahead_board_cancellations_and_past_entries(club):
    a = club.admin
    t = today()
    call = caller(club.link())
    week = t + timedelta(days=7)
    cancelled = ok(call("session/save", **club.ref(week), cancelled=True))
    assert cancelled["session"]["cancelled"] and not cancelled["session"]["board_cancelled"]
    ok(call("session/save", **club.ref(week), cancelled=False))  # the coach's own cancellation
    r = call("session/save", **club.ref(t + timedelta(days=8)), cancelled=True)
    assert r.status_code == 400 and r.json()["code"] == "att_future"
    # the board cancels: the coach cannot hold it again (nor a session in a break)
    ok(a.post("/api/v1/attendance/session", json={**club.ref(week), "cancelled": True}))
    r = call("session/save", **club.ref(week), cancelled=False)
    assert r.status_code == 403 and r.json()["code"] == "att_board_cancelled"
    ok(a.post("/api/v1/attendance/breaks", json={"first_day": iso(t), "last_day": iso(t), "label": "Holiday"}))
    assert call("session/save", **club.ref(t), cancelled=False).json()["code"] == "att_board_cancelled"
    # a past session cancelled keeps its entries
    past = t - timedelta(days=1)
    ok(call("session/save", **club.ref(past), entries=[{"member_id": club.kid, "status": "present"}]))
    gone = ok(call("session/save", **club.ref(past), cancelled=True))
    assert gone["session"]["recorded"] == 1
    assert ok(call("session/save", **club.ref(past), cancelled=False))["session"]["present"] == 1


def test_review_12_session_past_midnight_with_no_days_back(club):
    a = club.admin
    t = today()
    yesterday = t - timedelta(days=1)
    night = ok(a.post("/api/v1/groups", json={"name": "Night"}))["id"]
    ok(a.patch(f"/api/v1/members/{club.coach}", json={"groups": [
        {"group_id": club.u12, "role": "coach", "since": "2020-01-01"},
        {"group_id": night, "role": "coach", "since": "2020-01-01"}]}))
    sid = ok(a.post("/api/v1/attendance/schedules", json={
        "group_id": night, "weekday": yesterday.weekday(), "start_time": "22:00", "end_time": "00:30",
        "valid_from": iso(t - timedelta(days=30))}))["id"]
    ok(a.patch("/api/v1/attendance/settings", json={"back_days": 0}))
    call = caller(club.link())
    listed = {(x["group_id"], x["day"]): x for x in ok(call("sessions"))["items"]}
    assert listed[(night, iso(yesterday))]["editable"]  # the evening's session, after midnight
    assert (club.u12, iso(yesterday)) not in listed  # a normal one of yesterday is closed
    ref = {"group_id": night, "schedule_id": sid, "day": iso(yesterday)}
    assert ok(call("session", **ref))["editable"]
    ok(call("session/save", **ref, entries=[{"member_id": club.coach, "status": "present"}]))
    assert call("session/save", **club.ref(yesterday), entries=[]).json()["code"] == "att_too_old"


def test_review_13_coach_statistics_today_roster_since_the_coachs_start(club):
    a = club.admin
    t = today()
    if (t - timedelta(days=10)).year != t.year:
        pytest.skip("early January: the days before are in another year")
    leaver = member(a, "Lea", "Left", groups=[{"group_id": club.u12, "role": "participant", "since": "2020-01-01",
                                               "until": iso(t - timedelta(days=2))}])
    for d in (t - timedelta(days=10), t - timedelta(days=3)):
        ok(a.post("/api/v1/attendance/session", json={**club.ref(d), "entries": [
            {"member_id": club.kid, "status": "present"}, {"member_id": leaver, "status": "present"}]}))
    newcomer = member(a, "Nico", "New", groups=[{"group_id": club.u12, "role": "coach",
                                                 "since": iso(t - timedelta(days=5))}])
    stats = ok(caller(club.link(newcomer))("statistics", year=t.year))
    g = stats["groups"][0]
    assert {m["member_id"] for m in g["members"]} == {club.kid}  # the leaver is not on today's list
    assert g["held"] == 1 and g["members"][0]["present"] == 1  # only since the newcomer leads the group
    board = ok(a.get("/api/v1/attendance/statistics", params={"year": t.year}))
    u12 = next(x for x in board["groups"] if x["group_id"] == club.u12)
    assert u12["held"] == 2 and leaver in {m["member_id"] for m in u12["members"]}


def test_review_14_address_book_guardians_and_emergency_only(club):
    a = club.admin
    ok(a.patch(f"/api/v1/members/{club.kid}", json={"contacts": [
        {"kind": "guardian", "name": "Paula Parent", "phone": "0171 7654321"},
        {"kind": "emergency", "name": "Erik Emergency", "phone": "0171 1"},
        {"kind": "other", "name": "Olga Other", "phone": "0171 2"}]}))
    ok(a.post("/api/v1/attendance/settings/topic/from-template", json={}))
    text_id = next(t["id"] for t in ok(a.get("/api/v1/consents/texts"))["items"] if t["topic"] == "coach_contact")
    ok(a.post(f"/api/v1/members/{club.kid}/consents", json={"answers": {str(text_id): True}}))
    call = caller(club.link())
    kid = next(p for p in ok(call("book"))["groups"][0]["people"] if p["member_id"] == club.kid)
    assert [c["name"] for c in kid["contacts"]] == ["Paula Parent", "Erik Emergency"]
    assert "Olga" not in call("vcard").content.decode()


def test_review_15_breaks_are_not_cancellations_and_deleted_coaches_keep_hours(club):
    a = club.admin
    t = today()
    if (t - timedelta(days=2)).year != t.year:
        pytest.skip("early January: the days before are in another year")
    ok(a.post("/api/v1/attendance/breaks", json={"first_day": iso(t - timedelta(days=2)),
                                                 "last_day": iso(t - timedelta(days=2)), "label": "Holiday"}))
    ok(a.post("/api/v1/attendance/session", json={**club.ref(t - timedelta(days=1)), "cancelled": True}))
    ok(a.post("/api/v1/attendance/session", json={**club.ref(t), "entries": [
        {"member_id": club.coach, "status": "present"}]}))
    board = ok(a.get("/api/v1/attendance/statistics", params={"year": t.year}))
    assert next(x for x in board["groups"] if x["group_id"] == club.u12)["cancelled"] == 1
    ok(a.request("DELETE", f"/api/v1/members/{club.coach}", json={"confirm": "Carla Coach"}))
    board = ok(a.get("/api/v1/attendance/statistics", params={"year": t.year}))
    assert [(x["member_id"], x["name"], x["hours"]["minutes"]) for x in board["leaders"]] == [
        (None, "(deleted person)", 90)]


def test_archive_closes_the_coach_link_and_guards_attendance(club):
    from app.homepage.models import HpCoach

    a = club.admin
    t = today()
    ok(a.patch("/api/v1/club/modules", json={"homepage": True}))
    dep = ok(a.post("/api/v1/departments", json={"name": "Football"}))["id"]
    ok(a.patch(f"/api/v1/groups/{club.u12}", json={"department_id": dep}))
    ok(a.put(f"/api/v1/homepage/coaches/{club.coach}", json={"department_ids": [dep]}))
    token = club.link()
    ok(a.post("/api/v1/attendance/session", json={**club.ref(t - timedelta(days=5)), "entries": [
        {"member_id": club.coach, "status": "present"}, {"member_id": club.adult, "status": "present"}]}))
    for mid in (club.coach, club.adult):
        ok(a.patch(f"/api/v1/members/{mid}", json={"left_on": iso(t - timedelta(days=2))}))
        ok(a.post(f"/api/v1/members/{mid}/archive"))
    with db.session() as s:
        link = s.scalar(select(PersonalLink).where(PersonalLink.member_id == club.coach))
        assert link.revoked_at is not None and s.get(HpCoach, club.coach) is None
    ok(a.post(f"/api/v1/members/{club.coach}/unarchive"))
    ok(a.patch(f"/api/v1/members/{club.coach}", json={"left_on": None}))
    assert caller(token)("start").status_code == 404  # unarchiving does not bring the link back
    # no attendance for an archived member, not even by the board on an old day
    r = a.post("/api/v1/attendance/session", json={**club.ref(t - timedelta(days=5)), "entries": [
        {"member_id": club.adult, "status": "absent"}]})
    assert r.status_code == 409 and r.json()["code"] == "member_archived"
    # the coach's statistics show nobody archived; the board's keep the earlier days
    stats = ok(caller(club.link())("statistics", year=t.year))
    if (t - timedelta(days=5)).year == t.year:
        assert club.adult not in {m["member_id"] for m in stats["groups"][0]["members"]}
        board = ok(a.get("/api/v1/attendance/statistics", params={"year": t.year}))
        assert club.adult in {m["member_id"] for g in board["groups"] for m in g["members"]}
    # deleting from the archive keeps the attendance without the name (the forget hook)
    ok(a.post(f"/api/v1/members/{club.adult}/purge", json={"confirm": "Ada Adult"}))
    with db.session() as s:
        assert s.scalar(select(AttEntry).where(AttEntry.member_id.is_(None))) is not None
