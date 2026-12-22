"""Honours (module "honours", decisions 2026-12-21): anniversaries over every membership (breaks move the day on, the
membership must still run), 29 February as joining day and birthday, round and yearly birthdays (the board only),
honour types, honours given once per anniversary, the honorary member's fee exemption (needs the right "fees"),
certificates with the club's text and the list for the general assembly. Rights, module switch, CSRF and "no 500" for
every command come from test_registry.py."""

from datetime import date
from io import BytesIO

import pytest
from openpyxl import load_workbook
from pypdf import PdfReader

from app.honours import rules

from .conftest import delete_member
from .test_roles import _account

API = "/api/v1"
YEAR = date.today().year  # the club's today needs the settings, read per test


def ok(r, status: int = 200) -> dict:
    assert r.status_code == status, r.text
    return r.json()


def code(r) -> str:
    assert r.status_code >= 400, r.text
    return r.json()["code"]


@pytest.fixture
def admin(admin):
    ok(admin.patch(f"{API}/club/modules", json={"honours": True}))
    return admin


def test_anniversaries_count_every_membership_and_move_by_breaks():
    d = date
    assert rules.anniversary(((d(2001, 6, 1), None),), 25) == d(2026, 6, 1)
    # away from 1 Jan 2010 to 31 Dec 2010 (365 days): the day moves on by the break
    broken = ((d(2001, 6, 1), d(2009, 12, 31)), (d(2011, 1, 1), None))
    assert rules.anniversary(broken, 25) == d(2027, 6, 1)
    # a break after the anniversary does not move it
    assert rules.anniversary(((d(2001, 6, 1), d(2030, 1, 1)), (d(2031, 1, 1), None)), 25) == d(2026, 6, 1)
    # the membership ended before: no anniversary
    assert rules.anniversary(((d(2001, 6, 1), d(2026, 5, 31)),), 25) is None
    assert rules.anniversary(((d(2001, 6, 1), d(2026, 6, 1)),), 25) == d(2026, 6, 1)
    # joined on 29 February: 28 February in years without it
    assert rules.anniversary(((d(2000, 2, 29), None),), 25) == d(2025, 2, 28)
    assert rules.anniversary(((d(2000, 2, 29), None),), 24) == d(2024, 2, 29)
    assert rules.anniversaries_in(((d(2001, 6, 1), None),), [10, 25, 40], 2026) == [(25, d(2026, 6, 1))]
    assert rules.years_on(broken, d(2027, 5, 31)) == 24 and rules.years_on(broken, d(2027, 6, 1)) == 25


def test_birthdays_round_yearly_and_on_leap_days():
    assert rules.birthday_in(date(1976, 2, 29), 2026, [50], None) == (50, date(2026, 2, 28))
    assert rules.birthday_in(date(1976, 2, 29), 2028, [52], None) == (52, date(2028, 2, 29))
    assert rules.birthday_in(date(1980, 5, 5), 2026, [50, 60], None) is None
    assert rules.birthday_in(date(1935, 5, 5), 2026, [50], 90) == (91, date(2026, 5, 5))
    assert rules.birthday_in(date(2030, 1, 1), 2026, [50], 1) is None


def member(admin, first: str, **kw) -> int:
    body = {"first_name": first, "last_name": "Treu", "joined_on": f"{YEAR - 25}-03-01", "birth_date": "1950-01-01",
            **kw}
    return ok(admin.post(f"{API}/members", json=body))["id"]


def test_due_anniversaries_honours_and_the_assembly_list(admin):
    silver = ok(admin.post(f"{API}/honours/types", json={"name": "Silberne Nadel", "years": 25}))["id"]
    assert code(admin.post(f"{API}/honours/types", json={"name": "silberne nadel"})) == "ho_type_exists"
    a = member(admin, "Anna")
    b = member(admin, "Ben", joined_on=f"{YEAR - 24}-03-01")
    due = ok(admin.get(f"{API}/honours/due", params={"year": YEAR}))["items"]
    assert [(x["member_id"], x["years"], x["suggested_type_id"]) for x in due] == [(a, 25, silver)]
    assert b not in {x["member_id"] for x in due}
    h = ok(admin.post(f"{API}/honours", json={"member_id": a, "type_id": silver, "years": 25,
                                              "honoured_on": f"{YEAR}-03-15", "reason": "Kassenprüferin"}))
    assert code(admin.post(f"{API}/honours", json={"member_id": a, "type_id": silver, "years": 25,
                                                   "honoured_on": f"{YEAR}-03-16"})) == "ho_honoured_already"
    assert code(admin.post(f"{API}/honours", json={"member_id": a, "type_id": silver, "occasion": "birthday",
                                                   "honoured_on": f"{YEAR}-03-16"})) == "ho_years_needed"
    due = ok(admin.get(f"{API}/honours/due", params={"year": YEAR}))["items"]
    assert due[0]["honour_id"] == h["id"]
    assert code(admin.delete(f"{API}/honours/types/{silver}")) == "ho_type_used"
    # the shipped text: the name once, unnamed signature lines carry the day alone
    text = PdfReader(BytesIO(admin.get(f"{API}/honours/{h['id']}/certificate").content)).pages[0].extract_text()
    assert text.count("Anna Treu") == 1 and "· " not in text
    # the certificate: the settings' text with the placeholders filled
    ok(admin.patch(f"{API}/honours/settings", json={"certificate_text": "{club} ehrt {name} für {years} Jahre.",
                                                    "signers": ["Vorsitzende"], "place": "Musterstadt"}))
    assert code(admin.patch(f"{API}/honours/settings", json={"certificate_text": "{iban}"})) == \
        "ho_unknown_placeholder"
    pdf = admin.get(f"{API}/honours/{h['id']}/certificate")
    text = PdfReader(BytesIO(pdf.content)).pages[0].extract_text()
    assert "Anna Treu für 25 Jahre" in text and "Vorsitzende" in text and "Musterstadt" in text
    # a certificate is no letter: with an address window and footer columns set, it has neither them nor a page number
    ok(admin.patch(f"{API}/club/letterhead", json={"footer": ["Musterbank"], "window": "b", "sender": "Weg 1"}))
    pdf = admin.get(f"{API}/honours/{h['id']}/certificate")
    text = PdfReader(BytesIO(pdf.content)).pages[0].extract_text()
    assert "Anna Treu" in text and not any(x in text for x in ("Musterbank", "Weg 1", "Vereinsheim on", "Page"))
    # the list for the general assembly: honoured and still to honour
    c = member(admin, "Cleo", joined_on=f"{YEAR - 25}-01-10")
    sheet = load_workbook(BytesIO(admin.get(f"{API}/honours/assembly", params={"year": YEAR,
                                                                              "format": "xlsx"}).content)).active
    names = [row[0].value for row in sheet.iter_rows(min_row=2)]
    assert names == ["Anna Treu", "Cleo Treu"] and c
    pdf = admin.get(f"{API}/honours/assembly", params={"year": YEAR})
    text = "".join(p.extract_text() for p in PdfReader(BytesIO(pdf.content)).pages)
    assert "Cleo Treu" in text and "Musterbank" in text and "· honours" in text
    # deleted for good: the honours go along
    assert delete_member(admin, a).status_code == 200
    assert ok(admin.get(f"{API}/honours", params={"year": YEAR}))["items"] == []


