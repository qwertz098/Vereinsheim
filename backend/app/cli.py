"""Command line for the operator, run inside the container:

    docker compose exec app python -m app.cli set-password <login>

set-password  give an administrator a new password (asked twice, not echoed); ends their sign-ins. The way back in
              when the only administrator forgot theirs.
rotate-key    after putting a new key first in VH_DATA_KEY (the old one behind it, comma-separated): encrypt every
              IBAN, application, stored password, backup secret and encrypted file again with the new key. Then the
              old key can be removed.
backup        make a backup into the backup folder now (with the backup key set in the app), test and clean up.
restore <file> [--replace]
              restore a backup file (.vhbak, or an unencrypted .tar.gz). Into an empty data folder as it is; over
              existing data only with --replace, which first makes a backup of the current state. Stop the app
              first (docker compose stop app; then docker compose run --rm app python -m app.cli restore …).
              The backup key is asked for (or taken from VH_BACKUP_PASSPHRASE).
export-documents <file.zip> [de|en]
              write all documents (applications, receipts, minutes, SEPA files …) decrypted into a zip, with names
              people can read. The file is NOT encrypted; keep it safe. Works while the app runs.
vpn-invite <name> [login]
              the first access to the VPN (compose.vpn.yaml), before anybody reaches the administration: shows the QR
              code for the WireGuard app here. All others are invited in the app (Settings › VPN).
test-restore <file>
              check that a backup decrypts, is complete and its database opens; changes nothing.
"""

import getpass
import os
import sys
from pathlib import Path

from pydantic import TypeAdapter, ValidationError
from sqlalchemy import select

from . import auth, crypto, db
from .commands import CommandError
from .config import ConfigError, settings
from .i18n import message
from .migrations import SchemaError
from .models import AdminUser, AuditLog
from .vpn import core as vpn  # its file follows a changed account (set-password enables one)


def set_password(login: str) -> int:
    db.open_db(settings().db_path)
    query = select(AdminUser).where(AdminUser.login == login)
    with db.session() as s:
        if s.scalar(query) is None:
            print(f"No administrator '{login}'.", file=sys.stderr)
            return 1
    # Ask outside a write transaction: while someone types, the running app must still be able to write.
    password = getpass.getpass("New password: ")
    if password != getpass.getpass("Repeat: "):
        print("The two entries differ; nothing changed.", file=sys.stderr)
        return 1
    try:
        auth.check_new_password(password)
    except CommandError as exc:
        print(exc, file=sys.stderr)
        return 1
    with db.session(write=True) as s:
        user = s.scalar(query)
        if user is None:  # deleted while the password was typed
            print(f"No administrator '{login}'.", file=sys.stderr)
            return 1
        user.password_hash = auth.hash_password(password)
        user.disabled = False
        auth.end_sessions(s, user.id)
    print(f"New password set for '{login}'; the account is enabled.")
    return 0


def rotate_key() -> int:
    from . import keyrotation

    db.open_db(settings().db_path)
    done = keyrotation.rotate()
    print(f"{done.values} IBANs, applications, passwords and backup secrets and {done.files} files encrypted with the "
          "first key of VH_DATA_KEY.")
    if done.unreadable:
        print(f"{done.unreadable} values or files cannot be read with any key in VH_DATA_KEY and stay as they are. "
              "Keep the other keys, and add the missing one behind them if you still have it.")
        return 1
    print("The other keys can be removed now.")
    return 0


def _passphrase(path: Path) -> str | None:
    from . import backupfile

    if not backupfile.is_encrypted(path):
        return None
    return os.environ.get("VH_BACKUP_PASSPHRASE") or getpass.getpass("Backup key: ")


def make_backup() -> int:
    from . import backup

    db.open_db(settings().db_path)
    result = backup.start_job("backup", lambda: backup.run_backup("manual", push=True), wait=True)
    print(message(result.code, "en", *result.args))
    return 0 if result.ok else 1


def export_documents(file: str, lang: str) -> int:
    from . import backup

    out = Path(file).resolve()
    if out.exists():
        print(f"{file} exists already.", file=sys.stderr)
        return 1
    if not out.parent.is_dir():
        print(f"There is no folder {out.parent}.", file=sys.stderr)
        return 1
    db.open_db(settings().db_path)
    with db.session(write=True) as s:  # like the download in the app
        s.add(AuditLog(actor="cli", command="backup_download_documents", detail='{"fields": []}'))
    result = backup.start_job("download", lambda: backup.write_documents(out, lang), wait=True)
    print(message(result.code, lang, *result.args))
    return 0 if result.ok else 1


