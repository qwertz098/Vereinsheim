"""Texts and documents of assemblies: the invitation (e-mail text and the letter as PDF) and the minutes as PDF, in
the reader's language. Members are addressed in the texts of `messages.py` (German formal "de", informal "de@du")."""

import json
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import pdfs
from .. import settings as club_settings
from ..dates import local, shown, shown_time, today
from ..documents import letterhead_logo, signature
from ..i18n import message
from ..models import Member, MemberContact
from . import core, rules
from .models import AsmAttendee, AsmBody, AsmCandidate, AsmInvitation, AsmItem, AsmMeeting, AsmOffice

MAIL_FILES_LIMIT = 8 * 1024 * 1024  # attachments beyond this stay out of the e-mail (servers refuse large ones)


def club_name(s: Session) -> str:
    look = club_settings.load(s, "look", club_settings.ClubLook)
    return look.short_name or look.name


def _full_name(s: Session) -> str:
    return club_settings.load(s, "look", club_settings.ClubLook).name


def when(m: AsmMeeting, lang: str) -> str:
    day = shown(m.day, lang)
    if not m.start_time:
        return day
    if m.end_time:
        return message("asm_when_times", lang, day, m.start_time, m.end_time)
    return message("asm_when_time", lang, day, m.start_time)


def subject(m: AsmMeeting, lang: str, club: str) -> str:
    return message("asm_mail_subject", lang, club, m.title, shown(m.day, lang))


def agenda_lines(s: Session, m: AsmMeeting, lang: str) -> list[str]:
    items = list(s.scalars(select(AsmItem).where(AsmItem.meeting_id == m.id).order_by(AsmItem.pos, AsmItem.id)))
    return [message("asm_item_line", lang, n, i.title) for n, i in enumerate(items, start=1)]


def _facts(s: Session, m: AsmMeeting, b: AsmBody, lang: str) -> list[pdfs.Row]:
    rows: list[pdfs.Row] = [(message("asm_pdf_body", lang), b.name), (message("asm_pdf_when", lang), when(m, lang))]
    if m.kind == "extraordinary":
        rows.append((message("asm_pdf_kind", lang), message("asm_kind_extraordinary", lang)))
    if m.place:
        rows.append((message("asm_pdf_place", lang), m.place))
    if m.online_url:
        rows.append((message("asm_pdf_online", lang), m.online_url))
    return rows


def mail_text(s: Session, m: AsmMeeting, inv: AsmInvitation, lang: str, name: str) -> str:
    b = core.body_for(s, m.body_id)
    lines = [message("asm_mail_hello", lang, name), ""]
    if inv.guardian:
        minor = s.get(Member, inv.member_id) if inv.member_id else None
        lines.append(message("asm_mail_invite_guardian", lang, b.name, when(m, lang),
                             core.name_of(minor) if minor else ""))
    else:
        lines.append(message("asm_mail_invite", lang, b.name, when(m, lang)))
    lines.append("")
    lines.append(m.title)
    if m.place:
        lines.append(message("asm_mail_place", lang, m.place))
    if m.online_url:
        lines.append(message("asm_mail_online", lang, m.online_url))
    agenda = agenda_lines(s, m, lang)
    if agenda:
        lines += ["", message("asm_pdf_agenda", lang), *agenda]
    deadline = rules.motion_deadline(date.fromisoformat(m.day), b.motion_days)
    if deadline is not None:
        lines += ["", message("asm_mail_motions", lang, shown(deadline, lang))]
    if b.proxies:
        lines += ["", message("asm_mail_proxy", lang, b.proxy_limit)]
    if m.invite_note:
        lines += ["", m.invite_note]
    lines += ["", message("asm_mail_attached", lang)]
    return "\n".join(lines)


def _address(member: Member | None, contact: MemberContact | None) -> str:
    if member is None:
        return ""
    lines = [x for x in (member.street, f"{member.postcode} {member.city}".strip()) if x]
    return "\n".join(lines)


def invitation(s: Session, m: AsmMeeting, inv: AsmInvitation, member: Member | None, contact: MemberContact | None,
               lang: str) -> pdfs.Document:
    """The invitation as a letter: addressee, the meeting, the agenda, the motions' deadline, the note."""
    b = core.body_for(s, m.body_id)
    to: list[pdfs.Row] = [("", inv.name)]
    if inv.guardian and member is not None:
        to.append(("", message("asm_pdf_guardian_of", lang, core.name_of(member))))
    if address := _address(member, contact):
        to.append(("", address))
    sections = [pdfs.Section(message("asm_pdf_to", lang), to)]
    intro = (message("asm_pdf_invite_guardian", lang, b.name, core.name_of(member) if member else "")
             if inv.guardian else message("asm_pdf_invite", lang, b.name))
    sections.append(pdfs.Section(m.title, [("", intro), *_facts(s, m, b, lang)]))
    agenda = agenda_lines(s, m, lang)
    if agenda:
        sections.append(pdfs.Section(message("asm_pdf_agenda", lang), [("", line) for line in agenda]))
    extra: list[pdfs.Row] = []
    deadline = rules.motion_deadline(date.fromisoformat(m.day), b.motion_days)
    if deadline is not None:
        extra.append(("", message("asm_mail_motions", lang, shown(deadline, lang))))
    if b.proxies:
        extra.append(("", message("asm_mail_proxy", lang, b.proxy_limit)))
    if m.invite_note:
        extra.append(("", m.invite_note))
    if extra:
        sections.append(pdfs.Section(message("asm_pdf_notes", lang), extra))
    return pdfs.Document(title=message("asm_pdf_invitation", lang), club=_full_name(s), logo=letterhead_logo(s),
                         sections=sections, footer=message("asm_pdf_footer", lang, _full_name(s),
                                                           shown(today(), lang)),
                         transliteration_note=message("doc_transliterated", lang))


