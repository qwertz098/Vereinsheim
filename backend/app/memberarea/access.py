"""Who may use the members' area, and for whom.

Everything is worked out again on every use, from the member list as it is today: a child who turns 18, a parent taken
out of the contacts, a member who left or was archived ends what an account shows at once, without anybody having to
think of it. An account only remembers who it belongs to, whether the board blocked it, and a password.

- `signed_in` is asked by the HTTP layer for every command with access="member" (cookie, blocked, link or password
  still allowed), before it reads the input.
- `viewer(ctx)` is called by each of those commands: who asks and whose data they may see. **Every input that names a
  member goes through `viewer.person(member_id)`**: 404 for anybody else's, whether that member exists or not.
- `part` registers a page a module adds to the area.
"""

import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta

from pydantic import BaseModel
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from .. import archive, links, messages, modules
from .. import settings as club_settings
from ..auth import new_token, token_hash
from ..commands import CommandError, Context, NotFound
from ..config import settings as app_settings
from ..dates import today
from ..members import member_current
from ..models import Family, Member, MemberContact, PersonalLink, utcnow
from . import rules
from .models import MaAccount, MaSession

MODULE = "memberarea"
TAG = "memberarea"
PATH = "/my"
LINK_KIND = "member"  # the personal link: works again and again until it ends or is replaced
ONCE_KIND = "memberonce"  # a sign-in link by e-mail, or for choosing a password: works once
ONCE_MARK = "once="  # before the token in the address: the page asks before it uses the link up
MAIL_LINK_MINUTES = 60  # a sign-in link somebody asked for
INVITE_DAYS = 14  # a link that works once, in an invitation or handed out by the board
SESSION_DAYS = 90  # a device that stays signed in
SHORT_HOURS = 12  # "stay signed in" not ticked
FRESH = timedelta(hours=1)  # so long after a sign-in link by e-mail a password is replaced without the old one
TOUCH_EVERY = timedelta(hours=1)


class MemberAreaSettings(BaseModel):
    """Stored under "memberarea". At least one of `link` and `login` is on (admin.py)."""

    link: bool = True  # personal links open the area
    login: bool = True  # members may choose a password
    self_service: bool = True  # a sign-in link by e-mail also for who was not invited yet
    min_age: int = 14  # from this age a member has an access of their own
    link_days: int = 365
    contact_email: str = ""  # whom to tell when something in one's data is wrong


def load(s: Session) -> MemberAreaSettings:
    return club_settings.load(s, MODULE, MemberAreaSettings)


def require(ctx: Context) -> None:
    modules.require(ctx, MODULE)


def mail_ready(s: Session) -> bool:
    """Links can go out by e-mail: the module "messages" with a mail server, and the public address of the site."""
    return bool(modules.enabled(s).get("messages") and messages.email_ready(messages.sending_settings(s))
                and app_settings().public_url)


# --- people ----------------------------------------------------------------------------------------------------------

@dataclass
class Holder:
    """Somebody who may have an access: a member, or a guardian who is no member (`contact`)."""

    member: Member | None
    contact: MemberContact | None
    contact_ids: list[int]  # every contact that is this person (guardians)
    me: Member | None  # the own data, if it may be seen
    children: list[Member]

    @property
    def key(self) -> str:
        return f"m{self.member.id}" if self.member else f"c{self.contact_ids[0]}"

    @property
    def name(self) -> str:
        if self.member:
            return f"{self.member.first_name} {self.member.last_name}"
        return self.contact.name if self.contact else ""

    @property
    def first_name(self) -> str:
        return self.member.first_name if self.member else self.name

    @property
    def email(self) -> str:
        return (self.member.email if self.member else self.contact.email if self.contact else "").strip()

    @property
    def language(self) -> str:
        """A guardian's language is not known: the child's stands for it."""
        return self.member.language if self.member else next((c.language for c in self.children if c.language), "")

    @property
    def people(self) -> list[Member]:
        return [*([self.me] if self.me else []), *self.children]


def _guardians(s: Session) -> list[rules.Guardian]:
    rows = s.execute(select(MemberContact.id, MemberContact.member_id, MemberContact.name, MemberContact.email,
                            Member.family_id).join(Member, Member.id == MemberContact.member_id).where(
        MemberContact.kind == "guardian", Member.archived_on.is_(None))).all()
    return [rules.Guardian(*row) for row in rows]


