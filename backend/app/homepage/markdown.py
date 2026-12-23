"""Markdown to HTML for the website, safe to put into a page as it is.

Editors and coaches write Markdown (or use the WYSIWYG editor, which stores Markdown too). Safety comes from what
the renderer can produce, not from cleaning afterwards:
- raw HTML is never passed through (markdown-it with `html=False` shows it as text);
- links only to http(s), mailto and tel addresses and to paths of this site (markdown-it's own check refuses
  javascript:, vbscript:, file: and data: first; this allow-list is stricter);
- pictures only from the club's own photos, written `![text](photo:12)`; `photo_src` says where a photo is served
  and returns None when it may not be shown (no consent): then only its text appears. Pictures from other sites are
  never loaded (they would tell those sites who reads the page).
"""

import re
from collections.abc import Callable, Sequence
from html import escape
from typing import Any

from markdown_it import MarkdownIt
from markdown_it.token import Token

PhotoSrc = Callable[[int], str | None]
_PHOTO = re.compile(r"^photo:(\d{1,9})$")
_LINK_OK = re.compile(r"^(https?://|mailto:|tel:|/(?!/)|#)", re.IGNORECASE)


def _image(self: Any, tokens: Sequence[Token], idx: int, options: Any, env: dict[str, Any]) -> str:
    token = tokens[idx]
    alt = self.renderInlineAsText(token.children or [], options, env)
    m = _PHOTO.match(str(token.attrGet("src") or ""))
    photo_src: PhotoSrc | None = env.get("photo_src")
    src = photo_src(int(m.group(1))) if m and photo_src else None
    if src is None:
        return escape(alt)
    return f'<img src="{escape(src)}" alt="{escape(alt)}" loading="lazy" />'


def _parser() -> MarkdownIt:
    md = MarkdownIt("commonmark", {"html": False, "linkify": False, "typographer": False})
    md.enable(["strikethrough", "table"])
    md.add_render_rule("image", _image)  # the photo comes from `env`, so one parser serves every thread
    # wide tables scroll inside their own box instead of widening the page on a phone
    md.add_render_rule("table_open", lambda self, tokens, idx, options, env:
                       '<div class="table-scroll">' + self.renderToken(tokens, idx, options, env))
    md.add_render_rule("table_close", lambda self, tokens, idx, options, env:
                       self.renderToken(tokens, idx, options, env) + "</div>")
    return md


_MD = _parser()


def photo_ids(text: str) -> set[int]:
    """The photos a text shows (`photo:<id>` pictures)."""
    out: set[int] = set()
    for token in _MD.parse(text or ""):
        for child in token.children or []:
            if child.type == "image" and (m := _PHOTO.match(str(child.attrGet("src") or ""))):
                out.add(int(m.group(1)))
    return out


_PICTURE = re.compile(r"!\[(?:\\.|[^\]\\])*\]\(photo:\d{1,9}\)")


def without_photos(text: str) -> str:
    """The text for places that show no pictures (calendar apps): without the club's photos."""
    return re.sub(r"\n{3,}", "\n\n", _PICTURE.sub("", text)).strip()


def render(text: str, photo_src: PhotoSrc | None = None) -> str:
    """The HTML of a Markdown text."""
    env: dict[str, Any] = {"photo_src": photo_src}
    tokens = _MD.parse(text or "", env)
    for token in tokens:
        for child in token.children or []:
            if child.type == "link_open":
                href = str(child.attrGet("href") or "")
                if not _LINK_OK.match(href):
                    child.attrSet("href", "#")
                elif href.lower().startswith(("http://", "https://")):
                    child.attrSet("rel", "noopener nofollow")
    return _MD.renderer.render(tokens, _MD.options, env)
