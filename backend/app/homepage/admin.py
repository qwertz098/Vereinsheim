"""The editors' commands (administration, tag "homepage": the role "Homepage" gets them through its right).
Pages in two levels, the calendar, the blog, photos with their tags, the review queue for coaches' contributions,
redirects of old addresses, previews."""

from datetime import date
from typing import Annotated, Literal

from pydantic import Field, StringConstraints
from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from .. import modules
from ..commands import CommandError, Context, FileResult, NotFound, command
from ..dates import today
from ..models import Department, SportGroup
from ..schemas import ById, Empty, In, Ok, Out
from . import consent, content, paths, people, topics
from .content import (
    Body,
    Caption,
    EventFields,
    EventOut,
    Kind,
    PhotoOut,
    PhotoUpload,
    PostFields,
    PostOut,
    Slug,
    Status,
    Summary,
    Title,
    stamp,
)
from .markdown import photo_ids, render
from .models import HpEvent, HpEventPhoto, HpPage, HpPhoto, HpPost, HpRedirect

MODULE = "homepage"
TAG = "homepage"
PageKind = Literal["home", "department", "page", "calendar", "blog"]


def _require(ctx: Context) -> Session:
    modules.require(ctx, MODULE)
    return ctx.session


# --- overview --------------------------------------------------------------------------------------------------------

class Overview(Out):
    pages: int
    pages_published: int
    events_upcoming: int
    posts: int
    review_posts: list[PostOut]  # coaches' contributions waiting for the editors
    review_events: list[EventOut]
    photos_blocked: int  # photos of published posts and dates that cannot be shown (consent or tags missing)
    photos_topic_ok: bool  # the consent topic for photos on the website is chosen and asked
    contact_topic_ok: bool
    has_calendar_page: bool
    has_blog_page: bool


@command("homepage_overview", "The website at a glance: counts, contributions waiting for review, blocked photos, "
         "missing settings.", input=Empty, output=Overview, method="GET", path="/homepage/overview", tag=TAG)
def homepage_overview(ctx: Context, _: Empty) -> Overview:
    s = _require(ctx)
    posts = list(s.scalars(select(HpPost).where(HpPost.status == "review").order_by(HpPost.updated_at)))
    events = list(s.scalars(select(HpEvent).where(HpEvent.status == "review").order_by(HpEvent.updated_at)))
    shown = list(s.scalars(select(HpPhoto).where(or_(
        HpPhoto.post_id.in_(select(HpPost.id).where(HpPost.status == "published")),
        HpPhoto.id.in_(select(HpEventPhoto.photo_id).join(HpEvent, HpEvent.id == HpEventPhoto.event_id)
                       .where(HpEvent.status == "published"))))))
    kinds = set(s.scalars(select(HpPage.kind)))
    return Overview(
        pages=s.scalar(select(func.count()).select_from(HpPage)) or 0,
        pages_published=s.scalar(select(func.count()).select_from(HpPage).where(HpPage.status == "published")) or 0,
        events_upcoming=s.scalar(select(func.count()).select_from(HpEvent)
                                 .where(func.coalesce(HpEvent.end_date, HpEvent.start_date)
                                        >= today().isoformat())) or 0,
        posts=s.scalar(select(func.count()).select_from(HpPost)) or 0,
        review_posts=content.post_outs(s, posts), review_events=content.event_outs(s, events),
        photos_blocked=sum(1 for v in consent.verdicts(s, shown).values() if not v.public),
        photos_topic_ok=topics.photos_topic(s) is not None, contact_topic_ok=topics.contact_topic(s) is not None,
        has_calendar_page="calendar" in kinds, has_blog_page="blog" in kinds)


class StatusIn(In):
    kind: Kind
    id: int
    status: Status
    updated_at: str  # the version the decision was made on (else 409: someone changed it meanwhile)
    note: Annotated[str, StringConstraints(max_length=1000)] = ""  # with "draft": why it goes back to the coach


