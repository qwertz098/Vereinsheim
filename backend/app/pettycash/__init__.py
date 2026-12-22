"""The petty cash (plan, "Handkasse"): an optional module ("pettycash") with simple cash books: income, expenses and
balance per cash box, receipts as photo or PDF, cash counts, transfers between boxes and to or from the bank account,
reports and exports for the board and the treasurer.

- `schema.py`, `models.py`: tables (made by migration 2; changes are new entries in `app/migrations.py`)
- `core.py`: the rules (who sees a box, balances, what is fixed, receipts, money)
- `boxes.py`: boxes with keepers, categories, settings; `entries.py`: entries, reversals, transfers, cash counts,
  receipts; `reports.py`: report, CSV/Excel, PDF cash book, receipts as ZIP
- `demo.py`: the demo club's two boxes

Commands register on import (`main.load_commands`). Nothing here is imported by `migrations.py` but `schema.py`.
"""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..commands import Context


def demo_seed(ctx: "Context", lang: str) -> None:
    """The petty cash's part of the demo club (`app.demo` calls it after the rest of the club)."""
    from .demo import seed

    seed(ctx, lang)
