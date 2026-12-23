"""Texts and documents of assemblies: the invitation (e-mail text and the letter as PDF) and the minutes as PDF, in
the reader's language. Members are addressed in the texts of `messages.py` (German formal "de", informal "de@du")."""

import io
import json
from dataclasses import dataclass, field
from datetime import date

from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import filestore, letterhead, owntexts, pdfs, richtext
from .. import settings as club_settings
from ..dates import local, shown, shown_time
from ..documents import signature
from ..feeruns import fee_settings
from ..i18n import message
from ..models import Member, StoredFile
from ..payrequests import postal_address
from . import core, rules
from .models import AsmAttachment, AsmAttendee, AsmBody, AsmCandidate, AsmInvitation, AsmItem, AsmMeeting, AsmMotion

# Attachments beyond this stay out of the e-mail: many servers take 10 MB, and encoded (base64) files are a third
# larger; with the text and the invitation's own PDF this stays below.
MAIL_FILES_LIMIT = 13 * 1024 * 1024 // 2


Pictures = dict[int, tuple[str, bytes]]
PICTURE_SIDE, PICTURES_LIMIT = 1200, 3 * 1024 * 1024  # pixels; all pictures of an invitation together
# The pictures made last: an invitation goes to one recipient after the other (meetings.forget_attached drops them).
_made: tuple[tuple, Pictures] | None = None


@dataclass(frozen=True)
class Look:
    """What every letter needs, loaded once for many."""

    head: pdfs.Letterhead
    own: owntexts.Texts
    home: str  # the club's country: only other ones are printed in an address
    pictures: Pictures = field(default_factory=dict)  # those the invitation's texts show


def look(s: Session, m: AsmMeeting) -> Look:
    return Look(letterhead.head(s), owntexts.load(s), fee_settings(s).creditor_country,
                pictures(s, m, invitation_texts(s, m), PICTURES_LIMIT))


# --- the texts (Markdown) and the pictures they show: attachments of the meeting, picture:<attachment's id> -----------

def invitation_texts(s: Session, m: AsmMeeting) -> list[str]:
    return [m.invite_note, *s.scalars(select(AsmItem.description).where(AsmItem.meeting_id == m.id)),
            *s.scalars(select(AsmMotion.text).where(AsmMotion.meeting_id == m.id))]


def minutes_texts(s: Session, m: AsmMeeting) -> list[str]:
    return [m.minutes_intro, m.minutes_end, *(x for i in s.scalars(select(AsmItem).where(AsmItem.meeting_id == m.id))
                                              for x in (i.notes, i.resolution))]


def forget_pictures() -> None:
    global _made
    _made = None


def pictures(s: Session, m: AsmMeeting, texts: list[str], limit: int | None = None) -> Pictures:
    """The pictures of these texts, small enough to print and to send (together at most `limit` bytes)."""
    global _made
    wanted = {n for text in texts for n in richtext.pictures(text)}
    rows = [(number, f) for number, f in s.execute(select(AsmAttachment.id, StoredFile).join(
            StoredFile, StoredFile.id == AsmAttachment.file_id).where(
            AsmAttachment.meeting_id == m.id, AsmAttachment.id.in_(wanted)).order_by(AsmAttachment.id))
        if f.media_type.startswith("image/")]
    key = (limit, *((number, f.location) for number, f in rows))
    if _made is not None and _made[0] == key:
        return _made[1]
    out: Pictures = {}
    total = 0
    for number, f in rows:
        with Image.open(io.BytesIO(filestore.read(f))) as image:
            clear = image.convert("RGBA")
            shown_ = Image.new("RGB", clear.size, "white")  # what is transparent is white on paper
            shown_.paste(clear, mask=clear.getchannel("A"))
            shown_.thumbnail((PICTURE_SIDE, PICTURE_SIDE))
            data = io.BytesIO()
            shown_.save(data, "JPEG", quality=85)
        total += len(data.getvalue())
        if limit is not None and total > limit:
            break
        out[number] = ("image/jpeg", data.getvalue())
    _made = key, out
    return out


