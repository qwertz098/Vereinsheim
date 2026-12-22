"""Payment status of fees (step 3b, module "fees"): what each claim of a final fee run has been paid, returned or
written off, recorded by hand or read from bank statements; open items, reminders, return fees, carrying open amounts
into the next run, receipts for cash.

- `schema.py`, `models.py`: tables (made by migration 2; changes are new entries in `app/migrations.py`)
- `core.py`: settings, the state of a claim from its entries, booking, the daily "assume collected" of SEPA debits
- `claims.py`: further claims (return fees) and what fee runs do with them and with carried-over amounts
- `admin.py`: open items, a member's account, recording by hand, export, further claims
- `papers.py`: cash receipts, reminders (PDF, e-mail); `imports.py`: bank statements (camt.py, mt940.py)

Commands register on import (`main.load_commands`).
"""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..commands import Context


def demo_seed(ctx: "Context", lang: str) -> None:
    """The payments part of the demo club (`app.demo` calls it after the rest of the club)."""
    from .demo import seed

    seed(ctx, lang)
