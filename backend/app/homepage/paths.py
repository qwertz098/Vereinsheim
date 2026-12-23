"""Addresses of the website come from the club's page structure (Kristian, 2026-12-20: "woher ergeben sich die
Adressen? … ergeben sich aus unserer Homepage-Struktur"): the start page is `/`, a page `/<slug>`, a page below it
`/<slug>/<slug>`; a post lives under its page (`/<page path>/<post slug>`), a date under the calendar page.

- Slugs are unique among siblings; top-level slugs may not take the app's own addresses (`RESERVED`).
- A post's own page is the one chosen for it; else its department's page; else the blog page.
- Renaming or moving keeps the old address working: it is stored with the object it pointed to (`HpRedirect`) and
  answered with 301 to where the object is now; an old address of a page also leads the pages and posts below it on.
  An object that takes an old address wins; the redirect is removed.
- Every page, post and date also has a permanent short link `/p/<code>` (never reused).

`resolve` is the one place that turns an address into what it shows; the public command and the server's page
head both use it.
"""

import re
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..commands import CommandError
from . import cache, design
from .markdown import photo_ids
from .models import HpEvent, HpPage, HpPhoto, HpPost, HpRedirect, HpShortCode

# The app's own pages: the first part of their addresses in frontend/src/router.ts (a test compares them) and the
# help. The server answers them with the app, whatever the website holds (seo.py).
APP_PAGES = {"admin", "coach", "join", "consent", "cancel", "mail-password", "unsubscribe", "terms", "feedback",
             "helper", "help", "my"}
# The app's own addresses (and "p" for short links): never a top-level page.
RESERVED = APP_PAGES | {"p", "api", "assets", "icons", "health", "favicon", "static", "public"}
CODE_ALPHABET = "23456789abcdefghjkmnpqrstuvwxyz"  # no 0/o, 1/l/i
CODE_LENGTH = 5


def new_code(s: Session) -> str:
    while True:
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
        if s.get(HpShortCode, code) is None:
            s.add(HpShortCode(code=code))
            return code


class Index:
    """The page tree, read once (one query), to give paths of many pages, posts and dates."""

    def __init__(self, s: Session):
        self.pages: dict[int, HpPage] = {p.id: p for p in s.scalars(select(HpPage))}
        self.children: dict[tuple[int | None, str], HpPage] = {(p.parent_id, p.slug.lower()): p
                                                               for p in self.pages.values() if p.kind != "home"}
        self.by_department = {p.department_id: p for p in self.pages.values()
                              if p.kind == "department" and p.department_id}
        self.special = {p.kind: p for p in self.pages.values() if p.kind in ("home", "calendar", "blog")}

    def path(self, page: HpPage | None) -> str | None:
        if page is None:
            return None
        if page.kind == "home":
            return ""
        parent = self.pages.get(page.parent_id) if page.parent_id else None
        return f"{parent.slug}/{page.slug}" if parent else page.slug

    def post_page(self, post: HpPost) -> HpPage | None:
        """The page a post lives under: stored at its first save (`content.apply_post`), so it moves only when an
        editor moves it; without one (its page was deleted), its department's page, else the blog page."""
        own = self.pages.get(post.page_id) if post.page_id else None
        if own is not None and own.kind != "home":
            return own
        if post.department_id and post.department_id in self.by_department:
            return self.by_department[post.department_id]
        return self.special.get("blog")

    def post_path(self, post: HpPost) -> str | None:
        page = self.post_page(post)
        base = self.path(page)
        return f"{base}/{post.slug}" if base else None

    def event_path(self, event: HpEvent) -> str | None:
        base = self.path(self.special.get("calendar"))
        return f"{base}/{event.slug}" if base else None

    def path_of(self, s: Session, kind: str, target_id: int) -> str | None:
        if kind == "page":
            return self.path(self.pages.get(target_id))
        if kind == "post":
            post = s.get(HpPost, target_id)
            return self.post_path(post) if post else None
        e = s.get(HpEvent, target_id)
        return self.event_path(e) if e else None


def taken(s: Session, idx: Index, parent: HpPage | None, slug: str, own: tuple[str, int | None]) -> bool:
    """Whether `<parent>/<slug>` is the address of another page, post or date (or, at the top, the app's own)."""
    slug = slug.lower()
    other = idx.children.get((parent.id if parent else None, slug))
    if other is not None and own != ("page", other.id):
        return True
    if parent is None:
        return slug in RESERVED
    for post in s.scalars(select(HpPost).where(func.lower(HpPost.slug) == slug)):
        if own != ("post", post.id) and idx.post_page(post) is parent:
            return True
    if parent.kind == "calendar":
        for e in s.scalars(select(HpEvent).where(func.lower(HpEvent.slug) == slug)):
            if own != ("event", e.id):
                return True
    return False


