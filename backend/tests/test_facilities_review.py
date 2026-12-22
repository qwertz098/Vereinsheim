"""Regression tests of the review of halls and inventory (Fable, 2026-12-22); docs/testing.md maps findings to tests."""

import io
import time
from datetime import date, timedelta

import pytest
from pypdf import PdfReader
from sqlalchemy import event

from app import db, outbox, worker
from app.dates import shown, today
from app.facilities import core, keys, public
from app.models import Member

from .conftest import make_client
from .test_facilities import (
    API,
    PUBLIC,
    SIGNATURE,
    Club,
    FakeSmtp,
    ahead,
    coach_call,
    code,
    export,
    link,
    next_weekday,
    ok,
)


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    FakeSmtp.sent = []
    monkeypatch.setattr(outbox, "smtp_connect", FakeSmtp)
    monkeypatch.setattr(worker, "THROTTLE_SCALE", 0.0)
    public._kept.clear()
    yield
    assert worker.wait(10)


@pytest.fixture
def club(admin):
    return Club(admin)


def pdf_text(content: bytes) -> str:
    return " ".join(" ".join(p.extract_text().split()) for p in PdfReader(io.BytesIO(content)).pages)


def make_key(club, **kw) -> int:
    return ok(club.a.post(f"{API}/facilities/keys", json={"number": "K-1", **kw}))["id"]


def issue(club, key: int, **kw):
    return club.a.post(f"{API}/facilities/keys/{key}/issue",
                       json={"member_id": club.kim, "signature": SIGNATURE, **kw})


def receipt(club, issue_id: int, lang: str = "en") -> str:
    r = club.a.get(f"{API}/facilities/key-issues/{issue_id}/receipt", headers={"Accept-Language": lang})
    assert r.status_code == 200, r.text
    return pdf_text(r.content)


def mail_server(club):
    ok(club.a.patch(f"{API}/messages/settings", json={"smtp_host": "mail.example.org", "smtp_user": "verein",
                                                      "smtp_password": "pw-123456",
                                                      "sender_address": "info@example.org"}))


def website(club, *facilities: int):
    ok(club.a.patch(f"{API}/club/modules", json={"homepage": True}))
    for f in ok(club.a.get(f"{API}/facilities"))["items"]:
        if f["id"] in facilities:
            body = {k: v for k, v in f.items() if k not in ("full_name", "feed")}
            ok(club.a.post(f"{API}/facilities", json={**body, "public": True}))


def week(facility: int, first: str) -> list[dict]:
    return ok(make_client().get(f"{API}/public/facilities/occupancy", headers=PUBLIC,
                                params={"facility_id": facility, "first": first}))["slots"]


def feed(facility: int, **headers):
    return make_client().get(f"{API}/public/facilities/{facility}/occupancy.ics", headers={**PUBLIC, **headers})


def test_4_no_deposit_is_not_the_usual_deposit(club):
    key = make_key(club, deposit=2000)
    held = ok(issue(club, key, deposit=None))
    assert held["issue_deposit"] is None
    text = receipt(club, held["issue_id"])
    assert "Deposit" not in text and "20.00" not in text
    ok(club.a.post(f"{API}/facilities/key-issues/{held['issue_id']}/return", json={"signature": SIGNATURE}))
    assert ok(issue(club, key))["issue_deposit"] == 2000  # left out: the key's usual one


def test_6_feeds_are_cheap_and_answer_304(club, monkeypatch):
    website(club, club.hall)
    club.book(facility_id=club.a3, first_day=ahead(3))
    monkeypatch.setattr(core, "mark_conflicts", lambda *a: pytest.fail("a feed shows no conflicts"))
    first = feed(club.hall)
    assert first.status_code == 200 and "SUMMARY:Occupied" in first.text
    public._kept.clear()  # made anew, not remembered: the same text and ETag
    assert feed(club.hall, **{"If-None-Match": first.headers["etag"]}).status_code == 304
    stamps = {x for x in first.text.split("\r\n") if x.startswith("DTSTAMP")}
    assert len(stamps) == 1 and stamps == {x for x in feed(club.hall).text.split("\r\n") if x.startswith("DTSTAMP")}
    # asked again within minutes it is not computed again; taken off the website it is gone at once
    one, path = make_client(), f"{API}/public/facilities/{club.hall}/occupancy.ics"  # a client starts the app anew
    assert one.get(path, headers=PUBLIC).text == first.text
    monkeypatch.setattr(core, "occupancy", lambda *a, **k: pytest.fail("computed again"))
    assert one.get(path, headers=PUBLIC).text == first.text
    ok(club.a.post(f"{API}/facilities", json={"id": club.hall, "name": "Main hall", "public": False}))
    assert one.get(path, headers=PUBLIC).status_code == 404


