"""Coaches write for the website through their personal coach link (app/coachlinks.py, /coach#<token>): blog posts
(match reports) and dates for their own departments, with photos and the people on them. Everything goes to the
editors' review queue; the coach sees the status and the editors' notes. While a contribution waits for review or is
published, only the editors change it; the coach can take a waiting one back.

Which departments: the editors choose them per member (`HpCoach`, `homepage_coach_set`), and each must still be one
where the member is main contact or deputy, or coach or helper of one of its groups, whenever the link is used.
`club_wide` (contributions without a department) also needs a coach or helper role somewhere. The link itself (make,
renew, block, PIN) is the general coach link; one link serves the attendance lists and the website.

Limits per link keep a lost link harmless: open contributions, photos per post, bytes uploaded per day (photos and
attachments, counted as they arrive).
"""

import json
from dataclasses import dataclass
from typing import Annotated, Literal

from pydantic import Field, StringConstraints
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .. import coachlinks, modules
from ..coachlinks import CoachIn
from ..commands import CommandError, Context, FileResult, NotFound, command
from ..dates import today
from ..members import group_current, member_current
from ..models import Department, Member, MemberGroup, PersonalLink, SportGroup
from ..schemas import Empty, In, Ok, Out
from . import content, people
from .admin import TAG, EventDetail, Html, PostDetail, event_detail, post_detail
from .content import EventFields, EventOut, PhotoOut, PhotoUpload, PostFields, PostOut
from .markdown import photo_ids, render
from .models import HpCoach, HpEvent, HpEventPhoto, HpPage, HpPhoto, HpPost, HpUploadCount

COACH_ROLES = coachlinks.COACH_ROLES
MAX_OPEN = 30  # drafts and contributions waiting for review per coach
MAX_BYTES_PER_DAY = 200 * 1024 * 1024


def roles_by_department(s: Session, member_ids: list[int] | None = None) -> dict[int, set[int]]:
    """Per member, the departments where they are contact person or deputy, or coach, helper or contact person of a
    group."""
    out: dict[int, set[int]] = {}
    for did, contact, deputy in s.execute(select(Department.id, Department.contact_member_id,
                                                 Department.deputy_member_id)).all():
        for mid in (contact, deputy):
            if mid is not None and (member_ids is None or mid in member_ids):
                out.setdefault(mid, set()).add(did)
    query = (select(MemberGroup.member_id, SportGroup.department_id).join(SportGroup)
             .where(MemberGroup.role.in_(COACH_ROLES), SportGroup.department_id.is_not(None),
                    group_current(today().isoformat())))
    if member_ids is not None:
        query = query.where(MemberGroup.member_id.in_(member_ids))
    for mid, gdid in s.execute(query).all():
        if gdid is not None:
            out.setdefault(mid, set()).add(gdid)
    for cid, cdid in s.execute(select(SportGroup.contact_member_id, SportGroup.department_id).where(
            SportGroup.department_id.is_not(None), SportGroup.contact_member_id.is_not(None))).all():
        if cid is not None and cdid is not None and (member_ids is None or cid in member_ids):
            out.setdefault(cid, set()).add(cdid)
    return out


def coaches_somewhere(s: Session, member_id: int) -> bool:
    return s.scalar(select(MemberGroup.member_id).where(MemberGroup.member_id == member_id,
                                                        MemberGroup.role.in_(COACH_ROLES),
                                                        group_current(today().isoformat())).limit(1)) is not None


def website_scope(s: Session, member_id: int) -> tuple[set[int], bool] | None:
    """The departments a member may write about today and whether also without a department; None: nothing."""
    row = s.get(HpCoach, member_id)
    if row is None:
        return None
    held = roles_by_department(s, [member_id]).get(member_id, set())
    departments = set(json.loads(row.department_ids)) & held
    club_wide = row.club_wide and coaches_somewhere(s, member_id)
    return (departments, club_wide) if departments or club_wide else None