def vpn_invite(name: str, login: str) -> int:
    from . import qrpay
    from .schemas import Name

    try:
        name = TypeAdapter(Name).validate_python(name.strip())
    except ValidationError:
        print("The name needs 1 to 200 characters in one line.", file=sys.stderr)
        return 1
    db.open_db(settings().db_path)
    with db.session(write=True) as s:
        user = s.scalar(select(AdminUser).where(AdminUser.login == login)) if login else None
        if login and user is None:
            print(f"No administrator '{login}'.", file=sys.stderr)
            return 1
        invitation = vpn.invite(s, name, user.id if user else None)
        s.add(AuditLog(actor="cli", command="vpn_invite", target=str(invitation.device.id),
                       detail='{"fields": ["name"]}'))
    # two rows of the code per line, always black on white, whatever the terminal's colours are
    rows = [[False] * 4 + row + [False] * 4 for row in qrpay.matrix(invitation.conf)]
    empty = [False] * len(rows[0])
    rows = [empty] * 4 + rows + [empty] * (4 + len(rows) % 2)
    for upper, lower in zip(rows[::2], rows[1::2], strict=True):
        print("\033[30;107m" + "".join(" ▄▀█"[2 * a + b] for a, b in zip(upper, lower, strict=True)) + "\033[0m")
    print("Scan this with the WireGuard app (Add a tunnel › From QR code). For a computer, save this as a .conf file "
          "and import it there:\n")
    print(invitation.conf)
    print("It is shown only now. Whoever has it gets into the VPN.")
    if settings().admin_url:
        print(f"Then switch the VPN on and open {settings().admin_url}")
    return 0


def test_restore(file: str) -> int:
    from . import backup

    path = Path(file)
    result = backup.test_restore(path, _passphrase(path), require_encrypted=False)
    print(message(result["code"], "en", *result["args"]))
    return 0 if result["ok"] else 1


def restore(file: str, replace: bool) -> int:
    from . import backup
    from .backupfile import BackupFileError

    cfg = settings()
    path = Path(file).resolve()
    if not path.is_file():
        print(f"No file {file}.", file=sys.stderr)
        return 1
    exists = cfg.db_path.exists()
    if exists and not replace:
        print(f"There is data in {cfg.data_dir} already. Add --replace to replace it (a backup of it is made "
              "first).", file=sys.stderr)
        return 1
    passphrase = _passphrase(path)
    before = None
    if exists:
        db.open_db(cfg.db_path)
        with db.session() as s:
            stored = backup.load_config(s).key_enc
        try:
            before = crypto.decrypt(stored) if stored else passphrase
        except crypto.InvalidToken:
            print("VH_DATA_KEY does not fit the current data (the stored backup key cannot be read).",
                  file=sys.stderr)
            return 2
        if not before:
            before = getpass.getpass("Backup key for the backup of the current state: ")
    try:
        with backup._folder_lock():
            done = backup.restore(path, passphrase, before, require_encrypted=False)
    except (BackupFileError, CommandError) as exc:
        print(message(exc.code, "en", *getattr(exc, "args_", ())), file=sys.stderr)
        return 1
    if done.before:
        print(f"The state before is kept as {done.before} in {backup.folder()}.")
    print(f"Restored {path.name} (made {done.manifest.created_at}, Vereinsheim {done.manifest.app_version}).")
    if done.data_key_fits is False:
        print("WARNING: VH_DATA_KEY does not fit this backup. Put the data key of the installation it comes from "
              "into .env, else IBANs and encrypted files cannot be read.", file=sys.stderr)
        return 3
    return 0


def main(argv: list[str]) -> int:
    try:
        if len(argv) == 2 and argv[0] == "set-password":
            return set_password(argv[1])
        if argv == ["rotate-key"]:
            return rotate_key()
        if argv == ["backup"]:
            return make_backup()
        if len(argv) in (2, 3) and argv[0] == "export-documents" and argv[2:] in ([], ["de"], ["en"]):
            return export_documents(argv[1], "".join(argv[2:]) or "en")
        if len(argv) in (2, 3) and argv[0] == "vpn-invite":
            return vpn_invite(argv[1], "".join(argv[2:]))
        if len(argv) == 2 and argv[0] == "test-restore":
            return test_restore(argv[1])
        if len(argv) in (2, 3) and argv[0] == "restore" and argv[2:] in ([], ["--replace"]):
            return restore(argv[1], replace=argv[2:] == ["--replace"])
    except (ConfigError, SchemaError, CommandError) as exc:
        print(exc, file=sys.stderr)
        return 2
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
