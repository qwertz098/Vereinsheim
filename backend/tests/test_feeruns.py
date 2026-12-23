import importlib.resources
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import xmlschema
from sqlalchemy import select

from app import db, sepa
from app.models import AuditLog, StoredFile

# the club's today as app.dates.today() gives it (default time zone; settings are not loaded at import)
TODAY = datetime.now(ZoneInfo("Europe/Berlin")).date()
IBAN = "DE89 3704 0044 0532 0130 00"
CREDITOR = {"creditor_name": "TSV Beispiel 1890 e.V.", "creditor_iban": "DE02120300000000202051",
            "creditor_id": "DE98ZZZ09999999999"}
SIGNED = (TODAY - timedelta(days=30)).isoformat()  # a mandate in use (older unused ones lapse)
WHEN = sepa.earliest_collection(TODAY).isoformat()
SCHEMA = xmlschema.XMLSchema(str(importlib.resources.files("sepaxml") / "schemas" / "pain.008.001.08.xsd"))


def setup_club(admin, period_start="2026-01-01"):
    admin.patch("/api/v1/fees/settings", json=CREDITOR)
    kids = admin.post("/api/v1/fees/categories", json={"name": "Kinder", "age_from": 0, "age_to": 17}).json()
    admin.post("/api/v1/fees/rates", json={"amount_cents": 6000, "valid_from": "2020-01-01"})
    admin.post("/api/v1/fees/rates", json={"category_id": kids["id"], "amount_cents": 3000,
                                           "valid_from": "2020-01-01"})
    admin.post("/api/v1/fees/rates", json={"kind": "family", "amount_cents": 9000, "valid_from": "2020-01-01"})

    def m(first, **kw):
        body = {"first_name": first, "last_name": "Muster", "joined_on": "2020-01-01", **kw}
        return admin.post("/api/v1/members", json=body).json()

    mum = m("Eva", iban=IBAN, account_holder="Eva Muster", mandate_signed_on=SIGNED)
    kid = m("Ben", birth_date="2015-03-01")
    single = m("Jo", iban="DE02120300000000202051", account_holder="Jo Muster", mandate_signed_on=SIGNED)
    no_mandate = m("Ida")
    admin.post("/api/v1/families", json={"name": "Muster", "member_ids": [mum["id"], kid["id"]],
                                         "payer_member_id": mum["id"]})
    return mum, kid, single, no_mandate


def test_settings_validation(admin):
    assert admin.patch("/api/v1/fees/settings", json={"creditor_id": "DE97ZZZ09999999999"}).json()["code"] == \
        "bad_creditor_id"
    assert admin.patch("/api/v1/fees/settings", json={"remittance": "{nope}"}).json()["code"] == "bad_remittance"
    r = admin.patch("/api/v1/fees/settings", json=CREDITOR).json()
    assert r["ready"] is True and r["period_months"] == 6


def test_leaving_date(admin):
    r = admin.get("/api/v1/members/leaving-date", params={"notice_on": "2026-05-20"}).json()
    assert r["left_on"] == "2026-12-31"
    admin.patch("/api/v1/club/modules", json={"fees": False})  # without fees: the end of the month
    r = admin.get("/api/v1/members/leaving-date", params={"notice_on": "2026-05-20"}).json()
    assert r["left_on"] == "2026-05-31"


def test_run_draft_family_and_problems(admin):
    mum, kid, single, ida = setup_club(admin)
    run = admin.post("/api/v1/fees/runs", json={"period_start": "2026-03-01"}).json()
    assert run["period_start"] == "2026-01-01" and run["period_end"] == "2026-06-30"
    items = {i["payer_name"]: i for i in run["items"]}
    assert items["Eva Muster"]["amount_cents"] == 9000  # family rate instead of 60 + 30
    assert {line["name"] for line in items["Eva Muster"]["lines"]} == {"Eva Muster", "Ben Muster"}
    assert items["Jo Muster"]["amount_cents"] == 6000
    assert items["Ida Muster"]["problem"] == "no_mandate"
    assert run["total_cents"] == 21000 and run["collectable_cents"] == 15000
    again = admin.post("/api/v1/fees/runs", json={"period_start": "2026-06-30"})
    assert again.json()["code"] == "period_has_run"


