"""What the administration, the coach's link, the members' group changes, the daily job and the coach payments share:
the settings, who leads which group and which groups have minors today, what each person needs and holds, the
traffic lights, the check when somebody becomes coach or helper, the reminders, and forgetting a member.

Settings (stored setting "qualifications"): days ahead for reminders, re-check interval and the greatest age of a
certificate when shown, how long certificate notes stay after the last activity, what coaches and helpers of groups
with minors need, whether assigning one without it warns or is refused, and who gets reminders."""

import json
import logging
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from .. import archive, config, filestore, messages, modules, roles
from .. import settings as club_settings
from ..commands import CommandError, Context
from ..dates import parse, shown, today
from ..db import fold
from ..i18n import LANGUAGES, message
from ..members import group_current, member_current
from ..models import AdminUser, Member, MemberGroup, Message, MessageRecipient, SportGroup, StoredFile
from . import rules
from .models import QualCertificate, QualPerson, QualRecord, QualReminder, QualType

log = logging.getLogger("vereinsheim.qualifications")

TAG = "qualifications"
KEY = "qualifications"
CERT_RIGHT = "qualifications.certificates"
LEAD_ROLES = ("coach", "helper")
LevelSetting = Literal["none", "declaration", "certificate"]


class QualSettings(BaseModel):
    days_ahead: int = 60  # reminders and amber from this many days before the last valid day
    recheck_years: int = 5  # a new police certificate after this many years (agreements with the youth welfare office)
    max_age_months: int = 3  # a certificate shown may be at most this old (from its date of issue)
    retention_months: int = 6  # certificate notes go this long after the last activity (§ 72a (5): at most six)
    coach_needs: LevelSetting = "certificate"  # coaches of groups with minors
    helper_needs: LevelSetting = "certificate"  # helpers of groups with minors
    lead_check: Literal["off", "warn", "block"] = "warn"  # assigning a lead without the proof
    remind_people: bool = True  # e-mail the person about their own expiring items (duty)
    remind_board: bool = True  # a digest to the administrators with the right "qualifications"
    language: str = Field(default="en")  # language of reminders to people without a language of their own


def load_settings(s: Session) -> QualSettings:
    return club_settings.load(s, KEY, QualSettings)


def require(ctx: Context) -> Session:
    modules.require(ctx, "qualifications")
    return ctx.session


def may_certificates(ctx: Context) -> bool:
    return ctx.rights is None or roles.allows(ctx.rights, CERT_RIGHT)


def require_certificates(ctx: Context) -> None:
    if not may_certificates(ctx):
        raise CommandError("forbidden", 403)


def name_of(m: Member) -> str:
    return f"{m.first_name} {m.last_name}"


# --- who leads which group, which groups have minors -----------------------------------------------------------------

def minors_groups(s: Session, day: date) -> set[int]:
    """Groups with at least one participant under 18 on `day` (a member of the club on that day, not archived)."""
    limit = rules.add_years(day, -rules.ADULT).isoformat()  # born after this day: under 18
    d = day.isoformat()
    return set(s.scalars(select(MemberGroup.group_id).join(Member, Member.id == MemberGroup.member_id).where(
        MemberGroup.role == "participant", group_current(d), member_current(d), Member.archived_on.is_(None),
        Member.birth_date.is_not(None), Member.birth_date > limit).distinct()))


def leads(s: Session, day: date, member_ids: list[int] | None = None) -> dict[int, list[rules.Lead]]:
    """Member id -> the groups they lead on `day` (coach before helper in the same group)."""
    d = day.isoformat()
    minors = minors_groups(s, day)
    query = select(MemberGroup.member_id, MemberGroup.group_id, MemberGroup.role).join(
        Member, Member.id == MemberGroup.member_id).where(
        MemberGroup.role.in_(LEAD_ROLES), group_current(d), member_current(d), Member.archived_on.is_(None))
    if member_ids is not None:
        query = query.where(MemberGroup.member_id.in_(member_ids))
    roles_of: dict[int, dict[int, str]] = {}
    for mid, gid, role in s.execute(query).all():
        mine = roles_of.setdefault(mid, {})
        if mine.get(gid) != "coach":
            mine[gid] = role
    return {mid: [rules.Lead(gid, role, gid in minors) for gid, role in sorted(groups.items())]
            for mid, groups in roles_of.items()}


def overrides(s: Session, member_ids: list[int] | None = None) -> dict[int, QualPerson]:
    query = select(QualPerson)
    if member_ids is not None:
        query = query.where(QualPerson.member_id.in_(member_ids))
    return {p.member_id: p for p in s.scalars(query)}


