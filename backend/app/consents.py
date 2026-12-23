"""Consents (plan, "Zustimmungen verwalten"): versioned texts, who agreed to which version, when and how, an overview
of what is missing, and personal links for members to confirm the current texts.

Topics are free (privacy, rules, photos …); each new wording of a topic is a new version. A member's newest answer
per topic counts. It is current if it answers the newest version, or a version since the last one that was not only
an editorial correction (a typo fix keeps the answers). A retired topic is no longer asked; its answers stay.

The terms of use (topic "terms", published by terms.py) are special: who signs up always agrees to them, but the club
chooses per version whether existing members are asked as well (`ConsentText.ask_members`). While the current version
asks them, members without a valid agreement count as open, and confirmation links show it as a text one may leave
unanswered; otherwise nobody is open and every earlier agreement stays valid for the version it was given to.
"""

import json
import re
import unicodedata
from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from . import automails, db, links, messages, owntexts, richtext
from . import settings as club_settings
from .archive import check_not_archived, on_daily
from .commands import CommandError, Context, NotFound, command
from .config import settings
from .dates import shown, today
from .i18n import DEFAULT, LANGUAGES
from .members import member_current
from .models import Consent, ConsentText, Member, PersonalLink, utcnow
from .schemas import ById, Empty, In, Ok, Out

TERMS_TOPIC = "terms"  # the terms of use (terms.py publishes them; the generic editor does not)
Topic = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{1,30}$")]
Via = Literal["portal", "link", "admin", "coach", "paper"]


class PortalSettings(BaseModel):
    """Stored settings of the portal (module "portal")."""

    prefill_answers: bool = False  # a confirmation link shows the member's earlier answers (else the first name only)
    keep_days: int = Field(default=90, ge=7, le=3650)  # sign-ups not accepted are deleted after this many days
    # the mandate wording says that the bank's fee for a return debit the member is responsible for is passed on
    return_fee_clause: bool = True


def portal_settings(s: Session) -> PortalSettings:
    return club_settings.load(s, "portal", PortalSettings)


def prefill_answers(s: Session) -> bool:
    forced = settings().consent_prefill
    return portal_settings(s).prefill_answers if forced is None else forced


class Wording(BaseModel):
    title: Annotated[str, StringConstraints(min_length=1, max_length=200)]
    # Markdown (richtext.py), a line break stays one; as long as terms.MAX_TEXT
    body: Annotated[str, StringConstraints(max_length=30000)]


class TextOut(Out):
    id: int
    topic: str
    version: int
    required: bool
    editorial: bool
    ask_members: bool  # the terms of use: existing members are asked for this version too (other topics: always)
    retired: bool
    content: dict[str, Wording]
    html: dict[str, str]  # the texts as they are shown, per language
    created_at: str


class TextList(Out):
    items: list[TextOut]  # the current version of every topic, in topic order


def _out(t: ConsentText) -> TextOut:
    return TextOut(id=t.id, topic=t.topic, version=t.version, required=t.required, editorial=t.editorial,
                   ask_members=t.ask_members,
                   retired=t.retired_at is not None,
                   content=(content := {k: Wording(**v) for k, v in json.loads(t.content).items()}),
                   html={k: richtext.html(w.body) for k, w in content.items()}, created_at=t.created_at)


def current_texts(s: Session, *, retired: bool = False) -> list[ConsentText]:
    """The newest version of every topic (without retired topics unless asked)."""
    newest = select(ConsentText.topic, func.max(ConsentText.version).label("v")).group_by(ConsentText.topic).subquery()
    query = select(ConsentText).join(newest, (ConsentText.topic == newest.c.topic)
                                     & (ConsentText.version == newest.c.v))
    if not retired:
        query = query.where(ConsentText.retired_at.is_(None))
    return list(s.scalars(query.order_by(ConsentText.id)))


