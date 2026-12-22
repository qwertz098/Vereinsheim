"""Competitions (plan, "Wettkampfteilnahmen und Auswertungen"; module "competitions", off by default): competitions
with their entries and results, teams, personal bests, club records, evaluations per season, department and group,
files for Excel, the coaches' part of their link and results on the website (by consent).

- `schema.py`, `models.py`: tables (made by migration 2; changes are new entries in `app/migrations.py`)
- `rules.py`: pure rules (age classes, typed results, order, medals, personal bests, seasons)
- `core.py`: competitions, entries and teams (shared by the administration and the coach's link), forget hook
- `admin.py`: the administration's commands; `coach.py`: the coach's; `evaluations.py`: history, season, records,
  files; `public.py`: results on the website; `settings.py`; `demo.py`

Commands register on import (`main.load_commands`). Nothing here is imported by `migrations.py` but `schema.py`.
"""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..commands import Context


def demo_seed(ctx: "Context", lang: str) -> None:
    """The competitions part of the demo club (`app.demo` calls it after the rest of the club)."""
    from .demo import seed

    seed(ctx, lang)