def needed_of(cfg: QualSettings, member_leads: list[rules.Lead], person: QualPerson | None) -> rules.Level:
    return rules.needed(member_leads, cfg.coach_needs, cfg.helper_needs, person.requirement if person else "auto")


# --- records ---------------------------------------------------------------------------------------------------------

def current_records(s: Session, member_ids: list[int] | None = None) -> list[QualRecord]:
    """The records nobody renews (each person's newest of a chain)."""
    renewed = select(QualRecord.renews_id).where(QualRecord.renews_id.is_not(None))
    query = select(QualRecord).where(QualRecord.id.not_in(renewed))
    if member_ids is not None:
        query = query.where(QualRecord.member_id.in_(member_ids))
    return list(s.scalars(query.order_by(QualRecord.member_id, QualRecord.obtained_on.desc(), QualRecord.id.desc())))


def record_state(r: QualRecord, cfg: QualSettings, day: date) -> rules.State:
    return rules.state(parse(r.valid_until), day, cfg.days_ahead)


def renewed_ids(s: Session, ids: list[int]) -> set[int]:
    return {i for i in s.scalars(select(QualRecord.renews_id).where(QualRecord.renews_id.in_(ids))) if i}


# --- certificates ----------------------------------------------------------------------------------------------------

@dataclass
class Proof:
    """What a person needs and how their proof stands: `state` valid | due | expired | missing | entries (a
    certificate with relevant entries) | not_required; `until` the last day it counts; `kind` certificate |
    declaration | "" (none)."""

    needed: rules.Level
    state: str
    until: date | None
    kind: str
    leads: list[rules.Lead] = field(default_factory=list)


def proof(cfg: QualSettings, certs: list[QualCertificate], need: rules.Level, day: date,
          member_leads: list[rules.Lead] | None = None) -> Proof:
    """The state of a person's proof against what they need (`certs` all their rows)."""
    papers = sorted((c for c in certs if c.kind == "certificate"), key=lambda c: (c.issued_on or "", c.id))
    declarations = sorted((c for c in certs if c.kind == "declaration"), key=lambda c: (c.seen_on, c.id))
    cert = papers[-1] if papers else None
    decl = declarations[-1] if declarations else None
    cert_until = rules.certificate_until(date.fromisoformat(cert.issued_on), cfg.recheck_years) \
        if cert and cert.issued_on else None
    decl_until = rules.certificate_until(date.fromisoformat(decl.seen_on), cfg.recheck_years) if decl else None
    leads_ = member_leads or []
    if cert is not None and not cert.clear:
        return Proof(need, "entries", cert_until, "certificate", leads_)
    options: list[tuple[date, str]] = []
    if cert_until is not None:
        options.append((cert_until, "certificate"))
    if decl_until is not None and need != "certificate":
        options.append((decl_until, "declaration"))
    if need == "none":
        best = max(options) if options else None
        return Proof(need, "not_required", best[0] if best else None, best[1] if best else "", leads_)
    if not options:
        return Proof(need, "missing", None, "", leads_)
    until, kind = max(options)
    return Proof(need, rules.state(until, day, cfg.days_ahead), until, kind, leads_)


def certificates_of(s: Session, member_ids: list[int]) -> dict[int, list[QualCertificate]]:
    out: dict[int, list[QualCertificate]] = {}
    for c in s.scalars(select(QualCertificate).where(QualCertificate.member_id.in_(member_ids))):
        out.setdefault(c.member_id, []).append(c)
    return out


def proofs(s: Session, member_ids: list[int], day: date) -> dict[int, Proof]:
    cfg = load_settings(s)
    led = leads(s, day, member_ids)
    over = overrides(s, member_ids)
    certs = certificates_of(s, member_ids)
    return {mid: proof(cfg, certs.get(mid, []), needed_of(cfg, led.get(mid, []), over.get(mid)), day,
                       led.get(mid, [])) for mid in member_ids}


# --- becoming coach or helper (members.LEAD_HOOKS) --------------------------------------------------------------------

