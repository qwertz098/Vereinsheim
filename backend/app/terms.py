"""The club's terms (decisions 2026-12-21, "Individueller Touch": "App-Bedingungen"): terms of use, privacy notice and
imprint, each as the club's own text (Markdown, rendered by the website's safe renderer: no raw HTML, safe links) or
as a link to a page elsewhere. The portal, the coach page and the website show them in their footer.

Every publication gets a version and its day. The terms of use are something members agree to, so they are the
consent topic "terms" (consents.py): each publication is a new version of that text. Who signs up always agrees to the
current one, and agreeing records the version like any consent. For existing members the club chooses per version
(Kristian, 2026-12-21: "Nutzungsbedingungen optional auch an bestehende Mitglieder auch bei Änderungen"): only new
sign-ups (the default), or existing members too; they then count as open in the consent overview and get the text on
their confirmation links, which the board sends when it wants to (publishing sends nothing). With a link instead of a
text, the agreement records the address and the version, not the wording behind it. Privacy notice and imprint are
information only and stay in the setting "terms". Templates (terms_templates.py) are starting points, marked as such,
and no legal advice.
"""

import json
import re
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import consents, terms_templates
from . import settings as club_settings
from .commands import CommandError, Context, command
from .homepage.markdown import render
from .i18n import DEFAULT, LANGUAGES, message
from .models import ConsentText, utcnow
from .schemas import Empty, In, Out

TOPIC = consents.TERMS_TOPIC  # the consent topic of the terms of use
Doc = Literal["terms", "privacy", "imprint"]
DOCS: tuple[str, ...] = ("terms", "privacy", "imprint")
# another site, or a page of this one: "/" and then neither "/" nor "\\" (browsers read both as another host)
_LINK = re.compile(r"^(https://[^\s<>\"]{3,490}|/(?![/\\])[^\s<>\"]{0,490})$")
MAX_TEXT = 40000  # the generated privacy notice with every module on is about 20,000


class StoredDoc(BaseModel):
    mode: Literal["none", "text", "link"] = "none"
    url: str = ""
    text: dict[str, str] = Field(default_factory=dict)
    version: int = 0
    updated_at: str = ""


class StoredTerms(BaseModel):
    """Stored under "terms": privacy notice and imprint (the terms of use are consent texts)."""

    privacy: StoredDoc = Field(default_factory=StoredDoc)
    imprint: StoredDoc = Field(default_factory=StoredDoc)


def is_link(body: str) -> bool:
    return bool(_LINK.match(body.strip()))


def _terms_text(s: Session) -> ConsentText | None:
    """The current version of the terms of use (None when none is published or the topic is retired)."""
    t = s.scalar(select(ConsentText).where(ConsentText.topic == TOPIC).order_by(ConsentText.version.desc()).limit(1))
    return t if t is not None and t.retired_at is None else None


def published(s: Session, doc: str) -> StoredDoc:
    """What is published of "terms", "privacy" or "imprint" now (mode "none": nothing)."""
    if doc == "terms":
        t = _terms_text(s)
        if t is None:
            return StoredDoc()
        content = json.loads(t.content)
        bodies = {lang: v.get("body", "") for lang, v in content.items()}
        first = next(iter(bodies.values()), "")
        if is_link(first):
            return StoredDoc(mode="link", url=first.strip(), version=t.version, updated_at=t.created_at)
        return StoredDoc(mode="text", text=bodies, version=t.version, updated_at=t.created_at)
    return getattr(club_settings.load(s, "terms", StoredTerms), doc)


def publish_info(s: Session, doc: Literal["privacy", "imprint"], texts: dict[str, str], url: str = "") -> StoredDoc:
    """Publish the privacy notice or the imprint as its next version: a link (`url`), else the text per language. Also
    used by the privacy notice generator (privacy/admin.py)."""
    stored = club_settings.load(s, "terms", StoredTerms)
    text = {} if url else {lang: t.strip() for lang, t in texts.items()}
    new = StoredDoc(mode="link" if url else "text", url=url, text=text,
                    version=getattr(stored, doc).version + 1, updated_at=utcnow())
    setattr(stored, doc, new)
    club_settings.store(s, "terms", stored)
    return new


# --- public ----------------------------------------------------------------------------------------------------------

