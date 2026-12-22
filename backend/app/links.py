"""Personal links: a random token in an address that lets one person do one thing without an account (sign up as a
new member, confirm consents, later keep an attendance list). Only the SHA-256 of the token is stored; the token
itself is shown once, when the link is made.

Every public handler resolves its token with `resolve`: it checks kind, expiry, use and revocation the same way
everywhere, counts failed guesses per client address (a wrong token answers like an unknown one), and names the
actor for the audit log ("link:<kind>:<id>").
"""

import ipaddress
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated

from pydantic import StringConstraints
from sqlalchemy import select
from sqlalchemy.orm import Session

from .auth import THROTTLE, token_hash
from .commands import CommandError
from .config import settings
from .models import PersonalLink, utcnow
from .schemas import In

# Failed link guesses per address (an IPv6 /64) in 15 minutes; generous, because a club's members share few addresses
# (a gym's Wi-Fi). A valid token always gets through: 43 random characters cannot be guessed, so a stranger who
# fills the limit cannot lock out the others behind the same address.
GUESS_LIMIT = 60


class TokenIn(In):
    """The body of every public link request: the token from the address's fragment."""

    token: Annotated[str, StringConstraints(min_length=20, max_length=100)]


@dataclass(frozen=True)
class Made:
    link: PersonalLink
    token: str


def make(s: Session, kind: str, *, member_id: int | None = None, group_id: int | None = None, label: str = "",
         days: int | None = None, expires_at: str | None = None, single_use: bool = True) -> Made:
    """A new link; it ends `days` from now, or at `expires_at` (a stored UTC timestamp)."""
    if settings().local:  # the desktop app: nobody outside could open it
        raise CommandError("needs_server", 409)
    token = secrets.token_urlsafe(32)
    expires = (datetime.now(UTC) + timedelta(days=days)).replace(microsecond=0).isoformat() if days else expires_at
    link = PersonalLink(kind=kind, token_hash=token_hash(token), member_id=member_id, group_id=group_id, label=label,
                        expires_at=expires, single_use=single_use)
    s.add(link)
    s.flush()
    return Made(link, token)


def _guess_key(client_ip: str) -> str:
    try:
        address = ipaddress.ip_address(client_ip)
    except ValueError:
        return f"link-ip:{client_ip}"
    if address.version == 6:
        return f"link-ip:{ipaddress.ip_network(f'{address}/64', strict=False)}"
    return f"link-ip:{address}"


def usable(link: PersonalLink | None, kind: str) -> bool:
    return not (link is None or link.kind != kind or link.revoked_at is not None or (link.single_use and link.used_at)
                or (link.expires_at is not None and link.expires_at < utcnow()))


def find(s: Session, token: str) -> PersonalLink | None:
    return s.scalar(select(PersonalLink).where(PersonalLink.token_hash == token_hash(token)))


def resolve(s: Session, kind: str, token: str, client_ip: str) -> PersonalLink:
    """The link for `token`, or CommandError 404 `link_invalid` (unknown, other kind, expired, used, revoked); 429
    when this address has guessed wrong too often."""
    link = find(s, token)
    if usable(link, kind):
        return link  # type: ignore[return-value]
    key = _guess_key(client_ip)
    wait = THROTTLE.attempt({key: GUESS_LIMIT})
    if wait:
        raise CommandError("too_many_attempts", 429, (wait + 59) // 60, retry_after=wait)
    raise CommandError("link_invalid", 404)


def use(link: PersonalLink) -> None:
    link.used_at = utcnow()


def revoke(link: PersonalLink) -> None:
    """Stop a link that has not been used (a used one stays "used")."""
    if link.used_at is None and link.revoked_at is None:
        link.revoked_at = utcnow()


def revoke_open(s: Session, kind: str, member_ids: list[int]) -> None:
    """Stop the open links of `kind` of these members (a new link replaces them)."""
    for link in s.scalars(select(PersonalLink).where(
            PersonalLink.kind == kind, PersonalLink.member_id.in_(member_ids), PersonalLink.used_at.is_(None),
            PersonalLink.revoked_at.is_(None))):
        link.revoked_at = utcnow()


def actor(link: PersonalLink) -> str:
    return f"link:{link.kind}:{link.id}"
