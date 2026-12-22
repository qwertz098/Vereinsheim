"""Files of the desktop app ("only this computer", app/local.py) beside its database: the data key and the optional
password. Both live in the data folder of the computer's user, never in the database, so a restore cannot replace them.

- `data.key`: the data key(s) that a server gets as VH_DATA_KEY, one per line; the first encrypts. Made at the first
  start. A restored backup of another computer adds its key behind it (`add_keys`).
- `password.json`: the scrypt hash of the password the app asks for, only while one is switched on. Whoever forgot it
  deletes the file: that needs the computer's user account, which could read the database anyway.
"""

import json
import os
import threading
from collections.abc import Iterable
from pathlib import Path

from cryptography.fernet import Fernet

KEY_FILE = "data.key"
NO_PASSWORD = "!"  # the password hash of the desktop app's account: nobody signs in with it  # noqa: S105
PASSWORD_FILE = "password.json"  # noqa: S105 (a file name)
_FIRST_KEY = threading.Lock()  # two threads at the first start must not each make one: the loser's data were lost


class KeyMissing(Exception):
    """There is a database but no key file: a new key could not read its bank data."""


def write_private(path: Path, text: str) -> None:
    """Write the whole file in one step, readable by this user only."""
    tmp = path.with_name(path.name + ".new")
    tmp.unlink(missing_ok=True)
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="ascii") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(path)


def read_keys(data_dir: Path) -> tuple[str, ...]:
    path = data_dir / KEY_FILE
    if not path.exists():
        return ()
    return tuple(line.strip() for line in path.read_text(encoding="ascii").splitlines() if line.strip())


def keys(data_dir: Path, db_path: Path) -> tuple[str, ...]:
    """The data keys; at the first start (no database yet) a new one is made."""
    with _FIRST_KEY:
        found = read_keys(data_dir)
        if found:
            return found
        if db_path.exists():
            raise KeyMissing(str(data_dir / KEY_FILE))
        data_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        key = Fernet.generate_key().decode()
        write_private(data_dir / KEY_FILE, key + "\n")
        return (key,)


def add_keys(data_dir: Path, more: Iterable[str]) -> None:
    """Put further keys behind the own one, so data of another computer can be read here."""
    have = list(read_keys(data_dir))
    new = [k for k in more if k not in have]
    if new:
        write_private(data_dir / KEY_FILE, "\n".join(have + new) + "\n")


def password_hash(data_dir: Path) -> str:
    """The stored hash; "" while the app opens without a password. A damaged file is an error, never "no password"."""
    path = data_dir / PASSWORD_FILE
    if not path.exists():
        return ""
    return str(json.loads(path.read_text(encoding="ascii"))["hash"])


def set_password_hash(data_dir: Path, value: str) -> None:
    if value:
        write_private(data_dir / PASSWORD_FILE, json.dumps({"hash": value}) + "\n")
    else:
        (data_dir / PASSWORD_FILE).unlink(missing_ok=True)