def valid_from(s: Session) -> dict[str, int]:
    """Per topic, the oldest version whose answers still count: the newest version that was not an editorial
    correction (answers to it and to later corrections are current). While the terms of use ask only who signs up,
    every earlier agreement to them counts."""
    out: dict[str, int] = {}
    asks = True
    first = 0
    for topic, version, editorial, ask in s.execute(
            select(ConsentText.topic, ConsentText.version, ConsentText.editorial, ConsentText.ask_members)
            .order_by(ConsentText.version)):
        if not editorial or topic not in out:
            out[topic] = version
        if topic == TERMS_TOPIC:
            asks, first = ask, first or version
    if not asks:
        out[TERMS_TOPIC] = first
    return out


def asked_of_members(t: ConsentText) -> bool:
    """Whether existing members are asked for this text (every one but terms of use for new sign-ups only)."""
    return t.topic != TERMS_TOPIC or t.ask_members


def wording(t: ConsentText, lang: str) -> Wording:
    """The text in `lang`, else in the default language, else in the first language it has."""
    content = json.loads(t.content)
    chosen = content.get(lang) or content.get(DEFAULT) or next(iter(content.values()))
    return Wording(**chosen)


@command("consent_text_list", "The current version of every consent text (retired topics too, marked).",
         input=Empty, output=TextList, method="GET", path="/consents/texts", tag="consents")
def consent_text_list(ctx: Context, _: Empty) -> TextList:
    return TextList(items=[_out(t) for t in current_texts(ctx.session, retired=True)])


class VersionsIn(In):
    topic: Topic


@command("consent_text_versions", "Every version of a topic, the newest first: the wording each member agreed to.",
         input=VersionsIn, output=TextList, method="GET", path="/consents/texts/{topic}/versions", tag="consents")
def consent_text_versions(ctx: Context, p: VersionsIn) -> TextList:
    rows = list(ctx.session.scalars(select(ConsentText).where(ConsentText.topic == p.topic)
                                    .order_by(ConsentText.version.desc())))
    if not rows:
        raise NotFound()
    return TextList(items=[_out(t) for t in rows])


def _topic_from(title: str, taken: set[str]) -> str:
    """A key for a new topic, made from its title (the board never has to invent one)."""
    plain = unicodedata.normalize("NFKD", title.translate(str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})))
    base = re.sub(r"[^a-z0-9]+", "_", plain.encode("ascii", "ignore").decode().lower()).strip("_")[:24]
    base = base if re.match(r"^[a-z][a-z0-9_]{1,}$", base) else f"text_{base}".rstrip("_")
    key, n = base, 2
    while key in taken:
        key, n = f"{base}_{n}", n + 1
    return key


class TextIn(In):
    topic: Topic | None = None  # left out: a new topic, its key made from the title
    required: bool = False
    editorial: bool = False  # a correction of the wording only: given answers stay valid
    content: dict[str, Wording] = Field(min_length=1)


@command("consent_text_publish", "Publish a text, or a new version of it: members then count as missing for this "
         "topic until they agree to the new version, unless it is only an editorial correction. Old versions stay "
         "for the record.", input=TextIn, output=TextOut, method="POST", path="/consents/texts", tag="consents")
def consent_text_publish(ctx: Context, p: TextIn) -> TextOut:
    s = ctx.session
    unknown = set(p.content) - set(LANGUAGES)
    if unknown:
        raise CommandError("unknown_language", 400, ", ".join(sorted(unknown)))
    topic = p.topic
    if topic == TERMS_TOPIC:
        raise CommandError("terms_reserved", 400)
    if topic is None:
        taken = set(s.scalars(select(ConsentText.topic).distinct())) | {TERMS_TOPIC}
        first = p.content.get(DEFAULT) or next(iter(p.content.values()))
        topic = _topic_from(first.title, taken)
    version = (s.scalar(select(func.max(ConsentText.version)).where(ConsentText.topic == topic)) or 0) + 1
    if p.editorial and version == 1:
        raise CommandError("editorial_needs_text", 400)
    t = ConsentText(topic=topic, version=version, required=p.required, editorial=p.editorial,
                    content=json.dumps({k: v.model_dump() for k, v in p.content.items()}, ensure_ascii=False))
    s.add(t)
    for older in s.scalars(select(ConsentText).where(ConsentText.topic == topic)):
        older.retired_at = None  # publishing again brings a retired topic back
    s.flush()
    return _out(t)