@dataclass
class Scope:
    link: PersonalLink
    member: Member
    departments: set[int]
    club_wide: bool

    def allows(self, department_id: int | None) -> bool:
        return department_id in self.departments if department_id is not None else self.club_wide


def resolve(ctx: Context, p: CoachIn) -> Scope:
    modules.require(ctx, "homepage")
    coach = coachlinks.resolve(ctx, p.token, p.pin)
    scope = website_scope(ctx.session, coach.member.id)
    if scope is None:
        raise CommandError("coach_no_website", 403)
    return Scope(coach.link, coach.member, scope[0], scope[1])


# --- the editors choose who writes about what ------------------------------------------------------------------------

class Candidate(Out):
    member_id: int
    name: str
    departments: list[content.DepartmentRef]


class Candidates(Out):
    items: list[Candidate]


@command("homepage_coach_candidates", "Today's members who may write for the website through their coach link: "
         "contact persons and deputies of departments, coaches and helpers of their groups, with those departments.",
         input=Empty, output=Candidates, method="GET", path="/homepage/coaches/candidates", tag=TAG)
def homepage_coach_candidates(ctx: Context, _: Empty) -> Candidates:
    modules.require(ctx, "homepage")
    s = ctx.session
    roles = roles_by_department(s)
    names = content.department_names(s)
    members = s.scalars(select(Member).where(Member.id.in_(list(roles)), member_current(today().isoformat()))
                        .order_by(Member.last_name.collate("vh_fold"), Member.first_name.collate("vh_fold")))
    return Candidates(items=[Candidate(member_id=m.id, name=f"{m.first_name} {m.last_name}",
                                       departments=[content.DepartmentRef(id=d, name=names[d])
                                                    for d in sorted(roles[m.id], key=lambda d: names[d])])
                             for m in members])


class WebsiteCoach(Out):
    member_id: int
    name: str
    departments: list[content.DepartmentRef]
    club_wide: bool
    active: bool  # the roles still hold (else the website part of the link is closed until they do again)


class WebsiteCoaches(Out):
    items: list[WebsiteCoach]


def _coach_out(s: Session, row: HpCoach, names: dict[int, str]) -> WebsiteCoach:
    m = s.get(Member, row.member_id)
    ids = json.loads(row.department_ids)
    return WebsiteCoach(member_id=row.member_id, name=f"{m.first_name} {m.last_name}" if m else "",
                        departments=[content.DepartmentRef(id=d, name=names[d]) for d in ids if d in names],
                        club_wide=row.club_wide, active=website_scope(s, row.member_id) is not None)


@command("homepage_coaches", "Members who may write for the website through their coach link, with their "
         "departments.", input=Empty, output=WebsiteCoaches, method="GET", path="/homepage/coaches", tag=TAG)
def homepage_coaches(ctx: Context, _: Empty) -> WebsiteCoaches:
    modules.require(ctx, "homepage")
    s = ctx.session
    names = content.department_names(s)
    rows = s.scalars(select(HpCoach).join(Member, Member.id == HpCoach.member_id)
                     .order_by(Member.last_name.collate("vh_fold"), Member.first_name.collate("vh_fold")))
    return WebsiteCoaches(items=[_coach_out(s, r, names) for r in rows])


class CoachSetIn(In):
    member_id: int
    department_ids: list[int] = Field(default_factory=list, max_length=100)
    club_wide: bool = False  # also contributions without a department


@command("homepage_coach_set", "Let a member write for the website about the given departments through their coach "
         "link (the link itself: coach_link_create).", input=CoachSetIn, output=WebsiteCoach, method="PUT",
         path="/homepage/coaches/{member_id}", tag=TAG)
