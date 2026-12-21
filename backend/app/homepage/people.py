"""Search as you type for people on photos and contacts of dates: today's members by name (no contact or bank data),
with their groups and whether they agreed to photos on the website. The answer has the shape of the member search,
so the web app's member picker shows it."""

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..dates import today
from ..members import group_current, member_current
from ..models import Member, MemberGroup, SportGroup
from ..schemas import Out
from . import consent


class Person(Out):
    id: int
    first_name: str
    last_name: str
    member_no: str | None = None  # not shown here; the picker's shape
    city: str = ""
    groups: str  # the person's groups, to tell people of the same name apart
    consent: str  # yes | no | missing: photos on the website


class People(Out):
    items: list[Person]


def search(s: Session, q: str, limit: int, group_ids: set[int] | None = None) -> People:
    """With `group_ids` (a coach's link): only members of those groups."""
    words = [w for w in q.replace(",", " ").split() if w]
    if not words:
        return People(items=[])
    day = today().isoformat()
    query = select(Member).where(member_current(day), Member.archived_on.is_(None))  # never an archived member
    if group_ids is not None:
        query = query.where(Member.id.in_(select(MemberGroup.member_id).where(MemberGroup.group_id.in_(group_ids),
                                                                              group_current(day))))
    for w in words:
        pattern = func.vh_fold(f"%{w.replace('%', '').replace('_', '')}%")
        query = query.where(or_(func.vh_fold(Member.first_name).like(pattern),
                                func.vh_fold(Member.last_name).like(pattern)))
    hits = list(s.scalars(query.order_by(Member.last_name.collate("vh_fold"),
                                         Member.first_name.collate("vh_fold")).limit(limit)))
    groups: dict[int, list[str]] = {}
    if hits:
        rows = s.execute(select(MemberGroup.member_id, SportGroup.id, SportGroup.name).join(SportGroup)
                         .where(MemberGroup.member_id.in_([m.id for m in hits]), group_current(day))
                         .order_by(SportGroup.name))
        for mid, gid, name in rows.all():
            if group_ids is None or gid in group_ids:
                groups.setdefault(mid, []).append(name)
    states = consent.website_consent(s, {m.id for m in hits})
    return People(items=[Person(id=m.id, first_name=m.first_name, last_name=m.last_name,
                                groups=", ".join(groups.get(m.id, [])), consent=states.get(m.id, "missing"))
                         for m in hits])


def group_sizes(s: Session) -> dict[int, int]:
    day = today().isoformat()
    return {g: n for g, n in s.execute(select(MemberGroup.group_id, func.count(func.distinct(MemberGroup.member_id)))
                                       .join(Member).where(group_current(day), member_current(day))
                                       .group_by(MemberGroup.group_id)).all()}