def test_6_a_feed_s_stamp_does_not_follow_the_clock(club, monkeypatch):
    website(club, club.pitch)
    club.book(facility_id=club.pitch, first_day=ahead(3))
    etag = feed(club.pitch).headers["etag"]
    public._kept.clear()
    time.sleep(1.1)  # the stamp once was the current second
    assert feed(club.pitch).headers["etag"] == etag


def test_7_a_public_part_is_occupied_with_its_hall(club):
    website(club, club.a3)  # only the third is public
    monday = next_weekday(0)
    club.book(facility_id=club.hall, first_day=monday.isoformat(), title="Secret")
    club.book(facility_id=club.ab, first_day=(monday + timedelta(1)).isoformat())
    club.book(facility_id=club.b3, first_day=(monday + timedelta(2)).isoformat())  # shares nothing with A
    slots = week(club.a3, monday.isoformat())
    assert [(x["day"], x["facility_id"]) for x in slots] == [
        (monday.isoformat(), club.a3), ((monday + timedelta(1)).isoformat(), club.a3)]
    ics = feed(club.a3).text
    assert ics.count("SUMMARY:Occupied") == 2 and "A+B" not in ics and "LOCATION:Main hall – Third A" in ics


def test_7_a_part_switched_off_still_occupies_its_public_hall(club):
    website(club, club.hall)
    monday = next_weekday(0)
    club.book(facility_id=club.a3, first_day=monday.isoformat())
    ok(club.a.post(f"{API}/facilities", json={"id": club.a3, "name": "Third A", "parent_id": club.hall, "kind": "part",
                                              "active": False}))
    assert [x["facility_id"] for x in week(club.hall, monday.isoformat())] == [club.hall]


def test_8_only_who_got_an_e_mail_counts_as_reminded(club):
    mail_server(club)
    silent = club.member("Nora", "Nomail")
    item = ok(club.a.post(f"{API}/facilities/items", json={"name": "Bib", "stock": True, "quantity": 5}))["id"]
    for member in (club.kim, silent):
        ok(club.a.post(f"{API}/facilities/lendings", json={"item_id": item, "member_id": member, "lent_on": ahead(-9),
                                                           "due_on": ahead(-2)}))
    sent = ok(club.a.post(f"{API}/facilities/lendings/remind", json={}))
    assert (sent["emails"], sent["without_email"]) == (1, 1)
    rows = ok(club.a.get(f"{API}/facilities/lendings", params={"state": "overdue"}))["items"]
    assert {r["member_id"]: r["reminders"] for r in rows} == {club.kim: 1, silent: 0}
    # the same for keys to collect
    for n, member in enumerate((club.kim, silent)):
        ok(issue(club, make_key(club, number=f"K-{n}"), member_id=member))
    with db.session(write=True) as s:
        for member in (club.kim, silent):
            s.get(Member, member).left_on = ahead(20)
    ok(club.a.post(f"{API}/facilities/keys/remind", json={}))
    due = ok(club.a.get(f"{API}/facilities/keys/due"))["items"]
    assert {d["member_id"]: d["reminded_on"] for d in due} == {club.kim: today().isoformat(), silent: None}


