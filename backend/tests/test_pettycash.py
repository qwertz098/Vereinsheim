"""The petty cash (module "pettycash", decisions 2026-12-21): boxes with keepers, entries with the running balance,
no negative balance, fixed entries and reversals, cash counts with their difference, transfers, receipts (photos made
anew, PDFs checked, stored encrypted), rights per box, reports and exports across a year boundary, the demo, and a
member deleted for good. The registry tests (rights matrix, module off, audit, texts) cover every command as well."""

import base64
import csv
import io
import zipfile
from datetime import date, datetime, timedelta

import pytest
from openpyxl import load_workbook
from PIL import Image
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from app import db, i18n, money, worker
from app.commands import REGISTRY
from app.config import settings
from app.dates import today
from app.models import AuditLog, StoredFile
from app.pettycash import core
from app.pettycash.messages import MESSAGES
from app.pettycash.models import PcEntry

from .conftest import delete_member
from .test_roles import _account

API = "/api/v1"


@pytest.fixture
def admin(admin):
    """The board with the module switched on (off by default: decisions 2026-12-21)."""
    assert admin.patch(f"{API}/club/modules", json={"pettycash": True}).status_code == 200
    return admin


def day(offset: int = 0) -> str:
    return (today() + timedelta(days=offset)).isoformat()


def box(client, name="Kiosk", opening=0, opened=None, **extra) -> dict:
    r = client.post(f"{API}/pettycash/boxes", json={"name": name, "opening_balance": opening,
                                                    "opening_on": opened or day(-60), **extra})
    assert r.status_code == 200, r.text
    return r.json()


def book(client, box_id: int, amount: int, direction="out", when=None, text="Bälle", **extra):
    return client.post(f"{API}/pettycash/entries", json={"box_id": box_id, "amount": amount, "direction": direction,
                                                         "day": when or day(), "text": text, **extra})


def ok(r) -> dict:
    assert r.status_code == 200, r.text
    return r.json()


def fetch(client, path: str, **body):
    """A file made in the background (decisions: ZIP, PDF and export are jobs): ask, wait, fetch it once."""
    r = client.post(f"{API}{path}", json=body)
    assert r.status_code == 200, r.text
    job = r.json()
    assert job["kind"] == "pettycash_file"
    assert worker.wait(30)
    done = client.get(f"{API}/jobs/{job['id']}").json()
    assert done["status"] == "done", done
    got = client.get(f"{API}/pettycash/downloads/{job['target_id']}")
    assert got.status_code == 200, got.text
    return got


def entries(client, box_id: int, **q) -> dict:
    return ok(client.get(f"{API}/pettycash/boxes/{box_id}/entries", params=q))


def category(client, name: str) -> int:
    items = ok(client.get(f"{API}/pettycash/categories"))["items"]
    return next(c["id"] for c in items if c["name"] == name)


def data_url(raw: bytes, media="application/octet-stream") -> str:
    return f"data:{media};base64,{base64.b64encode(raw).decode()}"


def pdf_bytes() -> bytes:
    from app.pettycash.demo import sample_receipt

    return base64.b64decode(sample_receipt("en").split(",", 1)[1])


def jpeg_with_exif() -> bytes:
    img = Image.new("RGB", (64, 48), (200, 30, 30))
    exif = Image.Exif()
    exif[0x010F] = "SecretCam"  # Make
    buf = io.BytesIO()
    img.save(buf, "JPEG", exif=exif)
    return buf.getvalue()


# --- boxes -----------------------------------------------------------------------------------------------------------