class _Club:
    """Today's members and guardians as the rules need them; with `only`, read for one person alone."""

    def __init__(self, s: Session, cfg: MemberAreaSettings, day: date, only: Member | None = None,
                 name: str | None = None):
        self.s, self.cfg, self.day = s, cfg, day
        wanted = rules.plain_name(name) if name is not None else None
        self.persons = rules.people(g for g in _guardians(s)
                                    if wanted is None or rules.plain_name(g.name) == wanted)
        query = select(Member).where(Member.archived_on.is_(None), member_current(day.isoformat()))
        payers = select(Family.id, Family.payer_member_id).where(Family.payer_member_id.is_not(None))
        if name is not None:
            ids = {g.child_id for p in self.persons for g in p} | ({only.id} if only else set())
            family = only.family_id if only else None
            query = query.where(Member.id.in_(ids) | (Member.family_id == family) if family else Member.id.in_(ids))
            payers = payers.where(Family.id == family)
        self.members = {m.id: m for m in s.scalars(query.order_by(Member.first_name.collate("vh_fold"), Member.id))}
        self.families: dict[int, list[Member]] = {}
        for m in self.members.values():
            if m.family_id is not None:
                self.families.setdefault(m.family_id, []).append(m)
        self.pays = {mid: fid for fid, mid in s.execute(payers).all()}
        self.by_name: dict[str, list[list[rules.Guardian]]] = {}
        for p in self.persons:
            self.by_name.setdefault(rules.plain_name(p[0].name), []).append(p)

    def _minors(self, ids: Iterable[int], but: int | None = None) -> list[Member]:
        wanted = set(ids) - {but}
        return [m for m in self.members.values() if m.id in wanted and rules.minor(m.birth_date, self.day)]

    def member(self, m: Member) -> Holder | None:
        """The member's access: their own data once old enough, and the children they are a parent of."""
        if m.id not in self.members:
            return None
        ids: set[int] = set()
        contact_ids: list[int] = []
        if rules.grown_up(m.birth_date, self.day):
            family = self.pays.get(m.id)
            if family is not None and family == m.family_id:
                ids |= {x.id for x in self.families.get(family, [])}
            for person in self.by_name.get(rules.plain_name(f"{m.first_name} {m.last_name}"), []):
                if rules.is_member(person, f"{m.first_name} {m.last_name}", m.email, m.family_id):
                    ids |= {g.child_id for g in person}
                    contact_ids += [g.contact_id for g in person]
        me = m if rules.old_enough(m.birth_date, self.day, self.cfg.min_age) else None
        holder = Holder(m, None, contact_ids, me, self._minors(ids, but=m.id))
        return holder if holder.people else None

    def guardian(self, person: list[rules.Guardian]) -> Holder | None:
        children = self._minors(g.child_id for g in person)
        contact = self.s.get(MemberContact, person[0].contact_id)
        if not children or contact is None:
            return None
        return Holder(None, contact, [g.contact_id for g in person], None, children)


def holders(s: Session) -> list[Holder]:
    """Everybody who may have an access today: members first, then the guardians who are no members."""
    club = _Club(s, load(s), today())
    out = [h for m in club.members.values() if (h := club.member(m)) is not None]
    known = {i for h in out for i in h.contact_ids}
    s.scalars(select(MemberContact).where(MemberContact.kind == "guardian")).all()  # one query instead of one each
    out += [h for p in club.persons if p[0].contact_id not in known and (h := club.guardian(p)) is not None]
    return out


def holder_of(s: Session, account: MaAccount) -> Holder | None:
    """Who the account belongs to with everything it shows today, or None when that is nothing (any more)."""
    cfg, day = load(s), today()
    if account.member_id is not None:
        m = s.get(Member, account.member_id)
        if m is None:
            return None
        return _Club(s, cfg, day, only=m, name=f"{m.first_name} {m.last_name}").member(m)
    contact = s.get(MemberContact, account.contact_id) if account.contact_id is not None else None
    if contact is None or contact.kind != "guardian":
        return None
    club = _Club(s, cfg, day, name=contact.name)
    person = next((p for p in club.persons if any(g.contact_id == contact.id for g in p)), None)
    return club.guardian(person) if person else None