def test_9_a_coach_s_request_ends_within_the_window(club):
    call = coach_call(link(club))
    ok(club.a.patch(f"{API}/facilities/settings", json={"request_days": 30}))
    body = {"facility_id": club.pitch, "group_id": club.u12, "title": "Extra", "first_day": ahead(1),
            "start_time": "10:00", "end_time": "11:00", "repeat": "weekly"}
    assert code(call("facilities/requests", **body, last_day=ahead(31))) == "fac_request_window"
    ok(call("facilities/requests", **body, last_day=ahead(30)))


def test_11_a_part_others_span_does_not_leave_its_hall(club):
    move = {"id": club.a3, "name": "Third A", "kind": "part"}
    assert code(club.a.post(f"{API}/facilities", json=move)) == "fac_bad_covers"
    assert code(club.a.post(f"{API}/facilities", json={**move, "parent_id": club.pitch})) == "fac_bad_covers"
    ok(club.a.post(f"{API}/facilities", json={**move, "parent_id": club.hall, "note": "stays"}))
    ok(club.a.post(f"{API}/facilities", json={"id": club.c3, "name": "Third C"}))  # nothing spans it


def test_12_a_closure_is_shown_once(club):
    day = ahead(4)
    ok(club.a.post(f"{API}/facilities/closures", json={"first_day": day, "last_day": day, "label": "Party"}))
    ok(club.a.post(f"{API}/facilities/closures", json={"facility_id": club.a3, "first_day": day, "last_day": day,
                                                       "label": "Floor"}))
    assert [(x["facility_id"], x["title"]) for x in club.slots(club.hall, day)] \
        == [(club.hall, "Party"), (club.a3, "Floor")]
    assert {x["facility_id"] for x in club.slots(club.b3, day)} == {club.b3}  # A's floor does not close B
    every = ok(club.a.get(f"{API}/facilities/occupancy", params={"first": day, "last": day}))["slots"]
    assert sorted((x["facility_id"], x["title"]) for x in every) \
        == sorted([(club.hall, "Party"), (club.pitch, "Party"), (club.a3, "Floor")])  # not once more per part
    path = ok(club.a.post(f"{API}/facilities/{club.hall}/feed", json={}))["path"]
    assert make_client().get(path, headers=PUBLIC).text.count("SUMMARY:Closed: Party") == 1
    website(club, club.hall)
    assert len([x for x in week(club.b3, day) if x["closed"]]) == 1


def test_13_the_keys_name_the_usual_deposit(club):
    ok(club.a.patch(f"{API}/facilities/settings", json={"key_deposit": 2000}))
    assert ok(club.a.get(f"{API}/facilities/keys"))["key_deposit"] == 2000


def test_15_a_single_item_not_given_back_is_lost(club):
    item = ok(club.a.post(f"{API}/facilities/items", json={"name": "Pump"}))["id"]
    lent = ok(club.a.post(f"{API}/facilities/lendings", json={"item_id": item, "member_id": club.kim}))["id"]
    ok(club.a.post(f"{API}/facilities/lendings/{lent}/return", json={"missing": 1}))
    detail = ok(club.a.get(f"{API}/facilities/items/{item}"))
    assert detail["item"]["condition"] == "lost" and [n["kind"] for n in detail["notes"]] == ["loss"]


def test_18_what_ended_is_not_cancelled_again(club):
    call = coach_call(link(club))
    asked = ok(call("facilities/requests", facility_id=club.pitch, group_id=club.u12, title="Extra", repeat="weekly",
                    first_day=ahead(2), last_day=ahead(16), start_time="10:00", end_time="11:00"))["id"]
    path = f"{API}/facilities/bookings/{asked}"
    ok(club.a.post(f"{path}/skip", json={"day": ahead(9)}))  # before the request is approved
    before = ok(club.a.post(f"{path}/decide", json={"approve": False, "reason": "no"}))
    assert code(club.a.delete(path)) == "fac_booking_ended"
    assert code(club.a.post(f"{path}/skip", json={"day": ahead(2)})) == "fac_booking_ended"
    after = next(b for b in ok(club.a.get(f"{API}/facilities/bookings"))["items"] if b["id"] == asked)
    assert after["status"] == "declined" and after["decided_at"] == before["decided_at"]
    booked = club.book(facility_id=club.pitch, first_day=ahead(5))["id"]
    ok(club.a.delete(f"{API}/facilities/bookings/{booked}"))
    assert code(club.a.delete(f"{API}/facilities/bookings/{booked}")) == "fac_booking_ended"


