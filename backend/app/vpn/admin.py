"""Settings › VPN: who may connect, invitations with a QR code, blocking."""

import base64

from sqlalchemy import select

from .. import qrpay, roles
from ..commands import CommandError, Context, NotFound, command
from ..config import settings
from ..models import AdminUser
from ..schemas import ById, Empty, In, Name, Ok, Out
from . import core
from .models import VpnDevice

TAG = "vpn"


class DeviceOut(Out):
    id: int
    name: str
    user_id: int | None  # null: made on the command line
    user_name: str
    blocked: bool
    account_disabled: bool  # the account may not sign in: its accesses rest too
    account_without_role: bool  # it may do nothing: its accesses rest too
    last_seen_at: str | None
    created_at: str


class VpnOut(Out):
    set_up: bool  # the server runs with compose.vpn.yaml
    running: bool  # the VPN's container is there
    in_effect: bool  # the container has taken in the last change
    endpoint: str  # where the devices reach the VPN (host:port), as the QR codes name it
    local_only: bool  # that is this machine itself: no phone gets there
    admin_url: str
    devices: list[DeviceOut]


class InvitationOut(Out):
    id: int
    config: str  # the WireGuard configuration with the private key
    qr: str  # the same as a picture (data URL, PNG)
    filename: str


def _device(d: VpnDevice, user: AdminUser | None, seen: dict[str, str]) -> DeviceOut:
    return DeviceOut(id=d.id, name=d.name, user_id=d.user_id, user_name=(user.name or user.login) if user else "",
                     blocked=d.blocked, account_disabled=bool(user and user.disabled),
                     account_without_role=bool(user and not roles.parse(user.roles)),
                     last_seen_at=seen.get(d.public_key) or d.last_seen_at, created_at=d.created_at)


@command("vpn", "The club's VPN: whether it runs and has taken in the last change, and every access with its account "
         "and when it last connected.", input=Empty, output=VpnOut, method="GET", path="/vpn", tag=TAG)
def vpn(ctx: Context, _: Empty) -> VpnOut:
    cfg = settings()
    now, wanted, written = core.state(), "", True
    if cfg.vpn_dir is not None:
        try:
            wanted = core.apply()  # normally there already
        except OSError:
            written = False
    rows = ctx.session.execute(select(VpnDevice, AdminUser).outerjoin(AdminUser, AdminUser.id == VpnDevice.user_id)
                               .order_by(AdminUser.name, VpnDevice.name, VpnDevice.id))
    host = cfg.vpn_endpoint.rsplit(":", 1)[0]
    return VpnOut(set_up=cfg.vpn_dir is not None, running=now.running,
                  in_effect=written and core.in_effect(now, wanted), endpoint=cfg.vpn_endpoint,
                  local_only=host in ("", "localhost", "127.0.0.1"), admin_url=cfg.admin_url,
                  devices=[_device(d, user, now.seen) for d, user in rows])


def _out(invitation: core.Invitation) -> InvitationOut:
    picture = base64.b64encode(qrpay.png(invitation.conf)).decode()
    return InvitationOut(id=invitation.device.id, config=invitation.conf, qr=f"data:image/png;base64,{picture}",
                         filename=invitation.filename)


class InviteIn(In):
    user_id: int
    name: Name  # the phone or computer


@command("vpn_invite", "Give an account access to the VPN with one phone or computer. The answer holds the "
         "configuration as text and QR code; it is shown only now and stored nowhere.", input=InviteIn,
         output=InvitationOut, method="POST", path="/vpn/devices", tag=TAG)
def vpn_invite(ctx: Context, p: InviteIn) -> InvitationOut:
    core.require()
    if ctx.session.get(AdminUser, p.user_id) is None:
        raise NotFound()
    return _out(core.invite(ctx.session, p.name, p.user_id))


def _get(ctx: Context, device_id: int) -> VpnDevice:
    core.require()
    device = ctx.session.get(VpnDevice, device_id)
    if device is None:
        raise NotFound()
    return device


@command("vpn_renew", "A new QR code for an access (new phone, code lost). The one before stops working at once; "
         "a blocked access is let in again with the new code.", input=ById,
         output=InvitationOut, method="POST", path="/vpn/devices/{id}/renew", tag=TAG)
def vpn_renew(ctx: Context, p: ById) -> InvitationOut:
    device = _get(ctx, p.id)
    device.blocked = False  # it was the lost phone that was blocked, and its key is gone now
    return _out(core.give_key(ctx.session, device))


class DeviceUpdate(In):
    id: int
    blocked: bool | None = None
    user_id: int | None = None  # whose it is, for one made on the command line; afterwards it stays


@command("vpn_update", "Block an access or let it in again, or give one made on the command line its account, so "
         "that it rests and goes with it. A blocked one is cut off within seconds, also "
         "in the middle of a connection; its QR code works again once it is let in.", input=DeviceUpdate, output=Ok,
         method="PATCH", path="/vpn/devices/{id}", tag=TAG)
def vpn_update(ctx: Context, p: DeviceUpdate) -> Ok:
    device = _get(ctx, p.id)
    if p.blocked and not device.blocked:
        device.last_seen_at = core.state().seen.get(device.public_key) or device.last_seen_at
    if p.blocked is not None:
        device.blocked = p.blocked
    if p.user_id is not None and p.user_id != device.user_id:
        if device.user_id is not None:
            raise CommandError("vpn_has_account", 409)
        if ctx.session.get(AdminUser, p.user_id) is None:
            raise NotFound()
        device.user_id = p.user_id
    return Ok()


@command("vpn_delete", "Delete an access for good; its QR code never works again.", input=ById, output=Ok,
         method="DELETE", path="/vpn/devices/{id}", tag=TAG)
def vpn_delete(ctx: Context, p: ById) -> Ok:
    ctx.session.delete(_get(ctx, p.id))
    return Ok()
