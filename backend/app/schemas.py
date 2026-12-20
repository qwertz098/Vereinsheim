"""Shared pieces of command inputs and outputs."""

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
Name = Annotated[str, StringConstraints(min_length=1, max_length=200)]
ShortText = Annotated[str, StringConstraints(max_length=200)]
Email = Annotated[str, StringConstraints(max_length=254, pattern=r"^$|^[^@\s]+@[^@\s]+\.[^@\s]+$")]


def _language(value: str) -> str:
    if value and value not in LANGUAGES:
        raise ValueError(f"unknown language, one of: {', '.join(LANGUAGES)}")
    return value


Language = Annotated[str, AfterValidator(_language)]  # "" = the browser's language
