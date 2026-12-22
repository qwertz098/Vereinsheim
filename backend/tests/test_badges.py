"""The Sports Badge: the pure rules (points, levels, ages, how long the swimming counts), entering through the
administration and the coach's link (own groups, this and the last year), the badges per year, the members' area, a
deleted and an archived member, the module's setting."""

from datetime import date, timedelta

import pytest
from sqlalchemy import func, select

from app import db
from app.badges import coach, core, rules
from app.badges.models import BdgAward, BdgResult, BdgSwim
from app.dates import today
from app.models import Member

from .conftest import delete_member, make_client
from .test_memberarea import API, MY, Club, born, code, enter, ok

# --- pure rules ------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize(("points", "level", "step"), [
    ((1, 1, 1, 1), "bronze", ("silver", 4)), ((2, 2, 2, 1), "bronze", ("silver", 1)),
    ((2, 2, 2, 2), "silver", ("gold", 3)), ((3, 3, 3, 1), "silver", ("gold", 1)),
    ((3, 3, 3, 2), "gold", None), ((3, 3, 3, 3), "gold", None),
    ((3, 3, 3, 0), None, ("bronze", 1)), ((3, 3, None, None), None, ("bronze", 2)),
    ((None,) * 4, None, ("bronze", 4))])
def test_levels_need_every_area(points, level, step):
    given = dict(zip(rules.AREAS, points, strict=True))
    assert rules.level(given) == level
    assert rules.next_step(given) == step


def test_the_best_try_of_an_area_counts():
    found = rules.best([("speed", 1), ("speed", 3), ("speed", 0), ("strength", 0)])
    assert found == {"endurance": None, "strength": 0, "speed": 3, "coordination": None}


def test_how_long_swimming_counts():
    assert rules.swim_until("2021-06-01", "1980-01-01") == 2025  # an adult: this year and four more
    assert rules.swim_until("2021-06-01", "2011-12-31") == 2028  # a child: until the year they turn 17
    assert rules.swim_until("2021-06-01", "2003-12-31") == 2025  # turned 18 in that year: an adult's
    assert rules.swim_until("2021-06-01", None) == 2025
    grown = "1980-01-01"
    assert rules.swim_state([], grown, 2026, True) == ("missing", None)
    assert rules.swim_state(["2021-06-01"], grown, 2025, True) == ("valid", 2025)
    assert rules.swim_state(["2021-06-01"], grown, 2026, True) == ("expired", 2025)
    assert rules.swim_state(["2025-06-01"], grown, 2026, False) == ("first", 2029)  # the first badge: same year
    assert rules.swim_state(["2025-06-01", "2026-01-02"], grown, 2026, False) == ("valid", 2030)
    assert rules.swim_state(["2027-01-02"], grown, 2026, True) == ("missing", None)  # not made yet then


# --- the administration ----------------------------------------------------------------------------------------------

class Badges(Club):
    def __init__(self, a):
        super().__init__(a)
        ok(a.patch(f"{API}/club/modules", json={"badges": True}))
        self.u12 = ok(a.post(f"{API}/groups", json={"name": "U12"}))["id"]
        self.kim = self.member("Kim", "Kid", born(10), contacts=[{"name": "Pat Kid", "email": "pat@example.org"}],
                               groups=self.within("participant"))
        self.coach = self.member("Carla", "Coach", "1990-05-01", groups=self.within("coach"))
        self.ada = self.member("Ada", "Alone", "1980-05-01")

    def within(self, role):
        return [{"group_id": self.u12, "role": role, "since": "2020-01-01"}]

    def result(self, member=None, area="speed", points=2, day=None, **kw):
        return self.a.post(f"{API}/badges/results", json={
            "member_id": member or self.kim, "area": area, "discipline": "Run", "result": "6.4 s", "points": points,
            "day": (day or today()).isoformat(), **kw})

    def swim(self, member=None, day=None):
        return self.a.post(f"{API}/badges/swims", json={"member_id": member or self.kim, "how": "25 m",
                                                        "day": (day or today()).isoformat()})

    def ask(self):
        token = ok(self.a.post(f"{API}/coaches", json={"member_id": self.coach}))["path"].partition("#")[2]
        c = make_client()
        c.headers["X-Vereinsheim-Site"] = "public"
        return lambda path, **kw: c.post(f"{API}/public/coach/{path}", json={"token": token, **kw})


