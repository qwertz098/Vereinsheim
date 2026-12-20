"""Command line for the operator, run inside the container:

    docker compose exec app python -m app.cli set-password <login>

set-password  give an administrator a new password (asked twice, not echoed); ends their sign-ins. The way back in
              when the only administrator forgot theirs.
rotate-key    after putting a new key first in VH_DATA_KEY (the old one behind it, comma-separated): encrypt every
              IBAN, application, stored password and encrypted file again with the new key. Then the old key can be
              removed.
"""

import getpass
import sys

from sqlalchemy import select

from . import auth, crypto, db
from .commands import CommandError
from .config import ConfigError, settings
from .models import AdminUser


def set_password(login: str) -> int:
    db.open_db(settings().db_path)
    with db.session(write=True) as s:
        user = s.scalar(select(AdminUser).where(AdminUser.login == login))
        if user is None:
            print(f"No administrator '{login}'.", file=sys.stderr)
            return 1
        password = getpass.getpass("New password: ")
        if password != getpass.getpass("Repeat: "):
            print("The two entries differ; nothing changed.", file=sys.stderr)
            return 1
        try:
            auth.check_new_password(password)
        except CommandError as exc:
            print(exc, file=sys.stderr)
            return 1
        user.password_hash = auth.hash_password(password)
        user.disabled = False
        auth.end_sessions(s, user.id)
    print(f"New password set for '{login}'; the account is enabled.")
    return 0


def rotate_key() -> int:
    from . import filestore
    from .models import Application, Member, StoredFile

    db.open_db(settings().db_path)
    count = files = 0
    with db.session(write=True) as s:
        for m in s.scalars(select(Member).where(Member.iban_enc != "")):
            m.iban_enc = crypto.reencrypt(m.iban_enc)
            count += 1
        for a in s.scalars(select(Application)):
            a.data_enc = crypto.reencrypt(a.data_enc)
            count += 1
        for row in s.scalars(select(StoredFile).where(StoredFile.encrypted.is_(True))):
            store = filestore.store_of(row)
            store.rewrite(row, store.read(row))
            files += 1
        from . import messages

        count += messages.reencrypt_settings(s)
    print(f"{count} IBANs, applications and passwords and {files} files encrypted with the first key of VH_DATA_KEY. "
          "The other keys can be removed now.")
    return 0


def main(argv: list[str]) -> int:
    try:
        if len(argv) == 2 and argv[0] == "set-password":
            return set_password(argv[1])
        if argv == ["rotate-key"]:
            return rotate_key()
    except ConfigError as exc:
        print(exc, file=sys.stderr)
        return 2
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