def free_slug(s: Session, idx: Index, parent: HpPage | None, wanted: str, own: tuple[str, int | None],
              unique: Callable[[str], bool] | None = None) -> str:
    """`wanted`, or `wanted-2`, `-3` … : the first that is free under `parent` (and passes `unique`)."""
    slug, n = wanted, 2
    while taken(s, idx, parent, slug, own) or (unique is not None and not unique(slug)):
        slug, n = f"{wanted}-{n}", n + 1
    return slug


def check_slug(s: Session, idx: Index, parent: HpPage | None, slug: str, own: tuple[str, int | None]) -> None:
    """A slug given by an editor: refused when it is the app's own or taken under `parent`."""
    if parent is None and own[0] == "page" and slug.lower() in RESERVED:
        raise CommandError("hp_slug_reserved", 400, slug)
    if taken(s, idx, parent, slug, own):
        raise CommandError("hp_slug_taken", 409, slug)


Key = tuple[str, int]


def addresses(s: Session, idx: Index, page: HpPage) -> dict[Key, str]:
    """The addresses of a page and everything below it that was ever published: pages under it, posts living under
    them, dates under the calendar page. Taken before a change, so each old address keeps leading to its object."""
    pages = [page, *[p for p in idx.pages.values() if p.parent_id == page.id]]
    out: dict[Key, str] = {}
    for p in pages:
        path = idx.path(p)
        if path is not None and p.published_at is not None:
            out[("page", p.id)] = path
    ids = {p.id for p in pages}
    for post in s.scalars(select(HpPost).where(HpPost.published_at.is_not(None))):
        owner = idx.post_page(post)
        if owner is not None and owner.id in ids and (path := idx.post_path(post)):
            out[("post", post.id)] = path
    if any(p.kind == "calendar" for p in pages):
        for e in s.scalars(select(HpEvent).where(HpEvent.published_at.is_not(None))):
            if path := idx.event_path(e):
                out[("event", e.id)] = path
    return out


def remember_all(s: Session, before: dict[Key, str]) -> None:
    """After a change: every address in `before` that changed leads to its object now."""
    idx = Index(s)
    for (kind, target_id), old in before.items():
        remember(s, kind, target_id, old, idx.path_of(s, kind, target_id), True)


def remember(s: Session, kind: str, target_id: int, old: str | None, new: str | None, published: bool) -> None:
    """After a change: the old address leads to the object. Only for objects that were ever published (an address
    nobody saw needs no redirect). A redirect is never removed here: a live object at the same address wins anyway
    (`resolve`), and the redirect goes only when such an object is published (`claim`)."""
    if not published or not old or old == new or new is None:
        return
    row = s.scalar(select(HpRedirect).where(HpRedirect.path == old))
    if row is None:
        s.add(HpRedirect(path=old, target_kind=kind, target_id=target_id))
    else:
        row.target_kind, row.target_id = kind, target_id
    s.flush()


def claim(s: Session, path: str | None) -> None:
    """An object is published at `path`: an old address there no longer leads elsewhere."""
    if path:
        for r in s.scalars(select(HpRedirect).where(HpRedirect.path == path)):
            s.delete(r)


def forget(s: Session, kind: str, target_id: int) -> None:
    """The object is deleted: its old addresses answer "not found" (no redirect to nowhere)."""
    for r in s.scalars(select(HpRedirect).where(HpRedirect.target_kind == kind, HpRedirect.target_id == target_id)):
        s.delete(r)


# --- turning an address into what it shows ---------------------------------------------------------------------------

Kind = Literal["home", "page", "post", "event", "redirect"]


@dataclass
class Resolved:
    kind: Kind
    page: HpPage | None = None
    post: HpPost | None = None
    event: HpEvent | None = None
    to: str = ""  # for redirects: the path to go to ("" = start page)


def _public_post(s: Session, slug: str) -> HpPost | None:
    return s.scalar(select(HpPost).where(func.lower(HpPost.slug) == slug, HpPost.status == "published"))


def _public_event(s: Session, slug: str) -> HpEvent | None:
    return s.scalar(select(HpEvent).where(func.lower(HpEvent.slug) == slug, HpEvent.status == "published",
                                          HpEvent.members_only.is_(False)))


def _published_path(s: Session, idx: Index, kind: str, target_id: int) -> str | None:
    """The current address of a published object, else None (never reveals unpublished content)."""
    if kind == "page":
        page = idx.pages.get(target_id)
        return idx.path(page) if page is not None and page.status == "published" else None
    if kind == "post":
        post = s.get(HpPost, target_id)
        return idx.post_path(post) if post is not None and post.status == "published" else None
    e = s.get(HpEvent, target_id)
    ok = e is not None and e.status == "published" and not e.members_only
    return idx.event_path(e) if ok and e is not None else None


