"""Keys, the container's file and its state, and inviting. See the package's text for how the parts work together."""

import base64
import hashlib
import logging
import os
import re
import sqlite3
import threading
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from anyascii import anyascii
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
from pydantic import BaseModel
from sqlalchemy import event, select
from sqlalchemy.orm import Session

from .. import crypto, db, roles
from .. import settings as club_settings
from ..commands import CommandError
from ..config import settings
from ..models import AdminUser
from .models import VpnDevice

log = logging.getLogger("vereinsheim.vpn")
KEY = "vpn"
ALIVE_SECONDS = 60  # the container writes its state every ten seconds
_lock = threading.Lock()


class VpnConfig(BaseModel):
    """The server's own key (stored under "vpn"), made with the first access. It is part of the backup, so the QR codes
    handed out also fit a new server."""

    server_key_enc: str = ""


# --- keys ------------------------------------------------------------------------------------------------------------

def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode()


def public_key(private: str) -> str:
    key = X25519PrivateKey.from_private_bytes(base64.b64decode(private))
    return _b64(key.public_key().public_bytes_raw())


def new_key() -> str:
    return _b64(X25519PrivateKey.generate().private_bytes_raw())


def _server_key(s: Session) -> str:
    """"" while there is none (no access was ever made)."""
    try:
        return crypto.decrypt(club_settings.load(s, KEY, VpnConfig).server_key_enc)
    except crypto.InvalidToken as exc:
        raise CommandError("vpn_key_unreadable", 409) from exc


# --- what the container reads ----------------------------------------------------------------------------------------

def _folder() -> Path | None:
    return settings().vpn_dir


def address(number: int) -> str:
    return f"{settings().vpn_clients}.{number}"


def rests(disabled: bool, held_roles: str) -> bool:
    """An account's accesses rest while it is disabled or has no role: whoever left the board keeps no way in."""
    return disabled or not roles.parse(held_roles)


def _conf(s: Session) -> str:
    """The server's side for `wg syncconf`: everyone who may connect now. An access rests with its account."""
    server = _server_key(s)
    if not server:
        return ""
    rows = s.execute(
        select(VpnDevice, AdminUser).outerjoin(AdminUser, AdminUser.id == VpnDevice.user_id)
        .where(VpnDevice.blocked.is_(False)).order_by(VpnDevice.number))
    peers = [f"\n[Peer]\nPublicKey = {d.public_key}\nAllowedIPs = {address(d.number)}/32\n" for d, user in rows
             if user is None or not rests(user.disabled, user.roles)]
    return f"[Interface]\nPrivateKey = {server}\nListenPort = 51820\n" + "".join(peers)


def apply() -> str:
    """Write the container's file if it changed; returns what it holds. The newest state wins: it is read under the
    lock. A failure is logged and tried again whenever the page is opened and at the next change or start."""
    folder = _folder()
    if folder is None:
        return ""
    with _lock:
        with db.session() as s:
            text = _conf(s)
        path = folder / "config" / "wg0.conf"
        if text and (not path.exists() or path.read_text() != text):
            new = path.with_suffix(".new")
            # readable for the folder's group: the container (vpn/Dockerfile)
            with open(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o640), "w") as f:
                f.write(text)
            new.replace(path)
    return text


def try_apply() -> None:
    try:
        apply()
    except (OSError, CommandError) as exc:
        log.error("the VPN's file could not be written, so the last change is not in effect: %s", exc)


# Whatever changes an access or an account, wherever it is done: the file follows once it is committed.
@event.listens_for(Session, "after_flush")
def _note_change(s: Session, _flush: object) -> None:
    if _folder() is not None and any(isinstance(x, VpnDevice | AdminUser) for x in (*s.new, *s.dirty, *s.deleted)):
        s.info["vpn_changed"] = True


@event.listens_for(Session, "after_commit")
def _follow_change(s: Session) -> None:
    if s.info.pop("vpn_changed", False):
        try_apply()


@event.listens_for(Session, "after_rollback")
def _forget_change(s: Session) -> None:
    s.info.pop("vpn_changed", None)


# --- what the container says -----------------------------------------------------------------------------------------

@dataclass
class State:
    running: bool = False
    conf: str = ""  # SHA-256 of the file in effect
    seen: dict[str, str] = field(default_factory=dict)  # public key -> when last here (ISO 8601)


