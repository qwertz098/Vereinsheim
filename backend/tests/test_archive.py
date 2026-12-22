"""The archive of former members: who can be archived, hidden everywhere, unarchive and rejoin, the setting "always
archive", the retention notice with its boundary day, final deletion with every forget hook, and the rights."""

import json
from datetime import date, timedelta

import pytest
from sqlalchemy import func, select

from app import archive, db, jobs, mailserver, statistics
from app.dates import today
from app.main import load_commands
from app.messages import named
from app.models import (
    AuditLog,
    Consent,
    FeeItem,
    FeeRun,
    Member,
    MemberContact,
    MemberDocument,
    MemberExport,
    Message,
    MessageRecipient,
    StoredFile,
)

from .test_mailserver import fake, mail  # noqa: F401 - fixtures
from .test_portal import texts
from .test_roles import _account

API = "/api/v1"


@pytest.fixture(autouse=True)
def no_extra_hooks():
    """Hooks registered by a test (archive.on_forget) end with it; those of the modules (registered on import) stay."""
    load_commands()  # the modules' own hooks are there before they are counted, also in the first test of a process
    lists = (archive._EXTRA, archive._DAILY)
    kept = [list(x) for x in lists]
    yield
    for hooks, before in zip(lists, kept, strict=True):
        hooks[:] = before


def day(offset: int) -> str:
    return (today() + timedelta(days=offset)).isoformat()


def member(admin, first="Mia", last="Muster", joined="2015-01-01", **extra) -> dict:
    r = admin.post(f"{API}/members", json={"first_name": first, "last_name": last, "joined_on": joined, **extra})
    assert r.status_code == 200, r.text
    return r.json()


def former(admin, first="Fritz", last="Früher", left=None, **extra) -> dict:
    return member(admin, first, last, joined="2000-01-01", left_on=left or day(-1), **extra)


def archive_it(client, member_id: int):
    return client.post(f"{API}/members/{member_id}/archive")


def names(client, **q) -> list[str]:
    return [r["first_name"] for r in client.get(f"{API}/members", params=q).json()["items"]]


def delete(client, member_id: int, confirm: str = ""):
    return client.request("DELETE", f"{API}/members/{member_id}", json={"confirm": confirm} if confirm else {})


def purge(client, member_id: int, confirm: str):
    return client.post(f"{API}/members/{member_id}/purge", json={"confirm": confirm})


# --- who can be archived ---------------------------------------------------------------------------------------------

def test_only_former_members_are_archived(admin):
    active = member(admin, "Anna")
    leaving = member(admin, "Lena", notice_on=day(-10), left_on=day(30))
    upcoming = member(admin, "Udo", joined=day(10))
    for m in (active, leaving, upcoming):
        r = archive_it(admin, m["id"])
        assert r.status_code == 409 and r.json()["code"] == "archive_current", r.text
    r = archive_it(admin, active["id"])
    assert "leaving day" in r.json()["detail"]
    de = admin.post(f"{API}/members/{active['id']}/archive", headers={"Accept-Language": "de"}).json()["detail"]
    assert "Austrittstag" in de


def test_archive_on_the_leaving_day_is_refused_and_the_day_after_allowed(admin):
    today_ = former(admin, "Heute", left=day(0))
    yesterday = former(admin, "Gestern", left=day(-1))
    assert archive_it(admin, today_["id"]).json()["code"] == "archive_current"  # still a member today
    r = archive_it(admin, yesterday["id"])
    assert r.status_code == 200 and r.json()["archived_on"] == day(0)
    assert archive_it(admin, yesterday["id"]).json()["code"] == "already_archived"


def test_withdrawn_member_can_be_archived(admin):
    m = member(admin, "Rita", joined=day(20))
    r = admin.post(f"{API}/members/{m['id']}/cancel", json={"notice_on": day(0), "via": "letter"})
    assert r.status_code == 200, r.text
    assert admin.get(f"{API}/members/{m['id']}").json()["status"] == "withdrawn"
    assert archive_it(admin, m["id"]).status_code == 200


def test_archive_is_audited_without_values(admin):
    m = former(admin)
    archive_it(admin, m["id"])
    admin.post(f"{API}/members/{m['id']}/unarchive")
    with db.session() as s:
        rows = {r.command: r for r in s.scalars(select(AuditLog).where(
            AuditLog.command.in_(("member_archive", "member_unarchive"))))}
    assert set(rows) == {"member_archive", "member_unarchive"}
    assert rows["member_archive"].target == str(m["id"])
    assert "Fritz" not in rows["member_archive"].detail and "Früher" not in rows["member_archive"].detail


# --- hidden everywhere -----------------------------------------------------------------------------------------------

@pytest.fixture
def hidden(admin):
    dep = admin.post(f"{API}/departments", json={"name": "Fußball"}).json()["id"]
    grp = admin.post(f"{API}/groups", json={"name": "U12", "department_id": dep}).json()["id"]
    stay = member(admin, "Bleibt", departments=[{"department_id": dep, "joined_on": "2015-01-01"}],
                  groups=[{"group_id": grp}])
    gone = former(admin, "Archie", "Weg", departments=[{"department_id": dep, "joined_on": "2015-01-01"}],
                  groups=[{"group_id": grp}])
    left = former(admin, "Links", "Weg")
    fam = admin.post(f"{API}/families", json={"name": "Weg", "member_ids": [gone["id"], left["id"]]}).json()
    assert archive_it(admin, gone["id"]).status_code == 200
    return {"dep": dep, "grp": grp, "stay": stay, "gone": gone, "left": left, "family": fam["id"]}