class RetireIn(In):
    topic: Topic
    retired: bool = True


@command("consent_topic_retire", "Stop asking a topic (it disappears from sign-ups, links and the overview) or ask "
         "it again. Its versions and answers stay for the record.", input=RetireIn, output=Ok, method="POST",
         path="/consents/texts/{topic}/retire", tag="consents")
def consent_topic_retire(ctx: Context, p: RetireIn) -> Ok:
    if p.topic == TERMS_TOPIC:
        raise CommandError("terms_reserved", 400)
    rows = list(ctx.session.scalars(select(ConsentText).where(ConsentText.topic == p.topic)))
    if not rows:
        raise NotFound()
    for t in rows:
        t.retired_at = (t.retired_at or utcnow()) if p.retired else None
    return Ok()


class TopicIn(In):
    topic: Topic


@command("consent_topic_delete", "Delete a topic with all its versions; only while nobody has answered it (else "
         "retire it).", input=TopicIn, output=Ok, method="DELETE", path="/consents/texts/{topic}", tag="consents")
def consent_topic_delete(ctx: Context, p: TopicIn) -> Ok:
    if p.topic == TERMS_TOPIC:
        raise CommandError("terms_reserved", 400)
    s = ctx.session
    texts = list(s.scalars(select(ConsentText).where(ConsentText.topic == p.topic)))
    if not texts:
        raise NotFound()
    answered = s.scalar(select(func.count()).select_from(Consent)
                        .where(Consent.text_id.in_([t.id for t in texts]))) or 0
    if answered:
        raise CommandError("topic_answered", 409, answered)
    for t in texts:
        s.delete(t)
    return Ok()


def record(s: Session, member_id: int, answers: dict[int, bool], via: Via, recorded_by: str = "",
           at: str | None = None) -> None:
    """Store answers {text id: agreed}, given at `at` (default now)."""
    for text_id, agreed in answers.items():
        s.add(Consent(member_id=member_id, text_id=text_id, agreed=agreed, via=via, recorded_by=recorded_by,
                      at=at or utcnow()))


def check_answers(s: Session, answers: dict[int, bool], lang: str, *, sign_up: bool) -> None:
    """Answers must name current texts only, and every required one must be agreed. The terms of use bind who signs
    up; on a member's confirmation link they never stand in the way of the other answers."""
    current = {t.id: t for t in current_texts(s)}
    for text_id in answers:
        if text_id not in current:
            raise CommandError("consent_outdated", 409)
    for t in current.values():
        if t.required and not answers.get(t.id) and (sign_up or t.topic != TERMS_TOPIC):
            code = "consent_required" if sign_up else "consent_required_member"
            raise CommandError(code, 400, wording(t, lang).title)


# --- a member's consents and the overview ----------------------------------------------------------------------------

class Answer(Out):
    topic: str
    title: str
    agreed: bool | None  # None: no valid answer to the current texts
    version: int | None  # the version answered
    current_version: int
    at: str | None
    via: str | None
    recorded_by: str


class MemberConsents(Out):
    id: int
    items: list[Answer]


def _newest_answers(s: Session, member_ids: list[int] | None = None) -> dict[tuple[int, str], tuple[Consent, int]]:
    """The newest answer per member and topic, with the version it answered."""
    query = select(Consent, ConsentText.topic, ConsentText.version).join(ConsentText).order_by(Consent.at, Consent.id)
    if member_ids is not None:
        query = query.where(Consent.member_id.in_(member_ids))
    return {(c.member_id, topic): (c, version) for c, topic, version in s.execute(query).all()}


