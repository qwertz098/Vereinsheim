"""The club's website (plan, "Vereins-Homepage"): an optional module ("homepage") with a fixed structure: the club's
introduction, one page per department, a year calendar, a blog with photos, and free pages (contact, imprint,
privacy).

- `schema.py`, `models.py`: tables (made by migration 2; changes are new entries in `app/migrations.py`)
- `markdown.py`: Markdown to safe HTML (no raw HTML, own photos only)
- `images.py`, `consent.py`: photos, their tags and the consent check before anything is public
- `content.py`: pages, events and posts, shared by the editors (`admin.py`) and coaches (`coach.py`)
- `public.py`, `ics.py`, `seo.py`: what strangers see: published content, the calendar feed, page heads
- `design.py`: layout, fonts, start picture and the club's own CSS

Commands register on import (`main.load_commands`). Nothing here is imported by `migrations.py` but `schema.py`.
"""


from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..commands import Context


def demo_seed(ctx: "Context", lang: str) -> None:
    """The website's part of the demo club (`app.demo` calls it after the rest of the club)."""
    from .demo import seed

    seed(ctx, lang)