# --- accounts --------------------------------------------------------------------------------------------------------

@dataclass
class Accounts:
    """Every account, by who it belongs to (read once for a list)."""

    by_member: dict[int, MaAccount] = field(default_factory=dict)
    by_contact: dict[int, MaAccount] = field(default_factory=dict)

    @classmethod
    def read(cls, s: Session) -> "Accounts":
        out = cls()
        for a in s.scalars(select(MaAccount).order_by(MaAccount.id)):
            if a.member_id is not None:
                out.by_member[a.member_id] = a
            elif a.contact_id is not None:
                out.by_contact[a.contact_id] = a
        return out

    def of(self, h: Holder) -> MaAccount | None:
        if h.member is not None:
            return self.by_member.get(h.member.id)
        found = [a for i in h.contact_ids if (a := self.by_contact.get(i)) is not None]
        # two accounts of one parent (their contacts were tied together later): a blocked one keeps them out
        return next((a for a in found if a.disabled), found[0] if found else None)


def account_for(s: Session, h: Holder, accounts: Accounts | None = None) -> MaAccount:
    """The holder's account, made now if there is none."""
    account = (accounts or Accounts.read(s)).of(h)
    if account is None:
        account = MaAccount(member_id=h.member.id if h.member else None,
                            contact_id=None if h.member else h.contact_ids[0])
        s.add(account)
        s.flush()
    return account


# --- links -----------------------------------------------------------------------------------------------------------

def link_account(s: Session, link: PersonalLink) -> MaAccount | None:
    return s.get(MaAccount, int(link.label)) if link.label.isdigit() else None


def _links(s: Session, account_id: int) -> list[PersonalLink]:
    return list(s.scalars(select(PersonalLink).where(
        PersonalLink.kind.in_((LINK_KIND, ONCE_KIND)), PersonalLink.label == str(account_id),
        PersonalLink.revoked_at.is_(None), PersonalLink.used_at.is_(None))))


def make_link(s: Session, account: MaAccount, *, once: bool, minutes: int | None = None) -> tuple[PersonalLink, str]:
    """A new link and its page with the token: the personal one, or one that works once."""
    contact = s.get(MemberContact, account.contact_id) if account.contact_id is not None else None
    member_id = account.member_id if account.member_id is not None else contact.member_id if contact else None
    until = None
    if minutes is not None:
        until = (datetime.now(UTC) + timedelta(minutes=minutes)).replace(microsecond=0).isoformat()
    days = None if minutes is not None else INVITE_DAYS if once else load(s).link_days
    made = links.make(s, ONCE_KIND if once else LINK_KIND, member_id=member_id, label=str(account.id), days=days,
                      expires_at=until, single_use=once)
    return made.link, f"{PATH}#{ONCE_MARK if once else ''}{made.token}"


def replace_links(s: Session, account: MaAccount) -> None:
    """A lost phone, a link passed on: every link made so far stops, and who came in through one is signed out."""
    for link in _links(s, account.id):
        links.revoke(link)
    s.execute(delete(MaSession).where(MaSession.account_id == account.id, MaSession.via == "link"))


def close(s: Session, account: MaAccount) -> None:
    """Block: links, sign-ins and the password end; the account stays, so nobody opens a new one by e-mail."""
    replace_links(s, account)
    s.execute(delete(MaSession).where(MaSession.account_id == account.id))
    account.disabled = True
    account.password_hash = ""


# --- sessions --------------------------------------------------------------------------------------------------------

def open_session(s: Session, account: MaAccount, via: str, *, link: PersonalLink | None = None,
                 stay: bool = True) -> str:
    """Sign a browser in; returns the token for its cookie."""
    now = datetime.now(UTC)
    s.execute(delete(MaSession).where(MaSession.expires_at < now.isoformat()))
    token = new_token()
    ends = now + (timedelta(days=SESSION_DAYS) if stay else timedelta(hours=SHORT_HOURS))
    s.add(MaSession(token_hash=token_hash(token), account_id=account.id, via=via, link_id=link.id if link else None,
                    expires_at=ends.replace(microsecond=0).isoformat()))
    account.last_used_at = utcnow()
    return token


