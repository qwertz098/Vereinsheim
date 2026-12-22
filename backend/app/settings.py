"""Club settings: configuration, not code (conventions, section 5). Each group of settings is one pydantic model,
stored as JSON under its key in the table `setting`; missing keys take the model's defaults, so a new setting needs
no migration.
"""

import base64
import binascii
import hashlib
import html
import json
import re
from collections.abc import Callable
from typing import Annotated

from pydantic import AfterValidator, BaseModel, StringConstraints
from sqlalchemy import text as sql
from sqlalchemy.orm import Session

from . import brand, money
from .commands import CommandError, Context, FileResult, NotFound, address_form, command
from .config import settings
from .models import Setting
from .schemas import Empty, In, Out

_COLOUR = re.compile(r"^#[0-9a-fA-F]{6}$")
_PICTURE = re.compile(r"^data:(image/[a-z+]+);base64,([A-Za-z0-9+/=]+)$")
LOGO_TYPES = {"image/png", "image/jpeg", "image/webp", "image/svg+xml"}
ICON_TYPES = {"image/png", "image/jpeg"}  # the square home-screen icon; iOS takes no SVG
MAX_LOGO_BYTES = 200 * 1024


def _colour(value: str) -> str:
    if not _COLOUR.match(value):
        raise ValueError(f"'{value}' is not a colour (#rrggbb)")
    return value.lower()


Colour = Annotated[str, AfterValidator(_colour)]


class ClubLook(BaseModel):
    """Name and colours of the club; with the logo (stored apart, `logo`) they appear on the sign-up portal,
    attendance lists, e-mails and the website."""

    name: str = "Vereinsheim"
    short_name: str = ""
    primary: Colour = brand.DEFAULT_PRIMARY
    accent: Colour = brand.DEFAULT_ACCENT


class ClubMoney(BaseModel):
    """The club's currency (one per club, ISO 4217). Changed only through `club_currency_update` (feeruns.py), which
    refuses once a fee run has been made final."""

    currency: str = money.DEFAULT


def currency(s: Session) -> str:
    return load(s, "money", ClubMoney).currency


# What other modules hold in the club's currency: each hook is called with the session, the old and the new code
# before the currency changes; it converts its stored amounts (`money.convert`) or refuses with
# CommandError("currency_locked") when amounts were booked in the old one (the petty cash). The fees module, which owns
# `club_currency_update`, never imports the modules that register here.
CurrencyHook = Callable[[Session, str, str], None]
_CURRENCY_HOOKS: list[CurrencyHook] = []


def on_currency_change(hook: CurrencyHook) -> CurrencyHook:
    _CURRENCY_HOOKS.append(hook)
    return hook


def currency_changing(s: Session, old: str, new: str) -> None:
    """Run the hooks of `on_currency_change` (club_currency_update, before anything is stored)."""
    for hook in _CURRENCY_HOOKS:
        hook(s, old, new)


def _direct_debit(s: Session) -> bool:
    """The fee setting `direct_debit` (feeruns.FeeSettings; read here without it, which imports this module)."""
    row = s.get(Setting, "fees")
    return bool(json.loads(row.value).get("direct_debit", True)) if row else True


class Counters(BaseModel):
    """Numbers that are never handed out twice (a deleted member's number stays used)."""

    member_no: int = 0


class Logo(BaseModel):
    """A picture of the club: the logo as given ("logo"), or the square icon made from it ("icon")."""

    media_type: str = ""
    data: str = ""  # base64
    version: str = ""  # hash of data, stored so the page head can tell versions apart without loading the picture

    @property
    def etag(self) -> str:
        return self.version or (hashlib.sha256(self.data.encode()).hexdigest()[:16] if self.data else "")


class FileSettings(BaseModel):
    """How the file store keeps the club's files (stored setting "files"; filestore.py)."""

    encrypted: bool = True


def load[T: BaseModel](s: Session, key: str, model: type[T]) -> T:
    row = s.get(Setting, key)
    return model.model_validate_json(row.value) if row else model()


def store(s: Session, key: str, value: BaseModel) -> None:
    text = value.model_dump_json()
    row = s.get(Setting, key)
    if row is None:
        s.add(Setting(key=key, value=text))
    else:
        row.value = text


