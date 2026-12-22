"""Guided procedures: first set-up, welcoming a coach, a change of coach, a change of the board (app/guides/)."""

from datetime import date, timedelta

import pytest

from app import db
from app.dates import today
from app.guides.admin import daily
from app.guides.models import GuideRun
from app.models import MemberGroup

from .conftest import delete_member, make_client
from .test_facilities import SIGNATURE
from .test_roles import _account

API = "/api/v1"


def ahead(days: int) -> str:
    return (today() + timedelta(days=days)).isoformat()


class Club:
    def __init__(self, admin):
        self.http = admin
        self.gym = self.post("/groups", name="Gym")["id"]
        self.dance = self.post("/groups", name="Dance")["id"]

    def _ok(self, r):
        assert r.status_code == 200, r.text
        return r.json()

    def post(self, path, **body):
        return self._ok(self.http.post(API + path, json=body))

    def get(self, path):
        return self._ok(self.http.get(API + path))

    def patch(self, path, **body):
        return self._ok(self.http.patch(API + path, json=body))

    def refused(self, method, path, **body) -> str:
        r = self.http.request(method, API + path, json=body)
        assert 400 <= r.status_code < 500, r.text
        return r.json()["code"]

    def on(self, *modules):
        self.patch("/club/modules", **dict.fromkeys(modules, True))

    def member(self, first, *groups, **kw) -> int:
        rows = [{"group_id": g, "role": role, "since": ahead(-100)} for g, role in groups]
        return self.post("/members", first_name=first, last_name="Test", **{"joined_on": ahead(-400), **kw},
                         groups=rows)["id"]

    def spans(self, member, group) -> list[tuple[str, str, str | None]]:
        with db.session() as s:
            return [(g.role, g.since, g.until) for g in s.query(MemberGroup).filter_by(
                member_id=member, group_id=group).order_by(MemberGroup.since)]


@pytest.fixture
def club(admin) -> Club:
    return Club(admin)


def step(run, key) -> dict:
    return next(x for x in run["steps"] if x["key"] == key)


# --- first set-up ----------------------------------------------------------------------------------------------------

def test_setup_exists_once_and_follows_the_data(admin):
    run = admin.post(f"{API}/guides", json={"kind": "setup"}).json()
    assert admin.post(f"{API}/guides", json={"kind": "setup"}).json()["id"] == run["id"]
    assert {x["key"]: x["state"] for x in run["steps"]} == dict.fromkeys(
        ["file", "look", "modules", "letterhead", "structure", "members", "fees", "messages", "legal", "accounts",
         "backup"], "open")
    admin.patch(f"{API}/club/look", json={"name": "TSV Test"})
    admin.post(f"{API}/departments", json={"name": "Ball"})
    admin.post(f"{API}/members", json={"first_name": "A", "last_name": "B", "joined_on": "2026-01-01"})
    admin.patch(f"{API}/club/letterhead", json={"sender": "Street 1\n12345 Town"})
    _account(admin, "second", ["board"])
    run = admin.get(f"{API}/guides/{run['id']}").json()
    done = {x["key"] for x in run["steps"] if x["state"] == "done"}
    assert done == {"look", "letterhead", "structure", "members", "accounts"}
    assert all(x["auto"] for x in run["steps"] if x["key"] in done)
    assert step(run, "look")["detail"] == "Name: TSV Test"
    assert run["done"] == 5 and run["steps_total"] == 11


def test_fees_step_wants_the_creditor_only_with_direct_debit(club):
    run = club.post("/guides", kind="setup")["id"]
    club.post("/fees/rates", amount_cents=6000, valid_from="2026-01-01")
    fees = step(club.get(f"/guides/{run}"), "fees")
    assert fees["state"] == "open" and "missing" in fees["detail"]
    club.patch("/fees/settings", direct_debit=False)
    assert step(club.get(f"/guides/{run}"), "fees")["state"] == "done"


def test_steps_of_modules_switched_off_are_left_out(club):
    run = club.post("/guides", kind="setup")["id"]
    club.patch("/club/modules", fees=False)
    keys = [x["key"] for x in club.get(f"/guides/{run}")["steps"]]
    assert "fees" not in keys and "messages" in keys
    assert club.refused("PATCH", f"/guides/{run}/steps/fees", state="done") == "guide_unknown_step"


# --- ticking, finishing ----------------------------------------------------------------------------------------------