def member_answers(s: Session, member_id: int, lang: str) -> list[Answer]:
    newest = _newest_answers(s, [member_id])
    since = valid_from(s)
    out = []
    for t in current_texts(s):
        got = newest.get((member_id, t.topic))
        if got is None and not asked_of_members(t):
            continue  # terms of use for new sign-ups only: nothing is open here
        valid = got is not None and got[1] >= since.get(t.topic, t.version)
        out.append(Answer(topic=t.topic, title=wording(t, lang).title,
                          agreed=got[0].agreed if valid and got else None,
                          version=got[1] if got else None, current_version=t.version,
                          at=got[0].at if got else None, via=got[0].via if got else None,
                          recorded_by=got[0].recorded_by if got else ""))
    return out


@command("member_consents", "A member's answers to the current consent texts (also older or missing ones).",
         input=ById, output=MemberConsents, method="GET", path="/members/{id}/consents", tag="consents")
def member_consents(ctx: Context, p: ById) -> MemberConsents:
    if ctx.session.get(Member, p.id) is None:
        raise NotFound()
    return MemberConsents(id=p.id, items=member_answers(ctx.session, p.id, ctx.lang))


class HistoryRow(Out):
    text_id: int
    topic: str
    title: str
    version: int
    agreed: bool
    at: str
    via: str
    recorded_by: str


class History(Out):
    id: int
    items: list[HistoryRow]  # every answer, the newest first


@command("member_consent_history", "Every answer a member ever gave, with the version (its wording: "
         "consent_text_versions).", input=ById, output=History, method="GET", path="/members/{id}/consents/history",
         tag="consents")
def member_consent_history(ctx: Context, p: ById) -> History:
    s = ctx.session
    if s.get(Member, p.id) is None:
        raise NotFound()
    rows = s.execute(select(Consent, ConsentText).join(ConsentText).where(Consent.member_id == p.id)
                     .order_by(Consent.at.desc(), Consent.id.desc())).all()
    return History(id=p.id, items=[HistoryRow(text_id=t.id, topic=t.topic, title=wording(t, ctx.lang).title,
                                              version=t.version, agreed=c.agreed, at=c.at, via=c.via,
                                              recorded_by=c.recorded_by) for c, t in rows])


class RecordIn(In):
    id: int
    answers: dict[int, bool]  # text id -> agreed
    via: Literal["admin", "paper", "coach"] = "paper"
    recorded_by: Annotated[str, StringConstraints(max_length=200)] = ""


@command("member_consents_record", "Record answers given on paper or orally (current texts only).", input=RecordIn,
         output=MemberConsents, method="POST", path="/members/{id}/consents", tag="consents")
def member_consents_record(ctx: Context, p: RecordIn) -> MemberConsents:
    s = ctx.session
    m = s.get(Member, p.id)
    if m is None:
        raise NotFound()
    check_not_archived(m)
    current = {t.id for t in current_texts(s)}
    if set(p.answers) - current:
        raise CommandError("consent_outdated", 409)
    record(s, p.id, p.answers, p.via, p.recorded_by or ctx.actor)
    s.flush()
    return MemberConsents(id=p.id, items=member_answers(s, p.id, ctx.lang))


class Missing(Out):
    member_id: int
    first_name: str
    last_name: str
    email: str
    mail_to: str  # where a request by e-mail goes: the member's address, for a minor a guardian's; "" nowhere
    topics: list[str]  # topics without a valid answer
    declined: list[str]  # topics answered "no"


class Overview(Out):
    texts: list[TextOut]
    members: int
    complete: int
    missing: list[Missing]
    mail_ready: bool  # requests can go out by e-mail (consent_requests_send)
    mail_auto: bool  # and go out by themselves after a new version (automails.py)