@command("homepage_status_set", "Publish, send back for changes (draft, with a note for the coach) or take off "
         "the website (draft) a page, date or post, as last seen (`updated_at`).", input=StatusIn, output=Ok,
         method="POST", path="/homepage/status", tag=TAG)
def homepage_status_set(ctx: Context, p: StatusIn) -> Ok:
    s = _require(ctx)
    model = {"page": HpPage, "event": HpEvent, "post": HpPost}[p.kind]
    row: HpPage | HpEvent | HpPost | None = s.get(model, p.id)  # type: ignore[assignment]
    if row is None:
        raise NotFound()
    content.check_version(row, p.updated_at)
    content.set_status(s, row, p.status, p.note)
    ctx.audit_target = f"{p.kind}:{p.id}"
    return Ok()


class PreviewIn(In):
    text: Body


class Html(Out):
    html: str


@command("homepage_preview", "Markdown as the website shows it (all photos visible, through the administration).",
         input=PreviewIn, output=Html, method="POST", path="/homepage/preview", tag=TAG, write=False, audit=False)
def homepage_preview(ctx: Context, p: PreviewIn) -> Html:
    s = _require(ctx)
    known = set(s.scalars(select(HpPhoto.id).where(HpPhoto.id.in_(photo_ids(p.text)))))
    return Html(html=render(p.text, lambda i: content.admin_photo_url(i, "large") if i in known else None))


# --- pages -----------------------------------------------------------------------------------------------------------

class PageOut(Out):
    id: int
    kind: PageKind
    slug: str
    path: str  # the address on the website ("" = the start page)
    code: str  # the permanent short link /p/<code>
    department_id: int | None
    department_name: str
    group_id: int | None
    parent_id: int | None
    title: str
    summary: str
    body: str
    photo_id: int | None
    in_menu: bool
    in_footer: bool
    show_blog: bool
    sort: int
    status: Status
    updated_at: str
    published_at: str | None


class GroupRef(Out):
    id: int
    name: str
    department_id: int | None


class PageList(Out):
    items: list[PageOut]  # top-level pages each followed by their sub-pages, in menu order
    departments_without_page: list[content.DepartmentRef]
    groups_without_page: list[GroupRef]


def _page_out(p: HpPage, names: dict[int, str], idx: paths.Index) -> PageOut:
    return PageOut(id=p.id, kind=p.kind, slug=p.slug, path=idx.path(p) or "",
                   code=p.code, department_id=p.department_id,
                   department_name=names.get(p.department_id, "") if p.department_id else "",
                   group_id=p.group_id, parent_id=p.parent_id, title=p.title, summary=p.summary, body=p.body,
                   photo_id=p.photo_id, in_menu=p.in_menu, in_footer=p.in_footer, show_blog=p.show_blog,
                   sort=p.sort, status=p.status,
                   updated_at=p.updated_at, published_at=p.published_at)


def tree(pages: list[HpPage]) -> list[HpPage]:
    """Pages in menu order: the start page, then each top-level page followed by its sub-pages. A page whose parent
    is not in the list stands on its own."""
    def key(p: HpPage) -> tuple[bool, int, str]:
        return (p.kind != "home", p.sort, p.title.lower())

    ids = {p.id for p in pages}
    children: dict[int, list[HpPage]] = {}
    for p in pages:
        if p.parent_id is not None and p.parent_id in ids:
            children.setdefault(p.parent_id, []).append(p)
    out = []
    for top in sorted((p for p in pages if p.parent_id is None or p.parent_id not in ids), key=key):
        out.append(top)
        out.extend(sorted(children.get(top.id, []), key=key))
    return out


@command("homepage_page_list", "Every page of the website in menu order (two levels), and the departments and "
         "groups that have no page yet.", input=Empty, output=PageList, method="GET", path="/homepage/pages",
         tag=TAG)
