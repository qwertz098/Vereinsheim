"""Sign-up portal (module "portal"): the board makes a personal link for a new member; the person opens it, enters
their data, answers the consent texts and gives the SEPA mandate (where the club collects by direct debit; else they
agree to pay by transfer after a payment request, and give an IBAN or other account details if they like). The
portal only takes data in, it never shows any (plan: "Das Portal kann nur Daten abgeben, nie Daten lesen"): the page
gets the club's look and the texts, nothing about any member. What is sent waits as an application until the board
accepts it (a member is made) or deletes it.

The link's token travels in the address's fragment (/join#<token>), which browsers never send to a server, and the
page sends it in the request body; it never appears in an address a server or proxy logs.
"""

import hashlib
import json
import re
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, ValidationError, model_validator
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from . import automails, consents, crypto, db, demoguard, documents, iban, links, messages, modules, worker
from . import settings as club_settings
from .commands import CommandError, Context, NotFound, audit, command, input_error
from .dates import age_on, shown, today
from .feeruns import creditor_address, fee_settings, uses_sepa
from .i18n import message
from .members import (
    ACCOUNT_MAX,
    ContactIn,
    Country,
    Day,
    MemberCreate,
    Phone,
    account_masked,
    account_text,
    member_create,
)
from .models import Application, ConsentText, Member, MemberFee, PersonalLink, utcnow
from .schemas import ById, Email, Empty, In, Language, Name, Ok, Out, ShortText

MODULE = "portal"
RECEIVED, ACCEPTED = "joinreceived", "joinaccepted"  # the kinds of `mail_ref` (automails.py)


# --- links -----------------------------------------------------------------------------------------------------------

class JoinLinkIn(In):
    label: Annotated[str, StringConstraints(max_length=200)] = ""  # for the board: whom it is for
    days: int = Field(default=30, ge=1, le=365)


class JoinLinkOut(Out):
    id: int
    label: str
    created_at: str
    expires_at: str | None
    used_at: str | None
    revoked: bool


class JoinLinkMade(JoinLinkOut):
    path: str  # /join#<token>: shown only now


class JoinLinkList(Out):
    items: list[JoinLinkOut]


def _link_out(link: PersonalLink) -> JoinLinkOut:
    return JoinLinkOut(id=link.id, label=link.label, created_at=link.created_at, expires_at=link.expires_at,
                       used_at=link.used_at, revoked=link.revoked_at is not None)


@command("join_link_create", "Make a personal sign-up link for one new member (valid for `days`, usable once). The "
         "token is in this answer only.", input=JoinLinkIn, output=JoinLinkMade, method="POST", path="/portal/links",
         tag="portal")
def join_link_create(ctx: Context, p: JoinLinkIn) -> JoinLinkMade:
    modules.require(ctx, MODULE)
    made = links.make(ctx.session, "join", label=p.label, days=p.days)
    return JoinLinkMade(**_link_out(made.link).model_dump(), path=f"/join#{made.token}")


def cleanup(s: Session) -> None:
    """Delete what the portal no longer needs after the kept days (portal settings, default 90): sign-ups that were
    never accepted, and sign-up and cancellation links that were used, revoked or expired (their labels name
    people). Also hourly (`_cleanup_hourly`), so it does not wait for somebody to open the lists."""
    days = consents.portal_settings(s).keep_days
    limit = (datetime.now(UTC) - timedelta(days=days)).replace(microsecond=0).isoformat()
    for a in s.scalars(select(Application).where(Application.accepted_at.is_(None), Application.created_at < limit)):
        automails.forget(s, f"{RECEIVED}:{a.id}")
        s.delete(a)
    for link in s.scalars(select(PersonalLink).where(PersonalLink.kind.in_(("join", "cancel")), or_(
            PersonalLink.used_at < limit, PersonalLink.revoked_at < limit, PersonalLink.expires_at < limit))):
        s.delete(link)


