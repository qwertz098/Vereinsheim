"""The website's own touch (Kristian, 2026-12-20: "Dann noch für den individuellen Touch implementieren", choice
"Homepage-Gestaltung"): a layout template, fonts from a few bundled OFL fonts, a start picture with title and text,
colours from the club's look, and for advanced users their own CSS.

The own CSS only ever reaches the public website: it is served as a stylesheet that only the website's pages load,
every rule is put under `.hp-site` (the website's root element), and what could load from elsewhere or run code is
refused (@import, @font-face, url() to anything but the website's own photos, expression(), escapes, `<`). So it
cannot touch the administration, the sign-up portal or the consent pages, and cannot send a reader's data anywhere.
"""

import hashlib
import re
from typing import Annotated, Literal

from pydantic import BaseModel, StringConstraints
from sqlalchemy.orm import Session

from .. import modules
from .. import settings as club_settings
from ..commands import CommandError, Context, FileResult, NotFound, command
from ..schemas import Empty, In, Out
from .models import HpPhoto

TAG = "homepage"
Layout = Literal["classic", "magazine", "compact"]
Font = Literal["plex", "system", "oswald", "lora", "nunito"]
MAX_CSS = 20_000
SCOPE = ".hp-site"


class Design(BaseModel):
    layout: Layout = "classic"
    heading_font: Font = "plex"
    body_font: Font = "plex"
    hero_photo_id: int | None = None
    hero_title: str = ""  # over the start picture; empty: the club's name
    hero_text: str = ""
    description: str = ""  # the site's description for search engines and link previews
    custom_css: str = ""  # as written by the club
    css: str = ""  # as served: scoped under .hp-site
    css_version: str = ""


def load(s: Session) -> Design:
    return club_settings.load(s, "homepage_design", Design)


class DesignOut(Out):
    layout: Layout
    heading_font: Font
    body_font: Font
    hero_photo_id: int | None
    hero_title: str
    hero_text: str
    description: str
    custom_css: str


def _out(d: Design) -> DesignOut:
    return DesignOut(**d.model_dump(include=set(DesignOut.model_fields)))


@command("homepage_design", "The website's layout, fonts, start picture, description and own CSS.", input=Empty,
         output=DesignOut, method="GET", path="/homepage/design", tag=TAG)
def homepage_design(ctx: Context, _: Empty) -> DesignOut:
    modules.require(ctx, "homepage")
    return _out(load(ctx.session))


class DesignUpdate(In):
    layout: Layout | None = None
    heading_font: Font | None = None
    body_font: Font | None = None
    hero_photo_id: int | None = None  # null: no start picture
    hero_title: Annotated[str, StringConstraints(max_length=120)] | None = None
    hero_text: Annotated[str, StringConstraints(max_length=400)] | None = None
    description: Annotated[str, StringConstraints(max_length=300)] | None = None
    custom_css: Annotated[str, StringConstraints(max_length=MAX_CSS, strip_whitespace=False)] | None = None


@command("homepage_design_update", "Change the website's look. Fields left out stay; own CSS is checked and only "
         "ever applies to the public website.", input=DesignUpdate, output=DesignOut, method="PATCH",
         path="/homepage/design", tag=TAG)
def homepage_design_update(ctx: Context, p: DesignUpdate) -> DesignOut:
    modules.require(ctx, "homepage")
    s = ctx.session
    d = load(s)
    changes = p.model_dump(exclude_unset=True)
    if changes.get("hero_photo_id") is not None and s.get(HpPhoto, changes["hero_photo_id"]) is None:
        raise CommandError("hp_unknown_photo", 400, changes["hero_photo_id"])
    if "custom_css" in changes:
        raw = changes["custom_css"] or ""
        changes["css"] = scope_css(raw)
        changes["css_version"] = hashlib.sha256(changes["css"].encode()).hexdigest()[:12] if raw.strip() else ""
    d = d.model_copy(update=changes)
    club_settings.store(s, "homepage_design", d)
    return _out(d)


class CssQuery(In):
    v: str = ""


@command("homepage_style", "The website's own CSS (scoped to the website).", input=CssQuery, output=None,
         method="GET", path="/public/homepage/style.css", access="public", tag=TAG)
def homepage_style(ctx: Context, p: CssQuery) -> FileResult:
    if not modules.enabled(ctx.session).get("homepage", False):
        raise NotFound()  # like every public address of the website while the module is off
    d = load(ctx.session)
    if not d.css_version:
        raise NotFound()
    return FileResult(d.css.encode(), "text/css; charset=utf-8", d.css_version,
                      cache_seconds=31_536_000 if p.v == d.css_version else 0)


# --- own CSS ---------------------------------------------------------------------------------------------------------

