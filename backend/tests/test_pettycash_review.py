"""Review of the petty cash (Fable, 2026-12-21): one regression test per finding (docs/testing.md maps them), and the
decisions taken with it (module off by default, keepers fetch the files of their own boxes, receipts optional with a
warning for income too)."""

import inspect
import io
import sqlite3
import zipfile
from datetime import UTC, datetime, timedelta

import pytest
from pypdf import PdfWriter
from pypdf.generic import ArrayObject, DictionaryObject, NameObject, TextStringObject
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from app import db, filestore, worker
from app.models import StoredFile
from app.pettycash import core, reports
from app.pettycash.models import PcDownload, PcEntryChange

from .test_archive import archive_it, former
from .test_pettycash import API, book, box, data_url, day, entries, fetch, jpeg_with_exif, ok, pdf_bytes
from .test_roles import _account


@pytest.fixture
def pc(admin):
    assert admin.patch(f"{API}/club/modules", json={"pettycash": True}).status_code == 200
    return admin


def _pdf(build=None, pages: int = 1) -> bytes:
    w = PdfWriter()
    for _ in range(pages):
        w.add_blank_page(200, 200)
    if build:
        build(w)
    out = io.BytesIO()
    w.write(out)
    return out.getvalue()


# --- decisions -------------------------------------------------------------------------------------------------------

def test_module_is_off_by_default(admin):
    r = admin.get(f"{API}/pettycash/boxes")
    assert r.status_code == 409 and r.json()["code"] == "module_off"
    assert admin.get(f"{API}/public/club/modules").json()["pettycash"] is False


# --- 2. currency changes ---------------------------------------------------------------------------------------------

def test_2_currency_change_converts_openings_and_is_refused_once_booked(pc):
    b = box(pc, "Kiosk", 1250)
    assert pc.put(f"{API}/club/currency", json={"currency": "JPY"}).status_code == 200
    assert ok(pc.get(f"{API}/pettycash/boxes/{b['id']}"))["opening_balance"] == 13  # 12.50 EUR -> 13 JPY
    assert pc.put(f"{API}/club/currency", json={"currency": "EUR"}).status_code == 200
    ok(pc.post(f"{API}/pettycash/boxes/{b['id']}/count", json={"counted": 1300}))  # a count alone locks it
    r = pc.put(f"{API}/club/currency", json={"currency": "CHF"})
    assert r.status_code == 409 and r.json()["code"] == "pc_currency_locked"
    other = box(pc, "Leer", 0)
    ok(book(pc, other["id"], 1, "in"))
    assert pc.put(f"{API}/club/currency", json={"currency": "CHF"}).json()["code"] == "pc_currency_locked"
    # the fees module, which owns the command, does not know the petty cash (a hook registry in settings.py)
    from app import feeruns

    assert "pettycash" not in inspect.getsource(feeruns)


# --- 3. lock days, receipts, history ---------------------------------------------------------------------------------

def test_3_raising_lock_days_does_not_reopen_old_entries(pc):
    ok(pc.patch(f"{API}/pettycash/settings", json={"lock_days": 0}))
    b = box(pc, opening=1000)
    e = ok(book(pc, b["id"], 100))
    assert e["fixed"] == "locked"
    ok(pc.patch(f"{API}/pettycash/settings", json={"lock_days": 60}))
    assert entries(pc, b["id"])["items"][0]["fixed"] == "locked"
    assert pc.patch(f"{API}/pettycash/entries/{e['id']}", json={"text": "x"}).json()["code"] == "pc_entry_fixed"