def homepage_coach_set(ctx: Context, p: CoachSetIn) -> WebsiteCoach:
    modules.require(ctx, "homepage")
    s = ctx.session
    if s.scalar(select(Member.id).where(Member.id == p.member_id, member_current(today().isoformat()))) is None:
        raise CommandError("unknown_member", 400, p.member_id)
    for did in p.department_ids:
        content.check_department(s, did)
    held = roles_by_department(s, [p.member_id]).get(p.member_id, set())
    if set(p.department_ids) - held or not (p.department_ids or (p.club_wide and coaches_somewhere(s, p.member_id))):
        raise CommandError("hp_no_department_roles", 400)
    row = s.get(HpCoach, p.member_id)
    if row is None:
        row = HpCoach(member_id=p.member_id)
        s.add(row)
    row.department_ids = json.dumps(sorted(set(p.department_ids)))
    row.club_wide = p.club_wide
    s.flush()
    return _coach_out(s, row, content.department_names(s))


class MemberRef(In):
    member_id: int


@command("homepage_coach_remove", "A member no longer writes for the website (their contributions stay; their coach "
         "link still opens the attendance lists).", input=MemberRef, output=Ok, method="DELETE",
         path="/homepage/coaches/{member_id}", tag=TAG)
def homepage_coach_remove(ctx: Context, p: MemberRef) -> Ok:
    modules.require(ctx, "homepage")
    row = ctx.session.get(HpCoach, p.member_id)
    if row is None:
        raise NotFound()
    ctx.session.delete(row)
    return Ok()


# --- the coach's page ------------------------------------------------------------------------------------------------

class Choice(Out):
    id: int
    title: str


class CoachStart(Out):
    first_name: str
    departments: list[content.DepartmentRef]
    club_wide: bool
    pages: list[Choice]  # pages the coach may put posts on
    groups: list[Choice]  # groups whose members the coach may tag
    posts: list[PostOut]  # own contributions, the newest first
    events: list[EventOut]
    expires_at: str | None


def _own(s: Session, scope: Scope, model: type[HpPost] | type[HpEvent], item_id: int,
         editable: bool = True) -> HpPost | HpEvent:
    row: HpPost | HpEvent | None = s.get(model, item_id)  # type: ignore[assignment]
    if row is None or row.author_member_id != scope.member.id:
        raise NotFound()
    if editable and row.status == "published":
        raise CommandError("hp_locked", 409)
    if editable and row.status == "review":
        raise CommandError("hp_locked_review", 409)
    return row


def _charge(s: Session, scope: Scope, size: int) -> None:
    """Count what a link uploads today (photos and attachments as sent); refuse beyond the daily allowance."""
    day = today().isoformat()
    row = s.get(HpUploadCount, (scope.link.id, day))
    if row is None:
        row = HpUploadCount(link_id=scope.link.id, day=day, bytes=0)
        s.add(row)
    if row.bytes + size > MAX_BYTES_PER_DAY:
        raise CommandError("hp_quota_bytes", 409, f"{MAX_BYTES_PER_DAY // 1024 // 1024} MB")
    row.bytes += size


def _data_size(data_url: str | None) -> int:
    return len(data_url or "") * 3 // 4


def _own_photos_only(s: Session, post_id: int | None, body: str, cover: int | None = None,
                     event_id: int | None = None) -> None:
    """A coach shows only the photos of the post or date itself (in its text and as cover), never other photos."""
    wanted = photo_ids(body) | ({cover} if cover else set())
    if not wanted:
        return
    own = set(s.scalars(select(HpPhoto.id).where(HpPhoto.post_id == post_id))) if post_id else \
        {p.id for p in content.event_photos(s, event_id)} if event_id else set()
    if wanted - own:
        raise CommandError("hp_photo_elsewhere", 400)


def _open_count(s: Session, member_id: int) -> int:
    return sum(s.scalar(select(func.count()).select_from(m).where(
        m.author_member_id == member_id, m.status.in_(("draft", "review")))) or 0 for m in (HpPost, HpEvent))


