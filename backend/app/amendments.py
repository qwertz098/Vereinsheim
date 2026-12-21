"""SEPA amendment details: a change to a mandate that stays the same mandate (SEPA Core Direct Debit rulebook,
DK annex 3, pain.008 `AmdmntInd`/`AmdmntInfDtls`; decisions 2026-12-21).

The bank knows a mandate by what the last debit said: reference, the debtor's IBAN, the club's creditor identifier
and name. When one of these changes, the next debit on the mandate carries the values the bank knew:

- another reference: OrgnlMndtId;
- another IBAN at the same bank (as far as the IBAN shows, `iban.same_bank`): OrgnlDbtrAcct with the original IBAN;
  at another bank, or when the bank cannot be told: OrgnlDbtrAcct "SMNDA" (since the rulebook of November 2016;
  the original debtor agent is no longer used);
- another creditor identifier or name (fee settings): OrgnlCdtrSchmeId with Id or Nm, for every mandate.

The sequence type stays RCUR. What the bank knew is kept on the member (`prev_*`) from the first change until a final
run carried the details (`amend_run_id`); a cancelled run leaves them pending, the next run after that clears them.
A change after such a run starts from that run's state; the state before it is kept too (`amend_before_enc`) and comes
back when the run is cancelled after all (`run_cancelled`).
Only mandates the bank has seen (a debit of a final run on the reference or one of its earlier references) get
details; a change before the first debit needs none.

A new mandate (new signature, new reference: the member's explicit choice) is no amendment: it clears all pending
details and earlier references, and it alone lifts a stop after a return (payments/claims.py).
"""

import json

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import crypto, iban, sepa
from .commands import CommandError
from .dates import today
from .models import FeeItem, FeeRun, Member

# what a debit's details say (stored on the fee item, shown in the run): another reference, another IBAN at the same
# bank, another account (SMNDA), another creditor identifier, another creditor name
KINDS = ("mandate_ref", "iban", "account", "creditor_id", "creditor_name")


def aliases(m: Member) -> list[str]:
    """Earlier references of the member's current mandate (changed as amendments)."""
    return list(json.loads(m.mandate_aliases or "[]"))


def _refs(m: Member) -> set[str]:
    return {r.lower() for r in [m.mandate_ref or "", *aliases(m)] if r}


def known_refs(s: Session, member_ids: list[int]) -> dict[int, set[str]]:
    """Per payer, the references (lower case) a final run's debit carried: those the bank has seen."""
    if not member_ids:
        return {}
    rows = s.execute(select(FeeItem.payer_member_id, func.lower(FeeItem.mandate_ref)).join(FeeRun)
                     .where(FeeItem.payer_member_id.in_(member_ids), FeeItem.end_to_end_id != "",
                            FeeRun.status == "final").distinct())
    out: dict[int, set[str]] = {}
    for pid, ref in rows:
        if pid is not None and ref:
            out.setdefault(pid, set()).add(ref)
    return out


def _delivered(s: Session, m: Member) -> bool:
    """The pending details went out with a run that is (still) final."""
    run = s.get(FeeRun, m.amend_run_id) if m.amend_run_id is not None else None
    return run is not None and run.status == "final"


def clear(m: Member) -> None:
    """No details pending (the earlier references stay: returns on them still count)."""
    m.prev_mandate_ref, m.prev_iban_enc, m.prev_iban_hint = None, "", ""
    m.prev_creditor_id = m.prev_creditor_name = None
    m.amend_run_id = None
    m.amend_before_enc = ""


def _start_over(m: Member) -> None:
    """A change after a final run delivered the details: what the bank knows is now that run's state. The state before
    is kept, should the run still be cancelled (the bank then never saw it)."""
    before = {"run": m.amend_run_id, "ref": m.prev_mandate_ref, "iban": plain(m.prev_iban_enc),
              "hint": m.prev_iban_hint, "creditor_id": m.prev_creditor_id, "creditor_name": m.prev_creditor_name}
    clear(m)
    m.amend_before_enc = crypto.encrypt(json.dumps(before))


