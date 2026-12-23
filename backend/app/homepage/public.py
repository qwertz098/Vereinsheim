"""What strangers see of the website: only published pages, posts and public dates, and only photos that published
content uses and everybody on them allows (`paths.shown_ids`). Addresses come from the page structure
(`paths.resolve`). Everything here is under /public/homepage/ (the public site passes only /api/v1/public/*); the
answers may be kept by browsers for a minute (photos: ten minutes, by the browser only)."""

import hashlib
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Annotated, Literal
from urllib.parse import quote, urlsplit

from pydantic import Field, StringConstraints
from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from .. import modules
from .. import settings as club_settings
from ..commands import Context, FileResult, NotFound, command
from ..config import settings
from ..dates import today
from ..models import Department, Member
from ..schemas import Empty, In, Out
from . import consent, content, design, ics, paths
from .admin import TAG, tree
from .markdown import PhotoSrc, photo_ids, render, without_photos
from .models import HpEvent, HpPage, HpPhoto, HpPost, HpPostPage

CACHE = 60
PHOTO_CACHE = {"Cache-Control": "private, max-age=600",  # a withdrawn consent reaches browsers within ten minutes
               "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox"}
BLOG_PAGE = 10
MAX_EVENTS = 500


def _require(ctx: Context) -> Session:
    """The public website answers 404 while the module is off, like any address that is not there (as the mail
    module's autoconfig does): strangers learn nothing from it."""
    if not modules.enabled(ctx.session).get("homepage", False):
        raise NotFound()
    return ctx.session


def photo_url(photo: HpPhoto, size: str) -> str:
    return f"/api/v1/public/homepage/photos/{photo.id}?size={size}"


class PublicPhoto(Out):
    id: int
    url: str
    thumb_url: str
    width: int
    height: int
    caption: str
    alt: str


def _photo(p: HpPhoto) -> PublicPhoto:
    return PublicPhoto(id=p.id, url=photo_url(p, "large"), thumb_url=photo_url(p, "thumb"), width=p.width,
                       height=p.height, caption=p.caption, alt=p.alt or p.caption)


@dataclass
class Shown:
    """The photos that may be shown, looked up once for everything one answer renders."""

    photos: dict[int, HpPhoto]

    @classmethod
    def of(cls, s: Session, ids: set[int]) -> "Shown":
        ok = paths.shown_ids(s, ids)
        return cls({p.id: p for p in s.scalars(select(HpPhoto).where(HpPhoto.id.in_(ok)))} if ok else {})

    def src(self, photo_id: int) -> str | None:
        p = self.photos.get(photo_id)
        return photo_url(p, "large") if p else None

    def photo(self, photo_id: int | None) -> PublicPhoto | None:
        p = self.photos.get(photo_id) if photo_id else None
        return _photo(p) if p else None

    def html(self, text: str) -> str:
        return render(text, self.src)


# --- the frame: menu, footer, look -----------------------------------------------------------------------------------

class PageLink(Out):
    kind: str
    path: str
    title: str


class MenuItem(PageLink):
    children: list[PageLink] = Field(default_factory=list)  # sub-pages (the second level)


class Site(Out):
    layout: str
    heading_font: str
    body_font: str
    css_url: str  # "" without own CSS
    description: str
    menu: list[MenuItem]  # two levels
    footer: list[PageLink]
    calendar_path: str | None  # the calendar page, if published
    blog_path: str | None


def _link(idx: paths.Index, p: HpPage) -> PageLink:
    return PageLink(kind=p.kind, path=idx.path(p) or "", title=p.title)


def _published(idx: paths.Index, kind: str) -> HpPage | None:
    page = idx.special.get(kind)
    return page if page is not None and page.status == "published" else None


@command("homepage_site", "The website's frame: layout, fonts, own CSS, the menu (two levels) and footer links.",
         input=Empty, output=Site, method="GET", path="/public/homepage/site", access="public", tag=TAG,
         cache=CACHE)