def test_tick_skip_open_and_finish(club):
    run = club.post("/guides", kind="board_change")["id"]
    got = step(club.patch(f"/guides/{run}/steps/register", state="done"), "register")
    assert got["state"] == "done" and not got["auto"] and got["by"] and got["on"] == today().isoformat()
    assert step(club.patch(f"/guides/{run}/steps/bank", state="skipped"), "bank")["state"] == "skipped"
    assert step(club.patch(f"/guides/{run}/steps/bank", state="open"), "bank")["state"] == "open"
    assert club.patch(f"/guides/{run}", finished=True)["finished_on"] == today().isoformat()
    assert club.refused("PATCH", f"/guides/{run}/steps/bank", state="done") == "guide_finished"
    assert club.patch(f"/guides/{run}", finished=False)["finished_on"] is None
    club._ok(club.http.delete(f"{API}/guides/{run}"))
    assert club.get("/guides")["items"] == []


def test_the_membership_role_guides_coaches_only(club):
    board = club.post("/guides", kind="board_change")["id"]
    kim = club.member("Kim")
    _, http = _account(club.http, "members", ["members"])
    assert http.get(f"{API}/guides").json() == {"kinds": ["coach_new", "coach_change"], "items": []}
    assert http.get(f"{API}/guides/{board}").status_code == 403
    assert http.delete(f"{API}/guides/{board}").status_code == 403
    for kind in ("setup", "board_change"):
        assert http.post(f"{API}/guides", json={"kind": kind}).status_code == 403
    run = http.post(f"{API}/guides", json={"kind": "coach_new", "joining": [kim]}).json()
    r = http.post(f"{API}/guides/{run['id']}/groups",
                  json={"groups": [{"group_id": club.gym}], "first_day": today().isoformat()})
    assert r.status_code == 200, r.text
    assert http.post(f"{API}/coaches", json={"member_id": kim}).status_code == 200


# --- a new coach -----------------------------------------------------------------------------------------------------

def test_new_coach_gets_groups_contact_and_link(club):
    kim = club.member("Kim", (club.gym, "participant"), email="kim@example.org")
    run = club.post("/guides", kind="coach_new", joining=[kim])
    assert [x["key"] for x in run["steps"]] == ["person", "groups", "link", "briefing"]
    assert step(run, "person")["state"] == "done" and step(run, "groups")["state"] == "open"
    run = club.post(f"/guides/{run['id']}/groups", first_day=today().isoformat(), contact=True,
                    groups=[{"group_id": club.gym}, {"group_id": club.dance, "role": "helper"}])
    assert step(run, "groups")["state"] == "done" and "Gym" in step(run, "groups")["detail"]
    # the participant's time ends the day before
    assert club.spans(kim, club.gym) == [("participant", ahead(-100), ahead(-1)), ("coach", ahead(0), None)]
    assert club.spans(kim, club.dance) == [("helper", ahead(0), None)]
    contacts = {g["id"]: g["contacts"] for g in club.get("/departments")["groups_without_department"]}
    assert contacts[club.gym]["own_contact_member_id"] == kim
    assert step(run, "link")["state"] == "open"
    club.post("/coaches", member_id=kim)
    assert step(club.get(f"/guides/{run['id']}"), "link")["state"] == "done"


def test_link_waits_for_the_first_day(club):
    kim = club.member("Kim")
    run = club.post("/guides", kind="coach_new", joining=[kim])["id"]
    link = step(club.post(f"/guides/{run}/groups", first_day=ahead(10), groups=[{"group_id": club.gym}]), "link")
    assert link["state"] == "waiting"
    assert club.refused("POST", "/coaches", member_id=kim) == "coach_not_candidate"


def test_groups_before_joining_the_club_are_refused(club):
    kim = club.member("Kim", joined_on=ahead(5))
    run = club.post("/guides", kind="coach_new", joining=[kim])["id"]
    body = {"groups": [{"group_id": club.gym}]}
    assert club.refused("POST", f"/guides/{run}/groups", first_day=ahead(4), **body) == "guide_first_day_early"
    assert club.refused("POST", f"/guides/{run}/groups", **body) == "guide_days_needed"
    club.post(f"/guides/{run}/groups", first_day=ahead(5), **body)


