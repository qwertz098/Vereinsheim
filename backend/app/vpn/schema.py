"""Table of the VPN; `models.py` mirrors it (tests/test_basics.py checks both agree).

- `vpn_device`: one access, for one phone or computer. `number` is the last part of its address in the VPN (1 is the
  server). Only the public key is kept: the private one is in the QR code, shown once. Without `user_id` it was made on
  the command line, before there was an account.
"""

SQL = """
CREATE TABLE vpn_device (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER REFERENCES admin_user(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    public_key TEXT NOT NULL UNIQUE,
    number INTEGER NOT NULL UNIQUE CHECK (number BETWEEN 2 AND 254),
    blocked INTEGER NOT NULL DEFAULT 0,
    last_seen_at TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX ix_vpn_device_user ON vpn_device(user_id);
"""
