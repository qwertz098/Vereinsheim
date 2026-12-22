"""Tables of the payment status of fees (step 3b, module "fees"); appended to migration 1 until the first release, like
the website's, the attendance lists' and the petty cash's (PLAN.md, checklist before 0.1.0). `models.py` mirrors them.

Amounts are integers in the minor unit of the club's currency (cents). Payments are entries of the club's books, like
the petty cash's: the database refuses to delete one or to change what it booked; a mistake is undone by a reversal
entry (same way, the opposite amount, `reverses_id`), each entry reversed at most once. The sign of an amount follows
its way (CHECK). Only the counterparty and the note may change (anonymisation of deleted members).
"""

SQL = """
CREATE TABLE payment_import (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor TEXT NOT NULL,
    file_name TEXT NOT NULL DEFAULT '',
    format TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'reading' CHECK (status IN ('reading', 'ready', 'booked', 'failed')),
    error TEXT NOT NULL DEFAULT '',
    file_id INTEGER REFERENCES stored_file(id) ON DELETE SET NULL,
    account TEXT NOT NULL DEFAULT '',
    entries INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    booked_at TEXT
);

CREATE TABLE payment (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id INTEGER NOT NULL REFERENCES fee_item(id) ON DELETE RESTRICT,
    booked_on TEXT NOT NULL,
    amount_cents INTEGER NOT NULL CHECK (amount_cents <> 0),
    way TEXT NOT NULL CHECK (way IN ('sepa', 'transfer', 'cash', 'correction', 'return', 'refund', 'write_off',
                                     'carry', 'credit')),
    reason TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    counterparty TEXT NOT NULL DEFAULT '',
    actor TEXT NOT NULL DEFAULT '',
    bank_ref TEXT UNIQUE,
    base_ref TEXT,
    import_id INTEGER REFERENCES payment_import(id) ON DELETE SET NULL,
    receipt_no INTEGER UNIQUE,
    receipt_label TEXT NOT NULL DEFAULT '',
    carried_to INTEGER REFERENCES fee_item(id) ON DELETE RESTRICT,
    pair_id INTEGER REFERENCES payment(id) ON DELETE RESTRICT,
    reverses_id INTEGER UNIQUE REFERENCES payment(id) ON DELETE RESTRICT,
    created_at TEXT NOT NULL,
    CHECK ((reverses_id IS NULL) = (CASE way
        WHEN 'sepa' THEN amount_cents > 0 WHEN 'transfer' THEN amount_cents > 0 WHEN 'cash' THEN amount_cents > 0
        WHEN 'write_off' THEN amount_cents > 0 WHEN 'carry' THEN amount_cents > 0
        WHEN 'return' THEN amount_cents < 0 WHEN 'refund' THEN amount_cents < 0
        ELSE (reverses_id IS NULL) END))
);
CREATE INDEX ix_payment_item ON payment(item_id);
CREATE INDEX ix_payment_carried ON payment(carried_to);
CREATE INDEX ix_payment_base_ref ON payment(base_ref);

CREATE TRIGGER payment_no_delete BEFORE DELETE ON payment
BEGIN
    SELECT RAISE(ABORT, 'payments are never deleted; book a reversal');
END;

CREATE TRIGGER payment_fixed BEFORE UPDATE OF item_id, booked_on, amount_cents, way, reason, bank_ref, base_ref,
    receipt_no, receipt_label, carried_to, reverses_id, created_at ON payment
WHEN NEW.item_id IS NOT OLD.item_id OR NEW.booked_on IS NOT OLD.booked_on OR NEW.amount_cents IS NOT OLD.amount_cents
    OR NEW.way IS NOT OLD.way OR NEW.reason IS NOT OLD.reason OR NEW.bank_ref IS NOT OLD.bank_ref
    OR NEW.base_ref IS NOT OLD.base_ref OR NEW.receipt_no IS NOT OLD.receipt_no OR NEW.carried_to IS NOT OLD.carried_to
    OR NEW.reverses_id IS NOT OLD.reverses_id OR NEW.created_at IS NOT OLD.created_at
    OR NEW.receipt_label IS NOT OLD.receipt_label
BEGIN
    SELECT RAISE(ABORT, 'a booked payment is not changed; book a reversal');
END;

CREATE TABLE fee_claim (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id INTEGER REFERENCES member(id) ON DELETE SET NULL,
    payer_name TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('return_fee', 'charge')),
    amount_cents INTEGER NOT NULL CHECK (amount_cents > 0),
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
    level INTEGER NOT NULL CHECK (level IN (1, 2)),
    due_on TEXT NOT NULL,
    open_cents INTEGER NOT NULL,
    way TEXT NOT NULL CHECK (way IN ('print', 'email', 'whatsapp')),
    message_id INTEGER REFERENCES message(id) ON DELETE SET NULL,
    file_id INTEGER REFERENCES payment_file(id) ON DELETE SET NULL,
    actor TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    sent_at TEXT
);
CREATE INDEX ix_payment_reminder_item ON payment_reminder(item_id);

CREATE TABLE payment_import_entry (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    import_id INTEGER NOT NULL REFERENCES payment_import(id) ON DELETE CASCADE,
    bank_ref TEXT NOT NULL,
    booked_on TEXT NOT NULL,
    amount_cents INTEGER NOT NULL CHECK (amount_cents >= 0),
    currency TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('credit', 'return', 'collection', 'debit')),
    reason TEXT NOT NULL DEFAULT '',
    charges_cents INTEGER NOT NULL DEFAULT 0,
    counterparty TEXT NOT NULL DEFAULT '',
    remittance TEXT NOT NULL DEFAULT '',
    reference TEXT NOT NULL DEFAULT '',
    end_to_end_id TEXT NOT NULL DEFAULT '',
    match_item_id INTEGER REFERENCES fee_item(id) ON DELETE SET NULL,
    match_run_id INTEGER REFERENCES fee_run(id) ON DELETE SET NULL,
    match_how TEXT NOT NULL DEFAULT '',
    difference_cents INTEGER NOT NULL DEFAULT 0,
    problem TEXT NOT NULL DEFAULT '',
    payment_id INTEGER REFERENCES payment(id) ON DELETE SET NULL
);
CREATE INDEX ix_payment_import_entry_import ON payment_import_entry(import_id);

CREATE TABLE payment_file (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('reminders', 'open_items')),
    params TEXT NOT NULL DEFAULT '{}',
    lang TEXT NOT NULL DEFAULT 'en',
    file_id INTEGER REFERENCES stored_file(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL
);
"""