def test_proof_step_says_no_more_than_the_lead_check_and_a_block_holds(club):
    club.on("qualifications")
    club.patch("/qualifications/settings", lead_check="block")
    club.member("Child", (club.gym, "participant"), birth_date=ahead(-3000), joined_on=ahead(-200))
    kim = club.member("Kim")
    run = club.post("/guides", kind="coach_new", joining=[kim])
    assert [x["key"] for x in run["steps"]][1] == "proof" and step(run, "proof")["state"] == "open"
    body = {"first_day": ahead(0), "groups": [{"group_id": club.dance}, {"group_id": club.gym}]}
    assert club.refused("POST", f"/guides/{run['id']}/groups", **body) == "qual_lead_blocked"
    assert club.spans(kim, club.dance) == []  # all or nothing
    club.post("/qualifications/certificates", member_id=kim, kind="certificate", issued_on=ahead(-10),
              seen_on=ahead(0), seen_by="Anna", clear=True)
    assert step(club.get(f"/guides/{run['id']}"), "proof")["state"] == "done"
    club.post(f"/guides/{run['id']}/groups", **body)


def test_a_contact_person_already_there_stays(club):
    boss, kim = club.member("Boss"), club.member("Kim")
    club.patch(f"/groups/{club.gym}", contact_member_id=boss)
    run = club.post("/guides", kind="coach_new", joining=[kim])["id"]
    club.post(f"/guides/{run}/groups", first_day=ahead(0), contact=True, groups=[{"group_id": club.gym}])
    contacts = {g["id"]: g["contacts"] for g in club.get("/departments")["groups_without_department"]}
    assert contacts[club.gym]["own_contact_member_id"] == boss


def test_groups_led_before_do_not_count_for_a_new_coach(club):
    kim = club.member("Kim", (club.gym, "helper"))
    run = club.post("/guides", kind="coach_new", joining=[kim])
    assert step(run, "groups")["state"] == "open" and "Gym" in step(run, "groups")["detail"]


# --- a change of coach -----------------------------------------------------------------------------------------------

def test_handover_moves_lead_contact_and_link(club):
    old = club.member("Olga", (club.gym, "coach"), (club.dance, "coach"))
    new = club.member("Nils", (club.gym, "helper"))
    club.patch(f"/groups/{club.gym}", contact_member_id=old, deputy_member_id=new)
    club.post("/coaches", member_id=old)
    run = club.post("/guides", kind="coach_change", leaving=[old], joining=[new])
    assert [x["name"] for x in run["leads"]] == ["Dance", "Gym"]
    run = club.post(f"/guides/{run['id']}/groups", groups=[{"group_id": club.gym}], last_day=ahead(6),
                    first_day=ahead(7), afterwards="participant", contact=True)
    assert club.spans(old, club.gym) == [("coach", ahead(-100), ahead(6)), ("participant", ahead(7), None)]
    assert club.spans(new, club.gym) == [("helper", ahead(-100), ahead(6)), ("coach", ahead(7), None)]
    gym = next(g for g in club.get("/departments")["groups_without_department"] if g["id"] == club.gym)["contacts"]
    assert (gym["own_contact_member_id"], gym["own_deputy_member_id"]) == (new, None)
    assert [x["name"] for x in run["leads"]] == ["Dance"]  # what is left to hand over
    assert step(run, "handover")["state"] == "done" and step(run, "contacts")["state"] == "done"
    old_link = step(run, "old_link")
    assert old_link["state"] == "done" and "other groups" in old_link["detail"]
    # the second group later, in the same run
    run = club.post(f"/guides/{run['id']}/groups", groups=[{"group_id": club.dance}], last_day=ahead(6),
                    first_day=ahead(7))
    assert run["leads"] == [] and step(run, "old_link")["state"] == "open"
    link = next(r for r in club.get("/coaches")["items"] if r["member_id"] == old)["link"]
    club._ok(club.http.delete(f"{API}/coaches/links/{link['id']}"))
    assert step(club.get(f"/guides/{run['id']}"), "old_link")["state"] == "done"


