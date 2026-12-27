"""Messages to members (module "messages"): by e-mail and WhatsApp, to chosen members, groups, departments or the
whole club (today's members). Contacts of a member (parents of children) get it too where they receive messages.

E-mail goes over the club's SMTP server in a background job (worker.py), throttled. WhatsApp works two ways
(Kristian, 2026-12-20: "Beides, Vereinsnummer optional"):
- `links` (default, no club number): the sender sends from their own phone. Vereinsheim prepares the text; the web
  app shows a wa.me link per recipient that opens WhatsApp with the text filled in, and a list to tick off. Nothing
  goes to Meta.
- `api` (the club's own number): the server sends each one over the WhatsApp Cloud API, like e-mail in the
  background. Outside the 24-hour window Meta takes only approved templates: with a template name set, the text goes
  in as the template's one parameter.

Per message the sender chooses the way ("Wählbar je Nachricht"): both, e-mail only, WhatsApp only, or WhatsApp and
e-mail for whoever WhatsApp does not reach; and the kind ("Ja, mit Art der Nachricht"): `info` (members and contacts
may opt out of these, e-mails carry an unsubscribe link) or `duty` (obligatory: fees, invitations to the general
meeting; they reach everyone).

WhatsApp only goes to people who agreed to it (`whatsapp_on`) and have a usable mobile number. Consent, address and
opt-out are checked again right before each one goes out (a recipient who withdrew meanwhile is skipped). One text
for everyone (no machine translation); what the server adds (the footer of an e-mail) is in the recipient's
language.

The text is Markdown (richtext.py): e-mails go out as HTML with a plain text part, pictures of the text inside the
e-mail and other files attached; WhatsApp gets its own marks and no files. Texts Vereinsheim makes for each recipient
(payment requests, invitations …) stay plain text.

The log keeps recipients and their status; the body, its files, the addresses and the error texts are cleared after
`keep_days` (housekeeping).
"""

import json
import re
from collections.abc import Callable, Collection, Iterable, Iterator, Set
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session, selectinload

from . import (
    commands,
    crypto,
    db,
    demoguard,
    filecheck,
    filestore,
    links,
    modules,
    outbox,
    owntexts,
    phones,
    releases,
    richtext,
    roles,
    worker,
)
from . import settings as club_settings
from .auth import Throttle
from .commands import CommandError, Context, FileResult, NotFound, command
from .config import settings as app_settings
from .dates import today
from .db import fold
from .i18n import LANGUAGES
from .i18n import message as text_of
from .members import department_current, group_current, member_current
from .models import (
    Department,
    FeeItem,
    Job,
    Member,
    MemberContact,
    MemberDepartment,
    MemberGroup,
    Message,
    MessageFile,
    MessageRecipient,
    MessageSignature,
    PersonalLink,
    ReleaseHold,
    SportGroup,
    StoredFile,
    utcnow,
)
from .schemas import ById, Email, Empty, In, Line, Ok, Out, Password

Channel = Literal["email", "whatsapp"]
Route = Literal["both", "email", "whatsapp", "whatsapp_else_email"]
Kind = Literal["info", "duty"]
SmtpSecurity = Literal["starttls", "tls", "none"]
WhatsAppMode = Literal["links", "api"]
ROUTE_CHANNELS: dict[str, frozenset[str]] = {
    "both": frozenset({"email", "whatsapp"}), "email": frozenset({"email"}), "whatsapp": frozenset({"whatsapp"}),
    "whatsapp_else_email": frozenset({"email", "whatsapp"})}
# Meta allows 1024 characters in a template's body, parameters included; leave room for the template's own words.
TEMPLATE_TEXT_LIMIT = 900
# A wa.me link carries the text in its address; above this many characters (browsers and WhatsApp cut long
# addresses) the link opens the chat only and the text is copied by hand.
LINK_TEXT_LIMIT = 1500
MAX_FILES = 10
# What goes with one e-mail, together: many servers take 10 MB, and encoded (base64) files are a third larger
FILES_LIMIT = 13 * 1024 * 1024 // 2
UNSUBSCRIBE_DAYS = 180
# Warnings that stop a message from being sent (the web app disables "Send" while one is shown).
BLOCKING = frozenset({"subject_missing", "template_text_long", "email_not_set_up", "whatsapp_not_set_up"})
_ADDRESS = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
TEST_THROTTLE = Throttle(window=600.0)
TEST_LIMIT = 5  # test messages per 10 minutes


# --- settings --------------------------------------------------------------------------------------------------------

class MessageSettings(BaseModel):
    """Stored under "messages". Secrets only encrypted (VH_DATA_KEY), never answered."""

    smtp_host: str = ""
    smtp_port: int = 587
    smtp_security: SmtpSecurity = "starttls"
    smtp_user: str = ""
    smtp_password_enc: str = ""
    sender_address: str = ""
    sender_name: str = ""  # empty: the club's name
    reply_to: str = ""
    email_per_minute: int = 30
    whatsapp_mode: WhatsAppMode = "links"
    whatsapp_phone_number_id: str = ""
    whatsapp_token_enc: str = ""
    whatsapp_template: str = ""
    whatsapp_template_language: str = ""  # required with a template (Meta matches the template per language)
    whatsapp_api_version: str = ""  # empty: the version this release is built for (outbox.GRAPH_API_VERSION)
    whatsapp_per_minute: int = 60
    keep_days: int = 90


def load_settings(s: Session) -> MessageSettings:
    return club_settings.load(s, "messages", MessageSettings)


def sending_settings(s: Session) -> MessageSettings:
    """The settings to send with. With the module "mail" and its switch "Vereinsheim sends through its own server"
    on, e-mail goes through the club's own mail server (mailserver.mail_transport: its sending account, port 465
    with TLS, its address as sender); otherwise through the SMTP account set here. The settings page keeps showing
    what is set here."""
    from . import mailserver

    cfg = load_settings(s)
    t = mailserver.mail_transport(s)
    if t is None:
        return cfg
    return cfg.model_copy(update={"smtp_host": t.host, "smtp_port": t.port, "smtp_security": "tls",
                                  "smtp_user": t.user, "smtp_password_enc": crypto.encrypt(t.password),
                                  "sender_address": t.sender})


def email_ready(cfg: MessageSettings) -> bool:
    return bool(cfg.smtp_host and cfg.sender_address)


def can_mail(s: Session, *, links: bool = False) -> bool:
    """E-mails can go out: the module "messages" is on and a mail server is set up. `links`: they carry a personal
    link, so the public address of the site is needed too."""
    return bool(modules.enabled(s).get("messages") and email_ready(sending_settings(s))
                and (not links or (app_settings().public_url and not app_settings().local)))


def whatsapp_api_ready(cfg: MessageSettings) -> bool:
    return cfg.whatsapp_mode == "api" and bool(cfg.whatsapp_phone_number_id and cfg.whatsapp_token_enc) and (
        not cfg.whatsapp_template or bool(cfg.whatsapp_template_language))


class SettingsOut(Out):
    smtp_host: str
    smtp_port: int
    smtp_security: SmtpSecurity
    smtp_user: str
    has_smtp_password: bool
    sender_address: str
    sender_name: str
    reply_to: str
    email_per_minute: int
    email_ready: bool
    whatsapp_mode: WhatsAppMode
    whatsapp_phone_number_id: str
    has_whatsapp_token: bool
    whatsapp_template: str
    whatsapp_template_language: str
    whatsapp_api_version: str  # "" = the built-in one
    whatsapp_api_version_default: str
    whatsapp_per_minute: int
    whatsapp_api_ready: bool
    keep_days: int


def _settings_out(cfg: MessageSettings) -> SettingsOut:
    data = cfg.model_dump(exclude={"smtp_password_enc", "whatsapp_token_enc"})
    return SettingsOut(**data, has_smtp_password=bool(cfg.smtp_password_enc),
                       has_whatsapp_token=bool(cfg.whatsapp_token_enc), email_ready=email_ready(cfg),
                       whatsapp_api_ready=whatsapp_api_ready(cfg),
                       whatsapp_api_version_default=outbox.GRAPH_API_VERSION)


Host = Annotated[str, StringConstraints(max_length=253, pattern=r"^[A-Za-z0-9.:-]*$")]
# Meta's access tokens are letters, digits and a few signs; anything else (a pasted line break, a quote) is refused
# before it could reach a header or a log.
Token = Annotated[str, StringConstraints(max_length=1024, pattern=r"^$|^[A-Za-z0-9_\-.|]+$")]


class SettingsUpdate(In):
    smtp_host: Host | None = None
    smtp_port: int | None = Field(default=None, ge=1, le=65535)
    smtp_security: SmtpSecurity | None = None
    smtp_user: Line | None = None
    smtp_password: Password | None = Field(default=None, description="Write only; \"\" removes it.")
    sender_address: Email | None = None
    sender_name: Line | None = None
    reply_to: Email | None = None
    email_per_minute: int | None = Field(default=None, ge=1, le=600)
    whatsapp_mode: WhatsAppMode | None = None
    whatsapp_phone_number_id: Annotated[str, StringConstraints(max_length=40, pattern=r"^\d*$")] | None = None
    whatsapp_token: Token | None = Field(default=None, description="Write only; \"\" removes it.")
    whatsapp_template: Annotated[str, StringConstraints(max_length=512, pattern=r"^[a-z0-9_]*$")] | None = None
    whatsapp_template_language: Annotated[str, StringConstraints(max_length=10, pattern=r"^[A-Za-z_]*$")] | None = None
    whatsapp_api_version: Annotated[str, StringConstraints(pattern=r"^$|^v\d{1,3}\.\d$")] | None = Field(
        default=None, description="Only to override the built-in Graph API version; \"\" goes back to it.")
    whatsapp_per_minute: int | None = Field(default=None, ge=1, le=600)
    keep_days: int | None = Field(default=None, ge=7, le=3650)


