"""The members' area (Kristian, 2026-12-22: "Mitgliederportal über token und oder Login ermöglichen"; module
"memberarea", off by default): members, and parents for their children, read what the club keeps about them on /my.
The club chooses the ways in: a personal link, a password, or both; whoever has an e-mail address in the member list
can ask for a sign-in link there.

- `schema.py`, `models.py`: tables (made by migration 2; changes are new entries in `app/migrations.py`)
- `rules.py`: pure rules (who may sign in, whose data a person sees)
- `access.py`: settings, accounts, sessions, `viewer` (who asks and for whom), `part` (pages of other modules)
- `signin.py`: the routes that set the cookie; `mails.py`: invitations and sign-in links by e-mail
- `pages.py`: the members' own commands (access "member", /public/my/…); `admin.py`: the administration's; `demo.py`

A module adds a page of its own with `access.part` and commands with access="member" (docs: CLAUDE.md, "Members'
area"). Commands register on import (`main.load_commands`). Nothing here is imported by `migrations.py` but
`schema.py`.
"""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..commands import Context


def demo_seed(ctx: "Context", lang: str) -> None:
    """The members' area of the demo club (`app.demo` calls it after the rest of the club)."""
    from .demo import seed

    seed(ctx, lang)
