"""ORM classes of the members' area (tables in `schema.py`)."""

from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from ..models import Base, utcnow


class MaAccount(Base):
    """Who may sign in to the members' area: a member (`member_id`), or a guardian known by name, address
    and children (schema.py)."""

    __tablename__ = "ma_account"
    id: Mapped[int] = mapped_column(primary_key=True)
    member_id: Mapped[int | None] = mapped_column(ForeignKey("member.id", ondelete="CASCADE"), unique=True,
                                                  default=None)
    name: Mapped[str]  # rules.plain_name
    email: Mapped[str] = mapped_column(default="")  # rules.mailbox
    children: Mapped[str] = mapped_column(default="[]")  # ids of the children when last seen
    contacts: Mapped[str] = mapped_column(default="[]")  # ids of the guardian contacts that were this person
    login: Mapped[str | None] = mapped_column(default=None)  # chosen with the password
    login_key: Mapped[str | None] = mapped_column(unique=True, default=None)  # rules.login_key
    password_hash: Mapped[str] = mapped_column(default="")
    disabled: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[str] = mapped_column(default=utcnow)
    invited_at: Mapped[str | None] = mapped_column(default=None)
    last_used_at: Mapped[str | None] = mapped_column(default=None)
    idle_since: Mapped[str | None] = mapped_column(default=None)


class MaSession(Base):
    """A browser signed in to the members' area; `link_id`: through this personal link, and only while it works."""

    __tablename__ = "ma_session"
    id: Mapped[int] = mapped_column(primary_key=True)
    token_hash: Mapped[str] = mapped_column(unique=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("ma_account.id", ondelete="CASCADE"))
    via: Mapped[str]  # link | password | mail
    link_id: Mapped[int | None] = mapped_column(ForeignKey("personal_link.id", ondelete="CASCADE"), default=None)
    created_at: Mapped[str] = mapped_column(default=utcnow)
    expires_at: Mapped[str]