def test_finalize_writes_valid_pain008(admin):
    setup_club(admin)
    run = admin.post("/api/v1/fees/runs", json={"period_start": "2026-01-01"}).json()
    final = admin.post(f"/api/v1/fees/runs/{run['id']}/finalize", json={"collection_date": WHEN}).json()
    assert final["status"] == "final" and final["has_file"]
    assert final["file_cents"] == 15000 and final["file_count"] == 2 and final["downloaded_at"] is None
    eva = next(i for i in final["items"] if i["payer_name"] == "Eva Muster")
    assert eva["end_to_end_id"] == f"VH{run['id']}-{eva['id']}" and eva["mandate_ref"] and eva["iban_hint"]
    r = admin.get(f"/api/v1/fees/runs/{run['id']}/file")
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    SCHEMA.validate(r.content.decode())  # raises if the file does not follow pain.008.001.08
    text = r.content.decode()
    assert "<NbOfTxs>2</NbOfTxs>" in text and "<CtrlSum>150.00</CtrlSum>" in text
    assert "DE89370400440532013000" in text and "M-1" in text
    assert admin.get(f"/api/v1/fees/runs/{run['id']}").json()["downloaded_at"] is not None
    # the file is encrypted at rest
    with db.session() as s:
        row = s.scalars(select(StoredFile)).one()
        assert row.owner == f"fee_run:{run['id']}"
        assert s.scalar(select(AuditLog).where(AuditLog.command == "fee_run_file")) is not None
    from app.config import settings

    path = settings().data_dir / "files" / row.location
    assert b"DE89370400440532013000" not in path.read_bytes()
    # a final run is never changed or deleted, only cancelled; its file stays
    assert admin.post(f"/api/v1/fees/runs/{run['id']}/recalculate").json()["code"] == "run_not_draft"
    assert admin.delete(f"/api/v1/fees/runs/{run['id']}").json()["code"] == "run_not_draft"
    assert admin.post("/api/v1/fees/runs", json={"period_start": "2026-01-01"}).json()["code"] == "period_has_run"
    # it may be at the bank: whoever cancels says that it is not collected (else everybody pays twice)
    cancel = f"/api/v1/fees/runs/{run['id']}/cancel"
    refused = admin.post(cancel, json={"reason": "Bank refused"})
    assert refused.status_code == 409 and refused.json()["code"] == "run_cancel_downloaded"
    cancelled = admin.post(cancel, json={"reason": "Bank refused", "not_at_bank": True}).json()
    assert cancelled["status"] == "cancelled" and cancelled["cancel_reason"] == "Bank refused"
    r = admin.get(f"/api/v1/fees/runs/{run['id']}/file")
    assert path.exists() and r.status_code == 409 and r.json()["code"] == "run_file_cancelled"
    again = admin.post("/api/v1/fees/runs", json={"period_start": "2026-01-01"}).json()
    assert again["status"] == "draft" and again["total_cents"] == 21000
    assert [x["run_id"] for x in again["cancelled_files"]] == [run["id"]]  # said to whoever makes it final


def test_finalize_rules(admin):
    admin.post("/api/v1/fees/rates", json={"amount_cents": 6000, "valid_from": "2020-01-01"})
    run = admin.post("/api/v1/fees/runs", json={"period_start": "2026-01-01"}).json()
    final = f"/api/v1/fees/runs/{run['id']}/finalize"
    assert admin.post(final, json={"collection_date": WHEN}).json()["code"] == "nothing_to_collect"
    admin.delete(f"/api/v1/fees/runs/{run['id']}")
    admin.post("/api/v1/members", json={"first_name": "Eva", "last_name": "Muster", "joined_on": "2020-01-01",
                                        "iban": IBAN, "account_holder": "Eva Muster", "mandate_signed_on": SIGNED})
    run = admin.post("/api/v1/fees/runs", json={"period_start": "2026-01-01"}).json()
    final = f"/api/v1/fees/runs/{run['id']}/finalize"
    assert admin.post(final, json={"collection_date": WHEN}).json()["code"] == "creditor_missing"
    admin.patch("/api/v1/fees/settings", json=CREDITOR)
    assert admin.post(final, json={}).json()["code"] == "collection_date_missing"
    r = admin.post(final, json={"collection_date": TODAY.isoformat()}).json()
    assert r["code"] == "collection_date_too_early" and r["earliest"] == WHEN
    sunday = date.fromisoformat(WHEN) + timedelta(days=30)
    sunday += timedelta(days=6 - sunday.weekday())
    r = admin.post(final, json={"collection_date": sunday.isoformat()}).json()
    assert r["code"] == "collection_date_not_business_day" and r["next"] > sunday.isoformat()