@pytest.fixture
def club(admin) -> Badges:
    return Badges(admin)


def test_from_the_first_result_to_the_badge(club):
    seen = ok(club.result())
    assert (seen["level"], seen["next_level"], seen["next_points"], seen["swim"]) == (None, "bronze", 3, "missing")
    for area in ("endurance", "strength", "coordination"):
        seen = ok(club.result(area=area))
    assert (seen["level"], seen["total"], seen["ready"]) == ("silver", 8, False)
    seen = ok(club.swim())
    assert seen["ready"] and seen["swim"] == "valid" and seen["swim_until"] == today().year + 7  # turns 17
    row = next(a for a in seen["areas"] if a["area"] == "speed")["results"][0]
    seen = ok(club.result(id=row["id"], points=0))  # changed, not added
    assert seen["level"] is None and seen["next_points"] == 1
    assert ok(club.a.delete(f"{API}/badges/results/{row['id']}"))["areas"][2]["points"] is None
    ok(club.a.put(f"{API}/badges/awards", json={"member_id": club.kim, "year": today().year, "level": "bronze"}))
    seen = ok(club.a.put(f"{API}/badges/awards", json={"member_id": club.kim, "year": today().year, "level": "silver"}))
    assert seen["award"] == "silver" and len(seen["awards"]) == 1
    whole = ok(club.a.get(f"{API}/badges"))
    assert whole["counts"] == [{"year": today().year, "bronze": 0, "silver": 1, "gold": 0}]
    assert [x["name"] for x in whole["items"]] == ["Kim Kid"]
    assert [x["name"] for x in ok(club.a.get(f"{API}/badges", params={"group_id": club.u12}))["items"]] \
        == ["Carla Coach", "Kim Kid"]
    assert ok(club.a.delete(f"{API}/badges/awards/{seen['awards'][0]['id']}"))["award"] is None


def test_the_same_day_of_swimming_is_one_proof(club):
    ok(club.swim())
    seen = ok(club.swim())
    assert len(seen["swims"]) == 1
    assert ok(club.a.delete(f"{API}/badges/swims/{seen['swims'][0]['id']}"))["swim"] == "missing"


def test_what_cannot_be_entered(club):
    assert code(club.result(day=today() + timedelta(days=1))) == "bdg_day_future"
    assert club.result(points=4).status_code == 422
    assert club.result(area="chess").status_code == 422
    small = club.member("Sam", "Small", born(4), joined_on="2025-01-01")
    assert code(club.result(small)) == "bdg_too_young"
    assert code(club.a.put(f"{API}/badges/awards", json={
        "member_id": club.kim, "year": today().year + 1, "level": "gold"})) == "bdg_year_future"
    # a result of somebody else is not changed through another member
    row = ok(club.result())["areas"][2]["results"][0]["id"]
    assert club.result(club.ada, id=row).status_code == 404


def test_own_disciplines_come_back_as_suggestions(club):
    ok(club.result(discipline="Pogo stick"))
    listed = {x["area"]: x["names"] for x in ok(club.a.get(f"{API}/badges"))["suggestions"]}
    assert "Pogo stick" in listed["speed"] and "Pogo stick" not in listed["strength"]
    assert "25 m swimming" in listed["speed"]


# --- the coach's link ------------------------------------------------------------------------------------------------

