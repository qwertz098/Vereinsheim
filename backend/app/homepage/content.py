"""Pages, dates and posts of the website: inputs, outputs and the rules shared by the editors (admin.py) and the
coaches' links (coach.py). Status: draft → review (a coach sent it) → published; editors may publish at once, send a
contribution back with a note, or take it off the site again. A status change names the version it was decided on
(`updated_at`), so nobody publishes what someone changed meanwhile."""

import re
from collections.abc import Callable, Collection, Sequence
from datetime import UTC, date, datetime
from typing import Annotated, Literal

from anyascii import anyascii
from pydantic import Field, StringConstraints, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import filestore
from ..commands import CommandError
from ..dates import today
from ..members import group_current, member_current
from ..models import Department, Member, MemberGroup, SportGroup, StoredFile, utcnow
from ..schemas import In, Out
from . import consent, images, paths
from .models import HpEvent, HpEventFile, HpEventPhoto, HpPage, HpPhoto, HpPhotoTag, HpPost, HpPostPage

Status = Literal["draft", "review", "published"]
Kind = Literal["page", "event", "post"]
Slug = Annotated[str, StringConstraints(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=80)]
Title = Annotated[str, StringConstraints(min_length=1, max_length=200)]
Summary = Annotated[str, StringConstraints(max_length=400)]
Body = Annotated[str, StringConstraints(max_length=100_000)]
Time = Annotated[str, StringConstraints(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]
Caption = Annotated[str, StringConstraints(max_length=300)]
MAX_ATTACHMENT = 5 * 1024 * 1024
MAX_ATTACHMENTS = 10  # per date
MAX_PHOTOS_PER_POST = 40  # and per date


class DepartmentRef(Out):
    id: int
    name: str


def fold(text: str) -> str:
    """Lower case without accents, for comparing names typed in a search."""
    return anyascii(text).lower()


def slugify(text: str) -> str:
    plain = anyascii(text.translate(str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe",
                                                   "Ü": "Ue", "ß": "ss"}))).lower()
    return re.sub(r"[^a-z0-9]+", "-", plain).strip("-")[:60].strip("-") or "page"


def _globally_free(s: Session, model: type[HpPost] | type[HpEvent], slug: str, own_id: int | None) -> bool:
    return s.scalar(select(model.id).where(func.lower(model.slug) == slug.lower(), model.id != (own_id or 0))) is None


def check_slug_free(s: Session, model: type[HpPost] | type[HpEvent], slug: str, own_id: int | None) -> None:
    other = s.scalar(select(model.id).where(func.lower(model.slug) == slug.lower(), model.id != (own_id or 0)))
    if other is not None:
        raise CommandError("hp_slug_taken", 409, slug)


def check_department(s: Session, department_id: int | None) -> None:
    if department_id is not None and s.get(Department, department_id) is None:
        raise CommandError("hp_unknown_department", 400, department_id)


def department_names(s: Session) -> dict[int, str]:
    return {i: n for i, n in s.execute(select(Department.id, Department.name)).all()}


def member_names(s: Session, ids: set[int]) -> dict[int, str]:
    ids = {i for i in ids if i}
    if not ids:
        return {}
    return {m.id: f"{m.first_name} {m.last_name}" for m in s.scalars(select(Member).where(Member.id.in_(ids)))}


def stamp() -> str:
    """The time of a change, to the microsecond: it is the version a status decision names."""
    return datetime.now(UTC).isoformat()


def check_version(row: HpPage | HpEvent | HpPost, updated_at: str | None) -> None:
    if updated_at is not None and row.updated_at != updated_at:
        raise CommandError("hp_changed", 409)


def set_status(s: Session, row: HpPage | HpEvent | HpPost, status: Status, note: str = "") -> None:
    """Change the status; a published object takes over its address from an old redirect there."""
    if status == "published":
        idx = paths.Index(s)
        paths.claim(s, idx.path(row) if isinstance(row, HpPage) else idx.post_path(row)
                    if isinstance(row, HpPost) else idx.event_path(row))
    if status == "published" and row.status != "published":
        row.published_at = utcnow()
    row.status = status
    if isinstance(row, HpEvent | HpPost):
        row.review_note = note if status == "draft" else ""
    if isinstance(row, HpEvent):
        row.sequence = (row.sequence or 0) + 1
    row.updated_at = stamp()


