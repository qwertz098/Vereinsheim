"""Donations (Kristian, 2026-12-21: "Spendenquittungen"): an optional module ("donations", off by default) with
donors (members or external), donations of money, in kind and expense waivers (Aufwandsspenden), and receipts
(Zuwendungsbestätigungen) after the official German samples: single, collective per year, numbered, stored,
duplicates and cancellations; donations booked from a bank statement's row.

- `schema.py`, `models.py`: tables (made by migration 2; changes are new entries in `app/migrations.py`)
- `core.py`: settings with the club's tax status, how long a notice allows receipts, donors, numbering, retention
- `words.py`: amounts in German words; `forms.py`: the receipts as PDF (texts in `messages.FORM`)
- `admin.py`: settings, donors, donations; `receipts.py`: receipts; `bank.py`: donations from bank rows
- `demo.py`: the demo club's donations

Commands register on import (`main.load_commands`). Nothing here is imported by `migrations.py` but `schema.py`.
"""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..commands import Context


def demo_seed(ctx: "Context", lang: str) -> None:
    """The donations' part of the demo club (`app.demo` calls it after the rest of the club)."""
    from .demo import seed

    seed(ctx, lang)