def homepage_site(ctx: Context, _: Empty) -> Site:
    s = _require(ctx)
    d = design.load(s)
    idx = paths.Index(s)
    pages = [p for p in tree([x for x in idx.pages.values() if x.status == "published"]) if p.kind != "home"]
    published = {p.id for p in pages}
    menu: list[MenuItem] = []
    tops: dict[int, MenuItem] = {}
    for p in pages:
        if not p.in_menu:
            continue
        if p.parent_id is None or p.parent_id not in published:
            tops[p.id] = item = MenuItem(**_link(idx, p).model_dump())
            menu.append(item)
        elif p.parent_id in tops:
            tops[p.parent_id].children.append(_link(idx, p))
    calendar, blog = _published(idx, "calendar"), _published(idx, "blog")
    return Site(layout=d.layout, heading_font=d.heading_font, body_font=d.body_font,
                css_url=f"/api/v1/public/homepage/style.css?v={d.css_version}" if d.css_version else "",
                description=d.description, menu=menu, footer=[_link(idx, p) for p in pages if p.in_footer],
                calendar_path=idx.path(calendar) if calendar else None, blog_path=idx.path(blog) if blog else None)


# --- dates -----------------------------------------------------------------------------------------------------------

class DepartmentLink(Out):
    path: str  # "" when the department has no published page
    name: str


class PublicContact(Out):
    name: str
    email: str
    phone: str


class PublicAttachment(Out):
    id: int
    name: str
    url: str


class PublicEvent(Out):
    id: int
    path: str | None  # its address below the calendar page (None without a calendar page)
    short: str  # the permanent short link /p/<code>
    title: str
    start_date: str
    start_time: str | None
    end_date: str | None
    end_time: str | None
    all_day: bool
    place: str
    map_url: str  # a link to the place on OpenStreetMap (a link only: no map is embedded, nothing is loaded)
    html: str
    department: DepartmentLink | None
    contact: PublicContact | None  # a member who agreed to be shown as contact
    contact_text: str  # e.g. the club's function address
    attachments: list[PublicAttachment]
    ics_url: str  # this date alone, to add to one's own calendar


def _public_events() -> Select[HpEvent]:
    return select(HpEvent).where(HpEvent.status == "published", HpEvent.members_only.is_(False))


def _department_link(idx: paths.Index, department_id: int | None,
                     names: dict[int, str]) -> DepartmentLink | None:
    if department_id is None or department_id not in names:
        return None
    page = idx.by_department.get(department_id)
    return DepartmentLink(path=idx.path(page) or "" if page is not None and page.status == "published" else "",
                          name=names[department_id])


def _events(s: Session, start: str, end: str, department_id: int | None, limit: int = MAX_EVENTS) -> list[HpEvent]:
    query = _public_events().where(HpEvent.start_date <= end,
                                   func.coalesce(HpEvent.end_date, HpEvent.start_date) >= start)
    if department_id is not None:
        query = query.where(HpEvent.department_id == department_id)
    query = query.order_by(HpEvent.start_date, func.coalesce(HpEvent.start_time, ""), HpEvent.id)
    return list(s.scalars(query.limit(limit)))


def map_url(place: str) -> str:
    return f"https://www.openstreetmap.org/search?query={quote(place)}" if place.strip() else ""


def contacts(s: Session, rows: list[HpEvent]) -> dict[int, PublicContact]:
    """The contacts of these dates that may be shown: members who agreed to be shown as contact."""
    ids = {e.contact_member_id for e in rows if e.contact_member_id}
    ok = {mid for mid, state in consent.contact_consent(s, ids).items() if state == "yes"}
    # an archived member is no contact on the website any more (the date shows its free text, if any)
    people = {m.id: m for m in s.scalars(select(Member).where(Member.id.in_(ok), Member.archived_on.is_(None)))} \
        if ok else {}
    return {e.id: PublicContact(name=f"{m.first_name} {m.last_name}", email=m.email, phone=m.phone)
            for e in rows if e.contact_member_id and (m := people.get(e.contact_member_id))}


def _attachment_url(event_id: int, attachment_id: int) -> str:
    return f"/api/v1/public/homepage/events/{event_id}/attachments/{attachment_id}"


