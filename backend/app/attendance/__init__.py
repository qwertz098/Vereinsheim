"""Attendance lists (plan, "Anwesenheitslisten"; module "attendance"): training plans per group with breaks, sessions
with who was there (participants, coaches, helpers), the coach's link for the phone with address book, messages and
statistics, and the board's overview, export and statistics.

- `schema.py`, `models.py`: tables (made by migration 2; changes are new entries in `app/migrations.py`)
- `plan.py`: pure rules (days of a schedule, breaks, lengths, the days a coach may still enter)
- `core.py`: sessions and their lists, saving, what happens when members or groups are deleted
- `admin.py`: the administration's commands; `coach.py`: the coach's (`consent.py`: missing consents, asked
  in person); `stats.py`: counting; `settings.py`
- the link itself (make, renew, block, PIN) is the general coach link, `app/coachlinks.py`

Commands register on import (`main.load_commands`). Nothing here is imported by `migrations.py` but `schema.py`.
"""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..commands import Context


def demo_seed(ctx: "Context", lang: str) -> None:
    """The attendance part of the demo club (`app.demo` calls it after the rest of the club)."""
    from .demo import seed

    seed(ctx, lang)
