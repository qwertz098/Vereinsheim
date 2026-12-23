"""Members' area: the pure rules (ages, one parent behind several contacts), then through the API as a browser uses it:
the personal link, a link that works once, login and password, the sign-in link by e-mail; who sees whom (own data from
an age, children under 18, nobody else) and that it ends by itself; blocking, new links, ways switched off; the
administration's list and invitations; that no token is stored; that nothing opens the administration."""

import re
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import select

from app import config, db, outbox, worker
from app.commands import CommandError
from app.dates import end_of_day, today
from app.memberarea import access, pages, rules
from app.memberarea.models import MaAccount, MaSession
from app.models import AuditLog, Member, Message, MessageRecipient, PersonalLink

from .conftest import delete_member, make_client

API = "/api/v1"
MY = f"{API}/public/my"
PW = "long enough pass"


def ok(r, status=200):
    assert r.status_code == status, r.text
    return r.json()


def code(r) -> str:
    assert r.status_code >= 400, r.text
    return r.json()["code"]


def born(years: int) -> str:
    """Birth date of somebody who turned `years` this month."""
    day = today()
    return date(day.year - years, day.month, min(day.day, 28)).isoformat()


class FakeSmtp:
    sent: list = []

    def __init__(self, cfg, password):
        pass

    def send_message(self, msg):
        FakeSmtp.sent.append(msg)

    def quit(self):
        pass


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    FakeSmtp.sent = []
    monkeypatch.setattr(outbox, "smtp_connect", FakeSmtp)
    monkeypatch.setattr(worker, "THROTTLE_SCALE", 0.0)
    monkeypatch.setenv("VH_PUBLIC_URL", "https://verein.example")
    config.settings.cache_clear()
    yield
    assert worker.wait(10)


class Club:
    def __init__(self, a):
        self.a = a
        ok(a.patch(f"{API}/club/modules", json={"memberarea": True}))

    def member(self, first, last, birth, email="", contacts=(), **more) -> int:
        return ok(self.a.post(f"{API}/members", json={
            "first_name": first, "last_name": last, "birth_date": birth, "joined_on": "2020-01-01", "email": email,
            "contacts": [{"kind": "guardian", **c} for c in contacts], **more}))["id"]

    def settings(self, **change):
        return ok(self.a.patch(f"{API}/memberarea/settings", json=change))

    def archive(self, member_id: int) -> None:
        ok(self.a.patch(f"{API}/members/{member_id}", json={"left_on": "2021-01-01"}))
        ok(self.a.post(f"{API}/members/{member_id}/archive", json={}))

    def rows(self, **query):
        return ok(self.a.get(f"{API}/memberarea/access", params=query))

    def row(self, name):
        return next(r for r in self.rows(limit=200)["items"] if r["name"] == name)

    def link(self, key) -> dict:
        return ok(self.a.post(f"{API}/memberarea/link", json={"key": key}))

    def token(self, key) -> str:
        return self.link(key)["path"].partition("#")[2].removeprefix("once=")

    def mail(self):
        ok(self.a.patch(f"{API}/messages/settings", json={
            "smtp_host": "mail.example.org", "smtp_user": "verein", "smtp_password": "pw-123456",
            "sender_address": "verein@example.org"}))


@pytest.fixture
def club(admin) -> Club:
    return Club(admin)


def browser():
    c = make_client()
    c.headers["X-Vereinsheim"] = "1"
    c.headers["X-Vereinsheim-Site"] = "public"
    return c


def enter(token):
    c = browser()
    ok(c.post(f"{MY}/open", json={"token": token}))
    return c


def people(c) -> list[str]:
    return [p["first_name"] for p in ok(c.get(f"{MY}/start"))["people"]]


def mailed_links() -> list[str]:
    assert worker.wait(10)
    return [m for msg in FakeSmtp.sent
            for m in re.findall(r"https://verein\.example/my#(\S+)", msg.get_body(("plain",)).get_content())]


# --- pure rules ------------------------------------------------------------------------------------------------------

def test_ages_at_the_birthday():
    day = date(2026, 12, 22)
    assert rules.minor("2008-12-23", day) and not rules.minor("2008-12-22", day)
    assert rules.grown_up("2008-12-22", day) and not rules.grown_up("2008-12-23", day)
    assert rules.old_enough("2012-12-22", day, 14) and not rules.old_enough("2012-12-23", day, 14)
    # without a birth date: the own access works, but nobody else sees the data as a parent
    assert rules.old_enough(None, day, 14) and not rules.minor(None, day)


def test_one_parent_is_one_person_two_parents_are_two():
    def g(i, child, name, email="", family=None):
        return rules.Guardian(i, child, name, email, family)
    same = rules.people([g(1, 10, "Eva Muster", "eva@x.de"), g(2, 11, "eva  muster", "EVA@x.de")])
    assert [sorted(x.contact_id for x in p) for p in same] == [[1, 2]]
    by_family = rules.people([g(1, 10, "Eva Muster", "", 5), g(2, 11, "Eva Muster", "", 5)])
    assert len(by_family) == 1
    # the same mailbox, two names; the same name, nothing else in common
    assert len(rules.people([g(1, 10, "Eva Muster", "f@x.de"), g(2, 10, "Uwe Muster", "f@x.de")])) == 2
    assert len(rules.people([g(1, 10, "Eva Muster"), g(2, 11, "Eva Muster")])) == 2


# --- the personal link -----------------------------------------------------------------------------------------------

def test_the_personal_link_opens_the_own_data_again_and_again(club):
    mara = club.member("Mara", "Muster", born(40), "mara@example.org", street="Weg 1", notes="secret note")
    other = club.member("Otto", "Other", born(50))
    made = club.link(f"m{mara}")
    assert made["path"].startswith("/my#") and not made["once"] and made["name"] == "Mara Muster"
    token = made["path"].partition("#")[2]
    for _ in range(2):
        c = enter(token)
        start = ok(c.get(f"{MY}/start"))
        assert start["first_name"] == "Mara" and [p["me"] for p in start["people"]] == [True]
        r = c.get(f"{MY}/people/{mara}")
        assert ok(r)["street"] == "Weg 1" and "secret" not in r.text and "iban" not in r.text.lower()
        assert code(c.get(f"{MY}/people/{other}")) == code(c.get(f"{MY}/people/999999")) == "not_found"
    row = club.row("Mara Muster")
    assert row["state"] == "active" and row["last_used_at"]
    with db.session() as s:
        link = s.scalar(select(PersonalLink).where(PersonalLink.kind == "member"))
        assert token not in (link.token_hash, link.label)
        assert {a.actor.split(":")[0] for a in s.scalars(select(AuditLog).where(AuditLog.command == "my_sign_in"))} == \
            {"member"}


def test_a_new_link_stops_the_old_one_and_signs_its_devices_out(club):
    key = f"m{club.member('Mara', 'Muster', born(40))}"
    first = club.token(key)
    old = enter(first)
    new = enter(club.token(key))
    assert code(old.get(f"{MY}/start")) == "ma_sign_in"
    assert code(browser().post(f"{MY}/open", json={"token": first})) == "link_invalid"
    assert people(new) == ["Mara"]


def test_guessed_links_are_slowed_down(club):
    c = browser()
    codes = {c.post(f"{MY}/open", json={"token": f"{i:043d}"}).status_code for i in range(80)}
    assert codes == {404, 429}


def test_links_of_other_kinds_do_not_open_the_area(club):
    mara = club.member("Mara", "Muster", born(40))
    ok(club.a.patch(f"{API}/club/modules", json={"workhours": True}))
    helper = ok(club.a.post(f"{API}/workhours/links", json={"member_ids": [mara]}))["items"][0]["path"].split("#")[1]
    assert code(browser().post(f"{MY}/open", json={"token": helper})) == "link_invalid"


