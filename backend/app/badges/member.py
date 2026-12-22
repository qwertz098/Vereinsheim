"""The Sports Badge page of the members' area (module "memberarea", part "badges"): one's own points, or one's
child's, what is still missing this year, how long the swimming counts, and the badges gained so far."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..commands import Context, command
from ..dates import today
from ..memberarea import access
from ..models import Member
from ..schemas import In
from . import core
from .models import BdgAward, BdgResult, BdgSwim


@access.part(core.MODULE)
def _has_entries(s: Session, m: Member) -> bool:
    return any(s.scalar(select(t.id).where(t.member_id == m.id).limit(1)) is not None
               for t in (BdgResult, BdgSwim, BdgAward))


class MyBadgesIn(In):
    member_id: int
    year: core.Year | None = None


@command("my_badges", "The Sports Badge of a person the signed-in one may see (themselves, or their child under 18) in "
         "a year (default: this one).", input=MyBadgesIn, output=core.Standing, method="GET",
         path="/public/my/badges/{member_id}", access="member", tag=core.TAG)
def my_badges(ctx: Context, p: MyBadgesIn) -> core.Standing:
    s = core.require(ctx)
    return core.standing(s, access.viewer(ctx).person(p.member_id), p.year or today().year)
