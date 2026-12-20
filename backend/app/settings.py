"""Club settings: configuration, not code (conventions, section 5). Each group of settings is one pydantic model,
stored as JSON under its key in the table `setting`; missing keys take the model's defaults, so a new setting needs
no migration.
"""

import base64
import binascii
import hashlib
import re
from typing import Annotated

from pydantic import AfterValidator, BaseModel, StringConstraints
from sqlalchemy.orm import Session

from .commands import CommandError, Context, FileResult, NotFound, command
from .config import settings
from .models import Setting
from .schemas import Empty, In, Out

_COLOUR = re.compile(r"^#[0-9a-fA-F]{6}$")
_LOGO = re.compile(r"^data:(image/(?:png|jpeg|webp|svg\+xml));base64,([A-Za-z0-9+/=]+)$")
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
    primary: Colour = "#1f6fd1"
    accent: Colour = "#e0a24a"


class Counters(BaseModel):
    """Numbers that are never handed out twice (a deleted member's number stays used)."""

    member_no: int = 0


class Logo(BaseModel):
    media_type: str = ""
    data: str = ""  # base64

    @property
    def etag(self) -> str:
        return hashlib.sha256(self.data.encode()).hexdigest()[:16] if self.data else ""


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
    admin_url: str  # where the administration is reached (VPN/LAN), for the hint on the public site
    timezone: str  # the club's time zone: what "today" is in the app
    public_url: str  # the public site's address, for links the board hands out


def _look_out(s: Session) -> LookOut:
    look = load(s, "look", ClubLook)
    logo = load(s, "logo", Logo)
    return LookOut(**look.model_dump(), logo_url=f"/api/v1/public/club/logo?v={logo.etag}" if logo.data else "",
                   admin_url=settings().admin_url, timezone=settings().timezone,
                   public_url=settings().public_url)


class LookUpdate(In):
    name: Annotated[str, StringConstraints(min_length=1, max_length=120)] | None = None
    short_name: Annotated[str, StringConstraints(max_length=40)] | None = None
    primary: Colour | None = None
    accent: Colour | None = None
    logo: Annotated[str, StringConstraints(max_length=MAX_LOGO_BYTES * 4 // 3 + 100)] | None = None
    """A data URL (data:image/png;base64,…) of at most 200 KB; "" removes the logo."""


@command("club_look", "Name, colours and logo address of the club (public: the website, sign-up portal and "
         "attendance lists show them).", input=Empty, output=LookOut, method="GET", path="/public/club/look",
         access="public", tag="settings")
def club_look(ctx: Context, _: Empty) -> LookOut:
    return _look_out(ctx.session)


class LogoQuery(In):
    v: str = ""  # the version in the logo URL; any value, it only makes the URL change with the picture


@command("club_logo", "The club's logo as a picture.", input=LogoQuery, output=None, method="GET",
         path="/public/club/logo", access="public", tag="settings")
def club_logo(ctx: Context, p: LogoQuery) -> FileResult:
    logo = load(ctx.session, "logo", Logo)
    if not logo.data:
        raise NotFound()
    return FileResult(base64.b64decode(logo.data), logo.media_type, logo.etag,
                      cache_seconds=31_536_000 if p.v == logo.etag else 0)


def _logo(value: str) -> Logo:
    if not value:
        return Logo()
    match = _LOGO.match(value)
    if not match:
        raise CommandError("bad_logo", 400)
    try:
        raw = base64.b64decode(match.group(2), validate=True)
    except binascii.Error as exc:
        raise CommandError("bad_logo", 400) from exc
    if len(raw) > MAX_LOGO_BYTES:
        raise CommandError("logo_too_large", 400, "200 KB")
    if match.group(1) == "image/svg+xml" and re.search(rb"<script|\bon\w+\s*=|javascript:", raw, re.IGNORECASE):
        # The logo is shown as <img> (no scripts run there), but a direct visit to its URL would render it as a page.
        raise CommandError("bad_logo", 400)
    return Logo(media_type=match.group(1), data=match.group(2))


@command("club_look_update", "Change name, colours or logo of the club. Fields left out stay as they are.",
         input=LookUpdate, output=LookOut, method="PATCH", path="/club/look", tag="settings")
def club_look_update(ctx: Context, p: LookUpdate) -> LookOut:
    s = ctx.session
    changes = p.model_dump(exclude_none=True, exclude={"logo"})
    if changes:
        store(s, "look", load(s, "look", ClubLook).model_copy(update=changes))
    if p.logo is not None:
        store(s, "logo", _logo(p.logo))
    return _look_out(s)