def run_cancelled(s: Session, run: FeeRun) -> None:
    """A final run was cancelled (its status is set already): members changed since start again from what the bank
    knew before the run. Members not changed since need nothing: their details are pending again by themselves."""
    payers = select(FeeItem.payer_member_id).where(FeeItem.run_id == run.id, FeeItem.amendment != "")
    for m in s.scalars(select(Member).where(Member.id.in_(payers), Member.amend_before_enc != "")):
        before = json.loads(plain(m.amend_before_enc))
        if before["run"] != run.id or _delivered(s, m):  # another run since told the bank
            continue
        m.amend_before_enc = ""
        m.amend_run_id = None
        if before["ref"] is not None:
            m.prev_mandate_ref, m.prev_iban_hint = before["ref"], before["hint"]
            m.prev_iban_enc = crypto.encrypt(before["iban"]) if before["iban"] else ""
        if before["creditor_id"] is not None:
            m.prev_creditor_id = before["creditor_id"]
        if before["creditor_name"] is not None:
            m.prev_creditor_name = before["creditor_name"]


def plain(enc: str) -> str:
    try:
        return crypto.decrypt(enc) if enc else ""
    except crypto.InvalidToken as exc:
        raise CommandError("data_key_wrong", 500) from exc


def new_mandate(s: Session, m: Member, old_ref: str | None) -> None:
    """A new mandate replaces the old one: its reference must differ from every reference of the payer so far."""
    ref = (m.mandate_ref or "").lower()
    used = known_refs(s, [m.id]).get(m.id, set()) | {r.lower() for r in aliases(m)} | {(old_ref or "").lower()}
    if not ref or ref in used:
        raise CommandError("new_mandate_ref", 400)
    clear(m)
    m.mandate_aliases = "[]"
    m.mandate_changed_on = today().isoformat()


def mandate_entered(s: Session, m: Member) -> None:
    """A member without a mandate reference gets one. After an earlier mandate was removed, a reference it never had is
    a new mandate (nothing to amend, no return stop); one of the earlier references is that mandate again."""
    if m.prev_mandate_ref is None and not aliases(m):
        return
    if (m.mandate_ref or "").lower() not in known_refs(s, [m.id]).get(m.id, set()) | {r.lower() for r in aliases(m)}:
        clear(m)
        m.mandate_aliases = "[]"
        m.mandate_changed_on = today().isoformat()


def mandate_changed(s: Session, m: Member, old_ref: str | None, old_iban: str, old_iban_hint: str) -> None:
    """The member's reference or IBAN changed within the same mandate (`old_iban`: the plain IBAN before)."""
    new_iban = plain(m.iban_enc)
    if not old_ref or ((m.mandate_ref or "").lower() == old_ref.lower() and new_iban == old_iban):
        return
    if _delivered(s, m):
        _start_over(m)  # the bank has the details: what it knows now is the state before this change
    if (m.mandate_ref or "").lower() != old_ref.lower():
        earlier = [r for r in aliases(m) if r.lower() != (m.mandate_ref or "").lower()]
        if old_ref.lower() not in {r.lower() for r in earlier}:
            earlier.append(old_ref)
        m.mandate_aliases = json.dumps(earlier)
    if m.prev_mandate_ref is None:  # the first change since the bank last saw the mandate
        seen = known_refs(s, [m.id]).get(m.id, set())
        if seen & ({old_ref.lower()} | _refs(m)):
            m.prev_mandate_ref = old_ref
            m.prev_iban_enc = crypto.encrypt(old_iban) if old_iban else ""
            m.prev_iban_hint = old_iban_hint
    elif m.prev_mandate_ref.lower() == (m.mandate_ref or "").lower() and plain(m.prev_iban_enc) == new_iban:
        m.prev_mandate_ref, m.prev_iban_enc, m.prev_iban_hint = None, "", ""  # changed back: nothing to tell
    m.mandate_changed_on = today().isoformat()


