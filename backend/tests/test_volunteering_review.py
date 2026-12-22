"""Review of work hours and honours (Fable, 2026-12-22): one test per finding, each seen failing without its fix; the
map of findings to tests is in docs/testing.md."""

import json
from datetime import date, datetime, timedelta
from io import BytesIO

import pytest
from openpyxl import load_workbook
from pypdf import PdfReader
from sqlalchemy import event, select

from app import db
from app.dates import today
from app.models import AuditLog, Member
from app.workhours.models import WhBooking, WhSignup

from .conftest import delete_member
from .test_workhours import API, LAST, code, fest, iso, link, member, ok


@pytest.fixture
def admin(admin):
    ok(admin.patch(f"{API}/club/modules", json={"workhours": True, "honours": True}))
    return admin


@pytest.fixture
def clock(monkeypatch):
    """Sets the club's wall clock."""
    def to(moment: datetime) -> None:
        monkeypatch.setattr("app.dates.wall_clock", lambda: moment)
        monkeypatch.setattr("app.workhours.core.wall_clock", lambda: moment)
    return to


def pdf_text(r) -> str:
    assert r.status_code == 200, r.text
    return "\n".join(p.extract_text() for p in PdfReader(BytesIO(r.content)).pages)


def family(admin, *ids: int, payer: int, name: str = "Jahr") -> int:
    return ok(admin.post(f"{API}/families", json={"name": name, "member_ids": list(ids),
                                                  "payer_member_id": payer}))["id"]


def book(admin, mid: int, day: str, minutes: int) -> dict:
    return ok(admin.post(f"{API}/workhours/bookings", json={"member_id": mid, "day": day, "minutes": minutes}))


def balances(admin, year: int = LAST) -> dict:
    return ok(admin.get(f"{API}/workhours/balances", params={"year": year}))


def close(admin, year: int = LAST) -> dict:
    ok(admin.post(f"{API}/workhours/close", json={"year": year, "check": balances(admin, year)["check"]}))
    return balances(admin, year)


def statement(admin, year: int = LAST, **params):
    return admin.get(f"{API}/workhours/statement", params={"year": year, **params})


def helper(client, token: str) -> dict:
    return ok(client.post(f"{API}/public/helper/page", json={"token": token}))


def sign(admin, slot: int, *ids: int) -> dict:
    out = {}
    for mid in ids:
        out = ok(admin.post(f"{API}/workhours/slots/{slot}/signups", json={"member_id": mid}))
    return out


def leaver(admin, first: str, days_ago: int = 5, **kw) -> int:
    return member(admin, first, left_on=iso(today() - timedelta(days=days_ago)),
                  notice_on=iso(today() - timedelta(days=90)), **kw)


# --- the year ---------------------------------------------------------------------------------------------------------

def test_1_the_statement_of_a_closed_year_keeps_the_family(admin):
    ok(admin.patch(f"{API}/workhours/settings", json={"family_cap": 900}))
    mum, dad = member(admin, "Mama", "Jahr"), member(admin, "Papa", "Jahr")
    kid = member(admin, "Kind", "Jahr", birth_date=f"{LAST - 10}-01-01")
    family(admin, mum, dad, kid, payer=dad)
    book(admin, mum, f"{LAST}-06-30", 300)
    book(admin, kid, f"{LAST}-07-01", 60)
    before = balances(admin)["accounts"][0]
    after = close(admin)["accounts"][0]
    assert after["people"] == before["people"] and after["capped"] and after["done"] == 360
    for who in (dad, mum):  # the payer and the others of the family
        text = pdf_text(statement(admin, member_id=who))
        assert "Who owes what" in text and "Mama Jahr" in text and "Kind Jahr" in text
        assert "5:00" in text and "6:00" in text and "0:00" not in text.split("Hours done")[1]
        assert "upper limit" in text
    # somebody deleted since: their name and hours go, the sum of the account stays
    ok(admin.post(f"{API}/workhours/reopen", json={"year": LAST}))
    ok(admin.patch(f"{API}/workhours/settings", json={"rate": 0}))  # no claim that holds the deletion back
    close(admin)
    assert delete_member(admin, mum).status_code == 200
    text = pdf_text(statement(admin, member_id=dad))
    assert "Mama" not in text and "(deleted person)" in text and "6:00" in text.split("Hours done")[1]


