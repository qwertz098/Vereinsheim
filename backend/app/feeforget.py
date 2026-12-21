"""Fee runs of members deleted for good (Kristian, 2026-12-21: "Nach Frist anonymisieren").

A fee run is a bookkeeping record: when a member is deleted for good, their name, IBAN hint and mandate reference stay
in the runs (and the SEPA file) that charged them, so the books stay complete. The deletion only notes in each item
whom it held (`FeeItem.forgotten`). Once the run's own retention period is over (the archive's setting, counted from
the end of the year its period ended, or it was made final if later, like the member's), the daily job anonymises:
names of deleted members in the lines and as payer become "" (the web app shows "deleted person"), IBAN hint and
mandate reference go (so do the counterparty and note of the payments booked on their claims), and in the SEPA file
the debtor's name, address, IBAN (kept as country + zeros, so the file stays valid), mandate reference and purpose are
replaced. Amounts, totals, dates and the run itself stay.
"""

import json
import logging
import xml.etree.ElementTree as ET
from datetime import date

from sqlalchemy import or_, select, text
from sqlalchemy.orm import Session

from . import filestore
from .models import FeeItem, FeeRun, StoredFile
from .payments.models import Payment
from .sepa import NS

log = logging.getLogger("vereinsheim.feeforget")

DELETED_NAME = "(geloeschte Person / deleted person)"  # SEPA characters only; the file has no reader language
DELETED_REF = "ANONYMISED"


def forget_member(s: Session, member_id: int) -> None:
    """Called before a member is deleted for good (archive.py): note in every fee item whom it held."""
    in_lines = text("EXISTS (SELECT 1 FROM json_each(fee_item.lines) j "
                    "WHERE json_extract(j.value, '$.member_id') = :mid)").bindparams(mid=member_id)
    for item in s.scalars(select(FeeItem).where(or_(FeeItem.payer_member_id == member_id, in_lines))):
        note = json.loads(item.forgotten or "{}")
        if item.payer_member_id == member_id:
            note["payer"] = True
        if any(x.get("member_id") == member_id for x in json.loads(item.lines)):
            note["members"] = sorted({*note.get("members", []), member_id})
        item.forgotten = json.dumps(note)
    from .payments.models import FeeClaim  # further claims hold the payer's name twice; the item keeps it

    for claim in s.scalars(select(FeeClaim).where(FeeClaim.member_id == member_id)):
        claim.payer_name, claim.note = "", ""  # a charge's note may name them; the item's line keeps it for now


def run_retention_until(run: FeeRun, years: int) -> date:
    end = max(run.period_end, (run.finalized_at or "")[:10])
    return date(int(end[:4]) + years, 12, 31)


def anonymise_due(s: Session, years: int, day: date) -> int:
    """Anonymise the noted items of runs whose retention period is over. Returns how many items changed."""
    items = list(s.scalars(select(FeeItem).where(FeeItem.forgotten != "{}")))
    by_run: dict[int, list[FeeItem]] = {}
    for item in items:
        by_run.setdefault(item.run_id, []).append(item)
    done = 0
    for run_id, run_items in by_run.items():
        run = s.get(FeeRun, run_id)
        if run is None or run_retention_until(run, years) >= day:
            continue
        payer_ids = [i.end_to_end_id for i in run_items if json.loads(i.forgotten).get("payer") and i.end_to_end_id]
        if payer_ids and run.file_id is not None:
            _anonymise_file(s, run, set(payer_ids))
        for item in run_items:
            note = json.loads(item.forgotten)
            members = set(note.get("members", []))
            lines = json.loads(item.lines)
            for x in lines:
                if x.get("member_id") in members:
                    x["name"] = ""
                    if x.get("kind") == "claim":  # the note of a further claim may name them ("jersey for …")
                        x["note"] = str(x.get("note", "")).split("|", 1)[0] + "|"
            item.lines = json.dumps(lines, ensure_ascii=False)
            if note.get("payer"):
                item.payer_name, item.iban_hint, item.mandate_ref = "", "", ""
                for pay in s.scalars(select(Payment).where(Payment.item_id == item.id)):
                    pay.counterparty, pay.note = "", ""  # names from bank statements, notes typed by hand
            item.forgotten = "{}"
            done += 1
    if done:
        log.info("anonymised %d fee items of deleted members", done)
    return done


def _anonymise_file(s: Session, run: FeeRun, end_to_end: set[str]) -> None:
    row = s.get(StoredFile, run.file_id)
    if row is None:
        return
    ET.register_namespace("", NS)
    root = ET.fromstring(filestore.read(row))  # noqa: S314 - our own file, written by sepa.py and stored encrypted
    q = f"{{{NS}}}"
    for tx in root.iter(f"{q}DrctDbtTxInf"):
        e2e = tx.find(f"{q}PmtId/{q}EndToEndId")
        if e2e is None or e2e.text not in end_to_end:
            continue
        name = tx.find(f"{q}Dbtr/{q}Nm")
        if name is not None:
            name.text = DELETED_NAME
        debtor = tx.find(f"{q}Dbtr")
        address = tx.find(f"{q}Dbtr/{q}PstlAdr")
        if debtor is not None and address is not None:
            debtor.remove(address)
        account = tx.find(f"{q}DbtrAcct/{q}Id/{q}IBAN")
        if account is not None and account.text:
            account.text = account.text[:2] + "0" * (len(account.text) - 2)
        ref = tx.find(f"{q}DrctDbtTx/{q}MndtRltdInf/{q}MndtId")
        if ref is not None:
            ref.text = DELETED_REF
        details = f"{q}DrctDbtTx/{q}MndtRltdInf/{q}AmdmntInfDtls"  # the mandate before a change (amendments.py)
        original_ref = tx.find(f"{details}/{q}OrgnlMndtId")
        if original_ref is not None:
            original_ref.text = DELETED_REF
        original = tx.find(f"{details}/{q}OrgnlDbtrAcct/{q}Id/{q}IBAN")
        if original is not None and original.text:
            original.text = original.text[:2] + "0" * (len(original.text) - 2)
        purpose = tx.find(f"{q}RmtInf/{q}Ustrd")
        if purpose is not None:
            purpose.text = DELETED_NAME
    ET.indent(root)
    data = ET.tostring(root, encoding="UTF-8", xml_declaration=True)
    new = filestore.store().save(s, row.name, row.media_type, data, encrypt=row.encrypted, owner=row.owner)
    run.file_id = new.id
    s.flush()
    filestore.delete(s, row)
