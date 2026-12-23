"""What members and parents see and do in their area (access "member", /public/my/…), and what the sign-in page asks
before anybody is signed in (`my_options`, `my_mail_link`: public).

Read only but for the own access: the club changes the data itself. Bank data, notes and fees never appear here: the
site is on the internet, the administration is not (docs/PLAN.md, "Sicherheit und Zugriff").
"""

from datetime import UTC, datetime, timedelta
from typing import Annotated

from pydantic import Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .. import demoguard, membership_letter, modules
from ..auth import MIN_PASSWORD, THROTTLE, check_new_password, check_password, hash_password, network
from ..commands import CommandError, Context, FileResult, NotFound, command
from ..dates import local, today
from ..homepage import consent, content
from ..homepage import public as website
from ..homepage.markdown import photo_ids
from ..homepage.models import HpEvent, HpPhoto
from ..members import department_current, group_current
from ..models import Department, MemberDepartment, MemberGroup, PersonalLink, SportGroup, utcnow
from ..schemas import Email, Empty, In, Name, Ok, Out, Password
from . import access, mails, rules
from .access import TAG
from .models import MaAccount, MaSession

MAILS_PER_MAILBOX = 3  # sign-in links to one address within the throttle's window (15 minutes)
ASKS_PER_ADDRESS = 20  # and asked for from one address of the internet (a club's Wi-Fi is one address)
MAILS_PER_DAY = 20  # sign-in links to one address within 24 hours; then one an hour, so nobody can lock another out
PEOPLE_PER_MAILBOX = 10
NAMES_TRIED = 20  # sign-in names one account may try within the throttle's window: no looking up who has which
DATES_AHEAD = 366  # days
DATES_AT_START = 3


# --- before signing in -----------------------------------------------------------------------------------------------

class Options(Out):
    login: bool  # sign in with a password
    mail: bool  # ask for a sign-in link by e-mail
    demo: bool  # the public demo: look around as one of its members


@command("my_options", "The ways into the members' area: with a password, or with a sign-in link by e-mail (a "
         "personal link opens it by itself).", input=Empty, output=Options, method="GET", path="/public/my/options",
         access="public", tag=TAG)
def my_options(ctx: Context, _: Empty) -> Options:
    s = ctx.session
    if not modules.enabled(s).get(access.MODULE):
        raise NotFound()
    demo = demoguard.serving()
    return Options(login=access.load(s).login and not demo, mail=access.mail_ready(s) and not demo, demo=demo)


class MailLinkIn(In):
    email: Annotated[Email, Field(min_length=3)]


@command("my_mail_link", "Ask for a sign-in link by e-mail: everybody the club has under this address gets their own. "
         "The answer is the same whether the address is known or not.", input=MailLinkIn, output=Ok, method="POST",
         path="/public/my/mail-link", access="public", tag=TAG)