def test_2_statements_of_accounts_whose_payer_is_no_member_or_deleted(admin):
    parent = member(admin, "Vater", "Weg", left_on=f"{LAST - 1}-12-31", notice_on=f"{LAST - 1}-06-01")
    child = member(admin, "Tochter", "Weg", birth_date="2000-01-01")
    family(admin, parent, child, payer=parent, name="Weg")
    account = balances(admin)["accounts"][0]
    assert account["payer_id"] == parent and [p["member_id"] for p in account["people"]] == [child]
    assert "Tochter Weg" in pdf_text(statement(admin, member_id=parent))
    assert "Tochter Weg" in pdf_text(statement(admin, account=account["key"]))
    assert statement(admin, account="m999999").status_code == 404
    # a closed year whose payer was deleted since
    alone = member(admin, "Allein")
    book(admin, alone, f"{LAST}-05-05", 600)
    close(admin)
    assert delete_member(admin, alone).status_code == 200
    gone = next(a for a in balances(admin)["accounts"] if a["payer_id"] is None)
    assert "(deleted person)" in pdf_text(statement(admin, account=gone["key"]))


def test_13_a_closed_year_keeps_its_currency(admin):
    mid = member(admin, "Allein")
    close(admin)
    ok(admin.put(f"{API}/club/currency", json={"currency": "CHF"}))
    text = pdf_text(statement(admin, member_id=mid))
    assert "€150.00" in text and "€15.00" in text and "CHF" not in text
    csv = admin.get(f"{API}/workhours/export", params={"year": LAST, "format": "csv"}).content.decode("utf-8-sig")
    assert "€150.00" in csv and "CHF" not in csv
    assert "CHF" in pdf_text(statement(admin, year=today().year, member_id=mid))  # the open year follows the club's


def test_14_the_audit_log_names_the_year(admin):
    mid = member(admin, "Allein")
    close(admin)
    ok(admin.post(f"{API}/workhours/reopen", json={"year": LAST}))
    statement(admin, account=f"m{mid}")
    statement(admin)
    for path in ("workhours/export", "honours/assembly", "honours/birthdays"):
        assert admin.get(f"{API}/{path}", params={"year": LAST}).status_code == 200
    with db.session() as s:
        rows = [(a.command, a.target) for a in s.scalars(select(AuditLog).order_by(AuditLog.id))]
    year = str(LAST)
    assert rows[-7:] == [("workhours_close", year), ("workhours_reopen", year),
                         ("workhours_statement", f"{year}/m{mid}"), ("workhours_statement", year),
                         ("workhours_export", year), ("honours_assembly", year), ("honours_birthdays", year)]


def test_22_the_closing_day_is_the_clubs(admin):
    member(admin, "Allein")
    close(admin)
    from app.workhours.models import WhClose

    with db.session(write=True) as s:  # 23:30 UTC on 4 January is 5 January in Berlin
        s.get(WhClose, LAST).closed_at = f"{LAST + 1}-01-04T23:30:00+00:00"
    assert balances(admin)["closed_on"] == f"{LAST + 1}-01-05"


def test_28_the_excel_file_holds_numbers(admin):
    mid = member(admin, "Allein")
    book(admin, mid, f"{LAST}-05-05", 90)
    file = load_workbook(BytesIO(admin.get(f"{API}/workhours/export", params={"year": LAST}).content))
    accounts, hours = file.worksheets
    assert [c.value for c in accounts[2]][2:] == [10, 1.5, 8.5, 127.5]
    assert accounts[1][5].value.endswith("(EUR)")
    assert hours[2][4].value == 1.5


# --- the helper link --------------------------------------------------------------------------------------------------

