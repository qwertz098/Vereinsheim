"""ORM classes of honours (tables in `schema.py`). Days as yyyy-mm-dd."""

from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from ..models import Base, utcnow


class HoType(Base):
    """A kind of honour; `years`: the anniversary it is for (suggested on the list)."""

    __tablename__ = "ho_type"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(unique=True)
    kind: Mapped[str] = mapped_column(default="pin")  # pin | honorary | other
    years: Mapped[int | None] = mapped_column(default=None)
    fee_exempt: Mapped[bool] = mapped_column(default=False)  # offer to exempt the member from fees (honorary members)
    active: Mapped[bool] = mapped_column(default=True)
    sort: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[str] = mapped_column(default=utcnow)


class HoHonour(Base):
    """A member honoured on `honoured_on`: for an anniversary of `years`, a birthday (`years`: the age) or another
    reason."""

    __tablename__ = "ho_honour"
    id: Mapped[int] = mapped_column(primary_key=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("member.id", ondelete="CASCADE"))
    type_id: Mapped[int] = mapped_column(ForeignKey("ho_type.id", ondelete="RESTRICT"))
    occasion: Mapped[str] = mapped_column(default="anniversary")  # anniversary | birthday | other
    years: Mapped[int | None] = mapped_column(default=None)
    honoured_on: Mapped[str]
    reason: Mapped[str] = mapped_column(default="")
    created_by: Mapped[str] = mapped_column(default="")
    created_at: Mapped[str] = mapped_column(default=utcnow)
