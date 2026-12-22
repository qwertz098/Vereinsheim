"""Commands of the privacy notice generator (tag "privacy", right "club": the board). Questionnaire, draft with the AI
prompt, saved versions, comparing two versions, publishing one as the club's privacy notice (`terms.py`)."""

import difflib
import json
from typing import Annotated, Literal

from pydantic import Field, StringConstraints
from sqlalchemy import select
from sqlalchemy import text as sql

from .. import dates, terms
from .. import settings as club_settings
from ..commands import CommandError, Context, NotFound, command
from ..config import settings
from ..homepage.markdown import render
from ..models import utcnow
from ..schemas import ById, Empty, In, Ok, Out
from . import answers as answers_mod
from . import facts as facts_mod
from . import prompt, texts
from .answers import Answers, AnswersIn
from .authorities import AUTHORITIES
from .models import PrivacyVersion

TAG = "privacy"


class AuthorityOut(Out):
    code: str
    name: str
    url: str


class AnswersOut(Out):
    answers: Answers
    club_name: str  # the default of controller_name
    authorities: list[AuthorityOut]


def _answers_out(ctx: Context) -> AnswersOut:
    s = ctx.session
    return AnswersOut(answers=answers_mod.load(s),
                      club_name=club_settings.load(s, "look", club_settings.ClubLook).name,
                      authorities=[AuthorityOut(code=k, name=v.name, url=v.url) for k, v in AUTHORITIES.items()])


@command("privacy_answers", "The questionnaire of the privacy notice: what the app cannot know (controller, data "
         "protection officer, hosting, providers, supervisory authority), with the German supervisory authorities.",
         input=Empty, output=AnswersOut, method="GET", path="/privacy/answers", tag=TAG)
def privacy_answers(ctx: Context, _: Empty) -> AnswersOut:
    return _answers_out(ctx)


@command("privacy_answers_update", "Change answers of the privacy notice's questionnaire. Fields left out stay.",
         input=AnswersIn, output=AnswersOut, method="PATCH", path="/privacy/answers", tag=TAG)
def privacy_answers_update(ctx: Context, p: AnswersIn) -> AnswersOut:
    s = ctx.session
    current = answers_mod.load(s)
    club_settings.store(s, answers_mod.KEY, current.model_copy(update=p.model_dump(exclude_none=True)))
    return _answers_out(ctx)


class DraftOut(Out):
    text: dict[str, str]  # language -> Markdown
    html: dict[str, str]  # language -> HTML (the website's safe renderer)
    facts: facts_mod.Facts
    missing: list[str]  # answers a version still needs
    placeholders: list[str]  # "[…]" to fill in before a version can be published
    too_long: list[str]  # languages longer than the terms page takes


def _too_long(text: dict[str, str]) -> list[str]:
    return [k for k, t in text.items() if len(t.strip()) > terms.MAX_TEXT]  # the terms page strips the text


def _placeholders(text: dict[str, str]) -> list[str]:
    return list(dict.fromkeys(p for t in text.values() for p in texts.placeholders(t)))


def _draft(ctx: Context) -> tuple[facts_mod.Facts, Answers, dict[str, str]]:
    s = ctx.session
    f = facts_mod.collect(s)
    a = answers_mod.load(s)
    day = dates.today()
    return f, a, {lang: texts.generate(f, a, lang, day) for lang in texts.LANGS}


@command("privacy_draft", "The privacy notice generated now from the modules switched on, their settings and the "
         "questionnaire, in German and English (Markdown and HTML), with what is still missing. A template, not legal "
         "advice.", input=Empty, output=DraftOut, method="GET", path="/privacy/draft", tag=TAG)
def privacy_draft(ctx: Context, _: Empty) -> DraftOut:
    f, a, text = _draft(ctx)
    return DraftOut(text=text, html={k: render(v) for k, v in text.items()}, facts=f,
                    missing=answers_mod.missing(a, f.model_dump()),
                    placeholders=_placeholders(text), too_long=_too_long(text))


# more than fits, so a text over the limit gets the answer that says so
Markdown = Annotated[str, StringConstraints(max_length=5 * terms.MAX_TEXT)]


class PreviewIn(In):
    text: Markdown


class PreviewOut(Out):
    html: str


