"""The petty cash of the demo club (`app.demo` calls `demo_seed` after the rest of the club): the main cash kept by the
demo board and the kiosk of the ball sports kept by a member, with a month of entries, a transfer, cash paid into the
bank, a reversal, a cash count with a small difference and a sample receipt (a PDF drawn here, no real receipt).
Everything goes through the usual commands."""

import base64
from datetime import timedelta
from typing import Any

from sqlalchemy import select

from .. import pdfs
from ..commands import Context, run
from ..dates import today
from ..models import Department, Member, MemberDepartment

TEXTS: dict[str, dict[str, Any]] = {
    "de": {
        "main": "Hauptkasse", "kiosk": "Kiosk Sportplatz",
        "main_note": "Bargeld im Vereinsheim, Schlüssel beim Vorstand.",
        "kiosk_note": "Verkauf bei Heimspielen.",
        "receipt": ("Musterbeleg", "Getränkemarkt Musterstadt", "Wasser und Apfelschorle, 4 Kisten",
                    "Dies ist ein erfundener Beleg der Demo."),
        "main_entries": [
            (30, "out", 2350, "Bälle und Pumpe", "Material", True),
            (26, "in", 5000, "Spende Sommerfest-Tombola", "Spenden", False),
            (21, "out", 1290, "Briefmarken und Umschläge", "Porto und Büro", False),
            (17, "out", 1800, "Fahrt zum Turnier (Kilometergeld)", "Fahrtkosten", False),
            (12, "in", 3600, "Teilnehmerbeiträge Schach-Simultan", "Teilnehmerbeiträge", False),
        ],
        "kiosk_entries": [
            (28, "out", 4560, "Getränke für den Kiosk", "Verpflegung", True),
            (27, "in", 8350, "Verkauf Heimspiel", "Verkauf", False),
            (20, "in", 6420, "Verkauf Heimspiel", "Verkauf", False),
            (19, "out", 1299, "Würstchen und Brötchen", "Verpflegung", False),
            (13, "in", 7110, "Verkauf Heimspiel", "Verkauf", False),
            (6, "in", 5980, "Verkauf Heimspiel", "Verkauf", False),
        ],
        "wrong": (15, "out", 990, "Kaffee (doppelt erfasst)", "Verpflegung"),
        "wrong_reason": "doppelt erfasst",
        "transfer": "Einnahmen der Heimspiele",
        "bank": "Einzahlung auf das Vereinskonto",
        "counted_by": "Paula Pfiff und Demo-Vorstand",
    },
    "en": {
        "main": "Main cash", "kiosk": "Pitch kiosk",
        "main_note": "Cash in the clubhouse, key with the board.",
        "kiosk_note": "Sales at home games.",
        "receipt": ("Sample receipt", "Drinks Market Sampletown", "Water and apple spritzer, 4 crates",
                    "This is an invented receipt of the demo."),
        "main_entries": [
            (30, "out", 2350, "Balls and a pump", "Material", True),
            (26, "in", 5000, "Donation from the summer party raffle", "Donations", False),
            (21, "out", 1290, "Stamps and envelopes", "Postage and office", False),
            (17, "out", 1800, "Travel to the tournament (mileage)", "Travel", False),
            (12, "in", 3600, "Participant fees chess simul", "Participant fees", False),
        ],
        "kiosk_entries": [
            (28, "out", 4560, "Drinks for the kiosk", "Food and drink", True),
            (27, "in", 8350, "Sales home game", "Sales", False),
            (20, "in", 6420, "Sales home game", "Sales", False),
            (19, "out", 1299, "Sausages and rolls", "Food and drink", False),
            (13, "in", 7110, "Sales home game", "Sales", False),
            (6, "in", 5980, "Sales home game", "Sales", False),
        ],
        "wrong": (15, "out", 990, "Coffee (booked twice)", "Food and drink"),
        "wrong_reason": "booked twice",
        "transfer": "Takings of the home games",
        "bank": "Paid into the club's account",
        "counted_by": "Penny Whistle and demo board",
    },
}


def sample_receipt(lang: str) -> str:
    """A receipt drawn as PDF for the demo (no real receipt), as a data URL."""
    title, shop, line, note = TEXTS[lang]["receipt"]
    doc = pdfs.Document(title=title, club=shop, sections=[pdfs.Section(title, [("", line), ("", note)])])
    return "data:application/pdf;base64," + base64.b64encode(pdfs.render(doc).data).decode()


def seed(ctx: Context, lang: str) -> None:
    tx = TEXTS["de" if lang == "de" else "en"]
    s = ctx.session
    run(ctx, "club_modules_update", {"pettycash": True})  # off by default
    t = today()
    day = lambda n: (t - timedelta(days=n)).isoformat()  # noqa: E731
    ball = s.scalars(select(Department).order_by(Department.sort, Department.id)).first()
    keeper = s.scalars(select(Member).join(MemberDepartment, MemberDepartment.member_id == Member.id)
                       .where(MemberDepartment.department_id == (ball.id if ball else 0),
                              Member.archived_on.is_(None)).order_by(Member.id)).first()
    main = run(ctx, "pettycash_box_create", {
        "name": tx["main"], "opening_balance": 20000, "opening_on": day(35), "note": tx["main_note"],
        "keeper_user_ids": [ctx.user_id] if ctx.user_id else []})
    kiosk = run(ctx, "pettycash_box_create", {
        "name": tx["kiosk"], "opening_balance": 5000, "opening_on": day(35), "note": tx["kiosk_note"],
        "department_id": ball.id if ball else None, "keeper_member_ids": [keeper.id] if keeper else []})
    categories = {c.name: c.id for c in run(ctx, "pettycash_categories", {}).items}
    receipt = sample_receipt(lang)
    plan = [(main.id, e) for e in tx["main_entries"]] + [(kiosk.id, e) for e in tx["kiosk_entries"]]
    for box_id, (ago, direction, amount, text, category, with_receipt) in sorted(plan, key=lambda x: -x[1][0]):
        body: dict[str, Any] = {"box_id": box_id, "day": day(ago), "direction": direction, "amount": amount,
                                "text": text, "category_id": categories.get(category)}
        if with_receipt:
            body |= {"receipt": receipt, "receipt_name": f"{tx['receipt'][0]}.pdf"}
        run(ctx, "pettycash_entry_create", body)
        if ago == 17:  # a coffee booked twice, reversed the same day
            w_ago, w_dir, w_amount, w_text, w_cat = tx["wrong"]
            wrong = run(ctx, "pettycash_entry_create", {"box_id": main.id, "day": day(w_ago), "direction": w_dir,
                                                        "amount": w_amount, "text": w_text,
                                                        "category_id": categories.get(w_cat)})
            run(ctx, "pettycash_entry_reverse", {"id": wrong.id, "day": day(w_ago), "reason": tx["wrong_reason"]})
    run(ctx, "pettycash_transfer", {"from_box_id": kiosk.id, "to_box_id": main.id, "day": day(5), "amount": 15000,
                                    "text": tx["transfer"]})
    run(ctx, "pettycash_entry_create", {"box_id": main.id, "day": day(4), "direction": "out", "amount": 20000,
                                        "kind": "bank", "text": tx["bank"]})
    book = run(ctx, "pettycash_box", {"id": kiosk.id}).balance
    run(ctx, "pettycash_count", {"id": kiosk.id, "day": day(3), "counted": book - 120,
                                 "counted_by": tx["counted_by"]})