def _scope_groups(s: Session, scope: Scope) -> list[SportGroup]:
    allowed = [SportGroup.department_id.in_(scope.departments)]
    if scope.club_wide:
        allowed.append(SportGroup.department_id.is_(None))
    return list(s.scalars(select(SportGroup).where(or_(*allowed)).order_by(SportGroup.sort, SportGroup.name)))


def _scope_people(s: Session, scope: Scope) -> tuple[set[int], set[int]]:
    """Groups and today's members a coach may tag: the groups of their departments and their members."""
    groups = {g.id for g in _scope_groups(s, scope)}
    day = today().isoformat()
    members = set(s.scalars(select(MemberGroup.member_id).join(Member).where(
        MemberGroup.group_id.in_(groups), group_current(day), member_current(day))))
    return groups, members


def pages_in_scope(s: Session, scope: Scope) -> set[int]:
    """Pages a coach may put posts on: their departments' pages, the pages below them and their groups' pages."""
    groups, _ = _scope_people(s, scope)
    top = set(s.scalars(select(HpPage.id).where(HpPage.department_id.in_(scope.departments))))
    return top | set(s.scalars(select(HpPage.id).where(or_(HpPage.parent_id.in_(top), HpPage.group_id.in_(groups)))))


@command("homepage_coach_start", "A coach's link: their departments and own contributions with status and notes.",
         input=CoachIn, output=CoachStart, method="POST", path="/public/homepage/coach/start", access="link",
         tag=TAG, write=False, audit=True)
def homepage_coach_start(ctx: Context, p: CoachIn) -> CoachStart:
    s = ctx.session
    scope = resolve(ctx, p)
    names = content.department_names(s)
    posts = list(s.scalars(select(HpPost).where(HpPost.author_member_id == scope.member.id)
                           .order_by(HpPost.post_date.desc(), HpPost.id.desc()).limit(100)))
    events = list(s.scalars(select(HpEvent).where(HpEvent.author_member_id == scope.member.id)
                            .order_by(HpEvent.start_date.desc()).limit(100)))
    return CoachStart(
        first_name=scope.member.first_name,
        departments=[content.DepartmentRef(id=d, name=names[d])
                     for d in sorted(scope.departments, key=lambda d: names.get(d, "")) if d in names],
        club_wide=scope.club_wide,
        pages=[Choice(id=x.id, title=x.title) for x in s.scalars(
            select(HpPage).where(HpPage.id.in_(pages_in_scope(s, scope))).order_by(HpPage.sort, HpPage.title))],
        groups=[Choice(id=g.id, title=g.name) for g in _scope_groups(s, scope)],
        posts=content.post_outs(s, posts, scope.member.id), events=content.event_outs(s, events, scope.member.id),
        expires_at=scope.link.expires_at)


class CoachItemIn(CoachIn):
    id: int


@command("homepage_coach_post_get", "One of the coach's own posts with its photos.", input=CoachItemIn,
         output=PostDetail, method="POST", path="/public/homepage/coach/post", access="link", tag=TAG, write=False,
         audit=True)
def homepage_coach_post_get(ctx: Context, p: CoachItemIn) -> PostDetail:
    scope = resolve(ctx, p)
    post = _own(ctx.session, scope, HpPost, p.id, editable=False)
    return post_detail(ctx.session, post, scope.member.id, admin=False)  # type: ignore[arg-type]


class CoachPostIn(CoachIn, PostFields):
    id: int | None = None
    submit: bool = False  # send to the editors for review


@command("homepage_coach_post_save", "Write or change an own post (a draft); `submit` sends it to the editors.",
         input=CoachPostIn, output=PostDetail, method="POST", path="/public/homepage/coach/post/save",
         access="link", tag=TAG)