@command("message_settings", "Settings of the messages: SMTP server and sender, WhatsApp (by hand or with the club's "
         "own number), throttling and how long texts are kept. Passwords and tokens are never answered.",
         input=Empty, output=SettingsOut, method="GET", path="/messages/settings", tag="messages")
def message_settings(ctx: Context, _: Empty) -> SettingsOut:
    modules.require(ctx, "messages")
    return _settings_out(load_settings(ctx.session))


@command("message_settings_update", "Change the message settings. Fields left out stay; the SMTP password and the "
         "WhatsApp access token are write-only (\"\" removes them) and stored encrypted. Any SMTP host may be set "
         "(administrators only); a login without encryption only to a server on this machine.",
         input=SettingsUpdate, output=SettingsOut, method="PATCH", path="/messages/settings", tag="messages")
def message_settings_update(ctx: Context, p: SettingsUpdate) -> SettingsOut:
    modules.require(ctx, "messages")
    cfg = load_settings(ctx.session)
    changes = p.model_dump(exclude_none=True, exclude={"smtp_password", "whatsapp_token"})
    if p.smtp_password is not None:
        changes["smtp_password_enc"] = crypto.encrypt(p.smtp_password) if p.smtp_password else ""
    if p.whatsapp_token is not None:
        changes["whatsapp_token_enc"] = crypto.encrypt(p.whatsapp_token) if p.whatsapp_token else ""
    cfg = cfg.model_copy(update=changes)
    if cfg.smtp_security == "none" and cfg.smtp_user and cfg.smtp_host.lower() not in outbox.LOCAL_HOSTS:
        raise CommandError("smtp_cleartext_login", 400)
    if cfg.whatsapp_template and not cfg.whatsapp_template_language:
        raise CommandError("template_language_required", 400)
    club_settings.store(ctx.session, "messages", cfg)
    return _settings_out(cfg)


def club_name(s: Session) -> str:
    look = club_settings.load(s, "look", club_settings.ClubLook)
    return look.name


class TestIn(In):
    channel: Channel
    to: Annotated[str, StringConstraints(min_length=3, max_length=254)]


@command("message_settings_test", "Send a test message now with the stored settings: an e-mail to an address, or a "
         "WhatsApp message over the club's number to a phone number (the template, if one is set). At most five in "
         "ten minutes.", input=TestIn, output=Ok, method="POST", path="/messages/settings/test", write=False,
         audit=False, tag="messages")