def test_boxes_with_keepers_default_categories_and_closing(admin):
    member = ok(admin.post(f"{API}/members", json={"first_name": "Kai", "last_name": "Kasse",
                                                    "joined_on": "2020-01-01"}))
    uid, _ = _account(admin, "kiosk", ["pettycash"])
    b = box(admin, opening=5000, keeper_user_ids=[uid], keeper_member_ids=[member["id"]], allow_negative=False)
    assert b["balance"] == 5000 and b["currency"] == "EUR"
    assert sorted(k["name"] for k in b["keepers"]) == ["Kai Kasse", "kiosk"]
    cats = ok(admin.get(f"{API}/pettycash/categories"))["items"]
    assert len(cats) >= 5 and {"income", "expense", "both"} <= {c["kind"] for c in cats}  # the first box adds them
    assert admin.post(f"{API}/pettycash/boxes", json={"name": "KIOSK"}).json()["code"] == "pc_box_name_taken"
    # the opening balance changes only while the box has no entries
    assert ok(admin.patch(f"{API}/pettycash/boxes/{b['id']}", json={"opening_balance": 6000}))["balance"] == 6000
    ok(book(admin, b["id"], 1000))
    r = admin.patch(f"{API}/pettycash/boxes/{b['id']}", json={"opening_balance": 7000})
    assert r.json()["code"] == "pc_opening_fixed"
    # closing needs an empty box; a closed box takes no entries; deleting only a box without a book
    r = admin.patch(f"{API}/pettycash/boxes/{b['id']}", json={"closed": True})
    assert r.status_code == 409 and r.json()["code"] == "pc_close_balance" and "50,00" not in r.json()["detail"]
    ok(book(admin, b["id"], 5000))
    closed = ok(admin.patch(f"{API}/pettycash/boxes/{b['id']}", json={"closed": True}))
    assert closed["closed_on"] == day()
    assert book(admin, b["id"], 100, "in").json()["code"] == "pc_box_closed"
    assert b["id"] not in [x["id"] for x in ok(admin.get(f"{API}/pettycash/boxes"))["items"]]
    assert b["id"] in [x["id"] for x in ok(admin.get(f"{API}/pettycash/boxes", params={"closed": True}))["items"]]
    assert admin.delete(f"{API}/pettycash/boxes/{b['id']}").json()["code"] == "pc_box_has_entries"
    assert ok(admin.patch(f"{API}/pettycash/boxes/{b['id']}", json={"closed": False}))["closed_on"] is None
    empty = box(admin, "Fehler")
    ok(admin.delete(f"{API}/pettycash/boxes/{empty['id']}"))


def test_categories_fit_the_direction_and_are_switched_off_not_deleted(admin):
    b = box(admin, opening=10000)
    sales, material = category(admin, "Sales"), category(admin, "Material")
    assert book(admin, b["id"], 100, "out", category_id=sales).json()["code"] == "pc_category_kind"
    e = ok(book(admin, b["id"], 100, "out", category_id=material))
    assert e["category"] == "Material"
    assert admin.delete(f"{API}/pettycash/categories/{material}").json()["code"] == "pc_category_used"
    ok(admin.patch(f"{API}/pettycash/categories/{material}", json={"active": False}))
    assert book(admin, b["id"], 100, "out", category_id=material).json()["code"] == "pc_category_off"
    assert entries(admin, b["id"])["items"][0]["category"] == "Material"  # old entries keep it
    new = ok(admin.post(f"{API}/pettycash/categories", json={"name": "Kiosk", "kind": "income"}))
    assert admin.post(f"{API}/pettycash/categories", json={"name": "kiosk"}).json()["code"] == "pc_category_name_taken"
    ok(admin.delete(f"{API}/pettycash/categories/{new['id']}"))


# --- balance ---------------------------------------------------------------------------------------------------------

def test_running_balance_in_book_order_and_never_below_zero(admin):
    b = box(admin, opening=1000)
    ok(book(admin, b["id"], 300, "out", when=day(-2)))
    ok(book(admin, b["id"], 500, "in", when=day(-5)))  # dated back: comes first in the book
    items = entries(admin, b["id"])["items"]
    assert [(i["day"], i["balance"]) for i in items] == [(day(-5), 1500), (day(-2), 1200)]
    assert [i["number"] for i in items] == [2, 1]
    r = book(admin, b["id"], 1201)
    assert r.status_code == 409 and r.json()["code"] == "pc_negative"
    # an expense dated back may not make an earlier day negative, even when the end balance would do
    ok(book(admin, b["id"], 5000, "in"))
    r = book(admin, b["id"], 1600, "out", when=day(-6))
    assert r.json()["code"] == "pc_negative" and r.json()["args"][1] == day(-6)
    # within a day the order does not matter (the day's end counts)
    ok(book(admin, b["id"], 6000, "out", when=day()))
    ok(book(admin, b["id"], 100, "in", when=day()))
    assert ok(admin.get(f"{API}/pettycash/boxes/{b['id']}"))["balance"] == 100 + 1200 + 5000 - 6000
    # a box that allows it goes below zero
    ok(admin.patch(f"{API}/pettycash/boxes/{b['id']}", json={"allow_negative": True}))
    ok(book(admin, b["id"], 1000))
    assert ok(admin.get(f"{API}/pettycash/boxes/{b['id']}"))["balance"] == -700
    r = admin.patch(f"{API}/pettycash/boxes/{b['id']}", json={"allow_negative": False})
    assert r.json()["code"] == "pc_negative"  # not while the book is below zero


def test_days_of_entries(admin):
    b = box(admin, opening=1000, opened=day(-10))
    assert book(admin, b["id"], 1, when=day(1)).json()["code"] == "pc_future"
    assert book(admin, b["id"], 1, when=day(-11)).json()["code"] == "pc_before_opening"
    assert book(admin, b["id"], 0).status_code == 422
    assert book(admin, b["id"], 1, text="").status_code == 422
    assert book(admin, b["id"], 1, text="a\nb").status_code == 422
    e = admin.post(f"{API}/pettycash/entries", json={"box_id": b["id"], "amount": 5, "direction": "out",
                                                      "text": "heute"}).json()
    assert e["day"] == day()