def _member_src(event_id: int, allowed: set[int]) -> PhotoSrc:
    return lambda photo_id: f"/api/v1/public/my/dates/{event_id}/photos/{photo_id}" if photo_id in allowed else None


def event_outs(s: Session, rows: list[HpEvent], idx: paths.Index | None = None) -> list[PublicEvent]:
    if not rows:
        return []
    idx = idx or paths.Index(s)
    names = content.department_names(s)
    shown = Shown.of(s, {i for e in rows for i in photo_ids(e.body)})
    # dates only for members (the members' area asks for them too) show their photos there, not on the website
    inside = consent.allowed_ids(s, {i for e in rows if e.members_only for i in photo_ids(e.body)})
    who = contacts(s, rows)
    files = content.event_files(s, [e.id for e in rows])
    out = []
    for e in rows:
        html = render(e.body, _member_src(e.id, inside)) if e.members_only else shown.html(e.body)
        out.append(PublicEvent(
            id=e.id, path=idx.event_path(e), short=f"/p/{e.code}", title=e.title, start_date=e.start_date,
            start_time=e.start_time, end_date=e.end_date, end_time=e.end_time, all_day=e.start_time is None,
            place=e.place, map_url=map_url(e.place), html=html,
            department=_department_link(idx, e.department_id, names), contact=who.get(e.id),
            contact_text=e.contact_text,
            attachments=[PublicAttachment(id=f.id, name=f.name, url=_attachment_url(e.id, f.id))
                         for f in files.get(e.id, [])],
            ics_url=f"/api/v1/public/homepage/events/{e.id}/event.ics"))
    return out


SlugPath = Annotated[str, StringConstraints(max_length=200)]


def _department_of(s: Session, page_path: str) -> int:
    """The department of a published department page given by its address."""
    found = paths.resolve(s, page_path)
    if found is None or found.kind != "page" or found.page is None or found.page.department_id is None:
        raise NotFound()
    return found.page.department_id


class EventsQuery(In):
    start: date | None = None  # default: today
    end: date | None = None  # default: a year after the start
    department: SlugPath = ""  # the address of a department's page: only its dates


class PublicEvents(Out):
    items: list[PublicEvent]


@command("homepage_public_events", "Public dates of the calendar in a period (at most two years, 500 dates).",
         input=EventsQuery, output=PublicEvents, method="GET", path="/public/homepage/events", access="public",
         tag=TAG, cache=CACHE)
def homepage_public_events(ctx: Context, p: EventsQuery) -> PublicEvents:
    s = _require(ctx)
    start = p.start or today()
    end = min(p.end or start + timedelta(days=366), start + timedelta(days=731))
    did = _department_of(s, p.department) if p.department else None
    return PublicEvents(items=event_outs(s, _events(s, start.isoformat(), end.isoformat(), did)))


class EventId(In):
    id: int


def _public_event(s: Session, event_id: int) -> HpEvent:
    event = s.scalar(_public_events().where(HpEvent.id == event_id))
    if event is None:
        raise NotFound()
    return event


class AttachmentId(EventId):
    attachment_id: int


@command("homepage_public_event_attachment", "An attachment of a public date (invitation, entry form).",
         input=AttachmentId, output=None, method="GET",
         path="/public/homepage/events/{id}/attachments/{attachment_id}", access="public", tag=TAG)
def homepage_public_event_attachment(ctx: Context, p: AttachmentId) -> FileResult:
    s = _require(ctx)
    f = content.event_file(s, _public_event(s, p.id), p.attachment_id)
    return FileResult(b"", f.media_type, f.sha256[:16], filename=f.name, headers=dict(PHOTO_CACHE),
                      load=content.file_loader(f))


# --- posts -----------------------------------------------------------------------------------------------------------

class PublicPostCard(Out):
    path: str
    title: str
    summary: str
    post_date: str
    department: DepartmentLink | None
    cover: PublicPhoto | None


class PublicPost(PublicPostCard):
    short: str
    page: PageLink | None  # the page it lives under
    html: str
    photos: list[PublicPhoto]
    event: PublicEvent | None


