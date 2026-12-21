"""What the app itself knows for the privacy notice: which modules are on and how they are set up. Only settings of the
club, never member data (the AI prompt carries these facts; a test checks that no member data gets in).
"""

import re
from typing import Literal

from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import archive, backup, consents, feeruns, mailserver, messages, modules, money
from .. import settings as club_settings
from ..commands import address_form
from ..competitions import settings as comp_settings
from ..homepage import topics as hp_topics


class Facts(BaseModel):
    modules: dict[str, bool]
    club_name: str
    address_form: Literal["sie", "du"]  # how German texts address the reader (setting "address")
    retention_years: int  # archive: kept after the end of the year a membership ended (and its last fee)
    signup_keep_days: int  # sign-ups not accepted are deleted after this
    message_keep_days: int  # bodies and addresses in the message log are cleared after this
    email: Literal["none", "smtp", "own"]  # how e-mail leaves: not set up, an SMTP server, the club's own mail server
    whatsapp: Literal["off", "links", "api"]  # api: WhatsApp Cloud API (Meta); links: from the sender's own phone
    sepa: bool  # fees collected by SEPA direct debit
    backups_nightly: bool
    backup_keep_daily: int
    backup_keep_monthly: int
    backup_host: str  # host of the Git server backups are pushed to ("" none)
    photos_consent: bool  # the website shows photos only with a chosen consent topic
    results_consent: bool  # competition results with names only with a chosen consent topic


def _host(url: str) -> str:
    """The host of a Git address (https://host/…, ssh://user@host/…, user@host:path), nothing else of it."""
    m = re.match(r"^[a-z+]+://(?:[^@/]+@)?([^/:]+)", url) or re.match(r"^(?:[^@/]+@)?([^/:]+):", url)
    return m.group(1).lower() if m else ""


def collect(s: Session) -> Facts:
    on = modules.enabled(s)
    msg = messages.load_settings(s)
    mail = mailserver.load_config(s)
    if on.get("mail") and mail.send_via_own:
        email: Literal["none", "smtp", "own"] = "own"
    elif messages.email_ready(msg):
        email = "smtp"
    else:
        email = "none"
    whatsapp: Literal["off", "links", "api"] = "off"
    if on.get("messages"):
        whatsapp = "api" if messages.whatsapp_api_ready(msg) else "links"
    cfg = backup.load_config(s)
    return Facts(
        modules=on,
        club_name=club_settings.load(s, "look", club_settings.ClubLook).name,
        address_form="du" if address_form(s) == "du" else "sie",
        retention_years=archive.load(s).retention_years,
        signup_keep_days=consents.portal_settings(s).keep_days,
        message_keep_days=msg.keep_days,
        email=email,
        whatsapp=whatsapp,
        sepa=on.get("fees", False) and money.is_sepa_currency(club_settings.currency(s))
        and feeruns.fee_settings(s).direct_debit,
        backups_nightly=cfg.nightly,
        backup_keep_daily=cfg.keep_daily,
        backup_keep_monthly=cfg.keep_monthly,
        backup_host=_host(cfg.repo_url) if cfg.repo_url and cfg.repo_nightly else "",
        photos_consent=bool(on.get("homepage") and hp_topics.photos_topic(s)),
        results_consent=bool(on.get("competitions") and comp_settings.results_topic(s)),
    )