def test_hidden_from_lists_counts_and_searches(admin, hidden):
    for status in ("current", "active", "leaving", "left", "upcoming", "withdrawn", "all"):
        assert "Archie" not in names(admin, status=status), status
    assert names(admin, status="left") == ["Links"]
    assert admin.get(f"{API}/members", params={"status": "all"}).json()["total"] == 2
    assert names(admin, status="all", group_id=hidden["grp"]) == ["Bleibt"]
    assert names(admin, status="all", department_id=hidden["dep"]) == ["Bleibt"]
    assert names(admin, status="all", q="Archie") == []
    hits = admin.get(f"{API}/members/search", params={"q": "Weg", "current_only": False}).json()["items"]
    assert [h["first_name"] for h in hits] == ["Links"]
    # the record itself stays readable, with its archive day
    got = admin.get(f"{API}/members/{hidden['gone']['id']}").json()
    assert got["archived_on"] == day(0) and got["status"] == "left"


def test_hidden_from_families_but_kept_in_them(admin, hidden):
    fam = admin.get(f"{API}/families/{hidden['family']}").json()
    assert [m["first_name"] for m in fam["members"]] == ["Links"]
    # saving the family as shown keeps the archived member in it
    admin.patch(f"{API}/families/{hidden['family']}", json={"member_ids": [hidden["left"]["id"]]})
    with db.session() as s:
        assert s.get(Member, hidden["gone"]["id"]).family_id == hidden["family"]
    # an archived member cannot be moved into another family
    r = admin.post(f"{API}/families", json={"name": "Neu", "member_ids": [hidden["gone"]["id"]]})
    assert r.json()["code"] == "member_archived"
    admin.post(f"{API}/members/{hidden['gone']['id']}/unarchive")
    fam = admin.get(f"{API}/families/{hidden['family']}").json()
    assert sorted(m["first_name"] for m in fam["members"]) == ["Archie", "Links"]


def test_hidden_from_messages(admin, hidden):
    body = {"audience": {"kind": "members", "ids": [hidden["gone"]["id"]]}, "subject": "Hi", "body": "Text",
            "kind": "info", "route": "email"}
    r = admin.post(f"{API}/messages/preview", json=body)
    assert r.status_code == 409 and r.json()["code"] == "member_archived", r.text


def test_hidden_as_contact_person(admin, hidden):
    gone = hidden["gone"]["id"]
    stay = hidden["stay"]["id"]
    # set before the archiving: the level above applies while archived, the id stays for unarchiving
    with db.session(write=True) as s:
        s.get(Member, gone).archived_on = None
    admin.patch(f"{API}/club/contacts", json={"contact_member_id": stay})
    admin.patch(f"{API}/departments/{hidden['dep']}", json={"contact_member_id": gone})
    archive_it(admin, gone)
    deps = admin.get(f"{API}/departments").json()
    dep = next(d for d in deps["items"] if d["id"] == hidden["dep"])
    assert dep["contacts"]["contact"]["member_id"] == stay and dep["contacts"]["contact"]["source"] == "club"
    r = admin.patch(f"{API}/groups/{hidden['grp']}", json={"deputy_member_id": gone})
    assert r.json()["code"] == "member_archived"


def test_hidden_from_exports_unless_chosen(admin, hidden):
    admin.patch(f"{API}/club/modules", json={"exports": True})
    count = lambda **q: admin.get(f"{API}/exports/count", params=q).json()["total"]  # noqa: E731
    assert count(status="all") == 2
    assert count(status="left") == 1
    assert count(status="archived") == 1
    assert count(status="archived", department_id=hidden["dep"], on="2016-01-01") == 1
    for role in ("treasurer",):
        _, other = _account(admin, role, [role])
        r = other.get(f"{API}/exports/count", params={"status": "archived"})
        assert r.status_code == 403
        assert other.get(f"{API}/exports/count", params={"status": "all"}).json()["total"] == 2
    _, ms = _account(admin, "mv", ["members"])
    assert ms.get(f"{API}/exports/count", params={"status": "archived"}).json()["total"] == 1


def test_statistics_and_report_count_archived_members_on_earlier_days(admin, hidden):
    admin.patch(f"{API}/club/modules", json={"exports": True})
    past = admin.get(f"{API}/statistics", params={"as_of": "2016-06-01"}).json()
    assert past["total"] == 3  # all three were members then, archived or not
    report = admin.get(f"{API}/statistics/report", params={"as_of": "2016-01-01"}).json()
    assert report["sections"][0]["total"]["total"] == 3
    now = admin.get(f"{API}/statistics").json()
    assert now["total"] == 1
    with db.session() as s:  # the same from the module itself
        assert statistics.compute(s, date(2016, 6, 1), 5, "en").total == 3


def test_archived_member_cannot_be_changed(admin, hidden):
    r = admin.patch(f"{API}/members/{hidden['gone']['id']}", json={"city": "Bonn"})
    assert r.status_code == 409 and r.json()["code"] == "member_archived"


# --- unarchive and rejoin --------------------------------------------------------------------------------------------

def test_unarchive_brings_the_member_back(admin):
    m = former(admin)
    archive_it(admin, m["id"])
    assert names(admin, status="left") == []
    assert admin.post(f"{API}/members/{m['id']}/unarchive").status_code == 200
    assert names(admin, status="left") == ["Fritz"]
    assert admin.post(f"{API}/members/{m['id']}/unarchive").json()["code"] == "not_archived"


def test_rejoin_of_an_archived_member_unarchives_with_the_same_number(admin):
    m = former(admin, left="2020-06-30")
    archive_it(admin, m["id"])
    r = admin.post(f"{API}/members/{m['id']}/rejoin", json={"joined_on": day(0)})
    assert r.status_code == 200, r.text
    got = r.json()
    assert got["archived_on"] is None and got["member_no"] == m["member_no"] and got["status"] == "active"
    assert got["earlier"][0]["left_on"] == "2020-06-30"
    assert names(admin) == ["Fritz"]


# --- deleting: the setting and the typed confirmation ----------------------------------------------------------------

def test_delete_needs_the_typed_name_and_the_board(admin):
    m = former(admin, "Zoë", "Müller")
    assert delete(admin, m["id"]).json()["code"] == "delete_confirm"
    assert delete(admin, m["id"], "Zoe Mueller").json()["code"] == "delete_confirm"
    _, ms = _account(admin, "mv", ["members"])
    assert delete(ms, m["id"], "Zoë Müller").status_code == 403
    r = delete(admin, m["id"], "  zoe   MÜLLER ")  # case, accents and spaces do not count
    assert r.status_code == 200 and r.json() == {"ok": True, "archived": False}
    assert admin.get(f"{API}/members/{m['id']}").status_code == 404


