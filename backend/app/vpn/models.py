from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from ..models import Base, utcnow


class VpnDevice(Base):
    __tablename__ = "vpn_device"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("admin_user.id", ondelete="CASCADE"), default=None)
    name: Mapped[str]
    public_key: Mapped[str] = mapped_column(unique=True)
    number: Mapped[int] = mapped_column(unique=True)
    blocked: Mapped[bool] = mapped_column(default=False)
    # kept when it is blocked: the container forgets who is no longer let in
    last_seen_at: Mapped[str | None] = mapped_column(default=None)
    created_at: Mapped[str] = mapped_column(default=utcnow)
