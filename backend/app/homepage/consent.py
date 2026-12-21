"""May a photo be on the website? Only if nobody is on it, or every person tagged on it agreed to photos on the
website (the consent topic chosen in the module's settings, `topics.py`). The newest valid answer counts, as
everywhere (`app.consents`); a withdrawn consent takes the photo off the website at the next request (answers are
cached only until something changes, `cache.py`).

A photo is shown publicly only where published content uses it (`paths.used_photo_ids`); this module only says
whether the people on it agreed.

Tagging a group tags today's members of it: a photo of the U12 shows the children of that day, not whoever joins
later, and not who left before.
"""

from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import consents
from ..models import Member
from . import topics
from .models import HpPhoto, HpPhotoTag

State = consents.State


topic_consent = consents.topic_consent


def website_consent(s: Session, member_ids: set[int]) -> dict[int, State]:
    return topic_consent(s, member_ids, topics.photos_topic(s))


def contact_consent(s: Session, member_ids: set[int]) -> dict[int, State]:
    return topic_consent(s, member_ids, topics.contact_topic(s))


@dataclass
class Blocker:
    member_id: int | None  # None: a person whose member record was deleted
    name: str
    state: State


@dataclass
class Verdict:
    public: bool  # the people on it allow it
    untagged: bool = False  # neither tagged nor marked "nobody on it"
    blockers: list[Blocker] = field(default_factory=list)


def verdicts(s: Session, photos: list[HpPhoto]) -> dict[int, Verdict]:
    """Whether the people on each photo allow it, and if not, why (for the editor). Three queries in all."""
    if not photos:
        return {}
    tags: dict[int, list[HpPhotoTag]] = {}
    for tag in s.scalars(select(HpPhotoTag).where(HpPhotoTag.photo_id.in_([p.id for p in photos]))):
        tags.setdefault(tag.photo_id, []).append(tag)
    ids = {t.member_id for ts in tags.values() for t in ts if t.member_id is not None}
    states = website_consent(s, ids)
    names = {m.id: f"{m.first_name} {m.last_name}"
             for m in s.scalars(select(Member).where(Member.id.in_(ids)))} if ids else {}
    out: dict[int, Verdict] = {}
    for photo in photos:
        mine = tags.get(photo.id, [])
        if not mine:
            out[photo.id] = Verdict(public=photo.no_people, untagged=not photo.no_people)
            continue
        blockers = [Blocker(t.member_id, names.get(t.member_id, "") if t.member_id else "",
                            states.get(t.member_id, "missing") if t.member_id else "missing") for t in mine]
        blockers = [b for b in blockers if b.state != "yes"]
        out[photo.id] = Verdict(public=not blockers, blockers=blockers)
    return out


def allowed_ids(s: Session, photo_ids: set[int]) -> set[int]:
    """Of these photos, the ones the people on them allow on the website."""
    if not photo_ids:
        return set()
    photos = list(s.scalars(select(HpPhoto).where(HpPhoto.id.in_(photo_ids))))
    return {pid for pid, v in verdicts(s, photos).items() if v.public}