class PublicPosts(Out):
    items: list[PublicPostCard]
    total: int


def _gallery(s: Session, post_ids: list[int]) -> dict[int, list[HpPhoto]]:
    out: dict[int, list[HpPhoto]] = {}
    if post_ids:
        for p in s.scalars(select(HpPhoto).where(HpPhoto.post_id.in_(post_ids)).order_by(HpPhoto.sort, HpPhoto.id)):
            out.setdefault(p.post_id, []).append(p)  # type: ignore[arg-type]
    return out


def _cover(post: HpPost, gallery: dict[int, list[HpPhoto]], shown: Shown) -> PublicPhoto | None:
    if post.cover_photo_id and (c := shown.photo(post.cover_photo_id)):
        return c
    first = next((p for p in gallery.get(post.id, []) if p.id in shown.photos), None)
    return _photo(first) if first else None


def _cards(s: Session, posts: list[HpPost], idx: paths.Index) -> list[PublicPostCard]:
    if not posts:
        return []
    gallery = _gallery(s, [p.id for p in posts])
    shown = Shown.of(s, {p.id for ps in gallery.values() for p in ps} | {p.cover_photo_id or 0 for p in posts})
    names = content.department_names(s)
    return [PublicPostCard(path=idx.post_path(p) or "", title=p.title, summary=p.summary, post_date=p.post_date,
                           department=_department_link(idx, p.department_id, names), cover=_cover(p, gallery, shown))
            for p in posts]


def _page_posts(page: HpPage | None) -> Select[HpPost]:
    """Published posts: all, or the blog of a page (posts put on it, posts living under it, and on a department's
    page the department's posts)."""
    query = select(HpPost).where(HpPost.status == "published")
    if page is None or page.kind == "blog":
        return query
    on_page = or_(HpPost.id.in_(select(HpPostPage.post_id).where(HpPostPage.page_id == page.id)),
                  HpPost.page_id == page.id)
    if page.department_id is not None:
        on_page = or_(on_page, HpPost.department_id == page.department_id)
    return query.where(on_page)


def _posts_page(s: Session, idx: paths.Index, query: Select[HpPost], limit: int, offset: int) -> PublicPosts:
    rows = [p for p in s.scalars(query.order_by(HpPost.post_date.desc(), HpPost.id.desc()))
            if idx.post_path(p)]  # a post without an address (no page for it) is not on the website
    return PublicPosts(items=_cards(s, rows[offset:offset + limit], idx), total=len(rows))


class PostsQuery(In):
    page: SlugPath = ""  # the address of a page: only its blog
    limit: int = Field(default=BLOG_PAGE, ge=1, le=50)
    offset: int = Field(default=0, ge=0)


@command("homepage_public_posts", "Published blog posts, the newest first: all, or the blog of one page.",
         input=PostsQuery, output=PublicPosts, method="GET", path="/public/homepage/posts", access="public", tag=TAG,
         cache=CACHE)
def homepage_public_posts(ctx: Context, p: PostsQuery) -> PublicPosts:
    s = _require(ctx)
    page = None
    if p.page:
        found = paths.resolve(s, p.page)
        if found is None or found.kind != "page":
            raise NotFound()
        page = found.page
    return _posts_page(s, paths.Index(s), _page_posts(page), p.limit, p.offset)


def _post(s: Session, idx: paths.Index, post: HpPost) -> PublicPost:
    gallery = _gallery(s, [post.id]).get(post.id, [])
    shown = Shown.of(s, {x.id for x in gallery} | photo_ids(post.body))
    event = s.scalar(_public_events().where(HpEvent.id == post.event_id)) if post.event_id else None
    page = idx.post_page(post)
    return PublicPost(**_cards(s, [post], idx)[0].model_dump(), short=f"/p/{post.code}",
                      page=_link(idx, page) if page else None, html=shown.html(post.body),
                      photos=[_photo(x) for x in gallery if x.id in shown.photos],
                      event=event_outs(s, [event], idx)[0] if event else None)


# --- pages -----------------------------------------------------------------------------------------------------------

