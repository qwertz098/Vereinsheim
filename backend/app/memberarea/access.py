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
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from pydantic import BaseModel
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from .. import archive, links, messages, modules
from .. import settings as club_settings
from ..auth import new_token, token_hash
from ..commands import CommandError, Context, NotFound
from ..config import settings as app_settings
from ..dates import end_of_day, today
from ..db import fold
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
IDLE_DAYS = 90  # an account that shows nothing any more goes after so long
LINK_ROWS_DAYS = 30  # a link that ended stays in the database so long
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
    """Somebody who may have an access: a member, or a guardian who is no member (`person`)."""

    member: Member | None
    person: rules.Person  # every contact that is this person (guardians; also of a member)
    receives: bool  # a guardian who gets the club's messages
    me: Member | None  # the own data, if it may be seen
    children: list[Member]

    @property
    def key(self) -> str:
        return f"m{self.member.id}" if self.member else f"c{self.person[0].contact_id}"

    @property
    def name(self) -> str:
        return f"{self.member.first_name} {self.member.last_name}" if self.member else self.person[0].name

    @property
    def first_name(self) -> str:
        return self.member.first_name if self.member else self.name

    @property
    def email(self) -> str:
        return self.member.email.strip() if self.member else rules.address(self.person)

    @property
    def language(self) -> str:
        """A guardian's language is not known: the child's stands for it."""
        return self.member.language if self.member else next((c.language for c in self.children if c.language), "")

    @property
    def people(self) -> list[Member]:
        return [*([self.me] if self.me else []), *self.children]


def _full_name(m: Member) -> str:
    return f"{m.first_name} {m.last_name}"


