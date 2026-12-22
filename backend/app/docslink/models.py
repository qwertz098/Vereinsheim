"""ORM class of the link to Docs (table in `schema.py`)."""

from sqlalchemy.orm import Mapped, mapped_column

from ..models import Base, utcnow


class DocsCopy(Base):
    """A document's copy in Docs. `state`: waiting (not sent yet, or to be sent again), sent (Docs has it, not confirmed
    yet), stored (confirmed), refused (Docs did not take it, `reason` says why in the club's language)."""

    __tablename__ = "docs_copy"
    id: Mapped[int] = mapped_column(primary_key=True)
    file_id: Mapped[int] = mapped_column(unique=True)
    kind: Mapped[str]
    ref: Mapped[str] = mapped_column(unique=True)
    document_id: Mapped[str] = mapped_column(default="")
    state: Mapped[str] = mapped_column(default="waiting")
    attempts: Mapped[int] = mapped_column(default=0)
    next_try_at: Mapped[str] = mapped_column(default="")
    reason: Mapped[str] = mapped_column(default="")
    title: Mapped[str] = mapped_column(default="")  # as Docs has it: a changed one follows with the daily comparison
    created_at: Mapped[str] = mapped_column(default=utcnow)
