"""SEPA amendment details (amendments.py): every variant in the pain.008 file and against the schema, delivered by a
final run, pending again after a cancelled one, a new mandate is no amendment and alone lifts a return stop."""

from datetime import timedelta

import pytest
from sqlalchemy import select

from app import crypto, db, iban, sepa
from app.dates import today
from app.models import FeeItem, FeeRun, Member

from .test_feeruns import SCHEMA, WHEN
from .test_payments import API, by_payer, club_with_run, final_run

EVA_IBAN = "DE89370400440532013000"
JO_IBAN = "DE02120300000000202051"
NEXT = "2026-07-01"
NS = f"{{{sepa.NS}}}"


def make_iban(country: str, bban: str) -> str:
    digits = "".join(str(int(c, 36)) for c in bban + country + "00")
    return f"{country}{98 - int(digits) % 97:02d}{bban}"


SAME_BANK = make_iban("DE", "370400440532013001")  # Eva's bank (37040044), another account
OTHER_BANK = make_iban("DE", "500105175407324931")  # another bank


def patch(admin, member_id, **body):
    r = admin.patch(f"{API}/members/{member_id}", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def next_run(admin, final=True):
    run = admin.post(f"{API}/fees/runs", json={"period_start": NEXT, "unfinished_ok": True}).json()
    if not final:
        return run
    r = admin.post(f"{API}/fees/runs/{run['id']}/finalize", json={"collection_date": WHEN})
    assert r.status_code == 200, r.text
    return r.json()


def file_of(admin, run):
    r = admin.get(f"{API}/fees/runs/{run['id']}/file")
    assert r.status_code == 200
    text = r.content.decode()
    SCHEMA.validate(text)  # every variant follows pain.008.001.08
    return text


def tx_of(text, name):
    from xml.etree import ElementTree as ET

    root = ET.fromstring(text)  # noqa: S314 - our own file
    for tx in root.iter(f"{NS}DrctDbtTxInf"):
        if tx.find(f"{NS}Dbtr/{NS}Nm").text == name:
            return tx
    raise AssertionError(name)


def details(tx):
    info = tx.find(f"{NS}DrctDbtTx/{NS}MndtRltdInf")
    ind = info.find(f"{NS}AmdmntInd")
    return (ind.text if ind is not None else None), info.find(f"{NS}AmdmntInfDtls")


def item(run, name):
    return next(i for i in run["items"] if i["payer_name"] == name)


def test_iban_within_the_same_bank_carries_the_original_iban(admin):
    run, mum, *_ = club_with_run(admin)
    assert iban.same_bank(EVA_IBAN, SAME_BANK) and not iban.same_bank(EVA_IBAN, OTHER_BANK)
    eva = patch(admin, mum["id"], iban=SAME_BANK)
    assert eva["mandate_amendment"] == ["iban"]
    draft = next_run(admin, final=False)
    assert item(draft, "Eva Muster")["amendment"] == ["iban"] and draft["amended"] == 1
    assert item(draft, "Jo Muster")["amendment"] == []
    final = admin.post(f"{API}/fees/runs/{draft['id']}/finalize", json={"collection_date": WHEN}).json()
    assert item(final, "Eva Muster")["amendment"] == ["iban"] and final["amended"] == 1
    text = file_of(admin, final)
    ind, d = details(tx_of(text, "Eva Muster"))
    assert ind == "true" and d.find(f"{NS}OrgnlDbtrAcct/{NS}Id/{NS}IBAN").text == EVA_IBAN
    assert d.find(f"{NS}OrgnlMndtId") is None and d.find(f"{NS}OrgnlDbtrAgt") is None
    assert details(tx_of(text, "Jo Muster")) == (None, None)
    assert "<SeqTp>RCUR</SeqTp>" in text and "FRST" not in text
    # delivered: the member shows nothing pending
    assert admin.get(f"{API}/members/{mum['id']}").json()["mandate_amendment"] == []


def test_iban_at_another_bank_is_smnda(admin):
    run, mum, *_ = club_with_run(admin)
    patch(admin, mum["id"], iban=OTHER_BANK, mandate_change="amend")
    text = file_of(admin, next_run(admin))
    _, d = details(tx_of(text, "Eva Muster"))
    assert d.find(f"{NS}OrgnlDbtrAcct/{NS}Id/{NS}Othr/{NS}Id").text == "SMNDA"
    assert d.find(f"{NS}OrgnlDbtrAcct/{NS}Id/{NS}IBAN") is None and EVA_IBAN not in text


def test_same_bank_only_where_the_iban_shows_it():
    assert iban.same_bank(EVA_IBAN, SAME_BANK) and not iban.same_bank(EVA_IBAN, OTHER_BANK)
    assert not iban.same_bank("FI2112345600000785", "FI2112345600000786")  # layout not known: SMNDA
    assert not iban.same_bank(EVA_IBAN, "AT611904300234573201")  # another country


def test_mandate_reference_change(admin):
    run, mum, *_ = club_with_run(admin)
    old = mum["mandate_ref"]
    assert patch(admin, mum["id"], mandate_ref="NEU-EVA")["mandate_amendment"] == ["mandate_ref"]
    text = file_of(admin, next_run(admin))
    tx = tx_of(text, "Eva Muster")
    _, d = details(tx)
    assert tx.find(f"{NS}DrctDbtTx/{NS}MndtRltdInf/{NS}MndtId").text == "NEU-EVA"
    assert d.find(f"{NS}OrgnlMndtId").text == old and d.find(f"{NS}OrgnlDbtrAcct") is None


def test_creditor_id_change_for_every_mandate(admin):
    club_with_run(admin)
    r = admin.patch(f"{API}/fees/settings", json={"creditor_id": "DE79ZZZ01234567890"})
    assert r.status_code == 200, r.text
    final = next_run(admin)
    assert final["amended"] == 2
    text = file_of(admin, final)
    for name in ("Eva Muster", "Jo Muster"):
        _, d = details(tx_of(text, name))
        assert d.find(f"{NS}OrgnlCdtrSchmeId/{NS}Id/{NS}PrvtId/{NS}Othr/{NS}Id").text == "DE98ZZZ09999999999"
        assert d.find(f"{NS}OrgnlCdtrSchmeId/{NS}Nm") is None
    assert "<Id>DE79ZZZ01234567890</Id>" in text


def test_creditor_name_change_and_back(admin):
    club_with_run(admin)
    admin.patch(f"{API}/fees/settings", json={"creditor_name": "TSV Beispiel"})
    assert item(next_run(admin, final=False), "Jo Muster")["amendment"] == ["creditor_name"]
    admin.patch(f"{API}/fees/settings", json={"creditor_name": "TSV Beispiel 1890 e.V."})  # changed back
    run = admin.get(f"{API}/fees/runs").json()["items"][0]
    assert run["amended"] == 0
    admin.patch(f"{API}/fees/settings", json={"creditor_name": "TSV Beispiel"})
    text = file_of(admin, admin.post(f"{API}/fees/runs/{run['id']}/finalize", json={"collection_date": WHEN}).json())
    _, d = details(tx_of(text, "Jo Muster"))
    assert d.find(f"{NS}OrgnlCdtrSchmeId/{NS}Nm").text == "TSV Beispiel 1890 e.V."


def test_combined_changes_in_one_debit(admin):
    run, mum, *_ = club_with_run(admin)
    old = mum["mandate_ref"]
    patch(admin, mum["id"], iban=OTHER_BANK, mandate_ref="NEU-EVA")
    patch(admin, mum["id"], iban=make_iban("DE", "500105175407324932"))  # a second change: the original stays
    admin.patch(f"{API}/fees/settings", json={"creditor_id": "DE79ZZZ01234567890", "creditor_name": "TSV Neu"})
    final = next_run(admin)
    assert item(final, "Eva Muster")["amendment"] == ["mandate_ref", "account", "creditor_id", "creditor_name"]
    _, d = details(tx_of(file_of(admin, final), "Eva Muster"))
    assert [c.tag.removeprefix(NS) for c in d] == ["OrgnlMndtId", "OrgnlCdtrSchmeId", "OrgnlDbtrAcct"]
    assert d.find(f"{NS}OrgnlMndtId").text == old
    assert d.find(f"{NS}OrgnlCdtrSchmeId/{NS}Nm").text == "TSV Beispiel 1890 e.V."


def test_a_change_back_needs_no_details(admin):
    run, mum, *_ = club_with_run(admin)
    patch(admin, mum["id"], iban=OTHER_BANK)
    assert patch(admin, mum["id"], iban=EVA_IBAN)["mandate_amendment"] == []
    assert patch(admin, mum["id"], iban=EVA_IBAN)["mandate_amendment"] == []  # the same IBAN again: no change


def test_no_details_before_the_bank_saw_the_mandate(admin):
    from .test_feeruns import setup_club

    mum, *_ = setup_club(admin)
    assert patch(admin, mum["id"], iban=OTHER_BANK, mandate_ref="X-1")["mandate_amendment"] == []
    admin.patch(f"{API}/fees/settings", json={"creditor_name": "TSV Neu"})
    final = final_run(admin)
    assert final["amended"] == 0 and "AmdmntInd" not in file_of(admin, final)


def test_cleared_after_a_final_run_and_pending_after_a_cancelled_one(admin):
    run, mum, *_ = club_with_run(admin)
    patch(admin, mum["id"], mandate_ref="NEU-EVA")
    first = next_run(admin)
    assert item(first, "Eva Muster")["amendment"] == ["mandate_ref"]
    admin.post(f"{API}/fees/runs/{first['id']}/cancel", json={"reason": "Bank refused"})
    assert admin.get(f"{API}/members/{mum['id']}").json()["mandate_amendment"] == ["mandate_ref"]
    again = next_run(admin)
    assert item(again, "Eva Muster")["amendment"] == ["mandate_ref"]
    # a later run: nothing pending, and the kept original is gone
    third = admin.post(f"{API}/fees/runs", json={"period_start": "2027-01-01", "unfinished_ok": True}).json()
    third = admin.post(f"{API}/fees/runs/{third['id']}/finalize", json={"collection_date": WHEN}).json()
    assert third["amended"] == 0 and "AmdmntInd" not in file_of(admin, third)
    with db.session() as s:
        m = s.get(Member, mum["id"])
        assert m.prev_mandate_ref is None and m.prev_iban_enc == "" and m.amend_run_id is None
        assert s.scalar(select(FeeItem.amendment).where(FeeItem.run_id == again["id"],
                                                        FeeItem.payer_member_id == mum["id"])) == "mandate_ref"


def test_a_change_after_delivery_starts_from_what_the_bank_knows(admin):
    run, mum, *_ = club_with_run(admin)
    patch(admin, mum["id"], mandate_ref="NEU-EVA")
    next_run(admin)
    patch(admin, mum["id"], mandate_ref="NEU-EVA-2")
    third = admin.post(f"{API}/fees/runs", json={"period_start": "2027-01-01", "unfinished_ok": True}).json()
    third = admin.post(f"{API}/fees/runs/{third['id']}/finalize", json={"collection_date": WHEN}).json()
    _, d = details(tx_of(file_of(admin, third), "Eva Muster"))
    assert d.find(f"{NS}OrgnlMndtId").text == "NEU-EVA"


def test_a_new_mandate_is_no_amendment(admin):
    run, mum, *_ = club_with_run(admin)
    old = mum["mandate_ref"]
    day = today().isoformat()
    r = admin.patch(f"{API}/members/{mum['id']}", json={"iban": OTHER_BANK, "mandate_change": "new"})
    assert r.json()["code"] == "new_mandate_signed"
    r = admin.patch(f"{API}/members/{mum['id']}", json={"iban": OTHER_BANK, "mandate_change": "new",
                                                         "mandate_ref": "NEU-EVA", "mandate_signed_on": "2020-01-01"})
    assert r.json()["code"] == "new_mandate_signed"  # not signed before the old mandate
    r = admin.patch(f"{API}/members/{mum['id']}", json={"iban": OTHER_BANK, "mandate_change": "new",
                                                         "mandate_signed_on": day})
    assert r.json()["code"] == "new_mandate_ref"  # a new mandate needs a new reference
    r = admin.patch(f"{API}/members/{mum['id']}", json={"mandate_ref": old.lower(), "mandate_change": "new",
                                                         "mandate_signed_on": day})
    assert r.json()["code"] == "new_mandate_ref"
    eva = patch(admin, mum["id"], iban=OTHER_BANK, mandate_ref="NEU-EVA", mandate_signed_on=day,
                mandate_change="new")
    assert eva["mandate_amendment"] == []
    final = next_run(admin)
    assert final["amended"] == 0 and "AmdmntInd" not in file_of(admin, final)
    with db.session() as s:
        assert s.get(Member, mum["id"]).mandate_aliases == "[]"


def test_a_new_mandate_drops_a_pending_creditor_change(admin):
    """It was signed with the club's new data; the other mandates still tell the change."""
    run, mum, *_ = club_with_run(admin)
    admin.patch(f"{API}/fees/settings", json={"creditor_id": "DE79ZZZ01234567890"})
    eva = patch(admin, mum["id"], mandate_ref="NEU-EVA", mandate_signed_on=today().isoformat(), mandate_change="new")
    assert eva["mandate_amendment"] == []
    with db.session() as s:
        assert s.get(Member, mum["id"]).prev_creditor_id is None
    draft = next_run(admin, final=False)
    assert item(draft, "Eva Muster")["amendment"] == [] and item(draft, "Jo Muster")["amendment"] == ["creditor_id"]


def test_only_a_new_mandate_lifts_a_return_stop(admin):
    run, mum, kid, single, ida = club_with_run(admin)
    jo = by_payer(admin)["Jo Muster"]
    admin.post(f"{API}/payments/claims/{jo['item_id']}/return", json={"reason": "MD06"})
    day = today().isoformat()
    # an amendment (other reference, other signature day) is the same mandate: still stopped
    patch(admin, single["id"], mandate_ref="JO-2", mandate_signed_on=day, mandate_change="amend")
    draft = next_run(admin, final=False)
    assert item(draft, "Jo Muster")["problem"] == "return_stop"
    admin.delete(f"{API}/fees/runs/{draft['id']}")
    patch(admin, single["id"], mandate_ref="JO-3", mandate_signed_on=day, iban=OTHER_BANK, mandate_change="new")
    draft = next_run(admin, final=False)
    assert item(draft, "Jo Muster")["problem"] == ""


def test_the_treasurer_may_choose(admin):
    from .test_roles import _account

    run, mum, *_ = club_with_run(admin)
    _, treasurer = _account(admin, "kasse", ["treasurer"])
    r = treasurer.patch(f"{API}/members/{mum['id']}", json={"iban": SAME_BANK, "mandate_change": "amend"})
    assert r.status_code == 200, r.text


def test_forget_anonymises_the_original_in_the_file(admin):
    from app.feeforget import _anonymise_file

    run, mum, *_ = club_with_run(admin)
    patch(admin, mum["id"], iban=SAME_BANK, mandate_ref="NEU-EVA")
    final = next_run(admin)
    with db.session(write=True) as s:
        r = s.get(FeeRun, final["id"])
        _anonymise_file(s, r, {item(final, "Eva Muster")["end_to_end_id"]})
    text = file_of(admin, final)
    assert EVA_IBAN not in text and mum["mandate_ref"] not in text.replace(f"<MndtId>{mum['mandate_ref']}", "")


def test_archived_member_keeps_its_pending_details(admin):
    run, mum, *_ = club_with_run(admin)
    patch(admin, mum["id"], mandate_ref="NEU-EVA")
    with db.session(write=True) as s:
        s.get(Member, mum["id"]).archived_on = "2026-12-01"
    assert admin.get(f"{API}/members/{mum['id']}").json()["mandate_amendment"] == ["mandate_ref"]
    r = admin.patch(f"{API}/members/{mum['id']}", json={"mandate_ref": "X", "mandate_change": "new"})
    assert r.json()["code"] == "member_archived"


@pytest.mark.parametrize("variant", ["iban", "account", "mandate_ref", "creditor_id", "creditor_name", "all"])
def test_pure_file_variants_follow_the_schema(variant):
    from datetime import date

    a = {"iban": sepa.Amendment(debtor_iban=EVA_IBAN), "account": sepa.Amendment(smnda=True),
         "mandate_ref": sepa.Amendment(mandate_id="OLD-1"), "creditor_id": sepa.Amendment(creditor_id="DE98ZZZ0999"),
         "creditor_name": sepa.Amendment(creditor_name="Alter Name"),
         "all": sepa.Amendment("OLD-1", "DE98ZZZ09999999999", "Alter Name", "", True)}[variant]
    debit = sepa.Debit("E2E-1", 1000, "M-1", date(2026, 1, 1), "Eva", JO_IBAN, "", "Beitrag", amendment=a)
    xml = sepa.pain008("MSG-1", sepa.Creditor("TSV", EVA_IBAN, "", "DE98ZZZ09999999999"), date(2026, 3, 2), [debit])
    SCHEMA.validate(xml.decode())
    assert b"<AmdmntInd>true</AmdmntInd>" in xml


def test_rotate_key_reencrypts_the_kept_iban(admin, monkeypatch):
    """The IBAN kept for the details is encrypted like the IBAN: changing the key must re-encrypt it too."""
    from cryptography.fernet import Fernet

    from app import cli
    from app.config import settings

    run, mum, *_ = club_with_run(admin)
    patch(admin, mum["id"], iban=SAME_BANK)
    new = Fernet.generate_key().decode()
    monkeypatch.setenv("VH_DATA_KEY", f"{new},{','.join(settings().data_keys)}")
    settings.cache_clear()
    cli.rotate_key()
    monkeypatch.setenv("VH_DATA_KEY", new)
    settings.cache_clear()
    crypto._fernet.cache_clear()
    assert admin.get(f"{API}/members/{mum['id']}").json()["mandate_amendment"] == ["iban"]
    _, d = details(tx_of(file_of(admin, next_run(admin)), "Eva Muster"))
    assert d.find(f"{NS}OrgnlDbtrAcct/{NS}Id/{NS}IBAN").text == EVA_IBAN


def test_no_details_when_the_only_run_is_cancelled_after_the_change(admin):
    """Changed first, cancelled then: the bank never saw the mandate, neither the next debit nor a later one says so."""
    run, mum, *_ = club_with_run(admin)
    patch(admin, mum["id"], iban=OTHER_BANK, mandate_ref="NEU-EVA")
    admin.patch(f"{API}/fees/settings", json={"creditor_name": "TSV Neu"})
    admin.post(f"{API}/fees/runs/{run['id']}/cancel", json={"reason": "Bank refused"})
    assert admin.get(f"{API}/members/{mum['id']}").json()["mandate_amendment"] == []
    first = next_run(admin)
    assert first["amended"] == 0 and "AmdmntInd" not in file_of(admin, first)
    third = admin.post(f"{API}/fees/runs", json={"period_start": "2027-01-01", "unfinished_ok": True}).json()
    assert third["amended"] == 0


def test_changed_again_before_the_delivering_run_is_cancelled(admin):
    """The bank never saw the cancelled run: the details start from what it knew before, not from that run."""
    run, mum, *_ = club_with_run(admin)
    patch(admin, mum["id"], iban=OTHER_BANK, mandate_ref="NEU-EVA")
    admin.patch(f"{API}/fees/settings", json={"creditor_name": "TSV Neu"})
    first = next_run(admin)
    patch(admin, mum["id"], iban=SAME_BANK, mandate_ref="NEU-EVA-2")
    admin.patch(f"{API}/fees/settings", json={"creditor_name": "TSV Neuer"})
    assert admin.get(f"{API}/members/{mum['id']}").json()["mandate_amendment"] == [
        "mandate_ref", "account", "creditor_name"]
    admin.post(f"{API}/fees/runs/{first['id']}/cancel", json={"reason": "Bank refused"})
    text = file_of(admin, next_run(admin))
    _, d = details(tx_of(text, "Eva Muster"))
    assert d.find(f"{NS}OrgnlMndtId").text == mum["mandate_ref"]
    assert d.find(f"{NS}OrgnlDbtrAcct/{NS}Id/{NS}IBAN").text == EVA_IBAN  # the same bank as before the cancelled run
    for name in ("Eva Muster", "Jo Muster"):
        _, d = details(tx_of(text, name))
        assert d.find(f"{NS}OrgnlCdtrSchmeId/{NS}Nm").text == "TSV Beispiel 1890 e.V."


def test_rotate_key_reencrypts_the_state_before_a_run(admin, monkeypatch):
    from cryptography.fernet import Fernet

    from app import cli
    from app.config import settings

    run, mum, *_ = club_with_run(admin)
    patch(admin, mum["id"], iban=SAME_BANK)
    first = next_run(admin)
    patch(admin, mum["id"], iban=OTHER_BANK)
    new = Fernet.generate_key().decode()
    monkeypatch.setenv("VH_DATA_KEY", f"{new},{','.join(settings().data_keys)}")
    settings.cache_clear()
    cli.rotate_key()
    monkeypatch.setenv("VH_DATA_KEY", new)
    settings.cache_clear()
    crypto._fernet.cache_clear()
    r = admin.post(f"{API}/fees/runs/{first['id']}/cancel", json={"reason": "Bank refused"})
    assert r.status_code == 200, r.text
    with db.session() as s:
        assert crypto.decrypt(s.get(Member, mum["id"]).prev_iban_enc) == EVA_IBAN


@pytest.mark.parametrize("again", ["another", "explicit", "default", "amend"])
def test_a_mandate_entered_after_the_old_one_was_removed(admin, again):
    """Removed with the IBAN, later signed anew: another reference is a new mandate (no details, stop lifted), the old
    reference is the old mandate (still stopped)."""
    run, mum, kid, single, ida = club_with_run(admin)
    jo = by_payer(admin)["Jo Muster"]
    admin.post(f"{API}/payments/claims/{jo['item_id']}/return", json={"reason": "MD06"})
    old, day = single["mandate_ref"], today().isoformat()
    patch(admin, single["id"], iban=None, mandate_ref=None, mandate_signed_on=None)
    body = {"iban": OTHER_BANK, "mandate_signed_on": day}
    if again == "explicit":  # said to be new, but with the old reference
        r = admin.patch(f"{API}/members/{single['id']}", json={**body, "mandate_ref": old, "mandate_change": "new"})
        assert r.json()["code"] == "new_mandate_ref"
        body |= {"mandate_ref": "JO-2", "mandate_change": "new"}
    elif again != "default":
        body |= {"mandate_ref": "JO-2"} | ({"mandate_change": "amend"} if again == "amend" else {})
    m = patch(admin, single["id"], **body)
    new = again in ("another", "explicit")
    assert (m["mandate_ref"] == old) == (again == "default")
    kinds = {"default": ["account"], "amend": ["mandate_ref", "account"]}.get(again, [])
    assert m["mandate_amendment"] == kinds
    draft = next_run(admin, final=False)
    assert item(draft, "Jo Muster")["problem"] == ("" if new else "return_stop")


def test_a_removed_reference_with_the_iban_kept_is_an_amendment(admin):
    """The default reference takes its place at once: still the same mandate, never a new one by accident."""
    run, mum, *_ = club_with_run(admin)
    patch(admin, mum["id"], mandate_ref="EVA-X")
    next_run(admin)
    m = patch(admin, mum["id"], mandate_ref=None)
    assert m["mandate_ref"] == mum["mandate_ref"] and m["mandate_amendment"] == ["mandate_ref"]


def test_creditor_change_reaches_a_mandate_without_an_iban_at_the_moment(admin):
    run, mum, *_ = club_with_run(admin)
    patch(admin, mum["id"], iban=None)
    admin.patch(f"{API}/fees/settings", json={"creditor_id": "DE79ZZZ01234567890"})
    assert patch(admin, mum["id"], iban=EVA_IBAN)["mandate_amendment"] == ["creditor_id"]


# --- review 2026-12-21 (docs/testing.md) ------------------------------------------------------------------------------

def cancel(admin, run):
    r = admin.post(f"{API}/fees/runs/{run['id']}/cancel", json={"reason": "Bank refused"})
    assert r.status_code == 200, r.text


def later_run(admin, start):
    run = admin.post(f"{API}/fees/runs", json={"period_start": start, "unfinished_ok": True}).json()
    r = admin.post(f"{API}/fees/runs/{run['id']}/finalize", json={"collection_date": WHEN})
    assert r.status_code == 200, r.text
    return r.json()


def pending_of(admin, member_id):
    return admin.get(f"{API}/members/{member_id}").json()["mandate_amendment"]


@pytest.mark.parametrize("signed", ["not given", "before the return", "today"])
def test_1_a_return_stop_needs_a_new_signature(admin, signed):
    """The reference removed and another entered is a new mandate only with a signature day on or after the return."""
    from .test_feeruns import setup_club

    mum, kid, single, *_ = setup_club(admin)
    patch(admin, single["id"], mandate_ref="TOM-X")
    final_run(admin)
    jo = by_payer(admin)["Jo Muster"]
    admin.post(f"{API}/payments/claims/{jo['item_id']}/return", json={"reason": "MD06"})
    patch(admin, single["id"], iban=None, mandate_ref=None)  # the signature day stays
    day = {"before the return": today() - timedelta(days=1), "today": today()}.get(signed)
    patch(admin, single["id"], iban=JO_IBAN, mandate_ref="TOM-Y",
          **({"mandate_signed_on": day.isoformat()} if day else {}))
    problem = item(next_run(admin, final=False), "Jo Muster")["problem"]
    assert problem == ("" if signed == "today" else "return_stop")


def test_1_the_signature_day_of_a_removed_mandate_counts(admin):
    run, mum, *_ = club_with_run(admin)
    day = today().isoformat()
    patch(admin, mum["id"], mandate_signed_on=day)
    patch(admin, mum["id"], iban=None, mandate_ref=None, mandate_signed_on=None)
    body = {"iban": EVA_IBAN, "mandate_ref": "NEU-EVA", "mandate_signed_on": mum["mandate_signed_on"]}
    r = admin.patch(f"{API}/members/{mum['id']}", json=body | {"mandate_change": "new"})
    assert r.json()["code"] == "new_mandate_signed"
    assert "mandate_ref" in patch(admin, mum["id"], **body)["mandate_amendment"]  # signed earlier: the old mandate


def test_final_a2_a_corrected_signature_day_leaves_nothing_behind(admin):
    """The day mistyped, emptied and entered again: the wrong day no longer counts against a later new mandate."""
    run, mum, *_ = club_with_run(admin)
    wrong, right, new = ((today() - timedelta(days=n)).isoformat() for n in (10, 400, 100))
    for day in (wrong, None, right):
        patch(admin, mum["id"], mandate_signed_on=day)
    patch(admin, mum["id"], mandate_ref="NEU-EVA", mandate_signed_on=new, mandate_change="new")
    # the same through a removed mandate that is entered again with its right day
    patch(admin, mum["id"], mandate_signed_on=wrong)
    patch(admin, mum["id"], mandate_ref=None, iban=None, mandate_signed_on=None)
    patch(admin, mum["id"], mandate_ref="NEU-EVA", iban=EVA_IBAN, mandate_signed_on=right)
    patch(admin, mum["id"], mandate_ref="NEU-EVA-2", mandate_signed_on=new, mandate_change="new")


def test_final_a5_the_imports_preview_knows_references_used_before(admin):
    from .test_member_import import b64, preview

    run, mum, kid, single, ida = club_with_run(admin)
    old = mum["mandate_ref"]
    patch(admin, mum["id"], mandate_ref="EVA-2")  # an earlier reference of the mandate

    def problems(ref: str, name: str = "Neu"):
        text = f"Vorname;Nachname;Eintritt;IBAN;Mandatsreferenz;Mandatsdatum\nNora;{name};01.01.2026;{JO_IBAN};{ref};" \
               "01.01.2026\n"
        row = preview(admin, {"file": b64(text.encode())})["rows"][0]
        return row["texts"] if row["status"] == "problem" else []

    assert any(old.lower() in x for x in problems(old.lower())) and problems("NORA-1") == []
    patch(admin, mum["id"], mandate_ref="EVA-3", mandate_signed_on=today().isoformat(), mandate_change="new")
    assert problems(old)  # only a final run's debit still holds it


def test_2_account_details_instead_of_the_iban_keep_the_change(admin):
    run, mum, *_ = club_with_run(admin)
    patch(admin, mum["id"], account_details="Konto 12345678 bei der Beispielbank")
    assert patch(admin, mum["id"], iban=OTHER_BANK)["mandate_amendment"] == ["account"]
    _, d = details(tx_of(file_of(admin, next_run(admin)), "Eva Muster"))
    assert d.find(f"{NS}OrgnlDbtrAcct/{NS}Id/{NS}Othr/{NS}Id").text == "SMNDA"


def test_2_clearing_empty_account_details_is_no_change(admin):
    run, mum, *_ = club_with_run(admin)
    assert patch(admin, mum["id"], account_details=None)["mandate_amendment"] == []


def test_3_the_reference_of_a_replaced_mandate_is_refused(admin):
    run, mum, *_ = club_with_run(admin)
    old, day = mum["mandate_ref"], today().isoformat()
    patch(admin, mum["id"], mandate_ref="NEU-1", mandate_signed_on=day, mandate_change="new")
    r = admin.patch(f"{API}/members/{mum['id']}", json={"mandate_ref": old.lower(), "mandate_change": "amend"})
    assert r.status_code == 400 and r.json()["code"] == "mandate_ref_replaced"
    # nor is it given by default
    m = patch(admin, mum["id"], mandate_ref=None)
    assert m["mandate_ref"] == f"M-ID{mum['id']}"


def test_4_an_earlier_reference_is_not_given_to_someone_else(admin):
    run, mum, kid, single, ida = club_with_run(admin)
    old = mum["mandate_ref"]
    patch(admin, mum["id"], mandate_ref="EVA-2")
    r = admin.patch(f"{API}/members/{single['id']}", json={"mandate_ref": old.lower()})
    assert r.status_code == 409 and r.json()["code"] == "mandate_ref_taken"
    # a new mandate forgets the earlier references, the final run still holds them
    patch(admin, mum["id"], mandate_ref="EVA-3", mandate_signed_on=today().isoformat(), mandate_change="new")
    r = admin.patch(f"{API}/members/{single['id']}", json={"mandate_ref": old})
    assert r.status_code == 409 and r.json()["code"] == "mandate_ref_taken"
    # a reference no final run debited, kept only as an earlier one of a mandate
    patch(admin, ida["id"], iban=JO_IBAN, account_holder="Ida", mandate_ref="IDA-1")
    patch(admin, ida["id"], mandate_ref="IDA-2")
    r = admin.patch(f"{API}/members/{single['id']}", json={"mandate_ref": "IDA-1"})
    assert r.status_code == 409 and r.json()["code"] == "mandate_ref_taken"


@pytest.mark.parametrize("empty,change,kind", [
    ({"creditor_name": ""}, {"creditor_id": "DE79ZZZ01234567890"}, "creditor_id"),
    ({"creditor_id": ""}, {"creditor_name": "TSV Neu"}, "creditor_name")])
def test_5_a_creditor_change_while_the_other_value_is_empty(admin, empty, change, kind):
    club_with_run(admin)
    before = admin.get(f"{API}/fees/settings").json()
    for body in (empty, change, {k: before[k] for k in empty}):
        assert admin.patch(f"{API}/fees/settings", json=body).status_code == 200
    draft = next_run(admin, final=False)
    assert [item(draft, n)["amendment"] for n in ("Eva Muster", "Jo Muster")] == [[kind], [kind]]


def test_6_a_creditor_change_reaches_a_mandate_removed_at_the_moment(admin):
    run, mum, *_ = club_with_run(admin)
    patch(admin, mum["id"], iban=None, mandate_ref=None)
    admin.patch(f"{API}/fees/settings", json={"creditor_id": "DE79ZZZ01234567890"})
    m = patch(admin, mum["id"], iban=OTHER_BANK)
    assert m["mandate_ref"] == mum["mandate_ref"] and m["mandate_amendment"] == ["account", "creditor_id"]


def test_7_the_business_code_is_no_change_of_the_creditor(admin):
    club_with_run(admin)
    admin.patch(f"{API}/fees/settings", json={"creditor_id": "DE98ABC09999999999"})
    draft = next_run(admin, final=False)
    assert draft["amended"] == 0
    admin.patch(f"{API}/fees/settings", json={"creditor_id": "DE79ABC01234567890"})
    assert admin.get(f"{API}/fees/runs/{draft['id']}").json()["amended"] == 2


@pytest.mark.parametrize("order", ["only the carrier", "newest first", "oldest first"])
def test_8_cancelled_after_a_later_run_without_details(admin, order):
    """Run A told the bank, run B went out without details; A is cancelled (with or without B): the next debit tells
    the change again."""
    run, mum, *_ = club_with_run(admin)
    patch(admin, mum["id"], mandate_ref="NEU-EVA", iban=SAME_BANK)
    a, b = next_run(admin), later_run(admin, "2027-01-01")
    assert (a["amended"], b["amended"]) == (1, 0) and pending_of(admin, mum["id"]) == []
    for r in {"only the carrier": [a], "newest first": [b, a], "oldest first": [a, b]}[order]:
        cancel(admin, r)
    assert pending_of(admin, mum["id"]) == ["mandate_ref", "iban"]
    _, d = details(tx_of(file_of(admin, later_run(admin, "2027-07-01")), "Eva Muster"))
    assert d.find(f"{NS}OrgnlMndtId").text == mum["mandate_ref"]
    assert d.find(f"{NS}OrgnlDbtrAcct/{NS}Id/{NS}IBAN").text == EVA_IBAN


@pytest.mark.parametrize("newest_first", [True, False])
def test_8_two_runs_with_details_cancelled(admin, newest_first):
    """Each told a change of its own: with both cancelled the bank still knows the first state."""
    run, mum, *_ = club_with_run(admin)
    patch(admin, mum["id"], mandate_ref="NEU-1")
    a = next_run(admin)
    patch(admin, mum["id"], mandate_ref="NEU-2")
    b = later_run(admin, "2027-01-01")
    for r in (b, a) if newest_first else (a, b):
        cancel(admin, r)
    _, d = details(tx_of(file_of(admin, later_run(admin, "2027-07-01")), "Eva Muster"))
    assert d.find(f"{NS}OrgnlMndtId").text == mum["mandate_ref"]


def test_8_the_kept_state_goes_with_the_second_debit_without_details(admin):
    run, mum, *_ = club_with_run(admin)
    patch(admin, mum["id"], iban=SAME_BANK)
    next_run(admin)
    kept = []
    for start in ("2027-01-01", "2027-07-01"):
        later_run(admin, start)
        with db.session() as s:
            kept.append(s.get(Member, mum["id"]).amend_before_enc != "")
    assert kept == [True, False]


def test_9_an_earlier_iban_goes_with_the_mandate(admin):
    run, mum, *_ = club_with_run(admin)
    patch(admin, mum["id"], iban=SAME_BANK)
    next_run(admin)
    patch(admin, mum["id"], iban=OTHER_BANK)  # the state before the run is kept too
    patch(admin, mum["id"], iban=None, mandate_ref=None, mandate_signed_on=None)
    with db.session() as s:
        m = s.get(Member, mum["id"])
        assert m.prev_iban_enc == "" and EVA_IBAN not in crypto.decrypt(m.amend_before_enc)
        assert m.prev_mandate_ref == mum["mandate_ref"] and m.mandate_aliases != "[]"  # a return stop still counts


@pytest.mark.parametrize("change", ["iban", "mandate_ref"])
def test_9_archiving_drops_an_earlier_iban(admin, change):
    from app import archive

    run, mum, kid, single, ida = club_with_run(admin)
    patch(admin, single["id"], **({"iban": SAME_BANK} if change == "iban" else {"mandate_ref": "JO-2"}))
    with db.session(write=True) as s:
        m = s.get(Member, single["id"])
        m.left_on = "2026-06-30"
        archive.archive_member(s, m)
        assert (m.prev_iban_enc == "") == (change == "iban")
        archive.unarchive_member(m)
    # back again: another account whose bank is no longer known; the same account is not told as changed
    assert pending_of(admin, single["id"]) == (["account"] if change == "iban" else ["mandate_ref"])
