"""Club settings: configuration, not code (conventions, section 5). Each group of settings is one pydantic model,
stored as JSON under its key in the table `setting`; missing keys take the model's defaults, so a new setting needs
no migration.
"""

import json
import re
from typing import Annotated, TypeVar

from pydantic import AfterValidator, BaseModel, StringConstraints
from sqlalchemy.orm import Session

from .commands import Context, command
from .models import Setting
from .schemas import Empty, In, Out

T = TypeVar("T", bound=BaseModel)

_COLOUR = re.compile(r"^#[0-9a-fA-F]{6}$")
_LOGO = re.compile(r"^$|^data:image/(png|jpeg|webp|svg\+xml);base64,[A-Za-z0-9+/=]+$")
MAX_LOGO_CHARS = 300_000  # about 220 KB of picture


def _colour(value: str) -> str:
    if not _COLOUR.match(value):
        raise ValueError(f"'{value}' is not a colour (#rrggbb)")
    return value.lower()


Colour = Annotated[str, AfterValidator(_colour)]
Logo = Annotated[str, StringConstraints(max_length=MAX_LOGO_CHARS, pattern=_LOGO.pattern)]


class ClubLook(BaseModel):
    """Name, colours and logo of the club; used by the sign-up portal, attendance lists, e-mails and the website."""

    name: str = "Vereinsheim"
    short_name: str = ""
    primary: Colour = "#1f6fd1"
    accent: Colour = "#e0a24a"
    logo: Logo = ""  # a data URL, empty: no logo


def load[T: BaseModel](s: Session, key: str, model: type[T]) -> T:
    row = s.get(Setting, key)
    return model.model_validate(json.loads(row.value)) if row else model()


def store(s: Session, key: str, value: BaseModel) -> None:
    text = value.model_dump_json()
    row = s.get(Setting, key)
    if row is None:
        s.add(Setting(key=key, value=text))
    else:
        row.value = text


class LookOut(Out, ClubLook):
    pass


class LookUpdate(In):
    name: Annotated[str, StringConstraints(min_length=1, max_length=120)] | None = None
    short_name: Annotated[str, StringConstraints(max_length=40)] | None = None
    primary: Colour | None = None
    accent: Colour | None = None
    logo: Logo | None = None


@command("club_look", "Name, colours and logo of the club (public: the sign-up portal and attendance lists show it).",
         input=Empty, output=LookOut, method="GET", path="/public/club/look", access="public", tag="settings")
def club_look(ctx: Context, _: Empty) -> LookOut:
    return LookOut.model_validate(load(ctx.session, "look", ClubLook).model_dump())


@command("club_look_update", "Change name, colours or logo of the club. Fields left out stay as they are.",
         input=LookUpdate, output=LookOut, method="PATCH", path="/club/look", tag="settings")
def club_look_update(ctx: Context, p: LookUpdate) -> LookOut:
    look = load(ctx.session, "look", ClubLook).model_copy(update=p.model_dump(exclude_none=True))
    look = ClubLook.model_validate(look.model_dump())
    store(ctx.session, "look", look)
    return LookOut.model_validate(look.model_dump())