class PublicDoc(Out):
    doc: str
    mode: str  # text: open /terms/<doc>; link: open `url`
    url: str
    version: int
    updated_at: str
    titles: dict[str, str]  # language -> title


class PublicTerms(Out):
    items: list[PublicDoc]  # only what is published, in the order terms, privacy, imprint


@command("club_terms", "Which of the club's terms are published (terms of use, privacy notice, imprint), as a page of "
         "this site or a link elsewhere, with version and day: the footers of the portal, the coach page and the "
         "website.", input=Empty, output=PublicTerms, method="GET", path="/public/club/terms", access="public",
         tag="settings")
def club_terms(ctx: Context, _: Empty) -> PublicTerms:
    items = []
    for doc in DOCS:
        d = published(ctx.session, doc)
        if d.mode != "none":
            items.append(PublicDoc(doc=doc, mode=d.mode, url=d.url, version=d.version, updated_at=d.updated_at,
                                   titles={lang: message(f"terms_title_{doc}", lang) for lang in LANGUAGES}))
    return PublicTerms(items=items)


class PageIn(In):
    doc: Doc = "terms"


class PageOut(Out):
    doc: str
    mode: str  # none: not published
    title: str
    html: str  # the text as HTML, made by the website's renderer (no raw HTML, safe links only)
    url: str
    version: int
    stamp: str  # "Version 3 of 21 December 2026"


@command("club_terms_page", "One of the club's terms as HTML in the reader's language (else English, else the first "
         "language it has), with its version.", input=PageIn, output=PageOut, method="GET",
         path="/public/club/terms/page", access="public", tag="settings")
def club_terms_page(ctx: Context, p: PageIn) -> PageOut:
    d = published(ctx.session, p.doc)
    lang = ctx.lang
    text = d.text.get(lang) or d.text.get(DEFAULT) or next(iter(d.text.values()), "")
    stamp = message("terms_version", lang, d.version, d.updated_at[:10]) if d.version else ""
    return PageOut(doc=p.doc, mode=d.mode, title=message(f"terms_title_{p.doc}", lang),
                   html=render(text) if d.mode == "text" else "", url=d.url, version=d.version, stamp=stamp)


# --- the board's ------------------------------------------------------------------------------------------------------

class VersionOut(Out):
    version: int
    created_at: str
    editorial: bool
    ask_members: bool


class DocOut(Out):
    doc: str
    mode: str
    url: str
    text: dict[str, str]
    version: int
    updated_at: str
    accepted: int  # terms of use: members whose newest answer agrees to a version still valid
    ask_members: bool  # terms of use: existing members are asked for the current version too
    versions: list[VersionOut]  # terms of use: every version, the newest first


class TermsOut(Out):
    items: list[DocOut]


def _accepted(s: Session) -> int:
    valid = consents.valid_from(s).get(TOPIC)
    if valid is None:
        return 0
    from .models import Consent

    newest = select(Consent.member_id, func.max(Consent.id).label("id")).join(ConsentText) \
        .where(ConsentText.topic == TOPIC).group_by(Consent.member_id).subquery()
    return s.scalar(select(func.count()).select_from(Consent).join(newest, Consent.id == newest.c.id)
                    .join(ConsentText, Consent.text_id == ConsentText.id)
                    .where(Consent.agreed.is_(True), ConsentText.version >= valid)) or 0


def _out(s: Session) -> TermsOut:
    items = []
    versions = [VersionOut(version=t.version, created_at=t.created_at, editorial=t.editorial,
                           ask_members=t.ask_members)
                for t in s.scalars(select(ConsentText).where(ConsentText.topic == TOPIC)
                                   .order_by(ConsentText.version.desc()))]
    for doc in DOCS:
        d = published(s, doc)
        items.append(DocOut(doc=doc, mode=d.mode, url=d.url, text=d.text, version=d.version, updated_at=d.updated_at,
                            accepted=_accepted(s) if doc == "terms" else 0,
                            ask_members=doc == "terms" and d.mode != "none" and versions[0].ask_members,
                            versions=versions if doc == "terms" else []))
    return TermsOut(items=items)


@command("terms_settings", "The club's terms of use, privacy notice and imprint as published (text per language or "
         "link, version, day).", input=Empty, output=TermsOut, method="GET", path="/club/terms", tag="settings")