class Club:
    """Today's members and guardians as the rules need them, with the accounts. `names` (rules.plain_name) and
    `members` (ids) read only what concerns these people, and `boxes` (rules.mailbox) who else has their address;
    without them everybody. `without`: as if this member were
    gone already."""

    def __init__(self, s: Session, *, names: set[str] | None = None, members: Iterable[int] = (),
                 boxes: Iterable[str] = (), without: int | None = None):
        self.s, self.cfg, self.day = s, load(s), today()
        contacts = select(
            MemberContact.id, MemberContact.member_id, MemberContact.name, MemberContact.email, Member.family_id,
            Member.last_name, Member.birth_date, MemberContact.receives_messages, Member.archived_on).join(
            Member, Member.id == MemberContact.member_id).where(MemberContact.kind == "guardian")
        near = set(boxes) - {""}
        if names is not None:
            named_so = func.vh_plain(MemberContact.name)
            near |= {rules.mailbox(e) for e in s.scalars(select(MemberContact.email).where(
                MemberContact.kind == "guardian", named_so.in_(names)))} - {""}
            # everybody at these addresses: whether a name was changed shows only beside the others (rules.find)
            here = func.vh_fold(MemberContact.email).in_({fold(b) for b in near})
            names = names | {rules.plain_name(n) for n in s.scalars(select(MemberContact.name).where(
                MemberContact.kind == "guardian", here))}
            contacts = contacts.where(named_so.in_(names))
        rows = s.execute(contacts).all()
        self.receives = {row.id: row.receives_messages for row in rows}
        self.persons = rules.people(rules.Guardian(*row[:7]) for row in rows if row.archived_on is None)
        # whose own record names a guardian called like this: a son is never taken for the father of the same name
        self.namesakes = {(row.member_id, rules.plain_name(row.name)) for row in rows}
        query = select(Member).where(Member.archived_on.is_(None), member_current(self.day.isoformat()),
                                     Member.id != (without or 0))
        payers = select(Family.payer_member_id, Family.id).where(Family.payer_member_id.is_not(None))
        accounts = select(MaAccount).order_by(MaAccount.id)
        if names is not None:
            ids = set(members)
            ids |= set(s.scalars(select(Member.id).where(func.vh_fold(Member.email).in_({fold(b) for b in near}))))
            payers = payers.where(Family.payer_member_id.in_(ids))
            accounts = accounts.where(MaAccount.name.in_(names) | MaAccount.email.in_(near)
                                      | MaAccount.member_id.in_(ids))
        self.pays: dict[int, int] = {mid: fid for mid, fid in s.execute(payers).all() if mid is not None}
        if names is not None:
            ids |= {g.child_id for p in self.persons for g in p}
            query = query.where(Member.id.in_(ids) | Member.family_id.in_(self.pays.values()))
        self.members = {m.id: m for m in s.scalars(query.order_by(Member.first_name.collate("vh_fold"), Member.id))}
        self.place = {mid: i for i, mid in enumerate(self.members)}
        self.families: dict[int, list[int]] = {}
        for m in self.members.values():
            if m.family_id is not None:
                self.families.setdefault(m.family_id, []).append(m.id)
        # which member a guardian is, both ways
        named: dict[tuple[str, str], rules.Person] = {
            (rules.plain_name(p[0].name), rules.mailbox(rules.address(p))): p for p in self.persons if rules.address(p)}
        self.person_of: dict[int, rules.Person] = {}
        self.member_of: dict[int, Member] = {}  # by the person's first contact
        for m in self.members.values():
            name = rules.plain_name(_full_name(m))
            p = named.get((name, rules.mailbox(m.email)))
            if p and (m.id, name) not in self.namesakes and rules.grown_up(m.birth_date, self.day) \
                    and rules.could_be_parent(m.birth_date, p) \
                    and p[0].contact_id not in self.member_of:
                self.person_of[m.id], self.member_of[p[0].contact_id] = p, m
        self.by_name: dict[str, list[rules.Person]] = {}
        self.by_box: dict[str, list[rules.Person]] = {}
        for p in self.persons:
            self.by_name.setdefault(rules.plain_name(p[0].name), []).append(p)
            if box := rules.mailbox(rules.address(p)):
                self.by_box.setdefault(box, []).append(p)
        self.accounts: dict[str, list[MaAccount]] = {}  # by the holder's key
        for a in s.scalars(accounts):
            if h := self.holder(a):
                self.accounts.setdefault(h.key, []).append(a)

    def _minors(self, ids: Iterable[int], but: int | None = None) -> list[Member]:
        found = [m for i in set(ids) - {but} if (m := self.members.get(i)) and rules.minor(m.birth_date, self.day)]
        return sorted(found, key=lambda m: self.place[m.id])

    def member(self, m: Member) -> Holder | None:
        """The member's access: their own data once old enough, and the children they are a parent of."""
        if m.id not in self.members:
            return None
        person = self.person_of.get(m.id, [])
        ids = {g.child_id for g in person}
        family = self.pays.get(m.id)
        # who pays is grown up, also when the club does not know the birth date
        if family is not None and family == m.family_id and not rules.minor(m.birth_date, self.day):
            ids |= set(self.families.get(family, []))
        me = m if rules.old_enough(m.birth_date, self.day, self.cfg.min_age) else None
        holder = Holder(m, person, True, me, self._minors(ids, but=m.id))
        return holder if holder.people else None

    def guardian(self, person: rules.Person) -> Holder | None:
        """A parent's access: the member's they are, else one for the children alone."""
        if m := self.member_of.get(person[0].contact_id):
            return self.member(m)
        children = self._minors(g.child_id for g in person)
        return Holder(None, person, any(self.receives[g.contact_id] for g in person), None, children) \
            if children else None

    def holder(self, account: MaAccount) -> Holder | None:
        """Who the account belongs to with everything it shows today; None when that is nothing (any more)."""
        m = self.members.get(account.member_id) if account.member_id is not None else None
        if m is not None and (h := self.member(m)):
            return h
        contacts = json.loads(account.contacts)
        if account.member_id is not None and (
                not contacts or (account.member_id, account.name) in self.namesakes):
            return None  # was never a parent here: a contact of the same name is somebody else
        near = [*self.by_name.get(account.name, []), *self.by_box.get(account.email, [])]
        person = rules.find(near, account.name, account.email, json.loads(account.children), contacts)
        return self.guardian(person) if person else None

    def holders(self) -> list[Holder]:
        """Everybody who may have an access today: members first, then the guardians who are no members."""
        out = [h for m in self.members.values() if (h := self.member(m)) is not None]
        return out + [h for p in self.persons if p[0].contact_id not in self.member_of
                      and (h := self.guardian(p)) is not None]

    def account(self, h: Holder) -> MaAccount | None:
        """The holder's account. Two of one person (a parent who became a member, contacts tied together later) count
        as one: a blocked one keeps them out, else the member's, else the one with a password (`settle` joins them)."""
        found = self.accounts.get(h.key, [])
        return max(found, key=lambda a: (a.disabled, a.member_id is not None, bool(a.password_hash),
                                         a.last_used_at or "", -a.id), default=None)


