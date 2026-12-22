"""Coach payments (plan, "Übungsleiter-Abrechnung"; module "coachpay", off by default): paying coaches and helpers
from the attendance lists, by bank transfer, with the yearly tax allowances in view.

- `schema.py`, `models.py`: tables (made by migration 2; changes are new entries in `app/migrations.py`)
- `core.py`: rules (settings, periods, rates and their inheritance, the draft of a period, allowances; currency
  change, final deletion, anonymising after the retention)
- `rates.py`: settings, rates, allowances, people and their declarations; `runs.py`: runs, corrections,
  confirmations of sessions coaches added, finalizing and cancelling, transfer file, list, statements, sending;
  `coach.py`: the coach's own payments on the coach link (read only)
- `demo.py`: the demo club's rates and runs
- the SEPA credit transfer file itself: `app/sepa_transfer.py`

Commands register on import (`main.load_commands`). Nothing here is imported by `migrations.py` but `schema.py`.
"""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..commands import Context


def demo_seed(ctx: "Context", lang: str) -> None:
    """The coach payments' part of the demo club (`app.demo` calls it after the attendance lists)."""
    from .demo import seed

    seed(ctx, lang)
