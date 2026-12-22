"""Training plan (Kristian, 2026-12-20: "modul: trainongsplan vorbereiten inkl. Feedback und statistik"; module
"training", off by default): an exercise library, plans of the attendance lists' sessions in phases with exercises
and minutes, templates (also for one weekly slot), copying the week before, a light season plan of macro and meso
cycles, the coach's feedback after a session, the participants' anonymous feedback through a short link, and
statistics.

- `schema.py`, `models.py`: tables (made by migration 2; changes are new entries in `app/migrations.py`)
- `rules.py`: pure rules (minutes planned and done, the week before, cycles, statistics, correlation)
- `core.py`: exercises, items, sessions and plans, feedback, links, forget hook (shared by administration and coach)
- `admin.py`: the administration's commands; `coach.py`: the coach link's; `public.py`: the participants' page;
  `stats.py`: statistics; `settings.py`; `demo.py`

Commands register on import (`main.load_commands`). Nothing here is imported by `migrations.py` but `schema.py`.
"""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..commands import Context


def demo_seed(ctx: "Context", lang: str) -> None:
    """The training part of the demo club (`app.demo` calls it after the rest of the club)."""
    from .demo import seed

    seed(ctx, lang)