def homepage_page_list(ctx: Context, _: Empty) -> PageList:
    s = _require(ctx)
    names = content.department_names(s)
    idx = paths.Index(s)
    pages = tree(list(idx.pages.values()))
    with_page = {p.department_id for p in pages if p.department_id}
    groups_with_page = {p.group_id for p in pages if p.group_id}
    return PageList(
        items=[_page_out(p, names, idx) for p in pages],
        departments_without_page=[content.DepartmentRef(id=d.id, name=d.name) for d in s.scalars(
            select(Department).order_by(Department.sort, Department.name.collate("vh_fold"))) if d.id not in with_page],
        groups_without_page=[GroupRef(id=g.id, name=g.name, department_id=g.department_id) for g in s.scalars(
            select(SportGroup).order_by(SportGroup.sort, SportGroup.name.collate("vh_fold")))
            if g.id not in groups_with_page])


class PageIn(In):
    id: int | None = None  # left out: a new page
    updated_at: str | None = None  # the version edited (a page changed meanwhile: 409)
    kind: PageKind = "page"  # only for a new page; start page, calendar and blog page exist once each
    department_id: int | None = None  # for kind "department"
    group_id: int | None = None  # a group's page (kind "page"); placed below its department's page by default
    parent_id: int | None = None  # a top-level page this page is below (two levels only)
    show_blog: bool | None = None  # show posts below the content (default: on for department and group pages)
    title: Title
    slug: Slug | None = None  # its part of the address; left out: made from the title (unique among siblings)
    summary: Summary = ""  # one or two sentences: search engines and link previews show it
    body: Body = ""
    photo_id: int | None = None  # the page's picture
    in_menu: bool = True
    in_footer: bool = False  # in the footer line (imprint, privacy)
    sort: int = 0


def _place(idx: paths.Index, page: HpPage, parent_id: int | None) -> None:
    """Put a page below a top-level page, or at the top (None). Two levels only; the start page stays on top."""
    if parent_id is not None:
        parent = idx.pages.get(parent_id)
        if parent is None or parent.id == page.id or parent.parent_id is not None or parent.kind == "home" \
                or page.kind == "home":
            raise CommandError("hp_bad_parent", 400)
        if page.id is not None and any(p.parent_id == page.id for p in idx.pages.values()):
            raise CommandError("hp_bad_parent", 400)
    page.parent_id = parent_id


@command("homepage_page_save", "Add or change a page. Saving does not change whether it is published; a page that "
         "gets a new address keeps answering at the old one (redirect).", input=PageIn, output=PageOut,
         method="POST", path="/homepage/pages", tag=TAG)
def homepage_page_save(ctx: Context, p: PageIn) -> PageOut:
    s = _require(ctx)
    idx = paths.Index(s)
    page = idx.pages.get(p.id) if p.id else HpPage(kind=p.kind, slug="", title=p.title, code=paths.new_code(s))
    if page is None:
        raise NotFound()
    if p.id is not None:
        content.check_version(page, p.updated_at)
    before = paths.addresses(s, idx, page) if p.id else {}  # the page and everything below it, as now
    old_parent = page.parent_id
    with s.no_autoflush:
        if p.id is None:
            if p.kind in ("home", "calendar", "blog") and p.kind in idx.special:
                raise CommandError("hp_page_exists", 409)
            if p.kind == "department":
                content.check_department(s, p.department_id)
                if p.department_id is None:
                    raise CommandError("hp_unknown_department", 400, "")
                if p.department_id in idx.by_department:
                    raise CommandError("hp_department_page_exists", 409)
                page.department_id = p.department_id
            if p.group_id is not None:
                if s.get(SportGroup, p.group_id) is None:
                    raise CommandError("hp_unknown_group", 400, p.group_id)
                if any(x.group_id == p.group_id for x in idx.pages.values()):
                    raise CommandError("hp_department_page_exists", 409)
                page.group_id = p.group_id
        if p.photo_id is not None and s.get(HpPhoto, p.photo_id) is None:
            raise CommandError("hp_unknown_photo", 400, p.photo_id)
        parent_id = p.parent_id
        if p.id is None and page.group_id is not None and "parent_id" not in p.model_fields_set:
            group = s.get(SportGroup, page.group_id)
            parent = idx.by_department.get(group.department_id) if group and group.department_id else None
            parent_id = parent.id if parent is not None and parent.parent_id is None else None
        if page.kind != "home":
            _place(idx, page, parent_id)
        if p.show_blog is not None:
            page.show_blog = p.show_blog
        elif p.id is None:
            page.show_blog = page.kind == "department" or page.group_id is not None
        if page.kind == "home":
            page.slug = ""
        elif p.slug:
            paths.check_slug(s, idx, idx.pages.get(page.parent_id or 0), p.slug, ("page", page.id))
            page.slug = p.slug
        elif not page.slug or page.parent_id != old_parent:
            page.slug = paths.free_slug(s, idx, idx.pages.get(page.parent_id or 0),
                                        page.slug or content.slugify(p.title), ("page", page.id))
        page.title, page.summary, page.body, page.photo_id = p.title, p.summary, p.body, p.photo_id
        page.in_menu, page.in_footer, page.sort = p.in_menu, p.in_footer, p.sort
        page.updated_at = stamp()
    s.add(page)
    s.flush()
    # every old address of the page and of what is below it leads on, one by one (a page that later takes the
    # page's old address does not cut off the redirects of its posts)
    paths.remember_all(s, before)
    return _page_out(page, content.department_names(s), paths.Index(s))


