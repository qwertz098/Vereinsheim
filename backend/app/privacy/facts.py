"""What the app itself knows for the privacy notice: which modules are on and how they are set up. Only settings of the
club, never member data (the AI prompt carries these facts; a test checks that no member data gets in).
"""

from typing import Literal

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import (
    archive,
    automails,
    backup,
    backupgit,
    consents,
    feeruns,
    filestore,
    mailserver,
    messages,
    modules,
    money,
)
from .. import settings as club_settings
from ..attendance import settings as att_settings
from ..badges import core as badges
from ..commands import address_form
from ..competitions import settings as comp_settings
from ..config import settings
from ..docslink import core as docs_core
from ..docslink.kinds import KINDS
from ..docslink.models import DocsCopy
from ..homepage import topics as hp_topics
from ..qualifications import core as qual_core
from ..shared import core as shared
from ..training import settings as training_settings
from ..vpn.models import VpnDevice


class Facts(BaseModel):
    local: bool  # the desktop app: one computer of the club, no server, nothing on the internet
    # the desktop app's folder for several computers (app/shared): none, all encrypted, or documents readable
    shared: Literal["none", "sealed", "readable"] = "none"
    files_encrypted: bool = True  # every stored file is encrypted (backup_files_update)
    modules: dict[str, bool]
    club_name: str
    address_form: Literal["sie", "du"]  # how German texts address the reader (setting "address")
    retention_years: int  # archive: kept after the end of the year a membership ended (and its last fee)
    signup_keep_days: int  # sign-ups not accepted are deleted after this
    message_keep_days: int  # bodies and addresses in the message log are cleared after this
    email: Literal["none", "smtp", "own"]  # how e-mail leaves: not set up, an SMTP server, the club's own mail server
    auto_mails: list[automails.Kind]  # what is confirmed or asked by e-mail (consents: also where only by hand)
    mail_relay_host: str  # the club's own mail server hands outgoing mail to this provider ("" none)
    mail_lock_when_left: bool  # mailboxes of people who left are locked
    whatsapp: Literal["off", "links", "api"]  # api: WhatsApp Cloud API (Meta); links: possible from the sender's phone
    sepa: bool  # fees collected by SEPA direct debit
    backups: bool  # a backup key is set: without one no backup is made
    backups_nightly: bool
    backup_keep_daily: int
    backup_keep_monthly: int
    backup_host: str  # host of the Git server backups are pushed to ("" none)
    photos_consent: bool  # the website shows photos only with a chosen consent topic
    results_consent: bool  # competition results with names only with a chosen consent topic
    certificate_keep_months: int  # notes on police certificates go this long after the activity ended
    docs_kinds: list[str]  # kinds of documents with readable copies in the club's archive Docs (docslink/kinds.py)
    docs_reads_receipts: bool  # Docs reads a new receipt while it is booked (docslink/reading.py)
    coach_consents: bool  # coaches see who has not answered a consent text, and record the answer
    vpn: bool  # the club's own VPN has accesses (app/vpn)
    absences: bool  # members say in the members' area that they will not come to a training
    badge_coaches: bool  # coaches enter Sports Badge results through their link
    training_feedback: bool  # participants are asked for anonymous feedback on training sessions


def collect(s: Session) -> Facts:
    on = modules.enabled(s)
    msg = messages.load_settings(s)
    mail = mailserver.load_config(s)
    if mailserver.mail_transport(s) is not None:  # else sending falls back to the SMTP account (messages.py)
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
        local=settings().local,
        shared="none" if shared.view.mode == "off" else "readable" if shared.kept.readable else "sealed",
        files_encrypted=filestore.all_encrypted(s),
        modules=on,
        club_name=club_settings.load(s, "look", club_settings.ClubLook).name,
        address_form="du" if address_form(s) == "du" else "sie",
        retention_years=archive.load(s).retention_years,
        signup_keep_days=consents.portal_settings(s).keep_days,
        message_keep_days=msg.keep_days,
        email=email,
        auto_mails=[k for k in automails.KINDS if automails.on(s, k)
                    or (k == "consents" and messages.can_mail(s, links=True))],
        mail_relay_host=mail.relay_host if on.get("mail") and mail.outgoing == "relay" else "",
        mail_lock_when_left=mail.lock_when_left,
        whatsapp=whatsapp,
        sepa=on.get("fees", False) and money.is_sepa_currency(club_settings.currency(s))
        and feeruns.fee_settings(s).direct_debit,
        backups=bool(cfg.key_enc),
        backups_nightly=cfg.nightly and bool(cfg.key_enc),
        backup_keep_daily=cfg.keep_daily,
        backup_keep_monthly=cfg.keep_monthly,
        backup_host=backupgit.host_of(cfg.repo_url).lower(),  # also when only pushed by hand
        photos_consent=bool(on.get("homepage") and hp_topics.photos_topic(s)),
        results_consent=bool(on.get("competitions") and on.get("homepage") and comp_settings.results_topic(s)),
        certificate_keep_months=qual_core.load_settings(s).retention_months,
        docs_kinds=_docs_kinds(s, on),
        docs_reads_receipts=_docs_reads_receipts(s, on),
        coach_consents=att_settings.load(s).coach_consents,
        vpn=not settings().local and s.scalar(select(VpnDevice.id).limit(1)) is not None,
        absences=on.get("memberarea", False) and att_settings.load(s).member_absence,
        badge_coaches=not settings().local and on.get("badges", False)
        and badges.load_settings(s).coach_entries,
        training_feedback=not settings().local and on.get("training", False)
        and training_settings.load(s).participant_feedback,
    )


def _docs_reads_receipts(s: Session, on: dict[str, bool]) -> bool:
    """New receipts are read while they are booked (docslink/reading.py), not only where copies remain."""
    cfg = docs_core.load(s)
    return bool(cfg.url and cfg.on("receipt") and on.get("pettycash"))


def _docs_kinds(s: Session, on: dict[str, bool]) -> list[str]:
    """Kinds switched on whose module is on, and any with copies still in Docs (module or kind switched off since)."""
    cfg = docs_core.load(s)
    if not cfg.url:
        return []
    there = set(s.scalars(select(DocsCopy.kind).distinct()))
    return [k.key for k in KINDS.values() if k.key in there or (cfg.on(k.key) and (not k.module or on.get(k.module)))]