def lead_problem(s: Session, member_id: int | None, added: list[tuple[int, str]]) -> tuple[rules.Level, list[str]]:
    """For new leads (group id, role): what they need in groups with minors today, and the names of those groups when
    the person has no valid proof of it (an empty list: fine)."""
    day = today()
    minors = minors_groups(s, day)
    cfg = load_settings(s)
    relevant = [rules.Lead(gid, role, True) for gid, role in added if gid in minors and role in LEAD_ROLES]
    person = s.get(QualPerson, member_id) if member_id else None
    need = needed_of(cfg, relevant, person)
    if not relevant or need == "none":
        return need, []
    certs = certificates_of(s, [member_id]).get(member_id, []) if member_id else []
    if proof(cfg, certs, need, day).state in ("valid", "due"):
        return need, []
    names = dict(s.execute(select(SportGroup.id, SportGroup.name).where(
        SportGroup.id.in_([x.group_id for x in relevant]))).all())
    return need, sorted(names.values(), key=fold)


def check_leads(s: Session, m: Member, added: list[tuple[int, str]]) -> None:
    """Refuse making somebody coach or helper of a group with minors without a valid proof (setting "block"); with
    "warn" the web app asks first (qualification_lead_check) and the server lets it pass."""
    if not modules.enabled(s).get("qualifications"):
        return
    if load_settings(s).lead_check != "block":
        return
    _, names = lead_problem(s, m.id, added)
    if names:
        raise CommandError("qual_lead_blocked", 409, ", ".join(names))


# --- coaching licences for the coach payments ------------------------------------------------------------------------

def coaching_licences(s: Session, member_ids: set[int]) -> dict[int, list[str]]:
    """Member id -> names of their coaching licences valid today (types marked "coaching licence")."""
    if not modules.enabled(s).get("qualifications") or not member_ids:
        return {}
    d = today().isoformat()
    renewed = select(QualRecord.renews_id).where(QualRecord.renews_id.is_not(None))
    out: dict[int, list[str]] = {}
    for mid, name in s.execute(select(QualRecord.member_id, QualType.name).join(QualType).where(
            QualRecord.member_id.in_(member_ids), QualType.coaching.is_(True), QualRecord.id.not_in(renewed),
            QualRecord.obtained_on <= d, or_(QualRecord.valid_until.is_(None), QualRecord.valid_until >= d))
            .order_by(QualType.sort, QualType.name.collate("vh_fold"))).all():
        if name not in out.setdefault(mid, []):
            out[mid].append(name)
    return out


# --- forgetting ------------------------------------------------------------------------------------------------------

def delete_scan(s: Session, r: QualRecord) -> None:
    if r.scan_file_id:
        row = s.get(StoredFile, r.scan_file_id)
        r.scan_file_id = None
        s.flush()
        if row is not None:
            filestore.delete(s, row)


@archive.on_forget
def forget_member(s: Session, member_id: int) -> None:
    """A member deleted for good: their qualifications with the scans, the certificate notes, their setting and the
    reminders go (nothing of them is kept: unlike results, these are no club history)."""
    for r in s.scalars(select(QualRecord).where(QualRecord.member_id == member_id)):
        delete_scan(s, r)
    s.execute(delete(QualRecord).where(QualRecord.member_id == member_id, QualRecord.renews_id.is_not(None)))
    s.execute(delete(QualRecord).where(QualRecord.member_id == member_id))
    s.execute(delete(QualCertificate).where(QualCertificate.member_id == member_id))
    s.execute(delete(QualPerson).where(QualPerson.member_id == member_id))
    s.execute(delete(QualReminder).where(QualReminder.member_id == member_id))


def left_days(s: Session, member_ids: list[int], day: date) -> dict[int, str]:
    """Member id -> the day they left the club, withdrew or were archived (only those gone by `day`)."""
    out: dict[int, str] = {}
    for mid, *days in s.execute(select(Member.id, Member.left_on, Member.withdrawn_on, Member.archived_on).where(
            Member.id.in_(member_ids))).all():
        gone = [d for d in days if d]
        if gone and min(gone) < day.isoformat():
            out[mid] = min(gone)
    return out


def last_lead_day(s: Session, member_ids: list[int], day: date) -> dict[int, str | None]:
    """Member id -> the last day they led a group (today or later while they lead; None: never led). Leaving the club
    ends it, also when the group still names them."""
    out: dict[int, str | None] = {mid: None for mid in member_ids}
    for mid, until, since in s.execute(select(MemberGroup.member_id, MemberGroup.until, MemberGroup.since).where(
            MemberGroup.member_id.in_(member_ids), MemberGroup.role.in_(LEAD_ROLES))).all():
        last = until or max(day.isoformat(), since)
        if out[mid] is None or last > (out[mid] or ""):
            out[mid] = last
    for mid, gone in left_days(s, member_ids, day).items():
        if (last_led := out[mid]) is not None:
            out[mid] = min(last_led, gone)
    return out