@command("consent_overview", "Which of today's members still have to answer the current texts (or declined).",
         input=Empty, output=Overview, method="GET", path="/consents/overview", tag="consents")
def consent_overview(ctx: Context, _: Empty) -> Overview:
    s = ctx.session
    texts = [t for t in current_texts(s) if asked_of_members(t)]
    members = list(s.scalars(select(Member).where(member_current(today().isoformat()))
                             .options(selectinload(Member.contacts))
                             .order_by(Member.last_name.collate("vh_fold"), Member.first_name.collate("vh_fold"))))
    unanswered = _unanswered(s, [m.id for m in members], texts)
    missing = []
    for m in members:
        open_topics, declined = unanswered[m.id]
        if open_topics or declined:
            to = automails.recipient(m)
            missing.append(Missing(member_id=m.id, first_name=m.first_name, last_name=m.last_name, email=m.email,
                                   mail_to=to.email if to else "", topics=open_topics, declined=declined))
    return Overview(texts=[_out(t) for t in texts], members=len(members), complete=len(members) - len(missing),
                    missing=missing, mail_ready=messages.can_mail(s, links=True), mail_auto=automails.on(s, "consents"))


MANY = 500


def _unanswered(s: Session, member_ids: list[int], texts: list[ConsentText],
                ) -> dict[int, tuple[list[str], list[str]]]:
    """Per member the topics of `texts` without a valid answer, and those answered "no"."""
    since = valid_from(s)
    newest = _newest_answers(s, member_ids if len(member_ids) <= MANY else None)  # many: all rows, not a long list
    out: dict[int, tuple[list[str], list[str]]] = {}
    for mid in member_ids:
        open_topics, declined = [], []
        for t in texts:
            got = newest.get((mid, t.topic))
            if got is None or got[1] < since.get(t.topic, t.version):
                open_topics.append(t.topic)
            elif not got[0].agreed:
                declined.append(t.topic)
        out[mid] = open_topics, declined
    return out


# --- confirmation links for members ----------------------------------------------------------------------------------

class LinkMade(Out):
    member_id: int
    name: str
    path: str  # the page with the token in its fragment: /consent#<token>
    expires_at: str | None


class LinksMade(Out):
    items: list[LinkMade]


class LinksIn(In):
    member_ids: list[int] = Field(min_length=1, max_length=2000)


def _todays(s: Session, member_ids: list[int]) -> list[Member]:
    """The chosen members in the order given, each once; refused if one is unknown or no member today."""
    wanted = list(dict.fromkeys(member_ids))
    members = {m.id: m for m in s.scalars(select(Member).where(Member.id.in_(wanted))
                                          .options(selectinload(Member.contacts)))}
    if missing := set(wanted) - set(members):
        raise CommandError("unknown_member", 400, min(missing))
    current = set(s.scalars(select(Member.id).where(Member.id.in_(wanted), member_current(today().isoformat()))))
    if former := set(wanted) - current:
        raise CommandError("member_not_current", 400, min(former))
    return [members[mid] for mid in wanted]


LINK_DAYS = 60


@command("consent_links_create", "Make a personal confirmation link for each of today's members (valid 60 days, "
         "until used). Older open links of these members stop working.", input=LinksIn, output=LinksMade,
         method="POST", path="/consents/links", tag="consents")
def consent_links_create(ctx: Context, p: LinksIn) -> LinksMade:
    s = ctx.session
    members = _todays(s, p.member_ids)
    links.revoke_open(s, "consent", [m.id for m in members])
    out = []
    for m in members:
        made = links.make(s, "consent", member_id=m.id, days=LINK_DAYS)
        out.append(LinkMade(member_id=m.id, name=f"{m.first_name} {m.last_name}", path=f"/consent#{made.token}",
                            expires_at=made.link.expires_at))
    return LinksMade(items=out)


