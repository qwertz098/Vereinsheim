"""Tables of the members' area, made by migration 2 and never changed here:
a change is a new entry in `app/migrations.py`.

- `ma_account`: who may sign in: a member (`member_id`), or a guardian who is none. A guardian is a person, not a row
  of a child's contacts: `name` and `email` (as `rules.py` compares them), `children` (member ids, JSON) and `contacts`
  (the rows, JSON) find them again when contacts are written anew or a child leaves (`access.py`). What the account
  shows is worked out on every use, never stored. `login` (`login_key`: compared without case) and `password_hash`
  only once the person chose a password. `invited_at`: the club sent an invitation or made a link (a sign-in link
  somebody asked for is none). `idle_since`: shows nothing any more since this day; removed some time later.
- `ma_session`: a browser that is signed in (the cookie's SHA-256): through a personal link (`link_id`: ends with the
  link), a password, or a sign-in link by e-mail.

The links themselves are `personal_link` rows (kinds in `access.py`), their `label` names the account.
"""

SQL = """
CREATE TABLE ma_account (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id INTEGER UNIQUE REFERENCES member(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    email TEXT NOT NULL DEFAULT '',
    children TEXT NOT NULL DEFAULT '[]',
    contacts TEXT NOT NULL DEFAULT '[]',
    login TEXT,
    login_key TEXT UNIQUE,
    password_hash TEXT NOT NULL DEFAULT '',
    disabled INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    invited_at TEXT,
    last_used_at TEXT,
    idle_since TEXT
);
CREATE INDEX ix_ma_account_name ON ma_account(name);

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
