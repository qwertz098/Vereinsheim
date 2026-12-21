"""Where a published privacy notice goes: the privacy document of the club's terms pages (branch "individual touch",
`app/terms.py`: setting "terms", `StoredTerms.privacy`, shown at /terms/privacy and in the footers of the portal, the
coach page and the website). Publishing here is exactly what `terms_publish` does for the privacy notice in text
mode: a new version with its day.

Until that branch is merged this module mirrors its stored models field for field (`StoredDoc`, `StoredTerms`); after
the merge it imports them from `app.terms` instead and nothing else changes.
"""

from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import settings as club_settings
from ..models import utcnow

KEY = "terms"
MAX_TEXT = 20000  # terms.MAX_TEXT: the terms page refuses longer texts when the board edits them there


class StoredDoc(BaseModel):  # mirrors app.terms.StoredDoc
    mode: Literal["none", "text", "link"] = "none"
    url: str = ""
    text: dict[str, str] = Field(default_factory=dict)
    version: int = 0
    updated_at: str = ""


class StoredTerms(BaseModel):  # mirrors app.terms.StoredTerms
    privacy: StoredDoc = Field(default_factory=StoredDoc)
    imprint: StoredDoc = Field(default_factory=StoredDoc)


def published(s: Session) -> StoredDoc:
    return club_settings.load(s, KEY, StoredTerms).privacy


def publish(s: Session, texts: dict[str, str]) -> StoredDoc:
    """Publish `texts` ({lang: Markdown}) as the next version of the privacy notice; returns it."""
    stored = club_settings.load(s, KEY, StoredTerms)
    doc = StoredDoc(mode="text", text={lang: t.replace("\r\n", "\n").strip() for lang, t in texts.items()},
                    version=stored.privacy.version + 1, updated_at=utcnow())
    stored.privacy = doc
    club_settings.store(s, KEY, stored)
    return doc