def author_name(author: str, member_id: int | None, names: dict[int, str]) -> str:
    if member_id is not None and member_id in names:
        return names[member_id]
    return author.split(":", 1)[1] if author.startswith("admin:") else author


def touch_post(s: Session, post_id: int | None) -> None:
    """A change of a post's photos or tags is a change of the post (status decisions name its version)."""
    post = s.get(HpPost, post_id) if post_id else None
    if post is not None:
        post.updated_at = stamp()


def touch_event(s: Session, event: HpEvent) -> None:
    """A change of a date's attachments is a change of the date, also for calendars that subscribed to it."""
    event.sequence = (event.sequence or 0) + 1
    event.updated_at = stamp()


def photo_events(s: Session, photo_ids: Collection[int]) -> dict[int, int]:
    """The date each of these photos belongs to (photo id -> date id), for those that belong to one."""
    return {r.photo_id: r.event_id
            for r in s.scalars(select(HpEventPhoto).where(HpEventPhoto.photo_id.in_(photo_ids)))}


def touch_owner(s: Session, photo: HpPhoto) -> None:
    """A change of a photo or its tags is a change of the post or date it belongs to."""
    touch_post(s, photo.post_id)
    link = s.get(HpEventPhoto, photo.id)
    event = s.get(HpEvent, link.event_id) if link else None
    if event is not None:
        event.updated_at = stamp()


# --- photos ----------------------------------------------------------------------------------------------------------

class TagOut(Out):
    id: int
    member_id: int | None
    name: str
    group_id: int | None
    source: str
    confirmed: bool


class BlockerOut(Out):
    member_id: int | None
    name: str
    state: str  # missing | no


class PhotoOut(Out):
    id: int
    post_id: int | None
    event_id: int | None  # the date it belongs to
    width: int
    height: int
    caption: str
    alt: str
    no_people: bool
    sort: int
    thumb_url: str  # for the administration ("" on a coach's link: the page asks with its token)
    large_url: str
    allowed: bool  # everybody on it agreed (or nobody is on it)
    used: bool  # published content shows it
    public: bool  # both: it is on the website now
    members: bool  # allowed, and shown with a date only for members (in the members' area)
    untagged: bool  # nobody tagged and not marked "nobody on it": not allowed
    blockers: list[BlockerOut]  # tagged people without consent to photos on the website
    tags: list[TagOut]
    uploaded_by: str
    created_at: str


def admin_photo_url(photo_id: int, size: str) -> str:
    return f"/api/v1/homepage/photos/{photo_id}/file?size={size}"


def photo_outs(s: Session, photos: Sequence[HpPhoto], urls: Callable[[int, str], str] | None) -> list[PhotoOut]:
    verdicts = consent.verdicts(s, list(photos))
    used, inside = paths.used_photo_ids(s), paths.member_photo_ids(s)
    events = photo_events(s, [p.id for p in photos])
    tags: dict[int, list[HpPhotoTag]] = {}
    if photos:
        for t in s.scalars(select(HpPhotoTag).where(HpPhotoTag.photo_id.in_([p.id for p in photos]))
                           .order_by(HpPhotoTag.id)):
            tags.setdefault(t.photo_id, []).append(t)
    names = member_names(s, {t.member_id for ts in tags.values() for t in ts if t.member_id})
    out = []
    for p in photos:
        v = verdicts[p.id]
        out.append(PhotoOut(
            id=p.id, post_id=p.post_id, event_id=events.get(p.id), width=p.width, height=p.height,
            caption=p.caption, alt=p.alt, no_people=p.no_people, sort=p.sort,
            thumb_url=urls(p.id, "thumb") if urls else "",
            large_url=urls(p.id, "large") if urls else "", allowed=v.public, used=p.id in used,
            public=v.public and p.id in used, members=v.public and p.id in inside - used, untagged=v.untagged,
            blockers=[BlockerOut(member_id=b.member_id, name=b.name, state=b.state) for b in v.blockers],
            tags=[TagOut(id=t.id, member_id=t.member_id, name=names.get(t.member_id, "") if t.member_id else "",
                         group_id=t.group_id, source=t.source, confirmed=t.confirmed) for t in tags.get(p.id, [])],
            uploaded_by=p.uploaded_by, created_at=p.created_at))
    return out