def test_always_archive_turns_delete_into_archive(admin):
    r = admin.patch(f"{API}/members/archive/settings", json={"always_archive": True})
    assert r.status_code == 200 and r.json()["always_archive"] is True
    m = former(admin)
    _, ms = _account(admin, "mv", ["members"])
    r = delete(ms, m["id"])  # the membership role may: it only archives
    assert r.status_code == 200 and r.json() == {"ok": True, "archived": True}
    assert admin.get(f"{API}/members/{m['id']}").json()["archived_on"] == day(0)
    assert delete(admin, m["id"], "Fritz Früher").json()["code"] == "already_archived"
    current = member(admin, "Anna")
    # a current member is no former member: the membership role is refused ...
    assert delete(ms, current["id"], "Anna Muster").json()["code"] == "archive_current"
    assert admin.get(f"{API}/members/{current['id']}").status_code == 200
    # ... the board deletes one entered by mistake for good, with the typed name (review, finding 3)
    assert delete(admin, current["id"]).json()["code"] == "delete_confirm"
    assert delete(admin, current["id"], "Anna Muster").json() == {"ok": True, "archived": False}
    # off again: deleting deletes
    admin.patch(f"{API}/members/archive/settings", json={"always_archive": False})
    other = former(admin, "Otto")
    assert delete(admin, other["id"], "Otto Früher").json()["archived"] is False


def test_purge_only_archived_board_only_with_name(admin):
    m = former(admin)
    assert purge(admin, m["id"], "Fritz Früher").json()["code"] == "not_archived"
    archive_it(admin, m["id"])
    _, ms = _account(admin, "mv", ["members"])
    assert purge(ms, m["id"], "Fritz Früher").status_code == 403
    assert purge(admin, m["id"], "Fritz").json()["code"] == "delete_confirm"
    # works with "always archive" on as well
    admin.patch(f"{API}/members/archive/settings", json={"always_archive": True})
    assert purge(admin, m["id"], "Fritz Früher").status_code == 200
    assert admin.get(f"{API}/members/{m['id']}").status_code == 404


# --- every forget hook on final deletion -----------------------------------------------------------------------------

def test_final_deletion_runs_every_hook(admin):
    privacy, _ = texts(admin)
    child = member(admin, "Kim", "Kind", contacts=[{"kind": "guardian", "name": "Eva Kind", "email": "e@x.org"}])
    other = member(admin, "Ole", "Anders")
    # a cancellation in the past: a PDF in the file store, then a former member
    r = admin.post(f"{API}/members/{child['id']}/cancel", json={"notice_on": "2025-01-10", "via": "letter"})
    assert r.status_code == 200, r.text
    admin.patch(f"{API}/club/contacts", json={"contact_member_id": child["id"], "deputy_member_id": other["id"]})
    contact_id = admin.get(f"{API}/members/{child['id']}").json()["contacts"][0]["id"]
    seen: list[int] = []
    archive.on_forget(lambda s, mid: seen.append(mid))  # a module of another branch (the website)
    with db.session(write=True) as s:
        s.add(Consent(member_id=child["id"], text_id=privacy["id"], agreed=True, via="paper"))
        msg = Message(audience_kind="members", **named([(child["id"], "Kim Kind"), (other["id"], "Ole Anders")]),
                      channels="email", subject="S")
        s.add(msg)
        s.flush()
        s.add_all([
            MessageRecipient(message_id=msg.id, member_id=child["id"], name="Kim Kind", channel="email",
                             people=json.dumps([f"m{child['id']}"]), status="sent"),
            MessageRecipient(message_id=msg.id, contact_id=contact_id, name="Eva Kind", about="Kim Kind",
                             address="e@x.org", channel="email", people=json.dumps([f"c{contact_id}"]),
                             status="sent"),
            MessageRecipient(message_id=msg.id, member_id=other["id"], name="Ole Anders", channel="email",
                             people=json.dumps([f"m{other['id']}"]), status="sent")])
        data = mailserver.load_data(s)
        data.addresses.append(mailserver.FunctionAddress(id=1, local="kasse", kind="function",
                                                         member_ids=[child["id"], other["id"]]))
        mailserver.store_data(s, data)
        stored = StoredFile(store="folder", name="x.csv", media_type="text/csv", size=1, sha256="",
                            location=".temporary/x.csv")
        s.add(stored)
        s.flush()
        s.add(MemberExport(actor="admin:anna", file_id=stored.id))
        docs = list(s.scalars(select(MemberDocument).where(MemberDocument.member_id == child["id"])))
        file_ids = [d.file_id for d in docs]
        message_id = msg.id
    assert file_ids
    assert archive_it(admin, child["id"]).status_code == 200
    assert purge(admin, child["id"], "Kim Kind").status_code == 200
    with db.session() as s:
        assert s.get(Member, child["id"]) is None
        assert s.scalar(select(func.count()).select_from(MemberDocument)) == 0  # documents
        assert all(s.get(StoredFile, i) is None for i in file_ids)  # their files
        assert s.scalar(select(func.count()).select_from(Consent)) == 0  # consents
        assert s.scalar(select(func.count()).select_from(MemberContact).where(
            MemberContact.id == contact_id)) == 0  # contacts
        assert s.scalar(select(func.count()).select_from(MemberExport)) == 0  # prepared exports
        rows = {r.status: r for r in s.scalars(select(MessageRecipient))}
        log = list(s.scalars(select(MessageRecipient).order_by(MessageRecipient.id)))
        assert [(r.name, r.about, r.address) for r in log[:2]] == [("", "", ""), ("", "", "")]
        assert log[2].name == "Ole Anders" and len(rows) == 1  # the others stay, statuses too
        assert mailserver.load_data(s).addresses[0].member_ids == [other["id"]]  # mail function address
    club = admin.get(f"{API}/club/contacts").json()  # club contact person
    assert club["own_contact_member_id"] is None and club["deputy"]["member_id"] == other["id"]
    assert seen == [child["id"]]  # hooks of other modules
    detail = admin.get(f"{API}/messages/{message_id}").json()
    assert "(deleted person)" in [r["name"] for r in detail["recipients"]]