# --- requests by e-mail (automails.py) -------------------------------------------------------------------------------

MAIL = "consent"  # the kind of `mail_ref`; the number is the member's
UNSENT = "mail"  # label of a link whose e-mail is on its way


class RequestsIn(In):
    member_ids: list[int] = Field(min_length=1, max_length=20000)


class RequestsSent(Out):
    sent: int
    waiting: int  # their earlier request is still on its way: no second one
    skipped: list[str]  # nobody to write to (no address; a minor without a guardian's): they get their link otherwise


@command("consent_requests_send", "Ask today's members by e-mail for their answers: each gets their own confirmation "
         "link (a minor's guardian gets it), made when the e-mail goes out; older open links stop working once it "
         "is sent.", input=RequestsIn, output=RequestsSent, method="POST", path="/consents/requests", tag="consents")
def consent_requests_send(ctx: Context, p: RequestsIn) -> RequestsSent:
    s = ctx.session
    if not messages.can_mail(s, links=True):
        raise CommandError("consent_mail_off", 409)
    members = _todays(s, p.member_ids)
    found = [(m, automails.recipient(m)) for m in members]
    people = [(to, m.id) for m, to in found if to is not None]
    if not people:
        raise CommandError("consent_mail_nobody", 400)
    sent = automails.queue(ctx, MAIL, "automail_log_consent", people)
    return RequestsSent(sent=sent, waiting=len(people) - sent,
                        skipped=[automails.full_name(m) for m, to in found if to is None])


def _mail(s: Session, member_id: int, lang: str, name: str) -> automails.Mail:
    """The request with a new link, so no token stands in the log or the queue. The link is made in a short
    transaction of its own: the job only reads here. Older links stop once it is sent (`_sent`)."""
    with db.session(write=True) as w:
        made = links.make(w, "consent", member_id=member_id, label=UNSENT, days=LINK_DAYS)
        until = (made.link.expires_at or "")[:10]
    own = owntexts.load(s)
    club = messages.club_name(s)
    child = automails.about(s, f"{MAIL}:{member_id}")
    body = own.rich("own_invite_consent", lang, first_name=name, club=club,
                    link=f"{settings().public_url}/consent#{made.token}", valid_until=shown(until, lang))
    subject = own("auto_consent_subject", lang, club=club) + (f" ({child})" if child else "")
    return subject, richtext.join(x for x in (body, automails.about_line(child, lang)) if x), []


def _sent(s: Session, member_id: int, sent: bool) -> None:
    """The e-mail is out: its link replaces the older ones. It failed: the older ones stay, nobody has the new one."""
    open_links = list(s.scalars(select(PersonalLink).where(
        PersonalLink.kind == "consent", PersonalLink.member_id == member_id, PersonalLink.used_at.is_(None),
        PersonalLink.revoked_at.is_(None)).order_by(PersonalLink.id)))
    made = [x for x in open_links if x.label == UNSENT]
    if not made:
        return  # stopped meanwhile by a link made by hand
    for link in open_links if sent else made:
        if not (sent and link is made[-1]):
            links.revoke(link)
    made[-1].label = ""


def _needless(s: Session, member_id: int) -> str:
    """Answered since the request was queued, or no member any more: it does not go out."""
    if s.scalar(select(Member.id).where(Member.id == member_id, member_current(today().isoformat()))) is None:
        return "removed"
    texts = [t for t in current_texts(s) if asked_of_members(t)]
    return "" if any(_unanswered(s, [member_id], texts)[member_id]) else "consents_answered"


automails.register("consents", MAIL, _mail, _needless)
messages.MAIL_DONE[MAIL] = _sent


