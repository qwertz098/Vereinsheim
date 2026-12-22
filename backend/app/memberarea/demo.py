"""The members' area of the demo club: switched on, with one parent's access (the member with most children under 18).
In the public demo the sign-in page opens it with a button (`signin.my_demo`), since nothing is sent there and nobody
chooses a password."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..commands import Context, run
from . import access
from .models import MaAccount


def seed(ctx: Context, lang: str) -> None:
    s = ctx.session
    run(ctx, "club_modules_update", {"memberarea": True})
    club = access.Club(s)
    parents = [h for h in club.holders() if h.member is not None and h.me is not None and h.children]
    if parents:
        access.account_for(s, club, max(parents, key=lambda h: len(h.children)))


def demo_account(s: Session) -> MaAccount | None:
    """The first account that is not blocked: the one made by `seed`."""
    return s.scalar(select(MaAccount).where(MaAccount.disabled.is_(False)).order_by(MaAccount.id).limit(1))