class OrderIn(In):
    ids: list[int] = Field(min_length=1, max_length=500)  # pages of one level, in the wanted order


@command("homepage_page_order", "Put pages of one level in this order (menu order).", input=OrderIn, output=Ok,
         method="POST", path="/homepage/pages/order", tag=TAG)
def homepage_page_order(ctx: Context, p: OrderIn) -> Ok:
    s = _require(ctx)
    pages = {x.id: x for x in s.scalars(select(HpPage).where(HpPage.id.in_(p.ids)))}
    if len(pages) != len(set(p.ids)) or len({x.parent_id for x in pages.values()}) > 1:
        raise CommandError("hp_bad_parent", 400)
    for n, pid in enumerate(p.ids, start=1):
        pages[pid].sort = n * 10
    return Ok()


@command("homepage_page_delete", "Delete a page (a page with sub-pages: move or delete those first). Posts stay; "
         "its old addresses answer \"not found\".", input=ById, output=Ok, method="DELETE",
         path="/homepage/pages/{id}", tag=TAG)
def homepage_page_delete(ctx: Context, p: ById) -> Ok:
    s = _require(ctx)
    page = s.get(HpPage, p.id)
    if page is None:
        raise NotFound()
    if s.scalar(select(HpPage.id).where(HpPage.parent_id == page.id).limit(1)):
        raise CommandError("hp_page_has_children", 409)
    idx = paths.Index(s)
    before = {k: v for k, v in paths.addresses(s, idx, page).items() if k[0] != "page"}
    paths.forget(s, "page", page.id)
    for post in s.scalars(select(HpPost).where(HpPost.page_id == page.id)):
        post.page_id = None  # its department's page, else the blog page
    s.delete(page)
    s.flush()
    paths.remember_all(s, before)  # its posts keep their old addresses as redirects to where they are now
    return Ok()


class RedirectOut(Out):
    id: int
    path: str  # the old address
    to: str | None  # where it leads now (None: to nothing published)
    target_kind: str
    target_id: int
    created_at: str


class Redirects(Out):
    items: list[RedirectOut]


@command("homepage_redirects", "Old addresses that lead to where pages, posts and dates are now.", input=Empty,
         output=Redirects, method="GET", path="/homepage/redirects", tag=TAG)
def homepage_redirects(ctx: Context, _: Empty) -> Redirects:
    s = _require(ctx)
    idx = paths.Index(s)
    return Redirects(items=[RedirectOut(id=r.id, path=r.path, to=idx.path_of(s, r.target_kind, r.target_id),
                                        target_kind=r.target_kind, target_id=r.target_id, created_at=r.created_at)
                            for r in s.scalars(select(HpRedirect).order_by(HpRedirect.path))])