def test_6_last_years_hours_stay_on_the_page_until_it_is_closed(admin, client):
    mum = member(admin, "Mama")
    token = link(admin, mum)
    assert [y["year"] for y in helper(client, token)["years"]] == [today().year]  # the club kept no hours last year
    page = ok(client.post(f"{API}/public/helper/report", json={
        "token": token, "member_id": mum, "day": f"{LAST}-12-30", "minutes": 90, "note": "Trikots"}))
    this, last = page["years"]
    assert (this["year"], last["year"], last["proposed"]) == (today().year, LAST, 90)
    assert [h["what"] for h in last["hours"]] == ["Trikots"] and last["accounts"][0]["missing"] == 600
    close(admin)
    assert [y["year"] for y in helper(client, token)["years"]] == [today().year]


def test_7_no_hours_for_days_before_the_membership(admin, client):
    new = member(admin, "Neu", joined_on=iso(today() - timedelta(days=10)))
    token = link(admin, new)
    body = {"token": token, "member_id": new, "minutes": 60, "note": "x"}
    before, after = iso(today() - timedelta(days=40)), iso(today() - timedelta(days=2))
    assert code(client.post(f"{API}/public/helper/report", json={**body, "day": before})) == "wh_not_member"
    ok(client.post(f"{API}/public/helper/report", json={**body, "day": after}))
    with db.session(write=True) as s:
        bid = s.scalar(select(WhBooking.id))
    assert code(admin.patch(f"{API}/workhours/bookings/{bid}", json={"day": before})) == "wh_not_member"
    with db.session(write=True) as s:  # a report from before the check
        b = s.get(WhBooking, bid)
        b.day, b.year = before, int(before[:4])
    assert code(admin.post(f"{API}/workhours/bookings/{bid}/confirm")) == "wh_not_member"


def test_8_members_read_a_closed_year_in_their_words(admin, client):
    lead, a = member(admin, "Lead"), member(admin, "Anna")
    token = link(admin, lead)
    slot = ok(admin.post(f"{API}/workhours/tasks", json={
        "name": "Silvester", "day": f"{LAST}-12-31", "lead_member_id": lead,
        "slots": [{"start_time": "20:00", "end_time": "21:00"}]}))["slots"][0]["id"]
    sid = sign(admin, slot, a)["signups"][0]["id"]
    close(admin)
    german = {"Accept-Language": "de"}
    calls = [client.post(f"{API}/public/helper/report", headers=german, json={
        "token": token, "member_id": lead, "day": f"{LAST}-12-30", "minutes": 60, "note": "x"})]
    if (today() - date(LAST, 12, 31)).days <= 60:  # the lead confirms shifts of the last 60 days
        calls.append(client.post(f"{API}/public/helper/confirm", headers=german, json={
            "token": token, "slot_id": slot, "outcomes": {str(sid): "done"}}))
    for r in calls:
        assert code(r) == "wh_year_closed_link" and "öffnen" not in r.json()["detail"]


def test_8_the_lead_too(admin, client, clock):
    clock(datetime(LAST + 1, 1, 5, 12, 0))
    test_8_members_read_a_closed_year_in_their_words(admin, client)


def test_9_apart_everybody_of_a_family_has_an_account_of_their_own(admin, client):
    a, b = member(admin, "Anna", "Fam", birth_date="1980-01-01"), member(admin, "Ben", "Fam", birth_date="1981-01-01")
    family(admin, a, b, payer=a)
    book(admin, a, iso(today()), 1200)
    token = link(admin, a)
    page = helper(client, token)
    assert page["family"]
    assert page["years"][0]["accounts"] == [{"first_name": "", "owed": 1200, "done": 1200, "missing": 0}]
    ok(admin.patch(f"{API}/workhours/settings", json={"family": False}))
    page = helper(client, token)
    assert not page["family"]
    assert page["years"][0]["accounts"] == [{"first_name": "Anna", "owed": 600, "done": 1200, "missing": 0},
                                            {"first_name": "Ben", "owed": 600, "done": 0, "missing": 600}]


@pytest.mark.parametrize("together", [True, False])
def test_10_the_helper_page_reads_one_family_not_the_club(admin, client, together):
    ok(admin.patch(f"{API}/workhours/settings", json={"family": together}))
    a, b = member(admin, "Anna", "Fam"), member(admin, "Ben", "Fam")
    family(admin, a, b, payer=a)
    token = link(admin, a)
    for i in range(5):
        member(admin, f"Andere{i}")
    seen: set[int] = set()

    def loaded(m, _):
        seen.add(m.id)

    event.listen(Member, "load", loaded)
    try:
        helper(client, token)
    finally:
        event.remove(Member, "load", loaded)
    assert seen == {a, b}