# --- children and parents --------------------------------------------------------------------------------------------

EVA = {"name": "Eva Klein", "email": "eva@example.org"}


def test_a_parent_who_is_no_member_sees_all_their_children(club):
    kim = club.member("Kim", "Klein", born(9), contacts=[EVA, {"name": "Uwe Klein"}])
    club.member("Lea", "Klein", born(12), contacts=[EVA])
    club.member("Max", "Fremd", born(12), contacts=[{"name": "Eva Klein"}])  # another Eva: nothing ties them
    rows = [r for r in club.rows(limit=200)["items"] if r["name"] == "Eva Klein"]
    assert sorted(r["children"] for r in rows) == [["Kim", "Lea"], ["Max"]]
    eva = next(r for r in rows if len(r["children"]) == 2)
    assert eva["guardian"] and eva["member_id"] == kim
    c = enter(club.token(eva["key"]))
    assert people(c) == ["Kim", "Lea"]
    assert ok(c.get(f"{MY}/people/{kim}"))["contacts"][0]["name"] == "Eva Klein"


def test_a_parent_who_is_a_member_has_one_access_for_everything(club):
    club.member("Eva", "Klein", born(41), "eva@example.org")
    club.member("Kim", "Klein", born(9), contacts=[EVA])
    rows = club.rows(limit=200)["items"]
    assert [(r["name"], r["children"]) for r in rows] == [("Eva Klein", ["Kim"])]
    assert people(enter(club.token(rows[0]["key"]))) == ["Eva", "Kim"]


def test_the_family_payer_sees_the_children_but_no_grown_up(club):
    dad = club.member("Udo", "Gross", born(45))
    kids = [club.member("Pia", "Gross", born(10)), club.member("Tom", "Gross", born(19))]
    partner = club.member("Ina", "Gross", born(44))
    ok(club.a.post(f"{API}/families", json={"name": "Gross", "member_ids": [dad, *kids, partner],
                                            "payer_member_id": dad}))
    c = enter(club.token(f"m{dad}"))
    assert people(c) == ["Udo", "Pia"]
    for other in (kids[1], partner):
        assert code(c.get(f"{MY}/people/{other}")) == "not_found"
    assert people(enter(club.token(f"m{partner}"))) == ["Ina"]  # not the payer, not a contact


def test_access_by_age(club):
    club.member("Jan", "Jung", born(13), contacts=[{"name": "Vera Jung"}])
    club.member("Tia", "Teen", born(14), contacts=[{"name": "Vera Teen"}])
    names = {r["name"] for r in club.rows(limit=200)["items"]}
    assert "Jan Jung" not in names and {"Tia Teen", "Vera Teen", "Vera Jung"} <= names
    club.settings(min_age=16)
    names = {r["name"] for r in club.rows(limit=200)["items"]}
    assert "Tia Teen" not in names
    club.settings(min_age=12)
    assert club.row("Jan Jung")["state"] == "none"


def test_at_18_the_parents_access_ends_by_itself(club):
    kim = club.member("Kim", "Klein", born(17), contacts=[EVA])
    c = enter(club.token(club.row("Eva Klein")["key"]))
    assert people(c) == ["Kim"]
    ok(club.a.patch(f"{API}/members/{kim}", json={"birth_date": born(18)}))
    assert code(c.get(f"{MY}/people/{kim}")) == "ma_nothing_to_see"
    assert c.get(f"{MY}/start").status_code == 401
    assert "Eva Klein" not in {r["name"] for r in club.rows(limit=200)["items"]}


def test_a_contact_taken_out_loses_the_child(club):
    kim = club.member("Kim", "Klein", born(9), contacts=[EVA, {"name": "Uwe Klein"}])
    c = enter(club.token(club.row("Uwe Klein")["key"]))
    contacts = ok(club.a.get(f"{API}/members/{kim}"))["contacts"]
    keep = [{k: x[k] for k in ("id", "kind", "name", "email")} for x in contacts if x["name"] != "Uwe Klein"]
    ok(club.a.patch(f"{API}/members/{kim}", json={"contacts": keep}))
    assert code(c.get(f"{MY}/people/{kim}")) == "ma_nothing_to_see"
    assert "Uwe Klein" not in {x["name"] for x in club.rows(limit=200)["items"]}


def test_leaving_archiving_and_deleting_end_the_access(club):
    mara = club.member("Mara", "Muster", born(40))
    c = enter(club.token(f"m{mara}"))
    ok(club.a.patch(f"{API}/members/{mara}", json={"left_on": "2021-01-01"}))
    assert code(c.get(f"{MY}/start")) == "ma_nothing_to_see"
    ok(club.a.post(f"{API}/members/{mara}/archive", json={}))
    with db.session() as s:
        assert s.scalar(select(MaAccount)) is None
        assert all(x.revoked_at for x in s.scalars(select(PersonalLink).where(PersonalLink.kind == "member")))
    otto = club.member("Otto", "Other", born(50))
    enter(club.token(f"m{otto}"))
    ok(delete_member(club.a, otto))
    with db.session() as s:
        assert s.get(Member, otto) is None and s.scalar(select(MaAccount)) is None


# --- login and password ----------------------------------------------------------------------------------------------

def choose(c, login, new=PW, **more):
    return c.put(f"{MY}/access", json={"login": login, "new_password": new, **more})


def test_choosing_a_password_and_signing_in_with_it(club):
    mara = club.member("Mara", "Muster", born(40), "mara@example.org")
    c = enter(club.token(f"m{mara}"))
    mine = ok(c.get(f"{MY}/access"))
    assert mine["login"] == "mara@example.org" and not mine["password"] and mine["via"] == "link" and mine["link_until"]
    assert code(choose(c, "mara", "short")) == "weak_password"
    assert code(choose(c, "somebody@example.org")) == "ma_login_foreign"
    assert ok(choose(c, "Mara"))["password"]
    d = browser()
    assert code(d.post(f"{MY}/login", json={"login": "mara", "password": "wrong pass"})) == "ma_bad_login"
    assert code(d.post(f"{MY}/login", json={"login": "nobody", "password": PW})) == "ma_bad_login"
    r = d.post(f"{MY}/login", json={"login": "MARA", "password": PW})
    cookie = r.headers["set-cookie"].lower()
    assert ok(r) == {"first_name": "Mara"}
    assert "httponly" in cookie and "samesite=strict" in cookie and "max-age" not in cookie
    assert "max-age" in d.post(f"{MY}/login", json={"login": "mara", "password": PW, "stay": True}).headers[
        "set-cookie"].lower()
    assert people(d) == ["Mara"]
    # another password: only with the old one; other devices with the old password are out, the link's stays
    assert code(choose(d, "mara", "another good pass")) == "ma_old_password"
    assert code(choose(d, "mara", "another good pass", old_password="wrong pass")) == "wrong_password"
    e = browser()
    ok(e.post(f"{MY}/login", json={"login": "mara", "password": PW}))
    ok(choose(d, "mara", "another good pass", old_password=PW))
    assert code(e.get(f"{MY}/start")) == "ma_sign_in"
    assert people(c) == people(d) == ["Mara"]
    ok(d.post(f"{MY}/logout", json={}))
    assert code(d.get(f"{MY}/start")) == "ma_sign_in"


def test_a_sign_in_name_belongs_to_one_person(club):
    a = enter(club.token(f"m{club.member('Mara', 'Muster', born(40))}"))
    b = enter(club.token(f"m{club.member('Otto', 'Other', born(40))}"))
    ok(choose(a, "sunny"))
    assert code(choose(b, "SUNNY")) == "ma_login_taken"