class LookOut(Out):
    name: str
    short_name: str
    primary: str
    accent: str
    logo_url: str  # "" without logo; the URL changes with the picture, so browsers may cache it for good
    icon_url: str  # "" or the square home-screen icon (the logo contained on white, or the mark in the club's colours)
    mark_url: str  # the Vereinsheim mark in the club's colours (SVG)
    admin_url: str  # where the administration is reached (VPN/LAN), for the hint on the public site
    timezone: str  # the club's time zone: what "today" is in the app
    public_url: str  # the public site's address, for links the board hands out
    demo: bool = False  # the public demo (VH_DEMO=1): the web app shows its banner and asks /public/demo
    local: bool = False  # the desktop app (VH_LOCAL): one computer, one account, no public site
    currency: str = money.DEFAULT  # the club's currency (ISO 4217): amounts everywhere are in it
    minor_units: int = 2  # its digits after the decimal point: amounts are integers in that unit (cents, yen)
    sepa: bool = True  # fees are collected by SEPA direct debit (euro and the fee setting): mandates, IBAN checks
    address: str = "sie"  # how German texts for members address them: "sie" or "du" (owntexts.py)
    member_area: bool = False  # the module "memberarea" is on: public pages link to /my


def _mark_version(look: ClubLook) -> str:
    return (look.primary + look.accent).replace("#", "")


def _look_out(s: Session) -> LookOut:
    from . import modules  # it reads the stored settings itself

    look = load(s, "look", ClubLook)
    logo = load(s, "logo", Logo)
    icon = load(s, "icon", Logo)
    return LookOut(**look.model_dump(), logo_url=f"/api/v1/public/club/logo?v={logo.etag}" if logo.data else "",
                   icon_url=f"/api/v1/public/club/icon?v={icon.etag}" if icon.data else "",
                   mark_url=f"/api/v1/public/club/mark?v={_mark_version(look)}",
                   admin_url=settings().admin_url, timezone=settings().timezone,
                   public_url=settings().public_url, demo=settings().demo, local=settings().local, currency=currency(s),
                   minor_units=money.minor_units(currency(s)),
                   sepa=money.is_sepa_currency(currency(s)) and _direct_debit(s), address=address_form(s),
                   member_area=bool(modules.enabled(s).get("memberarea")))


def look_version(s: Session) -> tuple[object, ...]:
    """Cheap key of everything the page head shows (the look row and the pictures' versions, not their data)."""
    rows = s.execute(sql("SELECT key, CASE WHEN key = 'look' THEN value ELSE json_extract(value, '$.version') END "
                         "FROM setting WHERE key IN ('look', 'logo', 'icon') ORDER BY key")).all()
    return tuple(tuple(r) for r in rows)


def head_look(s: Session) -> brand.HeadLook:
    out = _look_out(s)
    return brand.HeadLook(name=out.name, short_name=out.short_name, primary=out.primary, accent=out.accent,
                          logo_url=out.logo_url, icon_url=out.icon_url, mark_url=out.mark_url,
                          public_url=out.public_url)


