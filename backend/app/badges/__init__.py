"""The German Sports Badge (Deutsches Sportabzeichen; Kristian, 2026-12-22, "Mein Training und Sportabzeichen",
module "badges", off by default): what members achieved in the four areas, what is still missing this year, how long
the proof of swimming counts, and the badges given. Coaches enter results through their link, members see their own.

- `schema.py`, `models.py`: tables (made by migration 2; changes are new entries in `app/migrations.py`)
- `rules.py`: pure rules (points, levels, age in the year, how long the swimming counts)
- `core.py`: how somebody stands, entering; `admin.py`: administration; `coach.py`: the coach's link; `member.py`: the
  members' area; `demo.py`

The performance tables are not shipped (they belong to the DOSB): the club reads the points there and enters them.
Commands register on import (`main.load_commands`). Nothing here is imported by `migrations.py` but `schema.py`.
"""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..commands import Context


def demo_seed(ctx: "Context", lang: str) -> None:
    """The Sports Badge part of the demo club (`app.demo` calls it after the rest of the club)."""
    from .demo import seed

    seed(ctx, lang)