def test_wrong_passwords_lock_the_login_for_a_while(club):
    ok(choose(enter(club.token(f"m{club.member('Mara', 'Muster', born(40))}")), "mara"))
    c = browser()
    for _ in range(30):
        r = c.post(f"{MY}/login", json={"login": "mara", "password": "wrong pass"})
        if r.status_code == 429:
            break
    assert code(r) == "too_many_attempts"
    assert code(c.post(f"{MY}/login", json={"login": "mara", "password": PW})) == "too_many_attempts"


def test_signing_out_the_other_devices(club):
    token = club.token(f"m{club.member('Mara', 'Muster', born(40))}")
    a, b = enter(token), enter(token)
    assert ok(a.get(f"{MY}/access"))["others"] == 1
    assert ok(a.post(f"{MY}/access/others", json={}))["others"] == 0
    assert code(b.get(f"{MY}/start")) == "ma_sign_in" and people(a) == ["Mara"]


# --- ways in, switched on and off -------------------------------------------------------------------------------------

def test_the_club_chooses_link_or_login_or_both(club):
    key = f"m{club.member('Mara', 'Muster', born(40))}"
    token = club.token(key)
    by_link = enter(token)
    ok(choose(by_link, "mara"))
    by_password = browser()
    ok(by_password.post(f"{MY}/login", json={"login": "mara", "password": PW}))
    # only the login
    club.settings(link=False)
    assert code(by_link.get(f"{MY}/start")) == "ma_sign_in"
    assert code(browser().post(f"{MY}/open", json={"token": token})) == "ma_link_off"
    assert people(by_password) == ["Mara"]
    # only the link
    club.settings(link=True, login=False)
    assert code(by_password.get(f"{MY}/start")) == "ma_sign_in"
    assert code(browser().post(f"{MY}/login", json={"login": "mara", "password": PW})) == "ma_login_off"
    assert people(enter(token)) == ["Mara"]
    assert not ok(browser().get(f"{MY}/options"))["login"]
    assert code(choose(by_link, "mara2")) == "ma_login_off"
    assert code(club.a.patch(f"{API}/memberarea/settings", json={"link": False})) == "ma_no_way_in"


def test_without_personal_links_a_link_works_once_to_choose_a_password(club):
    club.settings(link=False)
    made = club.link(f"m{club.member('Mara', 'Muster', born(40))}")
    assert made["once"] and made["path"].startswith("/my#once=")
    token = made["path"].partition("once=")[2]
    c = enter(token)
    assert code(browser().post(f"{MY}/open", json={"token": token})) == "link_invalid"
    assert not ok(c.get(f"{MY}/access"))["needs_old"]
    ok(choose(c, "mara"))
    ok(browser().post(f"{MY}/login", json={"login": "mara", "password": PW}))


def test_the_module_switched_off_hides_everything(club):
    assert ok(browser().get(f"{API}/public/club/look"))["member_area"]
    token = club.token(f"m{club.member('Mara', 'Muster', born(40))}")
    c = enter(token)
    ok(club.a.patch(f"{API}/club/modules", json={"memberarea": False}))
    for r in (c.get(f"{MY}/start"), c.get(f"{MY}/options"), c.post(f"{MY}/open", json={"token": token}),
              c.post(f"{MY}/login", json={"login": "x", "password": PW}), c.post(f"{MY}/logout", json={}),
              c.post(f"{MY}/mail-link", json={"email": "a@b.de"})):
        assert (r.status_code, code(r)) == (404, "not_found")


# --- blocking --------------------------------------------------------------------------------------------------------

def test_a_blocked_access_stays_shut_until_the_club_opens_it(club):
    club.mail()
    mara = club.member("Mara", "Muster", born(40), "mara@example.org")
    token = club.token(f"m{mara}")
    c = enter(token)
    ok(choose(c, "mara"))
    account = club.row("Mara Muster")["account_id"]
    ok(club.a.post(f"{API}/memberarea/accounts/{account}/block"))
    assert code(c.get(f"{MY}/start")) == "ma_sign_in"
    assert code(browser().post(f"{MY}/open", json={"token": token})) == "link_invalid"
    assert code(browser().post(f"{MY}/login", json={"login": "mara", "password": PW})) == "ma_bad_login"
    assert code(club.a.post(f"{API}/memberarea/link", json={"key": f"m{mara}"})) == "ma_blocked"
    ok(browser().post(f"{MY}/mail-link", json={"email": "mara@example.org"}))
    assert mailed_links() == []
    assert club.rows()["counts"]["blocked"] == 1
    ok(club.a.post(f"{API}/memberarea/accounts/{account}/unblock"))
    assert code(browser().post(f"{MY}/open", json={"token": token})) == "link_invalid"  # the old link is gone for good
    assert people(enter(club.token(f"m{mara}"))) == ["Mara"]


# --- by e-mail -------------------------------------------------------------------------------------------------------

def test_a_sign_in_link_by_email_replaces_a_forgotten_password(club):
    assert not ok(browser().get(f"{MY}/options"))["mail"]
    club.mail()
    assert ok(browser().get(f"{MY}/options")) == {"login": True, "mail": True, "demo": False}
    mara = club.member("Mara", "Muster", born(40), "mara@example.org")
    ok(choose(enter(club.token(f"m{mara}")), "mara"))
    c = browser()
    known = c.post(f"{MY}/mail-link", json={"email": "MARA@example.org"})
    unknown = c.post(f"{MY}/mail-link", json={"email": "nobody@example.org"})
    assert (known.status_code, known.json()) == (unknown.status_code, unknown.json()) == (200, {"ok": True})
    links = mailed_links()
    assert len(links) == 1 and links[0].startswith("once=")
    token = links[0].removeprefix("once=")
    with db.session() as s:  # the link is nowhere in the database
        for row in [*s.scalars(select(Message)), *s.scalars(select(MessageRecipient)), *s.scalars(select(AuditLog))]:
            assert token not in repr([getattr(row, col.key) for col in row.__table__.columns])
    ok(c.post(f"{MY}/open", json={"token": token}))
    assert not ok(c.get(f"{MY}/access"))["needs_old"]
    ok(choose(c, "mara", "brand new pass"))
    ok(browser().post(f"{MY}/login", json={"login": "mara", "password": "brand new pass"}))
    # an hour later the old password is asked for again
    with db.session(write=True) as s:
        for row in s.scalars(select(MaSession)):
            row.created_at = "2026-01-01T00:00:00+00:00"
    assert code(choose(c, "mara", "one more good pass")) == "ma_old_password"


def test_everybody_under_one_mailbox_gets_their_own_link(club):
    club.mail()
    club.member("Kim", "Klein", born(15), "familie@example.org",
                contacts=[{"name": "Eva Klein", "email": "familie@example.org"},
                          {"name": "Uwe Klein", "email": "familie@example.org"}])
    ok(browser().post(f"{MY}/mail-link", json={"email": "familie@example.org"}))
    links = mailed_links()
    assert len(set(links)) == 3
    assert {ok(browser().post(f"{MY}/open", json={"token": x.removeprefix("once=")}))["first_name"] for x in links} \
        == {"Kim", "Eva Klein", "Uwe Klein"}


def test_without_self_service_only_invited_people_get_links(club):
    club.mail()
    club.settings(self_service=False)
    club.member("Mara", "Muster", born(40), "mara@example.org")
    ok(browser().post(f"{MY}/mail-link", json={"email": "mara@example.org"}))
    assert mailed_links() == []
    ok(club.a.post(f"{API}/memberarea/invite", json={"everybody": True}))
    ok(browser().post(f"{MY}/mail-link", json={"email": "mara@example.org"}))
    assert len(mailed_links()) == 2


def test_a_mailbox_cannot_be_flooded(club):
    club.mail()
    club.member("Mara", "Muster", born(40), "mara@example.org")
    c = browser()
    answers = [c.post(f"{MY}/mail-link", json={"email": "mara@example.org"}).status_code for _ in range(25)]
    assert set(answers[:15]) == {200} and answers[-1] == 429
    assert 1 <= len(mailed_links()) <= 3