def test_handover_to_nobody_yet_then_a_successor(club):
    old = club.member("Olga", (club.gym, "coach"))
    new = club.member("Nils")
    run = club.post("/guides", kind="coach_change", leaving=[old])
    assert not {"proof", "pay", "link"} & {x["key"] for x in run["steps"]}
    run = club._ok(club.http.put(f"{API}/guides/{run['id']}/people", json={"leaving": [old], "joining": [new]}))
    assert step(run, "link")
    run = club._ok(club.http.put(f"{API}/guides/{run['id']}/people", json={"leaving": [old]}))
    club.post(f"/guides/{run['id']}/groups", groups=[{"group_id": club.gym}], last_day=ahead(0))
    assert club.spans(old, club.gym) == [("coach", ahead(-100), ahead(0))]
    people = f"{API}/guides/{run['id']}/people"
    # the leaving person stays; the successor can still be added and gets the groups given up in this run
    assert club.http.put(people, json={"leaving": [new]}).json()["code"] == "guide_people_fixed"
    run = club._ok(club.http.put(people, json={"leaving": [old], "joining": [new]}))
    assert not run["people_fixed"] and step(run, "handover")["state"] == "open" and step(run, "link")
    assert [(x["name"], x["last_day"], x["first_day"]) for x in run["given"]] == [("Gym", ahead(0), None)]
    run = club.post(f"/guides/{run['id']}/groups", groups=[{"group_id": club.gym}], last_day=ahead(0),
                    first_day=ahead(3))
    assert club.spans(new, club.gym) == [("coach", ahead(3), None)] and step(run, "handover")["state"] == "done"
    assert run["people_fixed"]
    assert club.http.put(people, json={"leaving": [old]}).json()["code"] == "guide_people_fixed"


def test_days_of_a_handover_are_corrected_in_the_run(club):
    old, new = club.member("Olga", (club.gym, "coach")), club.member("Nils", (club.gym, "participant"))
    run = club.post("/guides", kind="coach_change", leaving=[old], joining=[new])["id"]
    for last, first, afterwards in ((5, 6, "participant"), (9, 12, "helper"), (4, 5, "participant"), (3, 4, "none")):
        club.post(f"/guides/{run}/groups", groups=[{"group_id": club.gym}], last_day=ahead(last),
                  first_day=ahead(first), afterwards=afterwards)
        then = [] if afterwards == "none" else [(afterwards, ahead(last + 1), None)]
        assert club.spans(old, club.gym) == [("coach", ahead(-100), ahead(last)), *then]
        assert club.spans(new, club.gym) == [("participant", ahead(-100), ahead(first - 1)),
                                             ("coach", ahead(first), None)]
        assert step(club.get(f"/guides/{run}"), "handover")["state"] == "done"


def test_handover_moves_a_planned_end_and_keeps_a_planned_time_as_participant(club):
    old = club.post("/members", first_name="Olga", last_name="Test", joined_on=ahead(-400), groups=[
        {"group_id": club.gym, "role": "coach", "since": ahead(-50), "until": ahead(5)},
        {"group_id": club.gym, "role": "participant", "since": ahead(6)}])["id"]
    run = club.post("/guides", kind="coach_change", leaving=[old])["id"]
    club.post(f"/guides/{run}/groups", groups=[{"group_id": club.gym}], last_day=ahead(9))
    assert club.spans(old, club.gym) == [("coach", ahead(-50), ahead(9)), ("participant", ahead(10), None)]


def test_afterwards_does_not_take_over_the_end_of_a_planned_time(club):
    old = club.post("/members", first_name="Olga", last_name="Test", joined_on=ahead(-400), groups=[
        {"group_id": club.gym, "role": "coach", "since": ahead(-50), "until": ahead(5)},
        {"group_id": club.gym, "role": "participant", "since": ahead(6), "until": ahead(40)}])["id"]
    run = club.post("/guides", kind="coach_change", leaving=[old])["id"]
    club.post(f"/guides/{run}/groups", groups=[{"group_id": club.gym}], last_day=ahead(9), afterwards="helper")
    assert club.spans(old, club.gym) == [("coach", ahead(-50), ahead(9)), ("helper", ahead(10), None)]


def test_days_changed_on_the_members_page_can_still_be_corrected(club):
    old, new = club.member("Olga", (club.gym, "coach")), club.member("Nils", (club.gym, "participant"))
    run = club.post("/guides", kind="coach_change", leaving=[old], joining=[new])["id"]
    body = {"groups": [{"group_id": club.gym}], "afterwards": "helper"}
    club.post(f"/guides/{run}/groups", **body, last_day=ahead(5), first_day=ahead(6))
    for who, days in ((old, 20), (new, 21)):
        rows = [{k: g[k] for k in ("id", "group_id", "role", "since", "until")}
                for g in club.get(f"/members/{who}")["groups"]]
        first, second = sorted(rows, key=lambda x: x["since"])
        first["until"], second["since"] = ahead(days), ahead(days + 1)
        club.patch(f"/members/{who}", groups=[first, second])
    club.post(f"/guides/{run}/groups", **body, last_day=ahead(8), first_day=ahead(9))
    assert club.spans(old, club.gym) == [("coach", ahead(-100), ahead(8)), ("helper", ahead(9), None)]
    assert club.spans(new, club.gym) == [("participant", ahead(-100), ahead(8)), ("coach", ahead(9), None)]