def test_21_the_receipt_of_a_lost_key_says_so(club):
    held = ok(issue(club, make_key(club), issued_on=ahead(-5)))
    assert "verloren gemeldet" not in receipt(club, held["issue_id"], "de")
    ok(club.a.post(f"{API}/facilities/key-issues/{held['issue_id']}/lost", json={"lost_on": ahead(-1)}))
    text = receipt(club, held["issue_id"], "de")
    assert "Als verloren gemeldet am" in text and shown(ahead(-1), "de") in text


def test_22_the_key_list_writes_days_like_the_others(club):
    from openpyxl import load_workbook

    ok(issue(club, make_key(club)))
    book = load_workbook(io.BytesIO(export(club.a, what="keys").content))
    assert list(book.active.iter_rows(values_only=True))[1][5].date() == today()
    club.a.headers["Accept-Language"] = "de"
    assert shown(today(), "de") in pdf_text(export(club.a, what="keys", format="pdf").content)


def test_23_a_facility_not_in_use_takes_no_new_bookings(club):
    call = coach_call(link(club))
    asked = ok(call("facilities/requests", facility_id=club.pitch, group_id=club.u12, title="Extra",
                    first_day=ahead(2), start_time="10:00", end_time="11:00"))["id"]
    booked = club.book(facility_id=club.pitch, first_day=ahead(3))["id"]
    path = ok(club.a.post(f"{API}/facilities/{club.pitch}/feed", json={}))["path"]
    assert make_client().get(path, headers=PUBLIC).status_code == 200
    ok(club.a.post(f"{API}/facilities", json={"id": club.pitch, "name": "Pitch", "active": False}))
    assert club.book(400, facility_id=club.pitch, first_day=ahead(4)) == "fac_not_in_use"
    club.book(id=booked, facility_id=club.pitch, first_day=ahead(3), title="Changed")
    decide = f"{API}/facilities/bookings/{asked}/decide"
    assert code(club.a.post(decide, json={"approve": True})) == "fac_not_in_use"
    ok(club.a.post(decide, json={"approve": False}))
    assert code(make_client().get(path, headers=PUBLIC)) == "link_invalid"
    ok(club.a.post(f"{API}/facilities", json={"id": club.pitch, "name": "Pitch"}))
    assert make_client().get(path, headers=PUBLIC).status_code == 200


def test_24_25_days_ahead_or_before_the_hand_out_are_refused(club):
    item = ok(club.a.post(f"{API}/facilities/items", json={"name": "Bib", "stock": True, "quantity": 5}))["id"]
    lend = {"item_id": item, "member_id": club.kim}
    lendings = f"{API}/facilities/lendings"
    assert code(club.a.post(lendings, json={**lend, "lent_on": ahead(1)})) == "fac_future_day"
    assert code(club.a.post(lendings, json={**lend, "due_on": ahead(-1)})) == "fac_before_handout"
    lent = ok(club.a.post(lendings, json=lend))["id"]
    assert code(club.a.post(f"{lendings}/{lent}/return", json={"returned_on": ahead(30)})) == "fac_future_day"
    assert code(club.a.post(f"{lendings}/{lent}/return", json={"returned_on": ahead(-1)})) == "fac_before_handout"
    assert code(club.a.post(f"{API}/facilities/items/{item}/notes", json={"kind": "note", "day": ahead(1)})) \
        == "fac_future_day"
    key = make_key(club)
    assert code(issue(club, key, issued_on=ahead(1))) == "fac_future_day"
    held = ok(issue(club, key))["issue_id"]
    path = f"{API}/facilities/key-issues/{held}"
    assert code(club.a.post(f"{path}/return", json={"signature": SIGNATURE, "returned_on": ahead(1)})) \
        == "fac_future_day"
    assert code(club.a.post(f"{path}/return", json={"signature": SIGNATURE, "returned_on": ahead(-1)})) \
        == "fac_before_handout"
    assert code(club.a.post(f"{path}/lost", json={"lost_on": ahead(1)})) == "fac_future_day"