def test_3_receipt_replaced_only_on_the_booking_day_never_removed_and_history_kept(pc, monkeypatch):
    b = box(pc, opening=1000)
    two_days_ago = (datetime.now(UTC) - timedelta(days=2)).replace(microsecond=0).isoformat()
    monkeypatch.setattr(core, "utcnow", lambda: two_days_ago)
    old = ok(book(pc, b["id"], 100, receipt=data_url(pdf_bytes())))
    monkeypatch.undo()
    assert old["fixed"] == "" and old["receipt_replaceable"] is False
    r = pc.patch(f"{API}/pettycash/entries/{old['id']}", json={"receipt": data_url(jpeg_with_exif())})
    assert r.status_code == 409 and r.json()["code"] == "pc_receipt_kept"
    ok(pc.patch(f"{API}/pettycash/entries/{old['id']}", json={"text": "Bälle, zwei"}))  # text still changes
    changed = ok(pc.patch(f"{API}/pettycash/entries/{old['id']}", json={"text": "Bälle, drei"}))
    assert changed["changes"] == 2
    with db.session() as s:
        history = s.scalars(select(PcEntryChange).where(PcEntryChange.entry_id == old["id"])
                            .order_by(PcEntryChange.id)).all()
        assert [(h.field, h.old_value, h.new_value) for h in history] == [
            ("text", "Bälle", "Bälle, zwei"), ("text", "Bälle, zwei", "Bälle, drei")]
    # the database keeps the receipt and the history whatever a code path tries
    with db.session(write=True) as s, pytest.raises(IntegrityError, match="receipt"):
        s.execute(text("UPDATE pc_entry SET receipt_file_id = NULL WHERE id = :i"), {"i": old["id"]})
    with db.session(write=True) as s, pytest.raises(IntegrityError, match="history"):
        s.execute(text("DELETE FROM pc_entry_change"))
    with db.session(write=True) as s, pytest.raises(IntegrityError, match="not changed"):
        s.execute(text("UPDATE pc_entry SET editable_until = '2999-01-01T00:00:00+00:00'"))
    with db.session(write=True) as s, pytest.raises(IntegrityError, match="not changed"):
        s.execute(text("UPDATE pc_entry SET created_at = '2999-01-01T00:00:00+00:00'"))
    # on the day of booking a wrong photo is replaced
    fresh = ok(book(pc, b["id"], 100, receipt=data_url(pdf_bytes())))
    assert fresh["receipt_replaceable"] is True
    ok(pc.patch(f"{API}/pettycash/entries/{fresh['id']}", json={"receipt": data_url(jpeg_with_exif())}))


# --- 4. difference entries -------------------------------------------------------------------------------------------

def test_4_a_count_difference_is_not_reversed(pc):
    b = box(pc, opening=1000)
    diff = ok(pc.post(f"{API}/pettycash/boxes/{b['id']}/count", json={"counted": 900}))["difference_entry"]
    assert diff["can_reverse"] is False
    r = pc.post(f"{API}/pettycash/entries/{diff['id']}/reverse", json={})
    assert r.status_code == 409 and r.json()["code"] == "pc_reverse_difference"
    assert "count" in r.json()["detail"]


# --- 5. receipts ZIP -------------------------------------------------------------------------------------------------

@pytest.mark.parametrize(("lang", "sep"), [("de", ";"), ("en", ",")])
def test_5_zip_folders_keep_boxes_with_the_same_slug_apart(pc, lang, sep):
    one, two, umlaut = box(pc, "Kasse 1", 1000), box(pc, "Kasse-1", 1000), box(pc, "Größe Ä", 1000)
    for b in (one, two, umlaut):
        ok(book(pc, b["id"], 100, receipt=data_url(pdf_bytes())))
    pc.headers["Accept-Language"] = lang
    z = zipfile.ZipFile(io.BytesIO(fetch(pc, "/pettycash/receipts-zip").content))
    del pc.headers["Accept-Language"]
    names = sorted(n for n in z.namelist() if n != "index.csv")
    assert names == sorted([f"{one['id']:02d}-kasse-1/0001_{day()}.pdf", f"{two['id']:02d}-kasse-1/0001_{day()}.pdf",
                            f"{umlaut['id']:02d}-grosse-a/0001_{day()}.pdf"])
    head = z.read("index.csv").decode("utf-8-sig").splitlines()[0]
    assert head.count(sep) == 4


# --- 6. files as background jobs -------------------------------------------------------------------------------------

