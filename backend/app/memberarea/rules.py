"""Pure rules of the members' area (tested without a database): who may sign in, and whose data they see.

- A member sees their own data from the age the club set (`min_age`); without a birth date they count as grown up.
- A parent sees a child until the day before the child's 18th birthday. A child without a birth date is never shown
  to anybody else: nobody can tell whether they are a minor.
- Who is a parent: a contact of the kind "guardian" of the child, or the grown-up member who pays for the family.
- The same parent stands in the contacts of each of their children. Two such contacts are one person when their names
  agree and also their e-mail address or the children's family; the name alone is not enough (two Anna Müllers), nor
  is the address (parents who share one mailbox keep an account each).
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

from ..dates import age_on
from ..db import fold

ADULT = 18


@dataclass(frozen=True)
class Guardian:
    """A guardian contact of one child."""

    contact_id: int
    child_id: int
    name: str
    email: str
    family_id: int | None  # the child's family


def _age(birth: str | None, day: date) -> int | None:
    return age_on(date.fromisoformat(birth), day) if birth else None


def minor(birth: str | None, day: date) -> bool:
    age = _age(birth, day)
    return age is not None and age < ADULT


def grown_up(birth: str | None, day: date) -> bool:
    return not minor(birth, day)


def old_enough(birth: str | None, day: date, min_age: int) -> bool:
    age = _age(birth, day)
    return age is None or age >= min_age


def mailbox(email: str) -> str:
    return email.strip().lower()


def plain_name(name: str) -> str:
    return " ".join(fold(name).split())


def _tied(email: str, family_id: int | None, other: Guardian) -> bool:
    return bool(email and mailbox(email) == mailbox(other.email)) \
        or (family_id is not None and family_id == other.family_id)


def people(contacts: Iterable[Guardian]) -> list[list[Guardian]]:
    """The contacts grouped by person, each group and the groups in the order of their first contact."""
    out: list[list[Guardian]] = []
    by_name: dict[str, list[list[Guardian]]] = {}
    for c in sorted(contacts, key=lambda x: x.contact_id):
        known = by_name.setdefault(plain_name(c.name), [])
        same = [g for g in known if any(_tied(c.email, c.family_id, x) for x in g)]
        if not same:
            group = [c]
            known.append(group)
            out.append(group)
            continue
        same[0].append(c)
        for extra in same[1:]:  # this contact ties two groups together
            same[0].extend(extra)
            known.remove(extra)
            out.remove(extra)
        same[0].sort(key=lambda x: x.contact_id)
    return out


def is_member(person: list[Guardian], name: str, email: str, family_id: int | None) -> bool:
    """Whether the member with this name, address and family is the parent `person` stands for."""
    return plain_name(person[0].name) == plain_name(name) and any(_tied(email, family_id, c) for c in person)