def test_a_correction_gives_an_earlier_time_only_the_end_it_had(club):
    old = club.member("Olga", (club.gym, "coach"))
    new = club.post("/members", first_name="Nils", last_name="Test", joined_on=ahead(-400), groups=[
        {"group_id": club.gym, "role": "participant", "since": ahead(-50), "until": ahead(2)}])["id"]
    run = club.post("/guides", kind="coach_change", leaving=[old], joining=[new])["id"]
    for first, end in ((3, 2), (10, 2), (2, 1), (10, 2)):
        club.post(f"/guides/{run}/groups", groups=[{"group_id": club.gym}], last_day=ahead(first - 1),
                  first_day=ahead(first))
        assert club.spans(new, club.gym) == [("participant", ahead(-50), ahead(end)), ("coach", ahead(first), None)]


def test_a_correction_keeps_a_lead_that_was_there_before(club):
    old, new = club.member("Olga", (club.gym, "coach")), club.member("Nils", (club.gym, "coach"))
    run = club.post("/guides", kind="coach_change", leaving=[old], joining=[new])["id"]
    for last in (5, 9):
        club.post(f"/guides/{run}/groups", groups=[{"group_id": club.gym}], last_day=ahead(last),
                  first_day=ahead(last + 1))
        assert club.spans(new, club.gym) == [("coach", ahead(-100), None)]


def test_a_successor_who_is_deleted_can_be_replaced(club):
    old, a, b = club.member("Olga", (club.gym, "coach")), club.member("A"), club.member("B")
    run = club.post("/guides", kind="coach_change", leaving=[old], joining=[a])["id"]
    body = {"groups": [{"group_id": club.gym}], "last_day": ahead(5), "first_day": ahead(6)}
    club.post(f"/guides/{run}/groups", **body)
    assert delete_member(club.http, a).status_code == 200
    after = club.get(f"/guides/{run}")
    assert not after["people_fixed"] and after["given"][0]["first_day"] is None
    after = club._ok(club.http.put(f"{API}/guides/{run}/people", json={"leaving": [old], "joining": [b]}))
    assert step(after, "handover")["state"] == "open"
    assert step(club.post(f"/guides/{run}/groups", **body), "handover")["state"] == "done"
    assert club.spans(b, club.gym) == [("coach", ahead(6), None)]


def test_a_finished_run_with_its_last_day_ahead_keeps_the_group(club):
    old, a, b = club.member("Olga", (club.gym, "coach")), club.member("A"), club.member("B")
    one = club.post("/guides", kind="coach_change", leaving=[old], joining=[a])["id"]
    body = {"groups": [{"group_id": club.gym}], "last_day": ahead(5), "first_day": ahead(6)}
    club.post(f"/guides/{one}/groups", **body)
    club.patch(f"/guides/{one}", finished=True)
    two = club.post("/guides", kind="coach_change", leaving=[old], joining=[b])
    assert two["leads"] == [] and "another procedure" in step(two, "handover")["detail"]
    assert club.refused("POST", f"/guides/{two['id']}/groups", **body) == "guide_given_elsewhere"
    # leading it again without an end: it can go to somebody else
    row = next(g for g in club.get(f"/members/{old}")["groups"])
    club.patch(f"/members/{old}", groups=[{"id": row["id"], "group_id": club.gym, "role": "coach",
                                           "since": row["since"]}])
    assert [x["name"] for x in club.get(f"/guides/{two['id']}")["leads"]] == ["Gym"]


def test_a_group_is_handed_over_in_one_run_only(club):
    old, a, b = club.member("Olga", (club.gym, "coach"), (club.dance, "coach")), club.member("A"), club.member("B")
    one, two = (club.post("/guides", kind="coach_change", leaving=[old], joining=[x])["id"] for x in (a, b))
    body = {"groups": [{"group_id": club.gym}], "last_day": ahead(5), "first_day": ahead(6)}
    club.post(f"/guides/{one}/groups", **body)
    assert [x["name"] for x in club.get(f"/guides/{two}")["leads"]] == ["Dance"]
    assert club.refused("POST", f"/guides/{two}/groups", **body) == "guide_given_elsewhere"