def club_name(s: Session) -> str:
    look = club_settings.load(s, "look", club_settings.ClubLook)
    return look.short_name or look.name


def when(m: AsmMeeting, lang: str) -> str:
    day = shown(m.day, lang)
    if not m.start_time:
        return day
    if m.end_time:
        return message("asm_when_times", lang, day, m.start_time, m.end_time)
    return message("asm_when_time", lang, day, m.start_time)


def subject(m: AsmMeeting, lang: str, club: str) -> str:
    return message("asm_mail_subject", lang, club, m.title, shown(m.day, lang))


def cancelled_subject(m: AsmMeeting, lang: str, club: str) -> str:
    return message("asm_mail_cancelled_subject", lang, club, m.title, shown(m.day, lang))


def agenda_lines(s: Session, m: AsmMeeting, lang: str, shown_: Pictures) -> list[tuple[str, list[str]]]:
    """The items as announced: the title line, and below it the item's text and the motion it deals with (a change
    of the statutes is announced with its wording)."""
    motions = {x.id: x for x in s.scalars(select(AsmMotion).where(AsmMotion.meeting_id == m.id))}
    out = []
    for n, i in enumerate(s.scalars(select(AsmItem).where(AsmItem.meeting_id == m.id).order_by(
            AsmItem.pos, AsmItem.id)), start=1):
        parts: list[str] = [richtext.Markdown(i.description.strip(), shown_)]
        motion = motions.get(i.motion_id or 0)
        if motion is not None and motion.status in ("received", "admitted"):
            parts += [message("asm_item_motion", lang, motion.title),
                      richtext.Markdown(motion.text.strip(), shown_)]
        out.append((message("asm_item_line", lang, n, i.title), [p for p in parts if p]))
    return out


def _invites(m: AsmMeeting, inv: AsmInvitation, member: Member | None, lang: str) -> str:
    """The sentence that invites, to the member or to a guardian."""
    if inv.guardian:
        return message("asm_mail_invite_guardian", lang, m.title, when(m, lang),
                       core.name_of(member) if member else "")
    return message("asm_mail_invite", lang, m.title, when(m, lang))


def _good_to_know(m: AsmMeeting, b: AsmBody, inv: AsmInvitation, member: Member | None, lang: str,
                  shown_: Pictures) -> list[str]:
    out: list[str] = []
    resting = member is not None and core.rests_without_vote(b, m, member)
    if resting and member is not None:
        out.append(message("asm_mail_resting_guardian", lang, core.name_of(member)) if inv.guardian
                   else message("asm_mail_resting", lang))
    deadline = rules.motion_deadline(date.fromisoformat(m.day), b.motion_days)
    if deadline is not None:
        out.append(message("asm_mail_motions", lang, shown(deadline, lang)))
    if b.proxies and not resting:
        out.append(message("asm_mail_proxy", lang, b.proxy_limit))
    if m.invite_note:
        out.append(richtext.Markdown(m.invite_note, shown_))
    return out


def _facts(m: AsmMeeting, b: AsmBody, lang: str) -> list[pdfs.Row]:
    rows: list[pdfs.Row] = [(message("asm_pdf_body", lang), b.name), (message("asm_pdf_when", lang), when(m, lang))]
    if m.kind == "extraordinary":
        rows.append((message("asm_pdf_kind", lang), message("asm_kind_extraordinary", lang)))
    if m.place:
        rows.append((message("asm_pdf_place", lang), m.place))
    if m.online_url:
        rows.append((message("asm_pdf_online", lang), m.online_url))
    return rows