_FORBIDDEN = [
    (re.compile(r"\\"), "\\"),  # escapes would hide everything below
    (re.compile(r"<"), "<"),
    (re.compile(r"expression\s*\(", re.IGNORECASE), "expression()"),
    (re.compile(r"javascript\s*:", re.IGNORECASE), "javascript:"),
    (re.compile(r"-moz-binding|behavior\s*:", re.IGNORECASE), "binding"),
    (re.compile(r"image-set\s*\(|(?<![\w-])(src|image)\s*\(", re.IGNORECASE), "image()/image-set()/src()"),
    (re.compile(r"//"), "//"),
]
_URL = re.compile(r"url\s*\(\s*(['\"]?)(.*?)\1\s*\)", re.IGNORECASE | re.DOTALL)
_OWN_URL = re.compile(r"^/api/v1/public/homepage/photos/\d+(\?size=(large|thumb))?$")
_ALLOWED_AT = {"media", "supports", "keyframes", "-webkit-keyframes", "container", "layer"}
_GROUPING_AT = {"media", "supports", "container", "layer"}


def _check(css: str) -> None:
    for pattern, name in _FORBIDDEN:
        if pattern.search(css):
            raise CommandError("hp_bad_css", 400, name)
    for m in _URL.finditer(css):
        if not _OWN_URL.match(m.group(2).strip()):
            raise CommandError("hp_bad_css", 400, f"url({m.group(2).strip()[:60]})")
    if re.search(r"url\s*\(", _URL.sub("", css), re.IGNORECASE):
        raise CommandError("hp_bad_css", 400, "url(")


def _strip_comments(css: str) -> str:
    out, i = [], 0
    while i < len(css):
        if css.startswith("/*", i):
            end = css.find("*/", i + 2)
            if end < 0:
                raise CommandError("hp_bad_css", 400, "/*")
            i = end + 2
            continue
        if css[i] in "\"'":
            quote, j = css[i], i + 1
            while j < len(css) and css[j] != quote:
                if css[j] == "\n":
                    raise CommandError("hp_bad_css", 400, quote)
                j += 1
            out.append(css[i:j + 1])
            i = j + 1
            continue
        out.append(css[i])
        i += 1
    return "".join(out)


def _blocks(css: str) -> list[tuple[str, str]]:
    """Top-level (prelude, body) pairs; braces inside strings do not count."""
    out, i, start, depth, prelude = [], 0, 0, 0, ""
    quote = ""
    while i < len(css):
        ch = css[i]
        if quote:
            quote = "" if ch == quote else quote
        elif ch in "\"'":
            quote = ch
        elif ch == "{":
            if depth == 0:
                prelude, start = css[start:i], i + 1
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth < 0:
                raise CommandError("hp_bad_css", 400, "}")
            if depth == 0:
                out.append((prelude.strip(), css[start:i]))
                start = i + 1
        elif ch == ";" and depth == 0:
            raise CommandError("hp_bad_css", 400, css[start:i].strip()[:60] or ";")
        i += 1
    if depth or css[start:].strip():
        raise CommandError("hp_bad_css", 400, "{")
    return out


def _without_strings(css: str) -> str:
    return re.sub(r"\"[^\"]*\"|'[^']*'", "", css)


def _scope_selector(selector: str) -> str:
    parts = []
    for one in _split_selectors(selector):
        one = one.strip()
        if not one:
            continue
        # html, body and :root mean the website itself
        one = re.sub(r"^(html|body|:root)(?![\w-])\s*", "", one)
        parts.append(f"{SCOPE} {one}".strip() if one else SCOPE)
    return ", ".join(parts)


def _split_selectors(selector: str) -> list[str]:
    out, depth, current = [], 0, ""
    for ch in selector:
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth -= 1
        if ch == "," and depth == 0:
            out.append(current)
            current = ""
        else:
            current += ch
    out.append(current)
    return out


def _scope_rules(css: str, level: int = 0) -> str:
    if level > 3:
        raise CommandError("hp_bad_css", 400, "@")
    out = []
    for prelude, body in _blocks(css):
        if prelude.startswith("@"):
            name = re.match(r"@([\w-]+)", prelude)
            word = name.group(1).lower() if name else ""
            if word not in _ALLOWED_AT:
                raise CommandError("hp_bad_css", 400, f"@{word}")
            if word in _GROUPING_AT:
                inner = _scope_rules(body, level + 1)
            else:  # keyframes: steps with declarations, nothing else
                if "@" in _without_strings(body) or "&" in _without_strings(body):
                    raise CommandError("hp_bad_css", 400, "@")
                inner = body.strip()
            out.append(f"{prelude} {{\n{inner}\n}}")
        else:
            if not prelude:
                raise CommandError("hp_bad_css", 400, "{")
            # no nesting, @scope or other at-rules inside a rule: each could step out of .hp-site
            for sign in ("{", "&", "@"):
                if sign in _without_strings(body):
                    raise CommandError("hp_bad_css", 400, sign)
            out.append(f"{_scope_selector(prelude)} {{{body.strip()}}}")
    return "\n".join(out)


def scope_css(raw: str) -> str:
    """The club's CSS as served: checked, without comments, every rule under `.hp-site`."""
    if not raw.strip():
        return ""
    if len(raw) > MAX_CSS:
        raise CommandError("hp_bad_css", 400, f"> {MAX_CSS}")
    css = _strip_comments(raw)
    _check(css)
    return _scope_rules(css)
