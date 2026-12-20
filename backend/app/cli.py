"""Command line for the operator, run inside the container:

    docker compose exec app python -m app.cli set-password <login>

set-password  give an administrator a new password (asked twice, not echoed); ends their sign-ins. The way back in
              when the only administrator forgot theirs.
"""

import getpass
import sys

from sqlalchemy import select

from . import auth, db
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


def main(argv: list[str]) -> int:
    try:
        if len(argv) == 2 and argv[0] == "set-password":
            return set_password(argv[1])
    except ConfigError as exc:
        print(exc, file=sys.stderr)
        return 2
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