def mail_text(s: Session, m: AsmMeeting, inv: AsmInvitation, lang: str, name: str, *, moved: str | None = None,
              files: bool = False, left_out: list[str] | None = None,
              shown_: Pictures | None = None) -> richtext.Markdown:
    """The e-mail of an invitation. `moved`: the day of an earlier invitation that this one replaces; `files`:
    documents of the agenda are attached too; `left_out`: the names of those too large to go along."""
    b = core.meeting_body(s, m)
    member = s.get(Member, inv.member_id) if inv.member_id else None
    parts: list[str] = [message("asm_mail_hello", lang, name), _invites(m, inv, member, lang)]
    if moved:
        parts.append(message("asm_mail_moved", lang, shown(moved, lang)))
    facts = [f"{message('asm_pdf_body', lang)}: {b.name}"] if b.name not in m.title else []
    if m.place:
        facts.append(message("asm_mail_place", lang, m.place))
    if m.online_url:
        facts.append(message("asm_mail_online", lang, m.online_url))
    parts.append("\n".join(facts))
    agenda = agenda_lines(s, m, lang, shown_ or {})
    if agenda:
        parts.append(richtext.Markdown(f"## {richtext.escape_marks(message('asm_pdf_agenda', lang))}"))
        for line, texts in agenda:
            parts += [richtext.Markdown(f"**{richtext.escape_marks(line)}**"), *texts]
    parts += _good_to_know(m, b, inv, member, lang, shown_ or {})
    parts.append(message("asm_mail_attached_files" if files else "asm_mail_attached", lang))
    if left_out:
        parts.append(message("asm_mail_left_out", lang, ", ".join(left_out)))
    return richtext.join(p for p in parts if p)


def _paper(value: str, label: str = "") -> pdfs.Row:
    """A line of the PDF: formatted if it is Markdown."""
    return label, richtext.paper(value) if isinstance(value, richtext.Markdown) else value


def _letter(s: Session, inv: AsmInvitation, member: Member | None, lang: str, look: Look, title: str) -> pdfs.Document:
    """A letter to the member, or to the guardian at the member's address."""
    to = postal_address(member, lang, look.home, inv.name) if member is not None else [inv.name]
    return letterhead.document(s, lang, message(title, lang), head_=look.head, own=look.own, recipient=to,
                               to=message("asm_pdf_to", lang),
                               transliteration_note=message("doc_transliterated", lang))


def invitation(s: Session, m: AsmMeeting, inv: AsmInvitation, member: Member | None, lang: str, look: Look,
               moved: str | None = None) -> pdfs.Document:
    """The invitation as a letter: addressee (in the window when the letterhead has one), the meeting, the agenda with
    its texts, the motions' deadline, the note, and who invites."""
    b = core.meeting_body(s, m)
    top: list[pdfs.Row] = [("", message("asm_mail_hello", lang, inv.name)), ("", _invites(m, inv, member, lang))]
    if moved:
        top.append(("", message("asm_mail_moved", lang, shown(moved, lang))))
    doc = _letter(s, inv, member, lang, look, "asm_pdf_invitation")
    doc.sections = [pdfs.Section(m.title, [*top, *_facts(m, b, lang)])]
    agenda = agenda_lines(s, m, lang, look.pictures)
    if agenda:
        doc.sections.append(pdfs.Section(message("asm_pdf_agenda", lang),
                                         [row for line, texts in agenda for row in [("", line), *map(_paper, texts)]]))
    extra = [_paper(x) for x in _good_to_know(m, b, inv, member, lang, look.pictures)]
    if extra:
        doc.sections.append(pdfs.Section(message("asm_pdf_notes", lang), extra))
    doc.sections.append(pdfs.Section("", [("", message("asm_mail_closing", lang, look.head.name))]))
    return doc


def cancelled_text(m: AsmMeeting, inv: AsmInvitation, member: Member | None, lang: str) -> str:
    text = message("asm_mail_cancelled", lang, m.title, when(m, lang), m.cancel_reason)
    if inv.guardian and member is not None:
        text += "\n\n" + message("asm_mail_cancelled_guardian", lang, core.name_of(member))
    return text