def test_nobody_leads_or_joins_after_leaving_the_club(club):
    old = club.member("Olga", (club.gym, "coach"), left_on=ahead(10))
    new = club.member("Nils", left_on=ahead(20))
    run = club.post("/guides", kind="coach_change", leaving=[old], joining=[new])
    assert run["leaving"][0]["left_on"] == ahead(10)
    url, groups = f"/guides/{run['id']}/groups", [{"group_id": club.gym}]
    for days in ({"last_day": ahead(11), "first_day": ahead(12)}, {"last_day": ahead(5), "first_day": ahead(21)},
                 {"last_day": ahead(10), "first_day": ahead(11), "afterwards": "participant"}):
        assert club.refused("POST", url, groups=groups, **days) == "guide_member_until"


def test_somebody_changing_sides_must_be_a_member(club):
    gone = club.member("Gone", left_on=ahead(-1))
    run = club.post("/guides", kind="board_change", leaving=[gone])["id"]
    r = club.http.put(f"{API}/guides/{run}/people", json={"joining": [gone]})
    assert r.json()["code"] == "guide_not_member"


def test_handover_checks(club):
    old, new = club.member("Olga", (club.gym, "coach")), club.member("Nils")
    gone = club.member("Gone", left_on=ahead(-1))
    assert club.refused("POST", "/guides", kind="coach_change", leaving=[new]) == "guide_leads_nothing"
    assert club.refused("POST", "/guides", kind="coach_change", joining=[new]) == "guide_people_needed"
    assert club.refused("POST", "/guides", kind="coach_change", leaving=[old], joining=[old]) == "guide_same_person"
    assert club.refused("POST", "/guides", kind="coach_change", leaving=[old], joining=[gone]) == "guide_not_member"
    assert club.refused("POST", "/guides", kind="coach_new", joining=[old, new]) == "guide_one_person"
    assert club.get("/guides")["items"] == []
    run = club.post("/guides", kind="coach_change", leaving=[old], joining=[new])["id"]
    days = {"last_day": ahead(0), "first_day": ahead(1)}
    assert club.refused("POST", f"/guides/{run}/groups", groups=[{"group_id": club.dance}], **days) == "guide_not_led"
    assert club.refused("POST", f"/guides/{run}/groups", groups=[{"group_id": club.gym}], last_day=ahead(-101),
                        first_day=ahead(1)) == "guide_last_day_early"


def test_who_leads_already_or_soon_is_not_doubled(club):
    """Overlapping days are allowed (both lead for a while), a planned start moves, a planned end goes."""
    old = club.member("Olga", (club.gym, "coach"))
    new = club.post("/members", first_name="Nils", last_name="Test", joined_on=ahead(-400), groups=[
        {"group_id": club.gym, "role": "participant", "since": ahead(-50), "until": ahead(3)},
        {"group_id": club.gym, "role": "coach", "since": ahead(20)},
        {"group_id": club.dance, "role": "coach", "since": ahead(-9), "until": ahead(30)}])["id"]
    run = club.post("/guides", kind="coach_change", leaving=[old], joining=[new])["id"]
    club.post(f"/guides/{run}/groups", groups=[{"group_id": club.gym}], last_day=ahead(14), first_day=ahead(1))
    assert club.spans(new, club.gym) == [("participant", ahead(-50), ahead(0)), ("coach", ahead(1), None)]
    again = club.post("/guides", kind="coach_new", joining=[new])["id"]
    club.post(f"/guides/{again}/groups", groups=[{"group_id": club.dance}], first_day=ahead(0))
    assert club.spans(new, club.dance) == [("coach", ahead(-9), None)]


def test_keys_still_out_keep_the_step_open(club):
    club.on("facilities")
    old = club.member("Olga", (club.gym, "coach"))
    key = club.post("/facilities/keys", number="K 7", doors="Hall")["id"]
    club.post(f"/facilities/keys/{key}/issue", member_id=old, signature=SIGNATURE)
    run = club.post("/guides", kind="coach_change", leaving=[old])["id"]
    back = step(club.get(f"/guides/{run}"), "return")
    assert back["state"] == "open" and "K 7" in back["detail"]
    issue = club.get(f"/facilities/keys/{key}")["issues"][0]["id"]
    club.post(f"/facilities/key-issues/{issue}/return", signature=SIGNATURE)
    assert step(club.get(f"/guides/{run}"), "return")["state"] == "done"