def club_of(s: Session, account: MaAccount, *, without: int | None = None) -> Club:
    """What concerns this account's person."""
    m = s.get(Member, account.member_id) if account.member_id is not None else None
    names = {account.name} | ({rules.plain_name(_full_name(m))} if m else set())
    return Club(s, names=names, members=[m.id] if m else [], boxes=[account.email], without=without)


def holder_of(s: Session, account: MaAccount) -> Holder | None:
    """Who the account belongs to, or None: nothing to see any more, or the person is blocked by another account."""
    club = club_of(s, account)
    h = club.holder(account)
    return None if h is None or any(a.disabled for a in club.accounts.get(h.key, [])) else h


def at_mailbox(s: Session, email: str) -> tuple[Club, list[Holder]]:
    """Everybody whose e-mail address this is (asked for by strangers: reads only what concerns them)."""
    box = rules.mailbox(email)
    members = s.scalars(select(Member).where(func.vh_fold(Member.email) == fold(box),
                                             Member.archived_on.is_(None))).all()
    contacts = s.scalars(select(MemberContact.name).where(MemberContact.kind == "guardian",
                                                          func.vh_fold(MemberContact.email) == fold(box))).all()
    names = {rules.plain_name(n) for n in contacts} | {rules.plain_name(_full_name(m)) for m in members}
    club = Club(s, names=names, members=[m.id for m in members])
    return club, [h for h in club.holders() if rules.mailbox(h.email) == box]


def by_key(s: Session, key: str) -> tuple[Club, Holder | None]:
    """The holder with this key (Holder.key), as the administration names them."""
    number = int(key[1:])
    if key[0] == "m":
        m = s.get(Member, number)
        club = Club(s, names={rules.plain_name(_full_name(m))} if m else set(), members=[number])
        return club, club.member(m) if m else None
    c = s.get(MemberContact, number)
    club = Club(s, names={rules.plain_name(c.name)} if c else set())
    person = next((p for p in club.persons if any(g.contact_id == number for g in p)), None)
    return club, club.guardian(person) if person else None


# --- accounts --------------------------------------------------------------------------------------------------------

def remember(account: MaAccount, h: Holder) -> None:
    """Keep what finds the person again (rules.find)."""
    account.name, account.email = rules.plain_name(h.name), rules.mailbox(h.email)
    account.children = json.dumps(sorted(c.id for c in h.children))
    account.contacts = json.dumps(sorted(g.contact_id for g in h.person))
    account.idle_since = None


def settle(s: Session, club: Club, h: Holder) -> MaAccount | None:
    """The holder's one account: several of the same person are joined (sign-ins, links and a password move)."""
    keep = club.account(h)
    if keep is None:
        return None
    for other in [a for a in club.accounts[h.key] if a is not keep]:
        s.execute(update(MaSession).where(MaSession.account_id == other.id).values(account_id=keep.id))
        for link in _links(s, other.id):
            link.label = str(keep.id)
        login = (other.login, other.login_key, other.password_hash)
        keep.last_used_at = max(filter(None, (keep.last_used_at, other.last_used_at)), default=None)
        keep.invited_at = max(filter(None, (keep.invited_at, other.invited_at)), default=None)
        s.flush()
        s.delete(other)
        s.flush()
        if login[2] and not keep.password_hash:
            keep.login, keep.login_key, keep.password_hash = login
    club.accounts[h.key] = [keep]
    if h.member is not None:
        keep.member_id = h.member.id
    remember(keep, h)
    if keep.disabled:
        close(s, keep)
    s.flush()
    return keep


def account_for(s: Session, club: Club, h: Holder) -> MaAccount:
    """The holder's account, made now if there is none."""
    account = settle(s, club, h)
    if account is None:
        account = MaAccount(member_id=h.member.id if h.member else None, name="")
        remember(account, h)
        s.add(account)
        s.flush()
        club.accounts[h.key] = [account]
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
    if minutes is not None:
        until = (datetime.now(UTC) + timedelta(minutes=minutes)).replace(microsecond=0).isoformat()
    else:  # to the end of the day people are told
        until = end_of_day(today() + timedelta(days=INVITE_DAYS if once else load(s).link_days))
    made = links.make(s, ONCE_KIND if once else LINK_KIND, member_id=account.member_id, label=str(account.id),
                      expires_at=until, single_use=once)
    return made.link, f"{PATH}#{ONCE_MARK if once else ''}{made.token}"


