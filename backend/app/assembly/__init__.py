"""Assemblies and bodies (Kristian, 2026-12-21: "Mitgliederversammlung & Gremien", module "assembly", off by default):
bodies with the rules of the statutes and their offices with holders and terms; meetings with agenda, attachments,
motions and invitations in time (outbox, letters, website); on the day the check-in list, quorum, votes and
elections; minutes with the results inserted, signed by chair and minute taker and stored as PDF.

- `schema.py`, `models.py`: tables (made by migration 2; changes are new entries in `app/migrations.py`)
- `rules.py`: pure rules (invitation deadline with holidays, voting rights on the meeting's day, quorum, majorities,
  elections, terms)
- `core.py`: the module check, who is entitled, votes present, the website's calendar, hooks of the archive
- `bodies.py`: bodies, offices, terms; `meetings.py`: meetings, agenda, attachments, motions, invitations;
  `conduct.py`: check-in, votes, elections, applying them to the offices; `minutes.py`: minutes, signatures, PDF,
  sending, website; `papers.py`: texts and PDFs; `settings.py`; `demo.py`

Commands register on import (`main.load_commands`). Nothing here is imported by `migrations.py` but `schema.py`.
"""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..commands import Context


def demo_seed(ctx: "Context", lang: str) -> None:
    """The assemblies part of the demo club (`app.demo` calls it after the rest of the club)."""
    from .demo import seed

    seed(ctx, lang)