@command("privacy_preview", "Markdown of an edited privacy notice as the terms page shows it.", input=PreviewIn,
         output=PreviewOut, method="POST", path="/privacy/preview", tag=TAG, write=False, audit=False)
def privacy_preview(ctx: Context, p: PreviewIn) -> PreviewOut:
    return PreviewOut(html=render(p.text))


class PromptIn(In):
    target: Literal["de", "en"] = "de"  # the language of the notice the AI writes


class PromptOut(Out):
    prompt: str


@command("privacy_prompt", "A prompt for an AI assistant to improve the wording of the generated privacy notice: the "
         "app's facts, the answers and the draft, nothing from the member list. In the caller's language, "
         "asking for the notice in `target`.", input=PromptIn, output=PromptOut, method="GET",
         path="/privacy/prompt", tag=TAG)
def privacy_prompt(ctx: Context, p: PromptIn) -> PromptOut:
    f, a, text = _draft(ctx)
    return PromptOut(prompt=prompt.build(f, a, text[p.target], ctx.lang, p.target))


class VersionItem(Out):
    id: int
    version: int
    edited: bool
    note: str
    created_at: str
    created_by: str  # login
    published_at: str | None
    published_by: str
    published_as: int | None
    live: bool  # this is what the terms page shows now
    placeholders: list[str]  # "[…]" to fill in: publishing refuses


class VersionsOut(Out):
    items: list[VersionItem]
    published_version: int  # the terms page's version of the privacy notice (0: none)
    published_elsewhere: bool  # the terms page shows a text that is not one of these versions (edited or a link)


def _item(v: PrivacyVersion, live: terms.StoredDoc) -> VersionItem:
    return VersionItem(id=v.id, version=v.version, edited=v.edited, note=v.note, created_at=v.created_at,
                       created_by=v.actor, published_at=v.published_at, published_by=v.published_by,
                       published_as=v.published_as, live=live.mode == "text" and v.published_as == live.version,
                       placeholders=_placeholders(json.loads(v.text)))


def _versions(ctx: Context) -> VersionsOut:
    s = ctx.session
    live = terms.published(s, "privacy")
    rows = list(s.scalars(select(PrivacyVersion).order_by(PrivacyVersion.version.desc())))
    items = [_item(v, live) for v in rows]
    return VersionsOut(items=items, published_version=live.version if live.mode != "none" else 0,
                       published_elsewhere=live.mode != "none" and not any(i.live for i in items))


@command("privacy_versions", "Saved versions of the privacy notice, newest first, and which one the terms page shows.",
         input=Empty, output=VersionsOut, method="GET", path="/privacy/versions", tag=TAG)
def privacy_versions(ctx: Context, _: Empty) -> VersionsOut:
    return _versions(ctx)


class SaveIn(In):
    text: dict[Literal["de", "en"], Markdown] | None = None  # edited text per language; left out: the draft
    note: Annotated[str, StringConstraints(max_length=200)] = ""


class VersionOut(Out):
    item: VersionItem
    text: dict[str, str]
    html: dict[str, str]
    answers: dict[str, object]
    facts: dict[str, object]


def _version_out(ctx: Context, v: PrivacyVersion) -> VersionOut:
    text: dict[str, str] = json.loads(v.text)
    return VersionOut(item=_item(v, terms.published(ctx.session, "privacy")), text=text,
                      html={k: render(t) for k, t in text.items()}, answers=json.loads(v.answers),
                      facts=json.loads(v.facts))


def _here(code: str) -> str:
    """The desktop app puts a version in force; it publishes nothing."""
    return f"{code}_local" if settings().local else code


def _login(ctx: Context) -> str:
    return ctx.actor.split(":", 1)[-1]


@command("privacy_version_save", "Save the privacy notice as a new version: the generated draft, or the board's edited "
         "text per language. Refused while answers are missing.", input=SaveIn, output=VersionOut, method="POST",
         path="/privacy/versions", tag=TAG)