def test_details_only_for_who_may_see_them_but_everybody_ticks(club):
    """The membership role runs the change and ticks what others did, without reading keys or payments."""
    club.on("facilities", "coachpay")
    old = club.member("Olga", (club.gym, "coach"))
    key = club.post("/facilities/keys", number="K 7", doors="Hall")["id"]
    club.post(f"/facilities/keys/{key}/issue", member_id=old, signature=SIGNATURE)
    run = club.post("/guides", kind="coach_change", leaving=[old])["id"]
    _, other = _account(club.http, "members", ["members"])
    back = step(other.get(f"{API}/guides/{run}").json(), "return")
    assert (back["may"], back["detail"], back["state"]) == (False, "", "open")
    r = other.patch(f"{API}/guides/{run}/steps/return", json={"state": "done"})
    assert step(r.json(), "return")["state"] == "done"


def test_what_follows_the_handover_waits_for_it(club):
    old = club.member("Olga", (club.gym, "coach"))
    club.patch(f"/groups/{club.gym}", contact_member_id=old)
    club.post("/coaches", member_id=old)
    run = club.post("/guides", kind="coach_change", leaving=[old])
    assert {step(run, k)["state"] for k in ("contacts", "old_link")} == {"waiting"}
    run = club.post(f"/guides/{run['id']}/groups", groups=[{"group_id": club.gym}], last_day=ahead(-1))
    assert step(run, "contacts")["state"] == "open" and "Gym" in step(run, "contacts")["detail"]
    # the link is there but opens nothing
    assert step(run, "old_link")["state"] == "done" and "opens nothing" in step(run, "old_link")["detail"]


def test_the_old_link_says_what_it_still_opens(club):
    club.on("qualifications")
    old = club.member("Olga", (club.gym, "coach"))
    kind = club.post("/qualifications/types", name="Licence C")["id"]
    club.post("/qualifications/records", member_id=old, type_id=kind, obtained_on=ahead(-50))
    token = club.post("/coaches", member_id=old)["path"].split("#")[1]
    run = club.post("/guides", kind="coach_change", leaving=[old])["id"]
    run = club.post(f"/guides/{run}/groups", groups=[{"group_id": club.gym}], last_day=ahead(-1))
    start = club._ok(make_client().post(f"{API}/public/coach/start", json={"token": token}))
    assert start["qualifications"] and start["groups"] == []
    link = step(run, "old_link")
    assert link["state"] == "done" and "own qualifications" in link["detail"]


def test_the_old_link_step_is_there_with_any_module_the_link_opens(club):
    old = club.member("Olga", (club.gym, "coach"))
    run = club.post("/guides", kind="coach_change", leaving=[old])["id"]
    off = ("attendance", "competitions", "training", "facilities", "homepage", "coachpay", "workhours",
           "qualifications")
    for module in off:
        club.patch("/club/modules", **{**dict.fromkeys(off, False), module: True})
        assert step(club.get(f"/guides/{run}"), "old_link")


def test_leads_of_a_helper_say_so(club):
    old = club.member("Olga", (club.gym, "coach"))
    run = club.post("/guides", kind="coach_change", leaving=[old])["id"]
    run = club.post(f"/guides/{run}/groups", groups=[{"group_id": club.gym}], last_day=ahead(5), afterwards="helper")
    assert "Gym as helper (from" in step(run, "handover")["detail"]


def test_a_second_run_says_that_the_groups_go_elsewhere(club):
    old, a, b = club.member("Olga", (club.gym, "coach")), club.member("A"), club.member("B")
    one, two = (club.post("/guides", kind="coach_change", leaving=[old], joining=[x])["id"] for x in (a, b))
    club.post(f"/guides/{one}/groups", groups=[{"group_id": club.gym}], last_day=ahead(0), first_day=ahead(1))
    handover = step(club.get(f"/guides/{two}"), "handover")
    assert handover["state"] == "open" and "another procedure" in handover["detail"]


def test_proof_step_looks_at_the_groups_to_come(club):
    club.on("qualifications")
    club.member("Child", (club.gym, "participant"), birth_date=ahead(-3000), joined_on=ahead(-200))
    old, new = club.member("Olga", (club.gym, "coach")), club.member("Nils")
    proof = step(club.post("/guides", kind="coach_new", joining=[new]), "proof")
    assert proof["state"] == "open" and "once the person leads" in proof["detail"]
    change = club.post("/guides", kind="coach_change", leaving=[old], joining=[new])["id"]
    _, other = _account(club.http, "members", ["members"])
    proof = step(other.get(f"{API}/guides/{change}").json(), "proof")
    assert proof["state"] == "open" and "needed for groups" in proof["detail"] and "enters it" in proof["detail"]
    adults = club.post("/guides", kind="coach_new", joining=[new])["id"]
    run = club.post(f"/guides/{adults}/groups", groups=[{"group_id": club.dance}], first_day=ahead(9))
    assert step(run, "proof")["state"] == "done"  # adults only, also when it starts later


