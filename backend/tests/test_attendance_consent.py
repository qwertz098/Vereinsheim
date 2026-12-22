"""Missing consents in the coach's list: marked, asked in person, recorded with the coach's name and the time."""

from datetime import timedelta

import pytest

from app.dates import today

from .test_attendance import Club, caller, iso, member, ok


@pytest.fixture
def club(admin):
    return Club(admin)


def publish(admin, title, **kw):
    return ok(admin.post("/api/v1/consents/texts", json={
        "content": {"en": {"title": title, "body": f"About {title}."}}, **kw}))


def answers(admin, member_id):
    return {a["topic"]: a for a in ok(admin.get(f"/api/v1/members/{member_id}/consents"))["items"]}


def marked(club, call):
    return set(ok(call("session", **club.ref(today())))["consents_missing"])


def test_coach_asks_in_person_and_the_answer_is_kept(club):
    a = club.admin
    call = caller(club.link())
    assert marked(club, call) == set()  # no texts: nobody is marked
    ok(a.post("/api/v1/attendance/settings/topic/from-template", json={}))
    assert marked(club, call) == set()  # coaches do not open the address book for themselves
    book = next(t for t in ok(a.get("/api/v1/consents/texts"))["items"] if t["topic"] == "coach_contact")
    photos, news = publish(a, "Photos"), publish(a, "News")
    assert marked(club, call) == {club.coach, club.kid, club.adult}
    who = {"group_id": club.u12, "member_id": club.adult}
    found = ok(call("consents", **who))
    assert [t["title"] for t in found["texts"]] == ["Photos", "News"] and not found["minor"]
    assert call("consents/record", **who, answers={}).json()["code"] == "nothing_answered"
    r = call("consents/record", **who, answers={str(book["id"]): True})
    assert r.status_code == 409 and r.json()["code"] == "att_consent_changed"

    left = ok(call("consents/record", **who, answers={str(photos["id"]): True}))
    assert [t["title"] for t in left["texts"]] == ["News"]
    assert club.adult in marked(club, call)
    assert ok(call("consents/record", **who, answers={str(news["id"]): False}))["texts"] == []
    assert marked(club, call) == {club.coach, club.kid}  # a "no" is an answer: not asked again
    got = answers(a, club.adult)
    assert got["photos"]["agreed"] is True and got["news"]["agreed"] is False
    assert got["photos"]["via"] == "coach" and got["photos"]["recorded_by"] == "Carla Coach" and got["photos"]["at"]
    assert got["coach_contact"]["agreed"] is None
    # an answer given is not replaced, also when the phone still shows the text
    r = call("consents/record", **who, answers={str(news["id"]): True})
    assert r.status_code == 409
    assert answers(a, club.adult)["news"]["agreed"] is False
    # saving attendance gives the marks too
    d = ok(call("session/save", **club.ref(today()), entries=[{"member_id": club.adult, "status": "present"}]))
    assert set(d["consents_missing"]) == {club.coach, club.kid}


def test_minor_and_required_text(club):
    a = club.admin
    child = member(a, "Mini", birth_date=iso(today() - timedelta(days=3000)), groups=[
        {"group_id": club.u12, "role": "participant", "since": "2020-01-01"}])
    rules = publish(a, "Rules", required=True)
    call = caller(club.link())
    who = {"group_id": club.u12, "member_id": child}
    assert ok(call("consents", **who))["minor"]
    yes = {str(rules["id"]): True}
    r = call("consents/record", **who, answers=yes, answered_by="  ")
    assert r.status_code == 400 and r.json()["code"] == "att_consent_guardian"
    r = call("consents/record", **who, answers={str(rules["id"]): False}, answered_by="Paula Parent")
    assert r.status_code == 400 and r.json()["code"] == "att_consent_required"
    assert answers(a, child)["rules"]["agreed"] is None
    ok(call("consents/record", **who, answers=yes, answered_by="Paula Parent"))
    assert answers(a, child)["rules"]["recorded_by"] == "Carla Coach, answered by Paula Parent"


def test_who_may_ask(club):
    a = club.admin
    text = publish(a, "Photos")
    yes = {str(text["id"]): True}
    call = caller(club.link())
    assert call("consents", group_id=club.chess, member_id=club.other).json()["code"] == "att_not_own_group"
    r = call("consents/record", group_id=club.u12, member_id=club.other, answers=yes)
    assert r.json()["code"] == "att_not_in_group_today"
    # left the group yesterday: still on yesterday's list, not marked there and not asked
    left = member(a, "Leo", "Left", groups=[{"group_id": club.u12, "role": "participant", "since": "2020-01-01",
                                             "until": iso(today() - timedelta(days=1))}])
    d = ok(call("session", **club.ref(today() - timedelta(days=1))))
    assert left in {p["member_id"] for p in d["people"]} and left not in d["consents_missing"]
    assert call("consents", group_id=club.u12, member_id=left).status_code == 400
    # helpers do not ask
    helper = member(a, "Hanna", "Helper", groups=[{"group_id": club.u12, "role": "helper", "since": "2020-01-01"}])
    helps = caller(club.link(helper))
    assert marked(club, helps) == set()
    assert helps("consents", group_id=club.u12, member_id=club.kid).json()["code"] == "att_no_consents"
    # switched off by the club
    assert not ok(a.patch("/api/v1/attendance/settings", json={"coach_consents": False}))["coach_consents"]
    assert marked(club, call) == set()
    r = call("consents/record", group_id=club.u12, member_id=club.kid, answers=yes)
    assert r.status_code == 403 and r.json()["code"] == "att_no_consents"
    assert answers(a, club.kid)["photos"]["agreed"] is None


def test_new_version_meanwhile(club):
    a = club.admin
    first = publish(a, "Photos")
    call = caller(club.link())
    who = {"group_id": club.u12, "member_id": club.adult}
    ok(call("consents/record", **who, answers={str(first["id"]): True}))
    second = publish(a, "Photos", topic="photos")
    assert club.adult in marked(club, call)
    assert call("consents/record", **who, answers={str(first["id"]): True}).status_code == 409
    ok(call("consents/record", **who, answers={str(second["id"]): True}))
    assert club.adult not in marked(club, call)