def test_17_the_waiting_list_is_left_until_the_shift_begins(admin, client, clock):
    a, b = member(admin, "Anna"), member(admin, "Ben")
    slot = fest(admin, days=30, needed=1)["slots"][0]  # 12:00
    sign(admin, slot["id"], a, b)
    tokens = {a: link(admin, a), b: link(admin, b)}
    day = datetime.fromisoformat(slot["day"])
    clock(day.replace(hour=10))
    for who, may in ((a, False), (b, True)):
        row = helper(client, tokens[who])["signups"][0]
        assert row["cancellable"] is may
        r = client.post(f"{API}/public/helper/cancel", json={"token": tokens[who], "signup_id": row["id"]})
        assert r.status_code == (200 if may else 409)


def test_20_the_link_of_someone_who_left_is_not_active(admin, client):
    mid = member(admin, "Weg")
    token = link(admin, mid)
    ok(admin.patch(f"{API}/members/{mid}", json={"notice_on": iso(today() - timedelta(days=90)),
                                                 "left_on": iso(today() - timedelta(days=1))}))
    assert code(client.post(f"{API}/public/helper/page", json={"token": token})) == "link_invalid"
    assert [r["state"] for r in ok(admin.get(f"{API}/workhours/links"))["items"]] == ["former"]


def test_27_no_internal_number_for_members(admin, client):
    r = client.post(f"{API}/public/helper/cancel", json={"token": link(admin, member(admin, "Anna")),
                                                        "signup_id": 4711})
    assert code(r) == "wh_unknown_signup" and "4711" not in r.json()["detail"]


def test_30_reports_waiting_for_the_club_are_limited(admin, client, monkeypatch):
    monkeypatch.setattr("app.workhours.link.WAITING", 2)
    mid = member(admin, "Viel")
    body = {"token": link(admin, mid), "member_id": mid, "day": iso(today()), "minutes": 30, "note": "x"}
    for _ in range(2):
        ok(client.post(f"{API}/public/helper/report", json=body))
    assert code(client.post(f"{API}/public/helper/report", json=body)) == "wh_report_many"
    bid = ok(admin.get(f"{API}/workhours/bookings", params={"year": today().year}))["items"][0]["id"]
    ok(admin.post(f"{API}/workhours/bookings/{bid}/confirm"))
    ok(client.post(f"{API}/public/helper/report", json=body))


# --- shifts -----------------------------------------------------------------------------------------------------------

def test_4_a_shift_moves_with_its_sign_ups(admin):
    a = member(admin, "Anna")
    slot = fest(admin)["slots"][0]
    sign(admin, slot["id"], a)
    slot = ok(admin.patch(f"{API}/workhours/slots/{slot['id']}", json={
        "label": "Grill 2", "day": slot["day"], "start_time": "12:00", "end_time": "16:00", "needed": 2,
        "minutes": None, "lead_member_id": a}))
    assert (slot["minutes"], slot["signed"], slot["lead_name"]) == (240, 1, "Anna Helfer")


def test_15_somebody_who_goes_frees_their_place(admin, clock):
    a, b, c = leaver(admin, "Gone"), member(admin, "Ben"), member(admin, "Cem")
    ahead = fest(admin, needed=1)["slots"][0]["id"]
    noon = datetime.combine(today(), datetime.min.time()).replace(hour=12)
    later = ok(admin.post(f"{API}/workhours/tasks", json={
        "name": "Heute", "day": iso(noon.date()), "slots": [{"start_time": "18:00", "end_time": "19:00"}]}))
    clock(noon)
    slots = (ahead, later["slots"][0]["id"])

    def fill(first: int, second: int) -> None:
        with db.session(write=True) as s:  # signed up before the first one left
            for slot in slots:
                s.add(WhSignup(slot_id=slot, member_id=first, state="signed", created_at="2020-01-01"))
                s.add(WhSignup(slot_id=slot, member_id=second, state="waiting", created_at="2020-01-02"))

    def people() -> list[list[tuple[int, str]]]:
        with db.session() as s:
            return [[(x.member_id, x.state) for x in s.scalars(select(WhSignup).where(WhSignup.slot_id == slot))]
                    for slot in slots]

    fill(a, b)
    ok(admin.post(f"{API}/members/{a}/archive"))
    assert people() == [[(b, "signed")]] * 2  # also on the shift later today
    with db.session(write=True) as s:
        for row in s.scalars(select(WhSignup)):
            s.delete(row)
    fill(b, c)
    assert delete_member(admin, b).status_code == 200
    assert people() == [[(c, "signed")]] * 2