# --- the minutes -----------------------------------------------------------------------------------------------------

def _counts(i: AsmItem, lang: str) -> str:
    parts = [message("asm_count_yes", lang, i.yes or 0), message("asm_count_no", lang, i.no or 0),
             message("asm_count_abstain", lang, i.abstain or 0)]
    if i.invalid:
        parts.append(message("asm_count_invalid", lang, i.invalid))
    return ", ".join(parts)


def item_result(s: Session, i: AsmItem, b: AsmBody, lang: str) -> list[pdfs.Row]:
    """The result of an item as lines of the minutes."""
    rows: list[pdfs.Row] = []
    if i.voted_at is None:
        return rows
    majority = message(f"asm_majority_{i.majority}", lang)
    counted = b.abstentions_count if i.abstentions_count is None else i.abstentions_count
    how = message("asm_pdf_secret", lang) if i.secret else message("asm_pdf_open", lang)
    rows.append((message("asm_pdf_vote", lang), f"{how}; {majority}"
                 + (f"; {message('asm_pdf_abstentions_count', lang)}" if counted else "")))
    if i.present_votes is not None:
        rows.append((message("asm_pdf_present", lang), str(i.present_votes)))
    if i.kind == "election":
        office = s.get(AsmOffice, i.office_id) if i.office_id else None
        if office is not None:
            rows.append((message("asm_pdf_office", lang), f"{office.name} ({i.seats})"))
        for r in json.loads(i.rounds or "[]"):
            rows.append((message("asm_pdf_earlier_round", lang),
                         ", ".join(f"{c['name']}: {c['votes']}" for c in r.get("candidates", []))))
        for c in s.scalars(select(AsmCandidate).where(AsmCandidate.item_id == i.id).order_by(
                AsmCandidate.votes.desc(), AsmCandidate.sort, AsmCandidate.id)):
            state = ""
            if c.elected:
                state = message("asm_pdf_elected_accepted" if c.accepted else "asm_pdf_elected", lang)
            rows.append((c.name, f"{message('asm_count_votes', lang, c.votes or 0)} {state}".strip()))
        if i.no:
            rows.append((message("asm_pdf_against", lang), str(i.no)))
        if i.abstain:
            rows.append((message("asm_pdf_abstentions", lang), str(i.abstain)))
        if i.invalid:
            rows.append((message("asm_pdf_invalid", lang), str(i.invalid)))
    else:
        rows.append((message("asm_pdf_counts", lang), _counts(i, lang)))
    rows.append((message("asm_pdf_outcome", lang), message(f"asm_outcome_{i.outcome or 'none'}", lang)))
    if i.resolution:
        rows.append((message("asm_pdf_resolution", lang), i.resolution))
    return rows


def attendance_rows(s: Session, m: AsmMeeting, b: AsmBody, lang: str) -> list[pdfs.Row]:
    people = list(s.scalars(select(AsmAttendee).where(AsmAttendee.meeting_id == m.id).order_by(
        AsmAttendee.name.collate("vh_fold"), AsmAttendee.id)))
    by_id = {a.id: a for a in people}
    present = [a for a in people if a.role == "member"]
    guardians = [a for a in people if a.role == "guardian"]
    proxies = [a for a in people if a.role == "proxy"]
    guests = [a for a in people if a.role == "guest"]
    needed = rules.quorum_needed(b.quorum_kind, b.quorum_value, m.entitled_count)
    votes = core.present_votes(s, m.id)
    rows: list[pdfs.Row] = [(message("asm_pdf_entitled", lang), str(m.entitled_count)),
                            (message("asm_pdf_present_votes", lang), str(votes))]
    if b.quorum_kind != "none":
        rows.append((message("asm_pdf_quorum", lang), message(
            "asm_pdf_quorum_met" if votes >= needed else "asm_pdf_quorum_missed", lang, needed)))
    if present:
        rows.append((message("asm_pdf_members_present", lang), ", ".join(_left(a, lang) for a in present)))
    if guardians:
        rows.append((message("asm_pdf_guardians", lang), ", ".join(
            message("asm_pdf_for", lang, _left(a, lang), a.for_name) for a in guardians)))
    if proxies:
        rows.append((message("asm_pdf_proxies", lang), ", ".join(
            message("asm_pdf_represented", lang, a.name, by_id[a.holder_id].name if a.holder_id in by_id else "–")
            for a in proxies)))
    if guests:
        rows.append((message("asm_pdf_guests", lang), ", ".join(_left(a, lang) for a in guests)))
    return rows