def message_settings_test(ctx: Context, p: TestIn) -> Ok:
    # A read session: the network may take its time, and no write lock is held meanwhile. The audit entry (field
    # names only) is written at once in a short transaction of its own, so a failed attempt is recorded too.
    modules.require(ctx, "messages")
    if demoguard.active():
        raise CommandError("demo_not_sent", 409)
    wait = TEST_THROTTLE.attempt({"message-test": TEST_LIMIT})
    if wait:
        raise CommandError("too_many_attempts", 429, (wait + 59) // 60, retry_after=wait)

    def record(s: Session) -> None:
        commands.audit(Context(session=s, actor=ctx.actor), "message_settings_test", "", ["channel", "to"])

    worker.write(record)
    s = ctx.session
    cfg = sending_settings(s)
    club = club_name(s)
    try:
        if p.channel == "email":
            if not email_ready(cfg):
                raise CommandError("email_not_set_up", 409)
            address = p.to.strip()
            if not _ADDRESS.match(address):
                raise CommandError("invalid_input", 422, "to")
            mailer = outbox.Mailer(cfg, crypto.decrypt(cfg.smtp_password_enc))
            try:
                mailer.send(outbox.email(cfg.sender_address, cfg.sender_name or club, address, "",
                                         text_of("mail_test_subject", ctx.lang, club),
                                         text_of("mail_test_body", ctx.lang), cfg.reply_to))
            finally:
                mailer.close()
        else:
            if cfg.whatsapp_mode != "api":
                raise CommandError("whatsapp_by_hand", 409)
            if not whatsapp_api_ready(cfg):
                raise CommandError("whatsapp_not_set_up", 409)
            digits = phones.international(p.to, "DE")
            if digits is None:
                raise CommandError("bad_phone", 422, p.to)
            _cloud(cfg).send(digits, text_of("mail_test_body", ctx.lang), ctx.lang)
    except outbox.SendError as exc:
        raise CommandError("send_failed", 502, reason_text(exc.reason, ctx.lang)) from exc
    return Ok()


def reason_text(reason: str, lang: str) -> str:
    """A send error for people: the code's text where it is one of ours, else as it is (an SMTP or HTTP code)."""
    from .i18n import MESSAGES

    return text_of(reason, lang) if reason in MESSAGES else reason


def _cloud(cfg: MessageSettings) -> outbox.WhatsAppCloud:
    return outbox.WhatsAppCloud(cfg.whatsapp_phone_number_id, crypto.decrypt(cfg.whatsapp_token_enc),
                                cfg.whatsapp_api_version, cfg.whatsapp_template, cfg.whatsapp_template_language)


# --- recipients ------------------------------------------------------------------------------------------------------

class Audience(In):
    """Who the message is for: chosen members (`ids` = member ids, taken as chosen), groups or departments (`ids`),
    or the whole club; groups, departments and the club mean today's members. `contacts`: also the contacts of
    each member who receive club messages (parents of children)."""

    kind: Literal["members", "group", "department", "club"]
    ids: list[int] = Field(default_factory=list, max_length=5000)
    contacts: bool = True


@dataclass
class Person:
    """A member or contact with what the chosen channels need."""

    key: str
    member_id: int | None
    contact_id: int | None
    name: str
    about: list[str]  # for contacts: the members they are a contact of
    lang: str
    email: str = ""
    whatsapp: str = ""  # international digits
    missing: list[str] = field(default_factory=list)


def _members(s: Session, a: Audience, day: str) -> tuple[list[Member], list[str]]:
    query = select(Member).options(selectinload(Member.contacts))
    names: list[str] = []
    if a.kind == "members":
        found = set(s.scalars(select(Member.id).where(Member.id.in_(a.ids))))
        if not a.ids or found != set(a.ids):
            raise CommandError("unknown_member", 400, min(set(a.ids) - found) if a.ids else 0)
        archived = s.scalar(select(Member.archived_on).where(Member.id.in_(a.ids), Member.archived_on.is_not(None))
                            .limit(1))
        if archived is not None:  # archived members get no messages (decisions 2026-12-21)
            raise CommandError("member_archived", 409, archived)
        query = query.where(Member.id.in_(a.ids))
    elif a.kind == "group":
        groups = list(s.scalars(select(SportGroup).where(SportGroup.id.in_(a.ids))))
        if not a.ids or len(groups) != len(set(a.ids)):
            raise CommandError("unknown_group", 400, min(set(a.ids) - {g.id for g in groups}) if a.ids else 0)
        names = sorted((g.name for g in groups), key=fold)
        query = query.where(member_current(day), Member.archived_on.is_(None), Member.id.in_(
            select(MemberGroup.member_id).where(MemberGroup.group_id.in_(a.ids), group_current(day))))
    elif a.kind == "department":
        deps = list(s.scalars(select(Department).where(Department.id.in_(a.ids))))
        if not a.ids or len(deps) != len(set(a.ids)):
            raise CommandError("unknown_department", 400, min(set(a.ids) - {d.id for d in deps}) if a.ids else 0)
        names = sorted((d.name for d in deps), key=fold)
        query = query.where(member_current(day), Member.archived_on.is_(None), Member.id.in_(
            select(MemberDepartment.member_id).where(MemberDepartment.department_id.in_(a.ids),
                                                     department_current(day))))
    else:
        query = query.where(member_current(day), Member.archived_on.is_(None))
    members = list(s.scalars(query.order_by(Member.last_name.collate("vh_fold"),
                                            Member.first_name.collate("vh_fold"), Member.id)))
    if a.kind == "members":
        names = [f"{m.first_name} {m.last_name}" for m in members]
    return members, names


def whatsapp_problem(phone: str, whatsapp_on: str | None, country: str) -> tuple[str, str]:
    """(digits, "") if WhatsApp reaches the number, else ("", why)."""
    if not whatsapp_on:
        return "", "no_whatsapp_consent"
    if not phone:
        return "", "no_phone"
    digits = phones.international(phone, country)
    if digits is None:
        return "", "bad_phone"
    if not phones.is_mobile(digits):
        return "", "not_mobile"
    return digits, ""


def _reach(person: Person, raw_email: str, phone: str, whatsapp_on: str | None, country: str, route: str,
           opted_out: bool, kind: str) -> None:
    if kind == "info" and opted_out:
        person.missing.append("info_opt_out")
        return
    channels = ROUTE_CHANNELS[route]
    if "whatsapp" in channels:
        digits, why = whatsapp_problem(phone, whatsapp_on, country)
        person.whatsapp = digits
        if why:
            person.missing.append(why)
    if "email" in channels and not (route == "whatsapp_else_email" and person.whatsapp):
        if raw_email.strip():
            person.email = raw_email.strip()
        else:
            person.missing.insert(0, "no_email")


def resolve(s: Session, a: Audience, route: str, kind: str, default_lang: str) -> tuple[list[Person], list[str]]:
    """Everyone the audience means, with their addresses for the chosen way; contacts that are the same person for
    several members (a parent of two children) appear once."""
    members, names = _members(s, a, today().isoformat())
    people: list[Person] = []
    contacts: dict[tuple[str, str, str], Person] = {}
    for m in members:
        lang = m.language if m.language in LANGUAGES else default_lang
        name = f"{m.first_name} {m.last_name}"
        p = Person(f"m{m.id}", m.id, None, name, [], lang)
        _reach(p, m.email, m.phone, m.whatsapp_on, m.country or "DE", route, m.info_opt_out, kind)
        people.append(p)
        if not a.contacts:
            continue
        for c in m.contacts:
            if not c.receives_messages:
                continue
            key = (fold(c.name), c.email.strip().lower(), phones.international(c.phone, m.country or "DE") or "")
            same = contacts.get(key)
            if same is not None:
                if name not in same.about:
                    same.about.append(name)
                continue
            cp = Person(f"c{c.id}", m.id, c.id, c.name, [name], lang)
            _reach(cp, c.email, c.phone, c.whatsapp_on, m.country or "DE", route, c.info_opt_out, kind)
            contacts[key] = cp
            people.append(cp)
    return people, names


class PersonOut(Out):
    key: str
    member_id: int | None
    contact_id: int | None
    name: str
    about: list[str]
    email: str
    whatsapp: str  # +49 170 …: the international number, "" if WhatsApp does not reach them
    missing: list[str]  # why a chosen channel does not reach them: no_email, no_whatsapp_consent, info_opt_out, …
    reachable: bool


Subject = Line


class FileIn(In):
    number: int = Field(ge=1, le=999, description="How the text shows a picture: ![what it is](picture:<number>). A "
                                                  "picture the text does not show, and every PDF, is attached.")
    file: Annotated[str, StringConstraints(max_length=filecheck.MAX_FILE * 4 // 3 + 200)] = Field(
        description="The file as a data URL: a PDF as it is, a picture is made anew without metadata.")
    name: Annotated[str, StringConstraints(max_length=120)] = ""


class Compose(In):
    audience: Audience
    route: Route = Field(description="both: e-mail and WhatsApp; email or whatsapp only; whatsapp_else_email: "
                                     "WhatsApp, and e-mail for whoever WhatsApp does not reach.")
    kind: Kind = Field(description="info: members and contacts who opted out of information do not get it; duty: "
                                   "obligatory (fees, invitations to the general meeting), it reaches everyone.")
    subject: Subject = ""
    body: Annotated[str, StringConstraints(min_length=1, max_length=10000)] = Field(
        description="Markdown; a line break stays one.")
    reply_to: Email = ""
    files: list[FileIn] = Field(default_factory=list, max_length=MAX_FILES,
                                description="Go with the e-mails (together at most 6.5 MB), not with WhatsApp.")


class Preview(Out):
    people: list[PersonOut]
    audience_names: list[str]
    email_count: int  # e-mails that go out (an address shared by several people gets one)
    whatsapp_count: int
    unreachable: int
    whatsapp_mode: WhatsAppMode
    email_ready: bool
    whatsapp_ready: bool  # links mode is always ready
    warnings: list[str]  # subject_missing, template_text_long, email_not_set_up, whatsapp_not_set_up
    blocking: list[str]  # the warnings that stop sending
    release_way: releases.Way  # so many addresses wait for a release or a grace period before anything goes out
    release_minutes: int


def whatsapp_text(subject: str, body: str) -> str:
    """The WhatsApp text: the subject in bold above the body (asterisks in the subject would end the bold)."""
    plain = richtext.text(body, "whatsapp")
    return f"*{subject.replace('*', '∗')}*\n\n{plain}" if subject else plain


def _checks(cfg: MessageSettings, channels: Set[str], subject: str, body: str) -> list[str]:
    warnings = []
    if "email" in channels and not subject:
        warnings.append("subject_missing")
    if "email" in channels and not email_ready(cfg):
        warnings.append("email_not_set_up")
    if "whatsapp" in channels and cfg.whatsapp_mode == "api" and not whatsapp_api_ready(cfg):
        warnings.append("whatsapp_not_set_up")
    if ("whatsapp" in channels and cfg.whatsapp_mode == "api" and cfg.whatsapp_template
            and len(outbox.template_parameter(whatsapp_text(subject, body))) > TEMPLATE_TEXT_LIMIT):
        warnings.append("template_text_long")
    return warnings


def _used(people: list[Person]) -> set[str]:
    return {c for x in people for c, a in (("email", x.email), ("whatsapp", x.whatsapp)) if a}


def _preview(s: Session, p: Compose, lang: str) -> tuple[Preview, list[Person]]:
    people, names = resolve(s, p.audience, p.route, p.kind, lang)
    cfg = sending_settings(s)
    emails = {x.email.lower() for x in people if x.email}
    numbers = {x.whatsapp for x in people if x.whatsapp}
    channels = ROUTE_CHANNELS[p.route] if p.route != "whatsapp_else_email" else (_used(people) or {"whatsapp"})
    warnings = _checks(cfg, channels, p.subject, p.body)
    out = [PersonOut(key=x.key, member_id=x.member_id, contact_id=x.contact_id, name=x.name, about=x.about,
                     email=x.email, whatsapp=f"+{x.whatsapp}" if x.whatsapp else "", missing=x.missing,
                     reachable=bool(x.email or x.whatsapp)) for x in people]
    return Preview(people=out, audience_names=names, email_count=len(emails), whatsapp_count=len(numbers),
                   unreachable=sum(1 for x in out if not x.reachable), whatsapp_mode=cfg.whatsapp_mode,
                   email_ready=email_ready(cfg),
                   whatsapp_ready=cfg.whatsapp_mode == "links" or whatsapp_api_ready(cfg), warnings=warnings,
                   blocking=[w for w in warnings if w in BLOCKING],
                   release_way=releases.message_way(s, len(emails) + len(numbers)),
                   release_minutes=releases.load(s).messages_minutes), people


def preview(s: Session, p: Compose, lang: str) -> tuple[Preview, list[Person]]:
    """Who a message would reach (also for coaches: app/attendance/coach.py)."""
    return _preview(s, p, lang)


@command("message_preview", "Who a message would reach, by which channel, and who cannot be reached (and why). "
         "Sends nothing.", input=Compose, output=Preview, method="POST", path="/messages/preview", write=False,
         tag="messages")
def message_preview(ctx: Context, p: Compose) -> Preview:
    modules.require(ctx, "messages")
    return _preview(ctx.session, p, ctx.lang)[0]


# --- consent right before sending -----------------------------------------------------------------------------------

def _still(s: Session, key: str, channel: str, address: str, kind: str) -> str:
    """"" if the person behind `key` may still get the message at `address`, else why not."""
    contact: MemberContact | None = None
    if key.startswith("c"):
        contact = s.get(MemberContact, int(key[1:]))
        if contact is None:
            return "removed"
        member = s.get(Member, contact.member_id)
    else:
        member = s.get(Member, int(key[1:]))
    if member is None:
        return "removed"
    if member.archived_on is not None:  # archived members get no messages, nor do their contacts for them
        return "archived"
    if contact is not None and not contact.receives_messages:
        return "not_receiving"
    opted_out = contact.info_opt_out if contact is not None else member.info_opt_out
    if kind == "info" and opted_out:
        return "info_opt_out"
    raw_email = contact.email if contact is not None else member.email
    if channel == "email":
        return "" if raw_email.strip().lower() == address.lower() else "address_changed"
    phone = contact.phone if contact is not None else member.phone
    consent = contact.whatsapp_on if contact is not None else member.whatsapp_on
    digits, why = whatsapp_problem(phone, consent, member.country or "DE")
    if why:
        return why
    return "" if digits == address else "address_changed"


def still_reaches(s: Session, r: MessageRecipient, kind: str) -> str:
    """"" if at least one person behind the recipient may still get the message, else the reason of the first."""
    reasons = [_still(s, key, r.channel, r.address, kind) for key in json.loads(r.people or "[]")]
    if not reasons:
        return ""
    return "" if "" in reasons else reasons[0]


# --- the log ---------------------------------------------------------------------------------------------------------

class RecipientOut(Out):
    id: int
    member_id: int | None
    name: str
    about: str
    channel: Channel
    address: str  # "" once cleared after the retention time
    # pending | sending | sent | demo (would be sent: demo mode) | failed | skipped | open | opened | done
    status: str
    error: str  # a code (consent_withdrawn …, see the web app) or an SMTP/HTTP code
    sent_at: str | None
    # to send by hand, where everyone gets their own text (payment requests): this recipient's, for who may see fees
    text: str = ""
    link_text: bool = False  # whether a wa.me link may carry it


class MessageOut(Out):
    id: int
    created_at: str
    created_by: str
    audience_kind: str
    audience_names: list[str]
    channels: list[Channel]
    route: Route
    kind: Kind
    whatsapp_mode: str
    subject: str
    body_cleared: bool
    counts: dict[str, int]  # recipients per status
    total: int
    job: worker.JobOut | None  # the newest sending job
    release: releases.ReleaseOut | None  # it waits before it goes out, or did (releases.py)


class FileOut(Out):
    id: int
    number: int
    name: str
    media_type: str
    size: int
    in_text: bool  # a picture the text shows; the others are attached


class MessageDetail(MessageOut):
    body: str
    body_html: str  # the text as it looks in an e-mail ("" with own_texts)
    files: list[FileOut]
    own_texts: bool  # everyone gets their own text (payment requests, reminders): `body` only says what it was
    editable: bool  # it waits, and its subject and text can still be changed (message_update)
    # the text for WhatsApp (subject in bold above the body), "" with own_texts; the web app builds the wa.me links
    whatsapp_text: str
    link_text: bool  # whether a wa.me link may carry the text (false: too long, open the chat and paste it)
    unsure: int  # recipients handed to the server when it stopped: "Continue" asks what to do with them
    eta_seconds: int | None  # while the job runs: about how long the rest takes
    recipients: list[RecipientOut]


class MessagePage(Out):
    total: int
    items: list[MessageOut]


def named(people: Iterable[tuple[int | None, str]]) -> dict[str, str]:
    """The names a message's log entry shows with the member each belongs to (a contact: their child; None: nobody of
    the member list), as the columns of `Message`: `forget_member` finds the names by the ids."""
    rows = list(people)
    return {"audience_names": json.dumps([name for _, name in rows], ensure_ascii=False),
            "audience_ids": json.dumps([mid or 0 for mid, _ in rows])}


def _files(s: Session, message_id: int) -> list[tuple[MessageFile, StoredFile]]:
    return list(s.execute(select(MessageFile, StoredFile).join(StoredFile, StoredFile.id == MessageFile.file_id)
                          .where(MessageFile.message_id == message_id).order_by(MessageFile.id)))


def drop_files(s: Session, message_ids: Collection[int]) -> None:
    """The files of these messages are not needed any more."""
    files = list(s.scalars(select(StoredFile).join(MessageFile, MessageFile.file_id == StoredFile.id).where(
        MessageFile.message_id.in_(message_ids))))
    s.execute(delete(MessageFile).where(MessageFile.message_id.in_(message_ids)))
    for f in files:
        filestore.delete(s, f)


def _add_files(s: Session, m: Message, files: list[FileIn]) -> None:
    if len({f.number for f in files}) != len(files):
        raise CommandError("message_file_numbers", 400)
    total = 0
    for f in files:
        ready = filecheck.parse(f.file, f.name)
        total += len(ready.data)
        if total > FILES_LIMIT:
            raise CommandError("message_files_too_large", 400, "6.5 MB")
        stored = filestore.store().save(s, ready.name, ready.media_type, ready.data, f"message:{m.id}")
        s.add(MessageFile(message_id=m.id, file_id=stored.id, number=f.number))
    s.flush()


def drop_signature(s: Session, recipient_id: int) -> None:
    """A signature waiting for this recipient's e-mail (membership_letter.py) is not needed any more."""
    s.execute(delete(MessageSignature).where(MessageSignature.recipient_id == recipient_id))


def forget_member(s: Session, member_id: int) -> None:
    """A member is deleted for good (archive.py): the log forgets them. Recipient rows of the member or of their
    contacts lose name, "for whom" and address (shown as "deleted person"); a name among the chosen members of a
    message goes too. Status and time stay, so the counts of a message do not change."""
    m = s.get(Member, member_id)
    if m is None:
        return
    keys = {f"m{member_id}"} | {f"c{c.id}" for c in m.contacts}
    contact_ids = [c.id for c in m.contacts]
    rows = s.scalars(select(MessageRecipient).where(or_(
        MessageRecipient.member_id == member_id, MessageRecipient.contact_id.in_(contact_ids),
        *(MessageRecipient.people.like(f'%"{k}"%') for k in keys))))
    touched: set[int] = set()
    for r in rows:
        if keys & set(json.loads(r.people or "[]")) or r.member_id == member_id or r.contact_id in contact_ids:
            r.name, r.about, r.address = "", "", ""
            drop_signature(s, r.id)
            touched.add(r.message_id)
    # chosen by id (the name may have changed since): their place in the names goes, whatever it said
    chosen = s.scalars(select(Message).where(Message.audience_kind == "members",
                                             Message.audience_ids.like(f"%{member_id}%")))
    for msg in chosen:
        ids, names = json.loads(msg.audience_ids), json.loads(msg.audience_names)
        if member_id in ids and len(ids) == len(names):
            names = ["" if i == member_id else name for i, name in zip(ids, names, strict=True)]
            msg.audience_names = json.dumps(names, ensure_ascii=False)
            touched.add(msg.id)
    # a message to nobody else: its subject and text were about this person alone
    for msg in s.scalars(select(Message).where(Message.id.in_(touched))):
        others = s.scalar(select(func.count()).select_from(MessageRecipient).where(
            MessageRecipient.message_id == msg.id, MessageRecipient.name != ""))
        if not others:
            msg.subject, msg.body = "", ""
            drop_files(s, [msg.id])
            msg.body_cleared_at = msg.body_cleared_at or utcnow()


def _counts(s: Session, ids: list[int]) -> dict[int, dict[str, int]]:
    out: dict[int, dict[str, int]] = {i: {} for i in ids}
    for mid, status, n in s.execute(select(MessageRecipient.message_id, MessageRecipient.status, func.count())
                                    .where(MessageRecipient.message_id.in_(ids))
                                    .group_by(MessageRecipient.message_id, MessageRecipient.status)).all():
        out[mid][status] = n
    return out


def _jobs(s: Session, ids: list[int]) -> dict[int, Job]:
    out: dict[int, Job] = {}
    for job in s.scalars(select(Job).where(Job.kind == "message", Job.target_id.in_(ids)).order_by(Job.id)):
        if job.target_id is not None:
            out[job.target_id] = job
    return out


def _logged(text: str, lang: str) -> str:
    """Automatic e-mails keep the code of their log text (automails.queue)."""
    return text_of(text, lang) if text.startswith("automail_log_") else text


def _message_out(ctx: Context, m: Message, counts: dict[str, int], job: Job | None) -> MessageOut:
    lang = ctx.lang
    channels = [c for c in m.channels.split(",") if c in ("email", "whatsapp")]
    return MessageOut(id=m.id, created_at=m.created_at, created_by=m.created_by, audience_kind=m.audience_kind,
                      audience_names=[n or text_of("person_deleted", lang) for n in json.loads(m.audience_names)],
                      channels=channels,
                      route=m.route if m.route in ROUTE_CHANNELS else "both",
                      kind="duty" if m.kind == "duty" else "info", whatsapp_mode=m.whatsapp_mode,
                      subject=_logged(m.subject, lang), body_cleared=m.body_cleared_at is not None, counts=counts,
                      total=sum(counts.values()), job=worker.job_out(job, lang) if job else None,
                      release=releases.out(ctx, releases.latest(ctx.session, message_id=m.id)))


def _eta(s: Session, m: Message, job: Job | None) -> int | None:
    if job is None or job.status not in worker.ACTIVE:
        return None
    cfg = load_settings(s)
    left = dict(s.execute(select(MessageRecipient.channel, func.count()).where(
        MessageRecipient.message_id == m.id, MessageRecipient.status.in_(("pending", "sending")))
        .group_by(MessageRecipient.channel)).all())
    return int(max(left.get("email", 0) * 60 / max(cfg.email_per_minute, 1),
                   left.get("whatsapp", 0) * 60 / max(cfg.whatsapp_per_minute, 1), 0))


def _recipient_out(s: Session, m: Message, r: MessageRecipient, job_active: bool, lang: str = "en") -> RecipientOut:
    status, error = r.status, r.error
    if status in ("open", "opened") and r.address:
        # by hand: consent or number may be gone since the message was made; such a one is not offered any more
        why = still_reaches(s, r, m.kind) or _request_withdrawn(s, r, m.purpose)
        if why:
            status, error = "skipped", why
    if status == "sending" and not job_active:
        status = "unsure"
    return RecipientOut(id=r.id, member_id=r.member_id, name=r.name or text_of("person_deleted", lang),
                        about=r.about, channel=r.channel,
                        address=(f"+{r.address}" if r.channel == "whatsapp" and r.address else r.address),
                        status=status, error=error, sent_at=r.sent_at)


def _own_texts(ctx: Context, m: Message, rows: Iterable[MessageRecipient], recipients: list[RecipientOut]) -> None:
    """Fill in each recipient's own text of a payment request still to be sent by hand. What somebody owes is for who
    may see the fees; the messages role sees the list only."""
    from . import payrequests
    from .feeruns import fee_settings

    s = ctx.session
    items = {r.id: (r.fee_item_id, r.lang or m.lang) for r in rows if r.channel == "whatsapp" and r.fee_item_id}
    if not items or not m.body or not (ctx.rights is None or roles.allows(ctx.rights, "fees")):
        return
    f, head = fee_settings(s), payrequests.letterhead(s)
    for r in recipients:
        if r.id in items and r.status in ("open", "opened") and r.address:
            item_id, lang = items[r.id]
            r.text = payrequests.whatsapp(s, item_id, lang, r.name, m.reminder_level, m.id, f, head)
            r.link_text = len(r.text) <= LINK_TEXT_LIMIT


def _detail(ctx: Context, m: Message) -> MessageDetail:
    s, lang = ctx.session, ctx.lang
    job = _jobs(s, [m.id]).get(m.id)
    active = job is not None and job.status in worker.ACTIVE
    rows = list(s.scalars(select(MessageRecipient).where(MessageRecipient.message_id == m.id)
                          .order_by(MessageRecipient.channel, MessageRecipient.name.collate("vh_fold"),
                                    MessageRecipient.id)))
    recipients = [_recipient_out(s, m, r, active, lang) for r in rows]
    waits = releases.active(s, message_id=m.id) is not None
    if not waits:  # nothing to send by hand before the release
        _own_texts(ctx, m, rows, recipients)
    counts: dict[str, int] = {}
    for r in recipients:
        counts[r.status] = counts.get(r.status, 0) + 1
    base = _message_out(ctx, m, counts, job)
    own = m.fee_run_id is not None or bool(m.reminder_level) or any(r.fee_item_id or r.mail_ref for r in rows)
    body = _logged(m.body, lang)
    text = whatsapp_text(base.subject, body) if body and not own and not waits else ""
    files = _files(s, m.id)
    src = {f.number: f"/api/v1/messages/{m.id}/files/{f.id}" for f, x in files if x.media_type.startswith("image/")}
    shown = richtext.pictures(body) & set(src) if files else set()
    return MessageDetail(**base.model_dump(), body=body, body_html="" if own else richtext.html(body, src.get),
                         files=[FileOut(id=f.id, number=f.number, name=x.name, media_type=x.media_type, size=x.size,
                                        in_text=f.number in shown) for f, x in files],
                         own_texts=own, whatsapp_text=text,
                         editable=waits and not own and m.body_cleared_at is None,
                         link_text=bool(text) and len(text) <= LINK_TEXT_LIMIT, unsure=counts.get("unsure", 0),
                         eta_seconds=_eta(s, m, job), recipients=recipients)


def _load(s: Session, message_id: int) -> Message:
    m = s.get(Message, message_id)
    if m is None:
        raise NotFound()
    return m


class PageIn(In):
    limit: int = Field(default=50, ge=1, le=200)
    offset: int = Field(default=0, ge=0)


@command("message_list", "Sent messages, newest first, with counts per status and the sending job (without the "
         "texts; message_get has them).", input=PageIn, output=MessagePage, method="GET", path="/messages",
         tag="messages")
def message_list(ctx: Context, p: PageIn) -> MessagePage:
    modules.require(ctx, "messages")
    s = ctx.session
    total = s.scalar(select(func.count()).select_from(Message)) or 0
    rows = list(s.scalars(select(Message).order_by(Message.id.desc()).limit(p.limit).offset(p.offset)))
    ids = [m.id for m in rows]
    counts, job_of = _counts(s, ids), _jobs(s, ids)
    return MessagePage(total=total, items=[_message_out(ctx, m, counts[m.id], job_of.get(m.id)) for m in rows])


@command("message_get", "One message with its text and every recipient, their channel and status.", input=ById,
         output=MessageDetail, method="GET", path="/messages/{id}", tag="messages")
def message_get(ctx: Context, p: ById) -> MessageDetail:
    modules.require(ctx, "messages")
    return _detail(ctx, _load(ctx.session, p.id))


class FileRef(In):
    id: int
    file_id: int


@command("message_file", "A file that goes out with a message (a picture of its text, an attachment).", input=FileRef,
         output=None, method="GET", path="/messages/{id}/files/{file_id}", tag="messages")
def message_file(ctx: Context, p: FileRef) -> FileResult:
    modules.require(ctx, "messages")
    s = ctx.session
    row = s.get(MessageFile, p.file_id)
    if row is None or row.message_id != p.id:
        raise NotFound()
    f = s.get_one(StoredFile, row.file_id)
    return FileResult(filestore.read(f), f.media_type, f.sha256[:16], filename=f.name)


# --- sending ---------------------------------------------------------------------------------------------------------

def _refuse(warnings: list[str]) -> None:
    """The first blocking warning as an error (the same checks the preview shows)."""
    for code in ("email_not_set_up", "whatsapp_not_set_up"):
        if code in warnings:
            raise CommandError(code, 409)
    if "subject_missing" in warnings:
        raise CommandError("subject_required", 400)
    if "template_text_long" in warnings:
        raise CommandError("template_text_long", 400, TEMPLATE_TEXT_LIMIT)


def _unfinished_job(s: Session, message_id: int) -> Job | None:
    """A job of the message that has not ended yet (a cancelled one may still be at its last recipient)."""
    return s.scalar(select(Job).where(Job.kind == "message", Job.target_id == message_id,
                                      Job.finished_at.is_(None)))


def _start(ctx: Context, m: Message) -> None:
    if demoguard.active():
        # the demo sends nothing: what would go out is marked so at once ("would be sent")
        ctx.session.execute(update(MessageRecipient).where(
            MessageRecipient.message_id == m.id, MessageRecipient.status == "pending").values(
            status="demo", sent_at=utcnow()))
        if m.reminder_level:  # it counts as in a real club
            from .payments import papers

            for item_id in ctx.session.scalars(select(MessageRecipient.fee_item_id).where(
                    MessageRecipient.message_id == m.id, MessageRecipient.status == "demo").distinct()):
                papers.reminder_sent(ctx.session, m.id, item_id or 0)
        return
    pending = ctx.session.scalar(select(func.count()).select_from(MessageRecipient).where(
        MessageRecipient.message_id == m.id, MessageRecipient.status == "pending")) or 0
    if pending:
        worker.create(ctx, "message", m.id, pending)


def start_job(ctx: Context, m: Message, *, released: bool = False) -> None:
    """Send a message whose recipients stand: at once, or once it is released (releases.py). `released`: what it
    belongs to was released already."""
    if released or not releases.hold_message(ctx, m):
        _start(ctx, m)


def start_released(ctx: Context, message_id: int) -> None:
    m = _load(ctx.session, message_id)
    releases.tell_modules(ctx.session, m.id, True)
    _start(ctx, m)


def _not_waiting(s: Session, m: Message) -> None:
    if releases.active(s, message_id=m.id) is not None:
        raise CommandError("message_waiting", 409)


def _footer_about(names: list[str], first: str) -> list[str]:
    out: list[str] = []
    for n in names:
        if n and n != first and n not in out:
            out.append(n)
    return out


@command("message_send", "Send a message: e-mails (and WhatsApp over the club's number) go out in the background, "
         "follow the job; WhatsApp without a club number is listed to send by hand. A message to many may wait first "
         "(release_settings; `release` in the answer).",
         input=Compose, output=MessageDetail, method="POST", path="/messages", tag="messages")
def message_send(ctx: Context, p: Compose) -> MessageDetail:
    modules.require(ctx, "messages")
    return _detail(ctx, send(ctx, p))


def send(ctx: Context, p: Compose) -> Message:
    """Make the message and start sending it (also for coaches, through their link: app/attendance/coach.py)."""
    s = ctx.session
    cfg = sending_settings(s)
    preview, people = _preview(s, p, ctx.lang)
    _refuse(preview.warnings)
    used = _used(people)
    chosen = list(s.scalars(select(Member.id).where(Member.id.in_(p.audience.ids)).order_by(
        Member.last_name.collate("vh_fold"), Member.first_name.collate("vh_fold"), Member.id))) \
        if p.audience.kind == "members" else []
    m = Message(created_by=ctx.actor, audience_kind=p.audience.kind,
                audience_names=json.dumps(preview.audience_names, ensure_ascii=False),
                audience_ids=json.dumps(chosen),
                channels=",".join(c for c in ("email", "whatsapp") if c in used),
                whatsapp_mode=cfg.whatsapp_mode if "whatsapp" in used else "", subject=p.subject, body=p.body,
                reply_to=p.reply_to or cfg.reply_to, lang=ctx.lang, kind=p.kind, route=p.route)
    s.add(m)
    s.flush()
    # one row per channel and address; people sharing it get one message that names them all
    rows: dict[tuple[str, str], tuple[MessageRecipient, list[str], list[str]]] = {}
    for x in people:
        for channel, address in (("email", x.email), ("whatsapp", x.whatsapp)):
            if not address:
                continue
            key = (channel, address.lower())
            if key not in rows:
                status = "open" if channel == "whatsapp" and cfg.whatsapp_mode == "links" else "pending"
                row = MessageRecipient(message_id=m.id, member_id=x.member_id, contact_id=x.contact_id, name=x.name,
                                       channel=channel, address=address, lang=x.lang, status=status)
                rows[key] = (row, [], [])
                s.add(row)
            row, keys, covered = rows[key]
            keys.append(x.key)
            covered.extend(x.about if x.contact_id else [x.name])
            row.as_member = row.as_member or x.contact_id is None
    if not rows:
        raise CommandError("no_recipients", 400)
    if p.files:
        if "email" not in used:
            raise CommandError("message_files_need_email", 400)
        _add_files(s, m, p.files)
    for row, keys, covered in rows.values():
        row.people = json.dumps(keys)
        row.about = ", ".join(_footer_about(covered, row.name if row.as_member else ""))
    s.flush()
    start_job(ctx, m)
    s.flush()
    return m


@command("message_approve", "Release a message that waits (release_settings): it goes out now, or once the grace "
         "period after the release has ended. Not with an API token, and by somebody else than who sent it if the "
         "club wants that.", input=releases.ApproveIn, output=MessageDetail, method="POST",
         path="/messages/{id}/approve", tag="messages")
def message_approve(ctx: Context, p: releases.ApproveIn) -> MessageDetail:
    modules.require(ctx, "messages")
    m = _load(ctx.session, p.id)
    releases.approve(ctx, releases.active(ctx.session, message_id=m.id), p.release_id)
    ctx.session.flush()
    return _detail(ctx, m)


@command("message_withdraw", "Take back a message that waits for its release or its grace period: nobody gets it. It "
         "stays in the log.", input=ById, output=MessageDetail, method="POST", path="/messages/{id}/withdraw",
         tag="messages")
def message_withdraw(ctx: Context, p: ById) -> MessageDetail:
    modules.require(ctx, "messages")
    s = ctx.session
    m = _load(s, p.id)
    releases.withdraw(ctx, releases.active(s, message_id=m.id))
    s.execute(update(MessageRecipient).where(
        MessageRecipient.message_id == m.id, MessageRecipient.status.in_(("pending", "open"))).values(
        status="skipped", error="withdrawn"))
    releases.tell_modules(s, m.id, False)
    s.flush()
    return _detail(ctx, m)


class TextUpdate(In):
    id: int
    subject: Subject | None = None
    body: Annotated[str, StringConstraints(min_length=1, max_length=10000)] | None = None


@command("message_update", "Change the subject or text of a message that waits for its release or its grace period. "
         "A release given before does not count for the new text, and the grace period begins again. Messages whose "
         "texts Vereinsheim makes (payment requests, invitations) can only be taken back.", input=TextUpdate,
         output=MessageDetail, method="PATCH", path="/messages/{id}", tag="messages")
def message_update(ctx: Context, p: TextUpdate) -> MessageDetail:
    modules.require(ctx, "messages")
    s = ctx.session
    m = _load(s, p.id)
    hold = releases.active(s, message_id=m.id)
    if hold is None or not _detail(ctx, m).editable:
        raise CommandError("message_fixed", 409)
    subject, body = m.subject if p.subject is None else p.subject, m.body if p.body is None else p.body
    if (subject, body) != (m.subject, m.body):
        _refuse([w for w in _checks(sending_settings(s), set(m.channels.split(",")), subject, body)
                 if w in ("subject_missing", "template_text_long")])
        m.subject, m.body = subject, body
        releases.renew(ctx, hold)
    return _detail(ctx, m)


class ResumeIn(In):
    id: int
    unsure: Literal["ask", "resend", "skip"] = Field(
        default="ask", description="Recipients handed to the server when it stopped may have got it: ask (refuse "
                                   "while there are some), resend, or skip them (counted as sent).")


@command("message_resume", "Send again to the recipients not reached yet (failed, or left when a job was cancelled "
         "or interrupted).", input=ResumeIn, output=MessageDetail, method="POST", path="/messages/{id}/resume",
         tag="messages")
def message_resume(ctx: Context, p: ResumeIn) -> MessageDetail:
    modules.require(ctx, "messages")
    s = ctx.session
    m = _load(s, p.id)
    _not_waiting(s, m)
    if _unfinished_job(s, m.id):
        raise CommandError("message_sending", 409)
    if m.body_cleared_at is not None:
        raise CommandError("message_text_gone", 409)
    sending = MessageRecipient.message_id == m.id, MessageRecipient.status == "sending"
    unsure = s.scalar(select(func.count()).select_from(MessageRecipient).where(*sending)) or 0
    if unsure and p.unsure == "ask":
        raise CommandError("message_unsure", 409, unsure)
    if unsure:
        if p.unsure == "skip":  # counted as sent, so no signature waits for it any more
            s.execute(delete(MessageSignature).where(MessageSignature.recipient_id.in_(
                select(MessageRecipient.id).where(*sending))))
        s.execute(update(MessageRecipient).where(*sending).values(
            status="pending" if p.unsure == "resend" else "sent", error="" if p.unsure == "resend" else "unsure"))
        if p.unsure == "skip" and m.reminder_level:  # counted as sent, so the reminders count too
            from .payments import papers

            for item_id in s.scalars(select(MessageRecipient.fee_item_id).where(
                    MessageRecipient.message_id == m.id, MessageRecipient.error == "unsure").distinct()):
                papers.reminder_sent(s, m.id, item_id or 0)
    if m.whatsapp_mode == "api" and load_settings(s).whatsapp_mode == "links":
        # switched to sending from one's own phone meanwhile: who has not got it is listed to send by hand
        listed = s.scalars(select(MessageRecipient).where(
            MessageRecipient.message_id == m.id, MessageRecipient.channel == "whatsapp",
            MessageRecipient.status.in_(("pending", "failed")))).all()
        for r in listed:
            r.status, r.error = "open", ""
        if listed:
            m.whatsapp_mode = "links"
            s.flush()
            if not s.scalar(select(func.count()).select_from(MessageRecipient).where(
                    MessageRecipient.message_id == m.id, MessageRecipient.status.in_(("pending", "failed")))):
                return _detail(ctx, m)
    s.execute(update(MessageRecipient).where(MessageRecipient.message_id == m.id, MessageRecipient.status == "failed")
              .values(status="pending", error=""))
    channels = set(s.scalars(select(MessageRecipient.channel).where(
        MessageRecipient.message_id == m.id, MessageRecipient.status == "pending").distinct()))
    if not channels:
        if unsure:  # the decision was all there was to do
            s.flush()
            return _detail(ctx, m)
        raise CommandError("nothing_to_send", 409)
    _refuse(_checks(sending_settings(s), channels, m.subject, m.body))
    _start(ctx, m)
    s.flush()
    return _detail(ctx, m)


@command("message_cancel", "Stop sending a message; who has not got it yet stays open and can be sent to later "
         "(Continue).", input=ById, output=MessageDetail, method="POST", path="/messages/{id}/cancel",
         tag="messages")
def message_cancel(ctx: Context, p: ById) -> MessageDetail:
    modules.require(ctx, "messages")
    s = ctx.session
    m = _load(s, p.id)
    job = s.scalar(select(Job).where(Job.kind == "message", Job.target_id == m.id, Job.status.in_(worker.ACTIVE)))
    if job is not None:
        job.status = "cancelled"  # the worker sets finished_at once the job has really stopped
    s.flush()
    return _detail(ctx, m)


class MarkIn(In):
    id: int
    recipient_id: int
    status: Literal["open", "opened", "done"]


@command("message_recipient_mark", "WhatsApp sent by hand: mark a recipient as opened in WhatsApp, done (ticked "
         "off) or open again; answers the marked recipient only.", input=MarkIn, output=RecipientOut,
         method="POST", path="/messages/{id}/recipients/{recipient_id}", tag="messages")
def message_recipient_mark(ctx: Context, p: MarkIn) -> RecipientOut:
    modules.require(ctx, "messages")
    s = ctx.session
    m = _load(s, p.id)
    r = s.get(MessageRecipient, p.recipient_id)
    if r is None or r.message_id != m.id:
        raise NotFound()
    if r.channel != "whatsapp" or r.status not in ("open", "opened", "done"):
        raise CommandError("not_by_hand", 409)
    if r.fee_item_id is not None and not (ctx.rights is None or roles.allows(ctx.rights, "fees")):
        raise CommandError("forbidden", 403)  # who cannot read the text cannot have sent it
    _not_waiting(s, m)
    if p.status in ("opened", "done") and r.status != "done":
        if why := still_reaches(s, r, m.kind) or _request_withdrawn(s, r, m.purpose):
            raise CommandError({"run_cancelled": "request_run_cancelled", "paid_meanwhile": "request_settled"}.get(
                why, "recipient_gone"), 409, why)
    if r.status == "done" and p.status != "done" and r.fee_item_id is not None:
        # a tick set by mistake may be taken back, but not once something was built on it
        from .payments import papers

        if _request_withdrawn(s, r) or (m.reminder_level and papers.reminded_again(s, m.id, r.fee_item_id)):
            raise CommandError("tick_stays", 409)
    if p.status == "done":
        r.sent_at = r.sent_at or utcnow()
    elif r.status == "done":
        r.sent_at = None
    r.status = p.status
    s.flush()
    if m.reminder_level and r.fee_item_id is not None:  # a reminder counts once somebody got it
        from .payments import papers

        (papers.reminder_sent if r.status == "done" else papers.reminder_unsent)(s, m.id, r.fee_item_id)
    out = _recipient_out(s, m, r, False, ctx.lang)
    _own_texts(ctx, m, [r], [out])
    return out


@command("message_delete", "Delete a message from the log with its recipients (not while it is being sent, nor "
         "while a cancelled job is still at its last recipient).", input=ById, output=Ok, method="DELETE",
         path="/messages/{id}", tag="messages")
def message_delete(ctx: Context, p: ById) -> Ok:
    modules.require(ctx, "messages")
    s = ctx.session
    m = _load(s, p.id)
    _not_waiting(s, m)
    if _unfinished_job(s, m.id):
        raise CommandError("message_sending", 409)
    s.execute(delete(Job).where(Job.kind == "message", Job.target_id == m.id))
    drop_files(s, [m.id])
    s.delete(m)
    return Ok()


# --- unsubscribe from information ------------------------------------------------------------------------------------

class TokenIn(In):
    token: Annotated[str, StringConstraints(min_length=20, max_length=100)]


class UnsubscribePage(Out):
    first_name: str


def _unsubscribe_link(s: Session, token: str, client_ip: str) -> tuple[PersonalLink, list[str]]:
    link = links.resolve(s, "unsubscribe", token, client_ip)
    try:
        keys = [k for k in json.loads(link.label) if isinstance(k, str) and k[:1] in ("m", "c") and k[1:].isdigit()]
    except ValueError:
        keys = []
    if not keys:
        raise CommandError("link_invalid", 404)
    return link, keys


def _first_name(s: Session, key: str) -> str:
    if key.startswith("m"):
        member = s.get(Member, int(key[1:]))
        return member.first_name if member else ""
    contact = s.get(MemberContact, int(key[1:]))
    return contact.name.split()[0] if contact and contact.name.split() else ""


@command("unsubscribe_page", "Whom an unsubscribe link of an information e-mail is for: the first name only "
         "(public, with the link's token).", input=TokenIn, output=UnsubscribePage, method="POST",
         path="/public/unsubscribe/page", access="link", tag="messages", write=False)
def unsubscribe_page(ctx: Context, p: TokenIn) -> UnsubscribePage:
    _, keys = _unsubscribe_link(ctx.session, p.token, ctx.client_ip)
    return UnsubscribePage(first_name=_first_name(ctx.session, keys[0]))


@command("unsubscribe_confirm", "Unsubscribe from the club's information messages (public, with the link's token); "
         "obligatory messages (fees, general meeting) still come.", input=TokenIn, output=Ok, method="POST",
         path="/public/unsubscribe/confirm", access="link", tag="messages")
def unsubscribe_confirm(ctx: Context, p: TokenIn) -> Ok:
    s = ctx.session
    link, keys = _unsubscribe_link(s, p.token, ctx.client_ip)
    for key in keys:
        person = s.get(Member, int(key[1:])) if key.startswith("m") else s.get(MemberContact, int(key[1:]))
        if person is not None:
            person.info_opt_out = True
    links.use(link)
    ctx.actor = links.actor(link)
    return Ok()


# --- the background job -----------------------------------------------------------------------------------------------

def footer(lang: str, club: str, about: str, as_member: bool, own: "owntexts.Texts | None" = None) -> str:
    """Why the recipient gets the e-mail (the club's own text if it has one)."""
    own = own or owntexts.Texts()

    def said(key: str, **values: str) -> str:
        text = own(key, lang, club=club, **values)
        return text.replace(f"{club}.", club) if club.endswith(".") else text  # "… e.V.", not "… e.V.."

    if as_member:
        text = said("mail_footer_member")
        return f"{text}\n{text_of('mail_footer_also', lang, about)}" if about else text
    if about:
        return said("mail_footer_contact", about=about)
    return said("mail_footer_member")


def unsubscribe_line(s: Session, lang: str, people: list[str], member_id: int | None) -> str:
    """For information e-mails: a personal link to unsubscribe (or a hint where no public address is set)."""
    base = app_settings().public_url
    if not base:
        return text_of("mail_unsubscribe_reply", lang)
    made = links.make(s, "unsubscribe", member_id=member_id, label=json.dumps(people), days=UNSUBSCRIBE_DAYS)
    return text_of("mail_unsubscribe", lang, f"{base}/unsubscribe#{made.token}")


@dataclass
class _Claim:
    rid: int
    channel: str
    address: str
    name: str
    lang: str
    about: str
    as_member: bool
    unsubscribe: str
    cfg: MessageSettings
    fee_item_id: int | None = None  # a payment request: the text and files are made for this claim
    level: int = 0  # a payment reminder (1 or 2)
    purpose: str = ""  # "prenotice": the pre-notification of a changed debit
    message_id: int = 0
    mail_ref: str = ""  # an e-mail of a module with its own text and files (MAIL_BUILDERS)


# E-mails a module makes per recipient (MessageRecipient.mail_ref "<kind>:<id>", e.g. a coach's statement): the
# builder gives subject, text and files in the recipient's language; `withdrawn` says why one must not go out any
# more ("" if it may). Registered by the module on import, so this file does not know the modules.
MailBuilder = Callable[[Session, int, str, str], tuple[str, str, list[tuple[str, str, bytes]]]]
Withdrawn = Callable[[Session, int], str]
# `session.info` key: the id of the recipient that builder or `withdrawn` is asked for (what belongs to one e-mail
# only, like a signature given for it, cannot be found by the number in `mail_ref`)
RECIPIENT = "message_recipient"
SIGNATURE_HOURS = 24  # how long a signature given on screen waits for its e-mail
MAIL_BUILDERS: dict[str, tuple[MailBuilder, Withdrawn]] = {}
# mail_ref kind -> told once the e-mail was handed over (True) or could not be (False)
MAIL_DONE: dict[str, Callable[[Session, int, bool], None]] = {}
# mail_ref kind -> the text saying why the recipient gets it ({0}: the club), where they need not be a member
MAIL_FOOTERS: dict[str, str] = {}


def _ref(mail_ref: str) -> tuple[tuple[MailBuilder, Withdrawn], int] | None:
    kind, _, ident = mail_ref.partition(":")
    found = MAIL_BUILDERS.get(kind)
    return (found, int(ident)) if found and ident.isdigit() else None


def _request_withdrawn(s: Session, r: MessageRecipient, purpose: str = "") -> str:
    """A payment request whose fee run is no longer final (cancelled after it was queued) does not go out, nor a
    request or reminder of a claim settled meanwhile (a list to send by hand may wait for days), nor a module's e-mail
    its builder withdraws."""
    if r.mail_ref:
        found = _ref(r.mail_ref)
        s.info[RECIPIENT] = r.id
        return found[0][1](s, found[1]) if found else "run_cancelled"
    if r.fee_item_id is None:
        return ""
    from .models import FeeItem, FeeRun

    item = s.get(FeeItem, r.fee_item_id)
    run = s.get(FeeRun, item.run_id) if item else None
    if run is None or run.status != "final":
        return "run_cancelled"
    if purpose == "":
        from . import payrequests

        if not payrequests.open_of(s, r.fee_item_id):
            return "paid_meanwhile"
    return ""


def _claim(run: worker.Run, rid: int, kind: str, fallback_lang: str, club: str) -> _Claim | None | str:
    """In one transaction: is the job still running (not cancelled), is the way still set up, may the recipient
    still get it; then mark them "sending". Returns the claim, None to skip this one, or "stop"."""

    def go(s: Session) -> _Claim | None | str:
        job = s.get(Job, run.job_id)
        if job is None or job.status != "running" or run.stopping():
            return "stop"
        r = s.get(MessageRecipient, rid)
        if r is None or r.status != "pending":
            return None
        cfg = sending_settings(s)
        if r.channel == "email" and not email_ready(cfg):
            raise worker.JobFailed("email_not_set_up")
        if r.channel == "whatsapp" and not whatsapp_api_ready(cfg):
            raise worker.JobFailed("whatsapp_not_set_up")  # set up again, or switched to by hand meanwhile
        msg = s.get(Message, r.message_id)
        level, purpose = (msg.reminder_level, msg.purpose) if msg is not None else (0, "")
        why = still_reaches(s, r, kind) or _request_withdrawn(s, r, purpose)
        if why:
            r.status, r.error = "skipped", why
            drop_signature(s, rid)
            job.failed += 1
            return None
        unsubscribe = ""
        if r.channel == "email" and kind == "info":
            unsubscribe = unsubscribe_line(s, r.lang or fallback_lang, json.loads(r.people or "[]"), r.member_id)
        r.status = "sending"
        return _Claim(rid, r.channel, r.address, r.name, r.lang or fallback_lang, r.about, r.as_member,
                      unsubscribe, cfg, fee_item_id=r.fee_item_id, level=level, purpose=purpose,
                      message_id=r.message_id, mail_ref=r.mail_ref)

    return worker.write(go)


def _result(run: worker.Run, rid: int, status: str, error: str, external: str) -> None:
    def go(s: Session) -> None:
        r = s.get(MessageRecipient, rid)
        if r is not None:
            r.status, r.error, r.external_id = status, error, external
            if status in ("sent", "demo"):
                r.sent_at = utcnow()
            if status != "failed":  # a failed one can be sent again from the log
                drop_signature(s, rid)
        job = s.get(Job, run.job_id)
        if job is not None:
            if status in ("sent", "demo"):
                job.done += 1
            else:
                job.failed += 1

    worker.write(go)


def _told(mail_ref: str, status: str) -> None:
    kind, _, ident = mail_ref.partition(":")
    if (tell := MAIL_DONE.get(kind)) is not None and status != "demo":
        worker.write(lambda s: tell(s, int(ident), status == "sent"))


_STYLE = ("body{margin:0;padding:16px;font:16px/1.5 -apple-system,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;"
          "color:#1f2328;background:#fff}.m{max-width:640px;margin:0 auto}h1,h2,h3{line-height:1.25}"
          "table{border-collapse:collapse}th,td{border:1px solid #c8ccd1;padding:4px 8px}"
          "blockquote{margin:0;padding-left:12px;border-left:3px solid #c8ccd1}"
          ".f{margin-top:24px;padding-top:12px;border-top:1px solid #c8ccd1;font-size:13px;color:#59636e}")


@dataclass
class _Letter:
    """A message's text and files as its e-mails carry them."""

    plain: str
    html: str
    pictures: list[tuple[str, str, bytes]]  # (Content-ID, media type, bytes) of the pictures in the text
    attached: list[tuple[str, str, bytes]]  # (name, media type, bytes)

    def page(self, club: str, why: str, unsubscribe: str) -> str:
        foot = "<br>".join(richtext.with_links(line) for line in f"{club}\n{why}\n{unsubscribe}".strip().split("\n"))
        return (f'<!doctype html><html><head><meta charset="utf-8"><style>{_STYLE}</style></head><body><div class="m">'
                f'{self.html}<div class="f">{foot}</div></div></body></html>')


def _letter(message_id: int, body: str) -> _Letter:
    with db.session() as s:
        files = [(f.number, x.name, x.media_type, filestore.read(x)) for f, x in _files(s, message_id)]
    shown = richtext.pictures(body)
    inside = {n: (f"picture{n}@vereinsheim", kind, data) for n, _, kind, data in files
              if n in shown and kind.startswith("image/")}
    return _written(body, inside, [(name, kind, data) for n, name, kind, data in files if n not in inside])


def _written(body: str, inside: dict[int, tuple[str, str, bytes]], attached: list[tuple[str, str, bytes]]) -> _Letter:
    """A Markdown text as an e-mail: `inside` the pictures it shows, by their number."""
    return _Letter(plain=richtext.text(body),
                   html=richtext.html(body, lambda n: f"cid:{inside[n][0]}" if n in inside else None),
                   pictures=list(inside.values()),
                   attached=attached)


@worker.handler("message")
def send_job(run: worker.Run) -> Iterator[worker.Step]:
    """Send to every pending recipient of the message, one by one; the worker throttles per channel. A failure of
    one recipient is logged at it; a failure that would hit every further one (login refused, server unreachable,
    template refused) stops the job, and the rest stays pending for "Continue"."""
    with db.session() as s:
        m = s.get(Message, run.target_id)
        if m is None:
            return
        club = club_name(s)
        own = owntexts.load(s)
        subject, body, reply_to, kind, fallback = m.subject, m.body, m.reply_to, m.kind, m.lang
        message_id = m.id
        rows = list(s.execute(select(MessageRecipient.id, MessageRecipient.channel).where(
            MessageRecipient.message_id == m.id, MessageRecipient.status == "pending").order_by(MessageRecipient.id)))
        cfg = sending_settings(s)
    everyones: _Letter | None = None  # the text everyone gets, made once
    mailer: outbox.Mailer | None = None
    cloud: outbox.WhatsAppCloud | None = None
    try:
        for rid, channel in rows:
            per_minute = cfg.email_per_minute if channel == "email" else cfg.whatsapp_per_minute
            yield worker.Step(channel, 60.0 / max(per_minute, 1))
            claim = _claim(run, rid, kind, fallback, club)
            if claim == "stop":
                return
            if claim is None or isinstance(claim, str):
                continue
            cfg = claim.cfg
            status, error, external = "sent", "", ""
            try:
                if demoguard.active():
                    status = "demo"  # a job left from before demo mode: still nothing goes out
                elif claim.channel == "email":
                    if mailer is None:
                        mailer = outbox.Mailer(cfg, crypto.decrypt(cfg.smtp_password_enc))
                    own_subject, own_body = subject, body
                    files: list[tuple[str, str, bytes]] = []
                    letter: _Letter | None = None  # a text with formatting: HTML too
                    if claim.fee_item_id is not None:  # a payment request: its own text, PDF and QR code
                        from . import payrequests

                        with db.session() as rs:
                            if claim.purpose == "prenotice":
                                from .payments.papers import prenotice

                                own_subject, prenotice_lines = prenotice(rs, rs.get_one(FeeItem, claim.fee_item_id),
                                                                         claim.lang)
                                own_body = richtext.join(
                                    [own("pr_mail_hello", claim.lang, name=claim.name), "",
                                     *prenotice_lines], "\n")
                            else:
                                own_subject, own_body, files = payrequests.mail(rs, claim.fee_item_id, claim.lang,
                                                                                claim.name, claim.level,
                                                                                claim.message_id)
                    elif claim.mail_ref and (found := _ref(claim.mail_ref)) is not None:
                        with db.session() as rs:
                            rs.info[RECIPIENT] = rid
                            own_subject, own_body, files = found[0][0](rs, found[1], claim.lang, claim.name)
                    else:
                        letter = everyones = everyones or _letter(message_id, body)
                    if isinstance(own_body, richtext.Markdown):
                        letter = _written(own_body, {n: (f"picture{n}@vereinsheim", *own_body.pictures[n])
                                                     for n in richtext.pictures(own_body) & own_body.pictures.keys()},
                                          files)
                    if letter is not None:
                        own_body, files = letter.plain, letter.attached
                    reason = MAIL_FOOTERS.get(claim.mail_ref.partition(":")[0])
                    why = text_of(reason, claim.lang, club) if reason else \
                        footer(claim.lang, club, claim.about, claim.as_member, own)
                    text = f"{own_body}\n\n-- \n{club}\n{why}\n"
                    if claim.unsubscribe:
                        text += f"{claim.unsubscribe}\n"
                    msg = outbox.email(cfg.sender_address, cfg.sender_name or club, claim.address, claim.name,
                                       own_subject, text, reply_to, attachments=files,
                                       html=letter.page(club, why, claim.unsubscribe) if letter else "",
                                       pictures=letter.pictures if letter else None)
                    mailer.send(msg)
                else:
                    if cloud is None:
                        cloud = _cloud(cfg)
                    own_text = whatsapp_text(subject, body)
                    if claim.fee_item_id is not None:  # a payment request or reminder: this payer's text
                        from . import payrequests

                        with db.session() as rs:
                            own_text = payrequests.whatsapp(rs, claim.fee_item_id, claim.lang, claim.name,
                                                            claim.level, claim.message_id)
                        if cfg.whatsapp_template and len(outbox.template_parameter(own_text)) > TEMPLATE_TEXT_LIMIT:
                            raise outbox.SendError("template_text_long")
                    external = cloud.send(claim.address, own_text, claim.lang)
            except outbox.SendError as exc:
                status, error = "failed", exc.reason
                if exc.fatal:
                    _result(run, rid, status, error, "")
                    _told(claim.mail_ref, status)
                    raise worker.JobFailed("send_failed", exc.reason) from exc
            except Exception as exc:  # one bad recipient (an address or name that cannot be built) must not stop all
                status, error = "failed", f"internal:{type(exc).__name__}"
                if type(exc).__name__ == "RunNotFinal":  # payrequests: the run was cancelled right now
                    status, error = "skipped", "run_cancelled"
                elif type(exc).__name__ == "PaidMeanwhile":  # a reminder of a claim settled right now
                    status, error = "skipped", "paid_meanwhile"
            _result(run, rid, status, error, external)
            _told(claim.mail_ref, status)
            if status in ("sent", "demo") and claim.level and claim.fee_item_id is not None:
                from .payments.papers import reminder_sent

                message_id, item_id = claim.message_id, claim.fee_item_id

                def counted(s: Session, m: int = message_id, i: int = item_id) -> None:
                    reminder_sent(s, m, i)

                worker.write(counted)
    finally:
        if mailer is not None:
            mailer.close()


def signature_too_old(created_at: str) -> bool:
    """Whether a signature given with a message of that time still counts: what it was given for may have changed."""
    return created_at < (datetime.now(UTC) - timedelta(hours=SIGNATURE_HOURS)).replace(microsecond=0).isoformat()


@worker.housekeeping
def drop_old_signatures() -> None:
    """Signatures whose e-mail did not go out in time: gone, and the log says that it has to be signed again."""
    with db.session(write=True) as s:
        busy = set(s.scalars(select(Job.target_id).where(Job.kind == "message", Job.finished_at.is_(None))))
        for r, created_at in s.execute(select(MessageRecipient, Message.created_at).join(
                MessageSignature, MessageSignature.recipient_id == MessageRecipient.id).join(
                Message, Message.id == MessageRecipient.message_id)).all():
            if r.message_id in busy or not signature_too_old(created_at):
                continue
            if r.status in ("pending", "failed", "sending"):
                r.status, r.error = "skipped", "sign_again"
            drop_signature(s, r.id)


@worker.housekeeping
def clear_old_texts() -> None:
    """Clear the body, the addresses and the error texts of messages older than `keep_days` (the log of names and
    status stays); drop expired unsubscribe links."""
    with db.session(write=True) as s:
        cfg = load_settings(s)
        now = utcnow()
        s.execute(delete(PersonalLink).where(PersonalLink.kind == "unsubscribe", PersonalLink.expires_at < now))
        # jobs whose message went while they waited (a sign-up deleted: automails.forget)
        s.execute(delete(Job).where(Job.kind == "message", Job.status == "done", Job.finished_at.is_not(None),
                                    Job.target_id.not_in(select(Message.id))))
        limit = (datetime.now(UTC) - timedelta(days=cfg.keep_days)).replace(microsecond=0).isoformat()
        busy = select(Job.target_id).where(Job.kind == "message", Job.finished_at.is_(None))
        waiting = select(ReleaseHold.message_id).where(ReleaseHold.message_id.is_not(None),
                                                       ReleaseHold.state.in_(releases.ACTIVE))
        old = list(s.scalars(select(Message.id).where(Message.body_cleared_at.is_(None), Message.created_at < limit,
                                                      Message.id.not_in(busy), Message.id.not_in(waiting))))
        if not old:
            return
        s.execute(update(Message).where(Message.id.in_(old)).values(body="", body_cleared_at=now))
        drop_files(s, old)
        s.execute(update(MessageRecipient).where(MessageRecipient.message_id.in_(old)).values(address="", error=""))
        s.execute(update(MessageRecipient).where(  # nothing left to send by hand
            MessageRecipient.message_id.in_(old), MessageRecipient.status.in_(("open", "opened"))).values(
            status="skipped", error="text_gone"))
        s.execute(update(Job).where(Job.kind == "message", Job.target_id.in_(old)).values(error=""))