def test_finalize_refuses_changed_data(admin):
    mum, *_ = setup_club(admin)
    run = admin.post("/api/v1/fees/runs", json={"period_start": "2026-01-01"}).json()
    admin.post("/api/v1/members", json={"first_name": "Neu", "last_name": "Muster", "joined_on": "2026-02-01"})
    r = admin.post(f"/api/v1/fees/runs/{run['id']}/finalize", json={"collection_date": WHEN})
    assert r.status_code == 409 and r.json()["code"] == "run_changed"
    admin.post(f"/api/v1/fees/runs/{run['id']}/recalculate")
    assert admin.post(f"/api/v1/fees/runs/{run['id']}/finalize", json={"collection_date": WHEN}).status_code == 200


def test_unfinished_period_and_supplementary_run(admin):
    admin.patch("/api/v1/fees/settings", json=CREDITOR)
    admin.post("/api/v1/fees/rates", json={"amount_cents": 6000, "valid_from": "2020-01-01"})
    admin.post("/api/v1/members", json={"first_name": "Jo", "last_name": "A", "joined_on": "2020-01-01",
                                        "iban": IBAN, "account_holder": "Jo A", "mandate_signed_on": SIGNED})
    today = TODAY.isoformat()
    r = admin.post("/api/v1/fees/runs", json={"period_start": today})
    assert r.status_code == 409 and r.json()["code"] == "period_not_ended"
    assert admin.post("/api/v1/fees/runs", json={"period_start": today, "kind": "supplement",
                                                 "unfinished_ok": True}).json()["code"] == "supplement_needs_main"
    run = admin.post("/api/v1/fees/runs", json={"period_start": today, "unfinished_ok": True}).json()
    admin.post(f"/api/v1/fees/runs/{run['id']}/finalize", json={"collection_date": WHEN})
    admin.post("/api/v1/members", json={"first_name": "Bo", "last_name": "B", "joined_on": today,
                                        "iban": IBAN, "account_holder": "Bo B", "mandate_signed_on": today})
    extra = admin.post("/api/v1/fees/runs", json={"period_start": today, "kind": "supplement",
                                                  "unfinished_ok": True}).json()
    assert extra["kind"] == "supplement" and [i["payer_name"] for i in extra["items"]] == ["Bo B"]


def test_problems_are_marked_per_payer(admin):
    admin.patch("/api/v1/fees/settings", json=CREDITOR)
    admin.post("/api/v1/fees/rates", json={"amount_cents": 6000, "valid_from": "2020-01-01"})
    admin.post("/api/v1/fees/rates", json={"kind": "family", "amount_cents": 9000, "valid_from": "2020-01-01"})

    def m(first, last="Muster", **kw):
        body = {"first_name": first, "last_name": last, "joined_on": "2020-01-01", **kw}
        return admin.post("/api/v1/members", json=body).json()

    swiss = m("Heidi", iban="CH9300762011623852957", account_holder="Heidi Muster", mandate_signed_on=SIGNED)
    greek = m("Γιώργος", "Παπαδόπουλος", iban=IBAN, account_holder="Γιώργος Παπαδόπουλος",
              mandate_signed_on=SIGNED)
    for name in ("Eins", "Zwei"):  # two families without payer stay apart
        a, b = m("A", name), m("B", name)
        admin.post("/api/v1/families", json={"name": name, "member_ids": [a["id"], b["id"]]})
    run = admin.post("/api/v1/fees/runs", json={"period_start": "2026-01-01"}).json()
    problems = sorted(i["problem"] for i in run["items"])
    assert problems == ["", "needs_address", "no_payer", "no_payer"]
    admin.patch(f"/api/v1/members/{swiss['id']}", json={"bic": "UBSWCHZH80A", "city": "Zürich", "country": "CH",
                                                        "street": "Bahnhofstrasse 1", "postcode": "8001"})
    admin.post(f"/api/v1/fees/runs/{run['id']}/recalculate")
    admin.post(f"/api/v1/fees/runs/{run['id']}/finalize", json={"collection_date": WHEN})
    text = admin.get(f"/api/v1/fees/runs/{run['id']}/file").content.decode()
    SCHEMA.validate(text)
    assert "<TwnNm>Zuerich</TwnNm>" in text and "<Ctry>CH</Ctry>" in text and "Giorgos Papadopoylos" in text
    assert greek["id"]