# --- fixed entries, reversals ----------------------------------------------------------------------------------------

def test_entries_are_never_deleted_and_what_they_booked_never_changes(admin):
    b = box(admin, opening=1000)
    e = ok(book(admin, b["id"], 300))
    assert not any(c.method == "DELETE" and "entries" in c.path for c in REGISTRY.values())
    assert admin.patch(f"{API}/pettycash/entries/{e['id']}", json={"amount": 1}).status_code == 422
    assert admin.patch(f"{API}/pettycash/entries/{e['id']}", json={"day": day(-1)}).status_code == 422
    changed = ok(admin.patch(f"{API}/pettycash/entries/{e['id']}", json={"text": "Bälle und Netz"}))
    assert changed["text"] == "Bälle und Netz" and changed["fixed"] == ""
    # the database itself refuses (triggers), whatever a later code path might try
    with db.session(write=True) as s:
        with pytest.raises(IntegrityError, match="never deleted"):
            s.execute(text("DELETE FROM pc_entry"))
    with db.session(write=True) as s:
        with pytest.raises(IntegrityError, match="not changed"):
            s.execute(text("UPDATE pc_entry SET amount = 1"))
    with db.session(write=True) as s:
        s.execute(text("UPDATE pc_entry SET text = 'x'"))  # what may change, still can


def test_lock_days_fix_text_category_and_receipt_but_a_missing_receipt_can_come_later(admin):
    ok(admin.patch(f"{API}/pettycash/settings", json={"lock_days": 0}))
    b = box(admin, opening=1000)
    e = ok(book(admin, b["id"], 300))
    r = admin.patch(f"{API}/pettycash/entries/{e['id']}", json={"text": "anders"})
    assert r.status_code == 409 and r.json()["code"] == "pc_entry_fixed"
    assert entries(admin, b["id"])["items"][0]["fixed"] == "locked"
    late = ok(admin.patch(f"{API}/pettycash/entries/{e['id']}", json={"receipt": data_url(pdf_bytes()),
                                                                       "receipt_name": "quittung.pdf"}))
    assert late["receipt"]["name"] == "quittung.pdf"
    r = admin.patch(f"{API}/pettycash/entries/{e['id']}", json={"receipt": data_url(pdf_bytes())})
    assert r.json()["code"] == "pc_entry_fixed"  # replacing it is not
    assert admin.patch(f"{API}/pettycash/entries/{e['id']}", json={"receipt": ""}).json()["code"] == "pc_receipt_kept"
    # the boundary: the editable_until set at booking (7 days then), to the second
    ok(admin.patch(f"{API}/pettycash/settings", json={"lock_days": 7}))
    open_one = ok(book(admin, b["id"], 100))
    state = core.BookState(0, set(), False)
    with db.session() as s:
        row = s.get(PcEntry, open_one["id"])
        booked = datetime.fromisoformat(row.created_at)
        assert row.editable_until == (booked + timedelta(days=7)).isoformat() == open_one["editable_until"]
        assert core.fixed_reason(row, state, booked + timedelta(days=7) - timedelta(seconds=1)) == ""
        assert core.fixed_reason(row, state, booked + timedelta(days=7)) == "locked"


def test_reversal_corrects_and_is_final(admin):
    b = box(admin, opening=1000)
    material = category(admin, "Material")
    e = ok(book(admin, b["id"], 300, when=day(-3), category_id=material))
    assert admin.post(f"{API}/pettycash/entries/{e['id']}/reverse", json={"day": day(-4)}).json()["code"] \
        == "pc_reverse_before"
    rev = ok(admin.post(f"{API}/pettycash/entries/{e['id']}/reverse", json={"reason": "falscher Betrag"}))["items"]
    assert len(rev) == 1 and rev[0]["direction"] == "in" and rev[0]["amount"] == 300
    assert rev[0]["kind"] == "reversal" and rev[0]["reverses_number"] == e["number"]
    assert "falscher Betrag" in rev[0]["text"] and rev[0]["fixed"] == "reversed"
    listed = {i["id"]: i for i in entries(admin, b["id"])["items"]}
    assert listed[e["id"]]["reversed_by_number"] == rev[0]["number"] and listed[e["id"]]["fixed"] == "reversed"
    assert ok(admin.get(f"{API}/pettycash/boxes/{b['id']}"))["balance"] == 1000
    again = admin.post(f"{API}/pettycash/entries/{e['id']}/reverse", json={})
    assert again.json()["code"] == "pc_already_reversed"
    assert admin.post(f"{API}/pettycash/entries/{rev[0]['id']}/reverse", json={}).json()["code"] \
        == "pc_reverse_reversal"
    assert admin.patch(f"{API}/pettycash/entries/{e['id']}", json={"text": "x"}).json()["code"] == "pc_entry_fixed"
    # reversing income may not take the box below zero
    income = ok(book(admin, b["id"], 500, "in"))
    ok(book(admin, b["id"], 1400))
    assert admin.post(f"{API}/pettycash/entries/{income['id']}/reverse", json={}).json()["code"] == "pc_negative"
    # in the report a reversal counts where its entry counted: the category nets to zero
    report = ok(admin.get(f"{API}/pettycash/report", params={"box_id": b["id"]}))
    line = next(x for x in report["boxes"][0]["lines"] if x["label"] == "Material")
    assert line["income"] == line["expense"] == 300


