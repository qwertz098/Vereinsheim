"""Demo mode in effect: nothing leaves the server, and visitors cannot take the demo away from each other.

- `active()`: the server runs as the public demo (VH_DEMO=1), or the demo club is being built in this thread (also
  from the command line). Code that would send something asks it: messages are marked "would be sent" instead of
  going out, the SMTP test, Stalwart and the Git push refuse.
- `serving()`: the public demo answers visitors (not while it builds its club): accounts, sign-in, the club's name
  and logo, new personal links and real bank data are refused (`refuse`, `check_iban`).
- `building()`: the demo club is being built aside; the live database and the background worker must not be touched
  (db.session and worker.create raise).
- `install()` adds a Python audit hook that refuses every network connection, name lookup and datagram to anything
  but this machine, and starting other programs, so a way out that a later module adds cannot slip through either.
"""

import ipaddress
import json
import logging
import sqlite3
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from . import sqlitefile
from .config import settings

log = logging.getLogger("vereinsheim")
_local = threading.local()
_installed = False
_enforce = False
MARKER = "demo"  # stored setting: this database holds the demo club (demo.marker)
LOCAL_NAMES = frozenset({"", "localhost", "localhost.localdomain"})

# Invented IBANs of the demo club: bank code 00000000 (German bank codes begin with their clearing area 1–8), valid
# check digits. They may still coincide with a real account somewhere; the demo sends no file to any bank anyway.
TEST_IBANS = (
    "DE82000000001000000011", "DE55000000001000000012", "DE28000000001000000013", "DE98000000001000000014",
    "DE71000000001000000015", "DE44000000001000000016", "DE17000000001000000017", "DE87000000001000000018",
    "DE60000000001000000019", "DE33000000001000000020", "DE06000000001000000021", "DE76000000001000000022",
    "DE49000000001000000023", "DE22000000001000000024",
)

# Commands a visitor of the public demo may not use: accounts and sign-in (one visitor could lock out the others), the
# club's name and logo and new public links (the demo's domain must not become a phishing page), backups that
# restore or hand out files (disk, and they would leave the demo's data on someone's machine as real-looking files).
REFUSED = frozenset({
    "admin_user_create", "admin_user_update", "admin_user_delete", "api_token_create", "api_token_delete",
    "join_link_create", "consent_links_create", "cancel_link_create", "coach_link_create",
    "memberarea_link", "memberarea_invite", "memberarea_block",
    "training_feedback_link", "coach_training_feedback_link",
    "mail_mailbox_link", "mail_mailbox_create",
    "mail_mailbox_password", "mail_server_setup", "mail_connect",
    "docs_link_connect", "docs_link_update", "docs_link_run", "docs_link_disconnect",
    "backup_restore", "backup_download_prepare", "backup_download_get", "backup_key_set", "backup_ssh_key_create",
    "backup_settings_update", "backup_push", "backup_repo_test", "backup_run", "backup_test", "backup_files_update",
})
LOOK_FIELDS = frozenset({"name", "short_name", "logo", "icon"})  # colours may change, the identity may not
# the website's design: layout, fonts and pictures may change; own CSS and the texts over the start picture and in
# search results could make the demo's domain pass for someone else's site
DESIGN_FIELDS = frozenset({"custom_css", "hero_title", "hero_text", "description"})


class Blocked(ConnectionRefusedError):
    """A connection or program the demo does not allow."""


def active() -> bool:
    return building() or settings().demo


def building() -> bool:
    return bool(getattr(_local, "building", False))


def serving() -> bool:
    return settings().demo and not building()


@contextmanager
def seeding() -> Iterator[None]:
    """Demo behaviour for this thread while the demo club is built aside, whatever VH_DEMO says."""
    before = building()
    _local.building = True
    try:
        yield
    finally:
        _local.building = before


def refused(name: str, fields: Any) -> bool:
    """Whether a visitor of the demo may not run command `name` with the given input fields."""
    if not serving():
        return False
    if name in REFUSED:
        return True
    if name == "club_look_update":
        return bool(LOOK_FIELDS & set(fields))
    if name == "homepage_design_update":
        return bool(DESIGN_FIELDS & set(fields))
    if name == "me_update":  # the language switch only
        return bool(set(fields) - {"language"})
    return False


def iban_allowed(value: str) -> bool:
    """In the demo only the invented IBANs: nobody may leave real bank data in a public demo."""
    return not serving() or not value or value in TEST_IBANS


def _is_local(host: Any) -> bool:
    if host is None:
        return True
    if isinstance(host, bytes):
        host = host.decode(errors="replace")
    if not isinstance(host, str):
        return False
    name = host.strip("[]").split("%")[0].lower()
    if name in LOCAL_NAMES:
        return True
    try:
        addr = ipaddress.ip_address(name)
    except ValueError:
        return False
    return addr.is_loopback or addr.is_unspecified


def _address_host(address: Any) -> Any:
    if isinstance(address, tuple) and address:
        return address[0]
    if isinstance(address, str | bytes):  # a Unix socket path: this machine
        return None
    return address


_NETWORK_ADDRESS = {"socket.connect": 1, "socket.sendto": 1, "socket.sendmsg": 1}
_NAMES = {"socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr"}
_PROGRAMS = {"subprocess.Popen", "os.exec", "os.posix_spawn", "os.spawn", "os.system", "os.fork", "os.forkpty"}


def _hook(event: str, args: tuple[Any, ...]) -> None:
    if not _enforce:
        return
    if event in _NETWORK_ADDRESS:
        index = _NETWORK_ADDRESS[event]
        address = args[index] if len(args) > index else None
        if address is not None and not _is_local(_address_host(address)):
            raise Blocked("demo mode: no connections leave the server")
    elif event in _NAMES:
        if not _is_local(args[0] if args else None):
            raise Blocked("demo mode: no connections leave the server")
    elif event == "socket.getnameinfo":
        if not _is_local(_address_host(args[0] if args else None)):
            raise Blocked("demo mode: no connections leave the server")
    elif event in _PROGRAMS:
        raise Blocked("demo mode: no other programs are started")


def drop_outdated(path: Path) -> None:
    """The demo server's club is invented and made anew every night: one that an earlier development state made
    (migrations.gaps) goes at the start instead of stopping the server. Any other database stays (and is refused)."""
    from . import migrations

    if not path.exists() or not migrations.gaps(path):
        return
    conn = sqlite3.connect(sqlitefile.uri(path, "mode=rw"), uri=True)
    try:
        row = conn.execute("SELECT value FROM setting WHERE key = ?", (MARKER,)).fetchone()
    except sqlite3.DatabaseError:
        return
    finally:
        conn.close()
    if row is not None and json.loads(row[0]).get("kind", "demo") == "demo":
        log.warning("the demo club was made by an earlier version: it is made anew")
        for suffix in ("", "-wal", "-shm"):
            path.with_name(path.name + suffix).unlink(missing_ok=True)


def install() -> None:
    """Refuse outgoing connections and other programs from now on (demo server, demo command line)."""
    global _installed, _enforce
    if not _installed:
        sys.addaudithook(_hook)
        _installed = True
    _enforce = True