@worker.housekeeping
def _cleanup_hourly() -> None:
    with db.session(write=True) as s:
        cleanup(s)


@command("join_link_list", "Sign-up links: open, used, expired or revoked (newest first). Links done for longer than "
         "the kept days are deleted.", input=Empty, output=JoinLinkList, method="GET", path="/portal/links",
         tag="portal", write=True, audit=False)
def join_link_list(ctx: Context, _: Empty) -> JoinLinkList:
    modules.require(ctx, MODULE)
    cleanup(ctx.session)
    rows = ctx.session.scalars(select(PersonalLink).where(PersonalLink.kind == "join")
                               .order_by(PersonalLink.id.desc()))
    return JoinLinkList(items=[_link_out(link) for link in rows])


@command("join_link_revoke", "Stop a sign-up link at once.", input=ById, output=JoinLinkOut, method="POST",
         path="/portal/links/{id}/revoke", tag="portal")
def join_link_revoke(ctx: Context, p: ById) -> JoinLinkOut:
    modules.require(ctx, MODULE)
    link = ctx.session.get(PersonalLink, p.id)
    if link is None or link.kind != "join":
        raise NotFound()
    links.revoke(link)
    return _link_out(link)


@command("join_link_delete", "Delete a sign-up link with its label (an open one stops working).", input=ById,
         output=Ok, method="DELETE", path="/portal/links/{id}", tag="portal")
def join_link_delete(ctx: Context, p: ById) -> Ok:
    modules.require(ctx, MODULE)
    link = ctx.session.get(PersonalLink, p.id)
    if link is None or link.kind != "join":
        raise NotFound()
    ctx.session.delete(link)
    return Ok()


# --- the public page -------------------------------------------------------------------------------------------------


class Mandate(Out):
    creditor_name: str
    creditor_address: str
    creditor_id: str
    mandate_text: str  # the mandate wording in the reader's language


class WhatsApp(Out):
    """The consent to messages by WhatsApp, worded for an adult (own phone) and for a parent or guardian (their
    phone); the page shows one, and the application PDF prints exactly that one."""

    adult: str
    guardian: str


class Payment(Out):
    """Without direct debit: how the fees are paid, to agree to instead of a mandate."""

    text: str  # the wording in the reader's language
    currency: str


class JoinPage(Out):
    club: str
    texts: list[consents.PublicText]
    mandate: Mandate | None  # set when the club collects fees by direct debit
    payment: Payment | None  # set when the club charges fees without direct debit
    sepa: bool  # IBANs only of SEPA countries (direct debit); else any IBAN or other account details
    whatsapp: WhatsApp | None  # set when the club sends messages (module "messages")


MANDATE = {
    "en": "I authorise {creditor} to collect payments from my account by SEPA direct debit. At the same time I "
          "instruct my bank to pay the direct debits drawn by {creditor} on my account. Note: I can demand a refund "
          "of the debited amount within eight weeks, starting with the debit date, under the conditions agreed "
          "with my bank. Creditor identifier: {creditor_id}. The mandate reference will be sent to me.",
    "de": "Ich ermächtige {creditor}, Zahlungen von meinem Konto mittels SEPA-Lastschrift einzuziehen. Zugleich weise "
          "ich mein Kreditinstitut an, die von {creditor} auf mein Konto gezogenen Lastschriften einzulösen. Hinweis: "
          "Ich kann innerhalb von acht Wochen, beginnend mit dem Belastungsdatum, die Erstattung des belasteten "
          "Betrages verlangen. Es gelten dabei die mit meinem Kreditinstitut vereinbarten Bedingungen. "
          "Gläubiger-Identifikationsnummer: {creditor_id}. Die Mandatsreferenz wird mir gesondert mitgeteilt.",
}
RETURN_FEE = {
    "en": " If a direct debit is returned for a reason I am responsible for (for example, too little money in the "
          "account), I bear the bank's fees for it.",
    "de": " Wird eine Lastschrift aus einem Grund zurückgegeben, den ich zu vertreten habe (zum Beispiel mangels "
          "Deckung), trage ich die dafür anfallenden Bankgebühren.",
}


