"""The Vereinsheim mark (logo F1: a roof over three people, the middle one in the club's second colour) and the
club's look in the page head (title, theme colour, icons), so link previews and the first paint already show the club.

The mark is drawn the same way in frontend/src/brand.ts (markSvg); frontend/public/favicon.svg is written from
mark_svg() by scripts/make_icons.py, and tests on both sides check that all three agree.
"""

import re
from dataclasses import dataclass
from html import escape

DEFAULT_PRIMARY = "#1f6fd1"
DEFAULT_ACCENT = "#e0a24a"
DEFAULT_NAME = "Vereinsheim"

# Shapes on a 64 x 64 grid.
ROOF = "M8 30 32 11l24 19"
SIDES = "M13.5 52a7.5 7.5 0 0 1 15 0zm22 0a7.5 7.5 0 0 1 15 0z"
MIDDLE = "M23.5 52a8.5 8.5 0 0 1 17 0z"
# Below this contrast between second and main colour the middle person gets an outline in the foreground colour.
OUTLINE_BELOW = 1.6

# Pictures of the club (logo, icon, mark) are never pages: no scripts, no requests, even when opened directly.
PICTURE_CSP = "default-src 'none'; style-src 'unsafe-inline'; sandbox"


def _rgb(colour: str) -> tuple[int, int, int]:
    n = int(colour[1:], 16)
    return (n >> 16) & 255, (n >> 8) & 255, n & 255


def _luminance(colour: str) -> float:
    lin = [(v / 255 / 12.92) if v / 255 <= 0.03928 else ((v / 255 + 0.055) / 1.055) ** 2.4 for v in _rgb(colour)]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast(a: str, b: str) -> float:
    x, y = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


def on_colour(colour: str) -> str:
    """Black or white, whichever reads better on the colour (WCAG relative luminance)."""
    return "#000000" if _luminance(colour) > 0.179 else "#ffffff"


def mark_svg(primary: str, accent: str) -> str:
    """The mark as an SVG document. Colours must be validated #rrggbb (settings._colour); they go in unescaped."""
    fg = on_colour(primary)
    outline = (f' stroke="{fg}" stroke-width="3" stroke-linejoin="round" paint-order="stroke"'
               if contrast(accent, primary) < OUTLINE_BELOW else "")
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
        f'<rect width="64" height="64" rx="14" fill="{primary}"/>'
        f'<path d="{ROOF}" fill="none" stroke="{fg}" stroke-width="5.5" stroke-linecap="round" '
        'stroke-linejoin="round"/>'
        f'<g fill="{fg}"><circle cx="21" cy="37" r="4.3"/><circle cx="43" cy="37" r="4.3"/><path d="{SIDES}"/></g>'
        f'<g fill="{accent}"{outline}><circle cx="32" cy="34.5" r="4.8"/><path d="{MIDDLE}"/></g></svg>'
    )


@dataclass
class HeadLook:
    name: str
    short_name: str
    primary: str
    accent: str
    logo_url: str
    icon_url: str
    mark_url: str
    public_url: str


def is_default(look: HeadLook) -> bool:
    return not look.logo_url and look.primary == DEFAULT_PRIMARY and look.accent == DEFAULT_ACCENT


def icon_links(look: HeadLook) -> list[dict[str, str]]:
    """The page's icon links; frontend/src/brand.ts (iconLinks) gives the same."""
    if is_default(look):
        return [{"rel": "icon", "href": "/icons/favicon-32.png", "sizes": "32x32", "type": "image/png"},
                {"rel": "icon", "href": "/favicon.svg", "type": "image/svg+xml"},
                {"rel": "apple-touch-icon", "href": "/icons/apple-touch-icon.png"}]
    if look.logo_url:
        square = look.icon_url or look.logo_url
        return [{"rel": "icon", "href": square}, {"rel": "apple-touch-icon", "href": square}]
    return [{"rel": "icon", "href": look.mark_url, "type": "image/svg+xml"},
            {"rel": "apple-touch-icon", "href": look.icon_url or "/icons/apple-touch-icon.png"}]


_HEAD_TAGS = re.compile(r'\s*(?:<link rel="(?:icon|apple-touch-icon)"[^>]*>|<meta name="theme-color"[^>]*>|'
                        r'<meta property="og:[^"]*"[^>]*>|<title>.*?</title>)', re.DOTALL)


def render_index(html: str, look: HeadLook) -> str:
    """index.html with the club's title, theme colour and icons in place of Vereinsheim's (HTML-escaped)."""
    shown = look.short_name or look.name or DEFAULT_NAME
    tags = [f"<title>{escape(shown)}</title>",
            f'<meta name="theme-color" content="{escape(look.primary)}" />',
            f'<meta property="og:title" content="{escape(look.name or DEFAULT_NAME)}" />']
    for link in icon_links(look):
        attrs = " ".join(f'{k}="{escape(v)}"' for k, v in link.items())
        tags.append(f"<link {attrs} />")
    image = look.icon_url or look.logo_url or ("/icons/icon-512.png" if is_default(look) else "")
    if look.public_url and image:
        tags.append(f'<meta property="og:image" content="{escape(look.public_url.rstrip("/") + image)}" />')
    head = "\n    ".join(tags)
    return re.sub(r"\s*</head>", lambda _: f"\n    {head}\n  </head>", _HEAD_TAGS.sub("", html), count=1)