def test_6_files_are_jobs_with_a_temporary_file_fetched_once_by_who_asked(pc):
    b = box(pc, opening=1000)
    ok(book(pc, b["id"], 100, receipt=data_url(pdf_bytes())))
    job = ok(pc.post(f"{API}/pettycash/receipts-zip", json={}))
    assert job["kind"] == "pettycash_file" and job["total"] == 1
    assert worker.wait(30)
    with db.session() as s:
        row = s.get(PcDownload, job["target_id"])
        stored = s.get(StoredFile, row.file_id)
        assert stored.encrypted and stored.location.startswith(filestore.TEMPORARY)  # backups skip it
        file_id = stored.id
    _, other = _account(pc, "zweite", ["board"])
    assert other.get(f"{API}/pettycash/downloads/{job['target_id']}").status_code == 404
    assert pc.get(f"{API}/pettycash/downloads/{job['target_id']}").status_code == 200
    assert pc.get(f"{API}/pettycash/downloads/{job['target_id']}").status_code == 404  # once
    with db.session() as s:
        assert s.get(StoredFile, file_id) is None
    # an hour later it is gone, and the housekeeping takes it away
    late = ok(pc.post(f"{API}/pettycash/export", json={"format": "csv"}))
    assert worker.wait(30)
    old = (datetime.now(UTC) - timedelta(hours=2)).replace(microsecond=0).isoformat()
    with db.session(write=True) as s:
        s.get(PcDownload, late["target_id"]).created_at = old
    assert pc.get(f"{API}/pettycash/downloads/{late['target_id']}").json()["code"] == "pc_file_gone"
    reports.clean_downloads()
    with db.session() as s:
        assert s.get(PcDownload, late["target_id"]) is None
        assert not s.scalars(select(StoredFile).where(StoredFile.owner.like("pc_download:%"))).all()


def test_6_keepers_get_files_of_their_own_boxes_only(pc):
    uid, keeper = _account(pc, "kiosk", ["pettycash"])
    mine, other = box(pc, "Kiosk", 1000, keeper_user_ids=[uid]), box(pc, "Haupt", 1000)
    ok(book(pc, other["id"], 100, text="fremd"))
    ok(book(keeper, mine["id"], 100, text="eigen"))
    assert fetch(keeper, "/pettycash/book-pdf", box_id=mine["id"]).content.startswith(b"%PDF")
    assert keeper.post(f"{API}/pettycash/book-pdf", json={"box_id": other["id"]}).status_code == 404
    content = fetch(keeper, "/pettycash/export", format="csv").content.decode("utf-8-sig")
    assert "eigen" in content and "fremd" not in content  # every box the keeper sees: their own
    assert keeper.post(f"{API}/pettycash/receipts-zip", json={}).status_code == 403


# --- 7. PDF receipts -------------------------------------------------------------------------------------------------

def _javascript(w: PdfWriter) -> None:
    """Document-level JavaScript (the names tree), as a viewer runs it on opening."""
    action = w._add_object(DictionaryObject({NameObject("/S"): NameObject("/JavaScript"),
                                             NameObject("/JS"): TextStringObject("app.alert(1)")}))
    w._root_object[NameObject("/Names")] = DictionaryObject({NameObject("/JavaScript"): DictionaryObject(
        {NameObject("/Names"): ArrayObject([TextStringObject("x"), action])})})


def _open_action(w: PdfWriter) -> None:
    w._root_object[NameObject("/OpenAction")] = DictionaryObject({
        NameObject("/S"): NameObject("/URI"), NameObject("/URI"): TextStringObject("https://example.org")})


