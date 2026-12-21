"""Tables of the donations (module "donations"); appended to migration 1 until the first release, like the other
modules' (PLAN.md, checklist before 0.1.0). `models.py` mirrors them (tests/test_basics.py checks both agree).

Receipts (Zuwendungsbestätigungen) are records the club must keep a copy of (§ 50 Abs. 7 EStDV): the database refuses
to delete one, to change what it certified (number, kind, donor, amount, day, tax data) or to take back a
cancellation; their lines are snapshots of the donations they certified and never change either. A donation is in
at most one receipt that is not cancelled (trigger `don_line_once`), so nothing is certified twice. Only the daily
job's anonymising after the retention clears the donor's name and address and the reason of a cancellation on a
receipt (and its file)."""

SQL = """
CREATE TABLE don_donor (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id INTEGER UNIQUE REFERENCES member(id) ON DELETE SET NULL,
    name TEXT NOT NULL DEFAULT '',
    street TEXT NOT NULL DEFAULT '',
    postcode TEXT NOT NULL DEFAULT '',
    city TEXT NOT NULL DEFAULT '',
    country TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    forgotten_on TEXT,
    anonymised_on TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE don_donation (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    donor_id INTEGER NOT NULL REFERENCES don_donor(id) ON DELETE RESTRICT,
    kind TEXT NOT NULL CHECK (kind IN ('money', 'in_kind', 'expense')),
    received_on TEXT NOT NULL,
    amount INTEGER NOT NULL CHECK (amount > 0),
    currency TEXT NOT NULL,
    way TEXT NOT NULL DEFAULT '' CHECK (way IN ('', 'transfer', 'cash', 'debit', 'other')),
    waiver INTEGER NOT NULL DEFAULT 0,
    description TEXT NOT NULL DEFAULT '',
    origin TEXT NOT NULL DEFAULT '' CHECK (origin IN ('', 'business', 'private', 'unknown')),
    valuation TEXT NOT NULL DEFAULT '',
    valuation_documents INTEGER NOT NULL DEFAULT 0,
    claim_basis TEXT NOT NULL DEFAULT '' CHECK (claim_basis IN ('', 'statute', 'contract')),
    claim_granted_on TEXT,
    claim_due_on TEXT,
    claim_regular INTEGER NOT NULL DEFAULT 0,
    note TEXT NOT NULL DEFAULT '',
    bank_ref TEXT UNIQUE,
    import_entry_id INTEGER REFERENCES payment_import_entry(id) ON DELETE SET NULL,
    created_by TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    CHECK ((kind = 'expense') = (waiver = 1)),
    CHECK (kind <> 'expense' OR (claim_basis <> '' AND claim_granted_on IS NOT NULL AND claim_due_on IS NOT NULL)),
    CHECK (kind <> 'in_kind' OR (description <> '' AND origin <> ''))
);
CREATE INDEX ix_don_donation_donor ON don_donation(donor_id, received_on);
CREATE INDEX ix_don_donation_day ON don_donation(received_on);

CREATE TABLE don_receipt (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    number TEXT NOT NULL UNIQUE,
    year INTEGER NOT NULL,
    seq INTEGER NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('money', 'in_kind', 'collective')),
    donor_id INTEGER NOT NULL REFERENCES don_donor(id) ON DELETE RESTRICT,
    donor_name TEXT NOT NULL DEFAULT '',
    donor_address TEXT NOT NULL DEFAULT '',
    issued_on TEXT NOT NULL,
    period_start TEXT NOT NULL,
    period_end TEXT NOT NULL,
    total INTEGER NOT NULL CHECK (total > 0),
    currency TEXT NOT NULL,
    machine INTEGER NOT NULL DEFAULT 0,
    tax TEXT NOT NULL DEFAULT '{}',
    file_id INTEGER REFERENCES stored_file(id) ON DELETE SET NULL,
    status TEXT NOT NULL DEFAULT 'issued' CHECK (status IN ('issued', 'cancelled')),
    issued_by TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    cancelled_on TEXT,
    cancelled_by TEXT NOT NULL DEFAULT '',
    cancel_reason TEXT NOT NULL DEFAULT '',
    duplicates INTEGER NOT NULL DEFAULT 0,
    last_duplicate_on TEXT,
    anonymised_on TEXT,
    UNIQUE (year, seq)
);
CREATE INDEX ix_don_receipt_donor ON don_receipt(donor_id);

CREATE TABLE don_receipt_line (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    receipt_id INTEGER NOT NULL REFERENCES don_receipt(id) ON DELETE RESTRICT,
    donation_id INTEGER REFERENCES don_donation(id) ON DELETE SET NULL,
    received_on TEXT NOT NULL,
    kind TEXT NOT NULL,
    amount INTEGER NOT NULL,
    waiver INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX ix_don_line_receipt ON don_receipt_line(receipt_id);
CREATE INDEX ix_don_line_donation ON don_receipt_line(donation_id);

CREATE TRIGGER don_receipt_no_delete BEFORE DELETE ON don_receipt
BEGIN
    SELECT RAISE(ABORT, 'a donation receipt is never deleted; cancel it');
END;

CREATE TRIGGER don_receipt_fixed BEFORE UPDATE OF number, year, seq, kind, donor_id, issued_on, period_start,
    period_end, total, currency, machine, tax, created_at ON don_receipt
WHEN NEW.number IS NOT OLD.number OR NEW.year IS NOT OLD.year OR NEW.seq IS NOT OLD.seq OR NEW.kind IS NOT OLD.kind
    OR NEW.donor_id IS NOT OLD.donor_id OR NEW.issued_on IS NOT OLD.issued_on
    OR NEW.period_start IS NOT OLD.period_start OR NEW.period_end IS NOT OLD.period_end OR NEW.total IS NOT OLD.total
    OR NEW.currency IS NOT OLD.currency OR NEW.machine IS NOT OLD.machine OR NEW.tax IS NOT OLD.tax
    OR NEW.created_at IS NOT OLD.created_at
BEGIN
    SELECT RAISE(ABORT, 'an issued donation receipt is not changed; cancel it and issue a new one');
END;

CREATE TRIGGER don_receipt_cancel_kept BEFORE UPDATE OF status ON don_receipt
WHEN OLD.status = 'cancelled' AND NEW.status IS NOT 'cancelled'
BEGIN
    SELECT RAISE(ABORT, 'a cancelled donation receipt stays cancelled');
END;

CREATE TRIGGER don_line_once BEFORE INSERT ON don_receipt_line
WHEN NEW.donation_id IS NOT NULL AND EXISTS (
    SELECT 1 FROM don_receipt_line l JOIN don_receipt r ON r.id = l.receipt_id
    WHERE l.donation_id = NEW.donation_id AND r.status = 'issued')
BEGIN
    SELECT RAISE(ABORT, 'the donation is already certified by a receipt');
END;

CREATE TRIGGER don_line_fixed BEFORE UPDATE OF receipt_id, received_on, kind, amount, waiver ON don_receipt_line
WHEN NEW.receipt_id IS NOT OLD.receipt_id OR NEW.received_on IS NOT OLD.received_on OR NEW.kind IS NOT OLD.kind
    OR NEW.amount IS NOT OLD.amount OR NEW.waiver IS NOT OLD.waiver
BEGIN
    SELECT RAISE(ABORT, 'the lines of a donation receipt are not changed');
END;

CREATE TRIGGER don_line_no_delete BEFORE DELETE ON don_receipt_line
BEGIN
    SELECT RAISE(ABORT, 'the lines of a donation receipt are never deleted');
END;

CREATE TRIGGER don_donation_certified BEFORE UPDATE OF donor_id, kind, received_on, amount, waiver, description,
    origin, valuation, valuation_documents ON don_donation
WHEN EXISTS (SELECT 1 FROM don_receipt_line l JOIN don_receipt r ON r.id = l.receipt_id
             WHERE l.donation_id = OLD.id AND r.status = 'issued')
    AND (NEW.donor_id IS NOT OLD.donor_id OR NEW.kind IS NOT OLD.kind OR NEW.received_on IS NOT OLD.received_on
         OR NEW.amount IS NOT OLD.amount OR NEW.waiver IS NOT OLD.waiver OR NEW.description IS NOT OLD.description
         OR NEW.origin IS NOT OLD.origin OR NEW.valuation IS NOT OLD.valuation
         OR NEW.valuation_documents IS NOT OLD.valuation_documents)
BEGIN
    SELECT RAISE(ABORT, 'a certified donation is not changed; cancel its receipt first');
END;

CREATE TRIGGER don_donation_certified_delete BEFORE DELETE ON don_donation
WHEN EXISTS (SELECT 1 FROM don_receipt_line l JOIN don_receipt r ON r.id = l.receipt_id
             WHERE l.donation_id = OLD.id AND r.status = 'issued')
BEGIN
    SELECT RAISE(ABORT, 'a certified donation is not deleted; cancel its receipt first');
END;
"""
