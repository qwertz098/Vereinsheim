"""ORM class of the privacy notice generator (table in `schema.py`)."""

from sqlalchemy.orm import Mapped, mapped_column

from ..models import Base, utcnow


class PrivacyVersion(Base):
    """A saved version of the privacy notice: `text` is JSON {lang: Markdown}; `answers` and `facts` (JSON) are what
    it was generated from; `actor` saved and `published_by` published it (logins); `published_as` is the version the
    terms page gave it when it was published."""

    __tablename__ = "privacy_version"
    id: Mapped[int] = mapped_column(primary_key=True)
    version: Mapped[int] = mapped_column(unique=True)
    text: Mapped[str]
    answers: Mapped[str] = mapped_column(default="{}")
    facts: Mapped[str] = mapped_column(default="{}")
    edited: Mapped[bool] = mapped_column(default=False)
    note: Mapped[str] = mapped_column(default="")
    actor: Mapped[str] = mapped_column(default="")
    created_at: Mapped[str] = mapped_column(default=utcnow)
    published_at: Mapped[str | None] = mapped_column(default=None)
    published_by: Mapped[str] = mapped_column(default="")
    published_as: Mapped[int | None] = mapped_column(default=None)
