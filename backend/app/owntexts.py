"""The club's own texts and its address form (decisions 2026-12-21, "Individueller Touch": "eigene Texte und E-Mails
(Du/Sie)").

- Address form: German texts for members, parents and coaches are formal (Sie) unless the club chooses Du (setting
  "address"); `commands.run` and the worker put it into `i18n.ADDRESS`, so every text that has an informal variant
  follows it. English is not affected.
- Own texts: the club may replace the texts it sends or shows on its own (e-mail subjects and paragraphs, the e-mail
  footer, the PDF footer line, the portal's intros, the invitation texts that go with personal links), per language.
  Each has placeholders by name ({club}, {name}, {amount} …); unknown ones are refused, required ones must be there.
  Longer ones are Markdown (`Texts.rich`, richtext.py), one-line ones and the footers plain text; placeholders are put
  in by a plain replacement (never str.format), and in Markdown their values are escaped, so a name is never read as
  formatting. Stored under "own_texts"; removing an own text brings the default back.
"""

import re
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import event
from sqlalchemy.orm import Session

from . import config, money, richtext
from . import settings as club_settings
from .commands import CommandError, Context, command, forget_address_form
from .dates import shown, today
from .i18n import ADDRESS, LANGUAGES, message, template
from .schemas import Empty, In, Out

AddressForm = Literal["sie", "du"]


class ClubAddress(BaseModel):
    """How German texts address members (stored under "address", read by commands.address_form)."""

    form: AddressForm = "sie"


@dataclass(frozen=True)
class OwnText:
    """A text the club may replace. `names` name the default's arguments {0}, {1} … in order (a name beyond the
    default's arguments is still offered to own texts); `required` must be in an own text."""

    code: str
    group: Literal["mail", "pdf", "portal", "invite"]
    names: tuple[str, ...]
    required: tuple[str, ...] = ()
    one_line: bool = False
    limit: int = 2000


CATALOG: dict[str, OwnText] = {t.code: t for t in (
    # e-mails the club sends: payment requests, reminders, pre-notifications, coach statements, every footer
    OwnText("pr_mail_subject", "mail", ("club", "period"), one_line=True, limit=200),
    OwnText("pr_mail_hello", "mail", ("name",), one_line=True, limit=200),
    OwnText("pr_mail_fees", "mail", ("period", "names", "amount", "due"), ("amount",)),
    OwnText("pr_mail_subject_reminder1", "mail", ("club", "period"), one_line=True, limit=200),
    OwnText("pr_mail_reminder1", "mail", ("period", "names", "amount", "due"), ("amount",)),
    OwnText("pr_mail_subject_reminder2", "mail", ("club", "period"), one_line=True, limit=200),
    OwnText("pr_mail_reminder2", "mail", ("period", "names", "amount", "due"), ("amount",)),
    OwnText("prenotice_subject", "mail", ("club", "date"), one_line=True, limit=200),
    OwnText("prenotice_text", "mail", ("date", "amount", "mandate", "account", "creditor"),
            ("date", "amount", "mandate")),
    OwnText("cp_mail_subject", "mail", ("club", "period"), one_line=True, limit=200),
    OwnText("cp_mail_hello", "mail", ("name",), one_line=True, limit=200),
    OwnText("cp_mail_body", "mail", ("period", "pay_day")),
    # e-mails that go out by themselves (automails.py); a consent request takes "own_invite_consent" below
    OwnText("auto_join_received_subject", "mail", ("club",), one_line=True, limit=200),
    OwnText("auto_join_received", "mail", ("club",)),
    OwnText("auto_join_accepted_subject", "mail", ("club",), one_line=True, limit=200),
    OwnText("auto_join_accepted", "mail", ("club", "date"), ("date",)),
    OwnText("auto_consent_subject", "mail", ("club",), one_line=True, limit=200),
    OwnText("auto_cancelled_subject", "mail", ("club",), one_line=True, limit=200),
    OwnText("auto_cancelled", "mail", ("club", "received", "date"), ("date",)),
    OwnText("auto_uncancelled_subject", "mail", ("club",), one_line=True, limit=200),
    OwnText("auto_uncancelled", "mail", ("club",)),
    OwnText("auto_withdrawn_subject", "mail", ("club",), one_line=True, limit=200),
    OwnText("auto_withdrawn", "mail", ("club", "received")),
    # the confirmation of a membership, sent on request (membership_letter.py)
    OwnText("proof_mail_subject", "mail", ("club",), one_line=True, limit=200),
    OwnText("proof_mail", "mail", ("club",)),
    OwnText("mail_footer_member", "mail", ("club",), limit=500),
    OwnText("mail_footer_contact", "mail", ("about", "club"), limit=500),
    # the small line at the foot of every PDF
    OwnText("doc_footer", "pdf", ("club", "date"), one_line=True, limit=160),
    # the portal's pages
    OwnText("own_join_intro", "portal", ("club",)),
    OwnText("own_join_done", "portal", ("club",)),
    OwnText("own_consent_intro", "portal", ("club",)),
    OwnText("own_consent_done", "portal", ("club",)),
    # texts to send with a personal link (copied from the app into a mail or chat)
    OwnText("own_invite_join", "invite", ("club", "link", "valid_until"), ("link",)),
    OwnText("own_invite_consent", "invite", ("first_name", "club", "link", "valid_until"), ("link",)),
    OwnText("own_invite_cancel", "invite", ("first_name", "club", "link", "valid_until"), ("link",)),
    OwnText("own_invite_password", "invite", ("first_name", "address", "link", "valid_until"), ("link",)),
    OwnText("own_invite_coach", "invite", ("first_name", "club", "link"), ("link",)),
)}

