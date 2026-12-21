"""Tables of the payment status of fees (step 3b, module "fees"); appended to migration 1 until the first release, like
the website's and the attendance lists' (PLAN.md, checklist before 0.1.0). `models.py` mirrors them.

Amounts are integers in the minor unit of the club's currency (cents); signed where a direction matters.
"""

SQL = """
CREATE TABLE payment_import (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor TEXT NOT NULL,
    file_name TEXT NOT NULL DEFAULT '',
    format TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'reading',
    error TEXT NOT NULL DEFAULT '',
    file_id INTEGER REFERENCES stored_file(id) ON DELETE SET NULL,
    account TEXT NOT NULL DEFAULT '',
    entries INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    booked_at TEXT
);

CREATE TABLE payment (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id INTEGER NOT NULL REFERENCES fee_item(id) ON DELETE CASCADE,
    booked_on TEXT NOT NULL,
    amount_cents INTEGER NOT NULL,
    way TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    counterparty TEXT NOT NULL DEFAULT '',
    actor TEXT NOT NULL DEFAULT '',
    bank_ref TEXT UNIQUE,
    import_id INTEGER REFERENCES payment_import(id) ON DELETE SET NULL,
    receipt_no INTEGER UNIQUE,
    carried_to INTEGER REFERENCES fee_item(id) ON DELETE SET NULL,
    pair_id INTEGER REFERENCES payment(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX ix_payment_item ON payment(item_id);
CREATE INDEX ix_payment_carried ON payment(carried_to);

CREATE TABLE fee_claim (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id INTEGER REFERENCES member(id) ON DELETE SET NULL,
    payer_name TEXT NOT NULL,
    kind TEXT NOT NULL,
    amount_cents INTEGER NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    origin_item_id INTEGER REFERENCES fee_item(id) ON DELETE SET NULL,
    origin_payment_id INTEGER REFERENCES payment(id) ON DELETE SET NULL,
    run_id INTEGER REFERENCES fee_run(id) ON DELETE SET NULL,
    created_by TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX ix_fee_claim_member ON fee_claim(member_id);

CREATE TABLE payment_reminder (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id INTEGER NOT NULL REFERENCES fee_item(id) ON DELETE CASCADE,
    level INTEGER NOT NULL,
    due_on TEXT NOT NULL,
    open_cents INTEGER NOT NULL,
    way TEXT NOT NULL,
    message_id INTEGER REFERENCES message(id) ON DELETE SET NULL,
    actor TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX ix_payment_reminder_item ON payment_reminder(item_id);

CREATE TABLE payment_import_entry (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    import_id INTEGER NOT NULL REFERENCES payment_import(id) ON DELETE CASCADE,
    bank_ref TEXT NOT NULL,
    booked_on TEXT NOT NULL,
    amount_cents INTEGER NOT NULL,
    currency TEXT NOT NULL,
    kind TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    charges_cents INTEGER NOT NULL DEFAULT 0,
    counterparty TEXT NOT NULL DEFAULT '',
    remittance TEXT NOT NULL DEFAULT '',
    reference TEXT NOT NULL DEFAULT '',
    end_to_end_id TEXT NOT NULL DEFAULT '',
    match_item_id INTEGER REFERENCES fee_item(id) ON DELETE SET NULL,
    match_run_id INTEGER REFERENCES fee_run(id) ON DELETE SET NULL,
    match_how TEXT NOT NULL DEFAULT '',
    problem TEXT NOT NULL DEFAULT '',
    payment_id INTEGER REFERENCES payment(id) ON DELETE SET NULL
);
CREATE INDEX ix_payment_import_entry_import ON payment_import_entry(import_id);

CREATE TABLE payment_file (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor TEXT NOT NULL,
    kind TEXT NOT NULL,
    params TEXT NOT NULL DEFAULT '{}',
    lang TEXT NOT NULL DEFAULT 'en',
    file_id INTEGER REFERENCES stored_file(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL
);
"""