def _asked_since(s: Session) -> dict[str, str]:
    """Per topic asked of members, when they were first asked for the version whose answers count today: a
    correction afterwards asks nobody again."""
    since = valid_from(s)
    current = {t.topic for t in current_texts(s) if asked_of_members(t)}
    out: dict[str, str] = {}
    for t in s.scalars(select(ConsentText).where(ConsentText.topic.in_(current)).order_by(ConsentText.version)):
        if t.version >= since[t.topic] and asked_of_members(t):
            out.setdefault(t.topic, t.created_at)
    return out


@on_daily
def ask_about_new_texts(s: Session, _retention_years: int, _day: date) -> None:
    """The daily round: whoever has not answered a text published since the last one is asked once, about all of them
    together. Who was handed a link after the newest of them is left alone (a new link would end theirs)."""
    cfg = automails.load(s)
    now = utcnow()
    if not automails.on(s, "consents"):
        if cfg.consents:  # no mail server: these texts are asked about by hand, not all at once when there is one
            club_settings.store(s, "automails", cfg.model_copy(update={"consents_since": now}))
        return
    new = {topic: at for topic, at in _asked_since(s).items() if cfg.consents_since <= at < now}
    if not new:
        return
    club_settings.store(s, "automails", cfg.model_copy(update={"consents_since": now}))
    texts = [t for t in current_texts(s) if t.topic in new]
    members = list(s.scalars(select(Member).where(member_current(today().isoformat())).order_by(Member.id)
                             .options(selectinload(Member.contacts))))
    unanswered = _unanswered(s, [m.id for m in members], texts)
    linked = set(s.scalars(select(PersonalLink.member_id).where(
        PersonalLink.kind == "consent", PersonalLink.revoked_at.is_(None),
        PersonalLink.created_at >= max(new.values()))))
    people = [(to, m.id) for m in members if unanswered[m.id][0] and m.id not in linked
              and (to := automails.recipient(m)) is not None]
    automails.queue(Context(session=s, actor="system", via="system", lang=cfg.language), MAIL, "automail_log_consent",
                    people)


# --- the public page of a confirmation link --------------------------------------------------------------------------

class PublicText(Out):
    id: int
    topic: str
    required: bool
    title: str
    body: str
    html: str  # the text as it is shown
    agreed: bool | None  # the member's answer (only with prefilled answers switched on)


class ConsentPage(Out):
    first_name: str
    texts: list[PublicText]


def public_texts(s: Session, lang: str, member_id: int | None = None, *, sign_up: bool = True) -> list[PublicText]:
    """The texts of the sign-up form, or of a member's confirmation link (`sign_up` False: the terms of use only when
    they are asked of members, and never required there)."""
    answers = {a.topic: a for a in member_answers(s, member_id, lang)} if member_id else {}
    out = []
    for t in current_texts(s):
        if not sign_up and not asked_of_members(t):
            continue
        w = wording(t, lang)
        a = answers.get(t.topic)
        required = t.required and (sign_up or t.topic != TERMS_TOPIC)
        out.append(PublicText(id=t.id, topic=t.topic, required=required, title=w.title, body=w.body,
                              html=richtext.html(w.body), agreed=a.agreed if a else None))
    return out


def unanswered_by(s: Session, member_ids: list[int], without: str | None) -> list[int]:
    """Those of these members who have not answered a text asked of members (topic `without` left out)."""
    texts = [t for t in current_texts(s) if asked_of_members(t) and t.topic != without]
    if not texts or not member_ids:
        return []
    return [mid for mid, (missing, _declined) in _unanswered(s, member_ids, texts).items() if missing]


def unanswered_texts(s: Session, member_id: int, lang: str, without: str | None) -> list[PublicText]:
    """The texts behind `unanswered_by` for one member."""
    return [t for t in public_texts(s, lang, member_id, sign_up=False) if t.agreed is None and t.topic != without]


def _link_member(s: Session, link_member_id: int | None) -> Member:
    m = s.get(Member, link_member_id) if link_member_id else None
    if m is None or m.archived_on is not None:
        raise CommandError("link_invalid", 404)
    return m