def retention(s: Session, day: date) -> int:
    """Certificate notes go `retention_months` after the person's last activity as coach or helper (§ 72a (5) SGB
    VIII: at the latest six months after it), or after they were seen when that was later: somebody who never took up
    an activity, or a fresh certificate shown before coming back. People the board set to need a proof keep theirs
    while they are in the club. The job of the last day of the six months takes them, not the one after it. Returns how
    many went."""
    cfg = load_settings(s)
    mids = list(s.scalars(select(QualCertificate.member_id).distinct()))
    if not mids:
        return 0
    kept = {p.member_id for p in overrides(s, mids).values() if p.requirement in ("declaration", "certificate")}
    d = day.isoformat()
    last = last_lead_day(s, mids, day)
    gone_on = left_days(s, mids, day)
    gone = 0
    for mid, certs in certificates_of(s, mids).items():
        if mid in kept and mid not in gone_on:
            continue
        ended = (gone_on[mid] if mid in kept else last[mid]) or ""
        past = [c for c in certs if (since := max(ended, c.seen_on)) < d
                and rules.add_months(date.fromisoformat(since), cfg.retention_months) <= day]
        for c in past:
            s.delete(c)
        gone += len(past)
        if past and len(past) == len(certs):
            s.execute(delete(QualReminder).where(QualReminder.subject == "certificate", QualReminder.ref_id == mid))
    s.flush()
    return gone


@archive.on_daily
def daily(s: Session, _years: int, day: date) -> None:
    """The module's part of the daily job: certificate notes past their time go, then the reminders (in a savepoint
    of their own, so a failure there never takes the archive's marks with it). The notes go also with the module
    switched off: the law's time limit does not wait for it."""
    gone = retention(s, day)
    if gone:
        log.info("%d certificate notes deleted after the end of the activity", gone)
    if not modules.enabled(s).get("qualifications"):
        return
    try:
        with s.begin_nested():
            sent = remind(s, day)
        if sent:
            log.info("%d qualification reminders queued", sent)
    except Exception:
        log.exception("qualification reminders failed")


# --- reminders -------------------------------------------------------------------------------------------------------

@dataclass
class Due:
    subject: str  # record | certificate
    ref_id: int
    member_id: int
    due_on: str
    stage: str  # due | expired | missing


def due_items(s: Session, day: date, certificates: bool = True) -> list[Due]:
    """What is due now: current records of today's members within the days ahead, or expired within as many days;
    proofs people need likewise, and missing ones (for the board)."""
    cfg = load_settings(s)
    d = day.isoformat()
    members = {m.id for m in s.scalars(select(Member).where(member_current(d), Member.archived_on.is_(None)))}
    out: list[Due] = []
    back = (day - timedelta(days=cfg.days_ahead)).isoformat()
    for r in current_records(s, sorted(members)):
        st = record_state(r, cfg, day)
        if st == "due" or (st == "expired" and (r.valid_until or "") >= back):
            out.append(Due("record", r.id, r.member_id, r.valid_until or "", st))
    if certificates:
        led = leads(s, day)
        over = overrides(s)
        ids = sorted((set(led) | {m for m, p in over.items() if p.requirement in ("declaration", "certificate")})
                     & members)
        certs = certificates_of(s, ids)
        for mid in ids:
            need = needed_of(cfg, led.get(mid, []), over.get(mid))
            if need == "none":
                continue
            p = proof(cfg, certs.get(mid, []), need, day)
            until = p.until.isoformat() if p.until else ""
            if p.state == "missing":
                out.append(Due("certificate", mid, mid, "", "missing"))
            elif p.state == "due" or (p.state == "expired" and until >= back):
                out.append(Due("certificate", mid, mid, until, p.state))
    return out


def _new(s: Session, item: Due, audience: str, day: date) -> QualReminder | None:
    exists = s.scalar(select(QualReminder.id).where(
        QualReminder.subject == item.subject, QualReminder.ref_id == item.ref_id, QualReminder.due_on == item.due_on,
        QualReminder.stage == item.stage, QualReminder.audience == audience))
    if exists is not None:
        return None
    row = QualReminder(subject=item.subject, ref_id=item.ref_id, member_id=item.member_id, due_on=item.due_on,
                       stage=item.stage, audience=audience, sent_on=day.isoformat())
    s.add(row)
    s.flush()
    return row