def homepage_coach_post_save(ctx: Context, p: CoachPostIn) -> PostDetail:
    s = ctx.session
    scope = resolve(ctx, p)
    if not scope.allows(p.department_id):
        raise CommandError("hp_not_department", 403)
    allowed_pages = pages_in_scope(s, scope)
    if (p.page_ids is not None and set(p.page_ids) - allowed_pages) or (p.page_id and p.page_id not in allowed_pages):
        raise CommandError("hp_not_department", 403)
    if p.event_id is not None:
        event = s.get(HpEvent, p.event_id)
        if event is None or not (event.status == "published" or event.author_member_id == scope.member.id):
            raise CommandError("hp_unknown_event", 400, p.event_id)
    if p.id is None:
        if _open_count(s, scope.member.id) >= MAX_OPEN:
            raise CommandError("hp_quota_open", 409, MAX_OPEN)
        post = HpPost(author=ctx.actor, author_member_id=scope.member.id, slug="", code="")
    else:
        post = _own(s, scope, HpPost, p.id)  # type: ignore[assignment]
    _own_photos_only(s, p.id, p.body, p.cover_photo_id)
    content.apply_post(s, post, p, today())
    if p.submit:
        content.set_status(s, post, "review")
    s.flush()
    return post_detail(s, post, scope.member.id, admin=False)


@command("homepage_coach_post_delete", "Delete an own draft post with its photos.", input=CoachItemIn, output=Ok,
         method="POST", path="/public/homepage/coach/post/delete", access="link", tag=TAG)
def homepage_coach_post_delete(ctx: Context, p: CoachItemIn) -> Ok:
    scope = resolve(ctx, p)
    content.delete_post(ctx.session, _own(ctx.session, scope, HpPost, p.id))  # type: ignore[arg-type]
    return Ok()


class TakeBackIn(CoachIn):
    kind: Literal["post", "event"]
    id: int


@command("homepage_coach_take_back", "Take an own contribution back from the review queue to change it (it is a "
         "draft again).", input=TakeBackIn, output=Ok, method="POST", path="/public/homepage/coach/take-back",
         access="link", tag=TAG)
def homepage_coach_take_back(ctx: Context, p: TakeBackIn) -> Ok:
    scope = resolve(ctx, p)
    row = _own(ctx.session, scope, HpPost if p.kind == "post" else HpEvent, p.id, editable=False)
    if row.status != "review":
        raise CommandError("hp_locked", 409)
    content.set_status(ctx.session, row, "draft")
    return Ok()


def _own_event(s: Session, scope: Scope, event_id: int, editable: bool = True) -> HpEvent:
    found = _own(s, scope, HpEvent, event_id, editable)
    assert isinstance(found, HpEvent)  # noqa: S101 - _own returns the model asked for
    return found


@command("homepage_coach_event_get", "One of the coach's own dates with its attachments and photos.", input=CoachItemIn,
         output=EventDetail, method="POST", path="/public/homepage/coach/event", access="link", tag=TAG, write=False,
         audit=True)
def homepage_coach_event_get(ctx: Context, p: CoachItemIn) -> EventDetail:
    scope = resolve(ctx, p)
    return event_detail(ctx.session, _own_event(ctx.session, scope, p.id, editable=False), scope.member.id, admin=False)


class CoachEventIn(CoachIn, EventFields):
    id: int | None = None
    submit: bool = False


@command("homepage_coach_event_save", "Add or change an own date (a draft); `submit` sends it to the editors.",
         input=CoachEventIn, output=EventDetail, method="POST", path="/public/homepage/coach/event/save",
         access="link", tag=TAG)
def homepage_coach_event_save(ctx: Context, p: CoachEventIn) -> EventDetail:
    s = ctx.session
    scope = resolve(ctx, p)
    if not scope.allows(p.department_id):
        raise CommandError("hp_not_department", 403)
    if p.contact_member_id not in (None, scope.member.id) and p.contact_member_id not in _scope_people(s, scope)[1]:
        raise CommandError("unknown_member", 400, p.contact_member_id)
    _own_photos_only(s, None, p.body, event_id=p.id)
    if p.id is None:
        if _open_count(s, scope.member.id) >= MAX_OPEN:
            raise CommandError("hp_quota_open", 409, MAX_OPEN)
        event = HpEvent(author=ctx.actor, author_member_id=scope.member.id, slug="", code="")
    else:
        event = _own_event(s, scope, p.id)
    content.apply_event(s, event, p)
    if p.submit:
        content.set_status(s, event, "review")
    s.flush()
    return event_detail(s, event, scope.member.id, admin=False)