# --- retention -------------------------------------------------------------------------------------------------------

def _with_today(monkeypatch, d: date) -> None:
    monkeypatch.setattr(archive, "today", lambda: d)


def test_retention_boundary_day(admin, monkeypatch):
    m = former(admin, left="2015-06-30")
    archive_it(admin, m["id"])
    _with_today(monkeypatch, date(2025, 12, 31))  # the last day of the 10 years after the end of 2015
    assert archive.run_daily() == 0
    page = admin.get(f"{API}/members/archive").json()
    assert page["items"][0]["retention_until"] == "2025-12-31" and page["items"][0]["due"] is False
    _with_today(monkeypatch, date(2026, 1, 1))
    assert archive.run_daily() == 1
    with db.session() as s:
        assert s.get(Member, m["id"]).retention_due_on == "2026-01-01"
    assert admin.get(f"{API}/members/archive/due").json() == {"due": 1, "failed_jobs": {}}
    assert admin.get(f"{API}/members/archive", params={"due": True}).json()["total"] == 1
    assert admin.get(f"{API}/members/{m['id']}").json()["retention_due"] is True
    # nothing is deleted by itself
    with db.session() as s:
        assert s.get(Member, m["id"]) is not None


def test_retention_counts_from_a_later_fee_run(admin, monkeypatch):
    m = former(admin, left="2015-12-31")
    with db.session(write=True) as s:  # the second half of 2015 was collected in January 2016
        run = FeeRun(period_start="2015-07-01", period_end="2015-12-31", status="final",
                     finalized_at="2016-01-15T10:00:00+00:00")
        s.add(run)
        s.flush()
        s.add(FeeItem(run_id=run.id, payer_member_id=None, payer_name="Familie", amount_cents=100,
                      lines=json.dumps([{"member_id": m["id"], "name": "Fritz"}])))
    archive_it(admin, m["id"])
    _with_today(monkeypatch, date(2026, 1, 1))
    assert archive.run_daily() == 0
    assert admin.get(f"{API}/members/archive").json()["items"][0]["retention_until"] == "2026-12-31"


def test_retention_setting_marks_and_unmarks(admin):
    m = former(admin, left="2010-03-31")
    archive_it(admin, m["id"])  # archiving marks at once: 2010 + 10 is over
    assert admin.get(f"{API}/members/archive/due").json()["due"] == 1
    r = admin.patch(f"{API}/members/archive/settings", json={"retention_years": 30})
    assert r.json() == {"always_archive": False, "retention_years": 30}
    assert admin.get(f"{API}/members/archive/due").json()["due"] == 0
    admin.patch(f"{API}/members/archive/settings", json={"retention_years": 10})
    assert admin.get(f"{API}/members/archive/due").json()["due"] == 1
    assert admin.patch(f"{API}/members/archive/settings", json={"retention_years": 0}).status_code == 422
    # unarchiving clears the mark
    admin.post(f"{API}/members/{m['id']}/unarchive")
    assert admin.get(f"{API}/members/archive/due").json()["due"] == 0


def test_daily_job_marks(admin):
    m = former(admin, left="2001-01-31")
    archive_it(admin, m["id"])
    with db.session(write=True) as s:
        s.get(Member, m["id"]).retention_due_on = None
    jobs.run_daily()
    with db.session() as s:
        assert s.get(Member, m["id"]).retention_due_on == day(0)


def test_archive_list_search_and_filters(admin):
    a = former(admin, "Anton", "Alt", left="2012-05-31")
    b = member(admin, "Berta", "Bald", joined=day(20))
    admin.post(f"{API}/members/{b['id']}/cancel", json={"notice_on": day(0), "via": "letter"})
    c = former(admin, "Cäsar", "Neu", left=day(-3))
    for x in (a, b, c):
        assert archive_it(admin, x["id"]).status_code == 200
    first = lambda **q: [r["first_name"] for r in admin.get(f"{API}/members/archive", params=q).json()["items"]]  # noqa: E731
    assert first() == ["Anton", "Berta", "Cäsar"]
    assert first(q="casar") == ["Cäsar"]
    assert first(kind="withdrawn") == ["Berta"]
    assert first(kind="left", sort="left_on") == ["Cäsar", "Anton"]
    assert first(left_to="2013-01-01") == ["Anton"]
    assert first(due=True) == ["Anton"]


# --- rights ----------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize(("role", "archive_ok", "list_ok", "purge_ok", "settings_ok"), [
    ("board", True, True, True, True),
    ("members", True, True, False, False),
    ("treasurer", False, False, False, False),
    ("messages", False, False, False, False),
    ("backup", False, False, False, False),
])
def test_rights_matrix(admin, role, archive_ok, list_ok, purge_ok, settings_ok):
    m = former(admin)
    _, c = _account(admin, f"x{role}", [role])
    expect = lambda ok: 200 if ok else 403  # noqa: E731
    assert archive_it(c, m["id"]).status_code == expect(archive_ok)
    if not archive_ok:
        archive_it(admin, m["id"])
    assert c.get(f"{API}/members/archive").status_code == expect(list_ok)
    assert c.get(f"{API}/members/archive/due").status_code == expect(list_ok)
    assert c.patch(f"{API}/members/archive/settings", json={"retention_years": 12}).status_code == \
        expect(settings_ok)
    assert c.post(f"{API}/members/{m['id']}/unarchive").status_code == expect(archive_ok)
    if archive_ok:
        archive_it(c, m["id"])
    assert purge(c, m["id"], "Fritz Früher").status_code == expect(purge_ok)


# --- the website (homepage module) -----------------------------------------------------------------------------------