def test_a_coach_enters_for_the_own_groups_only(club):
    ask = club.ask()
    assert ok(ask("start"))["badges"]
    assert [x["name"] for x in ok(ask("badges", group_id=club.u12))["items"]] == ["Carla Coach", "Kim Kid"]
    given = {"area": "speed", "discipline": "Run", "points": 1, "day": today().isoformat()}
    seen = ok(ask("badges/result", member_id=club.kim, **given))
    row = seen["areas"][2]["results"][0]["id"]
    assert code(ask("badges/result", member_id=club.ada, **given)) == "bdg_not_own_group"
    assert code(ask("badges", group_id=club.u12 + 99)) == "bdg_not_own_group"
    foreign = ok(club.result(club.ada))["areas"][2]["results"][0]["id"]
    assert code(ask("badges/result/delete", id=foreign)) == "bdg_not_own_group"
    assert ask("badges/result", member_id=club.kim, id=foreign, **given).status_code in (403, 404)
    old = today().replace(year=today().year - 2, day=1)
    assert code(ask("badges/result", member_id=club.kim, **{**given, "day": old.isoformat()})) == "bdg_day_link"
    ok(ask("badges/swim", member_id=club.kim, day=today().isoformat(), how="25 m"))
    assert ok(ask("badges/result/delete", id=row))["areas"][2]["points"] is None


def test_an_old_result_is_not_moved_into_this_year_through_the_link(club):
    ask = club.ask()
    old = ok(club.result(day=today().replace(year=today().year - 2, day=1)))["areas"][2]["results"][0]["id"]
    assert code(ask("badges/result", id=old, member_id=club.kim, area="speed", discipline="Run", points=3,
                    day=today().isoformat())) == "bdg_day_link"


def test_the_club_can_keep_the_entering_to_itself(club):
    ask = club.ask()
    ok(club.a.patch(f"{API}/badges/settings", json={"coach_entries": False}))
    assert not ok(ask("start"))["badges"]
    assert code(ask("badges", group_id=club.u12)) == "link_invalid"


# --- members, archive, deletion --------------------------------------------------------------------------------------

def test_a_parent_sees_the_child_and_nobody_else(club):
    parent = enter(club.token(next(r for r in club.rows()["items"] if r["name"] == "Pat Kid")["key"]))

    def parts():
        return ok(parent.get(f"{MY}/start"))["parts"]

    assert "badges" not in parts()  # nothing entered yet: no empty page
    ok(club.result())
    ok(club.result(club.ada))
    assert "badges" in parts()
    assert ok(parent.get(f"{MY}/badges/{club.kim}"))["total"] == 2
    assert parent.get(f"{MY}/badges/{club.ada}").status_code == 404


def test_an_archived_member_is_hidden_and_stays_as_it_is(club):
    row = ok(club.result())["areas"][2]["results"][0]["id"]
    with db.session(write=True) as s:
        s.get(Member, club.kim).archived_on = today().isoformat()
    assert ok(club.a.get(f"{API}/badges"))["items"] == []
    assert code(club.a.get(f"{API}/badges/people/{club.kim}")) == "member_archived"
    assert code(club.result()) == "member_archived" and code(club.swim()) == "member_archived"
    assert code(club.a.delete(f"{API}/badges/results/{row}")) == "member_archived"


def test_in_january_the_last_year_can_still_be_entered_through_the_link(club, monkeypatch):
    january = date(today().year + 1, 1, 1)
    ask = club.ask()
    monkeypatch.setattr(coach, "today", lambda: january)
    monkeypatch.setattr(core, "today", lambda: january)
    given = {"member_id": club.kim, "area": "speed", "discipline": "Run", "points": 1}
    seen = ok(ask("badges/result", **given, day=(january - timedelta(days=1)).isoformat()))
    assert seen["year"] == january.year - 1 and seen["total"] == 1
    assert ok(ask("badges", group_id=club.u12))["year"] == january.year
    old = date(january.year - 2, 12, 31).isoformat()
    assert code(ask("badges/result", **given, day=old)) == "bdg_day_link"


def test_everything_goes_with_a_deleted_member(club):
    ok(club.result(day=today() - timedelta(days=1)))
    ok(club.swim())
    ok(club.a.put(f"{API}/badges/awards", json={"member_id": club.kim, "year": today().year, "level": "gold"}))
    delete_member(club.a, club.kim)
    with db.session() as s:
        assert [s.scalar(select(func.count()).select_from(t)) for t in (BdgResult, BdgSwim, BdgAward)] == [0, 0, 0]