def test_inviting_everybody_once(club):
    club.mail()
    club.member("Mara", "Muster", born(40), "mara@example.org")
    club.member("Otto", "Other", born(40))
    club.member("Kim", "Klein", born(9), contacts=[EVA])
    assert club.rows()["invitable"] == 2
    assert ok(club.a.post(f"{API}/memberarea/invite", json={"everybody": True})) == {"sent": 2, "skipped": []}
    links = mailed_links()
    assert len(links) == 2 and not any(x.startswith("once=") for x in links)
    assert sorted(people(enter(x))[0] for x in links) == ["Kim", "Mara"]
    assert code(club.a.post(f"{API}/memberarea/invite", json={"everybody": True})) == "ma_nobody_to_invite"
    otto = club.row("Otto Other")["key"]
    again = ok(club.a.post(f"{API}/memberarea/invite", json={"keys": [club.row("Mara Muster")["key"], otto]}))
    assert again == {"sent": 1, "skipped": ["Otto Other"]}
    text = FakeSmtp.sent[0].get_body(("plain",)).get_content()
    assert "{" not in text and "Mara" in " ".join(m.get_body(("plain",)).get_content() for m in FakeSmtp.sent)


def test_inviting_needs_a_mail_server(club):
    club.member("Mara", "Muster", born(40), "mara@example.org")
    assert code(club.a.post(f"{API}/memberarea/invite", json={"everybody": True})) == "ma_mail_off"


# --- the list and the settings ---------------------------------------------------------------------------------------

def test_the_list_searches_and_pages(club):
    for i in range(5):
        club.member(f"Kid{i}", "Klein", born(9), contacts=[{"name": f"Parent {i}", "email": f"p{i}@example.org"}])
    assert [r["name"] for r in club.rows(q="kid3")["items"]] == ["Parent 3"]
    assert [r["name"] for r in club.rows(q="p4@")["items"]] == ["Parent 4"]
    page = club.rows(offset=2, limit=2)
    assert page["total"] == 5 and [r["name"] for r in page["items"]] == ["Parent 2", "Parent 3"]
    assert club.rows(state="active")["total"] == 0 and club.rows(state="none")["total"] == 5


def test_the_role_without_the_right_sees_nothing(club):
    ok(club.a.post(f"{API}/admin-users", json={"login": "kasse", "password": PW, "roles": ["treasurer"]}))
    c = make_client()
    ok(c.post(f"{API}/auth/login", json={"login": "kasse", "password": PW}))
    assert c.get(f"{API}/memberarea/access").status_code == 403


# --- walls -----------------------------------------------------------------------------------------------------------

def test_a_member_is_no_administrator_and_an_administrator_no_member(club):
    c = enter(club.token(f"m{club.member('Mara', 'Muster', born(40))}"))
    del c.headers["X-Vereinsheim-Site"]  # even straight at the server from the club's network
    assert c.get(f"{API}/members").status_code == 401
    assert code(club.a.get(f"{MY}/start")) == "ma_sign_in"
    # the administration's cookie under the member's name opens nothing
    d = make_client()
    d.cookies.set("vh_member", next(iter(club.a.cookies.values())))
    assert code(d.get(f"{MY}/start")) == "ma_sign_in"


def test_changes_need_the_web_apps_header(club):
    token = club.token(f"m{club.member('Mara', 'Muster', born(40))}")
    c = enter(token)
    del c.headers["X-Vereinsheim"]
    for r in (choose(c, "mara"), c.post(f"{MY}/access/others", json={}), c.post(f"{MY}/logout", json={}),
              c.post(f"{MY}/open", json={"token": token}), c.post(f"{MY}/login", json={"login": "a", "password": PW})):
        assert (r.status_code, code(r)) == (403, "csrf")


def test_only_the_demo_lets_strangers_look_around(club):
    club.token(f"m{club.member('Mara', 'Muster', born(40))}")
    assert code(browser().post(f"{MY}/demo", json={})) == "not_found"


def test_an_expired_sign_in_is_over(club):
    c = enter(club.token(f"m{club.member('Mara', 'Muster', born(40))}"))
    with db.session(write=True) as s:
        s.scalar(select(MaSession)).expires_at = "2026-01-01T00:00:00+00:00"
    assert code(c.get(f"{MY}/start")) == "ma_sign_in"


# --- dates and pages of other modules --------------------------------------------------------------------------------

def test_dates_for_members_only_show_here_and_not_on_the_website(club):
    ok(club.a.patch(f"{API}/club/modules", json={"homepage": True}))
    c = enter(club.token(f"m{club.member('Mara', 'Muster', born(40))}"))
    day = date.fromordinal(today().toordinal() + 10).isoformat()
    for title, only, publish in (("Sommerfest", False, True), ("Helferabend", True, True), ("Entwurf", True, False)):
        ok(club.a.post(f"{API}/homepage/events", json={"title": title, "start_date": day, "members_only": only,
                                                       "publish": publish}))
    items = ok(c.get(f"{MY}/dates"))["items"]
    assert [(i["title"], i["members_only"]) for i in items] == [("Sommerfest", False), ("Helferabend", True)]
    assert len(ok(c.get(f"{MY}/start"))["next_dates"]) == 2
    assert "Helferabend" not in browser().get(f"{API}/public/homepage/events").text
    assert code(browser().get(f"{MY}/dates")) == "ma_sign_in"
    ok(club.a.patch(f"{API}/club/modules", json={"homepage": False}))
    assert code(c.get(f"{MY}/dates")) == "module_off" and not ok(c.get(f"{MY}/start"))["dates"]


def test_a_module_adds_its_page_for_the_people_it_concerns(club, monkeypatch):
    monkeypatch.setitem(access.PARTS, "training", lambda s, m: m.first_name == "Kim")
    club.member("Eva", "Klein", born(41), "eva@example.org")
    kim = club.member("Kim", "Klein", born(9), contacts=[EVA])
    c = enter(club.token(club.row("Eva Klein")["key"]))
    assert ok(c.get(f"{MY}/start"))["parts"] == {}  # the module is off
    ok(club.a.patch(f"{API}/club/modules", json={"training": True}))
    assert ok(c.get(f"{MY}/start"))["parts"] == {"training": [kim]}


# --- Fable's review (docs/testing.md) --------------------------------------------------------------------------------

def guardians(club, *children, **eva):
    """Eva Klein as guardian of each of the children; returns their ids."""
    return [club.member(first, "Klein", born(9), contacts=[{**EVA, **eva}]) for first in children]


def account_id(club, name) -> int:
    return club.row(name)["account_id"]


def login(c, name, password=PW):
    return c.post(f"{MY}/login", json={"login": name, "password": password})


def test_review_1_a_parents_account_outlives_the_first_child(club):
    club.mail()
    kim, lea = guardians(club, "Kim", "Lea")
    c = enter(club.token(club.row("Eva Klein")["key"]))
    ok(choose(c, "eva"))
    club.archive(kim)
    assert people(c) == ["Lea"]
    ok(login(browser(), "eva"))
    ok(club.a.post(f"{API}/memberarea/accounts/{account_id(club, 'Eva Klein')}/block"))
    guardians(club, "Tim")
    club.archive(lea)
    assert club.row("Eva Klein")["state"] == "blocked"  # the block did not go with the children it was made for
    ok(browser().post(f"{MY}/mail-link", json={"email": EVA["email"]}))
    assert mailed_links() == []


