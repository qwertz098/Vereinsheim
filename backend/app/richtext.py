"""Messages written as Markdown, in the three shapes they go out in: HTML for an e-mail, plain text for the same
e-mail's text part (and for mail programs that show no HTML), and WhatsApp's own marks (*bold*, _italic_).

The rules are those of the website (homepage/markdown.py): no raw HTML, links to web, mail and phone addresses only.
Two differences: a line break stays one (a message is typed, not set), and pictures are the message's own files,
written `![text](picture:2)` with the number the file has in its message. A picture from elsewhere is never loaded, so
an e-mail tells nobody that it was opened."""

import re
from collections.abc import Callable, Sequence
from html import escape
from typing import Annotated, Any, Literal

from markdown_it import MarkdownIt
from markdown_it.token import Token
from pydantic import StringConstraints

from . import roles
from .commands import Context, command
from .homepage import markdown
from .schemas import In, Out

PictureSrc = Callable[[int], str | None]
_PICTURE = re.compile(r"^picture:(\d{1,3})$")
_LINK_OK = re.compile(r"^(https?://|mailto:|tel:)", re.IGNORECASE)
_ADDRESS = re.compile(r"""(https?://[^\s<>"]*[^\s<>".,;:!?)'])""")
_WHATSAPP = {"strong": "*", "em": "_", "s": "~"}


def _number(token: Token) -> int | None:
    m = _PICTURE.match(str(token.attrGet("src") or ""))
    return int(m.group(1)) if m else None


def _image(self: Any, tokens: Sequence[Token], idx: int, options: Any, env: dict[str, Any]) -> str:
    alt = self.renderInlineAsText(tokens[idx].children or [], options, env)
    number = _number(tokens[idx])
    src = env["picture_src"](number) if number is not None else None
    return f'<img src="{escape(src)}" alt="{escape(alt)}" style="max-width:100%;height:auto" />' if src else escape(alt)


def _parser() -> MarkdownIt:
    md = MarkdownIt("commonmark", {"html": False, "linkify": False, "typographer": False, "breaks": True})
    md.enable(["strikethrough", "table"])
    md.disable("code")  # an indented line is an indented line, not program code
    md.add_render_rule("image", _image)
    return md


_MD = _parser()


def with_links(line: str) -> str:
    """Plain text as HTML: escaped, its web addresses as links."""
    parts = _ADDRESS.split(line)  # every second part is an address
    return "".join(f'<a href="{escape(x)}" rel="noopener nofollow" target="_blank">{escape(x)}</a>' if n % 2 else
                   escape(x) for n, x in enumerate(parts))


def pictures(text: str) -> set[int]:
    """The numbers of the pictures a text shows."""
    return {n for token in _MD.parse(text or "") for child in token.children or []
            if child.type == "image" and (n := _number(child)) is not None}


def html(text: str, picture_src: PictureSrc = lambda _n: None) -> str:
    """The HTML of a text (a message, a consent), safe to put into a page or an e-mail as it is."""
    env: dict[str, Any] = {"picture_src": picture_src}
    tokens = _MD.parse(text or "", env)
    for token in tokens:
        linked = False
        for child in token.children or []:
            if child.type == "text" and not linked and "://" in child.content:
                child.type, child.content = "html_inline", with_links(child.content)
            elif child.type == "link_close":
                linked = False
            elif child.type == "link_open":
                linked = True
                if _LINK_OK.match(str(child.attrGet("href") or "")):
                    child.attrSet("rel", "noopener nofollow")
                    child.attrSet("target", "_blank")
                else:
                    child.attrs = {}  # an address within this app leads nowhere from a mailbox
    return _MD.renderer.render(tokens, _MD.options, env)


# --- as text ---------------------------------------------------------------------------------------------------------