class CoachAttachmentAdd(CoachItemIn, content.AttachmentFields):
    pass


@command("homepage_coach_attachment_add", "Attach a file (PDF or picture, at most 5 MB) to an own draft date.",
         input=CoachAttachmentAdd, output=EventDetail, method="POST",
         path="/public/homepage/coach/event/attachment/upload", access="link", tag=TAG)
def homepage_coach_attachment_add(ctx: Context, p: CoachAttachmentAdd) -> EventDetail:
    s = ctx.session
    scope = resolve(ctx, p)
    event = _own_event(s, scope, p.id)
    _charge(s, scope, _data_size(p.file))
    content.add_attachment(s, event, p)
    return event_detail(s, event, scope.member.id, admin=False)


class CoachAttachmentRef(CoachItemIn):
    attachment_id: int


@command("homepage_coach_attachment_delete", "Remove an attachment of an own draft date.", input=CoachAttachmentRef,
         output=EventDetail, method="POST", path="/public/homepage/coach/event/attachment/delete", access="link",
         tag=TAG)
def homepage_coach_attachment_delete(ctx: Context, p: CoachAttachmentRef) -> EventDetail:
    s = ctx.session
    scope = resolve(ctx, p)
    event = _own_event(s, scope, p.id)
    content.delete_attachment(s, event, p.attachment_id)
    return event_detail(s, event, scope.member.id, admin=False)


@command("homepage_coach_event_delete", "Delete an own draft date with its attachments and photos.", input=CoachItemIn,
         output=Ok, method="POST", path="/public/homepage/coach/event/delete", access="link", tag=TAG)
def homepage_coach_event_delete(ctx: Context, p: CoachItemIn) -> Ok:
    scope = resolve(ctx, p)
    content.delete_event(ctx.session, _own_event(ctx.session, scope, p.id))
    return Ok()


class CoachPhotoIn(CoachIn, PhotoUpload):
    pass


@command("homepage_coach_photo_upload", "Add a photo to an own draft post or date and tag the people on it (people "
         "of the own departments' groups).", input=CoachPhotoIn, output=PhotoOut, method="POST",
         path="/public/homepage/coach/photo/upload", access="link", tag=TAG)
def homepage_coach_photo_upload(ctx: Context, p: CoachPhotoIn) -> PhotoOut:
    s = ctx.session
    scope = resolve(ctx, p)
    if (p.post_id is None) == (p.event_id is None):  # exactly one of them
        raise NotFound()
    _own(s, scope, HpPost if p.post_id is not None else HpEvent, p.post_id or p.event_id or 0)
    groups, members = _scope_people(s, scope)
    if set(p.group_ids) - groups:
        raise CommandError("hp_unknown_group", 400, min(set(p.group_ids) - groups))
    if set(p.member_ids) - members:
        raise CommandError("unknown_member", 400, min(set(p.member_ids) - members))
    _charge(s, scope, _data_size(p.large))
    photo = content.add_photo(s, p, ctx.actor, scope.member.id)
    return content.photo_outs(s, [photo], None)[0]


class CoachPhotoUpdate(CoachIn):
    id: int
    caption: content.Caption | None = None
    alt: content.Caption | None = None
    no_people: bool | None = None
    member_ids: list[int] | None = Field(default=None, max_length=500)
    group_ids: list[int] = Field(default_factory=list, max_length=50)
    drop_unknown: bool = False  # remove tags of deleted members


