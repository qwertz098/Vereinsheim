"""Qualifications (Kristian, 2026-12-21, "Qualifikationen & Führungszeugnis", module "qualifications", off by
default): coaching licences, youth leader cards, first aid and the like with their valid-until days, renewals and
scans; the extended police certificate (§ 72a SGB VIII, § 30a BZRG) as the law allows it to be noted, with what each
coach and helper of a group with minors needs; reminders by e-mail, a dashboard with traffic lights, a check when
somebody becomes coach or helper, the coach's own view on their link and the licences beside the coach payments.

- `schema.py`, `models.py`: tables (made by migration 2; changes are new entries in `app/migrations.py`)
- `rules.py`: pure rules (validity, renewals, traffic lights, certificate interval and age, who needs what)
- `core.py`: settings, leads and minors, proofs, the lead check hook, reminders, retention, forgetting
- `admin.py`: kinds, records, scans, dashboard, person, lead check, settings; `certificates.py`: certificate notes,
  requirements, invitation letter (right "qualifications.certificates"); `coach.py`: the coach's link; `demo.py`

Commands register on import (`main.load_commands`). Nothing here is imported by `migrations.py` but `schema.py`.
"""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..commands import Context


def demo_seed(ctx: "Context", lang: str) -> None:
    """The qualifications part of the demo club (`app.demo` calls it after the rest of the club)."""
    from .demo import seed

    seed(ctx, lang)