# --- cash counts -----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize(("counted", "direction"), [(950, "out"), (1075, "in"), (1000, None)])
def test_cash_count_books_its_difference_and_fixes_the_book(admin, counted, direction):
    b = box(admin, opening=1200)
    e = ok(book(admin, b["id"], 200, when=day(-2)))
    assert admin.post(f"{API}/pettycash/boxes/{b['id']}/count",
                      json={"day": day(-3), "counted": counted}).json()["code"] == "pc_count_before_entry"
    r = ok(admin.post(f"{API}/pettycash/boxes/{b['id']}/count", json={"day": day(-1), "counted": counted,
                                                                      "counted_by": "Kai und Anna"}))
    assert r["count"]["book"] == 1000 and r["count"]["difference"] == counted - 1000
    if direction is None:
        assert r["difference_entry"] is None
    else:
        diff = r["difference_entry"]
        assert diff["kind"] == "difference" and diff["direction"] == direction and diff["day"] == day(-1)
        assert diff["amount"] == abs(counted - 1000) and diff["fixed"] == "counted"
    info = ok(admin.get(f"{API}/pettycash/boxes/{b['id']}"))
    assert info["balance"] == counted and info["last_count"]["counted"] == counted
    assert entries(admin, b["id"])["items"][0]["fixed"] == "counted"
    assert admin.patch(f"{API}/pettycash/entries/{e['id']}", json={"text": "x"}).json()["code"] == "pc_entry_fixed"
    assert book(admin, b["id"], 10, when=day(-2)).json()["code"] == "pc_before_count"
    after = ok(book(admin, b["id"], 10, when=day(-1)))  # the count's day itself is still open
    assert after["fixed"] == ""
    assert admin.post(f"{API}/pettycash/entries/{e['id']}/reverse", json={"day": day(-2)}).json()["code"] \
        == "pc_before_count"
    ok(admin.post(f"{API}/pettycash/entries/{e['id']}/reverse", json={}))  # a counted entry is still reversed


# --- transfers -------------------------------------------------------------------------------------------------------

def test_transfers_are_balanced_and_reversed_in_both_boxes(admin):
    a, b = box(admin, "Kiosk", 10000), box(admin, "Hauptkasse", 0)
    assert admin.post(f"{API}/pettycash/transfers", json={"from_box_id": a["id"], "to_box_id": a["id"],
                                                           "amount": 1}).json()["code"] == "pc_transfer_same"
    r = admin.post(f"{API}/pettycash/transfers", json={"from_box_id": a["id"], "to_box_id": b["id"], "amount": 10001})
    assert r.json()["code"] == "pc_negative"
    legs = ok(admin.post(f"{API}/pettycash/transfers", json={"from_box_id": a["id"], "to_box_id": b["id"],
                                                              "amount": 4000, "text": "Heimspiel"}))["items"]
    assert [(x["box_id"], x["direction"], x["peer_box"]) for x in legs] == [(a["id"], "out", "Hauptkasse"),
                                                                           (b["id"], "in", "Kiosk")]
    assert "Heimspiel" in legs[0]["text"] and "Hauptkasse" in legs[0]["text"]
    report = ok(admin.get(f"{API}/pettycash/report"))
    transfers = [x for bx in report["boxes"] for x in bx["lines"] if x["kind"] == "transfer"]
    assert sum(x["income"] - x["expense"] for x in transfers) == 0  # balanced over all boxes
    assert report["closing"] == 10000
    # reversing one leg reverses both, linked again
    rev = ok(admin.post(f"{API}/pettycash/entries/{legs[1]['id']}/reverse", json={}))["items"]
    assert {(x["box_id"], x["direction"]) for x in rev} == {(a["id"], "in"), (b["id"], "out")}
    assert ok(admin.get(f"{API}/pettycash/boxes/{a['id']}"))["balance"] == 10000
    assert ok(admin.get(f"{API}/pettycash/boxes/{b['id']}"))["balance"] == 0
    # cash from and to the bank account is an entry of its own kind, without category
    bank = ok(book(admin, a["id"], 2000, "out", kind="bank", text="Einzahlung", category_id=category(admin, "Other")))
    assert bank["kind"] == "bank" and bank["category"] == ""


