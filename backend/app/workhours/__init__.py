"""Work hours (Kristian, 2026-12-21: "Arbeitsstunden & Ehrungen", "Als module"; module "workhours", off by default):
hours members owe per year (rules by age, fee category and family, exemptions), tasks and festivals with shift lists
that members sign up for through a personal helper link (waiting list when full), hours booked by the board or
confirmed by a task's lead (helper or coach link), and the year's close: missing hours times the rate become further
claims that the payers' next fee run charges (`payments/claims.py`).

- `schema.py`, `models.py`: tables (made by migration 2; changes are new entries in `app/migrations.py`)
- `rules.py`: pure rules (what a member owes, accounts of members and families, the amount)
- `core.py`: settings, the year's people and accounts, closed years, shifts and waiting lists, archive hooks
- `admin.py`: the administration's commands; `years.py`: balances, closing, statements, files; `link.py`: the
  helper link and the coach link's part; `demo.py`

Commands register on import (`main.load_commands`). Nothing here is imported by `migrations.py` but `schema.py`.
"""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..commands import Context


def demo_seed(ctx: "Context", lang: str) -> None:
    """The work hours' part of the demo club (`app.demo` calls it after the rest of the club)."""
    from .demo import seed

    seed(ctx, lang)