def test_hidden_on_the_website(admin):
    from .test_homepage import agree, data_url, jpeg, ok, resolve, topics

    admin.patch(f"{API}/club/modules", json={"homepage": True})
    texts = topics(admin, photos=True, contact=True)
    kept = member(admin, "Paula", "Weg", email="p@x.org")
    gone = member(admin, "Archie", "Weg", email="a@x.org")
    for m in (kept, gone):
        agree(admin, m["id"], texts["contact_public"])
        agree(admin, m["id"], texts["photos_website"])
    cal = ok(admin.post(f"{API}/homepage/pages", json={"title": "Calendar", "kind": "calendar"}))
    admin.post(f"{API}/homepage/status", json={"kind": "page", "id": cal["id"], "status": "published",
                                               "updated_at": next(p for p in admin.get(f"{API}/homepage/pages")
                                                                  .json()["items"] if p["id"] == cal["id"])
                                               ["updated_at"]})
    event = ok(admin.post(f"{API}/homepage/events", json={"title": "Cup", "start_date": "2099-03-01",
                                                          "contact_member_id": gone["id"], "publish": True}))
    photo = ok(admin.post(f"{API}/homepage/photos", json={"large": data_url(jpeg()), "member_ids": [gone["id"]]}))
    assert ok(resolve(event["path"]))["event"]["contact"]["email"] == "a@x.org"
    # leaves and is archived
    with db.session(write=True) as s:
        s.get(Member, gone["id"]).left_on = day(-1)
    assert archive_it(admin, gone["id"]).status_code == 200
    people = admin.get(f"{API}/homepage/people", params={"q": "Weg"}).json()["items"]
    assert [p["first_name"] for p in people] == ["Paula"]  # contact and tag pickers
    assert ok(resolve(event["path"]))["event"]["contact"] is None  # no public contact any more
    r = admin.post(f"{API}/homepage/events", json={"title": "New", "start_date": "2099-04-01",
                                                   "contact_member_id": gone["id"]})
    assert r.json()["code"] == "member_archived"
    r = admin.post(f"{API}/homepage/photos", json={"large": data_url(jpeg()), "member_ids": [gone["id"]]})
    assert r.json()["code"] == "member_archived"
    # what was set before stays (the photo still shows the person), also when saved again
    r = admin.patch(f"{API}/homepage/photos/{photo['id']}", json={"member_ids": [gone["id"], kept["id"]]})
    assert r.status_code == 200, r.text
    # deleted for good: the photo tag becomes an unknown person, which keeps the photo off the website
    assert purge(admin, gone["id"], "Archie Weg").status_code == 200
    again = next(p for p in admin.get(f"{API}/homepage/photos").json()["items"] if p["id"] == photo["id"])
    assert not again["allowed"] and None in [b["member_id"] for b in again["blockers"]]
    with db.session() as s:
        assert s.get(Member, gone["id"]) is None


# --- fee runs of members deleted for good: anonymised after the run's own retention ----------------------------------

def test_fee_runs_are_anonymised_after_their_retention(admin, monkeypatch):
    from app import feeforget

    from .test_feeruns import SCHEMA, WHEN, setup_club

    mum, kid, single, _ = setup_club(admin)
    run = admin.post(f"{API}/fees/runs", json={"period_start": "2026-01-01"}).json()
    admin.post(f"{API}/fees/runs/{run['id']}/finalize", json={"collection_date": WHEN})
    _collected()  # the debits went through (unsettled claims keep their payer: payments)
    # Eva (who paid for the family) and her son leave, are archived and deleted for good
    # (at the end of the half-year the run collected, and the family has no payer any more)
    with db.session(write=True) as s:
        for mid in (mum["id"], kid["id"]):
            s.get(Member, mid).left_on = "2026-06-30"
    family = admin.get(f"{API}/members/{mum['id']}").json()["family"]["id"]
    admin.patch(f"{API}/families/{family}", json={"payer_member_id": None})
    for m in (mum, kid):
        assert archive_it(admin, m["id"]).status_code == 200
        assert purge(admin, m["id"], f"{m['first_name']} Muster").status_code == 200
    # the books stay complete during the run's retention period
    detail = admin.get(f"{API}/fees/runs/{run['id']}").json()
    eva = next(i for i in detail["items"] if i["payer_name"] == "Eva Muster")
    assert eva["payer_member_id"] is None and eva["iban_hint"] and eva["mandate_ref"]
    assert {x["name"] for x in eva["lines"]} == {"Eva Muster", "Ben Muster"}
    db_run = _fee_run(run["id"])  # end of the year the period ended (or the run was made final, if later) + 10
    until = feeforget.run_retention_until(db_run, 10)
    assert until == date(int(max(db_run.period_end, db_run.finalized_at[:10])[:4]) + 10, 12, 31)
    _with_today(monkeypatch, until)  # the last day: nothing yet
    archive.run_daily()
    assert admin.get(f"{API}/fees/runs/{run['id']}").json()["items"] == detail["items"]
    _with_today(monkeypatch, until + timedelta(days=1))
    archive.run_daily()
    after = admin.get(f"{API}/fees/runs/{run['id']}").json()
    items = {i["id"]: i for i in after["items"]}
    gone = items[eva["id"]]
    assert (gone["payer_name"], gone["iban_hint"], gone["mandate_ref"]) == ("", "", "")
    assert {x["name"] for x in gone["lines"]} == {""}
    assert gone["amount_cents"] == eva["amount_cents"] and after["total_cents"] == detail["total_cents"]
    jo = next(i for i in after["items"] if i["payer_name"] == "Jo Muster")  # the others stay as they were
    assert jo["iban_hint"] and jo["lines"][0]["name"] == "Jo Muster"
    text = admin.get(f"{API}/fees/runs/{run['id']}/file").content.decode()
    SCHEMA.validate(text)  # still a valid file
    assert "DE89370400440532013000" not in text and "Eva" not in text and feeforget.DELETED_NAME in text
    assert "DE02120300000000202051" in text and "<CtrlSum>150.00</CtrlSum>" in text
    with db.session() as s:
        assert s.scalar(select(func.count()).select_from(StoredFile)) == 1  # the old file went
        assert all(i.forgotten == "{}" for i in s.scalars(select(FeeItem)))
    with db.session(write=True) as s:  # done once: a second night changes nothing
        assert feeforget.anonymise_due(s, 10, until + timedelta(days=2)) == 0