def test_review_2_a_guardian_who_becomes_a_member_keeps_one_account(club):
    guardians(club, "Kim")
    c = enter(club.token(club.row("Eva Klein")["key"]))
    ok(choose(c, "eva"))
    club.member("Eva", "Klein", born(41), EVA["email"])
    assert people(c) == ["Eva", "Kim"]
    row = club.row("Eva Klein")
    assert row["state"] == "active" and row["password"]
    ok(club.a.post(f"{API}/memberarea/accounts/{row['account_id']}/block"))
    assert code(c.get(f"{MY}/start")) == "ma_sign_in" and code(login(browser(), "eva")) == "ma_bad_login"


def test_review_2_accounts_tied_together_later_are_blocked_and_joined_together(club):
    kim = club.member("Kim", "Klein", born(9), contacts=[EVA])
    lea = club.member("Lea", "Klein", born(9), contacts=[{"name": "Eva Klein"}])
    rows = [r for r in club.rows(limit=200)["items"] if r["name"] == "Eva Klein"]
    first, second = (enter(club.token(r["key"])) for r in sorted(rows, key=lambda r: r["children"]))
    ok(choose(second, "eva"))
    contact = ok(club.a.get(f"{API}/members/{lea}"))["contacts"][0]["id"]
    ok(club.a.patch(f"{API}/members/{lea}", json={"contacts": [{"id": contact, "kind": "guardian", **EVA}]}))
    assert people(first) == people(second) == ["Kim", "Lea"]
    ok(club.a.post(f"{API}/memberarea/accounts/{account_id(club, 'Eva Klein')}/block"))
    for c in (first, second):
        assert code(c.get(f"{MY}/people/{kim}")) == "ma_sign_in"
    assert code(login(browser(), "eva")) == "ma_bad_login"
    with db.session() as s:
        assert len(s.scalars(select(MaAccount)).all()) == 1


def test_review_3_a_new_link_ends_everything_the_old_one_opened(club):
    mara = club.member("Mara", "Muster", born(40))
    thief = enter(club.token(f"m{mara}"))
    ok(choose(thief, "thief"))
    by_password = browser()
    ok(login(by_password, "thief"))
    new = enter(club.token(f"m{mara}"))
    assert code(by_password.get(f"{MY}/start")) == code(thief.get(f"{MY}/start")) == "ma_sign_in"
    assert code(login(browser(), "thief")) == "ma_bad_login"
    assert not ok(new.get(f"{MY}/access"))["needs_old"]


def test_review_4_another_person_in_the_same_contact_row_inherits_nothing(club):
    kim = club.member("Kim", "Klein", born(9), contacts=[{"name": "Uwe Klein", "email": "uwe@example.org"}])
    c = enter(club.token(club.row("Uwe Klein")["key"]))
    ok(choose(c, "uwe"))
    contact = ok(club.a.get(f"{API}/members/{kim}"))["contacts"][0]["id"]
    ok(club.a.patch(f"{API}/members/{kim}", json={"contacts": [
        {"id": contact, "kind": "guardian", "name": "Ina Neu", "email": "ina@example.org"}]}))
    assert code(c.get(f"{MY}/people/{kim}")) == "ma_nothing_to_see"
    assert code(login(browser(), "uwe")) == "ma_nothing_to_see"
    assert club.row("Ina Neu")["state"] == "none"


def test_review_4_contacts_written_anew_keep_account_and_block(club):
    kim, = guardians(club, "Kim")
    c = enter(club.token(club.row("Eva Klein")["key"]))
    again = {"contacts": [{"kind": "guardian", **EVA}]}
    ok(club.a.patch(f"{API}/members/{kim}", json=again))
    assert people(c) == ["Kim"]
    ok(club.a.post(f"{API}/memberarea/accounts/{account_id(club, 'Eva Klein')}/block"))
    ok(club.a.patch(f"{API}/members/{kim}", json=again))
    assert club.row("Eva Klein")["state"] == "blocked"


def test_review_5_a_grown_up_son_with_the_fathers_name_sees_no_sister(club):
    son = club.member("Hans", "Meier", born(19), "junior@example.org")
    unknown = club.member("Hans", "Meier", None)
    lisa = club.member("Lisa", "Meier", born(10), contacts=[{"name": "Hans Meier", "email": "senior@example.org"}])
    ok(club.a.post(f"{API}/families", json={"name": "Meier", "member_ids": [son, unknown, lisa]}))
    for m in (son, unknown):
        c = enter(club.token(f"m{m}"))
        assert people(c) == ["Hans"] and code(c.get(f"{MY}/people/{lisa}")) == "not_found"


def test_review_5_no_birth_date_is_no_parent_even_with_the_address(club):
    m = club.member("Hans", "Meier", None, "hans@example.org")
    club.member("Lisa", "Meier", born(10), contacts=[{"name": "Hans Meier", "email": "hans@example.org"}])
    assert people(enter(club.token(f"m{m}"))) == ["Hans"]


def test_review_6_parents_do_not_read_each_others_phone_and_address(club):
    kim = club.member("Kim", "Klein", born(15), contacts=[
        {**EVA, "phone": "0111"}, {"name": "Uwe Klein", "email": "uwe@example.org", "phone": "0222"}])
    r = enter(club.token(club.row("Eva Klein")["key"])).get(f"{MY}/people/{kim}")
    assert "Uwe Klein" in r.text and "0111" in r.text and "0222" not in r.text and "uwe@" not in r.text
    assert "0222" in enter(club.token(f"m{kim}")).get(f"{MY}/people/{kim}").text  # the member's own contacts


def test_review_7_an_ipv6_network_counts_as_one_guesser():
    from app import auth
    from app.commands import CommandError
    tries = 0
    with pytest.raises(CommandError):
        for i in range(60):
            auth.check_password("x", "", f"member:{i}", f"2001:db8:1:2::{i:x}", public=True)
            tries += 1
    assert tries == auth.ADDRESS_LIMIT


def test_review_8_a_stranger_does_not_lock_the_member_out(club):
    ok(choose(enter(club.token(f"m{club.member('Mara', 'Muster', born(40))}")), "mara"))
    from app import auth
    with db.session() as s:
        stored = s.scalar(select(MaAccount.password_hash))
    for _ in range(auth.LOGIN_LIMIT):
        auth.check_password("wrong", stored, "member:mara", "198.51.100.7", public=True)
    ok(login(browser(), "mara"))
    for i in range(auth.PUBLIC_LOGIN_LIMIT):  # but many networks together do not go on for ever
        try:
            auth.check_password("wrong", stored, "member:mara", f"198.51.{i // 4}.9", public=True)
        except CommandError as e:
            assert e.code == "too_many_attempts" and i >= auth.PUBLIC_LOGIN_LIMIT - auth.LOGIN_LIMIT - 1
            break
    else:
        pytest.fail("no limit over all networks")


def test_review_9_links_per_day_and_people_per_mailbox(club, monkeypatch):
    club.mail()
    club.member("Mara", "Muster", born(40), "mara@example.org")
    monkeypatch.setattr(pages, "MAILS_PER_DAY", 2)
    from app.auth import THROTTLE
    for _ in range(4):
        THROTTLE.clear()  # another quarter of an hour
        ok(browser().post(f"{MY}/mail-link", json={"email": "mara@example.org"}))
    assert len(mailed_links()) == 2
    FakeSmtp.sent = []
    for i in range(pages.PEOPLE_PER_MAILBOX + 2):
        club.member(f"Kid{i}", "Viele", born(20), "viele@example.org")
    ok(browser().post(f"{MY}/mail-link", json={"email": "viele@example.org"}))
    assert len(mailed_links()) == pages.PEOPLE_PER_MAILBOX


def hours_left() -> int:
    """How long the newest sign-in lasts."""
    with db.session() as s:
        ends = s.scalar(select(MaSession.expires_at).order_by(MaSession.id.desc()).limit(1))
    return round((datetime.fromisoformat(ends) - datetime.now(UTC)).total_seconds() / 3600)


