"""ORM classes for the website's tables (`schema.py`). Times as in `app.models`: ISO 8601 strings."""

from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from ..models import Base, utcnow

Status = str  # draft | review | published


class HpPhoto(Base):
    """A photo for the website: a web-sized copy and a thumbnail (made in the browser before upload, without the
    camera's metadata). Public only when nobody is on it (`no_people`) or every tagged person agreed to photos on the
    website (consent topic "photos_website")."""

    __tablename__ = "hp_photo"
    id: Mapped[int] = mapped_column(primary_key=True)
    post_id: Mapped[int | None] = mapped_column(ForeignKey("hp_post.id", ondelete="SET NULL"), default=None)
    file_id: Mapped[int] = mapped_column(ForeignKey("stored_file.id", ondelete="RESTRICT"))
    thumb_file_id: Mapped[int] = mapped_column(ForeignKey("stored_file.id", ondelete="RESTRICT"))
    width: Mapped[int] = mapped_column(default=0)
    height: Mapped[int] = mapped_column(default=0)
    caption: Mapped[str] = mapped_column(default="")
    alt: Mapped[str] = mapped_column(default="")
    no_people: Mapped[bool] = mapped_column(default=False)
    sort: Mapped[int] = mapped_column(default=0)
    uploaded_by: Mapped[str] = mapped_column(default="")
    uploader_member_id: Mapped[int | None] = mapped_column(ForeignKey("member.id", ondelete="SET NULL"),
                                                           default=None)
    created_at: Mapped[str] = mapped_column(default=utcnow)


class HpPhotoTag(Base):
    """A person on a photo. Tagged by hand (`manual`), or for every member of a group at the time (`group`, the group
    kept for the record). Prepared for an optional face recognition later: it would add tags with source `suggested`,
    `confirmed` false and the face's `region` (JSON {x, y, w, h} as fractions of the picture); every tag counts for
    the consent check, confirmed or not. A deleted member leaves a tag without member: an unknown person blocks."""

    __tablename__ = "hp_photo_tag"
    id: Mapped[int] = mapped_column(primary_key=True)
    photo_id: Mapped[int] = mapped_column(ForeignKey("hp_photo.id", ondelete="CASCADE"))
    member_id: Mapped[int | None] = mapped_column(ForeignKey("member.id", ondelete="SET NULL"), default=None)
    group_id: Mapped[int | None] = mapped_column(ForeignKey("sport_group.id", ondelete="SET NULL"), default=None)
    source: Mapped[str] = mapped_column(default="manual")  # manual | group | suggested
    confirmed: Mapped[bool] = mapped_column(default=True)
    region: Mapped[str | None] = mapped_column(default=None)
    created_at: Mapped[str] = mapped_column(default=utcnow)


class HpPage(Base):
    """A page: the start page (`home`, the club's introduction), a department's page, or a free page (contact,
    imprint, privacy …). Pages form a tree of two levels (`parent_id`: a top-level page); a department page may have
    its groups' pages below it (`group_id`). Every page has its static content (Markdown) and may show a blog below
    it (`show_blog`): the posts assigned to it (`HpPostPage`) and, on a department page, the department's posts."""

    __tablename__ = "hp_page"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str]  # home | department | page | calendar | blog
    slug: Mapped[str]  # unique among siblings; the address is the path of slugs (paths.py)
    code: Mapped[str] = mapped_column(unique=True)  # the permanent short link /p/<code>
    department_id: Mapped[int | None] = mapped_column(ForeignKey("department.id", ondelete="SET NULL"), unique=True,
                                                      default=None)
    group_id: Mapped[int | None] = mapped_column(ForeignKey("sport_group.id", ondelete="SET NULL"), unique=True,
                                                 default=None)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("hp_page.id", ondelete="RESTRICT"), default=None)
    title: Mapped[str]
    summary: Mapped[str] = mapped_column(default="")
    body: Mapped[str] = mapped_column(default="")
    photo_id: Mapped[int | None] = mapped_column(ForeignKey("hp_photo.id", ondelete="SET NULL"), default=None)
    in_menu: Mapped[bool] = mapped_column(default=True)
    in_footer: Mapped[bool] = mapped_column(default=False)
    show_blog: Mapped[bool] = mapped_column(default=False)
    sort: Mapped[int] = mapped_column(default=0)
    status: Mapped[Status] = mapped_column(default="draft")
    created_at: Mapped[str] = mapped_column(default=utcnow)
    updated_at: Mapped[str] = mapped_column(default=utcnow, onupdate=utcnow)
    published_at: Mapped[str | None] = mapped_column(default=None)