# --- rights per box --------------------------------------------------------------------------------------------------

def test_keepers_see_and_book_only_their_own_boxes(admin):
    uid, keeper = _account(admin, "kiosk", ["pettycash"])
    _, treasurer = _account(admin, "kasse", ["treasurer"])
    _, office = _account(admin, "buero", ["members"])
    mine = box(admin, "Kiosk", 1000, keeper_user_ids=[uid])
    other = box(admin, "Hauptkasse", 1000)
    listed = ok(keeper.get(f"{API}/pettycash/boxes"))
    assert [b["id"] for b in listed["items"]] == [mine["id"]] and listed["all"] is False
    assert listed["items"][0]["mine"] is True
    assert {b["id"] for b in ok(treasurer.get(f"{API}/pettycash/boxes"))["items"]} == {mine["id"], other["id"]}
    assert office.get(f"{API}/pettycash/boxes").status_code == 403
    ok(book(keeper, mine["id"], 100))
    assert book(keeper, other["id"], 100).status_code == 404  # another's box is not even there
    assert keeper.get(f"{API}/pettycash/boxes/{other['id']}/entries").status_code == 404
    theirs = ok(book(admin, other["id"], 100))
    assert keeper.post(f"{API}/pettycash/entries/{theirs['id']}/reverse", json={}).status_code == 404
    assert keeper.patch(f"{API}/pettycash/entries/{theirs['id']}", json={"text": "x"}).status_code == 404
    assert keeper.get(f"{API}/pettycash/entries/{theirs['id']}/receipt").status_code == 404
    assert keeper.post(f"{API}/pettycash/boxes/{other['id']}/count", json={"counted": 1}).status_code == 404
    r = keeper.post(f"{API}/pettycash/transfers", json={"from_box_id": mine["id"], "to_box_id": other["id"],
                                                         "amount": 10})
    assert r.status_code == 404  # both boxes must be the caller's
    ok(treasurer.post(f"{API}/pettycash/transfers", json={"from_box_id": mine["id"], "to_box_id": other["id"],
                                                           "amount": 10}))
    # keepers neither manage boxes nor read the reports
    for method, path in (("PATCH", f"/pettycash/boxes/{mine['id']}"), ("POST", "/pettycash/boxes"),
                         ("GET", "/pettycash/report"), ("POST", "/pettycash/receipts-zip"),
                         ("PATCH", "/pettycash/settings")):
        assert keeper.request(method, API + path, json={} if method != "GET" else None).status_code == 403, path
    # no longer keeper: the box is gone for them at once
    ok(admin.patch(f"{API}/pettycash/boxes/{mine['id']}", json={"keeper_user_ids": []}))
    assert ok(keeper.get(f"{API}/pettycash/boxes"))["items"] == []


# --- receipts --------------------------------------------------------------------------------------------------------

