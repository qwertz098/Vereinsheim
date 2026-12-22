"""Tables of the members' area (part of migration 1 until the first release).

- `ma_account`: who may sign in: a member, or a guardian (a contact of a child; one account per person, although the
  person is a contact of each child of their own). What the account shows is worked out on every use (`access.py`),
  never stored. `login` and `password_hash` only once the person chose a password.
- `ma_session`: a browser that is signed in (the cookie's SHA-256): through a personal link (`link_id`: ends with the
  link), a password, or a sign-in link by e-mail.

The links themselves are `personal_link` rows (kinds in `access.py`), their `label` names the account.
"""

SQL = """
CREATE TABLE ma_account (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id INTEGER UNIQUE REFERENCES member(id) ON DELETE CASCADE,
    contact_id INTEGER UNIQUE REFERENCES member_contact(id) ON DELETE CASCADE,
    login TEXT UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL DEFAULT '',
    disabled INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    last_used_at TEXT,
    CHECK ((member_id IS NULL) <> (contact_id IS NULL))
);

CREATE TABLE ma_session (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    token_hash TEXT NOT NULL UNIQUE,
    account_id INTEGER NOT NULL REFERENCES ma_account(id) ON DELETE CASCADE,
    via TEXT NOT NULL CHECK (via IN ('link', 'password', 'mail')),
    link_id INTEGER REFERENCES personal_link(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);
CREATE INDEX ix_ma_session_account ON ma_session(account_id);
"""