def my_mail_link(ctx: Context, p: MailLinkIn) -> Ok:
    s = ctx.session
    if not modules.enabled(s).get(access.MODULE):
        raise NotFound()
    if not access.mail_ready(s) or demoguard.serving():
        raise CommandError("ma_mail_off", 409)
    if wait := THROTTLE.attempt({f"my-mail-from:{network(ctx.client_ip)}": ASKS_PER_ADDRESS}):
        raise CommandError("too_many_attempts", 429, (wait + 59) // 60, retry_after=wait)
    if THROTTLE.attempt({f"my-mail:{rules.mailbox(p.email)}": MAILS_PER_MAILBOX}):
        return Ok()  # somebody fills a mailbox: no more now, and no hint that the address is known
    club, found = access.at_mailbox(s, p.email)
    every = club.cfg.self_service
    people = []
    for h in found[:PEOPLE_PER_MAILBOX]:
        account = club.account(h)
        # an account alone is no invitation: it is made for everybody who asked while everybody could
        if (account is not None and account.disabled) or not (
                every or (account is not None and (account.invited_at or account.last_used_at))):
            continue
        people.append((h, access.account_for(s, club, h)))
    if people and (mails.sent(s, p.email, 24) < MAILS_PER_DAY or not mails.sent(s, p.email, 1)):
        mails.queue(ctx, mails.SIGN_IN, people, ctx.lang)
    return Ok()


# --- the start -------------------------------------------------------------------------------------------------------

class PersonRef(Out):
    id: int
    first_name: str
    last_name: str
    me: bool  # the signed-in member; else a child of theirs


class MyAttachment(Out):
    id: int
    name: str


class MyDate(Out):
    id: int
    title: str
    start_date: str
    start_time: str | None
    end_date: str | None
    end_time: str | None
    place: str
    map_url: str
    html: str
    department_name: str
    contact: website.PublicContact | None  # a member who agreed to be shown as contact
    contact_text: str
    attachments: list[MyAttachment]
    members_only: bool  # not on the website


class Start(Out):
    first_name: str
    people: list[PersonRef]
    parts: dict[str, list[int]]  # pages of other modules -> the people (ids) they have something for
    dates: bool  # the club's dates (module "homepage")
    next_dates: list[MyDate]
    password: bool  # a password is set
    can_login: bool  # the club offers passwords


@command("my_start", "The start of the members' area: who is signed in, whose data they see, which pages there are and "
         "the next dates.", input=Empty, output=Start, method="GET", path="/public/my/start", access="member", tag=TAG)
def my_start(ctx: Context, _: Empty) -> Start:
    v = access.viewer(ctx)
    s = ctx.session
    dates = bool(modules.enabled(s).get("homepage"))
    return Start(
        first_name=v.holder.first_name,
        people=[PersonRef(id=m.id, first_name=m.first_name, last_name=m.last_name, me=m is v.holder.me)
                for m in v.people],
        parts=access.parts_of(s, v.people), dates=dates,
        next_dates=_dates(s, DATES_AT_START) if dates else [],
        password=bool(v.account.password_hash), can_login=access.load(s).login and not demoguard.serving())


# --- one's data ------------------------------------------------------------------------------------------------------

class PersonIn(In):
    member_id: int


class MyDepartment(Out):
    name: str
    since: str


class MyGroup(Out):
    name: str
    role: str  # participant | coach | helper


class MyContact(Out):
    kind: str  # guardian | emergency | other
    name: str
    relation: str
    phone: str
    email: str


class Profile(Out):
    id: int
    first_name: str
    last_name: str
    member_no: str | None
    birth_date: str | None
    street: str
    postcode: str
    city: str
    country: str
    phone: str
    email: str
    joined_on: str
    left_on: str | None  # the last day, once the membership was cancelled
    departments: list[MyDepartment]
    groups: list[MyGroup]
    contacts: list[MyContact]  # a parent sees the phone and address of their own entry only
    contact_email: str  # whom to tell when something is wrong ("" not set)
    proof: bool  # the confirmation of the membership can be fetched here


@command("my_profile", "What the club keeps about a person the signed-in one may see (themselves, or their child "
         "under 18), without bank data and notes.", input=PersonIn, output=Profile, method="GET",
         path="/public/my/people/{member_id}", access="member", tag=TAG)
def my_profile(ctx: Context, p: PersonIn) -> Profile:
    v = access.viewer(ctx)
    m = v.person(p.member_id)
    # parents may live apart: what one told the club is not for the other to read here
    own = {c.id for c in m.contacts} if m is v.holder.me else {g.contact_id for g in v.holder.person}
    s, day = ctx.session, today().isoformat()
    departments = s.execute(select(Department.name, MemberDepartment.joined_on).join(
        MemberDepartment, MemberDepartment.department_id == Department.id).where(
        MemberDepartment.member_id == m.id, department_current(day)).order_by(Department.sort, Department.name)).all()
    groups = s.execute(select(SportGroup.name, MemberGroup.role).join(
        MemberGroup, MemberGroup.group_id == SportGroup.id).where(
        MemberGroup.member_id == m.id, group_current(day)).order_by(SportGroup.sort, SportGroup.name)).all()
    return Profile(
        id=m.id, first_name=m.first_name, last_name=m.last_name, member_no=m.member_no, birth_date=m.birth_date,
        street=m.street, postcode=m.postcode, city=m.city, country=m.country, phone=m.phone, email=m.email,
        joined_on=m.joined_on, left_on=m.left_on,
        departments=[MyDepartment(name=n, since=since) for n, since in departments],
        groups=[MyGroup(name=n, role=role) for n, role in groups],
        contacts=[MyContact(kind=c.kind, name=c.name, relation=c.relation, phone=c.phone if c.id in own else "",
                            email=c.email if c.id in own else "") for c in m.contacts],
        contact_email=access.load(s).contact_email, proof=access.load(s).proof)


@command("my_proof", "The confirmation of the membership as PDF, for oneself or one's child under 18, where the club "
         "allows it. Written to the audit log.", input=PersonIn, output=None, method="GET",
         path="/public/my/people/{member_id}/proof", access="member", tag=TAG, audit=True)
def my_proof(ctx: Context, p: PersonIn) -> FileResult:
    v = access.viewer(ctx)
    m = v.person(p.member_id)
    if not access.load(ctx.session).proof:
        raise NotFound()
    ctx.audit_target = str(m.id)
    return membership_letter.result(ctx.session, m, ctx.lang, sign=False)


# --- the club's dates, also those for members only -------------------------------------------------------------------

def _upcoming(s: Session, limit: int) -> list[HpEvent]:
    first = today()
    return list(s.scalars(select(HpEvent).where(
        HpEvent.status == "published", HpEvent.start_date <= (first + timedelta(days=DATES_AHEAD)).isoformat(),
        func.coalesce(HpEvent.end_date, HpEvent.start_date) >= first.isoformat()).order_by(
        HpEvent.start_date, func.coalesce(HpEvent.start_time, ""), HpEvent.id).limit(limit)))


def _dates(s: Session, limit: int) -> list[MyDate]:
    rows = _upcoming(s, limit)
    names = content.department_names(s)
    return [MyDate(
        **e.model_dump(include=set(MyDate.model_fields) - {"department_name", "members_only", "attachments"}),
        attachments=[MyAttachment(id=a.id, name=a.name) for a in e.attachments],
        department_name=names.get(row.department_id, "") if row.department_id else "", members_only=row.members_only)
        for row, e in zip(rows, website.event_outs(s, rows), strict=True)]


class MyDates(Out):
    items: list[MyDate]


@command("my_dates", "The club's dates of the coming year, also those only for members.", input=Empty, output=MyDates,
         method="GET", path="/public/my/dates", access="member", tag=TAG)
def my_dates(ctx: Context, _: Empty) -> MyDates:
    access.viewer(ctx)
    modules.require(ctx, "homepage")
    return MyDates(items=_dates(ctx.session, website.MAX_EVENTS))


class DateIn(In):
    id: int


def _published(ctx: Context, event_id: int) -> HpEvent:
    e = ctx.session.get(HpEvent, event_id)
    if e is None or e.status != "published":
        raise NotFound()
    return e


class DateAttachmentIn(DateIn):
    attachment_id: int


@command("my_date_attachment", "An attachment of a date (invitation, entry form), also of one only for members.",
         input=DateAttachmentIn, output=None, method="GET", path="/public/my/dates/{id}/attachments/{attachment_id}",
         access="member", tag=TAG)
def my_date_attachment(ctx: Context, p: DateAttachmentIn) -> FileResult:
    access.viewer(ctx)
    modules.require(ctx, "homepage")
    e = _published(ctx, p.id)
    f = content.event_file(ctx.session, e, p.attachment_id)
    return FileResult(b"", f.media_type, f.sha256[:16], filename=f.name, load=content.file_loader(f))


class DatePhotoIn(DateIn):
    photo_id: int


@command("my_date_photo", "A photo in the text of a date, also of one only for members, while everybody on it allows "
         "photos on the website.", input=DatePhotoIn, output=None, method="GET",
         path="/public/my/dates/{id}/photos/{photo_id}", access="member", tag=TAG)
def my_date_photo(ctx: Context, p: DatePhotoIn) -> FileResult:
    access.viewer(ctx)
    modules.require(ctx, "homepage")
    e = _published(ctx, p.id)
    s = ctx.session
    if p.photo_id not in consent.allowed_ids(s, photo_ids(e.body) & {p.photo_id}):
        raise NotFound()
    f = content.photo_file(s, s.get_one(HpPhoto, p.photo_id), "large")
    return FileResult(b"", f.media_type, f.sha256[:16], headers=dict(website.PHOTO_CACHE), load=content.file_loader(f))


# --- the own access --------------------------------------------------------------------------------------------------

class AccessOut(Out):
    login: str  # the sign-in name; before a password is chosen the one suggested
    password: bool  # a password is set
    can_login: bool  # the club offers passwords
    needs_old: bool  # the old password is needed to choose a new one
    mail: bool  # a forgotten password is replaced through a sign-in link by e-mail
    via: str  # link | password | mail: how this device signed in
    link_until: str | None  # signed in through the personal link: its last day
    others: int  # other devices signed in
    min_password: int  # characters a password needs


def _fresh(session: MaSession) -> bool:
    """Signed in through a link sent to the own mailbox just now: this is how a forgotten password is replaced."""
    return session.via == "mail" and session.created_at >= (datetime.now(UTC) - access.FRESH).isoformat()


def _suggested(s: Session, v: access.Viewer) -> str:
    box = v.holder.email
    taken = box and s.scalar(select(MaAccount.id).where(MaAccount.login_key == rules.login_key(box),
                                                       MaAccount.id != v.account.id))
    return "" if taken else box


def _access(s: Session, v: access.Viewer) -> AccessOut:
    link = s.get(PersonalLink, v.session.link_id) if v.session.link_id is not None else None
    live = s.scalar(select(func.count()).select_from(MaSession).where(
        MaSession.account_id == v.account.id, MaSession.id != v.session.id, MaSession.expires_at >= utcnow())) or 0
    has = bool(v.account.password_hash)
    until = local(link.expires_at).date().isoformat() if link and link.expires_at else None
    return AccessOut(login=v.account.login or _suggested(s, v), password=has,
                     can_login=access.load(s).login and not demoguard.serving(),
                     needs_old=has and not _fresh(v.session), mail=access.mail_ready(s),
                     via=v.session.via, link_until=until, others=live, min_password=MIN_PASSWORD)


@command("my_access", "The own access: sign-in name, whether a password is set, how this device signed in.",
         input=Empty, output=AccessOut, method="GET", path="/public/my/access", access="member", tag=TAG)
def my_access(ctx: Context, _: Empty) -> AccessOut:
    return _access(ctx.session, access.viewer(ctx))


class PasswordIn(In):
    login: Name
    new_password: Password
    old_password: Password | None = None


@command("my_password", "Choose or change the own sign-in name and password. A password that is set is replaced only "
         "with the old one, or right after signing in with a link by e-mail. Other devices are signed out, except "
         "those with the personal link.", input=PasswordIn, output=AccessOut, method="PUT",
         path="/public/my/access", access="member", tag=TAG)
def my_password(ctx: Context, p: PasswordIn) -> AccessOut:
    v = access.viewer(ctx)
    s = ctx.session
    if not access.load(s).login or demoguard.serving():
        raise CommandError("ma_login_off", 409)
    old_needed = bool(v.account.password_hash) and not _fresh(v.session)
    if old_needed and not p.old_password:  # no guess: the hour after the link by e-mail ended with the form open
        raise CommandError("ma_old_password", 400)
    if old_needed and not check_password(
            p.old_password or "", v.account.password_hash, f"member:{v.account.login_key}", ctx.client_ip, public=True):
        raise CommandError("wrong_password", 400)
    check_new_password(p.new_password)
    key = rules.login_key(p.login)
    kept = key == v.account.login_key
    if "@" in key and not kept and key != rules.login_key(v.holder.email):
        raise CommandError("ma_login_foreign", 400)  # nobody takes the address of somebody else for their name
    if not kept and (wait := THROTTLE.attempt({f"my-names:{v.account.id}": NAMES_TRIED})):
        raise CommandError("too_many_attempts", 429, (wait + 59) // 60, retry_after=wait)
    if s.scalar(select(MaAccount.id).where(MaAccount.login_key == key, MaAccount.id != v.account.id)):
        raise CommandError("ma_login_taken", 409)
    v.account.login, v.account.login_key = p.login, key
    v.account.password_hash = hash_password(p.new_password)
    s.execute(delete(MaSession).where(MaSession.account_id == v.account.id, MaSession.id != v.session.id,
                                      MaSession.via != "link"))
    s.flush()
    return _access(s, v)


@command("my_sign_out_others", "Sign out on every other device. The personal link keeps working; the club can stop "
         "it.", input=Empty, output=AccessOut, method="POST", path="/public/my/access/others", access="member",
         tag=TAG)
def my_sign_out_others(ctx: Context, _: Empty) -> AccessOut:
    v = access.viewer(ctx)
    ctx.session.execute(delete(MaSession).where(MaSession.account_id == v.account.id, MaSession.id != v.session.id))
    return _access(ctx.session, v)

