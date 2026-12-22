"""ORM classes of the Sports Badge (tables in `schema.py`). Days as yyyy-mm-dd."""

from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..models import Base, utcnow


class BdgResult(Base):
    __tablename__ = "bdg_result"
    id: Mapped[int] = mapped_column(primary_key=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("member.id", ondelete="CASCADE"))
    day: Mapped[str]
    area: Mapped[str]  # rules.AREAS
    discipline: Mapped[str]
    result: Mapped[str] = mapped_column(default="")  # as written down: "4:12 min", "3,85 m"
    points: Mapped[int]  # 0 not enough yet, 1 bronze, 2 silver, 3 gold
    created_by: Mapped[str] = mapped_column(default="")
    created_at: Mapped[str] = mapped_column(default=utcnow)


class BdgSwim(Base):
    __tablename__ = "bdg_swim"
    __table_args__ = (UniqueConstraint("member_id", "day"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("member.id", ondelete="CASCADE"))
    day: Mapped[str]
    how: Mapped[str] = mapped_column(default="")
    created_by: Mapped[str] = mapped_column(default="")
    created_at: Mapped[str] = mapped_column(default=utcnow)


class BdgAward(Base):
    __tablename__ = "bdg_award"
    __table_args__ = (UniqueConstraint("member_id", "year"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("member.id", ondelete="CASCADE"))
    year: Mapped[int]
    level: Mapped[str]
    created_by: Mapped[str] = mapped_column(default="")
    created_at: Mapped[str] = mapped_column(default=utcnow)