def _had_fee_clause(mandate_text: str) -> bool:
    """Whether the mandate wording shown at sign-up held the clause on passing on return fees (any language)."""
    return any(clause.strip() and clause.strip() in mandate_text for clause in RETURN_FEE.values())


def _mandate(s: Session, lang: str) -> Mandate | None:
    if not modules.enabled(s).get("fees") or not uses_sepa(s):
        return None
    f = fee_settings(s)
    if not (f.creditor_name and f.creditor_id):
        return None
    text = (MANDATE.get(lang) or MANDATE["en"]).format(creditor=f.creditor_name, creditor_id=f.creditor_id)
    if consents.portal_settings(s).return_fee_clause:
        text += RETURN_FEE.get(lang) or RETURN_FEE["en"]
    return Mandate(creditor_name=f.creditor_name, creditor_address=creditor_address(f), creditor_id=f.creditor_id,
                   mandate_text=text)


def _payment(s: Session, lang: str) -> Payment | None:
    if not modules.enabled(s).get("fees") or uses_sepa(s):
        return None
    club = club_settings.load(s, "look", club_settings.ClubLook).name
    return Payment(text=message("join_payment_transfer", lang, club),
                   currency=club_settings.currency(s))


def _whatsapp(s: Session, lang: str) -> WhatsApp | None:
    if not modules.enabled(s).get("messages"):
        return None
    club = club_settings.load(s, "look", club_settings.ClubLook).name
    return WhatsApp(adult=message("whatsapp_consent_adult", lang, club),
                    guardian=message("whatsapp_consent_guardian", lang, club))


def _portal_on(s: Session) -> None:
    if not modules.enabled(s).get(MODULE):
        raise CommandError("link_invalid", 404)  # strangers learn nothing about the club's set-up


@command("join_page", "What the sign-up page shows (public, with the link's token): the club, the texts to answer "
         "and the mandate wording. Nothing about any member.", input=links.TokenIn, output=JoinPage, method="POST",
         path="/public/join/page", access="link", tag="portal", write=False)
def join_page(ctx: Context, p: links.TokenIn) -> JoinPage:
    s = ctx.session
    _portal_on(s)
    links.resolve(s, "join", p.token, ctx.client_ip)
    look = club_settings.load(s, "look", club_settings.ClubLook)
    return JoinPage(club=look.name, texts=consents.public_texts(s, ctx.lang), mandate=_mandate(s, ctx.lang),
                    payment=_payment(s, ctx.lang), sepa=uses_sepa(s), whatsapp=_whatsapp(s, ctx.lang))


class JoinContact(In):
    """A guardian or emergency contact as the sign-up form takes it: what a stranger may set, nothing else (no
    WhatsApp consent, no notes, no ids)."""

    kind: Literal["guardian", "emergency"]
    name: Name
    relation: Annotated[str, StringConstraints(max_length=60)] = ""
    phone: Phone = ""
    email: Email = ""


class JoinPerson(In):
    first_name: Name
    last_name: Name
    birth_date: Day
    gender: Annotated[str, StringConstraints(pattern=r"^(|f|m|d)$")] = ""
    street: ShortText
    postcode: Annotated[str, StringConstraints(min_length=1, max_length=12)]
    city: ShortText
    country: Country = "DE"
    phone: Phone = ""
    email: Email = ""
    language: Language = ""
    contacts: list[JoinContact] = Field(default=[], max_length=2)


