"""Writes the mark frontend/public/favicon.svg (from backend/app/brand.py, mark_svg) and renders the PNG icons in
frontend/public/icons from it.

Run after changing the mark: python3 scripts/make_icons.py (needs Playwright with a Chromium or Chrome; a tool on the
developer's machine only, nothing of it ships). The PNGs are committed, so the build needs no renderer.
"""

import base64
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = ROOT / "frontend" / "public"
sys.path.insert(0, str(ROOT / "backend"))

from app.brand import DEFAULT_ACCENT, DEFAULT_PRIMARY, mark_svg  # noqa: E402

BLUE = DEFAULT_PRIMARY

# name, size, maskable: full square with the mark in the inner 80 % (Android crops masks to circles and squircles);
# iOS rounds corners itself, so its icon is a full square too.
ICONS = [
    ("favicon-32.png", 32, False),
    ("apple-touch-icon.png", 180, True),
    ("icon-192.png", 192, False),
    ("icon-512.png", 512, False),
    ("icon-maskable-512.png", 512, True),
]


def page(svg: str, size: int, maskable: bool) -> str:
    src = "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()
    inner = round(size * 0.8) if maskable else size
    return (f"<html><body style='margin:0;width:{size}px;height:{size}px;display:grid;place-items:center;"
            f"background:{BLUE if maskable else 'transparent'}'><img src='{src}' width='{inner}' height='{inner}'>"
            "</body></html>")


def main() -> None:
    svg = mark_svg(DEFAULT_PRIMARY, DEFAULT_ACCENT)
    (PUBLIC / "favicon.svg").write_text(svg + "\n")
    out = PUBLIC / "icons"
    out.mkdir(exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("CHROME") or None, args=["--no-sandbox"])
        for name, size, maskable in ICONS:
            tab = browser.new_page(viewport={"width": size, "height": size})
            tab.set_content(page(svg, size, maskable))
            tab.screenshot(path=str(out / name), omit_background=not maskable)
            tab.close()
        browser.close()


if __name__ == "__main__":
    main()