@command("homepage_redirect_delete", "Stop an old address from leading on (it answers \"not found\" then).",
         input=ById, output=Ok, method="DELETE", path="/homepage/redirects/{id}", tag=TAG)
def homepage_redirect_delete(ctx: Context, p: ById) -> Ok:
    s = _require(ctx)
    row = s.get(HpRedirect, p.id)
    if row is None:
        raise NotFound()
    s.delete(row)
    return Ok()


# --- calendar --------------------------------------------------------------------------------------------------------

class EventQuery(In):
    start: date | None = None  # from this day (default: 1 January of this year)
    end: date | None = None  # to this day (default: 31 December of next year)
    department_id: int | None = None
    status: Status | None = None


class EventList(Out):
    items: list[EventOut]


@command("homepage_event_list", "Dates of the calendar in a period (at most 1000), the earliest first.",
         input=EventQuery, output=EventList, method="GET", path="/homepage/events", tag=TAG)
def homepage_event_list(ctx: Context, p: EventQuery) -> EventList:
    s = _require(ctx)
    year = today().year
    start = (p.start or date(year, 1, 1)).isoformat()
    end = (p.end or date(year + 1, 12, 31)).isoformat()
    query = select(HpEvent).where(HpEvent.start_date <= end,
                                  func.coalesce(HpEvent.end_date, HpEvent.start_date) >= start)
    if p.department_id is not None:
        query = query.where(HpEvent.department_id == p.department_id)
    if p.status is not None:
        query = query.where(HpEvent.status == p.status)
    rows = list(s.scalars(query.order_by(HpEvent.start_date, func.coalesce(HpEvent.start_time, ""), HpEvent.id)
                          .limit(1000)))
    return EventList(items=content.event_outs(s, rows))


class EventDetail(EventOut):
    photos: list[PhotoOut]


def event_detail(s: Session, event: HpEvent, member_id: int | None = None, admin: bool = True) -> EventDetail:
    base = content.event_outs(s, [event], member_id)[0]
    return EventDetail(**base.model_dump(), photos=content.photo_outs(
        s, content.event_photos(s, event.id), content.admin_photo_url if admin else None))


def _event(s: Session, event_id: int) -> HpEvent:
    event = s.get(HpEvent, event_id)
    if event is None:
        raise NotFound()
    return event


@command("homepage_event_get", "One date with its attachments and photos and, per photo, whether it may be shown (and "
         "why not).", input=ById, output=EventDetail, method="GET", path="/homepage/events/{id}", tag=TAG)
def homepage_event_get(ctx: Context, p: ById) -> EventDetail:
    s = _require(ctx)
    return event_detail(s, _event(s, p.id))


class EventIn(EventFields):
    id: int | None = None  # left out: a new date
    updated_at: str | None = None  # the version edited
    publish: bool = False  # publish at once (else it stays as it is; new ones are drafts)


@command("homepage_event_save", "Add or change a date in the calendar.", input=EventIn, output=EventDetail,
         method="POST", path="/homepage/events", tag=TAG)
def homepage_event_save(ctx: Context, p: EventIn) -> EventDetail:
    s = _require(ctx)
    event = s.get(HpEvent, p.id) if p.id else HpEvent(author=ctx.actor, slug="", code="")
    if event is None:
        raise NotFound()
    if p.id is not None:
        content.check_version(event, p.updated_at)
    content.apply_event(s, event, p)
    if p.publish:
        content.set_status(s, event, "published")
    s.flush()
    return event_detail(s, event)


@command("homepage_event_delete", "Delete a date with its attachments and photos (posts about it stay).", input=ById,
         output=Ok, method="DELETE", path="/homepage/events/{id}", tag=TAG)
def homepage_event_delete(ctx: Context, p: ById) -> Ok:
    s = _require(ctx)
    content.delete_event(s, _event(s, p.id))
    return Ok()


class AttachmentAdd(content.AttachmentFields):
    id: int  # the date