def digest_admins(s: Session) -> list[tuple[AdminUser, bool]]:
    """Administrators who get the board's digest (enabled, with an e-mail address and the right "qualifications"),
    each with whether they may read certificate notes."""
    out = []
    for a in s.scalars(select(AdminUser).where(AdminUser.disabled.is_(False), AdminUser.email != "")
                       .order_by(AdminUser.id)):
        rights = roles.rights_of(roles.parse(a.roles))
        if roles.allows(rights, TAG):
            out.append((a, roles.allows(rights, CERT_RIGHT)))
    return out


def remind(s: Session, day: date) -> int:
    """Queue the reminders that are new today (each item once per due day, stage and audience): an e-mail to the
    person about their own item (kind "duty") and one digest to the administrators. Only with the module "Messages"
    and a mail server; otherwise nothing is marked, so they go once e-mail is set up. Returns how many e-mails."""
    cfg = load_settings(s)
    if not (cfg.remind_people or cfg.remind_board) or not modules.enabled(s).get("messages"):
        return 0
    sending = messages.sending_settings(s)
    if not messages.email_ready(sending):
        return 0
    items = due_items(s, day)
    lang = cfg.language if cfg.language in LANGUAGES else "en"
    look = club_settings.load(s, "look", club_settings.ClubLook)
    club = look.short_name or look.name
    recipients: list[MessageRecipient] = []
    if cfg.remind_people:
        for item in items:
            if item.stage == "missing":
                continue
            m = s.get(Member, item.member_id)
            if m is None or not m.email:
                continue
            row = _new(s, item, "person", day)
            if row is None:
                continue
            recipients.append(MessageRecipient(
                member_id=m.id, name=name_of(m), channel="email", address=m.email,
                lang=m.language if m.language in LANGUAGES else lang, status="pending",
                people=json.dumps([f"m{m.id}"]), as_member=True, mail_ref=f"qualremind:{row.id}"))
    if cfg.remind_board and not config.settings().local:  # the desktop app has nobody but who works at it
        admins = digest_admins(s)  # nothing is marked that nobody would get
        any_full = any(full for _, full in admins)
        fresh = [r for item in items if admins and (item.subject == "record" or any_full)
                 and (r := _new(s, item, "board", day)) is not None]
        if fresh:
            stamp = int(day.strftime("%Y%m%d"))
            has_licences = any(r.subject == "record" for r in fresh)
            for admin, full in admins:
                if not full and not has_licences:
                    continue
                recipients.append(MessageRecipient(
                    name=admin.name or admin.login, channel="email", address=admin.email,
                    lang=admin.language if admin.language in LANGUAGES else lang, status="pending", people="[]",
                    mail_ref=f"{'qualdigest' if full else 'qualdigestlic'}:{stamp}"))
    if not recipients:
        return 0
    msg = Message(created_by="system", audience_kind="members",
                  **messages.named(sorted({(r.member_id, r.name) for r in recipients}, key=lambda x: x[1])),
                  channels="email", subject=message("qual_mail_log_subject", lang, club),
                  body=message("qual_mail_log_body", lang, shown(day, lang)), reply_to=sending.reply_to, lang=lang,
                  kind="duty", route="email")
    s.add(msg)
    s.flush()
    for rec in recipients:
        rec.message_id = msg.id
        s.add(rec)
    s.flush()
    messages.start_job(Context(session=s, actor="system", via="system"), msg)
    return len(recipients)


def _whats(s: Session, rows: list[QualReminder], lang: str) -> dict[int, str]:
    """Reminder id -> the name of what it is about: the record's kind, or which proof."""
    types = dict(s.execute(select(QualRecord.id, QualType.name).join(QualType).where(
        QualRecord.id.in_([r.ref_id for r in rows if r.subject == "record"]))).all())
    kinds = _proof_kinds(s, [r for r in rows if r.subject == "certificate"])
    return {r.id: types.get(r.ref_id, "") if r.subject == "record" else message(f"qual_mail_{kinds[r.id]}", lang)
            for r in rows}


def _proof_kinds(s: Session, rows: list[QualReminder]) -> dict[int, str]:
    """Reminder id -> which proof it is about: the one that runs out, or, when it is missing, the one they need."""
    found = proofs(s, sorted({r.member_id for r in rows if r.member_id is not None}), today()) if rows else {}
    out = {}
    for r in rows:
        pr = found.get(r.member_id or 0)
        out[r.id] = "declaration" if pr and (pr.kind or pr.needed) == "declaration" else "certificate"
    return out