@pytest.mark.parametrize(("name", "raw", "code"), [
    ("javascript", lambda: _pdf(_javascript), "pc_receipt_active"),
    ("open action", lambda: _pdf(_open_action), "pc_receipt_active"),
    ("attachment", lambda: _pdf(lambda w: w.add_attachment("x.exe", b"MZ")), "pc_receipt_active"),
    ("encrypted", lambda: _pdf(lambda w: w.encrypt("geheim")), "pc_receipt_encrypted"),
    ("too many pages", lambda: _pdf(pages=core.MAX_PDF_PAGES + 1), "pc_receipt_pages"),
    ("no page", lambda: _pdf(pages=0), "pc_bad_receipt"),
    ("zip polyglot", lambda: _polyglot(), "pc_bad_receipt"),
    ("html polyglot", lambda: b"%PDF-1.4\n<html><script>alert(1)</script></html>\n" + pdf_bytes()[9:],
     "pc_bad_receipt"),
    ("appended", lambda: pdf_bytes() + b"\n<script>alert(1)</script>", "pc_bad_receipt"),
])
def test_7_pdf_receipts_are_checked_strictly(pc, name, raw, code):
    b = box(pc, opening=10000)
    r = book(pc, b["id"], 100, receipt=data_url(raw()))
    assert r.status_code == 400 and r.json()["code"] == code, (name, r.text)
    assert entries(pc, b["id"])["items"] == []  # nothing booked


def _polyglot() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("evil.html", "<script>alert(1)</script>")
        z.comment = b"\n%%EOF"
    return pdf_bytes() + b"\n" + buf.getvalue()


def test_7_good_pdfs_are_kept_byte_for_byte_and_photos_decoded_once(pc, monkeypatch):
    b = box(pc, opening=10000)
    raw = _pdf(pages=3)
    e = ok(book(pc, b["id"], 100, receipt=data_url(raw)))
    assert pc.get(f"{API}/pettycash/entries/{e['id']}/receipt").content == raw
    from app.homepage import images

    calls = []
    real = images.picture
    monkeypatch.setattr(images, "picture", lambda data, *a, **k: calls.append(1) or real(data, *a, **k))
    ok(book(pc, b["id"], 100, receipt=data_url(jpeg_with_exif())))
    assert calls == [1]

    def huge(*_a, **_k):
        from app.commands import CommandError

        raise CommandError("hp_image_pixels", 400, 40)

    monkeypatch.setattr(images, "picture", huge)
    r = book(pc, b["id"], 100, receipt=data_url(jpeg_with_exif()))
    assert r.json()["code"] == "pc_receipt_pixels"


# --- 8., 9. the database protects the book ---------------------------------------------------------------------------

def test_8_triggers_and_checks_protect_counts_boxes_and_entries(pc):
    b = box(pc, opening=1000)
    e = ok(book(pc, b["id"], 100))
    ok(pc.post(f"{API}/pettycash/boxes/{b['id']}/count", json={"counted": 900}))
    keys = {"e": e["id"], "b": b["id"], "d": day()}
    refused = [
        ("DELETE FROM pc_count", "never deleted"),
        ("UPDATE pc_count SET counted = 1", "count again"),
        ("UPDATE pc_box SET opening_balance = 5", "opening balance"),
        ("UPDATE pc_box SET opening_on = '2000-01-01'", "opening balance"),
        ("UPDATE pc_box SET next_number = 1", "only grow"),
        ("REPLACE INTO pc_entry (id, box_id, number, day, direction, amount, kind, created_at) "
         "VALUES (:e, :b, 99, :d, 'in', 1, 'booking', 'x')", "never deleted"),
        ("REPLACE INTO pc_count (id, box_id, day, counted, book, created_at) "
         "SELECT id, box_id, day, 0, 0, 'x' FROM pc_count", "never deleted"),
        ("INSERT INTO pc_entry (box_id, number, day, direction, amount, created_at) "
         "VALUES (:b, 50, :d, 'in', 0, 'x')", "CHECK"),
        ("INSERT INTO pc_entry (box_id, number, day, direction, amount, created_at) "
         "VALUES (:b, 51, :d, 'sideways', 1, 'x')", "CHECK"),
        ("INSERT INTO pc_entry (box_id, number, day, direction, amount, kind, created_at) "
         "VALUES (:b, 52, :d, 'in', 1, 'gift', 'x')", "CHECK"),
        ("INSERT INTO pc_keeper (box_id, created_at) VALUES (:b, 'x')", "CHECK"),
        ("INSERT INTO pc_keeper (box_id, admin_user_id, member_id, created_at) VALUES (:b, 1, 1, 'x')",
         "CHECK"),
    ]
    for sql, why in refused:
        with db.session(write=True) as s, pytest.raises(IntegrityError, match=why):
            s.execute(text(sql), keys)
    with db.session(write=True) as s:
        s.execute(text("INSERT INTO pc_keeper (box_id, admin_user_id, created_at) VALUES (:b, 1, 'x')"), keys)
        with pytest.raises(IntegrityError, match="UNIQUE"):
            s.execute(text("INSERT INTO pc_keeper (box_id, admin_user_id, created_at) VALUES (:b, 1, 'x')"), keys)
        s.rollback()
    with db.session() as s:
        assert s.execute(text("PRAGMA recursive_triggers")).scalar() == 1