def test_receipts_photos_made_anew_pdfs_checked_and_stored_encrypted(admin):
    b = box(admin, opening=10000)
    photo = ok(book(admin, b["id"], 100, receipt=data_url(jpeg_with_exif(), "image/jpeg"), receipt_name="IMG 1.HEIC"))
    assert photo["receipt"]["media_type"] == "image/jpeg" and photo["receipt"]["name"] == "IMG_1.jpg"
    got = admin.get(f"{API}/pettycash/entries/{photo['id']}/receipt")
    assert got.status_code == 200 and "attachment" in got.headers["content-disposition"]
    assert b"SecretCam" not in got.content and Image.open(io.BytesIO(got.content)).getexif() == {}
    original = pdf_bytes()
    pdf = ok(book(admin, b["id"], 100, receipt=data_url(original, "application/pdf"), receipt_name="q.pdf"))
    assert admin.get(f"{API}/pettycash/entries/{pdf['id']}/receipt").content == original  # PDFs as they are
    with db.session() as s:
        for f in s.scalars(select(StoredFile).where(StoredFile.owner.like("pc_entry:%"))):
            assert f.encrypted
            raw = (settings().data_dir / "files" / f.location).read_bytes()
            assert not raw.startswith((b"%PDF", b"\xff\xd8"))
    before = entries(admin, b["id"])["box"]["entries"]
    for bad in (data_url(pdf_bytes()[:-200]), data_url(b"MZ\x90\x00 not a receipt"), data_url(b""), "nonsense",
                "data:image/png;base64,!!!", data_url(b"<svg xmlns='http://www.w3.org/2000/svg'/>")):
        r = book(admin, b["id"], 100, receipt=bad)
        assert r.status_code == 400 and r.json()["code"] == "pc_bad_receipt", bad[:40]
    big = data_url(b"%PDF-" + b"0" * (core.MAX_RECEIPT + 10) + b"%%EOF")
    assert book(admin, b["id"], 100, receipt=big).json()["code"] in ("pc_receipt_too_large", "invalid_input")
    assert entries(admin, b["id"])["box"]["entries"] == before  # nothing booked with a bad receipt
    # replaced on the day of booking: the old file goes, the history keeps its name; never removed
    replaced = ok(admin.patch(f"{API}/pettycash/entries/{pdf['id']}", json={"receipt": data_url(jpeg_with_exif()),
                                                                           "receipt_name": "neu.jpg"}))
    assert replaced["changes"] == 1 and replaced["receipt"]["name"] == "neu.jpg"
    r = admin.patch(f"{API}/pettycash/entries/{photo['id']}", json={"receipt": ""})
    assert r.status_code == 409 and r.json()["code"] == "pc_receipt_kept"
    with db.session() as s:
        owners = sorted(s.scalars(select(StoredFile.owner).where(StoredFile.owner.like("pc_entry:%"))).all())
    assert owners == sorted([f"pc_entry:{pdf['id']}", f"pc_entry:{photo['id']}"])


# --- reports, exports, year boundary ---------------------------------------------------------------------------------

def test_year_boundary_reports_exports_pdf_and_zip(admin):
    year = today().year - 2
    b = box(admin, "Kiosk", 1000, opened=f"{year}-12-01")
    sales = category(admin, "Sales")
    ok(book(admin, b["id"], 2000, "in", when=f"{year}-12-31", text="=HYPERLINK(\"http://x\")", category_id=sales,
            receipt=data_url(pdf_bytes())))
    ok(book(admin, b["id"], 700, "out", when=f"{year + 1}-01-01", text="+49 Telefon",
            receipt=data_url(jpeg_with_exif())))
    ok(book(admin, b["id"], 100, "out", when=f"{year + 1}-02-28", text="@Kaffee"))
    dec = ok(admin.get(f"{API}/pettycash/report", params={"year": year, "month": 12}))["boxes"][0]
    assert (dec["opening"], dec["income"], dec["expense"], dec["closing"]) == (1000, 2000, 0, 3000)
    old = ok(admin.get(f"{API}/pettycash/report", params={"year": year}))
    new = ok(admin.get(f"{API}/pettycash/report", params={"year": year + 1}))
    assert old["closing"] == new["opening"] == 3000 and new["closing"] == 2200
    assert new["boxes"][0]["without_receipt"] == 1
    jan = entries(admin, b["id"], year=year + 1, month=1)
    assert jan["opening"] == 3000 and [i["day"] for i in jan["items"]] == [f"{year + 1}-01-01"]
    assert entries(admin, b["id"], year=year)["closing"] == 3000
    assert ok(admin.get(f"{API}/pettycash/report", params={"year": year - 1}))["boxes"] == []  # not yet opened

    admin.headers["Accept-Language"] = "de"
    csv_file = fetch(admin, "/pettycash/export", format="csv", year=year + 1, box_id=b["id"])
    del admin.headers["Accept-Language"]
    assert f"kassenbuch-{year + 1}-kiosk.csv" in csv_file.headers["content-disposition"]
    rows = list(csv.reader(io.StringIO(csv_file.content.decode("utf-8-sig")), delimiter=";"))
    assert rows[0][:3] == ["Kasse", "Nr.", "Datum"]
    texts = [r[4] for r in rows[1:]]
    assert texts == ["'+49 Telefon", "'@Kaffee"] and rows[1][7] == "7,00" and rows[1][8] == "23,00"
    full = fetch(admin, "/pettycash/export", format="csv", year=year)
    assert "'=HYPERLINK" in full.content.decode("utf-8-sig")
    assert full.content.decode("utf-8-sig").splitlines()[0].startswith("Cash box,No.,Date")  # English: commas
    xlsx = fetch(admin, "/pettycash/export", format="xlsx", year=year)
    sheet = load_workbook(io.BytesIO(xlsx.content)).active
    cell = sheet.cell(row=2, column=5)
    assert cell.value == "=HYPERLINK(\"http://x\")" and cell.data_type == "s"  # a text, never a formula
    assert sheet.cell(row=2, column=7).value == 20.0 and sheet.cell(row=2, column=3).value.year == year

    pdf = fetch(admin, "/pettycash/book-pdf", box_id=b["id"], year=year + 1)
    assert pdf.content.startswith(b"%PDF")
    with db.session() as s:
        from app.commands import Context
        from app.pettycash.models import PcBox
        from app.pettycash.reports import book_pdf

        lines = [line for _, line in book_pdf(Context(session=s, actor="t", lang="de"), s.get(PcBox, b["id"]),
                                              year + 1, None).lines]
    assert "Übertrag (Anfangsbestand)" in lines and "30,00\u00a0€" in lines and "22,00\u00a0€" in lines
    assert f"Kassenbuch Kiosk: {year + 1}" in lines

    z = zipfile.ZipFile(io.BytesIO(fetch(admin, "/pettycash/receipts-zip", year=year).content))
    assert sorted(z.namelist()) == sorted(["index.csv", f"{b['id']:02d}-kiosk/0001_{year}-12-31.pdf"])
    assert "'=HYPERLINK" in z.read("index.csv").decode("utf-8-sig")
    empty = zipfile.ZipFile(io.BytesIO(fetch(admin, "/pettycash/receipts-zip", year=year - 5).content))
    assert empty.namelist() == ["index.csv"]
    # a reversed expense needs no receipt
    undone = ok(book(admin, b["id"], 50, "out", when=f"{year + 1}-03-01"))
    ok(admin.post(f"{API}/pettycash/entries/{undone['id']}/reverse", json={"day": f"{year + 1}-03-02"}))
    assert ok(admin.get(f"{API}/pettycash/report", params={"year": year + 1}))["boxes"][0]["without_receipt"] == 1