class PublicPage(Out):
    kind: str  # page | department | calendar | blog | home
    path: str
    short: str
    title: str
    summary: str
    html: str
    photo: PublicPhoto | None
    parent: PageLink | None  # the page above (second level)
    children: list[PageLink]  # the pages below (first level)
    events: list[PublicEvent]  # department pages: the next dates of the department
    blog: PublicPosts | None  # the page's blog, first page (more: homepage_public_posts with `page`)


def _page(s: Session, idx: paths.Index, page: HpPage) -> PublicPage:
    shown = Shown.of(s, photo_ids(page.body) | {page.photo_id or 0})
    events: list[PublicEvent] = []
    if page.kind == "department" and page.department_id:
        start = today()
        events = event_outs(s, _events(s, start.isoformat(), (start + timedelta(days=366)).isoformat(),
                                        page.department_id, limit=5), idx)
    parent = idx.pages.get(page.parent_id) if page.parent_id else None
    children = tree([p for p in idx.pages.values() if p.parent_id == page.id and p.status == "published"])
    blog = _posts_page(s, idx, _page_posts(page), BLOG_PAGE, 0) if page.show_blog or page.kind == "blog" else None
    return PublicPage(kind=page.kind, path=idx.path(page) or "", short=f"/p/{page.code}", title=page.title,
                      summary=page.summary, html=shown.html(page.body), photo=shown.photo(page.photo_id),
                      parent=_link(idx, parent) if parent is not None and parent.status == "published" else None,
                      children=[_link(idx, c) for c in children], events=events, blog=blog)


class DepartmentCard(Out):
    path: str
    title: str
    summary: str
    photo: PublicPhoto | None


class Home(Out):
    title: str  # over the start picture
    text: str
    hero: PublicPhoto | None
    page: PublicPage | None  # the club's introduction (start page), if published
    departments: list[DepartmentCard]
    events: list[PublicEvent]  # the next dates
    posts: list[PublicPostCard]  # the newest posts


def _home(s: Session, idx: paths.Index, home: HpPage | None) -> Home:
    d = design.load(s)
    look = club_settings.load(s, "look", club_settings.ClubLook)
    departments = [p for p in tree([x for x in idx.pages.values() if x.status == "published"])
                   if p.kind == "department"]
    shown = Shown.of(s, {d.hero_photo_id or 0} | {x.photo_id or 0 for x in departments})
    start = today()
    return Home(
        title=d.hero_title or look.name, text=d.hero_text, hero=shown.photo(d.hero_photo_id),
        page=_page(s, idx, home) if home else None,
        departments=[DepartmentCard(path=idx.path(x) or "", title=x.title, summary=x.summary,
                                    photo=shown.photo(x.photo_id)) for x in departments],
        events=event_outs(s, _events(s, start.isoformat(), (start + timedelta(days=366)).isoformat(), None,
                                      limit=6), idx),
        posts=_posts_page(s, idx, _page_posts(None), 6, 0).items)


class ResolveIn(In):
    path: SlugPath = ""  # the address on the website without the leading slash ("" = start page)


class Resolved(Out):
    kind: Literal["home", "page", "post", "event", "redirect"]
    to: str = ""  # for "redirect": where the address leads now ("/" + to)
    home: Home | None = None
    page: PublicPage | None = None
    post: PublicPost | None = None
    event: PublicEvent | None = None


def resolved(s: Session, path: str) -> Resolved:
    found = paths.resolve(s, path)
    if found is None:
        raise NotFound()
    idx = paths.Index(s)
    if found.kind == "redirect":
        return Resolved(kind="redirect", to=found.to)
    if found.kind == "home":
        return Resolved(kind="home", home=_home(s, idx, found.page))
    if found.kind == "post" and found.post is not None:
        return Resolved(kind="post", post=_post(s, idx, found.post))
    if found.kind == "event" and found.event is not None:
        return Resolved(kind="event", event=event_outs(s, [found.event], idx)[0],
                        page=_page(s, idx, found.page) if found.page else None)
    assert found.page is not None  # noqa: S101 - a page was found
    return Resolved(kind="page", page=_page(s, idx, found.page))