def test_an_anniversary_after_a_break_is_listed_in_its_year(admin):
    mid = member(admin, "Pause", joined_on=f"{YEAR - 26}-01-01")
    from app import db
    from app.models import Member, MemberPeriod

    with db.session(write=True) as s:  # away for one year
        m = s.get(Member, mid)
        s.add(MemberPeriod(member_id=mid, joined_on=f"{YEAR - 26}-01-01", left_on=f"{YEAR - 11}-12-31"))
        m.joined_on = f"{YEAR - 9}-01-01"
    due = ok(admin.get(f"{API}/honours/due", params={"year": YEAR}))["items"]
    gap = (date(YEAR - 10, 12, 31) - date(YEAR - 10, 1, 1)).days + 1
    day = date(YEAR - 1, 1, 1).toordinal() + gap  # 25 years from the first joining, plus the year away
    assert [(x["years"], x["day"]) for x in due if x["member_id"] == mid] == [(25, date.fromordinal(day).isoformat())]
    assert all(x["member_id"] != mid for x in ok(admin.get(f"{API}/honours/due", params={"year": YEAR - 1}))["items"])


def test_birthdays_are_the_boards_and_consent_decides_publishing(admin):
    ok(admin.patch(f"{API}/honours/settings", json={"birthdays": [50], "yearly_from": None}))
    leap = member(admin, "Schalt", birth_date=f"{YEAR - 50}-02-29" if (YEAR - 50) % 4 == 0 else f"{YEAR - 50}-02-28")
    member(admin, "Jung", birth_date=f"{YEAR - 49}-01-01")
    items = ok(admin.get(f"{API}/honours/birthdays", params={"year": YEAR}))["items"]
    assert [(x["member_id"], x["age"], x["day"]) for x in items] == [(leap, 50, f"{YEAR}-02-28")]
    assert not items[0]["may_publish"]
    settings = ok(admin.post(f"{API}/honours/settings/topic/from-template"))
    assert settings["topic"] == "congratulations_public" and settings["topic_ok"]
    _, office = _account(admin, "office", ["members"])
    assert office.get(f"{API}/honours/birthdays", params={"year": YEAR}).status_code == 403
    assert office.get(f"{API}/honours/due", params={"year": YEAR}).status_code == 200


def test_honorary_membership_exempts_from_fees_with_the_right(admin):
    honorary = ok(admin.post(f"{API}/honours/types", json={"name": "Ehrenmitglied", "kind": "honorary",
                                                           "fee_exempt": True}))["id"]
    pin = ok(admin.post(f"{API}/honours/types", json={"name": "Nadel"}))["id"]
    a, b = member(admin, "Ehre"), member(admin, "Büro")
    body = {"type_id": honorary, "occasion": "other", "honoured_on": f"{YEAR}-05-01", "fee_exempt": True}
    _, office = _account(admin, "office", ["members"])
    assert code(office.post(f"{API}/honours", json={"member_id": b, **body})) == "forbidden"
    assert code(admin.post(f"{API}/honours", json={"member_id": a, **body, "type_id": pin})) == "ho_no_exempt"
    ok(admin.post(f"{API}/honours", json={"member_id": a, **body}))
    assert ok(admin.get(f"{API}/members/{a}/fee"))["exempt"]
    ok(office.post(f"{API}/honours", json={"member_id": b, **body, "fee_exempt": False}))
    assert not ok(admin.get(f"{API}/members/{b}/fee"))["exempt"]


def test_module_off(admin):
    ok(admin.patch(f"{API}/club/modules", json={"honours": False}))
    assert code(admin.get(f"{API}/honours/types")) == "module_off"