class JoinIn(links.TokenIn):
    """One person per link; a family signs up with one link per person."""

    person: JoinPerson
    wants_to_join_on: Day | None = None
    account_holder: ShortText = ""
    iban: Annotated[str, StringConstraints(max_length=42)] = ""
    account_details: Annotated[str, StringConstraints(max_length=ACCOUNT_MAX)] = ""  # without direct debit: no IBAN
    mandate_agreed: bool = False
    payment_agreed: bool = False  # without direct debit: agrees to pay by transfer (JoinPage.payment)
    answers: dict[int, bool] = {}  # consent text id -> agreed
    message: Annotated[str, StringConstraints(max_length=2000)] = ""  # a note to the board
    whatsapp: bool = False  # the signer agrees to club messages by WhatsApp (an adult: own phone; else theirs)
    signature: documents.SignatureIn | None = None  # drawn on screen; required
    signed_by: Annotated[str, StringConstraints(max_length=200)] = ""  # who signs (for a child: a guardian); required
    place: Annotated[str, StringConstraints(max_length=200)] = ""  # where it is signed; default the city
    # The mandate needs the account holder's signature (Kristian, 2026-12-20: "Zweite Unterschrift"): the signer is
    # the account holder, or the account holder signs too, in the same form.
    holder_is_signer: bool = True
    holder_signature: documents.SignatureIn | None = None

    @model_validator(mode="after")
    def _join_day(self) -> "JoinIn":
        day = self.wants_to_join_on
        if day is not None and not (today() - timedelta(days=31) <= day <= today() + timedelta(days=366)):
            raise ValueError("wants_to_join_on must lie between a month ago and a year ahead")
        return self


def _minor(p: JoinPerson) -> bool:
    return age_on(p.birth_date, today()) < 18


def _submit_hash(p: JoinIn) -> str:
    return hashlib.sha256(p.model_dump_json(exclude={"token"}).encode()).hexdigest()


@command("join_submit", "Send a sign-up (public, with the link's token). It waits for the board; the link is used "
         "up. Nothing is sent back but \"received\".", input=JoinIn, output=Ok, method="POST",
         path="/public/join/submit", access="link", tag="portal")
