"""The questionnaire of the privacy notice: what the app cannot know (stored setting "privacy_answers"). Every answer is
optional while the board fills it in; `missing` names what a version still needs, and saving a version refuses until
it is there. Answers are about the club, never about members.
"""

import re
from typing import Annotated, Literal

from pydantic import BaseModel, StringConstraints, field_validator
from sqlalchemy.orm import Session

from .. import settings as club_settings
from ..schemas import In

KEY = "privacy_answers"
_EMAIL = re.compile(r"^[^@\s<>()\[\]]+@[^@\s<>()\[\]]+\.[^@\s<>()\[\]]+$")

# "" not answered, "other" an authority outside Germany (authority_other); the rest are authorities.AUTHORITIES
# (tests/test_privacy.py checks both lists agree)
State = Literal["", "BW", "BY", "BE", "BB", "HB", "HH", "HE", "MV", "NI", "NW", "RP", "SL", "SN", "ST", "SH", "TH",
                "other"]

Line = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
Block = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)]


class Answers(BaseModel):
    controller_name: str = ""  # empty: the club's name
    controller_address: str = ""  # street, postcode and town (several lines)
    controller_email: str = ""
    controller_phone: str = ""
    representatives: str = ""  # who represents the club (board under § 26 BGB), names or offices
    dpo: bool = False  # a data protection officer is designated
    dpo_contact: str = ""
    hosting: Literal["own", "provider"] = "provider"  # where the server runs: the club's own machine or a provider
    hosting_provider: str = ""  # name and seat of the provider
    hosting_location: str = ""  # country of the data centre
    hosting_third_country: bool = False  # outside the EU/EEA
    email_provider: str = ""  # who runs the mail server the club sends through (name, seat)
    email_third_country: bool = False
    mail_relay_provider: str = ""  # who delivers the mail of the club's own mail server (name, seat)
    mail_relay_third_country: bool = False
    whatsapp: bool = True  # members are written to on WhatsApp (asked while it is not set up through the Cloud API)
    backup_provider: str = ""  # who runs the Git server backups are pushed to (name, seat)
    backup_third_country: bool = False
    shared_hosting: Literal["own", "provider"] = "provider"  # the folder for several computers: own network or a cloud
    shared_provider: str = ""  # who runs that cloud (name, seat)
    shared_third_country: bool = False
    federations: str = ""  # sports federations and associations members are reported to
    insurance: str = ""  # sports insurance that receives data in a claim
    other_recipients: str = ""
    other_third_country: bool = False  # one of these (federation, insurance, others) is outside the EU/EEA
    third_country_basis: str = ""  # what transfers rest on (adequacy decision, standard contractual clauses)
    state: State = ""  # federal state of the club's seat: the supervisory authority
    authority_other: str = ""  # the authority outside Germany (name, address, website), with state "other"
    authority_extra: str = ""  # e.g. the authority's postal address
    extra: str = ""  # further notes of the club (Markdown), at the end


class AnswersIn(In):
    controller_name: Line | None = None
    controller_address: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = None
    controller_email: Annotated[str, StringConstraints(strip_whitespace=True, max_length=254)] | None = None
    controller_phone: Annotated[str, StringConstraints(strip_whitespace=True, max_length=50)] | None = None
    representatives: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = None
    dpo: bool | None = None
    dpo_contact: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = None
    hosting: Literal["own", "provider"] | None = None
    hosting_provider: Line | None = None
    hosting_location: Line | None = None
    hosting_third_country: bool | None = None
    email_provider: Line | None = None
    email_third_country: bool | None = None
    mail_relay_provider: Line | None = None
    mail_relay_third_country: bool | None = None
    whatsapp: bool | None = None
    backup_provider: Line | None = None
    backup_third_country: bool | None = None
    shared_hosting: Literal["own", "provider"] | None = None
    shared_provider: Line | None = None
    shared_third_country: bool | None = None
    federations: Block | None = None
    insurance: Line | None = None
    other_recipients: Block | None = None
    other_third_country: bool | None = None
    third_country_basis: Line | None = None
    state: State | None = None
    authority_other: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = None
    authority_extra: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = None
    extra: Annotated[str, StringConstraints(max_length=5000)] | None = None

    @field_validator("controller_email")
    @classmethod
    def _email(cls, v: str | None) -> str | None:
        if v and not _EMAIL.match(v):
            raise ValueError("not an e-mail address")
        return v


def load(s: Session) -> Answers:
    return club_settings.load(s, KEY, Answers)


def missing(a: Answers, facts: dict[str, object]) -> list[str]:
    """Answers a version still needs (field names, in the order of the form)."""
    out = []
    if not a.controller_address:
        out.append("controller_address")
    if not a.controller_email:
        out.append("controller_email")
    if a.dpo and not a.dpo_contact:
        out.append("dpo_contact")
    if a.hosting == "provider" and not facts.get("local") and not a.hosting_provider:
        out.append("hosting_provider")
    if facts.get("email") == "smtp" and not a.email_provider:
        out.append("email_provider")
    if facts.get("mail_relay_host") and not a.mail_relay_provider:
        out.append("mail_relay_provider")
    if facts.get("backup_host") and not a.backup_provider:
        out.append("backup_provider")
    if facts.get("shared", "none") != "none" and a.shared_hosting == "provider" and not a.shared_provider:
        out.append("shared_provider")
    if not a.state:
        out.append("state")
    if a.state == "other" and not a.authority_other:
        out.append("authority_other")
    return out