def terms_settings(ctx: Context, _: Empty) -> TermsOut:
    return _out(ctx.session)


class PublishIn(In):
    doc: Doc
    mode: Literal["text", "link"]
    url: Annotated[str, StringConstraints(max_length=500)] = ""
    text: dict[str, Annotated[str, StringConstraints(max_length=MAX_TEXT)]] = Field(default_factory=dict)
    editorial: bool = False  # only the wording was corrected: agreements to the terms of use stay valid
    # terms of use: ask existing members for this version too, or only who signs up (the default; a correction of the
    # wording keeps the choice of the version it corrects)
    ask_members: bool | None = None


@command("terms_publish", "Publish a new version of the terms of use, the privacy notice or the imprint (Markdown per "
         "language, or a link: https://… or a page of this site). Who signs up always agrees to the current terms of "
         "use; `ask_members` asks existing members for this version too (by e-mail only where "
         "the club switched that on, automail_settings).",
         input=PublishIn, output=TermsOut, method="POST", path="/club/terms", tag="settings")
def terms_publish(ctx: Context, p: PublishIn) -> TermsOut:
    s = ctx.session
    if unknown := set(p.text) - set(LANGUAGES):
        raise CommandError("unknown_language", 400, ", ".join(sorted(unknown)))
    texts = {lang: t.replace("\r\n", "\n").strip() for lang, t in p.text.items() if t.strip()}
    url = p.url.strip()
    if p.mode == "link" and not _LINK.match(url):
        raise CommandError("terms_bad_link", 400)
    if p.mode == "text" and not texts:
        raise CommandError("terms_empty", 400)
    if p.doc == "terms":
        bodies = {lang: url for lang in LANGUAGES} if p.mode == "link" else texts
        version = (s.scalar(select(func.max(ConsentText.version)).where(ConsentText.topic == TOPIC)) or 0) + 1
        if p.editorial and version == 1:
            raise CommandError("editorial_needs_text", 400)
        before = _terms_text(s)
        ask = p.ask_members if p.ask_members is not None else bool(p.editorial and before and before.ask_members)
        s.add(ConsentText(topic=TOPIC, version=version, required=True, editorial=p.editorial, ask_members=ask,
                          content=json.dumps(
            {lang: {"title": message("terms_title_terms", lang), "body": body} for lang, body in bodies.items()},
            ensure_ascii=False)))
        for older in s.scalars(select(ConsentText).where(ConsentText.topic == TOPIC)):
            older.retired_at = None
        s.flush()
    else:
        publish_info(s, p.doc, texts, url if p.mode == "link" else "")
    return _out(s)


class DocIn(In):
    doc: Doc


@command("terms_remove", "Take the terms of use, the privacy notice or the imprint off the pages. Terms of use stay "
         "as a retired consent text with every agreement (for the record).", input=DocIn, output=TermsOut,
         method="POST", path="/club/terms/remove", tag="settings")
def terms_remove(ctx: Context, p: DocIn) -> TermsOut:
    s = ctx.session
    if p.doc == "terms":
        rows = list(s.scalars(select(ConsentText).where(ConsentText.topic == TOPIC, ConsentText.retired_at.is_(None))))
        if not rows:
            raise CommandError("terms_nothing", 409)
        for t in rows:
            t.retired_at = utcnow()
    else:
        stored = club_settings.load(s, "terms", StoredTerms)
        old: StoredDoc = getattr(stored, p.doc)
        if old.mode == "none":
            raise CommandError("terms_nothing", 409)
        setattr(stored, p.doc, StoredDoc(version=old.version, updated_at=utcnow()))
        club_settings.store(s, "terms", stored)
    return _out(s)


class TemplateIn(In):
    doc: Doc


class TemplateOut(Out):
    text: dict[str, str]  # language -> Markdown, marked as a template


@command("terms_template", "A neutral template of the terms of use, privacy notice or imprint in every language, with "
         "the club's name, to adapt (marked as a template; no legal advice).", input=TemplateIn, output=TemplateOut,
         method="GET", path="/club/terms/template", tag="settings")
def terms_template(ctx: Context, p: TemplateIn) -> TemplateOut:
    look = club_settings.load(ctx.session, "look", club_settings.ClubLook)
    return TemplateOut(text={lang: terms_templates.template(p.doc, lang, look.name) for lang in LANGUAGES})