def privacy_version_save(ctx: Context, p: SaveIn) -> VersionOut:
    s = ctx.session
    f, a, draft = _draft(ctx)
    if missing := answers_mod.missing(a, f.model_dump()):
        raise CommandError("privacy_incomplete", 409, fields=missing)
    edited: dict[str, str] = {k: t.replace("\r\n", "\n").strip() + "\n" for k, t in (p.text or {}).items()
                              if t.strip()}
    text = {**draft, **edited}
    if too_long := _too_long(text):
        raise CommandError("privacy_too_long", 400, ", ".join(too_long), terms.MAX_TEXT)
    # the table's own counter: the number of a deleted version is not given again (notes and the audit log name it)
    number = (s.scalar(sql("SELECT seq FROM sqlite_sequence WHERE name = 'privacy_version'")) or 0) + 1
    v = PrivacyVersion(version=number, text=json.dumps(text, ensure_ascii=False),
                       answers=a.model_dump_json(), facts=f.model_dump_json(),
                       edited=any(edited.get(k, draft[k]) != draft[k] for k in draft), note=p.note,
                       actor=_login(ctx), created_at=utcnow())
    s.add(v)
    s.flush()
    ctx.audit_target = str(v.id)
    return _version_out(ctx, v)


def _get(ctx: Context, id_: int) -> PrivacyVersion:
    v = ctx.session.get(PrivacyVersion, id_)
    if v is None:
        raise NotFound()
    return v


@command("privacy_version", "One saved version of the privacy notice with its text (Markdown and HTML) and what it was "
         "made from.", input=ById, output=VersionOut, method="GET", path="/privacy/versions/{id}", tag=TAG)
def privacy_version(ctx: Context, p: ById) -> VersionOut:
    return _version_out(ctx, _get(ctx, p.id))


@command("privacy_version_delete", "Delete a saved version that was never published (published ones stay as the "
         "record of what members were told).", input=ById, output=Ok, method="DELETE", path="/privacy/versions/{id}",
         tag=TAG)
def privacy_version_delete(ctx: Context, p: ById) -> Ok:
    v = _get(ctx, p.id)
    if v.published_at:
        raise CommandError(_here("privacy_published_stays"), 409)
    ctx.session.delete(v)
    return Ok()


class PublishIn(ById):
    checked: bool = False  # checked by a professional: the note "template, not legal advice" is left out


@command("privacy_publish", "Publish a saved version as the club's privacy notice: the next version of the privacy "
         "document on the terms page (/terms/privacy, footers of portal, coach page and website). With `checked` (a "
         "professional checked it) without the note that it is a template. Each version is published once; refused "
         "while it has placeholders.", input=PublishIn, output=VersionsOut, method="POST",
         path="/privacy/versions/{id}/publish", tag=TAG)
def privacy_publish(ctx: Context, p: PublishIn) -> VersionsOut:
    v = _get(ctx, p.id)
    if v.published_at:
        raise CommandError(_here("privacy_already_published"), 409)
    text: dict[str, str] = json.loads(v.text)
    if open_ := _placeholders(text):
        raise CommandError("privacy_placeholders", 409, ", ".join(open_))
    if p.checked:
        text = {k: texts.without_note(t) for k, t in text.items()}
        v.text = json.dumps(text, ensure_ascii=False)  # the record is what members read
    doc = terms.publish_info(ctx.session, "privacy", text)
    v.published_at = doc.updated_at
    v.published_by = _login(ctx)
    v.published_as = doc.version
    return _versions(ctx)


class DiffIn(In):
    a: int = Field(description="the older version's id")
    b: int = Field(description="the newer version's id")
    lang: Literal["de", "en"] = "de"


class DiffLine(Out):
    op: Literal[" ", "+", "-"]
    text: str


class DiffOut(Out):
    lines: list[DiffLine]
    added: int
    removed: int


@command("privacy_diff", "Compare two saved versions of the privacy notice in one language, line by line.",
         input=DiffIn, output=DiffOut, method="GET", path="/privacy/diff", tag=TAG)
def privacy_diff(ctx: Context, p: DiffIn) -> DiffOut:
    old = json.loads(_get(ctx, p.a).text).get(p.lang, "").splitlines()
    new = json.loads(_get(ctx, p.b).text).get(p.lang, "").splitlines()
    lines: list[DiffLine] = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(a=old, b=new, autojunk=False).get_opcodes():
        if tag == "equal":
            lines += [DiffLine(op=" ", text=t) for t in old[i1:i2]]
            continue
        lines += [DiffLine(op="-", text=t) for t in old[i1:i2]]
        lines += [DiffLine(op="+", text=t) for t in new[j1:j2]]
    return DiffOut(lines=lines, added=sum(x.op == "+" for x in lines), removed=sum(x.op == "-" for x in lines))