def test_review_10_a_link_that_works_once_stays_only_when_asked(club):
    club.settings(link=False)
    key = f"m{club.member('Mara', 'Muster', born(40))}"
    r = browser().post(f"{MY}/open", json={"token": club.token(key)})
    assert "max-age" not in r.headers["set-cookie"].lower()
    assert hours_left() == access.SHORT_HOURS  # the server ends it too, not only the browser
    r = browser().post(f"{MY}/open", json={"token": club.token(key), "stay": True})
    assert f"max-age={access.SESSION_DAYS * 86400}" in r.headers["set-cookie"].lower()
    assert hours_left() == access.SESSION_DAYS * 24


def test_review_12_sign_in_names_compare_without_case_and_are_not_looked_up(club):
    a = enter(club.token(f"m{club.member('Jörg', 'Muster', born(40))}"))
    b = enter(club.token(f"m{club.member('Otto', 'Other', born(40))}"))
    ok(choose(a, "Jörg"))
    assert code(choose(b, "JÖRG")) == "ma_login_taken"
    ok(login(browser(), "jörG"))
    codes = [code(choose(b, "Jörg")) for _ in range(pages.NAMES_TRIED + 1)]
    assert codes[-1] == "too_many_attempts"


def test_review_13_the_list_asks_a_fixed_number_of_questions(club):
    from sqlalchemy import event
    asked: list[str] = []

    def count(more: int) -> int:
        for i in range(more):
            club.member(f"Kid{len(asked)}x{i}", "Klein", born(9), contacts=[{"name": f"Parent {len(asked)} {i}"}])
        asked.clear()
        with db.session() as s:
            event.listen(s.get_bind(), "before_cursor_execute", note)
            try:
                access.Club(s).holders()
            finally:
                event.remove(s.get_bind(), "before_cursor_execute", note)
        return len(asked)

    def note(_c, _cur, sql, *_):
        asked.append(sql)
    few = count(2)
    assert count(8) == few


def test_review_14_and_15_the_address_of_any_child_and_the_words_for_both(club):
    club.mail()
    kids = [club.member("Kim", "Klein", born(9), contacts=[{"name": "Eva Klein"}]),
            club.member("Lea", "Klein", born(9), contacts=[EVA])]
    ok(club.a.post(f"{API}/families", json={"name": "Klein", "member_ids": kids}))
    row = club.row("Eva Klein")
    assert row["email"] == EVA["email"] and row["children"] == ["Kim", "Lea"]
    club.member("Mara", "Muster", born(40), "mara@example.org")
    club.member("Jo", "Muster", born(9), contacts=[{"name": "Mara Muster", "email": "mara@example.org"}])
    ok(club.a.post(f"{API}/memberarea/invite", json={"keys": [club.row("Mara Muster")["key"]]}))
    assert mailed_links()
    assert "about you and about Jo" in " ".join(FakeSmtp.sent[-1].get_body(("plain",)).get_content().split())


def test_review_19_signing_in_as_another_ends_the_first(club):
    c = enter(club.token(f"m{club.member('Mara', 'Muster', born(40))}"))
    ok(c.post(f"{MY}/open", json={"token": club.token(f"m{club.member('Otto', 'Other', born(40))}")}))
    assert people(c) == ["Otto"]
    with db.session() as s:
        assert len(s.scalars(select(MaSession)).all()) == 1


def test_review_21_accounts_with_nothing_to_show_go_after_a_while(club):
    kim, = guardians(club, "Kim")
    club.token(club.row("Eva Klein")["key"])
    ok(club.a.patch(f"{API}/members/{kim}", json={"birth_date": born(18)}))

    def tidy(days: int) -> bool:
        with db.session(write=True) as s:
            access.tidy(s, 10, today() + timedelta(days=days))
        with db.session() as s:
            return s.scalar(select(MaAccount)) is not None
    assert tidy(0) and tidy(access.IDLE_DAYS - 1)
    ok(club.a.patch(f"{API}/members/{kim}", json={"birth_date": born(9)}))  # a typing error, put right
    assert tidy(access.IDLE_DAYS)
    ok(club.a.patch(f"{API}/members/{kim}", json={"birth_date": born(18)}))
    assert tidy(200) and not tidy(200 + access.IDLE_DAYS)


def test_review_34_a_deleted_child_leaves_nothing_of_the_parent(club):
    kim, = guardians(club, "Kim")
    club.token(club.row("Eva Klein")["key"])
    ok(delete_member(club.a, kim))
    with db.session() as s:
        assert s.scalar(select(MaAccount)) is None


def test_review_34_a_blocked_member_who_is_deleted_stays_blocked_as_a_parent(club):
    eva = club.member("Eva", "Klein", born(41), EVA["email"])
    guardians(club, "Kim")
    club.token(f"m{eva}")
    ok(club.a.post(f"{API}/memberarea/accounts/{account_id(club, 'Eva Klein')}/block"))
    ok(delete_member(club.a, eva))
    row = club.row("Eva Klein")
    assert row["guardian"] and row["state"] == "blocked"


def test_review_34_an_expired_personal_link_ends_its_devices(club):
    club.settings(link_days=5)
    c = enter(club.token(f"m{club.member('Mara', 'Muster', born(40))}"))
    until = ok(c.get(f"{MY}/access"))["link_until"]
    assert abs((date.fromisoformat(until) - today()).days - 5) <= 1
    with db.session(write=True) as s:
        s.scalar(select(PersonalLink).where(PersonalLink.kind == "member")).expires_at = "2026-01-01T00:00:00+00:00"
    assert code(c.get(f"{MY}/start")) == "ma_sign_in"


def test_review_34_attachments_of_published_dates_only(club):
    ok(club.a.patch(f"{API}/club/modules", json={"homepage": True}))
    c = enter(club.token(f"m{club.member('Mara', 'Muster', born(40))}"))
    png = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
    ids = [ok(club.a.post(f"{API}/homepage/events", json={
        "title": "Treffen", "start_date": today().isoformat(), "members_only": True, "publish": publish}))["id"]
        for publish in (True, False)]
    paths = []
    for event_id in ids:
        saved = ok(club.a.post(f"{API}/homepage/events/{event_id}/attachments", json={
            "file": f"data:image/png;base64,{png}", "name": "plan.png"}))
        paths.append(f"{MY}/dates/{event_id}/attachments/{saved['attachments'][0]['id']}")
    assert ok(c.get(f"{MY}/dates"))["items"][0]["attachments"][0]["name"] == "plan.jpg"
    assert c.get(paths[0]).status_code == 200
    assert code(c.get(paths[1])) == "not_found"
    assert code(browser().get(paths[0])) == "ma_sign_in"


def test_photos_of_dates_only_for_members(club):
    """Shown to who is signed in, only while the text has them and everybody on them agreed; never on the website."""
    ok(club.a.patch(f"{API}/club/modules", json={"homepage": True}))
    who = club.member("Mara", "Muster", born(40))
    c = enter(club.token(f"m{who}"))
    png = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
    date_ = ok(club.a.post(f"{API}/homepage/events", json={
        "title": "Treffen", "start_date": today().isoformat(), "members_only": True}))
    free, tagged = (ok(club.a.post(f"{API}/homepage/photos", json={
        "large": f"data:image/png;base64,{png}", "event_id": date_["id"], **x}))["id"]
        for x in ({"no_people": True}, {"member_ids": [who]}))
    date_ = ok(club.a.get(f"{API}/homepage/events/{date_['id']}"))
    body = {k: date_[k] for k in ("id", "updated_at", "title", "start_date", "members_only")}
    saved = ok(club.a.post(f"{API}/homepage/events", json={
        **body, "publish": True, "body": f"![Halle](photo:{free}) ![Mara](photo:{tagged})"}))
    assert [(p["public"], p["members"]) for p in saved["photos"]] == [(False, True), (False, False)]
    html = ok(c.get(f"{MY}/dates"))["items"][0]["html"]
    src = f"{MY}/dates/{date_['id']}/photos/"
    assert f'src="{src}{free}"' in html and f"photos/{tagged}" not in html and "Mara" in html
    assert c.get(f"{src}{free}").status_code == 200
    assert code(c.get(f"{src}{tagged}")) == "not_found"
    assert code(browser().get(f"{src}{free}")) == "ma_sign_in"
    public = browser().get(f"{API}/public/homepage/photos/{free}")
    assert public.status_code == 404
    ok(club.a.post(f"{API}/homepage/events", json={**body, "updated_at": saved["updated_at"], "body": ""}))
    assert code(c.get(f"{src}{free}")) == "not_found"