def test_15_a_settled_sign_up_does_not_hold_the_archive_back(admin):
    a = leaver(admin, "Gone")
    slot = fest(admin)["slots"][0]["id"]
    with db.session(write=True) as s:  # confirmed, then the shift was moved ahead (possible before finding 16)
        s.add(WhSignup(slot_id=slot, member_id=a, state="signed", outcome="done"))
    ok(admin.post(f"{API}/members/{a}/archive"))


def test_16_a_begun_or_confirmed_shift(admin):
    a, b, new = member(admin, "Anna"), member(admin, "Ben"), member(admin, "Neu", joined_on=iso(today()))
    day, day2 = today() - timedelta(days=2), today() - timedelta(days=1)
    task = ok(admin.post(f"{API}/workhours/tasks", json={
        "name": "Einsatz", "day": iso(day), "end_day": iso(today() + timedelta(days=9)),
        "slots": [{"start_time": "09:00", "end_time": "12:00", "needed": 1},
                  {"start_time": "09:00", "end_time": "12:00", "day": iso(today() + timedelta(days=9))}]}))
    slot, ahead = (x["id"] for x in task["slots"])
    path = f"{API}/workhours/slots/{slot}"
    sid = sign(admin, slot, a, b)["signups"][0]["id"]
    # begun: nobody moves up any more, neither with more places nor when somebody is taken off
    assert ok(admin.patch(path, json={"needed": 3}))["waiting"] == 1
    # confirmed: the day and the times stay, the rest may change
    ok(admin.post(f"{path}/confirm", json={"outcomes": {str(sid): "done"}}))
    for change in ({"day": iso(day2)}, {"start_time": "10:00"}, {"end_time": "13:00"}):
        assert code(admin.patch(path, json=change)) == "wh_slot_settled"
    assert ok(admin.patch(path, json={"day": iso(day), "start_time": "09:00", "label": "Hecke"}))["label"] == "Hecke"
    ok(admin.post(f"{path}/confirm", json={"outcomes": {str(sid): ""}}))
    assert ok(admin.patch(path, json={"day": iso(day2)}))["day"] == iso(day2)
    # a new day on which somebody signed up is no member
    sign(admin, ahead, new)
    r = admin.patch(f"{API}/workhours/slots/{ahead}", json={"day": iso(day)})
    assert code(r) == "wh_signed_not_member" and "Neu Helfer" in r.json()["detail"]


def test_29_null_minutes_are_the_length_of_the_shift(admin):
    slot = fest(admin)["slots"][0]["id"]
    ok(admin.patch(f"{API}/workhours/slots/{slot}", json={"minutes": 60}))
    r = ok(admin.patch(f"{API}/workhours/slots/{slot}", json={"start_time": "12:00", "end_time": "14:00",
                                                              "minutes": None}))
    assert r["minutes"] == 120


# --- archived members and honours -------------------------------------------------------------------------------------