@command("consent_page", "The texts a confirmation link asks about (public, with the link's token): the member's "
         "first name, and their earlier answers only where the club switched that on.", input=links.TokenIn,
         output=ConsentPage, method="POST", path="/public/consent/page", access="link", tag="consents", write=False)
def consent_page(ctx: Context, p: links.TokenIn) -> ConsentPage:
    s = ctx.session
    link = links.resolve(s, "consent", p.token, ctx.client_ip)
    m = _link_member(s, link.member_id)
    return ConsentPage(first_name=m.first_name, texts=public_texts(
        s, ctx.lang, m.id if prefill_answers(s) else None, sign_up=False))


class ConsentAnswerIn(links.TokenIn):
    answers: dict[int, bool]


@command("consent_answer", "Answer the texts of a confirmation link (public, with the link's token). The link is "
         "used up afterwards.", input=ConsentAnswerIn, output=Ok, method="POST", path="/public/consent/answer",
         access="link", tag="consents")
def consent_answer(ctx: Context, p: ConsentAnswerIn) -> Ok:
    s = ctx.session
    link = links.resolve(s, "consent", p.token, ctx.client_ip)
    m = _link_member(s, link.member_id)
    if not p.answers:
        raise CommandError("nothing_answered", 400)
    check_answers(s, p.answers, ctx.lang, sign_up=False)
    record(s, m.id, p.answers, "link")
    links.use(link)
    ctx.actor = links.actor(link)
    return Ok()


# --- portal settings -------------------------------------------------------------------------------------------------

class PortalSettingsOut(Out, PortalSettings):
    prefill_forced: bool  # VH_CONSENT_PREFILL decides; the stored value has no effect


class PortalSettingsUpdate(In):
    prefill_answers: bool | None = None
    return_fee_clause: bool | None = None
    keep_days: int | None = Field(default=None, ge=7, le=3650)


def _settings_out(s: Session) -> PortalSettingsOut:
    stored = portal_settings(s)
    return PortalSettingsOut(prefill_answers=prefill_answers(s), keep_days=stored.keep_days,
                             return_fee_clause=stored.return_fee_clause,
                             prefill_forced=settings().consent_prefill is not None)


@command("portal_settings", "Settings of the portal: earlier answers on confirmation links, how long sign-ups are "
         "kept.", input=Empty, output=PortalSettingsOut, method="GET", path="/portal/settings", tag="portal")
def portal_settings_get(ctx: Context, _: Empty) -> PortalSettingsOut:
    return _settings_out(ctx.session)


@command("portal_settings_update", "Change the portal settings. Fields left out stay.", input=PortalSettingsUpdate,
         output=PortalSettingsOut, method="PATCH", path="/portal/settings", tag="portal")
def portal_settings_update(ctx: Context, p: PortalSettingsUpdate) -> PortalSettingsOut:
    s = ctx.session
    updated = portal_settings(s).model_copy(update=p.model_dump(exclude_none=True))
    club_settings.store(s, "portal", updated)
    return _settings_out(s)


State = Literal["yes", "no", "missing"]


def topic_consent(s: Session, member_ids: set[int], topic: str | None) -> dict[int, State]:
    """Per member: agreed ("yes"), declined ("no") or no valid answer to the current text of `topic` ("missing",
    also when the topic is not set or not asked any more)."""
    if not member_ids:
        return {}
    text = next((t for t in current_texts(s) if t.topic == topic), None) if topic else None
    if text is None or topic is None:
        return dict.fromkeys(member_ids, "missing")
    since = valid_from(s).get(topic, text.version)
    newest = _newest_answers(s, sorted(member_ids))  # the one definition of "newest"
    out: dict[int, State] = {}
    for mid in member_ids:
        got = newest.get((mid, topic))
        out[mid] = "missing" if got is None or got[1] < since else ("yes" if got[0].agreed else "no")
    return out
