"""Shared pieces of command inputs and outputs."""

import re
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, StringConstraints

from .i18n import LANGUAGES


class In(BaseModel):
    """Base of every command input: unknown fields are an error (a typo must not pass silently), text is trimmed."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Out(BaseModel):
    pass


class Empty(In):
    pass


class Ok(Out):
    ok: bool = True


class ById(In):
    id: int


# Passwords are taken as typed: never trimmed (a space at the end belongs to it), at most 1024 characters.
Password = Annotated[str, StringConstraints(strip_whitespace=False, max_length=1024)]
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]")


def _one_line(value: str) -> str:
    """No line breaks, tabs or other control characters: names and subjects go into e-mail headers."""
    if _CONTROL.search(value):
        raise ValueError("no line breaks or control characters")
    return value


Name = Annotated[str, StringConstraints(min_length=1, max_length=200), AfterValidator(_one_line)]
ShortText = Annotated[str, StringConstraints(max_length=200)]
Line = Annotated[str, StringConstraints(max_length=200), AfterValidator(_one_line)]  # one line, e.g. a subject
Email = Annotated[str, StringConstraints(max_length=254, pattern=r"^$|^[^@\s]+@[^@\s]+\.[^@\s]+$")]


def _language(value: str) -> str:
    if value and value not in LANGUAGES:
        raise ValueError(f"unknown language, one of: {', '.join(LANGUAGES)}")
    return value


Language = Annotated[str, AfterValidator(_language)]  # "" = the browser's language