@command("homepage_event_attachment_add", "Attach a file to a date (PDF as it is, a picture made anew without "
         "metadata; at most 5 MB, ten per date).", input=AttachmentAdd, output=EventDetail, method="POST",
         path="/homepage/events/{id}/attachments", tag=TAG)
def homepage_event_attachment_add(ctx: Context, p: AttachmentAdd) -> EventDetail:
    s = _require(ctx)
    event = _event(s, p.id)
    content.add_attachment(s, event, p)
    return event_detail(s, event)


class AttachmentRef(In):
    id: int  # the date
    attachment_id: int


@command("homepage_event_attachment_delete", "Remove an attachment of a date (and its file).", input=AttachmentRef,
         output=EventDetail, method="DELETE", path="/homepage/events/{id}/attachments/{attachment_id}", tag=TAG)
def homepage_event_attachment_delete(ctx: Context, p: AttachmentRef) -> EventDetail:
    s = _require(ctx)
    event = _event(s, p.id)
    content.delete_attachment(s, event, p.attachment_id)
    return event_detail(s, event)


@command("homepage_event_attachment", "An attachment of a date (administration: also unpublished ones).",
         input=AttachmentRef, output=None, method="GET", path="/homepage/events/{id}/attachments/{attachment_id}",
         tag=TAG)
def homepage_event_attachment(ctx: Context, p: AttachmentRef) -> FileResult:
    s = _require(ctx)
    f = content.event_file(s, s.get(HpEvent, p.id), p.attachment_id)
    return FileResult(b"", f.media_type, f.sha256[:16], filename=f.name, load=content.file_loader(f))


# --- blog ------------------------------------------------------------------------------------------------------------

class PostQuery(In):
    status: Status | None = None
    department_id: int | None = None
    limit: int = Field(default=50, ge=1, le=500)
    offset: int = Field(default=0, ge=0)


class PostList(Out):
    items: list[PostOut]
    total: int


@command("homepage_post_list", "Blog posts, the newest first.", input=PostQuery, output=PostList, method="GET",
         path="/homepage/posts", tag=TAG)
def homepage_post_list(ctx: Context, p: PostQuery) -> PostList:
    s = _require(ctx)
    query = select(HpPost)
    if p.status is not None:
        query = query.where(HpPost.status == p.status)
    if p.department_id is not None:
        query = query.where(HpPost.department_id == p.department_id)
    total = s.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = list(s.scalars(query.order_by(HpPost.post_date.desc(), HpPost.id.desc()).limit(p.limit)
                          .offset(p.offset)))
    return PostList(items=content.post_outs(s, rows), total=total)


class PostDetail(PostOut):
    photos: list[PhotoOut]


def post_detail(s: Session, post: HpPost, member_id: int | None = None, admin: bool = True) -> PostDetail:
    photos = list(s.scalars(select(HpPhoto).where(HpPhoto.post_id == post.id).order_by(HpPhoto.sort, HpPhoto.id)))
    base = content.post_outs(s, [post], member_id)[0]
    return PostDetail(**base.model_dump(),
                      photos=content.photo_outs(s, photos, content.admin_photo_url if admin else None))


@command("homepage_post_get", "One blog post with its photos and, per photo, whether it may be shown (and why "
         "not).", input=ById, output=PostDetail, method="GET", path="/homepage/posts/{id}", tag=TAG)
def homepage_post_get(ctx: Context, p: ById) -> PostDetail:
    s = _require(ctx)
    post = s.get(HpPost, p.id)
    if post is None:
        raise NotFound()
    return post_detail(s, post)


class PostIn(PostFields):
    id: int | None = None
    updated_at: str | None = None  # the version edited
    publish: bool = False


@command("homepage_post_save", "Add or change a blog post.", input=PostIn, output=PostDetail, method="POST",
         path="/homepage/posts", tag=TAG)