def test_unused_mandate_lapses_after_36_months(admin):
    admin.patch("/api/v1/fees/settings", json=CREDITOR)
    admin.post("/api/v1/fees/rates", json={"amount_cents": 6000, "valid_from": "2020-01-01"})
    admin.post("/api/v1/members", json={"first_name": "Old", "last_name": "Mandate", "joined_on": "2020-01-01",
                                        "iban": IBAN, "account_holder": "Old Mandate",
                                        "mandate_signed_on": "2021-01-01"})
    run = admin.post("/api/v1/fees/runs", json={"period_start": "2026-01-01"}).json()
    assert [i["problem"] for i in run["items"]] == ["mandate_expired"]


def test_mandate_date_and_rates(admin):
    later = (TODAY + timedelta(days=3)).isoformat()
    r = admin.post("/api/v1/members", json={"first_name": "A", "last_name": "B", "joined_on": "2020-01-01",
                                            "iban": IBAN, "account_holder": "A B", "mandate_signed_on": later})
    assert r.json()["code"] == "mandate_date_future"
    admin.post("/api/v1/fees/rates", json={"amount_cents": 6000, "valid_from": "2020-01-01"})
    r = admin.post("/api/v1/fees/rates", json={"amount_cents": 7000, "valid_from": "2020-01-01"})
    assert r.status_code == 409 and r.json()["code"] == "rate_exists"


def test_purpose_template(admin):
    assert admin.patch("/api/v1/fees/settings", json={"remittance": "{0.__class__}"}).json()["code"] == \
        "bad_remittance"
    assert admin.patch("/api/v1/fees/settings", json={"remittance": "Beitrag {period} {member_no}"}).status_code == 200


def test_member_fee_details(admin):
    mum, kid, *_ = setup_club(admin)
    cats = admin.get("/api/v1/fees/categories").json()["items"]
    assert admin.get(f"/api/v1/members/{kid['id']}/fee").json()["category_now"] == cats[0]["id"]
    admin.patch(f"/api/v1/members/{mum['id']}/fee", json={"exempt": True, "category_id": cats[0]["id"]})
    assert admin.get(f"/api/v1/members/{mum['id']}/fee").json()["category_id"] == cats[0]["id"]
    admin.patch(f"/api/v1/members/{mum['id']}/fee", json={"category_id": None})
    assert admin.get(f"/api/v1/members/{mum['id']}/fee").json()["category_id"] is None
    run = admin.post("/api/v1/fees/runs", json={"period_start": "2026-01-01"}).json()
    family = next(i for i in run["items"] if i["payer_name"] == "Eva Muster")
    assert {line["name"] for line in family["lines"]} == {"Ben Muster"}


def test_rotate_key_reencrypts_files(admin, monkeypatch):
    from cryptography.fernet import Fernet

    from app import cli, crypto
    from app.config import settings

    setup_club(admin)
    run = admin.post("/api/v1/fees/runs", json={"period_start": "2026-01-01"}).json()
    admin.post(f"/api/v1/fees/runs/{run['id']}/finalize", json={"collection_date": WHEN})
    new = Fernet.generate_key().decode()
    monkeypatch.setenv("VH_DATA_KEY", f"{new},{','.join(settings().data_keys)}")
    settings.cache_clear()
    assert cli.rotate_key() == 0
    monkeypatch.setenv("VH_DATA_KEY", new)
    settings.cache_clear()
    crypto._fernet.cache_clear()
    assert admin.get(f"/api/v1/fees/runs/{run['id']}/file").status_code == 200


def test_module_off(admin):
    admin.patch("/api/v1/club/modules", json={"fees": False})
    r = admin.get("/api/v1/fees/runs")
    assert r.status_code == 409 and r.json()["code"] == "module_off"