def creditor_changed(s: Session, old_id: str, old_name: str, new_id: str, new_name: str) -> int:
    """The club's creditor identifier or name changed: every mandate the bank has seen gets the details with its
    next debit. Returns how many mandates wait for them."""
    id_changed = bool(old_id) and sepa.sepa_id(old_id) != sepa.sepa_id(new_id)
    name_changed = bool(old_name) and sepa.sepa_text(old_name, 70) != sepa.sepa_text(new_name, 70)
    if not (id_changed or name_changed):
        return 0
    members = list(s.scalars(select(Member).where(Member.mandate_ref.is_not(None))))
    seen = known_refs(s, [m.id for m in members])
    count = 0
    for m in members:
        if not seen.get(m.id, set()) & _refs(m):
            continue
        if _delivered(s, m):
            _start_over(m)
        if id_changed and m.prev_creditor_id is None:
            m.prev_creditor_id = old_id
        if name_changed and m.prev_creditor_name is None:
            m.prev_creditor_name = old_name
        if m.prev_creditor_id is not None and sepa.sepa_id(m.prev_creditor_id) == sepa.sepa_id(new_id):
            m.prev_creditor_id = None  # changed back
        if m.prev_creditor_name is not None and \
                sepa.sepa_text(m.prev_creditor_name, 70) == sepa.sepa_text(new_name, 70):
            m.prev_creditor_name = None
        count += m.prev_creditor_id is not None or m.prev_creditor_name is not None
    return count


def pending(s: Session, m: Member, creditor_id: str, creditor_name: str,
            known: dict[int, set[str]] | None = None) -> sepa.Amendment | None:
    """The details the member's next debit carries, None if there are none. `known`: `known_refs` of all payers, read
    once by a caller that asks for many."""
    if m.prev_mandate_ref is None and m.prev_creditor_id is None and m.prev_creditor_name is None:
        return None
    if _delivered(s, m):
        return None
    if not (known if known is not None else known_refs(s, [m.id])).get(m.id, set()) & _refs(m):
        return None  # the only run the bank saw it in was cancelled since: for the bank this is the first debit
    ref = id_ = name = old_iban = ""
    smnda = False
    if m.prev_mandate_ref is not None:
        if m.prev_mandate_ref.lower() != (m.mandate_ref or "").lower():
            ref = m.prev_mandate_ref
        if m.prev_iban_enc:
            before, now = plain(m.prev_iban_enc), plain(m.iban_enc)
            if before and now and before != now:
                if iban.same_bank(before, now):
                    old_iban = before
                else:
                    smnda = True
    if m.prev_creditor_id is not None and sepa.sepa_id(m.prev_creditor_id) != sepa.sepa_id(creditor_id):
        id_ = m.prev_creditor_id
    if m.prev_creditor_name is not None and \
            sepa.sepa_text(m.prev_creditor_name, 70) != sepa.sepa_text(creditor_name, 70):
        name = m.prev_creditor_name
    found = sepa.Amendment(mandate_id=ref, creditor_id=id_, creditor_name=name, debtor_iban=old_iban, smnda=smnda)
    return found if found else None


def kinds(a: sepa.Amendment | None) -> list[str]:
    if not a:
        return []
    return [k for k, on in zip(KINDS, (bool(a.mandate_id), bool(a.debtor_iban), a.smnda, bool(a.creditor_id),
                                       bool(a.creditor_name)), strict=True) if on]


def finalizing(m: Member, run: FeeRun, a: sepa.Amendment | None) -> None:
    """A final run takes a debit of the member: the details it carries are delivered with it. Without details the
    debit shows the bank the mandate as it is: what was kept (delivered earlier, changed back) is no longer needed."""
    if a:
        m.amend_run_id = run.id
    else:
        clear(m)