# --- second review (Fable, 2026-12-22), named after its findings -----------------------------------------------------

def edit_contact(club, member_id, **change):
    contacts = ok(club.a.get(f"{API}/members/{member_id}"))["contacts"]
    keep = {k: contacts[0][k] for k in ("id", "kind", "name", "email")}
    ok(club.a.patch(f"{API}/members/{member_id}", json={"contacts": [{**keep, **change}]}))


def block(club, name):
    ok(club.a.post(f"{API}/memberarea/accounts/{account_id(club, name)}/block"))


def ask_link(email) -> list[str]:
    FakeSmtp.sent = []
    ok(browser().post(f"{MY}/mail-link", json={"email": email}))
    return mailed_links()


def test_second_1_a_name_put_right_keeps_block_and_password(club):
    club.mail()
    kim, = guardians(club, "Kim")
    ok(choose(enter(club.token(club.row("Eva Klein")["key"])), "eva"))
    edit_contact(club, kim, name="Eva Maria Klein")
    c = browser()
    ok(login(c, "eva"))
    assert people(c) == ["Kim"]
    block(club, "Eva Maria Klein")
    edit_contact(club, kim, name="Eva Groß")
    assert club.row("Eva Groß")["state"] == "blocked" and ask_link(EVA["email"]) == []


def test_second_1_the_other_parent_in_the_same_mailbox_inherits_nothing(club):
    kim, = guardians(club, "Kim")
    eva = enter(club.token(club.row("Eva Klein")["key"]))
    edit_contact(club, kim, name="Uwe Klein")
    assert code(eva.get(f"{MY}/start")) == "ma_nothing_to_see" and club.row("Uwe Klein")["state"] == "none"


def test_second_2_a_block_outlives_archiving_and_a_long_absence(club):
    club.mail()
    mara = club.member("Mara", "Muster", born(40), "mara@example.org")
    club.token(f"m{mara}")
    block(club, "Mara Muster")
    club.archive(mara)
    with db.session(write=True) as s:
        for days in (0, 200):
            access.tidy(s, 10, today() + timedelta(days=days))
    ok(club.a.post(f"{API}/members/{mara}/unarchive", json={}))
    ok(club.a.patch(f"{API}/members/{mara}", json={"left_on": None}))
    assert club.row("Mara Muster")["state"] == "blocked" and ask_link("mara@example.org") == []
    ok(delete_member(club.a, mara))  # for good: nothing of them stays
    with db.session() as s:
        assert s.scalar(select(MaAccount)) is None


def test_second_2_a_blocked_parent_goes_once_the_children_are_grown_up(club):
    kim, = guardians(club, "Kim")
    club.token(club.row("Eva Klein")["key"])
    block(club, "Eva Klein")
    ok(club.a.patch(f"{API}/members/{kim}", json={"birth_date": born(19)}))
    with db.session(write=True) as s:
        access.tidy(s, 10, today())
        access.tidy(s, 10, today() + timedelta(days=access.IDLE_DAYS))
        assert s.scalar(select(MaAccount)) is None


@pytest.mark.parametrize("how", ["left", "archived", "too young", "grown up"])
def test_second_3_a_son_never_gets_the_access_of_the_father_of_his_name(club, how):
    father = {"name": "Hans Meier", "email": "fam@example.org", "phone": "0171 1"}
    son = club.member("Hans", "Meier", born(19 if how == "grown up" else 15), "fam@example.org", contacts=[father])
    lisa = club.member("Lisa", "Meier", born(10), contacts=[father])
    c = enter(club.token(f"m{son}"))
    assert people(c) == ["Hans"]
    if how == "left":
        ok(club.a.patch(f"{API}/members/{son}", json={"left_on": "2021-01-01"}))
    elif how == "archived":
        club.archive(son)
    elif how == "too young":
        club.settings(min_age=16)
    if how != "grown up":
        assert code(c.get(f"{MY}/start")) in ("ma_nothing_to_see", "ma_sign_in")
    assert code(c.get(f"{MY}/people/{lisa}")) != "ok"
    rows = [r for r in club.rows(limit=200)["items"] if r["name"] == "Hans Meier" and r["guardian"]]
    assert len(rows) == 1 and rows[0]["state"] == "none" and "Lisa" in rows[0]["children"]


def test_second_5_blocked_by_another_account_of_the_same_person(club):
    club.member("Kim", "Klein", born(9), contacts=[EVA])
    lea = club.member("Lea", "Klein", born(9), contacts=[{"name": "Eva Klein"}])
    rows = {r["children"][0]: r for r in club.rows(limit=200)["items"] if r["name"] == "Eva Klein"}
    club.token(rows["Kim"]["key"])
    open_one = enter(club.token(rows["Lea"]["key"]))
    ok(choose(open_one, "eva"))
    first = next(r for r in club.rows(limit=200)["items"] if r["children"] == ["Kim"] and r["guardian"])
    ok(club.a.post(f"{API}/memberarea/accounts/{first['account_id']}/block"))
    assert people(open_one) == ["Lea"]
    edit_contact(club, lea, email=EVA["email"])  # now it shows that both are one person
    assert code(open_one.get(f"{MY}/start")) == "ma_nothing_to_see"
    assert code(login(browser(), "eva")) == "ma_nothing_to_see"
    with db.session(write=True) as s:  # joined, the block takes the password and the sign-ins with it
        found, h = access.by_key(s, club.row("Eva Klein")["key"])
        kept = access.settle(s, found, h)
        assert kept.disabled and not kept.password_hash and kept.login is None
        assert s.scalar(select(MaSession)) is None


def test_second_6_a_stranger_cannot_use_up_the_day(club, monkeypatch):
    club.mail()
    club.member("Mara", "Muster", born(40), "mara@example.org")
    monkeypatch.setattr(pages, "MAILS_PER_DAY", 1)
    assert len(ask_link("mara@example.org")) == 1 and ask_link("mara@example.org") == []
    with db.session(write=True) as s:
        for m in s.scalars(select(Message)):
            m.created_at = (datetime.now(UTC) - timedelta(hours=2)).isoformat()
    assert len(ask_link("mara@example.org")) == 1


def test_second_7_a_full_width_at_sign_is_an_at_sign(club):
    c = enter(club.token(f"m{club.member('Mara', 'Muster', born(40), 'mara@example.org')}"))
    assert code(choose(c, "victim\uff20example.org")) == "ma_login_foreign"
    assert ok(choose(c, "Mara@Example.org"))["password"]


def test_second_12_only_an_invitation_counts_as_one(club):
    club.mail()
    club.member("Mara", "Muster", born(40), "mara@example.org")
    assert len(ask_link("mara@example.org")) == 1
    assert club.row("Mara Muster")["state"] == "none" and club.rows()["invitable"] == 1
    club.settings(self_service=False)
    assert ask_link("mara@example.org") == []  # who asked once was not invited by it
    assert ok(club.a.post(f"{API}/memberarea/invite", json={"everybody": True}))["sent"] == 1
    assert worker.wait(10) and club.row("Mara Muster")["state"] == "invited"
    assert len(ask_link("mara@example.org")) == 1