def end_session(s: Session, cookie: str) -> None:
    s.execute(delete(MaSession).where(MaSession.token_hash == token_hash(cookie)))


def _session(s: Session, session_hash: str | None) -> tuple[MaSession, MaAccount] | None:
    """The sign-in behind a cookie while it counts: not expired, the account not blocked, its way still open."""
    row = s.scalar(select(MaSession).where(MaSession.token_hash == session_hash)) if session_hash else None
    if row is None or row.expires_at < utcnow():
        return None
    account = s.get(MaAccount, row.account_id)
    if account is None or account.disabled:
        return None
    cfg = load(s)
    if row.via == "password" and not cfg.login:
        return None
    if row.via == "link" and not (cfg.link and links.usable(s.get(PersonalLink, row.link_id), LINK_KIND)):
        return None
    return row, account


@dataclass(frozen=True)
class SignedIn:
    account_id: int
    session_hash: str
    touch: bool  # note this use (at most once an hour)

    @property
    def actor(self) -> str:
        return f"member:{self.account_id}"


def signed_in(s: Session, cookie: str) -> SignedIn | None:
    """Asked by the HTTP layer before a command with access="member" (api.py)."""
    found = _session(s, token_hash(cookie)) if cookie else None
    if found is None:
        return None
    row, account = found
    old = (datetime.now(UTC) - TOUCH_EVERY).isoformat()
    return SignedIn(account.id, row.token_hash, account.last_used_at is None or account.last_used_at < old)


def touch(s: Session, account_id: int) -> None:
    s.execute(update(MaAccount).where(MaAccount.id == account_id).values(last_used_at=utcnow()))


@dataclass
class Viewer:
    """Who asks: their account, this sign-in, and the people whose data they may see today."""

    account: MaAccount
    session: MaSession
    holder: Holder

    @property
    def people(self) -> list[Member]:
        return self.holder.people

    def person(self, member_id: int) -> Member:
        """The member with this id, if the viewer may see them; else 404, as if there were none."""
        for m in self.people:
            if m.id == member_id:
                return m
        raise NotFound()


def viewer(ctx: Context) -> Viewer:
    """Called first by every command with access="member"."""
    require(ctx)
    found = _session(ctx.session, ctx.session_hash)
    if found is None:
        raise CommandError("ma_sign_in", 401)
    row, account = found
    holder = holder_of(ctx.session, account)
    if holder is None:
        raise CommandError("ma_nothing_to_see", 401)
    return Viewer(account, row, holder)


# --- pages of other modules ------------------------------------------------------------------------------------------

PartCheck = Callable[[Session, Member], bool]
PARTS: dict[str, PartCheck] = {}


def part(key: str) -> Callable[[PartCheck], PartCheck]:
    """Register a page of a module (its key is the module's): the check says whether there is something to show for
    this person, and is asked only while the module is on. The web app shows the page of the same key
    (frontend/src/views/my/parts.ts); its commands have access="member" and call `viewer` themselves."""

    def deco(check: PartCheck) -> PartCheck:
        if key in PARTS:
            raise RuntimeError(f"duplicate part {key}")
        PARTS[key] = check
        return check

    return deco


def parts_of(s: Session, people: list[Member]) -> dict[str, list[int]]:
    """Part -> the people (ids) it has something for; parts without anybody are left out."""
    on = modules.enabled(s)
    out = {key: [m.id for m in people if check(s, m)] for key, check in PARTS.items() if on.get(key)}
    return {key: ids for key, ids in out.items() if ids}


# --- members who leave -----------------------------------------------------------------------------------------------

@archive.on_archive
def _archived(s: Session, member_id: int) -> None:
    """An archived member's access ends (parents of an archived child lose the child by the rules above)."""
    account = s.scalar(select(MaAccount).where(MaAccount.member_id == member_id))
    if account is not None:
        replace_links(s, account)
        s.delete(account)


def recipient_people(h: Holder) -> str:
    """Whom an e-mail to the holder is for, as the message log keeps it (messages.still_reaches checks the address
    again right before sending). A contact who gets no club messages still gets their own sign-in link."""
    if h.member is not None:
        return json.dumps([f"m{h.member.id}"])
    return json.dumps([f"c{h.contact_ids[0]}"] if h.contact and h.contact.receives_messages else [])