def shut_out(s: Session, account: MaAccount) -> None:
    """A link in the wrong hands: every link made so far stops and every device is signed out. The password and the
    sign-in name go too, because whoever had the link could have chosen them."""
    for link in _links(s, account.id):
        links.revoke(link)
    s.execute(delete(MaSession).where(MaSession.account_id == account.id))
    account.password_hash = ""
    account.login = account.login_key = None


def close(s: Session, account: MaAccount) -> None:
    """Block: links, sign-ins and the password end; the account stays, so nobody opens a new one by e-mail."""
    shut_out(s, account)
    account.disabled = True


def remove(s: Session, account: MaAccount) -> None:
    shut_out(s, account)
    s.delete(account)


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

def _may_return(s: Session, account: MaAccount, without: int | None = None) -> bool:
    """Whether a blocked account that shows nothing today could show something again (an archived member brought back,
    a child who joins again): until then the block is kept."""
    ids = {account.member_id, *json.loads(account.children)} - {None, without}
    return any(m.id == account.member_id or m.birth_date is None or rules.minor(m.birth_date, today())
               for m in s.scalars(select(Member).where(Member.id.in_(ids))))


def _known(s: Session, member_id: int) -> list[MaAccount]:
    """The accounts that may concern this member: their own, and those of their guardians."""
    guardians = {(rules.plain_name(name), rules.mailbox(email)) for name, email in s.execute(select(
        MemberContact.name, MemberContact.email).where(
        MemberContact.member_id == member_id, MemberContact.kind == "guardian")).all()}

    def theirs(a: MaAccount) -> bool:
        return any(a.name == name and a.email == email != "" for name, email in guardians)

    return [a for a in s.scalars(select(MaAccount)) if a.member_id == member_id
            or member_id in json.loads(a.children) or theirs(a)]


def _archived(s: Session, member_id: int) -> None:
    """An archived member's own access ends, and so does a parent's with no other child here. Whoever is still a parent
    of another child keeps the account; a blocked one stays blocked, also when the member comes back."""
    for account in _known(s, member_id):
        if account.disabled:
            continue
        if club_of(s, account, without=member_id).holder(account) is None:
            remove(s, account)
        else:
            _forget(s, account, member_id)
    s.flush()


def _deleted(s: Session, member_id: int) -> None:
    """The same for a member deleted for good, but nothing of them stays, not even a block without anybody left."""
    for account in _known(s, member_id):
        if club_of(s, account, without=member_id).holder(account) is None \
                and not (account.disabled and _may_return(s, account, member_id)):
            remove(s, account)
        else:
            _forget(s, account, member_id)
    s.flush()


def _forget(s: Session, account: MaAccount, member_id: int) -> None:
    account.children = json.dumps([i for i in json.loads(account.children) if i != member_id])
    if account.member_id == member_id:
        for link in s.scalars(select(PersonalLink).where(PersonalLink.label == str(account.id),
                                                         PersonalLink.kind.in_((LINK_KIND, ONCE_KIND)))):
            link.member_id = None  # it would go with the member
        account.member_id = None


archive.on_archive(_archived)
archive.on_forget(_deleted)


@archive.on_daily
def tidy(s: Session, _years: int, day: date) -> None:
    """Accounts that show nothing any more (the children grew up, the member left) go after `IDLE_DAYS`, blocked ones
    once nobody they stand for can come back; ended sign-ins go at once, ended links after `LINK_ROWS_DAYS`."""
    s.execute(delete(MaSession).where(MaSession.expires_at < utcnow()))
    old = (datetime.now(UTC) - timedelta(days=LINK_ROWS_DAYS)).isoformat()
    s.execute(delete(PersonalLink).where(PersonalLink.kind.in_((LINK_KIND, ONCE_KIND)), (
        PersonalLink.expires_at < old) | (PersonalLink.revoked_at < old) | (PersonalLink.used_at < old)))
    alive = {a.id for found in Club(s).accounts.values() for a in found}
    for account in s.scalars(select(MaAccount)).all():
        if account.id in alive or (account.disabled and _may_return(s, account)):
            account.idle_since = None
        elif account.idle_since is None:
            account.idle_since = day.isoformat()
        elif account.idle_since <= (day - timedelta(days=IDLE_DAYS)).isoformat():
            remove(s, account)


def recipient_people(h: Holder) -> str:
    """Whom an e-mail to the holder is for, as the message log keeps it (messages.still_reaches checks the address
    again right before sending). A contact who gets no club messages still gets their own sign-in link."""
    if h.member is not None:
        return json.dumps([f"m{h.member.id}"])
    return json.dumps([f"c{h.person[0].contact_id}"] if h.receives else [])
