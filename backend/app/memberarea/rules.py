"""Pure rules of the members' area (tested without a database): who may sign in, and whose data they see.

- A member sees their own data from the age the club set (`min_age`); without a birth date they count as grown up.
- A parent sees a child until the day before the child's 18th birthday. A child without a birth date is never shown
  to anybody else: nobody can tell whether they are a minor.
- Who is a parent: a contact of the kind "guardian" of the child, or the grown-up member who pays for the family.
- The same parent stands in the contacts of each of their children. Two such contacts are one person when their names
  agree and also their e-mail address, or the children's family unless two addresses speak against it; the name alone
  is not enough (two Anna Müllers), nor is the address (parents who share one mailbox keep an account each).
- A contact is a member only by name and e-mail address together, and if the member could be the parent by age: in one
  family father and son may share a name, and also the mailbox.
"""

import unicodedata
from collections.abc import Collection, Iterable
from dataclasses import dataclass
from datetime import date

from ..dates import age_on
from ..db import plain

ADULT = 18
PARENT_YEARS = 16  # so much older than the child a member is before a contact of the same name is taken for them
TITLES = {"dr", "prof", "med", "dent", "vet", "phil", "nat", "rer", "jur", "ing", "dipl", "mag", "herr", "frau", "mr",
          "mrs", "ms"}


@dataclass(frozen=True)
class Guardian:
    """A guardian contact of one child."""

    contact_id: int
    child_id: int
    name: str
    email: str
    family_id: int | None  # the child's family
    surname: str = ""  # the child's
    birth: str | None = None  # the child's


def _age(birth: str | None, day: date) -> int | None:
    return age_on(date.fromisoformat(birth), day) if birth else None


def minor(birth: str | None, day: date) -> bool:
    age = _age(birth, day)
    return age is not None and age < ADULT


def grown_up(birth: str | None, day: date) -> bool:
    """Known to be: without a birth date nobody is taken for a parent."""
    age = _age(birth, day)
    return age is not None and age >= ADULT


def old_enough(birth: str | None, day: date, min_age: int) -> bool:
    age = _age(birth, day)
    return age is None or age >= min_age


def mailbox(email: str) -> str:
    return email.strip().lower()


def plain_name(name: str) -> str:
    return plain(name)


def login_key(login: str) -> str:
    """Sign-in names compare without case in every alphabet ("JÖRG" is "Jörg")."""
    return unicodedata.normalize("NFKC", login.strip()).casefold()


Person = list[Guardian]


def people(contacts: Iterable[Guardian]) -> list[Person]:
    """The contacts grouped by person, each group and the groups in the order of their first contact."""
    out: list[Person] = []
    by_name: dict[str, Person] = {}
    for c in sorted(contacts, key=lambda x: x.contact_id):
        by_name.setdefault(plain_name(c.name), []).append(c)
    for same_name in by_name.values():
        by_box: dict[str, Person] = {}
        no_box: dict[tuple[str, int], Person] = {}
        for c in same_name:
            if mailbox(c.email):
                by_box.setdefault(mailbox(c.email), []).append(c)
        for c in same_name:
            if mailbox(c.email):
                continue
            # without an address the family says who it is, if it knows one person of this name only
            found = [p for p in by_box.values()
                     if c.family_id is not None and any(x.family_id == c.family_id for x in p)]
            if len(found) == 1:
                found[0].append(c)
            else:
                key = ("family", c.family_id) if c.family_id is not None else ("contact", c.contact_id)
                no_box.setdefault(key, []).append(c)
        out += [sorted(p, key=lambda x: x.contact_id) for p in (*by_box.values(), *no_box.values())]
    return sorted(out, key=lambda p: p[0].contact_id)


def address(person: Person) -> str:
    """The person's e-mail address, from the first contact that has one."""
    return next((c.email.strip() for c in person if c.email.strip()), "")


def is_member(person: Person, name: str, email: str) -> bool:
    """Whether the member with this name and address is the parent `person` stands for."""
    return bool(mailbox(email)) and mailbox(address(person)) == mailbox(email) \
        and plain_name(person[0].name) == plain_name(name)


def could_be_parent(birth: str | None, person: Person) -> bool:
    """Whether a member born then is old enough to be the parent these contacts name: an elder brother is not."""
    return birth is not None and all(c.birth is None or age_on(date.fromisoformat(birth), date.fromisoformat(c.birth))
                                     >= PARENT_YEARS for c in person)


def given_name(name: str, surname: str) -> str:
    """The first name of a contact, who stands in one field: without titles and the child's surname ("Klein Eva")."""
    skip = TITLES | set(plain_name(surname).replace("-", " ").split())
    return next((w for w in plain_name(name).replace(".", " ").split() if w not in skip), "")


def find(persons: Iterable[Person], name: str, email: str, children: Collection[int],
         contacts: Collection[int] = ()) -> Person | None:
    """The person an account was made for (all of it as remembered then): by name and address, else by name and one of
    the children (their address changed, or there was none). A name put right or changed by marriage is still the same
    person when it stands in the same contact row and address and first name agree; another first name is the other
    parent."""
    persons = list(persons)
    named = [p for p in persons if plain_name(p[0].name) == name]

    def here(p: Person) -> bool:
        return bool(email) and mailbox(address(p)) == email

    def child(p: Person) -> bool:
        return any(c.child_id in children for c in p)

    return next((p for p in named if here(p)), None) or next((p for p in named if child(p)), None) \
        or next((p for p in persons if here(p) and any(
            c.contact_id in contacts and (first := given_name(name, c.surname))
            and first == given_name(c.name, c.surname) for c in p)), None)