_SEGMENT = re.compile(r"^[a-z0-9-]{1,80}$")


def resolve(s: Session, path: str, _depth: int = 0) -> Resolved | None:
    """What the public address `path` shows (published only), a redirect, or None (not found)."""
    path = path.strip("/").lower()
    idx = Index(s)
    if not path:
        home = idx.special.get("home")
        return Resolved("home", page=home if home is not None and home.status == "published" else None)
    segments = path.split("/")
    if len(segments) > 3 or not all(_SEGMENT.match(x) for x in segments):
        return None
    if segments[0] == "p" and len(segments) == 2:
        return _short(s, idx, segments[1])
    current: HpPage | None = None
    used = 0
    for seg in segments[:2]:
        child = idx.children.get((current.id if current else None, seg))
        if child is None:
            break
        current, used = child, used + 1
    if current is not None and used == len(segments) and current.status == "published":
        return Resolved("page", page=current)
    if current is not None and used == len(segments) - 1:  # a draft page does not take its posts offline
        post = _public_post(s, segments[-1])
        if post is not None and idx.post_page(post) is current:
            return Resolved("post", page=current, post=post)
        if current.kind == "calendar" and (event := _public_event(s, segments[-1])) is not None:
            return Resolved("event", page=current, event=event)
    return _redirect(s, idx, segments, _depth)


def _short(s: Session, idx: Index, code: str) -> Resolved | None:
    for kind, model in (("page", HpPage), ("post", HpPost), ("event", HpEvent)):
        target_id = s.scalar(select(model.id).where(model.code == code))
        if target_id is not None:
            to = _published_path(s, idx, kind, target_id)
            return Resolved("redirect", to=to) if to is not None else None
    return None


def _redirect(s: Session, idx: Index, segments: list[str], depth: int) -> Resolved | None:
    for cut in range(len(segments), 0, -1):
        row = s.scalar(select(HpRedirect).where(HpRedirect.path == "/".join(segments[:cut])))
        if row is None:
            continue
        to = _published_path(s, idx, row.target_kind, row.target_id)
        if to is None:
            return None
        rest = segments[cut:]
        if rest and row.target_kind != "page":
            return None
        new = "/".join([to, *rest]).strip("/") if to else "/".join(rest)
        if new == "/".join(segments) or depth > 3:
            return None
        if rest:  # the rest may itself have moved since: one answer for the whole way (no chains)
            onward = resolve(s, new, depth + 1)
            if onward is None:
                return None
            if onward.kind == "redirect":
                return onward
        return Resolved("redirect", to=new)
    return None


# --- photos used by published content --------------------------------------------------------------------------------

def used_photo_ids(s: Session) -> set[int]:
    """Photos that published content shows: galleries and covers of published posts, pictures of published pages,
    the start picture, and photo:<id> in published texts. Only these are ever served publicly."""
    return cache.get("used_photos", lambda: _used(s))


def member_photo_ids(s: Session) -> set[int]:
    """Photos in the texts of published dates only for members: shown in the members' area, never on the website."""
    return cache.get("member_photos", lambda: {i for body in s.scalars(select(HpEvent.body).where(
        HpEvent.status == "published", HpEvent.members_only)) for i in photo_ids(body)})


def _used(s: Session) -> set[int]:
    out: set[int] = set()
    posts = list(s.scalars(select(HpPost).where(HpPost.status == "published")))
    if posts:
        out |= set(s.scalars(select(HpPhoto.id).where(HpPhoto.post_id.in_([p.id for p in posts]))))
    for p in posts:
        out |= photo_ids(p.body) | ({p.cover_photo_id} if p.cover_photo_id else set())
    for page in s.scalars(select(HpPage).where(HpPage.status == "published")):
        out |= photo_ids(page.body) | ({page.photo_id} if page.photo_id else set())
    for e in s.scalars(select(HpEvent).where(HpEvent.status == "published", HpEvent.members_only.is_(False))):
        out |= photo_ids(e.body)
    hero = design.load(s).hero_photo_id
    if hero:
        out.add(hero)
    return out


def shown_ids(s: Session, ids: set[int]) -> set[int]:
    """Of these photos, those the website may show: used by published content and allowed by everybody on them."""
    from .consent import allowed_ids

    wanted = {i for i in ids if i} & used_photo_ids(s)
    known: dict[int, bool] = cache.get("photo_verdicts", dict)
    missing = wanted - set(known)
    if missing:
        ok = allowed_ids(s, missing)
        known.update({i: i in ok for i in missing})
    return {i for i in wanted if known.get(i)}