def join_submit(ctx: Context, p: JoinIn) -> Ok:
    s = ctx.session
    _portal_on(s)
    digest = _submit_hash(p)
    try:
        link = links.resolve(s, "join", p.token, ctx.client_ip)
    except CommandError as exc:
        # The same sign-up sent again (the answer to the first send got lost): it arrived, say so.
        used = links.find(s, p.token)
        if exc.code == "link_invalid" and used is not None and used.kind == "join" and used.used_at and (
                earlier := s.scalar(select(Application.id).where(Application.link_id == used.id,
                                                                 Application.submit_hash == digest))):
            ctx.audit_target = str(earlier)
            return Ok()
        raise
    minor = _minor(p.person)
    if minor and not any(c.kind == "guardian" for c in p.person.contacts):
        raise CommandError("guardian_required", 400)
    if p.signature is None:
        raise CommandError("signature_required", 400)
    signer = " ".join(p.signed_by.split())
    if not signer:
        raise CommandError("signer_required", 400, paths=["signed_by"])
    mandate = _mandate(s, ctx.lang)
    payment = _payment(s, ctx.lang)
    sepa_on = uses_sepa(s)
    if payment is not None and not p.payment_agreed:
        raise CommandError("payment_consent_required", 400, paths=["payment_agreed"])
    details = account_text(p.account_details)
    if details and (sepa_on or p.iban):
        raise CommandError("account_both" if p.iban else "sepa_off", 400, paths=["account_details"])
    if details and demoguard.active():
        raise CommandError("demo_account", 400, paths=["account_details"])
    if details and not p.account_holder:
        raise CommandError("account_holder_missing", 400)
    if p.iban:
        value = iban.normalise(p.iban)
        if problem := iban.problem(value, sepa_only=sepa_on):
            raise CommandError(f"bad_iban_{problem}", 400, iban.masked(value) or value[:4])
        if not demoguard.iban_allowed(value):
            raise CommandError("demo_iban", 400, demoguard.TEST_IBANS[0], paths=["iban"])
        if not p.account_holder:
            raise CommandError("account_holder_missing", 400)
        if mandate is not None and not p.mandate_agreed:
            raise CommandError("mandate_required", 400)
        # the mandate needs the account holder's signature; a transfer needs no signature of the holder
        if sepa_on and p.holder_is_signer and _fold(p.account_holder) != _fold(signer):
            raise CommandError("account_holder_not_signer", 400, paths=["account_holder"])
        if sepa_on and not p.holder_is_signer and p.holder_signature is None:
            raise CommandError("holder_signature_required", 400, paths=["holder_signature"])
    consents.check_answers(s, p.answers, ctx.lang, sign_up=True)
    whatsapp = _whatsapp(s, ctx.lang)
    phone = ""
    if p.whatsapp and whatsapp is not None:  # the consent is the signer's, to the signer's own phone
        phone = p.person.phone if not minor else next(
            (c.phone for c in p.person.contacts if c.kind == "guardian" and _fold(c.name) == _fold(signer)), "")
        if not phone:
            raise CommandError("whatsapp_no_phone", 400, paths=["whatsapp"])
    data = p.model_dump(mode="json", exclude={"token"})
    data["account_details"] = details
    data["mandate_agreed"] = bool(p.mandate_agreed and mandate is not None)
    data["payment_text"] = payment.text if payment is not None else ""  # the wording as shown
    f = fee_settings(s)
    data |= {
        "lang": ctx.lang, "minor": minor, "signed_by": signer,
        "mandate_text": mandate.mandate_text if mandate and p.iban else "",  # the wording as shown
        "creditor": {"name": f.creditor_name, "address": creditor_address(f), "id": f.creditor_id} if mandate else {},
        "whatsapp": bool(phone), "whatsapp_phone": phone,
        "whatsapp_text": (whatsapp.guardian if minor else whatsapp.adult) if phone and whatsapp else "",
    }
    if p.holder_is_signer or not sepa_on:
        data["holder_signature"] = None
    application = Application(link_id=link.id, display_name=f"{p.person.first_name} {p.person.last_name}",
                              data_enc=crypto.encrypt(json.dumps(data, ensure_ascii=False)), submit_hash=digest)
    s.add(application)
    links.use(link)
    s.flush()
    ctx.actor = links.actor(link)
    ctx.audit_target = str(application.id)
    to = _applicant(data) if automails.on(s, "join") else None
    if to is not None:
        automails.queue(ctx, RECEIVED, "automail_log_received", [(to, application.id)])
    return Ok()


# --- confirmations by e-mail (automails.py) --------------------------------------------------------------------------

_LINKLIKE = re.compile(r"[/@\\]|\bwww\b|\w\w\.([a-z]{2,}|[A-Z]{2,})\b")


def _applicant(data: dict) -> automails.To | None:
    """Whom to tell that a sign-up arrived: the grown-up, or for a minor the guardian who signed, else another
    guardian with an address (never the child). Nobody if the name looks like a link: a stranger chooses both the name
    and the address, and the club's server must not carry their advertisement."""
    person = data["person"]
    lang = person["language"] or data["lang"]
    name = f"{person['first_name']} {person['last_name']}"
    if data["minor"]:
        guardians = [c for c in person["contacts"] if c["kind"] == "guardian" and c["email"]]
        guardians.sort(key=lambda c: not automails.same_name(c["name"], data["signed_by"]))
        to = automails.To(guardians[0]["name"], guardians[0]["email"], about=name, lang=lang) if guardians else None
    else:
        to = automails.To(name, person["email"], lang=lang) if person["email"] else None
    return None if to is None or _LINKLIKE.search(f"{to.name} {name}") or len(to.name) > 100 else to


def _received_mail(s: Session, application_id: int, lang: str, name: str) -> automails.Mail:
    return automails.text(s, f"{RECEIVED}:{application_id}", lang, name, "auto_join_received",
                          message("auto_not_you", lang))