PLAIN = ("mail_footer_member", "mail_footer_contact")  # small print under every e-mail
SERVER_GROUPS = ("portal", "invite")  # pages and links the desktop app does not have
SERVER_PREFIXES = ("auto_join_", "auto_consent_")  # and e-mails about them (automails.offered)

_PLACEHOLDER = re.compile(r"\{([a-z_]+)\}")
_CONTROL = re.compile(r"[\x00-\x09\x0b-\x1f\x7f-\x9f\u2028\u2029]")


class StoredTexts(BaseModel):
    """{code: {language: text}}: only what the club replaced."""

    texts: dict[str, dict[str, str]] = Field(default_factory=dict)


@dataclass
class Texts:
    """The club's own texts, loaded once for many e-mails or documents."""

    own: dict[str, dict[str, str]] = field(default_factory=dict)

    def __call__(self, code: str, lang: str, **values: str) -> str:
        """The text of `code` in `lang` with the values put in: the club's own, else the default (in the address
        form of the work in progress)."""
        entry = CATALOG[code]
        text = self.own.get(code, {}).get(lang)
        if text:
            return fill(text, values)
        return message(code, lang, *(values.get(n, "") for n in entry.names))

    def rich(self, code: str, lang: str, **values: str) -> richtext.Markdown:
        """The same as Markdown: the club's own text is, a default and every value are taken as they are."""
        text = self.own.get(code, {}).get(lang)
        if text:
            return richtext.Markdown(fill(text, {k: richtext.escape_marks(v) for k, v in values.items()}))
        return richtext.escape_marks(self(code, lang, **values))


def formatted(entry: OwnText) -> bool:
    """Whether the text is Markdown."""
    return not entry.one_line and entry.code not in PLAIN


def set_address(s: Session, form: AddressForm) -> None:
    """Store the address form; the cached one (commands.address_form) is renewed when the transaction ends. The
    listeners stay for the session's life: releasing a savepoint (every step of a setup file) is an "after_commit"
    too, long before the change is really committed or rolled back."""
    club_settings.store(s, "address", ClubAddress(form=form))
    event.listen(s, "after_commit", lambda _s: forget_address_form())
    event.listen(s, "after_soft_rollback", lambda _s, _previous: forget_address_form())


def load(s: Session) -> Texts:
    return Texts(club_settings.load(s, "own_texts", StoredTexts).texts)


def fill(text: str, values: dict[str, str]) -> str:
    """Put the values in by plain replacement (a value is never read as a placeholder or format)."""
    return _PLACEHOLDER.sub(lambda m: str(values.get(m.group(1), m.group(0))), text)


def default(code: str, lang: str, form: str) -> str:
    """The default text with its placeholders by name, as the settings page shows it."""
    entry = CATALOG[code]
    text = template(code, lang, form)
    for i, name in enumerate(entry.names):
        text = text.replace("{" + str(i) + "}", "{" + name + "}")
    return text.replace("{{", "{").replace("}}", "}")