def _fee_run(run_id: int) -> FeeRun:
    with db.session() as s:
        run = s.get(FeeRun, run_id)
        s.expunge(run)
        return run



# --- review of the archive (Fable), each finding with its regression test --------------------------------------------

def test_every_change_of_an_archived_member_is_refused(admin):
    """Finding 1: one guard in every command that changes a member."""
    from .test_portal import texts as consent_texts

    privacy, _ = consent_texts(admin)
    admin.patch(f"{API}/fees/settings", json={"creditor_name": "TSV", "creditor_iban": "DE02120300000000202051",
                                               "creditor_id": "DE98ZZZ09999999999"})
    m = member(admin, "Wanda", joined=day(20))
    admin.post(f"{API}/members/{m['id']}/cancel", json={"notice_on": day(0), "via": "letter"})  # withdrawn
    left = former(admin, "Lutz", left="2020-06-30")
    admin.post(f"{API}/members/{left['id']}/rejoin", json={"joined_on": "2021-01-01"})
    admin.patch(f"{API}/members/{left['id']}", json={"left_on": day(-1)})
    for x in (m, left):
        assert archive_it(admin, x["id"]).status_code == 200
    calls = [
        ("POST", f"/members/{m['id']}/cancel/withdraw", {}),  # would make the withdrawn person a member again
        ("POST", f"/members/{left['id']}/cancel", {"notice_on": day(0), "via": "letter"}),
        ("POST", f"/members/{m['id']}/cancel-link", {}),
        ("POST", f"/members/{m['id']}/consents", {"answers": {str(privacy["id"]): True}}),
        ("PATCH", f"/members/{m['id']}/fee", {"exempt": True}),
        ("PUT", "/fees/admissions/waiver", {"member_id": m["id"], "department_id": None, "due_on": m["joined_on"],
                                            "waived_all": True, "reason": "x"}),
        ("POST", f"/members/{left['id']}/rejoin/undo", {}),
        ("PATCH", f"/members/{m['id']}", {"city": "Bonn"}),
    ]
    for method, path, body in calls:
        r = admin.request(method, API + path, json=body)
        assert r.status_code == 409 and r.json()["code"] == "member_archived", (path, r.text)
    with db.session() as s:
        assert s.get(Member, m["id"]).withdrawn_on is not None


def test_archived_member_gets_no_mailbox(mail):  # noqa: F811 - the fixture
    """Finding 1: mail_mailbox_create uses the shared guard."""
    m = former(mail)
    archive_it(mail, m["id"])
    r = mail.post(f"{API}/mail/mailboxes", json={"member_id": m["id"], "local": "fritz"})
    assert r.status_code == 409 and r.json()["code"] == "member_archived", r.text


def test_message_audiences_leave_archived_out(admin):
    """Finding 1: group, department and club audiences."""
    dep = admin.post(f"{API}/departments", json={"name": "Ball"}).json()["id"]
    grp = admin.post(f"{API}/groups", json={"name": "U10", "department_id": dep}).json()["id"]
    member(admin, "Bleibt", email="b@x.org", departments=[{"department_id": dep, "joined_on": "2015-01-01"}],
           groups=[{"group_id": grp}])
    gone = former(admin, "Weg", email="w@x.org", departments=[{"department_id": dep, "joined_on": "2015-01-01"}],
                  groups=[{"group_id": grp}])
    archive_it(admin, gone["id"])
    for audience in ({"kind": "group", "ids": [grp]}, {"kind": "department", "ids": [dep]}, {"kind": "club"}):
        r = admin.post(f"{API}/messages/preview", json={"audience": audience, "subject": "S", "body": "B",
                                                         "kind": "info", "route": "email"})
        assert r.status_code == 200, r.text
        assert [p["name"] for p in r.json()["people"]] == ["Bleibt Muster"], audience


def test_archived_member_is_still_charged_for_the_period_they_left_in(admin):
    """Finding 1 (fee-run selection): archived members count only in periods begun before the archiving."""
    from .test_feeruns import CREDITOR, SIGNED

    admin.patch(f"{API}/fees/settings", json=CREDITOR)
    admin.post(f"{API}/fees/rates", json={"amount_cents": 6000, "valid_from": "2020-01-01"})
    m = former(admin, iban="DE89370400440532013000", account_holder="Fritz Früher", mandate_signed_on=SIGNED)
    archive_it(admin, m["id"])
    start = date(today().year, 1 if today().month <= 6 else 7, 1)
    if day(-1) < start.isoformat():  # left in the previous period: that one, then
        start = date(start.year - (start.month == 1), 7 if start.month == 1 else 1, 1)
    run = admin.post(f"{API}/fees/runs", json={"period_start": start.isoformat(), "unfinished_ok": True}).json()
    assert [i["payer_name"] for i in run["items"]] == ["Fritz Früher"], run


def test_archived_page_reading_rights(admin):
    """Finding 6: the treasurer reads (Kristian: "Ja, nur lesen"), the messages role does not."""
    m = former(admin, iban="DE89370400440532013000", account_holder="Fritz Früher")
    archive_it(admin, m["id"])
    _, cash = _account(admin, "kasse", ["treasurer"])
    _, post = _account(admin, "post", ["messages"])
    assert cash.get(f"{API}/members/{m['id']}").status_code == 200
    assert cash.get(f"{API}/members/{m['id']}/bank").status_code == 200
    assert cash.get(f"{API}/members/{m['id']}/documents").status_code == 200
    r = cash.patch(f"{API}/members/{m['id']}", json={"account_holder": "X"})
    assert r.status_code == 409 and "board or the membership role" in r.json()["detail"]
    for path in ("", "/documents"):
        assert post.get(f"{API}/members/{m['id']}{path}").status_code == 403
    active = member(admin, "Anna")
    assert post.get(f"{API}/members/{active['id']}").status_code == 200  # only archived records are closed