def _received_gone(s: Session, application_id: int) -> str:
    return "" if s.get(Application, application_id) else "removed"


def _accepted_mail(s: Session, member_id: int, lang: str, name: str) -> automails.Mail:
    """The membership is confirmed; with a mandate also its reference, as the mandate's wording promises."""
    m = s.get_one(Member, member_id)
    mandate = message("auto_mandate", lang, m.mandate_ref, fee_settings(s).creditor_id) \
        if m.mandate_ref and m.mandate_signed_on and uses_sepa(s) else ""
    return automails.text(s, f"{ACCEPTED}:{member_id}", lang, name, "auto_join_accepted",
                          message("auto_member_no", lang, m.member_no) if m.member_no else "", mandate,
                          date=shown(m.joined_on, lang))


def _accepted_gone(s: Session, member_id: int) -> str:
    return "" if s.get(Member, member_id) else "removed"


automails.register("join", RECEIVED, _received_mail, _received_gone)
automails.register("join", ACCEPTED, _accepted_mail, _accepted_gone)
messages.MAIL_FOOTERS[RECEIVED] = "auto_footer_join"


def _fold(name: str) -> str:
    return " ".join(name.casefold().split())


# --- applications for the board --------------------------------------------------------------------------------------

class ApplicationRow(Out):
    id: int
    display_name: str
    created_at: str
    link_label: str
    member_id: int | None  # set once accepted
    accepted_at: str | None


class ApplicationList(Out):
    items: list[ApplicationRow]
    waiting: int  # not accepted yet
    keep_days: int  # waiting ones older than this are deleted


class AnsweredText(Out):
    id: int
    topic: str
    title: str
    version: int
    current: bool  # still the version asked today
    agreed: bool


class Duplicate(Out):
    id: int
    name: str
    member_no: str | None
    archived: bool = False  # an archived former member: join them again on their page instead of accepting


class ApplicationOut(ApplicationRow):
    person: JoinPerson | None  # None after accepting: the data went into the member
    wants_to_join_on: date | None
    account_holder: str
    iban_masked: str
    account_masked: str  # account details that are no IBAN, masked
    mandate_agreed: bool
    payment_agreed: bool  # without direct debit: agreed to pay by transfer
    answers: list[AnsweredText]
    message: str
    possible_duplicates: list[Duplicate]  # members with the same name and birth date


def _decrypt(a: Application) -> dict:
    try:
        return json.loads(crypto.decrypt(a.data_enc))
    except crypto.InvalidToken as exc:
        raise CommandError("data_key_wrong", 500) from exc


def _row(a: Application, labels: dict[int, str]) -> ApplicationRow:
    return ApplicationRow(id=a.id, display_name=a.display_name, created_at=a.created_at,
                          link_label=labels.get(a.link_id or 0, ""), member_id=a.member_id, accepted_at=a.accepted_at)


def _labels(s: Session, link_ids: list[int | None]) -> dict[int, str]:
    ids = [i for i in link_ids if i]
    return dict(s.execute(select(PersonalLink.id, PersonalLink.label).where(PersonalLink.id.in_(ids))).all())


@command("application_list", "Sign-ups sent through the portal, the newest first. Sign-ups not accepted within the "
         "kept days (portal settings) are deleted.", input=Empty, output=ApplicationList, method="GET",
         path="/portal/applications", tag="portal", write=True, audit=False)
def application_list(ctx: Context, _: Empty) -> ApplicationList:
    modules.require(ctx, MODULE)
    s = ctx.session
    cleanup(s)
    s.flush()
    rows = list(s.scalars(select(Application).order_by(Application.id.desc()).limit(500)))
    labels = _labels(s, [a.link_id for a in rows])
    waiting = s.scalar(select(func.count()).select_from(Application).where(Application.accepted_at.is_(None))) or 0
    return ApplicationList(items=[_row(a, labels) for a in rows], waiting=waiting,
                           keep_days=consents.portal_settings(s).keep_days)