def reminder_mail(s: Session, reminder_id: int, lang: str, name: str) -> tuple[str, str, list[tuple[str, str, bytes]]]:
    """The e-mail to a person about one own item (messages.MAIL_BUILDERS "qualremind")."""
    row = s.get(QualReminder, reminder_id)
    if row is None:
        return message("qual_mail_gone", lang), "", []
    look = club_settings.load(s, "look", club_settings.ClubLook)
    what = _whats(s, [row], lang)[row.id]
    until = shown(row.due_on, lang)
    key = "qual_mail_body_expired" if row.stage == "expired" else "qual_mail_body_due"
    lines = [message("qual_mail_hello", lang, name), "", message(key, lang, what, until)]
    if row.subject == "certificate":
        lines += ["", message(f"qual_mail_{_proof_kinds(s, [row])[row.id]}_how", lang,
                              load_settings(s).max_age_months)]
    else:
        lines += ["", message("qual_mail_record_how", lang)]
    return message("qual_mail_subject", lang, look.short_name or look.name, what), "\n".join(lines), []


def reminder_withdrawn(s: Session, reminder_id: int) -> str:
    """A reminder whose item is gone, was renewed, has another last day by now or is not needed any more does not go
    out."""
    row = s.get(QualReminder, reminder_id)
    if row is None:
        return "qual_withdrawn"
    if row.subject == "record":
        r = s.get(QualRecord, row.ref_id)
        if r is None or (r.valid_until or "") != row.due_on or renewed_ids(s, [r.id]):
            return "qual_withdrawn"
    elif row.member_id is not None:
        pr = proofs(s, [row.member_id], today())[row.member_id]
        if pr.needed == "none" or (pr.until.isoformat() if pr.until else "") != row.due_on:
            return "qual_withdrawn"
    return ""


def _digest(s: Session, stamp: int, lang: str, full: bool) -> tuple[str, str, list[tuple[str, str, bytes]]]:
    day = date(stamp // 10000, stamp // 100 % 100, stamp % 100).isoformat()
    rows = list(s.scalars(select(QualReminder).where(QualReminder.audience == "board", QualReminder.sent_on == day)
                          .order_by(QualReminder.stage, QualReminder.due_on, QualReminder.id)))
    if not full:
        rows = [r for r in rows if r.subject == "record"]
    look = club_settings.load(s, "look", club_settings.ClubLook)
    names = {m.id: name_of(m) for m in s.scalars(select(Member).where(
        Member.id.in_([r.member_id for r in rows if r.member_id])))}
    whats = _whats(s, rows, lang)
    lines = [message("qual_digest_intro", lang, shown(day, lang)), ""]
    for stage in ("expired", "due", "missing"):
        mine = [r for r in rows if r.stage == stage]
        if not mine:
            continue
        lines.append(message(f"qual_digest_{stage}", lang))
        for r in mine:
            who = names.get(r.member_id or 0, message("qual_deleted_person", lang))
            lines.append(f"- {who}: {whats[r.id]}" + (f" ({shown(r.due_on, lang)})" if r.due_on else ""))
        lines.append("")
    lines.append(message("qual_digest_outro", lang))
    return message("qual_digest_subject", lang, look.short_name or look.name), "\n".join(lines), []


def digest_mail(s: Session, stamp: int, lang: str, _name: str) -> tuple[str, str, list[tuple[str, str, bytes]]]:
    return _digest(s, stamp, lang, True)


def digest_licences_mail(s: Session, stamp: int, lang: str,
                         _name: str) -> tuple[str, str, list[tuple[str, str, bytes]]]:
    return _digest(s, stamp, lang, False)


def never_withdrawn(_s: Session, _ident: int) -> str:
    return ""


messages.MAIL_BUILDERS["qualremind"] = (reminder_mail, reminder_withdrawn)
messages.MAIL_BUILDERS["qualdigest"] = (digest_mail, never_withdrawn)
messages.MAIL_BUILDERS["qualdigestlic"] = (digest_licences_mail, never_withdrawn)
messages.MAIL_FOOTERS.update(qualdigest="qual_digest_footer", qualdigestlic="qual_digest_footer")


def _register() -> None:
    """Hooks into the members' group changes and the coach payments (they do not import this module)."""
    from .. import members
    from ..coachpay import core as coachpay

    if check_leads not in members.LEAD_HOOKS:
        members.LEAD_HOOKS.append(check_leads)
    if coaching_licences not in coachpay.PERSON_LABELS:
        coachpay.PERSON_LABELS.append(coaching_licences)


_register()