def test_9_opening_balance_is_fixed_by_a_count_too(pc):
    b = box(pc, opening=1000)
    ok(pc.post(f"{API}/pettycash/boxes/{b['id']}/count", json={"counted": 1000}))  # no difference, no entry
    r = pc.patch(f"{API}/pettycash/boxes/{b['id']}", json={"opening_balance": 2000})
    assert r.status_code == 409 and r.json()["code"] == "pc_opening_fixed"


TRIGGERS = {"pc_entry_no_delete", "pc_entry_fixed", "pc_entry_receipt_kept", "pc_entry_change_kept",
            "pc_entry_change_no_delete", "pc_count_no_delete", "pc_count_fixed", "pc_box_opening_fixed",
            "pc_box_numbers_grow"}


def _triggers(path) -> set[str]:
    con = sqlite3.connect(path)
    try:
        return {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'trigger'")}
    finally:
        con.close()


def test_8_triggers_exist_after_migrate_demo_build_and_restore(pc, tmp_path):
    from app import backup
    from app.config import settings
    from app.demo import build

    assert TRIGGERS <= _triggers(settings().db_path)
    build(tmp_path / "demo.sqlite3", "de")
    assert TRIGGERS <= _triggers(tmp_path / "demo.sqlite3")
    from .test_backup import KEY, _run

    assert pc.post(f"{API}/backup/key", json={"passphrase": KEY}).status_code == 200
    b = box(pc, opening=1000)
    _run(pc, push=False)
    ok(book(pc, b["id"], 300))  # after the backup: the restore takes the book back
    name = pc.get(f"{API}/backup").json()["backups"][0]["name"]
    stamp = pc.get(f"{API}/backup").json()["backups"][0]["day"]
    assert pc.post(f"{API}/backup/files/{name}/restore", json={"confirm": stamp}).status_code == 200
    assert backup.wait_for_job().ok
    assert TRIGGERS <= _triggers(settings().db_path)
    assert ok(pc.get(f"{API}/pettycash/boxes/{b['id']}"))["balance"] == 1000


# --- 10. keepers and transfers ---------------------------------------------------------------------------------------

def test_10_keeper_cannot_reverse_a_transfer_into_a_box_of_others(pc):
    uid, keeper = _account(pc, "kiosk", ["pettycash"])
    mine, other = box(pc, "Kiosk", 5000, keeper_user_ids=[uid]), box(pc, "Haupt", 1000)
    legs = ok(pc.post(f"{API}/pettycash/transfers", json={"from_box_id": mine["id"], "to_box_id": other["id"],
                                                           "amount": 1000}))["items"]
    shown = entries(keeper, mine["id"])["items"][0]
    assert shown["id"] == legs[0]["id"] and shown["can_reverse"] is False
    assert entries(pc, mine["id"])["items"][0]["can_reverse"] is True
    r = keeper.post(f"{API}/pettycash/entries/{legs[0]['id']}/reverse", json={})
    assert r.status_code == 409 and r.json()["code"] == "pc_reverse_other_box"
    # categories count only the entries of boxes the caller sees
    material = next(c["id"] for c in ok(pc.get(f"{API}/pettycash/categories"))["items"] if c["name"] == "Material")
    ok(book(pc, other["id"], 100, category_id=material))
    used = {c["name"]: c["used"] for c in ok(keeper.get(f"{API}/pettycash/categories"))["items"]}
    assert used["Material"] == 0
    assert {c["name"]: c["used"] for c in ok(pc.get(f"{API}/pettycash/categories"))["items"]}["Material"] == 1


# --- 11. keepers: archived members, accounts that cannot book --------------------------------------------------------

def test_11_archived_member_is_no_longer_keeper(pc):
    m = former(pc, "Kai", left=day(-1))
    b = box(pc, opening=1000, keeper_member_ids=[m["id"]])
    assert archive_it(pc, m["id"]).status_code == 200
    assert ok(pc.get(f"{API}/pettycash/boxes/{b['id']}"))["keepers"] == []


def test_11_an_account_that_cannot_book_is_refused_as_keeper(pc):
    uid, _ = _account(pc, "buero", ["members"])
    r = pc.post(f"{API}/pettycash/boxes", json={"name": "Kiosk", "keeper_user_ids": [uid]})
    assert r.status_code == 409 and r.json()["code"] == "pc_keeper_cannot_book"
    options = ok(pc.get(f"{API}/pettycash/keeper-options"))["items"]
    assert next(o for o in options if o["id"] == uid)["books"] is False


# --- 13. never below zero at any row ---------------------------------------------------------------------------------

def test_13_balance_never_below_zero_at_any_row_in_book_order(pc):
    b = box(pc, opening=0, allow_negative=True)
    ok(book(pc, b["id"], 100, "out"))  # no. 1: -1.00 for a moment
    ok(book(pc, b["id"], 100, "in"))  # no. 2: the day ends at 0
    r = pc.patch(f"{API}/pettycash/boxes/{b['id']}", json={"allow_negative": False})
    assert r.status_code == 409 and r.json()["code"] == "pc_negative"


# --- 14. the PDF cash book as a table of pdfs ------------------------------------------------------------------------

def test_14_pdf_table_repeats_its_head_on_every_page_without_private_writer(pc):
    b = box(pc, opening=100000)
    for n in range(70):
        ok(book(pc, b["id"], 100 + n, text=f"Eintrag {n}"))
    with db.session() as s:
        from app.commands import Context
        from app.pettycash.models import PcBox

        rendered = reports.book_pdf(Context(session=s, actor="t", lang="en"), s.get(PcBox, b["id"]), int(day()[:4]),
                                    None)
    pages = {page for page, line in rendered.lines if line == "Balance"}  # the head's last column
    assert max(page for page, _ in rendered.lines) >= 2 and len(pages) >= 2
    assert "_Writer" not in inspect.getsource(reports)


# --- 15. totals across boxes -----------------------------------------------------------------------------------------

def test_15_totals_of_all_boxes_leave_transfers_out(pc):
    a, b = box(pc, "A", 5000), box(pc, "B", 0)
    ok(pc.post(f"{API}/pettycash/transfers", json={"from_box_id": a["id"], "to_box_id": b["id"], "amount": 2000}))
    ok(book(pc, b["id"], 300, "in"))
    report = ok(pc.get(f"{API}/pettycash/report"))
    assert (report["income"], report["expense"]) == (300, 0)
    assert report["transfer_in"] == report["transfer_out"] == 2000
    assert report["closing"] == report["opening"] + 300


# --- decisions: receipts optional, income without receipt counted ----------------------------------------------------

def test_income_without_receipt_is_counted_too(pc):
    b = box(pc, opening=0)
    ok(book(pc, b["id"], 500, "in"))
    ok(book(pc, b["id"], 100, "out"))
    assert ok(pc.get(f"{API}/pettycash/report"))["boxes"][0]["without_receipt"] == 2

