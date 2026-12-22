"""Halls and inventory (Kristian, 2026-12-21: "Hallen & Inventar – Hallen-/Platzbelegung, Raumbuchung, Material- und
Schlüsselverwaltung mit Ausgabe/Rückgabe"; module "facilities", off by default):

- `schema.py`, `models.py`: tables (made by migration 2; changes are new entries in `app/migrations.py`)
- `rules.py`: pure rules (which parts a facility takes up, overlaps, days of a booking, opening hours)
- `core.py`: settings, closures, occupancy from trainings and bookings, conflicts
- `admin.py`: facilities, closures and school holidays, settings, trainings' facilities, occupancy, bookings,
  requests to decide, notices; `inventory.py`: items, lending, notes, reminders, files; `keys.py`: keys, issue and
  return with signatures, receipts, keys of members who leave, the archive's hooks
- `coach.py`: the part of the coach's link; `public.py`: calendar feeds and the website's occupancy (no names)

Commands register on import (`main.load_commands`). Nothing here is imported by `migrations.py` but `schema.py`.
"""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..commands import Context


def demo_seed(ctx: "Context", lang: str) -> None:
    """The halls of the demo club (`app.demo` calls it after the rest of the club)."""
    from .demo import seed

    seed(ctx, lang)