def _load(s: Session, application_id: int) -> Application:
    a = s.get(Application, application_id)
    if a is None:
        raise NotFound()
    return a


def _answered(s: Session, answers: dict[str, bool], lang: str) -> list[AnsweredText]:
    """The texts the person answered, as they were then (not today's versions)."""
    ids = [int(k) for k in answers]
    current = {t.id for t in consents.current_texts(s)}
    out = []
    for t in s.scalars(select(ConsentText).where(ConsentText.id.in_(ids)).order_by(ConsentText.id)):
        out.append(AnsweredText(id=t.id, topic=t.topic, title=consents.wording(t, lang).title, version=t.version,
                                current=t.id in current, agreed=bool(answers[str(t.id)])))
    return out


def _duplicates(s: Session, person: dict) -> list[Duplicate]:
    rows = s.scalars(select(Member).where(
        func.vh_fold(Member.first_name) == func.vh_fold(person["first_name"]),
        func.vh_fold(Member.last_name) == func.vh_fold(person["last_name"]),
        or_(Member.birth_date.is_(None), Member.birth_date == person.get("birth_date"))).limit(5))
    return [Duplicate(id=m.id, name=f"{m.first_name} {m.last_name}", member_no=m.member_no,
                      archived=m.archived_on is not None) for m in rows]


@command("application_get", "One sign-up with what the person entered (the IBAN masked), the texts as answered and "
         "members who may be the same person.", input=ById, output=ApplicationOut, method="GET",
         path="/portal/applications/{id}", tag="portal")
def application_get(ctx: Context, p: ById) -> ApplicationOut:
    modules.require(ctx, MODULE)
    s = ctx.session
    a = _load(s, p.id)
    data = _decrypt(a)
    person = data.get("person")
    return ApplicationOut(**_row(a, _labels(s, [a.link_id])).model_dump(),
                          person=JoinPerson.model_validate(person) if person else None,
                          wants_to_join_on=data.get("wants_to_join_on"), account_holder=data.get("account_holder", ""),
                          iban_masked=data.get("iban_masked") or iban.masked(iban.normalise(data.get("iban", ""))),
                          account_masked=data.get("account_masked")
                          or account_masked(data.get("account_details", "")),
                          mandate_agreed=data.get("mandate_agreed", False),
                          payment_agreed=data.get("payment_agreed", False),
                          answers=_answered(s, data.get("answers", {}), ctx.lang), message=data.get("message", ""),
                          possible_duplicates=_duplicates(s, person) if person and a.accepted_at is None else [])


class AcceptIn(In):
    id: int
    joined_on: Day | None = None  # default: the wished date, else today


class Accepted(Out):
    id: int
    member_id: int


def _proof(data: dict) -> dict:
    """What an accepted sign-up keeps besides the signed PDF (which holds the wording and the signatures): who
    declared what and when; the address and the full IBAN are in the member now and are dropped here."""
    keep = {k: data.get(k) for k in ("wants_to_join_on", "account_holder", "mandate_agreed", "payment_agreed",
                                      "answers", "message", "signed_by", "holder_is_signer", "whatsapp", "lang")}
    keep["iban_masked"] = iban.masked(iban.normalise(data.get("iban", "")))
    keep["account_masked"] = account_masked(data.get("account_details", ""))
    return keep


@command("application_accept", "Accept a sign-up: makes the member with contacts, bank data and mandate (signed on "
         "the day of the sign-up) and records the consent answers as given that day. The sign-up keeps only what "
         "proves the declarations; deleting the member deletes it too.", input=AcceptIn, output=Accepted,
         method="POST", path="/portal/applications/{id}/accept", tag="portal")