class PhotoUpload(In):
    large: Annotated[str, StringConstraints(max_length=images.MAX_UPLOAD * 4 // 3 + 100)]
    """The picture as a data URL (JPEG, PNG, WebP or GIF, at most 6 MB). The server makes it anew: at most 2600
    pixels, without metadata, and the thumbnail from it."""
    post_id: int | None = None
    event_id: int | None = None  # or: the date it belongs to (shown where the date's text has it)
    caption: Caption = ""
    alt: Caption = ""
    no_people: bool = False
    member_ids: list[int] = Field(default_factory=list, max_length=500)
    group_ids: list[int] = Field(default_factory=list, max_length=50)


def add_photo(s: Session, p: PhotoUpload, uploaded_by: str, uploader_member_id: int | None) -> HpPhoto:
    if p.post_id is not None:
        count = s.scalar(select(func.count()).select_from(HpPhoto).where(HpPhoto.post_id == p.post_id)) or 0
        if count >= MAX_PHOTOS_PER_POST:
            raise CommandError("hp_quota_photos", 409, MAX_PHOTOS_PER_POST)
    if p.event_id is not None:
        count = s.scalar(select(func.count()).select_from(HpEventPhoto).where(
            HpEventPhoto.event_id == p.event_id)) or 0
        if count >= MAX_PHOTOS_PER_POST:
            raise CommandError("hp_quota_event_photos", 409, MAX_PHOTOS_PER_POST)
    large, thumb = images.web_photo(images.raw_from_data_url(p.large))
    store = filestore.store()
    # what is served is decided by consent and use (paths.shown_ids)
    f_large = store.save(s, "photo.jpg", large.media_type, large.data, "hp_photo")
    f_thumb = store.save(s, "thumb.jpg", thumb.media_type, thumb.data, "hp_photo")
    sort = (s.scalar(select(func.max(HpPhoto.sort)).where(HpPhoto.post_id == p.post_id)) or 0) + 1 \
        if p.post_id else 0
    photo = HpPhoto(post_id=p.post_id, file_id=f_large.id, thumb_file_id=f_thumb.id, width=large.width,
                    height=large.height, caption=p.caption, alt=p.alt, no_people=p.no_people, sort=sort,
                    uploaded_by=uploaded_by, uploader_member_id=uploader_member_id)
    s.add(photo)
    s.flush()
    for f in (f_large, f_thumb):
        f.owner = f"hp_photo:{photo.id}"
    if p.event_id is not None:
        s.add(HpEventPhoto(photo_id=photo.id, event_id=p.event_id))
        s.flush()
    set_tags(s, photo, p.member_ids, p.group_ids)
    touch_owner(s, photo)
    return photo


def group_members(s: Session, group_id: int) -> list[int]:
    """The group's members on the tagging day (participants, coaches, helpers): rows current today, not who left the
    group or the club."""
    day = today().isoformat()
    return list(s.scalars(select(MemberGroup.member_id).join(Member).where(
        MemberGroup.group_id == group_id, group_current(day), member_current(day)).distinct()))


def set_tags(s: Session, photo: HpPhoto, member_ids: list[int], group_ids: list[int],
             allowed_groups: set[int] | None = None, allowed_members: set[int] | None = None) -> None:
    """The people on the photo become `member_ids` plus today's members of `group_ids`. Tags of deleted members stay
    (an unknown person keeps the photo off the website until removed with `drop_unknown`)."""
    wanted: dict[int, int | None] = dict.fromkeys(member_ids, None)
    for gid in group_ids:
        if s.get(SportGroup, gid) is None or (allowed_groups is not None and gid not in allowed_groups):
            raise CommandError("hp_unknown_group", 400, gid)
        for mid in group_members(s, gid):
            wanted.setdefault(mid, gid)
    known = set(s.scalars(select(Member.id).where(Member.id.in_(list(wanted))))) if wanted else set()
    if unknown := set(wanted) - known:
        raise CommandError("unknown_member", 400, min(unknown))
    if allowed_members is not None and (outside := set(member_ids) - allowed_members):
        raise CommandError("unknown_member", 400, min(outside))
    current = {t.member_id: t for t in s.scalars(select(HpPhotoTag).where(HpPhotoTag.photo_id == photo.id))
               if t.member_id is not None}
    # an archived member is not tagged anew (a tag from before stays: the photo still shows the person)
    archived = s.scalar(select(Member.archived_on).where(Member.id.in_(set(member_ids) - set(current)),
                                                         Member.archived_on.is_not(None)).limit(1))
    if archived is not None:
        raise CommandError("member_archived", 409, archived)
    for mid, tag in current.items():
        if mid not in wanted:
            s.delete(tag)
        elif not tag.confirmed:
            tag.confirmed = True  # named again by a person: a suggestion becomes a tag
    for mid, group in wanted.items():
        if mid not in current:
            s.add(HpPhotoTag(photo_id=photo.id, member_id=mid, group_id=group,
                             source="group" if group is not None else "manual"))
    touch_owner(s, photo)
    s.flush()


def tags_of(s: Session, photo: HpPhoto) -> list[HpPhotoTag]:
    return list(s.scalars(select(HpPhotoTag).where(HpPhotoTag.photo_id == photo.id)))


def drop_unknown_tags(s: Session, photo: HpPhoto) -> None:
    for t in s.scalars(select(HpPhotoTag).where(HpPhotoTag.photo_id == photo.id, HpPhotoTag.member_id.is_(None))):
        s.delete(t)
    touch_owner(s, photo)


def delete_photo(s: Session, photo: HpPhoto) -> None:
    for page in s.scalars(select(HpPage).where(HpPage.photo_id == photo.id)):
        page.photo_id = None
    for post in s.scalars(select(HpPost).where(HpPost.cover_photo_id == photo.id)):
        post.cover_photo_id = None
    touch_owner(s, photo)
    files = [s.get(StoredFile, photo.file_id), s.get(StoredFile, photo.thumb_file_id)]
    s.delete(photo)
    s.flush()
    for f in files:
        if f is not None:
            filestore.delete(s, f)


def photo_file(s: Session, photo: HpPhoto, size: str) -> StoredFile:
    f = s.get(StoredFile, photo.thumb_file_id if size == "thumb" else photo.file_id)
    if f is None:
        raise CommandError("not_found", 404)
    return f


def file_loader(f: StoredFile) -> Callable[[], bytes]:
    """Reads the file later (after the database session), only when the answer is not "unchanged" (304)."""
    copy = StoredFile(id=f.id, store=f.store, location=f.location, encrypted=f.encrypted, name=f.name,
                      media_type=f.media_type, size=f.size, sha256=f.sha256)
    return lambda: filestore.read(copy)


# --- events ----------------------------------------------------------------------------------------------------------

class EventFields(In):
    title: Title
    slug: Slug | None = None  # the address below the calendar page; left out: made from title and date
    start_date: date
    start_time: Time | None = None  # none: all day
    end_date: date | None = None  # the last day; none: the same day
    end_time: Time | None = None
    place: Annotated[str, StringConstraints(max_length=200)] = ""
    body: Body = ""
    department_id: int | None = None
    members_only: bool = False  # never shown publicly (not on the website, not in the calendar feed)
    contact_member_id: int | None = None  # shown publicly only with the member's consent (topics.contact_topic)
    contact_text: Annotated[str, StringConstraints(max_length=300)] = ""  # e.g. the club's function address

    @model_validator(mode="after")
    def _order(self) -> "EventFields":
        end = self.end_date or self.start_date
        if end < self.start_date:
            raise CommandError("hp_bad_dates", 400)
        if end == self.start_date and self.start_time and self.end_time and self.end_time < self.start_time:
            raise CommandError("hp_bad_dates", 400)
        if self.start_time is None:
            self.end_time = None
        return self


class AttachmentFields(In):
    """An attachment to add to a date: an invitation, an entry form, a route."""

    file: Annotated[str, StringConstraints(min_length=1, max_length=MAX_ATTACHMENT * 4 // 3 + 200)]
    """The file as a data URL (PDF, or a picture, at most 5 MB)."""
    name: Annotated[str, StringConstraints(max_length=120)] = ""


class AttachmentOut(Out):
    id: int
    name: str
    media_type: str
    size: int


class EventOut(Out):
    id: int
    slug: str
    code: str
    path: str | None  # the address on the website (when there is a calendar page)
    title: str
    start_date: str
    start_time: str | None
    end_date: str | None
    end_time: str | None
    all_day: bool
    place: str
    body: str
    department_id: int | None
    department_name: str
    members_only: bool
    contact_member_id: int | None
    contact_name: str
    contact_public: bool  # the member agreed to be shown as contact (else only `contact_text` is public)
    contact_text: str
    attachments: list[AttachmentOut]
    status: Status
    author_name: str
    mine: bool  # written through the asking coach's link (coach view only; false for editors)
    review_note: str
    updated_at: str
    published_at: str | None


def event_files(s: Session, event_ids: Collection[int]) -> dict[int, list[AttachmentOut]]:
    """The attachments of these dates, in the order they were added."""
    out: dict[int, list[AttachmentOut]] = {}
    for row, f in s.execute(select(HpEventFile, StoredFile).join(StoredFile, StoredFile.id == HpEventFile.file_id)
                            .where(HpEventFile.event_id.in_(event_ids)).order_by(HpEventFile.id)):
        out.setdefault(row.event_id, []).append(
            AttachmentOut(id=row.id, name=f.name, media_type=f.media_type, size=f.size))
    return out


def event_file(s: Session, event: HpEvent | None, attachment_id: int) -> StoredFile:
    """One attachment of this date."""
    row = s.get(HpEventFile, attachment_id)
    if event is None or row is None or row.event_id != event.id:
        raise CommandError("not_found", 404)
    return s.get_one(StoredFile, row.file_id)


def event_photos(s: Session, event_id: int) -> list[HpPhoto]:
    """The photos that belong to a date."""
    return list(s.scalars(select(HpPhoto).join(HpEventPhoto, HpEventPhoto.photo_id == HpPhoto.id)
                          .where(HpEventPhoto.event_id == event_id).order_by(HpPhoto.id)))


def event_outs(s: Session, events: Sequence[HpEvent], member_id: int | None = None) -> list[EventOut]:
    """Outputs of many dates with a fixed number of queries."""
    if not events:
        return []
    names = department_names(s)
    people = member_names(s, {e.author_member_id or 0 for e in events} | {e.contact_member_id or 0 for e in events})
    agreed = consent.contact_consent(s, {e.contact_member_id for e in events if e.contact_member_id})
    files = event_files(s, [e.id for e in events])
    idx = paths.Index(s)
    return [EventOut(
        id=e.id, slug=e.slug, code=e.code, path=idx.event_path(e), title=e.title, start_date=e.start_date,
        start_time=e.start_time, end_date=e.end_date, end_time=e.end_time, all_day=e.start_time is None,
        place=e.place, body=e.body, department_id=e.department_id,
        department_name=names.get(e.department_id, "") if e.department_id else "", members_only=e.members_only,
        contact_member_id=e.contact_member_id,
        contact_name=people.get(e.contact_member_id, "") if e.contact_member_id else "",
        contact_public=bool(e.contact_member_id) and agreed.get(e.contact_member_id or 0) == "yes",
        contact_text=e.contact_text,
        attachments=files.get(e.id, []),
        status=e.status,
        author_name=author_name(e.author, e.author_member_id, people),
        mine=member_id is not None and e.author_member_id == member_id, review_note=e.review_note,
        updated_at=e.updated_at, published_at=e.published_at) for e in events]


def apply_event(s: Session, e: HpEvent, p: EventFields) -> None:
    """Set the fields of a date (new ones get a slug and a short code); its old address keeps leading to it."""
    check_department(s, p.department_id)
    contact = s.get(Member, p.contact_member_id) if p.contact_member_id is not None else None
    if p.contact_member_id is not None and contact is None:
        raise CommandError("unknown_member", 400, p.contact_member_id)
    if contact is not None and contact.archived_on is not None and contact.id != e.contact_member_id:
        raise CommandError("member_archived", 409, contact.archived_on)  # archived members are chosen nowhere
    idx = paths.Index(s)
    old = idx.event_path(e) if e.id else None
    with s.no_autoflush:
        calendar = idx.special.get("calendar")
        if p.slug:
            check_slug_free(s, HpEvent, p.slug, e.id)
            paths.check_slug(s, idx, calendar, p.slug, ("event", e.id))
            e.slug = p.slug
        elif not e.slug:
            e.slug = paths.free_slug(s, idx, calendar, f"{slugify(p.title)}-{p.start_date.isoformat()}"[:80],
                                     ("event", e.id), lambda x: _globally_free(s, HpEvent, x, e.id))
        if not e.code:
            e.code = paths.new_code(s)
        e.title, e.place, e.body = p.title, p.place, p.body
        e.start_date = p.start_date.isoformat()
        e.start_time = p.start_time
        e.end_date = p.end_date.isoformat() if p.end_date and p.end_date != p.start_date else None
        e.end_time = p.end_time
        e.department_id = p.department_id
        e.members_only = p.members_only
        e.contact_member_id, e.contact_text = p.contact_member_id, p.contact_text
        e.sequence = (e.sequence or 0) + 1
        e.updated_at = stamp()
    s.add(e)
    s.flush()
    paths.remember(s, "event", e.id, old, idx.event_path(e), e.published_at is not None)


def add_attachment(s: Session, e: HpEvent, p: AttachmentFields) -> None:
    """One more attachment. PDFs as they are, pictures made anew without metadata."""
    count = s.scalar(select(func.count()).select_from(HpEventFile).where(HpEventFile.event_id == e.id)) or 0
    if count >= MAX_ATTACHMENTS:
        raise CommandError("hp_quota_attachments", 409, MAX_ATTACHMENTS)
    raw = images.raw_from_data_url(p.file, MAX_ATTACHMENT) if p.file.startswith("data:") else b""
    if len(raw) > MAX_ATTACHMENT:
        raise CommandError("hp_attachment_too_large", 400, "5 MB")
    if raw.startswith(b"%PDF-"):
        data, media_type, ext = raw, "application/pdf", "pdf"
    elif raw:
        pic = images.picture(raw)
        data, media_type, ext = pic.data, pic.media_type, "jpg"
    else:
        raise CommandError("hp_bad_attachment", 400)
    stem = slugify(re.sub(r"\.[A-Za-z0-9]{1,5}$", "", p.name)) if p.name else "attachment"
    f = filestore.store().save(s, f"{stem}.{ext}", media_type, data, f"hp_event:{e.id}")
    s.add(HpEventFile(event_id=e.id, file_id=f.id))
    touch_event(s, e)
    s.flush()


def delete_attachment(s: Session, e: HpEvent, attachment_id: int) -> None:
    f = event_file(s, e, attachment_id)
    s.delete(s.get_one(HpEventFile, attachment_id))
    s.flush()
    filestore.delete(s, f)
    touch_event(s, e)
    s.flush()


def delete_event(s: Session, e: HpEvent) -> None:
    """A date goes with its attachments and photos; its old addresses stop leading anywhere."""
    for photo in event_photos(s, e.id):
        delete_photo(s, photo)
    files = list(s.scalars(select(StoredFile).join(HpEventFile, HpEventFile.file_id == StoredFile.id)
                           .where(HpEventFile.event_id == e.id)))
    paths.forget(s, "event", e.id)
    s.delete(e)
    s.flush()
    for f in files:
        filestore.delete(s, f)


# --- posts -----------------------------------------------------------------------------------------------------------

class PostFields(In):
    title: Title
    slug: Slug | None = None  # the last part of its address; left out: made from the title
    summary: Summary = ""
    body: Body = ""
    post_date: date | None = None  # left out: today
    department_id: int | None = None
    event_id: int | None = None
    cover_photo_id: int | None = None
    page_id: int | None = None
    """The page the post lives under (its address). Left out or null: its department's page, else the blog page."""
    page_ids: list[int] | None = Field(default=None, max_length=50)
    """Further pages whose blog shows the post (left out: unchanged). A department page shows its department's
    posts anyway."""


class PostOut(Out):
    id: int
    slug: str
    code: str
    path: str | None  # the address on the website
    title: str
    summary: str
    body: str
    post_date: str
    department_id: int | None
    department_name: str
    event_id: int | None
    cover_photo_id: int | None
    page_id: int | None
    page_ids: list[int]
    status: Status
    author_name: str
    mine: bool
    review_note: str
    photo_count: int
    created_at: str
    updated_at: str
    published_at: str | None


def post_outs(s: Session, posts: Sequence[HpPost], member_id: int | None = None) -> list[PostOut]:
    """Outputs of many posts with a fixed number of queries."""
    if not posts:
        return []
    ids = [p.id for p in posts]
    names = department_names(s)
    people = member_names(s, {p.author_member_id or 0 for p in posts})
    counts = {pid: n for pid, n in s.execute(select(HpPhoto.post_id, func.count()).where(HpPhoto.post_id.in_(ids))
                                             .group_by(HpPhoto.post_id)).all() if pid is not None}
    pages: dict[int, list[int]] = {}
    for post_id, page_id in s.execute(select(HpPostPage.post_id, HpPostPage.page_id)
                                      .where(HpPostPage.post_id.in_(ids)).order_by(HpPostPage.page_id)).all():
        pages.setdefault(post_id, []).append(page_id)
    idx = paths.Index(s)
    return [PostOut(
        id=p.id, slug=p.slug, code=p.code, path=idx.post_path(p), title=p.title, summary=p.summary, body=p.body,
        post_date=p.post_date, department_id=p.department_id,
        department_name=names.get(p.department_id, "") if p.department_id else "", event_id=p.event_id,
        cover_photo_id=p.cover_photo_id, page_id=p.page_id, page_ids=pages.get(p.id, []),
        status=p.status,
        author_name=author_name(p.author, p.author_member_id, people),
        mine=member_id is not None and p.author_member_id == member_id, review_note=p.review_note,
        photo_count=counts.get(p.id, 0), created_at=p.created_at, updated_at=p.updated_at,
        published_at=p.published_at) for p in posts]


def apply_post(s: Session, post: HpPost, p: PostFields, day: date) -> None:
    """Set the fields of a post (new ones get a slug and a short code); its old address keeps leading to it."""
    idx = paths.Index(s)
    old = idx.post_path(post) if post.id else None
    with s.no_autoflush:  # a new post is in the session before its required fields are set
        check_department(s, p.department_id)
        if p.event_id is not None and s.get(HpEvent, p.event_id) is None:
            raise CommandError("hp_unknown_event", 400, p.event_id)
        if p.page_id is not None and p.page_id not in idx.pages:
            raise CommandError("not_found", 404)
        if p.cover_photo_id is not None:
            photo = s.get(HpPhoto, p.cover_photo_id)
            if photo is None:
                raise CommandError("hp_unknown_photo", 400, p.cover_photo_id)
            if photo.post_id not in (None, post.id) or photo_events(s, [photo.id]):
                raise CommandError("hp_photo_elsewhere", 400)
        # The page a post lives under is stored at its first save, so its address does not move when its
        # department's page or the blog page changes later; only an editor moves it (another `page_id`).
        if p.page_id is not None:
            post.page_id = p.page_id
        elif post.page_id is None:
            post.department_id = p.department_id
            auto = idx.post_page(post)
            post.page_id = auto.id if auto is not None else None
        home = idx.post_page(post)
        if p.slug:
            check_slug_free(s, HpPost, p.slug, post.id)
            paths.check_slug(s, idx, home, p.slug, ("post", post.id))
            post.slug = p.slug
        elif not post.slug or old is not None and paths.taken(s, idx, home, post.slug, ("post", post.id)):
            post.slug = paths.free_slug(s, idx, home, post.slug or slugify(p.title), ("post", post.id),
                                        lambda x: _globally_free(s, HpPost, x, post.id))
        if not post.code:
            post.code = paths.new_code(s)
        post.title, post.summary, post.body = p.title, p.summary, p.body
        post.post_date = (p.post_date or (date.fromisoformat(post.post_date) if post.post_date else day)).isoformat()
        post.department_id, post.event_id, post.cover_photo_id = p.department_id, p.event_id, p.cover_photo_id
        post.updated_at = stamp()
    s.add(post)
    s.flush()
    if p.page_ids is not None:
        set_pages(s, post, p.page_ids)
    paths.remember(s, "post", post.id, old, idx.post_path(post), post.published_at is not None)


def set_pages(s: Session, post: HpPost, page_ids: list[int]) -> None:
    wanted = set(page_ids)
    if wanted - set(s.scalars(select(HpPage.id).where(HpPage.id.in_(wanted)))):
        raise CommandError("not_found", 404)
    current = {r.page_id: r for r in s.scalars(select(HpPostPage).where(HpPostPage.post_id == post.id))}
    for pid, row in current.items():
        if pid not in wanted:
            s.delete(row)
    for pid in wanted - set(current):
        s.add(HpPostPage(post_id=post.id, page_id=pid))
    s.flush()


def delete_post(s: Session, post: HpPost) -> None:
    """A post goes with its photos (and their files); its old addresses stop leading anywhere."""
    for photo in list(s.scalars(select(HpPhoto).where(HpPhoto.post_id == post.id))):
        delete_photo(s, photo)
    paths.forget(s, "post", post.id)
    s.delete(post)