def cancellation(s: Session, m: AsmMeeting, inv: AsmInvitation, member: Member | None, lang: str,
                 look: Look) -> pdfs.Document:
    """The letter that a meeting somebody was invited to is cancelled."""
    doc = _letter(s, inv, member, lang, look, "asm_pdf_cancelled")
    doc.sections = [pdfs.Section(m.title, [
        ("", message("asm_mail_hello", lang, inv.name)), ("", cancelled_text(m, inv, member, lang)),
        ("", message("asm_mail_closing", lang, look.head.name))])]
    return doc


# --- the minutes -----------------------------------------------------------------------------------------------------

def _counts(i: AsmItem, lang: str) -> str:
    parts = [message("asm_count_yes", lang, i.yes or 0), message("asm_count_no", lang, i.no or 0),
             message("asm_count_abstain", lang, i.abstain or 0)]
    if i.invalid:
        parts.append(message("asm_count_invalid", lang, i.invalid))
    return ", ".join(parts)


def _by_votes(s: Session, i: AsmItem) -> list[AsmCandidate]:
    return list(s.scalars(select(AsmCandidate).where(AsmCandidate.item_id == i.id).order_by(
        AsmCandidate.votes.desc(), AsmCandidate.sort, AsmCandidate.id)))


def _candidate(c: AsmCandidate, lang: str) -> pdfs.Row:
    state = ""
    if c.elected:
        state = message("asm_pdf_elected_accepted" if c.accepted else "asm_pdf_elected", lang)
        if c.elected_in is not None:
            state += " " + message("asm_pdf_elected_in", lang, c.elected_in)
    return c.name, f"{message('asm_count_votes', lang, c.votes or 0)} {state}".strip()


def item_result(s: Session, m: AsmMeeting, i: AsmItem, b: AsmBody, lang: str,
                shown_: Pictures | None = None) -> list[pdfs.Row]:
    """The result of an item as lines of the minutes."""
    rows: list[pdfs.Row] = []
    needed = core.quorum_needed(m, b)

    def present(votes: int | None) -> None:
        if votes is not None:
            rows.append((message("asm_pdf_present_votes", lang), str(votes)))
            if votes < needed:
                rows.append((message("asm_pdf_quorum", lang), message("asm_pdf_quorum_missed", lang, needed)))

    if i.kind == "election":
        for r in json.loads(i.rounds or "[]"):
            rows.append((message("asm_pdf_earlier_round", lang),
                         ", ".join(f"{c['name']}: {c['votes']}" for c in r["candidates"])
                         + f" – {message(f'asm_outcome_{r["outcome"] or "none"}', lang)}"))
            present(r.get("present_votes"))
            for key, label in (("ballots", "asm_pdf_ballots"), ("no", "asm_pdf_against"),
                               ("abstain", "asm_pdf_abstentions"), ("invalid", "asm_pdf_invalid")):
                if r.get(key):
                    rows.append((message(label, lang), str(r[key])))
    if i.voted_at is None:
        if i.kind == "election":  # a further ballot is open: whoever an earlier one elected is elected
            rows += [_candidate(c, lang) for c in _by_votes(s, i) if c.elected]
        return rows
    majority = message(f"asm_majority_{i.majority}", lang)
    counted = b.abstentions_count if i.abstentions_count is None else i.abstentions_count
    how = message("asm_pdf_secret", lang) if i.secret else message("asm_pdf_open", lang)
    rows.append((message("asm_pdf_vote", lang), f"{how}; {majority}"
                 + (f"; {message('asm_pdf_abstentions_count', lang)}" if counted else "")))
    present(i.present_votes)
    if i.kind == "election":
        if i.office_name:
            rows.append((message("asm_pdf_office", lang), f"{i.office_name} ({i.seats})"))
        rows += [_candidate(c, lang) for c in _by_votes(s, i)]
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
        rows.append(_paper(richtext.Markdown(i.resolution, shown_), message("asm_pdf_resolution", lang)))
    return rows


