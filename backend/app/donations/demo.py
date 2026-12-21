"""The donations of the demo club (`app.demo` calls `demo_seed` after the rest of the club): the club's (invented) tax
data, money donations of two members, a sponsor's donation in kind, a coach's expense waiver and one collective
receipt over last year. Everything goes through the usual commands; the receipt says what an official one would, but
tax office and tax number are made up."""

from datetime import timedelta
from typing import Any

from sqlalchemy import select

from .. import settings as club_settings
from ..commands import Context, run
from ..dates import today
from ..models import Member

# Printed on German forms: the tax data stay German in every language of the demo.
PURPOSES = "des Sports (§ 52 Abs. 2 Satz 1 Nr. 21 AO) und der Jugendhilfe (§ 52 Abs. 2 Satz 1 Nr. 4 AO)"

TEXTS: dict[str, dict[str, Any]] = {
    "de": {"sponsor": "Autohaus Muster GmbH", "street": "Industriestraße 7",
           "in_kind": "15 Trikots mit Hosen und Stutzen, neu und unbenutzt, Kaufpreis laut Rechnung vom selben Tag",
           "valuation": "Rechnung des Sporthauses (Kopie bei den Unterlagen)",
           "expense": "Fahrtkosten zum Turnier, 400 km zu 0,30 €", "note": "Spendenaufruf Hallenboden"},
    "en": {"sponsor": "Sample Motors Ltd", "street": "Industrial Road 7",
           "in_kind": "15 Trikots mit Hosen und Stutzen, neu und unbenutzt, Kaufpreis laut Rechnung vom selben Tag",
           "valuation": "Invoice of the sports shop (copy filed)",
           "expense": "Travel to the tournament, 400 km at €0.30", "note": "Appeal for the hall floor"},
}


def seed(ctx: Context, lang: str) -> None:
    tx = TEXTS["de" if lang == "de" else "en"]
    s = ctx.session
    if club_settings.currency(s) != "EUR":
        return  # German receipts are made out in euros: a club in another currency gets no donations in the demo
    run(ctx, "club_modules_update", {"donations": True})  # off by default
    t = today()
    from ..feeruns import fee_settings

    f = fee_settings(s)
    notice = t.replace(year=t.year - 2, month=5, day=12)
    run(ctx, "donation_settings_update", {
        "issuer_street": f.creditor_street or "Sportplatzweg 1", "issuer_postcode": f.creditor_postcode or "12345",
        "issuer_city": f.creditor_city or "Musterstadt", "tax_office": f.creditor_city or "Musterstadt",
        "tax_number": "99/815/08150", "notice_kind": "exemption", "notice_date": notice.isoformat(),
        "notice_period": f"{notice.year - 3} bis {notice.year - 1}", "purposes": PURPOSES,
        "signer_name": "Demo-Vorstand" if lang == "de" else "Demo board", "signer_role": "Kasse"})
    people = list(s.scalars(select(Member).where(Member.archived_on.is_(None), Member.street != "")
                            .order_by(Member.id).limit(3)))
    if len(people) < 3:
        return
    last = t.year - 1
    for month, day, cents in ((3, 14, 5000), (6, 1, 10000), (11, 20, 2500)):
        run(ctx, "donation_create", {"member_id": people[0].id, "kind": "money", "way": "transfer",
                                     "received_on": f"{last}-{month:02d}-{day:02d}", "amount": cents,
                                     "note": tx["note"]})
    donor_id = run(ctx, "donations_list", {"year": last}).items[0].donor_id
    run(ctx, "donation_receipt_issue", {"donor_id": donor_id, "year": last,
                                        "issued_on": f"{t.year}-01-15" if t >= t.replace(month=1, day=15)
                                        else t.isoformat()})
    run(ctx, "donation_create", {"member_id": people[1].id, "kind": "money", "way": "cash",
                                 "received_on": (t - timedelta(days=20)).isoformat(), "amount": 25000})
    sponsor = run(ctx, "donation_donor_create", {"name": tx["sponsor"], "street": tx["street"],
                                                 "postcode": f.creditor_postcode or "12345",
                                                 "city": f.creditor_city or "Musterstadt"})
    run(ctx, "donation_create", {"donor_id": sponsor.id, "kind": "in_kind",
                                 "received_on": (t - timedelta(days=40)).isoformat(), "amount": 45000,
                                 "description": tx["in_kind"], "origin": "business", "valuation": tx["valuation"],
                                 "valuation_documents": True})
    due = t - timedelta(days=30)
    run(ctx, "donation_create", {"member_id": people[2].id, "kind": "expense", "amount": 12000,
                                 "received_on": (t - timedelta(days=10)).isoformat(),
                                 "description": tx["expense"], "claim_basis": "statute",
                                 "claim_granted_on": (t - timedelta(days=700)).isoformat(),
                                 "claim_due_on": due.isoformat(), "claim_earnest": True, "club_able": True})