def test_12_archived_members_are_named_nowhere(admin):
    a = leaver(admin, "Gone", days_ago=1)
    pin = ok(admin.post(f"{API}/honours/types", json={"name": "Nadel"}))["id"]
    h = ok(admin.post(f"{API}/honours", json={"member_id": a, "type_id": pin, "years": 11,
                                              "honoured_on": iso(today() - timedelta(days=2))}))["id"]
    ok(admin.put(f"{API}/workhours/exemptions", json={"member_id": a, "year": today().year, "minutes": 0,
                                                     "reason": "krank"}))
    day = iso(today() - timedelta(days=2))
    task = ok(admin.post(f"{API}/workhours/tasks", json={
        "name": "Einsatz", "day": day, "lead_member_id": a, "slots": [{"start_time": "09:00", "end_time": "12:00"}]}))
    sign(admin, task["slots"][0]["id"], a)
    ok(admin.post(f"{API}/members/{a}/archive"))
    assembly = admin.get(f"{API}/honours/assembly", params={"year": int(day[:4])})
    assert "Gone" not in pdf_text(assembly)
    assert admin.get(f"{API}/honours/{h}/certificate").status_code == 404
    assert ok(admin.get(f"{API}/workhours/exemptions", params={"year": today().year}))["items"] == []
    shown = ok(admin.get(f"{API}/workhours/tasks/{task['id']}"))
    assert shown["lead_member_id"] is None and shown["lead_name"] == ""
    assert shown["slots"][0]["signups"] == [] and shown["slots"][0]["signed"] == 1  # the place was taken


def test_final_b5_a_closed_year_names_no_archived_former_member(admin):
    dad = member(admin, "Papa", "Jahr")
    mum = leaver(admin, "Mama")
    family(admin, mum, dad, payer=dad, name="Familie Jahr")
    alone = leaver(admin, "Gone")
    for mid in (mum, alone):
        book(admin, mid, f"{LAST}-06-30", 60)
    ok(admin.patch(f"{API}/workhours/settings", json={"rate": 0}))
    close(admin)
    before = pdf_text(statement(admin))
    assert before.count("Gone") >= 2 and "Mama" in before
    for mid in (mum, alone):
        ok(admin.post(f"{API}/members/{mid}/archive"))
    page = balances(admin)
    shown = json.dumps(page) + pdf_text(statement(admin)) + admin.get(
        f"{API}/workhours/export", params={"year": LAST, "format": "csv"}).content.decode()
    assert "Gone" not in shown and "Mama" not in shown and "(former member)" in shown
    assert {a["name"] for a in page["accounts"]} == {"Familie Jahr", "(former member)"}  # Papa is still there
    assert page["done"] == 120
    ok(admin.post(f"{API}/members/{alone}/unarchive"))
    assert "Gone" in json.dumps(balances(admin))


def test_final_b7_the_sheets_hours_add_up(admin):
    mid = member(admin, "Drei")
    for d in (1, 2, 3):
        book(admin, mid, f"{LAST}-06-0{d}", 20)
    r = admin.get(f"{API}/workhours/export", params={"year": LAST})
    accounts, hours = load_workbook(BytesIO(r.content)).worksheets
    assert sum(row[4] for row in hours.iter_rows(min_row=2, values_only=True)) == 1
    assert next(accounts.iter_rows(min_row=2, values_only=True))[3] == 1


def certificate(admin, mid: int, kind: int, lang: str = "de", **kw) -> str:
    h = ok(admin.post(f"{API}/honours", json={"member_id": mid, "type_id": kind, "honoured_on": iso(today()), **kw}))
    r = admin.get(f"{API}/honours/{h['id']}/certificate", headers={"Accept-Language": lang})
    return " ".join(pdf_text(r).split())


def test_3_the_certificate_fits_the_occasion(admin):
    kind = ok(admin.post(f"{API}/honours/types", json={"name": "Ehrenmitgliedschaft"}))["id"]
    mid = member(admin, "Anna")
    assert "die Ehrenmitgliedschaft für 25 Jahre treue Mitgliedschaft." in certificate(admin, mid, kind, years=25)
    birthday = certificate(admin, mid, kind, occasion="birthday", years=80)
    assert "die Ehrenmitgliedschaft zum 80. Geburtstag." in birthday and "Jahre" not in birthday
    other = certificate(admin, mid, kind, occasion="other", reason="Für den Neubau des Heims")
    assert "die Ehrenmitgliedschaft. Für den Neubau des Heims Mit Dank" in other and "Jahre" not in other
    assert "die Ehrenmitgliedschaft. Mit Dank" in certificate(admin, mid, kind, occasion="other")
    # the club's own text per occasion
    ok(admin.patch(f"{API}/honours/settings", json={"certificate_text_birthday": "Alles Gute zum {years}., {name}",
                                                    "certificate_text_other": "{honour}: {name}"}))
    assert "Alles Gute zum 81., Anna Helfer" in certificate(admin, mid, kind, occasion="birthday", years=81)
    assert "Ehrenmitgliedschaft: Anna Helfer" in certificate(admin, mid, kind, occasion="other")
    assert "treue Mitgliedschaft" in certificate(admin, mid, kind, years=26)
    assert code(admin.patch(f"{API}/honours/settings", json={"certificate_text_other": "{years} Jahre"})) == \
        "ho_no_years"
    text = admin.patch(f"{API}/honours/settings", json={"certificate_text_other": "{years} Jahre"},
                       headers={"Accept-Language": "de"}).json()["detail"]
    assert "„{years}“" in text and "{{" not in text  # final review b 4