@command("homepage_resolve", "What an address of the website shows: the start page, a page (with its blog), a "
         "post, a date, or where an old address or short link leads now.", input=ResolveIn, output=Resolved,
         method="GET", path="/public/homepage/resolve", access="public", tag=TAG, cache=CACHE)
def homepage_resolve(ctx: Context, p: ResolveIn) -> Resolved:
    return resolved(_require(ctx), p.path)


# --- photos and the calendar feed ------------------------------------------------------------------------------------

class PhotoIn(In):
    id: int
    size: Literal["thumb", "large"] = "large"


@command("homepage_public_photo", "A photo of the website, only while published content shows it and everybody on "
         "it allows it (else not found).", input=PhotoIn, output=None, method="GET",
         path="/public/homepage/photos/{id}", access="public", tag=TAG)
def homepage_public_photo(ctx: Context, p: PhotoIn) -> FileResult:
    s = _require(ctx)
    if p.id not in paths.shown_ids(s, {p.id}):
        raise NotFound()
    photo = s.get(HpPhoto, p.id)
    if photo is None:
        raise NotFound()
    f = content.photo_file(s, photo, p.size)
    return FileResult(b"", f.media_type, f.sha256[:16], headers=dict(PHOTO_CACHE), load=content.file_loader(f))


def _feed(s: Session, rows: list[HpEvent], name: str) -> str:
    base = settings().public_url
    idx = paths.Index(s)
    who = contacts(s, rows)
    describe = {}
    for e in rows:
        parts = [without_photos(e.body)]
        if c := who.get(e.id):
            parts.append(" · ".join(x for x in (c.name, c.email, c.phone) if x))
        if e.contact_text:
            parts.append(e.contact_text)
        if e.place:
            parts.append(map_url(e.place))
        describe[e.id] = "\n\n".join(x for x in parts if x)[:4000]
    urls = {e.id: f"{base}/{path}" for e in rows if (path := idx.event_path(e))} if base else {}
    files = {eid: [base + _attachment_url(eid, f.id) for f in fs]
             for eid, fs in content.event_files(s, [e.id for e in rows]).items()} if base else {}
    return ics.calendar(rows, name=name, host=urlsplit(base).hostname or "vereinsheim.local",
                        timezone=settings().timezone, describe=describe, urls=urls, attachments=files)


def _ics(text: str, filename: str) -> FileResult:
    return FileResult(text.encode(), "text/calendar; charset=utf-8", hashlib.sha256(text.encode()).hexdigest()[:16],
                      cache_seconds=900, headers={"Content-Disposition": f'inline; filename="{filename}"'})


class FeedQuery(In):
    department: SlugPath = ""  # the address of a department's page


@command("homepage_calendar_ics", "The public dates as an iCalendar feed to subscribe to (phones, calendars), also "
         "at /calendar.ics; with `department` (the address of its page) only that department's dates. From a year "
         "ago to two years ahead.", input=FeedQuery, output=None, method="GET",
         path="/public/homepage/calendar.ics", access="public", tag=TAG)
def homepage_calendar_ics(ctx: Context, p: FeedQuery) -> FileResult:
    s = _require(ctx)
    did = _department_of(s, p.department) if p.department else None
    start = today()
    rows = _events(s, (start - timedelta(days=366)).isoformat(), (start + timedelta(days=731)).isoformat(), did,
                   limit=2000)
    name = club_settings.load(s, "look", club_settings.ClubLook).name
    department = s.get(Department, did) if did else None
    return _ics(_feed(s, rows, f"{name} – {department.name}" if department else name), "calendar.ics")


@command("homepage_event_ics", "One public date as an iCalendar file, to add it to one's own calendar.",
         input=EventId, output=None, method="GET", path="/public/homepage/events/{id}/event.ics", access="public",
         tag=TAG)
def homepage_event_ics(ctx: Context, p: EventId) -> FileResult:
    s = _require(ctx)
    event = _public_event(s, p.id)
    name = club_settings.load(s, "look", club_settings.ClubLook).name
    return _ics(_feed(s, [event], name), f"{content.slugify(event.title)}.ics")