def _inline(children: Sequence[Token], whatsapp: bool) -> str:
    out: list[str] = []
    links: list[tuple[str, int]] = []
    for t in children:
        kind, _, end = t.type.rpartition("_")
        if t.type in ("softbreak", "hardbreak"):
            out.append("\n")
        elif t.type == "image":
            if t.content:
                out.append(f"[{t.content}]")
        elif t.type == "link_open":
            links.append((str(t.attrGet("href") or ""), len(out)))
        elif t.type == "link_close":
            href, start = links.pop()
            shown = "".join(out[start:])
            bare = re.sub(r"^(mailto:|tel:)", "", href, flags=re.IGNORECASE)
            if _LINK_OK.match(href) and shown != bare:
                out.append(f" ({bare})" if shown else bare)
        elif end in ("open", "close") and kind in _WHATSAPP:
            out.append(_WHATSAPP[kind] if whatsapp else "")
        else:
            out.append(t.content)
    return "".join(out)


def text(source: str, style: Literal["plain", "whatsapp"] = "plain") -> str:
    """The message without Markdown's marks: lists keep their bullets, links show where they lead, a picture its
    description."""
    whatsapp = style == "whatsapp"
    blocks: list[str] = []
    lists: list[int | None] = []  # the next number of each open list; None: bullets
    prefix = ""  # the bullet or number the next paragraph begins with
    tight = False  # the next block follows without an empty line
    row: list[str] = []
    heading = False

    def add(block: str) -> None:
        nonlocal prefix, tight
        indent = "  " * max(len(lists) - 1, 0)
        lead = f"{indent}{prefix}"
        rest = " " * len(lead) if lists else ""
        blocks.append(("" if not blocks else "\n" if tight else "\n\n")
                      + "\n".join((lead if n == 0 else rest) + line for n, line in enumerate(block.split("\n"))))
        prefix, tight = " " * len(prefix), False

    for t in _MD.parse(source or ""):
        if t.type in ("bullet_list_open", "ordered_list_open"):
            tight = bool(lists)
            lists.append(int(t.attrGet("start") or 1) if t.type == "ordered_list_open" else None)
        elif t.type in ("bullet_list_close", "ordered_list_close"):
            lists.pop()
            prefix, tight = "", bool(lists)
        elif t.type == "list_item_open":
            number = lists[-1]
            prefix = "- " if number is None else f"{number}. "
            if number is not None:
                lists[-1] = number + 1
        elif t.type == "list_item_close":
            tight = True
        elif t.type == "tr_open":
            row = []
        elif t.type == "tr_close":
            add(" | ".join(row))
            tight = True
        elif t.type == "table_close":
            tight = False
        elif t.type == "inline":
            content = _inline(t.children or [], whatsapp)
            if t.level and _in_cell(t):
                row.append(content)
            elif content.strip():
                add(f"*{content}*" if heading and whatsapp and "*" not in content else content)
        elif t.type in ("heading_open", "heading_close"):
            heading = t.type == "heading_open"
        elif t.type in ("fence", "code_block"):
            add(t.content.rstrip("\n"))
        elif t.type == "hr":
            add("---")
    return "".join(blocks)


def _in_cell(token: Token) -> bool:
    return bool(token.meta.get("cell"))


def _mark_cells(state: Any) -> None:
    """Tell the texts of table cells from paragraphs, for `text`."""
    for before, token in zip(state.tokens, state.tokens[1:], strict=False):
        if before.type in ("th_open", "td_open") and token.type == "inline":
            token.meta["cell"] = True


_MD.core.ruler.push("mark_cells", _mark_cells)


# --- the preview of the editor ---------------------------------------------------------------------------------------

class PreviewIn(In):
    text: Annotated[str, StringConstraints(max_length=100_000)]
    kind: Literal["message", "page"] = "message"  # a message keeps line breaks and has pictures of its own


class Html(Out):
    html: str


def preview(text_: str, kind: str = "message") -> Html:
    """For the web app, which puts its own files in for the addresses `picture:<number>`."""
    return Html(html=html(text_, lambda n: f"picture:{n}") if kind == "message" else markdown.render(text_))


@command("text_preview", "A text written as Markdown as it will look: of a message, or of a page (terms, exercises).",
         input=PreviewIn, output=Html, method="POST", path="/text/preview", tag="system", right=roles.ANY,
         write=False, audit=False)
def text_preview(ctx: Context, p: PreviewIn) -> Html:
    return preview(p.text, p.kind)
