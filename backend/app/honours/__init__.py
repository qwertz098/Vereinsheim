"""Honours (Kristian, 2026-12-21: "Arbeitsstunden & Ehrungen", "Als module"; module "honours", off by default):
anniversaries of membership (all memberships together, breaks move the day on), round birthdays for the board, kinds of
honours (pins, honorary membership with the fee exemption), honours given with day and reason, certificates as PDF and
the year's list for the general assembly.

- `schema.py`, `models.py`: tables (made by migration 2; changes are new entries in `app/migrations.py`)
- `rules.py`: pure rules (anniversaries over breaks, 29 February, round birthdays)
- `admin.py`: the commands; `demo.py`

A member deleted for good takes their honours along (foreign keys); archived members leave the lists.
"""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..commands import Context


def demo_seed(ctx: "Context", lang: str) -> None:
    """The honours' part of the demo club (`app.demo` calls it after the rest of the club)."""
    from .demo import seed

    seed(ctx, lang)