def check(code: str, text: str) -> str:
    """The text as it is stored (line breaks as \\n, ends trimmed), or CommandError."""
    entry = CATALOG.get(code)
    if entry is None:
        raise CommandError("own_text_unknown", 404, code)
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if len(text) > entry.limit:
        raise CommandError("own_text_too_long", 400, entry.limit)
    if entry.one_line and "\n" in text:
        raise CommandError("own_text_one_line", 400)
    if _CONTROL.search(text):
        raise CommandError("own_text_control", 400)
    used = _PLACEHOLDER.findall(text)
    if "{" in _PLACEHOLDER.sub("", text) or "}" in _PLACEHOLDER.sub("", text):
        raise CommandError("own_text_braces", 400)
    for name in used:
        if name not in entry.names:
            raise CommandError("own_text_placeholder_unknown", 400, "{" + name + "}",
                               ", ".join("{" + n + "}" for n in entry.names))
    for name in entry.required:
        if text and name not in used:  # an empty text brings the default back
            raise CommandError("own_text_placeholder_missing", 400, "{" + name + "}")
    return text


def samples(s: Session, lang: str) -> dict[str, str]:
    """Made-up values for the preview, in the language's formats."""
    look = club_settings.load(s, "look", club_settings.ClubLook)
    day = today()
    currency = club_settings.currency(s)
    return {
        "club": look.short_name or look.name, "name": message("own_sample_name", lang),
        "first_name": message("own_sample_first_name", lang), "person": message("own_sample_name", lang),
        "received": shown(day.isoformat(), lang), "names": message("own_sample_names", lang),
        "period": f"{shown(day.replace(month=1, day=1).isoformat(), lang)} – "
                  f"{shown(day.replace(month=6, day=30).isoformat(), lang)}",
        "amount": money.format_amount(60 * 10 ** money.minor_units(currency), currency, lang),
        "due": shown((day + timedelta(days=14)).isoformat(), lang),
        "date": shown((day + timedelta(days=14)).isoformat(), lang),
        "pay_day": shown((day + timedelta(days=3)).isoformat(), lang),
        "valid_until": shown((day + timedelta(days=30)).isoformat(), lang),
        "mandate": message("own_sample_mandate", lang), "account": message("own_sample_account", lang),
        "creditor": look.name, "about": message("own_sample_about", lang),
        "address": message("own_sample_address", lang), "link": "https://verein.example/join#…",
    }


# --- commands --------------------------------------------------------------------------------------------------------

class TextItem(Out):
    code: str
    group: str
    placeholders: list[str]
    required: list[str]
    one_line: bool
    markdown: bool  # with formatting, else plain text
    limit: int
    defaults: dict[str, str]  # language -> the default in the club's address form, placeholders by name
    own: dict[str, str]  # language -> the club's own text (only those it replaced)


class TextsOut(Out):
    address: AddressForm
    items: list[TextItem]


def _out(s: Session) -> TextsOut:
    form = club_settings.load(s, "address", ClubAddress).form
    own = club_settings.load(s, "own_texts", StoredTexts).texts
    return TextsOut(address=form, items=[
        TextItem(code=e.code, group=e.group, placeholders=list(e.names), required=list(e.required),
                 one_line=e.one_line, markdown=formatted(e), limit=e.limit,
                 defaults={lang: default(e.code, lang, form) for lang in LANGUAGES},
                 own={lang: text for lang, text in own.get(e.code, {}).items() if text})
        for e in CATALOG.values() if not (config.settings().local and (
            e.group in SERVER_GROUPS or e.code.startswith(SERVER_PREFIXES)))])


@command("own_texts", "The club's address form (German: Sie or Du) and every text it may replace: placeholders, "
         "the defaults per language and its own texts.", input=Empty, output=TextsOut, method="GET",
         path="/club/texts", tag="settings")
def own_texts(ctx: Context, _: Empty) -> TextsOut:
    return _out(ctx.session)


OwnTextValue = Annotated[str, StringConstraints(max_length=4000)]


class TextsUpdate(In):
    address: AddressForm | None = None
    # {code: {language: text}}; an empty text brings the default back
    texts: dict[str, dict[str, OwnTextValue]] = Field(default_factory=dict, max_length=len(CATALOG))


@command("own_texts_update", "Change the address form or own texts. Each given text replaces the default in its "
         "language (placeholders checked); an empty text brings the default back. Texts left out stay.",
         input=TextsUpdate, output=TextsOut, method="PATCH", path="/club/texts", tag="settings")