def homepage_post_save(ctx: Context, p: PostIn) -> PostDetail:
    s = _require(ctx)
    post = s.get(HpPost, p.id) if p.id else HpPost(author=ctx.actor, slug="", code="")
    if post is None:
        raise NotFound()
    if p.id is not None:
        content.check_version(post, p.updated_at)
    content.apply_post(s, post, p, today())
    if p.publish:
        content.set_status(s, post, "published")
    s.flush()
    return post_detail(s, post)


@command("homepage_post_delete", "Delete a blog post with its photos.", input=ById, output=Ok, method="DELETE",
         path="/homepage/posts/{id}", tag=TAG)
def homepage_post_delete(ctx: Context, p: ById) -> Ok:
    s = _require(ctx)
    post = s.get(HpPost, p.id)
    if post is None:
        raise NotFound()
    content.delete_post(s, post)
    return Ok()


# --- photos ----------------------------------------------------------------------------------------------------------

class PhotoQuery(In):
    post_id: int | None = None  # the photos of one post
    loose: bool = False  # only photos without a post or date (start pictures, page pictures)
    blocked: bool = False  # only photos in posts and dates that the people on them do not allow
    limit: int = Field(default=100, ge=1, le=500)
    offset: int = Field(default=0, ge=0)


class PhotoList(Out):
    items: list[PhotoOut]
    total: int


@command("homepage_photo_list", "Photos of the website with their tags, whether the people on them allow them and "
         "whether published content shows them.", input=PhotoQuery, output=PhotoList, method="GET",
         path="/homepage/photos", tag=TAG)
def homepage_photo_list(ctx: Context, p: PhotoQuery) -> PhotoList:
    s = _require(ctx)
    query = select(HpPhoto)
    of_dates = select(HpEventPhoto.photo_id)
    if p.post_id is not None:
        query = query.where(HpPhoto.post_id == p.post_id)
    elif p.loose:
        query = query.where(HpPhoto.post_id.is_(None), HpPhoto.id.not_in(of_dates))
    elif p.blocked:
        query = query.where(or_(HpPhoto.post_id.is_not(None), HpPhoto.id.in_(of_dates)))
    query = query.order_by(HpPhoto.id.desc())
    if p.blocked:  # needs the consent check of every candidate; one batch
        candidates = list(s.scalars(query))
        verdicts = consent.verdicts(s, candidates)
        rows = [x for x in candidates if not verdicts[x.id].public]
        return PhotoList(items=content.photo_outs(s, rows[p.offset:p.offset + p.limit], content.admin_photo_url),
                         total=len(rows))
    total = s.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = list(s.scalars(query.limit(p.limit).offset(p.offset)))
    return PhotoList(items=content.photo_outs(s, rows, content.admin_photo_url), total=total)


@command("homepage_photo_upload", "Upload a photo (made anew on the server: at most 2600 pixels, without metadata, "
         "with a thumbnail) and tag the people on it: members, or today's members of a group.",
         input=PhotoUpload, output=PhotoOut, method="POST", path="/homepage/photos", tag=TAG)
def homepage_photo_upload(ctx: Context, p: PhotoUpload) -> PhotoOut:
    s = _require(ctx)
    if (p.post_id is not None and s.get(HpPost, p.post_id) is None) or (p.post_id and p.event_id):
        raise NotFound()
    if p.event_id is not None:
        _event(s, p.event_id)
    photo = content.add_photo(s, p, ctx.actor, None)
    return content.photo_outs(s, [photo], content.admin_photo_url)[0]


class PhotoUpdate(In):
    id: int
    caption: Caption | None = None
    alt: Caption | None = None
    no_people: bool | None = None
    sort: int | None = None
    post_id: int | None = None  # move it to a post; null: out of the post (with `set_post`)
    set_post: bool = False
    member_ids: list[int] | None = Field(default=None, max_length=500)  # given: the people on it, replacing the tags
    group_ids: list[int] = Field(default_factory=list, max_length=50)  # with member_ids: add these groups' members
    drop_unknown: bool = False  # remove tags of deleted members