def _left(a: AsmAttendee, lang: str) -> str:
    if a.left_at is None:
        return a.name
    return message("asm_pdf_left", lang, a.name, f"{local(a.left_at):%H:%M}")


def minutes(s: Session, m: AsmMeeting, lang: str, final: bool) -> pdfs.Document:
    b = core.body_for(s, m.body_id)
    facts = _facts(s, m, b, lang)
    if m.opened_at:
        facts.append((message("asm_pdf_opened", lang), shown_time(m.opened_at, lang)))
    if m.closed_at:
        facts.append((message("asm_pdf_closed", lang), shown_time(m.closed_at, lang)))
    if m.chair_name:
        facts.append((message("asm_pdf_chair", lang), m.chair_name))
    if m.taker_name:
        facts.append((message("asm_pdf_taker", lang), m.taker_name))
    if m.invited_on:
        facts.append((message("asm_pdf_invited_on", lang), shown(m.invited_on, lang)))
    sections = [pdfs.Section(m.title, facts),
                pdfs.Section(message("asm_pdf_attendance", lang), attendance_rows(s, m, b, lang))]
    if m.minutes_intro:
        sections.append(pdfs.Section(message("asm_pdf_intro", lang), [("", m.minutes_intro)]))
    items = list(s.scalars(select(AsmItem).where(AsmItem.meeting_id == m.id).order_by(AsmItem.pos, AsmItem.id)))
    for n, i in enumerate(items, start=1):
        rows: list[pdfs.Row] = []
        if i.notes:
            rows.append(("", i.notes))
        rows += item_result(s, i, b, lang)
        if not rows:
            rows.append(("", message("asm_pdf_no_notes", lang)))
        sections.append(pdfs.Section(message("asm_item_line", lang, n, i.title), rows))
    if m.minutes_end:
        sections.append(pdfs.Section(message("asm_pdf_end", lang), [("", m.minutes_end)]))
    sigs = []
    for raw, by, at, caption in ((m.chair_signature, m.chair_signed_by, m.chair_signed_at, "asm_pdf_chair"),
                                 (m.taker_signature, m.taker_signed_by, m.taker_signed_at, "asm_pdf_taker")):
        if raw is None:
            continue
        sig = signature(json.loads(raw), lang, by, shown_time(at, lang) if at else "", message(caption, lang))
        if sig is not None:
            sigs.append(sig)
    if sigs:
        sections.append(pdfs.Section(message("asm_pdf_signatures", lang), signatures=sigs, keep_together=True))
    footer = message("asm_pdf_footer", lang, _full_name(s), shown(today(), lang))
    if not final:
        footer = f"{message('asm_pdf_draft', lang)} · {footer}"
    return pdfs.Document(title=message("asm_pdf_minutes", lang), club=_full_name(s), logo=letterhead_logo(s),
                         sections=sections, footer=footer, transliteration_note=message("doc_transliterated", lang))


def summary(s: Session, m: AsmMeeting, lang: str, with_names: bool) -> tuple[str, str, str]:
    """Title, summary and Markdown body of a post for the website: the resolutions and elections, names of those
    elected only when asked (the editors check before publishing)."""
    b = core.body_for(s, m.body_id)
    title = message("asm_post_title", lang, m.title, shown(m.day, lang))
    lines = [message("asm_post_intro", lang, b.name, shown(m.day, lang)), ""]
    for i in s.scalars(select(AsmItem).where(AsmItem.meeting_id == m.id).order_by(AsmItem.pos, AsmItem.id)):
        if i.voted_at is None:
            continue
        outcome = f"asm_outcome_{i.outcome or 'none'}"
        if i.kind == "election":
            office = s.get(AsmOffice, i.office_id) if i.office_id else None
            elected = [c.name for c in s.scalars(select(AsmCandidate).where(
                AsmCandidate.item_id == i.id, AsmCandidate.elected.is_(True)).order_by(AsmCandidate.sort))]
            if with_names and elected:
                office_name = office.name if office else i.title
                lines.append(f"- {message('asm_post_elected', lang, office_name, ', '.join(elected))}")
            else:
                lines.append(f"- {i.title}: {message(outcome, lang)}")
        else:
            lines.append(f"- {i.title}: {message(outcome, lang)}")
            if i.resolution and i.outcome == "adopted":
                lines.append(f"  {i.resolution}")
    return title[:200], message("asm_post_summary", lang, b.name, shown(m.day, lang))[:300], "\n".join(lines)