def test_family_payer_is_neither_archived_nor_deleted(admin):
    """Findings 4 and 5."""
    payer = former(admin, "Paul")
    kid = former(admin, "Kim")
    fam = admin.post(f"{API}/families", json={"name": "Früher", "member_ids": [payer["id"], kid["id"]],
                                              "payer_member_id": payer["id"]}).json()
    r = archive_it(admin, payer["id"])
    assert r.status_code == 409 and r.json()["code"] == "archive_family_payer" and "Früher" in r.json()["detail"]
    assert delete(admin, payer["id"], "Paul Früher").json()["code"] == "delete_family_payer"
    admin.patch(f"{API}/families/{fam['id']}", json={"payer_member_id": None})
    assert archive_it(admin, payer["id"]).status_code == 200


def _collected() -> None:
    """The daily job, far ahead: every SEPA debit of a final run counts as collected (payments/core.py)."""
    from app.payments import core

    with db.session(write=True) as s:
        core.book_assumed(s, date(2099, 1, 1))


def test_delete_refused_while_fees_are_open_or_in_a_draft(admin, monkeypatch):
    """Finding 4: no fees get lost, and a missing payer stops the finalisation."""
    from .test_feeruns import CREDITOR, SIGNED, WHEN

    admin.patch(f"{API}/fees/settings", json=CREDITOR)
    admin.post(f"{API}/fees/rates", json={"amount_cents": 6000, "valid_from": "2020-01-01"})
    bank = {"iban": "DE89370400440532013000", "mandate_signed_on": SIGNED}
    stay = member(admin, "Bleibt", joined="2024-01-01", account_holder="Bleibt Muster", **bank)
    gone = member(admin, "Geht", joined="2024-01-01", left_on="2024-12-31", account_holder="Geht Muster", **bank)
    first = admin.post(f"{API}/fees/runs", json={"period_start": "2024-01-01"}).json()
    # in a draft fee run
    assert delete(admin, gone["id"], "Geht Muster").json()["code"] == "delete_in_draft"
    admin.post(f"{API}/fees/runs/{first['id']}/finalize", json={"collection_date": WHEN})
    _collected()
    # H2 2024 has no final run yet: its fees are not collected
    r = delete(admin, gone["id"], "Geht Muster")
    assert r.json()["code"] == "delete_fees_open" and r.json()["args"][0] == "2024-07-01"
    second = admin.post(f"{API}/fees/runs", json={"period_start": "2024-07-01"}).json()
    admin.post(f"{API}/fees/runs/{second['id']}/finalize", json={"collection_date": WHEN})
    # its debit is not confirmed yet: it may still come back (payments, decisions 2026-12-21)
    assert delete(admin, gone["id"], "Geht Muster").json()["code"] == "delete_debit_unconfirmed"
    _collected()
    assert delete(admin, gone["id"], "Geht Muster").json() == {"ok": True, "archived": False}
    # a payer deleted after a draft was made: finalising stops instead of leaving them out silently
    third = admin.post(f"{API}/fees/runs", json={"period_start": "2025-01-01"}).json()
    with db.session(write=True) as s:  # deleted behind the draft's back (the delete command refuses that)
        s.delete(s.get(Member, stay["id"]))
    from app import feeruns

    monkeypatch.setattr(feeruns, "_fingerprint", lambda _: "same")  # past the check for changed data
    r = admin.post(f"{API}/fees/runs/{third['id']}/finalize", json={"collection_date": WHEN})
    assert r.status_code == 409 and r.json()["code"] == "payer_missing"


def test_message_log_forgets_by_id_also_an_old_name(admin):
    """Finding 7: chosen members by stored id (the name changed since); a message to them alone loses its text."""
    from .test_messages import setup_mail

    setup_mail(admin)
    m = former(admin, "Fritz", email="f@x.org")
    o = member(admin, "Ole", email="o@x.org")
    alone = admin.post(f"{API}/messages", json={"audience": {"kind": "members", "ids": [m["id"]]},
                                                 "subject": "Für dich", "body": "Persönlich", "kind": "duty",
                                                 "route": "email"}).json()
    both = admin.post(f"{API}/messages", json={"audience": {"kind": "members", "ids": [m["id"], o["id"]]},
                                                "subject": "Euch", "body": "Beide", "kind": "duty",
                                                "route": "email"}).json()
    admin.patch(f"{API}/members/{m['id']}", json={"first_name": "Fred"})  # renamed after the message went out
    archive_it(admin, m["id"])
    assert purge(admin, m["id"], "Fred Früher").status_code == 200
    with db.session() as s:
        a, b = s.get(Message, alone["id"]), s.get(Message, both["id"])
        assert (a.subject, a.body) == ("", "") and a.body_cleared_at is not None
        assert json.loads(b.audience_names) == ["", "Ole Muster"] and b.subject == "Euch"
        names = sorted(r.name for r in s.scalars(select(MessageRecipient)))
    assert names == ["", "", "Ole Muster"]


def test_finalising_a_run_updates_the_marks(admin):
    """Finding 11: a final run can change the retention of archived members; the marks follow at once."""
    from .test_feeruns import CREDITOR, WHEN

    admin.patch(f"{API}/fees/settings", json=CREDITOR)
    admin.post(f"{API}/fees/rates", json={"amount_cents": 6000, "valid_from": "2020-01-01"})
    member(admin, "Zahlt", iban="DE89370400440532013000", account_holder="Zahlt Muster",
           mandate_signed_on=(today() - timedelta(days=30)).isoformat())
    m = former(admin, left="2001-01-31")
    archive_it(admin, m["id"])
    with db.session(write=True) as s:
        s.get(Member, m["id"]).retention_due_on = None
    run = admin.post(f"{API}/fees/runs", json={"period_start": "2024-01-01"}).json()
    admin.post(f"{API}/fees/runs/{run['id']}/finalize", json={"collection_date": WHEN})
    assert admin.get(f"{API}/members/archive/due").json()["due"] == 1