class HpEvent(Base):
    """A date in the year calendar. Without `start_time` it lasts all day; `end_date` is the last day (inclusive).
    Times are the club's local time (VH_TIMEZONE). `members_only` events are never public."""

    __tablename__ = "hp_event"
    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(unique=True)  # under the calendar page
    code: Mapped[str] = mapped_column(unique=True)
    title: Mapped[str]
    start_date: Mapped[str]
    start_time: Mapped[str | None] = mapped_column(default=None)
    end_date: Mapped[str | None] = mapped_column(default=None)
    end_time: Mapped[str | None] = mapped_column(default=None)
    place: Mapped[str] = mapped_column(default="")
    body: Mapped[str] = mapped_column(default="")
    department_id: Mapped[int | None] = mapped_column(ForeignKey("department.id", ondelete="SET NULL"), default=None)
    members_only: Mapped[bool] = mapped_column(default=False)
    # Contact for the date: a member (shown publicly only with their consent "contact_public") or free text such as
    # the club's function address. `attachment_file_id` is always empty: attachments are rows of HpEventFile.
    contact_member_id: Mapped[int | None] = mapped_column(ForeignKey("member.id", ondelete="SET NULL"),
                                                          default=None)
    contact_text: Mapped[str] = mapped_column(default="")
    attachment_file_id: Mapped[int | None] = mapped_column(ForeignKey("stored_file.id", ondelete="SET NULL"),
                                                           default=None)
    status: Mapped[Status] = mapped_column(default="draft")
    author: Mapped[str] = mapped_column(default="")
    author_member_id: Mapped[int | None] = mapped_column(ForeignKey("member.id", ondelete="SET NULL"), default=None)
    review_note: Mapped[str] = mapped_column(default="")
    sequence: Mapped[int] = mapped_column(default=0)  # iCalendar SEQUENCE: grows with every change
    created_at: Mapped[str] = mapped_column(default=utcnow)
    updated_at: Mapped[str] = mapped_column(default=utcnow, onupdate=utcnow)
    published_at: Mapped[str | None] = mapped_column(default=None)


class HpEventFile(Base):
    """An attachment of a date (invitation, entry form, route), a file of the file store."""

    __tablename__ = "hp_event_file"
    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("hp_event.id", ondelete="CASCADE"))
    file_id: Mapped[int] = mapped_column(ForeignKey("stored_file.id", ondelete="RESTRICT"), unique=True)


class HpEventPhoto(Base):
    """A photo that belongs to a date (for its text), as a post's photos do by `HpPhoto.post_id`."""

    __tablename__ = "hp_event_photo"
    photo_id: Mapped[int] = mapped_column(ForeignKey("hp_photo.id", ondelete="CASCADE"), primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("hp_event.id", ondelete="CASCADE"))


class HpPost(Base):
    """A blog post (match report, event review) with its photos."""

    __tablename__ = "hp_post"
    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(unique=True)
    code: Mapped[str] = mapped_column(unique=True)
    # the page the post lives under (its address); empty: its department's page, else the blog page
    page_id: Mapped[int | None] = mapped_column(ForeignKey("hp_page.id", ondelete="SET NULL"), default=None)
    title: Mapped[str]
    summary: Mapped[str] = mapped_column(default="")
    body: Mapped[str] = mapped_column(default="")
    post_date: Mapped[str]
    department_id: Mapped[int | None] = mapped_column(ForeignKey("department.id", ondelete="SET NULL"), default=None)
    event_id: Mapped[int | None] = mapped_column(ForeignKey("hp_event.id", ondelete="SET NULL"), default=None)
    cover_photo_id: Mapped[int | None] = mapped_column(ForeignKey("hp_photo.id", ondelete="SET NULL"), default=None)
    status: Mapped[Status] = mapped_column(default="draft")
    author: Mapped[str] = mapped_column(default="")
    author_member_id: Mapped[int | None] = mapped_column(ForeignKey("member.id", ondelete="SET NULL"), default=None)
    review_note: Mapped[str] = mapped_column(default="")
    created_at: Mapped[str] = mapped_column(default=utcnow)
    updated_at: Mapped[str] = mapped_column(default=utcnow, onupdate=utcnow)
    published_at: Mapped[str | None] = mapped_column(default=None)


class HpPostPage(Base):
    """A post shown in the blog of a page (a post can be on several pages)."""

    __tablename__ = "hp_post_page"
    post_id: Mapped[int] = mapped_column(ForeignKey("hp_post.id", ondelete="CASCADE"), primary_key=True)
    page_id: Mapped[int] = mapped_column(ForeignKey("hp_page.id", ondelete="CASCADE"), primary_key=True)


class HpRedirect(Base):
    """An address a page, post or date had before it was renamed or moved: answered with 301 to where it is now.
    Points at the object, not at a path, so chains cannot form."""

    __tablename__ = "hp_redirect"
    id: Mapped[int] = mapped_column(primary_key=True)
    path: Mapped[str] = mapped_column(unique=True)  # without leading slash, e.g. "fussball/u12"
    target_kind: Mapped[str]  # page | post | event
    target_id: Mapped[int]
    created_at: Mapped[str] = mapped_column(default=utcnow)


class HpShortCode(Base):
    """Every short code ever handed out, so none is used twice (also after the object is deleted)."""

    __tablename__ = "hp_short_code"
    code: Mapped[str] = mapped_column(primary_key=True)


class HpUploadCount(Base):
    """Bytes a coach's link sent in photos and attachments on one day (its daily allowance)."""

    __tablename__ = "hp_upload_count"
    link_id: Mapped[int] = mapped_column(ForeignKey("personal_link.id", ondelete="CASCADE"), primary_key=True)
    day: Mapped[str] = mapped_column(primary_key=True)
    bytes: Mapped[int] = mapped_column(default=0)


class HpCoach(Base):
    """What a member may write about on the website through their coach link (app/coachlinks.py): departments (JSON
    list of ids) and, with `club_wide`, posts and dates without a department. Kept per member, so renewing the link
    keeps it."""

    __tablename__ = "hp_coach"
    member_id: Mapped[int] = mapped_column(ForeignKey("member.id", ondelete="CASCADE"), primary_key=True)
    department_ids: Mapped[str] = mapped_column(default="[]")
    club_wide: Mapped[bool] = mapped_column(default=False)
