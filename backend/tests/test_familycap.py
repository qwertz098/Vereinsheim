"""Family cap (decisions 2026-12-21, Kristian: "Familienbeitrag zur deckelung vorschlagen"): a draft run shows each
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


def _final(admin, run_id):
    final = admin.post(f"/api/v1/fees/runs/{run_id}/finalize", json={"collection_date": WHEN, "due_on": WHEN}).json()
    assert final["status"] == "final", final
    return final


def test_supplement_after_a_capped_run_bills_only_growth(admin):
    """Review 1: cap on, final run, cap off: a supplementary run must not bill the rest of the family fee; it bills
    only what the individual sum grew by (a new member), at most up to the family fee."""
    _dearer_family(admin)
    admin.patch("/api/v1/fees/settings", json={"family_cap": True})
    main = admin.post("/api/v1/fees/runs", json={"period_start": "2026-01-01"}).json()
    assert _eva(main)["amount_cents"] == 9000
    _final(admin, main["id"])
    admin.patch("/api/v1/fees/settings", json={"family_cap": False})
    sup = admin.post("/api/v1/fees/runs", json={"period_start": "2026-01-01", "kind": "supplement"}).json()
    assert all(i["payer_name"] != "Eva Muster" for i in sup["items"])
    family_id = _eva(main)["family_id"]
    admin.post("/api/v1/members", json={"first_name": "Lea", "last_name": "Muster", "joined_on": "2020-01-01",
                                        "family_id": family_id})
    again = admin.post(f"/api/v1/fees/runs/{sup['id']}/recalculate").json()
    assert _eva(again)["amount_cents"] == 3000  # min(120, 60 + 30 + 60) - 90 already collected


def test_capped_debit_is_prenoticed_once(admin):
    """Review 3: the first capped run of a family changes its debit (pre-notification naming "capped"); the next
    period with the same capped amount does not."""
    from app.payments import papers

    _dearer_family(admin)
    admin.patch("/api/v1/fees/settings", json={"family_cap": True})
    draft = admin.post("/api/v1/fees/runs", json={"period_start": "2026-01-01"}).json()
    assert draft["changed_debits"] == 1 and _eva(draft)["lines"][0]["cap_changed"] is True
    final = _final(admin, draft["id"])
    assert final["changed_debits"] == 1
    with db.session() as s:
        item = s.scalars(select(FeeItem).where(FeeItem.run_id == final["id"], FeeItem.payer_name == "Eva Muster")).one()
        _, lines = papers.prenotice(s, item, "en")
    assert any("capped at the members' individual fees" in x for x in lines)
    # a second draft of another period: still capped (the setting holds), same amount, no new pre-notification
    second = admin.post("/api/v1/fees/runs", json={"period_start": "2026-07-01", "unfinished_ok": True}).json()
    assert (second["family_capped"], second["changed_debits"], _eva(second)["amount_cents"]) == (1, 0, 9000)
    assert _eva(second)["lines"][0]["cap_changed"] is False
    # the cap off again: the family fee goes back up against a capped period, so the debit changes once more
    admin.patch("/api/v1/fees/settings", json={"family_cap": False})
    third = admin.post(f"/api/v1/fees/runs/{second['id']}/recalculate").json()
    assert (third["family_over"], third["changed_debits"], _eva(third)["amount_cents"]) == (1, 1, 12000)


def test_family_capped_to_nothing_is_counted_and_settled(admin):
    """Review 4: a family whose members pay nothing alone is capped to nothing: no line, but the run counts it, and a
    supplementary run with the cap off does not bill it."""
    _dearer_family(admin)
    free = admin.post("/api/v1/fees/categories", json={"name": "Frei"}).json()
    admin.post("/api/v1/fees/rates", json={"category_id": free["id"], "amount_cents": 0, "valid_from": "2020-01-01"})
    max_ = admin.post("/api/v1/members", json={"first_name": "Max", "last_name": "Nullmann",
                                               "joined_on": "2020-01-01"}).json()
    admin.patch(f"/api/v1/members/{max_['id']}/fee", json={"category_id": free["id"]})
    admin.post("/api/v1/families", json={"name": "Nullmann", "member_ids": [max_["id"]],
                                         "payer_member_id": max_["id"]})
    admin.patch("/api/v1/fees/settings", json={"family_cap": True})
    run = admin.post("/api/v1/fees/runs", json={"period_start": "2026-01-01"}).json()
    assert (run["family_free"], run["family_capped"], run["family_over"]) == (1, 2, 0)
    assert all(i["payer_name"] != "Max Nullmann" for i in run["items"])
    _final(admin, run["id"])
    admin.patch("/api/v1/fees/settings", json={"family_cap": False})
    sup = admin.post("/api/v1/fees/runs", json={"period_start": "2026-01-01", "kind": "supplement"}).json()
    assert all(i["payer_name"] not in ("Max Nullmann", "Eva Muster") for i in sup["items"])