def test_31_the_list_of_bookings_asks_once_for_the_days_taken_out(club):
    for i in range(4):
        b = club.book(facility_id=club.pitch, first_day=ahead(2 + i), last_day=ahead(30), repeat="weekly",
                      start_time="10:00", end_time="11:00")["id"]
        ok(club.a.post(f"{API}/facilities/bookings/{b}/skip", json={"day": ahead(9 + i)}))
    asked: list[str] = []

    def note(_conn, _cursor, statement, *_):
        if "fac_booking_skip" in statement:
            asked.append(statement)

    event.listen(db.engine(), "before_cursor_execute", note)
    try:
        found = ok(club.a.get(f"{API}/facilities/bookings"))["items"]
    finally:
        event.remove(db.engine(), "before_cursor_execute", note)
    assert [b["skipped"] for b in found] == [[ahead(9 + i)] for i in range(4)] and len(asked) == 1


def test_36_the_website_s_first_answer_holds_the_first_facility(club):
    website(club, club.hall)
    monday = next_weekday(0)
    club.book(facility_id=club.c3, first_day=monday.isoformat())
    out = ok(make_client().get(f"{API}/public/facilities/occupancy", params={"first": monday.isoformat()},
                               headers=PUBLIC))
    assert out["facility_id"] == club.hall == out["facilities"][0]["id"]
    assert out["slots"] == week(club.hall, monday.isoformat()) and len(out["slots"]) == 1


def test_37_a_withdrawn_request_says_when(club):
    from app.facilities.models import FacBooking

    call = coach_call(link(club))
    asked = ok(call("facilities/requests", facility_id=club.pitch, group_id=club.u12, title="Extra",
                    first_day=ahead(2), start_time="10:00", end_time="11:00"))["id"]
    ok(call("facilities/requests/withdraw", id=asked))
    with db.session() as s:
        row = s.get(FacBooking, asked)
        assert row.status == "cancelled" and row.decided_by and row.decided_at


# --- found when merging (2026-12-22) ---------------------------------------------------------------------------------

def test_the_same_number_in_other_letters_is_refused(club):
    """The tables take "k1" and "K1" as one number; the check of keys did not and ended in a 500. SQLite's lower()
    leaves umlauts as they are, so the check of items missed "Ü1"."""
    key = {"number": "K1", "doors": "Main door"}
    first = ok(club.a.post(f"{API}/facilities/keys", json=key))
    assert code(club.a.post(f"{API}/facilities/keys", json={**key, "number": "k1"})) == "fac_number_taken"
    assert ok(club.a.post(f"{API}/facilities/keys", json={**key, "id": first["id"], "number": "k1"}))["number"] == "k1"
    ok(club.a.post(f"{API}/facilities/items", json={"name": "Goal", "number": "Ü1"}))
    for number in ("Ü1", "ü1"):
        assert code(club.a.post(f"{API}/facilities/items", json={"name": "Goal", "number": number})) \
            == "fac_number_taken"


def test_renters_are_forgotten_after_the_retention(club):
    """External renters are no members and bookings are never deleted: name, contact and note go once the year of the
    last day and the club's retention are over, a day earlier nothing does."""
    years = ok(club.a.get(f"{API}/members/archive/settings"))["retention_years"]
    b = club.book(facility_id=club.pitch, first_day=ahead(3), renter="Jane Doe", contact="0170 1234567", note="Cash")
    last = today() + timedelta(days=3)
    for day, kept in ((date(last.year + years, 12, 31), True), (date(last.year + years + 1, 1, 1), False)):
        with db.session(write=True) as s:
            keys.daily(s, years, day)
            s.commit()
        row = next(x for x in ok(club.a.get(f"{API}/facilities/bookings"))["items"] if x["id"] == b["id"])
        assert (row["renter"], row["contact"], row["note"]) == (("Jane Doe", "0170 1234567", "Cash") if kept
                                                                else ("", "", ""))
        assert row["title"] == "Match"