def attendance_rows(s: Session, m: AsmMeeting, b: AsmBody, lang: str) -> list[pdfs.Row]:
    people = list(s.scalars(select(AsmAttendee).where(AsmAttendee.meeting_id == m.id).order_by(
        AsmAttendee.name.collate("vh_fold"), AsmAttendee.id)))
    by_id = {a.id: a for a in people}
    present = [a for a in people if a.role == "member"]
    guardians = [a for a in people if a.role == "guardian"]
    proxies = [a for a in people if a.role == "proxy"]
    guests = [a for a in people if a.role == "guest"]
    needed = core.quorum_needed(m, b)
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
    b = core.meeting_body(s, m)
    found = pictures(s, m, minutes_texts(s, m))
    facts = _facts(m, b, lang)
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
        sections.append(pdfs.Section(message("asm_pdf_intro", lang),
                                     [_paper(richtext.Markdown(m.minutes_intro, found))]))
    items = list(s.scalars(select(AsmItem).where(AsmItem.meeting_id == m.id).order_by(AsmItem.pos, AsmItem.id)))
    for n, i in enumerate(items, start=1):
        rows: list[pdfs.Row] = []
        if i.notes:
            rows.append(_paper(richtext.Markdown(i.notes, found)))
        rows += item_result(s, m, i, b, lang, found)
        if not rows:
            rows.append(("", message("asm_pdf_no_notes", lang)))
        sections.append(pdfs.Section(message("asm_item_line", lang, n, i.title), rows))
    if m.minutes_end:
        sections.append(pdfs.Section(message("asm_pdf_end", lang), [_paper(richtext.Markdown(m.minutes_end, found))]))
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
    doc = letterhead.document(s, lang, message("asm_pdf_minutes", lang),
                              transliteration_note=message("doc_transliterated", lang))
    doc.sections = sections
    if not final:
        letterhead.add_to_footer(doc, message("asm_pdf_draft", lang))
    return doc


def _public(resolution: str) -> str:
    """A resolution's wording below its line in the website's list, without the meeting's pictures."""
    kept = richtext.without_pictures(resolution).strip()
    return "\n".join(f"  {line.rstrip()}  " if line.strip() else "" for line in kept.splitlines())


def summary(s: Session, m: AsmMeeting, lang: str, with_names: bool) -> tuple[str, str, str]:
    """Title, summary and Markdown body of a post for the website: the resolutions and elections, names of those
    elected only when asked (the editors check before publishing)."""
    b = core.meeting_body(s, m)
    title = message("asm_post_title", lang, m.title, shown(m.day, lang))
    lines = [message("asm_post_intro", lang, richtext.escape_marks(b.name), shown(m.day, lang)), ""]
    for i in s.scalars(select(AsmItem).where(AsmItem.meeting_id == m.id).order_by(AsmItem.pos, AsmItem.id)):
        if i.voted_at is None:
            continue
        outcome = f"asm_outcome_{i.outcome or 'none'}"
        if i.kind == "election":
            elected = [c.name for c in s.scalars(select(AsmCandidate).where(
                AsmCandidate.item_id == i.id, AsmCandidate.elected.is_(True)).order_by(AsmCandidate.sort))]
            if with_names and elected:
                lines.append(f"- {message('asm_post_elected', lang, richtext.escape_marks(i.office_name or i.title),
                                          richtext.escape_marks(', '.join(elected)))}")
            else:
                lines.append(f"- {richtext.escape_marks(i.title)}: {message(outcome, lang)}")
        else:
            lines.append(f"- {richtext.escape_marks(i.title)}: {message(outcome, lang)}")
            if i.resolution and i.outcome == "adopted":
                lines += ["", _public(i.resolution), ""]
    return title[:200], message("asm_post_summary", lang, b.name, shown(m.day, lang))[:300], "\n".join(lines)