def application_accept(ctx: Context, p: AcceptIn) -> Accepted:
    modules.require(ctx, MODULE)
    s = ctx.session
    a = _load(s, p.id)
    if a.accepted_at is not None:
        raise CommandError("application_done", 409)
    data = _decrypt(a)
    joined = p.joined_on or (date.fromisoformat(data["wants_to_join_on"]) if data.get("wants_to_join_on") else today())
    person = dict(data["person"])
    signed = a.created_at[:10]
    minor = age_on(date.fromisoformat(person["birth_date"]), date.fromisoformat(signed)) < 18
    # WhatsApp: only the person who signed agreed, to their own phone (an adult member, or the guardian who signed)
    whatsapp = bool(data.get("whatsapp"))
    signer = _fold(data.get("signed_by") or "")
    contacts = [ContactIn.model_validate({
        **c, "receives_messages": True,
        "whatsapp_on": signed if whatsapp and minor and c["kind"] == "guardian" and c.get("phone")
        and _fold(c["name"]) == signer else None,
    }).model_dump(mode="json") for c in person.pop("contacts", [])]
    fields = {**person, "joined_on": joined.isoformat(), "contacts": contacts}
    if whatsapp and not minor and person.get("phone"):
        fields["whatsapp_on"] = signed
    if data.get("iban"):
        fields |= {"iban": data["iban"], "account_holder": data["account_holder"]}
        if data.get("mandate_agreed") and uses_sepa(s):
            fields["mandate_signed_on"] = a.created_at[:10]
    elif data.get("account_details"):
        fields |= {"account_details": data["account_details"], "account_holder": data.get("account_holder", "")}
    try:
        payload = MemberCreate.model_validate({k: v for k, v in fields.items() if v not in ("", None, [])})
    except ValidationError as exc:
        raise input_error(exc) from exc
    member = member_create(ctx, payload)
    audit(ctx, "member_create", str(member.id), sorted(payload.model_fields_set))
    if data.get("mandate_agreed") and _had_fee_clause(data.get("mandate_text", "")):
        # the signed mandate held the clause on return fees: only then a return fee is passed on (payments)
        row = s.get(MemberFee, member.id) or MemberFee(member_id=member.id)
        row.fee_clause = True
        s.add(row)
    # The answers were given to the versions shown then, on the day of the sign-up; they are recorded as such.
    answers = {int(k): v for k, v in data.get("answers", {}).items()}
    known = set(s.scalars(select(ConsentText.id).where(ConsentText.id.in_(answers))))
    consents.record(s, member.id, {k: v for k, v in answers.items() if k in known}, "portal",
                    recorded_by=data.get("signed_by", "") if minor else "",
                    at=a.created_at)
    # the signed application as PDF, in the signer's language, with what was shown and answered then
    m = s.get_one(Member, member.id)
    lang = data.get("lang") or ctx.lang
    texts = [(x.title, x.version, x.agreed) for x in _answered(s, data.get("answers", {}), lang)]
    pdf = documents.application_pdf(s, m, {**data, "lang": lang}, a.created_at, a.link_id, texts)
    documents.store(s, m, "application", pdf)
    a.member_id, a.accepted_at = member.id, utcnow()
    a.data_enc = crypto.encrypt(json.dumps(_proof(data), ensure_ascii=False))
    automails.adopt(s, f"{RECEIVED}:{a.id}", member.id)
    to = automails.recipient(m, data.get("signed_by", "")) if automails.on(s, "join") else None
    if to is not None:  # without a language of their own: the one they signed up in
        automails.queue(ctx, ACCEPTED, "automail_log_accepted", [(replace(to, lang=to.lang or lang), member.id)])
    return Accepted(id=a.id, member_id=member.id)


@command("application_delete", "Delete a sign-up and everything the person entered (also after accepting: the "
         "member stays).", input=ById, output=Ok, method="DELETE", path="/portal/applications/{id}", tag="portal")
def application_delete(ctx: Context, p: ById) -> Ok:
    modules.require(ctx, MODULE)
    a = _load(ctx.session, p.id)
    automails.forget(ctx.session, f"{RECEIVED}:{a.id}")
    ctx.session.delete(a)
    return Ok()