def state() -> State:
    folder = _folder()
    """What the container wrote. Whatever stands in its file, the page opens and an access can be blocked: a line
    that says nothing readable is left out."""
    try:
        lines = (folder / "state" / "status").read_text(errors="replace").splitlines() if folder else []
    except OSError:
        lines = []
    out = State()
    for line in lines:
        match line.split():
            case ["at", at] if at.isascii() and at.isdigit():
                out.running = abs(time.time() - int(at)) < ALIVE_SECONDS
            case ["conf", conf]:
                out.conf = conf
            case ["peer", key, at] if at.isascii() and at.isdigit() and int(at):
                try:
                    out.seen[key] = datetime.fromtimestamp(int(at), UTC).isoformat()
                except (OverflowError, OSError, ValueError):  # no time a computer knows
                    continue
    return out


def in_effect(now: State, text: str) -> bool:
    return now.running and (not text or now.conf == hashlib.sha256(text.encode()).hexdigest())


# --- inviting --------------------------------------------------------------------------------------------------------

@dataclass
class Invitation:
    """The other side: shown once, kept nowhere."""

    device: VpnDevice
    conf: str
    filename: str


def require() -> None:
    if _folder() is None:
        raise CommandError("vpn_not_set_up", 409)


def _tunnel_name(s: Session) -> str:
    """WireGuard names a tunnel after its file: at most 15 letters, digits and hyphens."""
    look = club_settings.load(s, "look", club_settings.ClubLook)
    return re.sub(r"[^a-z0-9]+", "-", anyascii(look.short_name or look.name).lower())[:15].strip("-") or "vereinsheim"


def give_key(s: Session, device: VpnDevice) -> Invitation:
    """A new key pair for this access; one it had before stops working."""
    server = _server_key(s)
    if not server:
        server = new_key()
        club_settings.store(s, KEY, VpnConfig(server_key_enc=crypto.encrypt(server)))
    private = new_key()
    device.public_key = public_key(private)
    device.last_seen_at = None
    s.add(device)
    s.flush()
    # Only the server itself goes through the tunnel: the phone's other traffic stays on its own way
    conf = (f"[Interface]\nPrivateKey = {private}\nAddress = {address(device.number)}/32\nDNS = {address(1)}\n"
            f"MTU = 1280\n\n[Peer]\nPublicKey = {public_key(server)}\nAllowedIPs = {address(1)}/32\n"
            f"Endpoint = {settings().vpn_endpoint}\n")
    return Invitation(device, conf, f"{_tunnel_name(s)}.conf")


def invite(s: Session, name: str, user_id: int | None) -> Invitation:
    require()
    used = set(s.scalars(select(VpnDevice.number)))
    number = next((n for n in range(2, 255) if n not in used), None)
    if number is None:
        raise CommandError("vpn_full", 409)
    return give_key(s, VpnDevice(user_id=user_id, name=name, number=number))


# --- restoring a backup ----------------------------------------------------------------------------------------------

def carry_over(live: sqlite3.Connection, new: sqlite3.Connection) -> None:
    """The VPN is this server's own: a restored database gets the accesses as they are now, so nobody is shut out and
    who was blocked stays blocked; so does an access that rests with its account, if the backup's account is still in
    use (somebody who left the board since). Accesses of accounts the backup does not have go. A server without any
    access takes the backup's (a new server after a loss)."""
    rows = live.execute("SELECT d.name, d.public_key, d.number, d.blocked, d.last_seen_at, d.created_at, d.user_id, "
                        "u.login, u.disabled, u.roles FROM vpn_device d "
                        "LEFT JOIN admin_user u ON u.id = d.user_id").fetchall()
    if not rows:
        return
    new.execute("DELETE FROM vpn_device")
    new.execute("DELETE FROM setting WHERE key = ?", (KEY,))
    new.execute("INSERT INTO setting (key, value) VALUES (?, ?)",
                live.execute("SELECT key, value FROM setting WHERE key = ?", (KEY,)).fetchone())
    for name, key, number, blocked, seen, created, user_id, login, disabled, held in rows:
        owner = None
        if user_id:
            owner = new.execute("SELECT id, disabled, roles FROM admin_user WHERE login = ?", (login,)).fetchone()
            if not owner:
                continue
            blocked = blocked or (rests(disabled, held) and not rests(*owner[1:]))
        new.execute("INSERT INTO vpn_device (name, public_key, number, blocked, last_seen_at, created_at, user_id) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)", (name, key, number, int(blocked), seen, created,
                                                     owner[0] if owner else None))