def test_18_a_birthday_is_honoured_once(admin):
    kind = ok(admin.post(f"{API}/honours/types", json={"name": "Präsent"}))["id"]
    year = today().year
    mid = member(admin, "Jubel", birth_date=f"{year - 80}-01-01")
    row = ok(admin.get(f"{API}/honours/birthdays", params={"year": year}))["items"][0]
    assert (row["age"], row["honour_id"]) == (80, None)
    body = {"member_id": mid, "type_id": kind, "occasion": "birthday", "years": 80, "honoured_on": iso(today())}
    h = ok(admin.post(f"{API}/honours", json=body))["id"]
    row = ok(admin.get(f"{API}/honours/birthdays", params={"year": year}))["items"][0]
    assert (row["honour_id"], row["honour_name"]) == (h, "Präsent")
    r = admin.post(f"{API}/honours", json=body)
    assert r.status_code == 409 and code(r) == "ho_birthday_already"
    second = ok(admin.post(f"{API}/honours", json={**body, "years": 75}))["id"]
    assert code(admin.patch(f"{API}/honours/{second}", json={"years": 80})) == "ho_birthday_already"
    ok(admin.patch(f"{API}/honours/{second}", json={"reason": "nachgeholt"}))


def test_19_the_fee_exemption_is_a_change_of_the_fee_record(admin):
    kind = ok(admin.post(f"{API}/honours/types", json={"name": "Ehrenmitglied", "kind": "honorary",
                                                       "fee_exempt": True}))["id"]
    mid = member(admin, "Ehre")
    ok(admin.post(f"{API}/honours", json={"member_id": mid, "type_id": kind, "occasion": "other",
                                          "honoured_on": iso(today()), "fee_exempt": True}))
    with db.session() as s:
        row = s.scalar(select(AuditLog).where(AuditLog.command == "member_fee_update"))
        assert row is not None and row.target == str(mid)
    assert ok(admin.get(f"{API}/members/{mid}/fee"))["exempt"]


def test_23_other_occasions_have_no_years(admin):
    kind = ok(admin.post(f"{API}/honours/types", json={"name": "Dank"}))["id"]
    mid = member(admin, "Anna")
    body = {"member_id": mid, "type_id": kind, "years": 25, "honoured_on": iso(today())}
    assert ok(admin.post(f"{API}/honours", json={**body, "occasion": "other"}))["years"] is None
    h = ok(admin.post(f"{API}/honours", json=body))["id"]
    assert ok(admin.patch(f"{API}/honours/{h}", json={"occasion": "other"}))["years"] is None


# --- the demo club ----------------------------------------------------------------------------------------------------

def test_21_the_demo_has_confirmed_hours_in_january_too(admin, clock):
    from app.commands import Context
    from app.workhours.demo import seed

    for i in range(8):
        member(admin, f"Demo{i}")
    clock(datetime(LAST + 1, 1, 10, 12, 0))
    with db.session(write=True) as s:
        seed(Context(session=s, actor="demo", via="system"), "de")
    with db.session() as s:
        done = list(s.scalars(select(WhSignup).where(WhSignup.outcome == "done")))
        booked = list(s.scalars(select(WhBooking).where(WhBooking.signup_id.is_not(None))))
    assert len(done) == 4 and {b.year for b in booked} == {LAST}