def _own_photo(s: Session, scope: Scope, photo_id: int, editable: bool = True) -> HpPhoto:
    photo = s.get(HpPhoto, photo_id)
    link = s.get(HpEventPhoto, photo_id)
    if photo is None or (photo.post_id is None and link is None):
        raise NotFound()
    if link is not None:
        _own(s, scope, HpEvent, link.event_id, editable=editable)
    else:
        _own(s, scope, HpPost, photo.post_id or 0, editable=editable)
    return photo


@command("homepage_coach_photo_update", "Change caption, \"nobody on it\" or the people on a photo of an own draft "
         "post or date.", input=CoachPhotoUpdate, output=PhotoOut, method="POST",
         path="/public/homepage/coach/photo/update", access="link", tag=TAG)
def homepage_coach_photo_update(ctx: Context, p: CoachPhotoUpdate) -> PhotoOut:
    s = ctx.session
    scope = resolve(ctx, p)
    photo = _own_photo(s, scope, p.id)
    for name in ("caption", "alt", "no_people"):
        if (value := getattr(p, name)) is not None:
            setattr(photo, name, value)
    if p.member_ids is not None:
        groups, members = _scope_people(s, scope)
        # people tagged by an editor may stay even outside the coach's groups
        members |= {t.member_id for t in content.tags_of(s, photo) if t.member_id}
        content.set_tags(s, photo, p.member_ids, p.group_ids, allowed_groups=groups, allowed_members=members)
    if p.drop_unknown:
        content.drop_unknown_tags(s, photo)
    content.touch_owner(s, photo)
    s.flush()
    return content.photo_outs(s, [photo], None)[0]


@command("homepage_coach_photo_delete", "Delete a photo of an own draft post or date.", input=CoachItemIn, output=Ok,
         method="POST", path="/public/homepage/coach/photo/delete", access="link", tag=TAG)
def homepage_coach_photo_delete(ctx: Context, p: CoachItemIn) -> Ok:
    scope = resolve(ctx, p)
    content.delete_photo(ctx.session, _own_photo(ctx.session, scope, p.id))
    return Ok()


class CoachPhotoFileIn(CoachItemIn):
    size: Literal["thumb", "large"] = "thumb"


@command("homepage_coach_photo_file", "A photo of an own post or date (the page shows it with the token).",
         input=CoachPhotoFileIn, output=None, method="POST", path="/public/homepage/coach/photo/file",
         access="link", tag=TAG, write=False, audit=True)
def homepage_coach_photo_file(ctx: Context, p: CoachPhotoFileIn) -> FileResult:
    scope = resolve(ctx, p)
    f = content.photo_file(ctx.session, _own_photo(ctx.session, scope, p.id, editable=False), p.size)
    return FileResult(b"", f.media_type, f.sha256[:16], load=content.file_loader(f))


class CoachPeopleIn(CoachIn):
    q: Annotated[str, StringConstraints(max_length=100)] = ""


@command("homepage_coach_people", "Search as you type for tagging photos: members of the groups of the coach's "
         "departments (names only, and whether they agreed to photos on the website).", input=CoachPeopleIn,
         output=people.People, method="POST", path="/public/homepage/coach/people", access="link", tag=TAG,
         write=False, audit=True)
def homepage_coach_people(ctx: Context, p: CoachPeopleIn) -> people.People:
    scope = resolve(ctx, p)
    groups, _ = _scope_people(ctx.session, scope)
    return people.search(ctx.session, p.q, 10, groups)


class CoachPreviewIn(CoachIn):
    text: content.Body


@command("homepage_coach_preview", "Markdown as the website shows it (photos as their text).", input=CoachPreviewIn,
         output=Html, method="POST", path="/public/homepage/coach/preview", access="link", tag=TAG, write=False)
def homepage_coach_preview(ctx: Context, p: CoachPreviewIn) -> Html:
    resolve(ctx, p)
    return Html(html=render(p.text))