def test_proof_step_asks_a_helper_for_what_helpers_need(club):
    club.on("qualifications")
    club.patch("/qualifications/settings", coach_needs="certificate", helper_needs="declaration")
    club.member("Child", (club.gym, "participant"), birth_date=ahead(-3000), joined_on=ahead(-200))
    kim = club.member("Kim", (club.gym, "helper"))
    run = club.post("/guides", kind="coach_new", joining=[kim])["id"]
    assert step(club.get(f"/guides/{run}"), "proof")["state"] == "open"
    club.post("/qualifications/certificates", member_id=kim, kind="declaration", issued_on=ahead(-10),
              seen_on=ahead(0), seen_by="Anna", clear=True)
    assert step(club.get(f"/guides/{run}"), "proof")["state"] == "done"
    # nothing asked of coaches, but of helpers
    ann = club.member("Ann", (club.gym, "helper"))
    club.patch("/qualifications/settings", coach_needs="none", helper_needs="declaration")
    proof = step(club.post("/guides", kind="coach_new", joining=[ann]), "proof")
    assert proof["state"] == "open" and "needed for groups" in proof["detail"]


# --- a change of the board -------------------------------------------------------------------------------------------

def test_board_change_follows_offices_and_contacts(club):
    club.on("assembly")
    old, new = club.member("Olga"), club.member("Nils")
    body = club.post("/assembly/bodies", name="Board", kind="board")["id"]
    office = club.post("/assembly/offices", body_id=body, name="Chair", kind="chair")["id"]
    term = club.post("/assembly/terms", office_id=office, member_id=old, start_on=ahead(-300))["id"]
    club.patch("/club/contacts", contact_member_id=old)
    run = club.post("/guides", kind="board_change", leaving=[old], joining=[new])
    assert step(run, "offices")["detail"] == "Still in office: Olga Test. Not in office yet: Nils Test."
    assert "whole club" in step(run, "contacts")["detail"]
    club.post(f"/assembly/terms/{term}/end", ended_on=ahead(0), reason="resigned")  # the day of the election
    club.post("/assembly/terms", office_id=office, member_id=new, start_on=ahead(0))
    club.patch("/club/contacts", contact_member_id=new)
    run = club.get(f"/guides/{run['id']}")
    assert step(run, "offices")["state"] == "done" and step(run, "contacts")["state"] == "done"
    assert step(run, "accounts")["state"] == "open"  # never by itself: only people know whose account is whose


# --- forgetting ------------------------------------------------------------------------------------------------------

def test_deleted_members_leave_the_runs(club):
    a, b = club.member("A", (club.gym, "coach")), club.member("B")
    change = club.post("/guides", kind="coach_change", leaving=[a], joining=[b])["id"]
    club.post("/guides", kind="coach_new", joining=[b])
    board = club.post("/guides", kind="board_change", leaving=[a], joining=[b])["id"]
    assert delete_member(club.http, b).status_code == 200
    assert {x["id"] for x in club.get("/guides")["items"]} == {change, board}
    assert delete_member(club.http, a).status_code == 200
    items = club.get("/guides")["items"]
    assert [(x["id"], x["leaving"], x["joining"]) for x in items] == [(board, [], [])]


def test_archived_members_leave_the_runs(club):
    a, b = club.member("A", left_on=ahead(-5)), club.member("B")
    board = club.post("/guides", kind="board_change", leaving=[a], joining=[b])["id"]
    club.post(f"/members/{a}/archive")
    run = club.get(f"/guides/{board}")
    assert run["leaving"] == [] and [x["name"] for x in run["joining"]] == ["B Test"]


def test_old_runs_go_but_not_the_setup(club):
    setup = club.post("/guides", kind="setup")["id"]
    idle, finished, fresh = (club.post("/guides", kind="board_change")["id"] for _ in range(3))
    with db.session(write=True) as s:
        for r in s.query(GuideRun):
            r.updated_at = "2020-01-01T00:00:00+00:00"
        s.get(GuideRun, finished).finished_on = "2020-01-01"
        s.get(GuideRun, fresh).updated_at = today().isoformat()
        s.flush()
        daily(s, 10, date.fromisoformat(ahead(0)))
        assert idle and {r.id for r in s.query(GuideRun)} == {setup, fresh}
