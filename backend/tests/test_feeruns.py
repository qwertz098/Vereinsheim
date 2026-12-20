import importlib.resources
from datetime import date, timedelta

import xmlschema
from sqlalchemy import select

from app import db
from app.models import AuditLog, StoredFile

IBAN = "DE89 3704 0044 0532 0130 00"
CREDITOR = {"creditor_name": "TSV Beispiel 1890 e.V.", "creditor_iban": "DE02120300000000202051",
            "creditor_id": "DE98ZZZ09999999999"}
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

    mum = m("Eva", iban=IBAN, account_holder="Eva Muster", mandate_signed_on="2020-01-01")
    kid = m("Ben", birth_date="2015-03-01")
    single = m("Jo", iban="DE02120300000000202051", account_holder="Jo Muster", mandate_signed_on="2021-02-02")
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
    r = admin.get("/api/v1/fees/leaving-date", params={"notice_on": "2026-05-20"}).json()
    assert r["left_on"] == "2026-12-31"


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
    when = (date.today() + timedelta(days=5)).isoformat()
    final = admin.post(f"/api/v1/fees/runs/{run['id']}/finalize", json={"collection_date": when}).json()
    assert final["status"] == "final" and final["has_file"]
    r = admin.get(f"/api/v1/fees/runs/{run['id']}/file")
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    SCHEMA.validate(r.content.decode())  # raises if the file does not follow pain.008.001.08
    text = r.content.decode()
    assert "<NbOfTxs>2</NbOfTxs>" in text and "<CtrlSum>150.00</CtrlSum>" in text
    assert "DE89370400440532013000" in text and "M-1" in text
    # the file is encrypted at rest
    with db.session() as s:
        row = s.scalars(select(StoredFile)).one()
        assert s.scalar(select(AuditLog).where(AuditLog.command == "fee_run_file")) is not None
    from app.config import settings

    raw = (settings().data_dir / "files" / row.location).read_bytes()
    assert b"DE89370400440532013000" not in raw
    assert admin.post(f"/api/v1/fees/runs/{run['id']}/recalculate").json()["code"] == "run_final"
    assert admin.delete(f"/api/v1/fees/runs/{run['id']}").status_code == 200
    assert not (settings().data_dir / "files" / row.location).exists()


def test_finalize_needs_creditor_and_future_date(admin):
    admin.post("/api/v1/fees/rates", json={"amount_cents": 6000, "valid_from": "2020-01-01"})
    run = admin.post("/api/v1/fees/runs", json={"period_start": "2026-01-01"}).json()
    soon = (date.today() + timedelta(days=5)).isoformat()
    assert admin.post(f"/api/v1/fees/runs/{run['id']}/finalize",
                      json={"collection_date": soon}).json()["code"] == "creditor_missing"
    assert admin.post(f"/api/v1/fees/runs/{run['id']}/finalize",
                      json={"collection_date": date.today().isoformat()}).json()["code"] == "collection_date_past"


def test_member_fee_details(admin):
    mum, kid, *_ = setup_club(admin)
    assert admin.get(f"/api/v1/members/{kid['id']}/fee").json()["category_now"] is not None
    admin.patch(f"/api/v1/members/{mum['id']}/fee", json={"exempt": True})
    run = admin.post("/api/v1/fees/runs", json={"period_start": "2026-01-01"}).json()
    family = next(i for i in run["items"] if i["payer_name"] == "Eva Muster")
    assert {line["name"] for line in family["lines"]} == {"Ben Muster"}


def test_module_off(admin):
    admin.patch("/api/v1/club/modules", json={"fees": False})
    r = admin.get("/api/v1/fees/runs")
    assert r.status_code == 409 and r.json()["code"] == "module_off"