def test_second_13_the_last_child_deleted_takes_the_parents_account_along(club):
    kim, = guardians(club, "Kim")
    club.token(club.row("Eva Klein")["key"])
    lea, = guardians(club, "Lea")  # the account has not been used since
    ok(delete_member(club.a, kim))
    ok(delete_member(club.a, lea))
    with db.session() as s:
        assert s.scalar(select(MaAccount)) is None


def test_second_14_one_ipv6_customer_with_many_networks_does_not_lock_the_member_out(club):
    ok(choose(enter(club.token(f"m{club.member('Mara', 'Muster', born(40))}")), "mara"))
    from app import auth
    with db.session() as s:
        stored = s.scalar(select(MaAccount.password_hash))
    refused = 0
    for i in range(auth.PUBLIC_LOGIN_LIMIT + 10):
        try:
            auth.check_password("wrong", stored, "member:mara", f"2001:db8:7:{i:x}::1", public=True)
        except CommandError:
            refused += 1
    assert refused == auth.PUBLIC_LOGIN_LIMIT + 10 - auth.WIDE_LOGIN_LIMIT
    ok(login(browser(), "mara"))


def test_second_15_a_new_link_frees_the_name_somebody_else_chose(club):
    mara = club.member("Mara", "Muster", born(40), "mara@example.org")
    ok(choose(enter(club.token(f"m{mara}")), "thief"))
    assert ok(enter(club.token(f"m{mara}")).get(f"{MY}/access"))["login"] == "mara@example.org"


def test_second_18_blocked_while_the_password_was_being_checked(club, monkeypatch):
    ok(choose(enter(club.token(f"m{club.member('Mara', 'Muster', born(40))}")), "mara"))
    from app import auth
    real = auth.check_password

    def slow(*a, **k):
        right = real(*a, **k)
        block(club, "Mara Muster")
        return right
    monkeypatch.setattr(auth, "check_password", slow)
    assert code(login(browser(), "mara")) == "ma_bad_login"


def test_second_19_links_that_ended_do_not_pile_up(club):
    mara = club.member("Mara", "Muster", born(40))
    club.token(f"m{mara}")
    c = enter(club.token(f"m{mara}"))
    with db.session(write=True) as s:
        access.tidy(s, 10, today())
        rows = s.scalars(select(PersonalLink).where(PersonalLink.kind == "member").order_by(PersonalLink.id)).all()
        assert len(rows) == 2
        rows[0].revoked_at = "2026-01-01T00:00:00+00:00"
        s.flush()
        access.tidy(s, 10, today())
    with db.session() as s:
        assert len(s.scalars(select(PersonalLink).where(PersonalLink.kind == "member")).all()) == 1
    assert people(c) == ["Mara"]


def test_second_27_a_link_works_to_the_end_of_the_day_people_are_told(club):
    club.settings(link_days=5)
    made = club.link(f"m{club.member('Mara', 'Muster', born(40))}")
    assert made["expires_at"] == end_of_day(today() + timedelta(days=5))


# --- third look at these fixes (Fable, 2026-12-22) -------------------------------------------------------------------

@pytest.mark.parametrize(("eva", "uwe"), [("Klein Eva", "Klein Uwe"), ("Dr. Eva Klein", "Dr. Uwe Klein"),
                                          ("Eva Klein", "Eva-Maria Klein")])
def test_third_1_the_account_never_goes_to_the_other_parent(club, eva, uwe):
    kim = club.member("Kim", "Klein", born(9), contacts=[{"name": uwe, "email": "fam@example.org"},
                                                         {"name": eva, "email": "fam@example.org"}])
    c = enter(club.token(club.row(eva)["key"]))
    block(club, eva)
    contacts = ok(club.a.get(f"{API}/members/{kim}"))["contacts"]
    other = [{k: x[k] for k in ("id", "kind", "name", "email")} for x in contacts if x["name"] == uwe]
    ok(club.a.patch(f"{API}/members/{kim}", json={"contacts": other}))
    assert code(c.get(f"{MY}/start")) == "ma_sign_in" and club.row(uwe)["state"] == "none"


@pytest.mark.parametrize(("before", "after"), [("Dr. Eva Klein", "Dr. Eva Groß"), ("Klein Eva", "Eva Klein"),
                                               ("Eva Klein", "Dr. Eva Klein")])
def test_third_1_the_right_parent_keeps_the_account(club, before, after):
    kim = club.member("Kim", "Klein", born(9), contacts=[{"name": before, "email": "fam@example.org"}])
    c = enter(club.token(club.row(before)["key"]))
    edit_contact(club, kim, name=after)
    assert people(c) == ["Kim"] and club.row(after)["state"] == "active"


@pytest.mark.parametrize("how", ["left", "archived", "blocked", "grown up"])
def test_third_2_a_son_whose_own_record_does_not_name_the_father(club, how):
    son = club.member("Hans", "Meier", born(19 if how == "grown up" else 15), "fam@example.org")
    lisa = club.member("Lisa", "Meier", born(10), contacts=[{"name": "Hans Meier", "email": "fam@example.org"}])
    c = enter(club.token(f"m{son}"))
    assert people(c) == ["Hans"] and code(c.get(f"{MY}/people/{lisa}")) == "not_found"
    if how == "blocked":
        member = next(r for r in club.rows(limit=200)["items"] if r["key"] == f"m{son}")
        ok(club.a.post(f"{API}/memberarea/accounts/{member['account_id']}/block"))
    if how in ("left", "blocked"):
        ok(club.a.patch(f"{API}/members/{son}", json={"left_on": "2021-01-01"}))
    elif how == "archived":
        club.archive(son)
    if how != "grown up":
        assert code(c.get(f"{MY}/start")) in ("ma_nothing_to_see", "ma_sign_in")
    father = next(r for r in club.rows(limit=200)["items"] if r["guardian"])
    assert father["children"] == ["Lisa"] and father["state"] == "none"


def test_third_5_deleting_a_child_leaves_other_people_of_the_same_name_alone(club):
    other = club.member("Ole", "Klein", born(9), contacts=[{"name": "Eva Klein"}])
    club.token(club.row("Eva Klein")["key"])
    ok(club.a.patch(f"{API}/members/{other}", json={"birth_date": None}))  # shows nothing for the moment
    ok(delete_member(club.a, club.member("Kim", "Klein", born(9), contacts=[{"name": "Eva Klein"}])))
    with db.session() as s:
        assert s.scalar(select(MaAccount)) is not None


def test_third_6_a_block_stays_while_another_child_may_come_back(club):
    kim, lea = guardians(club, "Kim", "Lea")
    club.token(club.row("Eva Klein")["key"])
    block(club, "Eva Klein")
    club.archive(lea)
    ok(delete_member(club.a, kim))
    ok(club.a.post(f"{API}/members/{lea}/unarchive", json={}))
    ok(club.a.patch(f"{API}/members/{lea}", json={"left_on": None}))
    assert club.row("Eva Klein")["state"] == "blocked"


def test_third_6_joined_accounts_keep_the_invitation(club):
    club.member("Kim", "Klein", born(9), contacts=[EVA])
    lea = club.member("Lea", "Klein", born(9), contacts=[{"name": "Eva Klein"}])
    for r in [r for r in club.rows(limit=200)["items"] if r["name"] == "Eva Klein"]:
        club.token(r["key"])
    with db.session(write=True) as s:  # the one that stays was not invited, the other was
        s.scalars(select(MaAccount).order_by(MaAccount.id)).first().invited_at = None
    edit_contact(club, lea, email=EVA["email"])
    with db.session(write=True) as s:
        found, h = access.by_key(s, club.row("Eva Klein")["key"])
        assert access.settle(s, found, h).invited_at