class LookUpdate(In):
    name: Annotated[str, StringConstraints(min_length=1, max_length=120)] | None = None
    short_name: Annotated[str, StringConstraints(max_length=40)] | None = None
    primary: Colour | None = None
    accent: Colour | None = None
    logo: Annotated[str, StringConstraints(max_length=MAX_LOGO_BYTES * 4 // 3 + 100)] | None = None
    """A data URL (data:image/png;base64,…) of at most 200 KB; "" removes the logo (and the icon)."""
    icon: Annotated[str, StringConstraints(max_length=MAX_LOGO_BYTES * 4 // 3 + 100)] | None = None
    """The square home-screen icon as a PNG or JPEG data URL (the web app draws it from the logo, about 512 px);
    "" removes it. Left out when the logo or the colours change, the icon is dropped (it would no longer match)."""


@command("club_look", "Name, colours and logo address of the club (public: the website, sign-up portal and "
         "attendance lists show them).", input=Empty, output=LookOut, method="GET", path="/public/club/look",
         access="public", tag="settings")
def club_look(ctx: Context, _: Empty) -> LookOut:
    return _look_out(ctx.session)


class PictureQuery(In):
    v: str = ""  # the version in the URL; any value, it only makes the URL change with the picture


def _picture(ctx: Context, key: str, p: PictureQuery) -> FileResult:
    picture = load(ctx.session, key, Logo)
    if not picture.data:
        raise NotFound()
    media_type = "image/svg+xml; charset=utf-8" if picture.media_type == "image/svg+xml" else picture.media_type
    return FileResult(base64.b64decode(picture.data), media_type, picture.etag,
                      cache_seconds=31_536_000 if p.v == picture.etag else 0,
                      headers={"Content-Security-Policy": brand.PICTURE_CSP})


@command("club_logo", "The club's logo as a picture.", input=PictureQuery, output=None, method="GET",
         path="/public/club/logo", access="public", tag="settings")
def club_logo(ctx: Context, p: PictureQuery) -> FileResult:
    return _picture(ctx, "logo", p)


@command("club_icon", "The club's square icon (browser tab, home screen) as a PNG or JPEG picture.",
         input=PictureQuery, output=None, method="GET", path="/public/club/icon", access="public", tag="settings")
def club_icon(ctx: Context, p: PictureQuery) -> FileResult:
    return _picture(ctx, "icon", p)


@command("club_mark", "The Vereinsheim mark in the club's colours (SVG).", input=PictureQuery, output=None,
         method="GET", path="/public/club/mark", access="public", tag="settings")
def club_mark(ctx: Context, p: PictureQuery) -> FileResult:
    look = load(ctx.session, "look", ClubLook)
    version = _mark_version(look)
    return FileResult(brand.mark_svg(look.primary, look.accent).encode(), "image/svg+xml; charset=utf-8", version,
                      cache_seconds=31_536_000 if p.v == version else 0,
                      headers={"Content-Security-Policy": brand.PICTURE_CSP})


def _unsafe_svg(raw: bytes) -> bool:
    """SVG that could run anything when opened directly. Served with a sandboxing CSP anyway; this keeps it out."""
    try:
        text = raw.decode("utf-8")  # UTF-16 and other encodings would hide markup from the checks below
    except UnicodeDecodeError:
        return True
    declared = re.search(r"<\?xml[^>]*encoding\s*=\s*[\"']([^\"']+)", text, re.IGNORECASE)
    if declared and declared.group(1).lower().replace("_", "-") not in ("utf-8", "utf8"):
        return True
    plain = html.unescape(text)  # &#106;avascript: and the like
    compact = re.sub(r"[\x00-\x20]+", "", plain).lower()
    return bool(re.search(r"<script|\bon\w+\s*=|<!entity|<foreignobject", plain, re.IGNORECASE)
                or "javascript:" in compact or "data:text" in compact)


def _parse_picture(value: str, types: set[str]) -> Logo:
    if not value:
        return Logo()
    match = _PICTURE.match(value)
    if not match or match.group(1) not in types:
        raise CommandError("bad_logo", 400)
    try:
        raw = base64.b64decode(match.group(2), validate=True)
    except binascii.Error as exc:
        raise CommandError("bad_logo", 400) from exc
    if len(raw) > MAX_LOGO_BYTES:
        raise CommandError("logo_too_large", 400, "200 KB")
    if match.group(1) == "image/svg+xml" and _unsafe_svg(raw):
        raise CommandError("bad_logo", 400)
    return Logo(media_type=match.group(1), data=match.group(2),
                version=hashlib.sha256(match.group(2).encode()).hexdigest()[:16])


@command("club_look_update", "Change name, colours or logo of the club. Fields left out stay as they are.",
         input=LookUpdate, output=LookOut, method="PATCH", path="/club/look", tag="settings")
def club_look_update(ctx: Context, p: LookUpdate) -> LookOut:
    s = ctx.session
    changes = p.model_dump(exclude_none=True, exclude={"logo", "icon"})
    before = load(s, "look", ClubLook)
    after = before.model_copy(update=changes)
    if changes:
        store(s, "look", after)
    logo = _parse_picture(p.logo, LOGO_TYPES) if p.logo is not None else None
    if logo is not None:
        store(s, "logo", logo)
    if p.icon is not None:
        store(s, "icon", _parse_picture(p.icon, ICON_TYPES))
    else:
        has_logo = bool((logo or load(s, "logo", Logo)).data)
        colours_changed = (before.primary, before.accent) != (after.primary, after.accent)
        if logo is not None or (colours_changed and not has_logo):
            store(s, "icon", Logo())  # it showed the old logo or colours
    return _look_out(s)