@command("homepage_photo_update", "Change a photo's caption, description, \"nobody on it\", position, post or the "
         "people tagged on it.", input=PhotoUpdate, output=PhotoOut, method="PATCH", path="/homepage/photos/{id}",
         tag=TAG)
def homepage_photo_update(ctx: Context, p: PhotoUpdate) -> PhotoOut:
    s = _require(ctx)
    photo = s.get(HpPhoto, p.id)
    if photo is None:
        raise NotFound()
    for name in ("caption", "alt", "no_people", "sort"):
        if (value := getattr(p, name)) is not None:
            setattr(photo, name, value)
    if p.set_post:
        if p.post_id is not None and s.get(HpPost, p.post_id) is None:
            raise NotFound()
        content.touch_post(s, photo.post_id)
        photo.post_id = p.post_id
        s.execute(delete(HpEventPhoto).where(HpEventPhoto.photo_id == photo.id))
    if p.member_ids is not None:
        content.set_tags(s, photo, p.member_ids, p.group_ids)
    if p.drop_unknown:
        content.drop_unknown_tags(s, photo)
    content.touch_owner(s, photo)
    s.flush()
    return content.photo_outs(s, [photo], content.admin_photo_url)[0]


@command("homepage_photo_delete", "Delete a photo and its files.", input=ById, output=Ok, method="DELETE",
         path="/homepage/photos/{id}", tag=TAG)
def homepage_photo_delete(ctx: Context, p: ById) -> Ok:
    s = _require(ctx)
    photo = s.get(HpPhoto, p.id)
    if photo is None:
        raise NotFound()
    content.delete_photo(s, photo)
    return Ok()


class PhotoFileIn(In):
    id: int
    size: Literal["thumb", "large"] = "large"


@command("homepage_photo_file", "A photo as a picture, whether or not it may be public (administration only).",
         input=PhotoFileIn, output=None, method="GET", path="/homepage/photos/{id}/file", tag=TAG)
def homepage_photo_file(ctx: Context, p: PhotoFileIn) -> FileResult:
    s = _require(ctx)
    photo = s.get(HpPhoto, p.id)
    if photo is None:
        raise NotFound()
    f = content.photo_file(s, photo, p.size)
    return FileResult(b"", f.media_type, f.sha256[:16], load=content.file_loader(f),
                      headers={"Cache-Control": "private, max-age=600"})


# --- people and structure --------------------------------------------------------------------------------------------

class PeopleQuery(In):
    q: Annotated[str, StringConstraints(max_length=100)] = ""
    limit: int = Field(default=10, ge=1, le=50)


@command("homepage_people", "Search as you type for tagging photos and contacts of dates: today's members (name, "
         "groups, whether they agreed to photos on the website).", input=PeopleQuery, output=people.People,
         method="GET", path="/homepage/people", tag=TAG)
def homepage_people(ctx: Context, p: PeopleQuery) -> people.People:
    return people.search(_require(ctx), p.q, p.limit)


class GroupChoice(GroupRef):
    department_name: str
    members: int  # today's members (participants, coaches, helpers)


class Structure(Out):
    departments: list[content.DepartmentRef]
    groups: list[GroupChoice]


@command("homepage_structure", "Departments and groups by name, for choosing them on pages, dates, posts and "
         "photos.", input=Empty, output=Structure, method="GET", path="/homepage/structure", tag=TAG)
def homepage_structure(ctx: Context, _: Empty) -> Structure:
    s = _require(ctx)
    names = content.department_names(s)
    sizes = people.group_sizes(s)
    return Structure(
        departments=[content.DepartmentRef(id=d.id, name=d.name) for d in s.scalars(
            select(Department).order_by(Department.sort, Department.name.collate("vh_fold")))],
        groups=[GroupChoice(id=g.id, name=g.name, department_id=g.department_id,
                            department_name=names.get(g.department_id, "") if g.department_id else "",
                            members=sizes.get(g.id, 0))
                for g in s.scalars(select(SportGroup).order_by(SportGroup.sort, SportGroup.name.collate("vh_fold")))])