def own_texts_update(ctx: Context, p: TextsUpdate) -> TextsOut:
    s = ctx.session
    if p.address is not None:
        set_address(s, p.address)
        ADDRESS.set(p.address)  # this answer's defaults already in the new form
    stored = club_settings.load(s, "own_texts", StoredTexts)
    for code, per_lang in p.texts.items():
        for lang, text in per_lang.items():
            if lang not in LANGUAGES:
                raise CommandError("unknown_language", 400, lang)
            checked = check(code, text)
            if checked:
                stored.texts.setdefault(code, {})[lang] = checked
            else:
                stored.texts.get(code, {}).pop(lang, None)
        if not stored.texts.get(code):
            stored.texts.pop(code, None)
    club_settings.store(s, "own_texts", stored)
    return _out(s)


class PreviewIn(In):
    code: str
    lang: str = "en"
    text: OwnTextValue = ""  # "" shows the default
    address: AddressForm | None = None  # the form to show the default in (else the club's)


class PreviewOut(Out):
    text: str
    html: str  # as an e-mail or a page shows it; "" for plain texts


@command("own_text_preview", "A text with made-up values (an own text being typed, or the default), checked like "
         "own_texts_update; stores nothing.", input=PreviewIn, output=PreviewOut, method="POST",
         path="/club/texts/preview", tag="settings")
def own_text_preview(ctx: Context, p: PreviewIn) -> PreviewOut:
    if p.lang not in LANGUAGES:
        raise CommandError("unknown_language", 400, p.lang)
    text = check(p.code, p.text) if p.text else ""
    values = samples(ctx.session, p.lang)
    rich = formatted(CATALOG[p.code]) if p.code in CATALOG else False
    if text:
        filled = fill(text, {k: richtext.escape_marks(v) for k, v in values.items()} if rich else values)
        return PreviewOut(text=richtext.text(filled) if rich else filled, html=richtext.html(filled) if rich else "")
    form = p.address or club_settings.load(ctx.session, "address", ClubAddress).form
    shown_text = fill(default(p.code, p.lang, form), values)
    return PreviewOut(text=shown_text, html=richtext.html(richtext.escape_marks(shown_text)) if rich else "")


class InviteIn(In):
    code: Literal["own_invite_join", "own_invite_consent", "own_invite_cancel", "own_invite_password",
                  "own_invite_coach"]
    lang: str = ""  # "" = the caller's language
    link: Annotated[str, StringConstraints(max_length=500)]
    first_name: Annotated[str, StringConstraints(max_length=200)] = ""
    address: Annotated[str, StringConstraints(max_length=254)] = ""  # a mailbox's address (password links)
    valid_until: str = ""  # yyyy-mm-dd


@command("own_text_invite", "The text to send with a personal link (sign-up, consent, cancellation, mailbox password, "
         "coach), with the link put in: the club's own text or the default. Stores nothing.", input=InviteIn,
         output=PreviewOut, method="POST", path="/club/texts/invite", tag="system", write=False, audit=False,
         right="any")
def own_text_invite(ctx: Context, p: InviteIn) -> PreviewOut:
    lang = p.lang if p.lang in LANGUAGES else ctx.lang
    look = club_settings.load(ctx.session, "look", club_settings.ClubLook)
    until = shown(p.valid_until[:10], lang) if re.match(r"^\d{4}-\d{2}-\d{2}", p.valid_until) else ""
    # copied into a chat or a mail: without Markdown's marks
    made = load(ctx.session).rich(p.code, lang, club=look.name, link=p.link, first_name=p.first_name,
                                  address=p.address, valid_until=until)
    return PreviewOut(text=richtext.text(made), html=richtext.html(made))


class PortalTexts(Out):
    address: AddressForm
    html: dict[str, dict[str, str]]  # code -> language -> the text with the club's name put in


@command("club_portal_texts", "The texts of the portal's pages (sign-up, confirmation links) in every language: the "
         "club's own or the default in its address form.", input=Empty, output=PortalTexts, method="GET",
         path="/public/club/texts", access="public", tag="settings")
def club_portal_texts(ctx: Context, _: Empty) -> PortalTexts:
    s = ctx.session
    texts = load(s)
    look = club_settings.load(s, "look", club_settings.ClubLook)
    return PortalTexts(address=club_settings.load(s, "address", ClubAddress).form, html={
        e.code: {lang: richtext.html(texts.rich(e.code, lang, club=look.name)) for lang in LANGUAGES}
        for e in CATALOG.values() if e.group == "portal"})

