"""Family cap (decisions 2026-12-20, Kristian: "Familienbeitrag zur deckelung vorschlagen"): a draft run shows each
family whose family fee is higher than its members' fees alone and proposes the setting `family_cap`; with it on the
family pays the individual sum, and the payment request says so."""

import json

from sqlalchemy import select

from app import db, payrequests
from app.models import FeeItem, FeeRun

from .test_feeruns import WHEN, setup_club


def _dearer_family(admin):
    """setup_club's family (Eva 60 € + Ben as a child 30 € = 90 €) with a family fee of 120 € from 2026."""
    setup_club(admin)
    admin.post("/api/v1/fees/rates", json={"kind": "family", "amount_cents": 12000, "valid_from": "2026-01-01"})


def _eva(run):
    return next(i for i in run["items"] if i["payer_name"] == "Eva Muster")


def test_draft_shows_the_dearer_family_and_the_setting_caps_it(admin):
    _dearer_family(admin)
    assert admin.get("/api/v1/fees/settings").json()["family_cap"] is False
    run = admin.post("/api/v1/fees/runs", json={"period_start": "2026-01-01"}).json()
    assert (run["family_over"], run["family_capped"]) == (1, 0)
    first = _eva(run)["lines"][0]
    assert _eva(run)["amount_cents"] == 12000
    assert (first["family_cents"], first["individual_cents"], first["capped"]) == (12000, 9000, False)
    assert _eva(run)["lines"][1]["individual_cents"] is None  # the hint sits on the family's first line

    # the button: the setting on, then the draft computed again
    assert admin.patch("/api/v1/fees/settings", json={"family_cap": True}).json()["family_cap"] is True
    again = admin.post(f"/api/v1/fees/runs/{run['id']}/recalculate").json()
    assert (again["family_over"], again["family_capped"]) == (0, 1)
    assert _eva(again)["amount_cents"] == 9000 and _eva(again)["lines"][0]["capped"] is True
    assert again["total_cents"] == run["total_cents"] - 3000


def test_cheaper_family_fee_stores_nothing_extra(admin):
    """A family fee at or below the individual sum keeps its lines as before (no hint, a draft stays unchanged)."""
    setup_club(admin)  # 90 € = 60 + 30
    run = admin.post("/api/v1/fees/runs", json={"period_start": "2026-01-01"}).json()
    assert (run["family_over"], run["family_capped"]) == (0, 0)
    with db.session() as s:
        item = s.scalars(select(FeeItem).where(FeeItem.payer_name == "Eva Muster")).one()
        assert all(set(x) & {"family_cents", "individual_cents", "capped"} == set() for x in json.loads(item.lines))


def test_finalize_needs_the_draft_computed_again_after_the_cap(admin):
    _dearer_family(admin)
    run = admin.post("/api/v1/fees/runs", json={"period_start": "2026-01-01"}).json()
    admin.patch("/api/v1/fees/settings", json={"family_cap": True})
    r = admin.post(f"/api/v1/fees/runs/{run['id']}/finalize", json={"collection_date": WHEN})
    assert r.status_code == 409 and r.json()["code"] == "run_changed"


def test_payment_request_says_capped(admin):
    _dearer_family(admin)
    admin.patch("/api/v1/fees/settings", json={"family_cap": True, "direct_debit": False,
                                               "creditor_bic": "BYLADEM1001"})
    run = admin.post("/api/v1/fees/runs", json={"period_start": "2026-01-01"}).json()
    final = admin.post(f"/api/v1/fees/runs/{run['id']}/finalize", json={"due_on": WHEN}).json()
    assert final["status"] == "final", final
    with db.session() as s:
        row = s.get(FeeRun, final["id"])
        item = s.scalars(select(FeeItem).where(FeeItem.run_id == row.id, FeeItem.payer_name == "Eva Muster")).one()
        en = payrequests.positions(item, "en")
        de = payrequests.positions(item, "de")
    assert en == [("Eva Muster, Ben Muster · family fee, 6 months, capped at the members' individual fees", 9000)]
    assert de[0][0].endswith("Familienbeitrag, 6 Monate, gedeckelt auf die Summe der Einzelbeiträge")