def test_one_job_failing_does_not_stop_the_other(admin, monkeypatch):
    """Finding 11: separate tries in the daily job."""
    from app import feeruns

    m = former(admin, left="2001-01-31")
    archive_it(admin, m["id"])
    with db.session(write=True) as s:
        s.get(Member, m["id"]).retention_due_on = None

    def broken(s):
        raise RuntimeError("draft failed")

    monkeypatch.setattr(feeruns, "auto_draft", broken)
    jobs.run_daily()
    assert admin.get(f"{API}/members/archive/due").json()["due"] == 1


def test_archive_list_shows_the_mailbox_and_one_query_for_departments(admin):
    dep = admin.post(f"{API}/departments", json={"name": "Ball"}).json()["id"]
    m = former(admin, departments=[{"department_id": dep, "joined_on": "2000-01-01"}])
    archive_it(admin, m["id"])
    with db.session(write=True) as s:
        data = mailserver.load_data(s)
        data.mailboxes.append(mailserver.Mailbox(member_id=m["id"], local="fritz", quota_mb=100, created_at="x"))
        mailserver.store_data(s, data)
        cfg = mailserver.load_config(s)
        cfg.domain = "verein.example"
        __import__("app.settings", fromlist=["store"]).store(s, "mail_config", cfg)
    row = admin.get(f"{API}/members/archive").json()["items"][0]
    assert row["departments"] == ["Ball"] and row["mailbox"].startswith("fritz@")


def test_duplicates_of_archived_members_are_marked(admin):
    """Finding 12: sign-ups and the member import name an archived former member as such."""
    import base64

    from app import portal

    m = member(admin, "Mia", "Neu", joined="2020-01-01", birth_date="2014-05-01", left_on="2022-12-31")
    archive_it(admin, m["id"])
    with db.session() as s:
        hits = portal._duplicates(s, {"first_name": "Mia", "last_name": "Neu", "birth_date": "2014-05-01"})
    assert [(h.id, h.archived) for h in hits] == [(m["id"], True)]
    csv = "Vorname;Nachname;Geburtsdatum;Eintritt\nMia;Neu;01.05.2014;01.01.2024\n"
    r = admin.post(f"{API}/members/import/preview", json={"file": base64.b64encode(csv.encode()).decode()})
    row = r.json()["rows"][0]
    assert row["duplicate_of"] == m["id"] and any("archived" in x for x in row["texts"]), row


def test_a_failing_hook_keeps_member_and_files(admin):
    """Finding 14: final deletion is all or nothing."""
    from app.config import settings

    m = member(admin, "Kim", "Kind")
    admin.post(f"{API}/members/{m['id']}/cancel", json={"notice_on": "2025-01-10", "via": "letter"})
    archive_it(admin, m["id"])
    with db.session() as s:
        doc = s.scalars(select(MemberDocument)).one()
        path = settings().data_dir / "files" / s.get(StoredFile, doc.file_id).location

    def broken(s, mid):
        raise RuntimeError("website down")

    archive.on_forget(broken)
    with pytest.raises(RuntimeError), db.session(write=True) as s:
        archive.delete_for_good(s, s.get(Member, m["id"]))
    with db.session() as s:
        assert s.get(Member, m["id"]) is not None and s.scalars(select(MemberDocument)).one() is not None
    assert path.exists()


# --- final review ----------------------------------------------------------------------------------------------------

def test_final_c2_a_failing_daily_hook_stops_no_other_and_is_shown(admin, monkeypatch, caplog):
    m = former(admin, left="2001-01-31")
    archive_it(admin, m["id"])
    with db.session(write=True) as s:
        s.get(Member, m["id"]).retention_due_on = None
    ran: list[str] = []
    broken = True

    def first(s, years, today_):
        ran.append("first")

    def failing(s, years, today_):
        s.add(FeeRun(period_start="2020-01-01", period_end="2020-12-31"))  # goes back with the failure
        s.flush()
        if broken:
            raise RuntimeError("fault")

    def last(s, years, today_):
        ran.append("last")

    failing.__module__ = "app.donations.core"
    for hook in (first, failing, last):
        archive.on_daily(hook)
    jobs.run_daily()
    assert ran == ["first", "last"] and "donations" in caplog.text
    with db.session() as s:
        assert s.get(Member, m["id"]).retention_due_on == day(0)
        assert s.scalar(select(func.count()).select_from(FeeRun)) == 0
    assert admin.get(f"{API}/members/archive/due").json() == {"due": 1, "failed_jobs": {"donations": day(0)}}
    # the day it began stays; only the board sees it; it goes once the job works again
    tomorrow = jobs._now() + timedelta(days=1)
    monkeypatch.setattr(jobs, "_now", lambda: tomorrow)
    jobs.run_daily()
    assert admin.get(f"{API}/members/archive/due").json()["failed_jobs"] == {"donations": day(0)}
    office = _account(admin, "maria", ["members"])[1]
    assert office.get(f"{API}/members/archive/due").json() == {"due": 1, "failed_jobs": {}}
    broken = False
    jobs.run_daily()
    assert admin.get(f"{API}/members/archive/due").json()["failed_jobs"] == {}


def test_final_c3_the_log_forgets_every_place_of_the_name(admin):
    """A payer named for two claims, beside an account of the board (no member): both places go, the others stay."""
    kim, ole = former(admin, "Kim", "Kind"), member(admin, "Ole", "Anders")
    archive_it(admin, kim["id"])
    with db.session(write=True) as s:
        s.add(Message(audience_kind="members", channels="email", subject="S", **named(
            [(kim["id"], "Kim Kind"), (None, "Anna Admin"), (kim["id"], "Kind, Kim"), (ole["id"], "Ole Anders")])))
    assert purge(admin, kim["id"], "Kim Kind").status_code == 200
    names = admin.get(f"{API}/messages").json()["items"][0]["audience_names"]
    assert names == ["(deleted person)", "Anna Admin", "(deleted person)", "Ole Anders"]
