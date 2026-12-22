"""The qualifications part of the demo club: the usual kinds, coaching licences of the coaches (one expiring soon),
first aid courses, a police certificate that is due again, one that is fine and a helper without one."""

from datetime import timedelta

from sqlalchemy import select

from ..commands import Context, run
from ..dates import today
from ..models import Member
from . import core, rules
from .models import QualType


def seed(ctx: Context, lang: str) -> None:
    s = ctx.session
    t = today()
    run(ctx, "club_modules_update", {"qualifications": True})
    run(ctx, "qualification_settings_update", {"language": lang if lang in ("en", "de") else "en"})
    run(ctx, "qualification_types_defaults", {})
    first = {k: v for k, v in reversed(s.execute(select(QualType.kind, QualType.id).order_by(QualType.sort)).all())}
    licence, first_aid, juleica = first["licence"], first["first_aid"], first["youth_leader"]  # the C licence first
    led = core.leads(s, t)
    leaders = [m for m in s.scalars(select(Member).where(Member.id.in_(list(led))).order_by(Member.id))]
    if len(leaders) < 3:
        return
    a, b, c = leaders[:3]
    board = "Demo-Vorstand" if lang == "de" else "Demo board"

    def record(member: Member, type_id: int, obtained_days: int, **kw: object) -> None:
        run(ctx, "qualification_record_save", {"member_id": member.id, "type_id": type_id,
                                               "obtained_on": (t - timedelta(days=obtained_days)).isoformat(), **kw})

    # a licence valid for years, one expiring within the days ahead, first aid and a youth leader card
    record(a, licence, 400, number="C-2025-0815", issuer="Landessportbund", hours=8)
    record(b, licence, 4 * 365 - 25, number="C-2023-4711", issuer="Landessportbund", hours=15)
    record(a, first_aid, 300, issuer="DRK")
    record(c, juleica, 200, number="J-1234")
    record(b, first_aid, 2 * 365 + 10, issuer="Johanniter")  # expired ten days ago
    # police certificates: a's is fine, b's is due again within the days ahead, c has none (missing)
    issued = t - timedelta(days=420)
    run(ctx, "qualification_certificate_save", {"member_id": a.id, "issued_on": issued.isoformat(),
                                                "seen_on": (issued + timedelta(days=14)).isoformat(),
                                                "seen_by": board})
    old = rules.add_years(t, -5) + timedelta(days=30)
    run(ctx, "qualification_certificate_save", {"member_id": b.id, "issued_on": old.isoformat(),
                                                "seen_on": (old + timedelta(days=20)).isoformat(), "seen_by": board})