@pytest.mark.parametrize(("code", "typed", "minor", "shown_en", "shown_de", "plain"), [
    ("CHF", 123450, 123450, "CHF\u00a01'234.50", "CHF\u00a01'234.50", "1234.50"),
    ("JPY", 1250, 1250, "¥1,250", "1.250\u00a0¥", "1250"),
])
def test_money_and_currency(admin, code, typed, minor, shown_en, shown_de, plain):
    """Review finding 1: amounts follow the club's currency (settings.currency, money.format_amount/plain), with its
    digits: francs the Swiss way, yen without decimals, in texts, CSV, XLSX and the PDF."""
    assert admin.put(f"{API}/club/currency", json={"currency": code}).status_code == 200
    b = box(admin, "Kiosk", typed)
    assert b["currency"] == code and b["balance"] == minor
    assert ok(admin.get(f"{API}/pettycash/settings"))["currency"] == code
    r = ok(admin.post(f"{API}/pettycash/boxes/{b['id']}/count", json={"counted": minor - 50}))
    assert shown_en in r["difference_entry"]["text"]
    r = admin.patch(f"{API}/pettycash/boxes/{b['id']}", json={"closed": True}, headers={"Accept-Language": "de"})
    assert r.json()["code"] == "pc_close_balance" and shown_de in money.format_amount(minor, code, "de")
    assert money.format_amount(minor - 50, code, "de") in r.json()["detail"]
    rows = list(csv.reader(io.StringIO(fetch(admin, "/pettycash/export", format="csv").content.decode("utf-8-sig"))))
    assert rows[1][8] == money.plain(minor - 50, code)
    sheet = load_workbook(io.BytesIO(fetch(admin, "/pettycash/export", format="xlsx").content)).active
    cell = sheet.cell(row=2, column=8)
    assert cell.value == float(money.to_decimal(50, code)) and cell.number_format == (
        "#,##0" if code == "JPY" else "#,##0.00")
    with db.session() as s:
        from app.commands import Context
        from app.pettycash.models import PcBox
        from app.pettycash.reports import book_pdf

        lines = [line for _, line in book_pdf(Context(session=s, actor="t", lang="en"), s.get(PcBox, b["id"]),
                                              today().year, None).lines]
    assert money.format_amount(minor - 50, code, "en") in lines
    assert core.money is money and not hasattr(core, "decimal") and not hasattr(core, "_SYMBOLS")  # no own helpers


# --- audit, texts, demo, deletion ------------------------------------------------------------------------------------

def test_audit_without_values(admin):
    b = box(admin, "Geheimkasse", 4711)
    e = ok(book(admin, b["id"], 1234, text="Geheimer Zweck", receipt=data_url(pdf_bytes())))
    ok(admin.post(f"{API}/pettycash/boxes/{b['id']}/count", json={"counted": 3333, "counted_by": "Zähler Zorro"}))
    fetch(admin, "/pettycash/export", format="csv")
    admin.get(f"{API}/pettycash/entries/{e['id']}/receipt")
    with db.session() as s:
        rows = s.scalars(select(AuditLog).where(AuditLog.command.like("pettycash%"))).all()
    assert {r.command for r in rows} >= {"pettycash_box_create", "pettycash_entry_create", "pettycash_count",
                                         "pettycash_export", "pettycash_download", "pettycash_receipt"}
    for r in rows:
        blob = f"{r.target} {r.detail}"
        for secret in ("Geheim", "4711", "1234", "3333", "Zorro", "JVBER"):
            assert secret not in blob, (r.command, secret)
    assert any(r.command == "pettycash_entry_create" and r.target == str(e["id"]) for r in rows)


def test_every_text_has_every_language():
    for code, texts in MESSAGES.items():
        assert code in i18n.MESSAGES
        for lang in i18n.LANGUAGES:
            assert texts.get(lang), (code, lang)
    import inspect
    import re

    from app import filecheck
    from app.pettycash import boxes, reports
    from app.pettycash import core as core_module
    from app.pettycash import entries as entries_module

    source = "\n".join(inspect.getsource(m) for m in (boxes, core_module, entries_module, reports))
    used = set(re.findall(r'"(pc_[a-z_]+)"', source)) - {"pc_entry", "pc_box", "pc_receipt_"}
    used |= {"pc_receipt_" + c for c in re.findall(r'"file_([a-z_]+)"', inspect.getsource(filecheck))
             if c != "unreadable"}  # the shared checks, said about a receipt
    used |= {f"pc_fixed_{r}" for r in ("closed", "counted", "reversed", "locked")}
    used |= {f"pc_{p}_{k}" for p in ("kind",) for k in ("booking", "bank", "transfer", "difference", "reversal")}
    used |= {f"pc_group_{k}" for k in ("transfer", "bank", "difference", "none")}
    used |= {f"pc_col_{h}" for h in reports.HEAD}
    assert {u for u in used if not u.startswith(("pc_group_", "pc_kind_", "pc_col_", "pc_fixed_"))} - set(MESSAGES) \
        == set(), "a code without a text"
    assert used - set(MESSAGES) == set()


@pytest.mark.parametrize("lang", ["de", "en"])
def test_demo_has_two_boxes_with_a_month_of_entries(monkeypatch, lang):
    from app import config
    from app.pettycash.demo import TEXTS

    from .conftest import make_client

    monkeypatch.setenv("VH_DEMO", "1")
    monkeypatch.setenv("VH_DEMO_LANG", lang)
    monkeypatch.delenv("VH_ADMIN_LOGIN", raising=False)
    config.settings.cache_clear()
    c = make_client()  # the demo server seeds its empty database at start
    listed = c.get(f"{API}/pettycash/boxes").json()["items"]
    assert [b["name"] for b in listed] == sorted([TEXTS[lang]["main"], TEXTS[lang]["kiosk"]], key=str.lower)
    main = next(b for b in listed if b["name"] == TEXTS[lang]["main"])
    kiosk = next(b for b in listed if b["name"] == TEXTS[lang]["kiosk"])
    assert main["mine"] and kiosk["department"] and kiosk["keepers"][0]["member_id"]
    assert (main["balance"], kiosk["balance"]) == (18160, 11881) and kiosk["last_count"]["difference"] == -120
    with db.session() as s:
        rows = s.scalars(select(PcEntry)).all()
    assert len(rows) > 12 and {r.kind for r in rows} == {"booking", "transfer", "bank", "reversal", "difference"}
    assert sum(r.signed for r in rows if r.kind == "transfer") == 0
    assert sum(1 for r in rows if r.receipt_file_id) == 2
    assert date.fromisoformat(min(r.day for r in rows)) >= today() - timedelta(days=31)
    c.headers["X-Vereinsheim"] = "1"
    assert fetch(c, "/pettycash/book-pdf", box_id=kiosk["id"]).content.startswith(b"%PDF")


def test_member_deleted_for_good_is_no_longer_keeper_and_the_book_stays(admin):
    m = ok(admin.post(f"{API}/members", json={"first_name": "Kai", "last_name": "Kasse", "joined_on": day()}))
    b = box(admin, opening=1000, keeper_member_ids=[m["id"]])
    ok(book(admin, b["id"], 300, text="Würstchen"))
    calls = []
    from app import archive

    hook = next(h for h in archive.hooks() if h.__module__ == "app.pettycash.boxes")
    archive._EXTRA.append(lambda s, member_id: calls.append(member_id))
    assert delete_member(admin, m["id"]).status_code == 200
    assert calls == [m["id"]] and hook.__name__ == "forget_member"
    after = ok(admin.get(f"{API}/pettycash/boxes/{b['id']}"))
    assert after["keepers"] == [] and after["balance"] == 700
    assert entries(admin, b["id"])["items"][0]["text"] == "Würstchen"
    archive._EXTRA.pop()
