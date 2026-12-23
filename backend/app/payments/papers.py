"""Papers of the payment status: the cash receipt, reminders (dunning levels 1 and 2) as PDF or by e-mail, the
pre-notification of debits whose amount changed, and the background files (reminders to print, the open items).

A reminder is the payment request of the claim (payrequests.py) titled "Reminder" or "Second reminder", asking for
what is still open by a new day; by e-mail it goes through the messages' outbox as kind "duty" (obligatory: opting
out of information does not stop it), each recipient with their own amount, reference and PDF; by WhatsApp likewise as
a text without the PDF. A reminder counts (level, date) only once it went out: the e-mail or WhatsApp message was sent
(from one's own phone: ticked off), or the PDF to print was fetched. Level 2 follows a level 1
that went out. Files made in the background are fetched once by who asked, at the latest within an hour.
"""

import json
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Literal

from pydantic import Field
from sqlalchemy import Select, select, update
from sqlalchemy.orm import Session

from .. import archive, db, filestore, messages, modules, money, owntexts, pdfs, worker
from .. import letterhead as letterhead_settings
from ..commands import CommandError, Context, FileResult, NotFound, audit, command
from ..dates import shown, today
from ..feeruns import MODULE, fee_settings
from ..i18n import LANGUAGES
from ..i18n import message as text_of
from ..models import AdminUser, FeeItem, FeeRun, Job, Member, Message, MessageRecipient, StoredFile, utcnow
from ..payrequests import add_recipients, build, check_way, document, letterhead, positions, postal_address
from ..schemas import In, Out
from . import core
from .claims import changed_debits
from .models import Payment, PaymentFile, PaymentReminder

TAG = "payments"
worker.MODULE_OF["payment_reminders"] = MODULE
worker.MODULE_OF["payment_open_items"] = MODULE
BATCH = 25
KEEP_MINUTES = 60
JOB_KINDS = ("payment_reminders", "payment_open_items")


# --- the cash receipt ------------------------------------------------------------------------------------------------

def _actor_name(s: Session, actor: str) -> str:
    if actor.startswith("admin:"):
        user = s.scalar(select(AdminUser).where(AdminUser.login == actor.split(":", 1)[1]))
        if user is not None:
            return user.name or user.login
    return ""


def receipt(s: Session, pay: Payment, lang: str) -> pdfs.Document:
    """The receipt of a cash payment; once the payment is reversed, the same receipt marked cancelled (its number is
    never used again)."""
    item = s.get(FeeItem, pay.item_id)
    if item is None:
        raise NotFound()
    run = core.claim(s, item.id).run
    payer = s.get(Member, item.payer_member_id) if item.payer_member_id else None
    lang = payer.language if payer is not None and payer.language in LANGUAGES else lang
    head = letterhead(s)
    amount = money.format_amount(pay.amount_cents, run.currency, lang)
    cancelled = core.is_reversed(s, pay)
    title = text_of("receipt_title", lang, pay.receipt_label)
    if cancelled:
        title += " – " + text_of("receipt_cancelled", lang)
    doc = letterhead_settings.document(None, lang, title, made_on=pay.created_at[:10], head_=head.pdf, own=head.own,
                                       transliteration_note=text_of("doc_transliterated", lang))
    if cancelled:
        doc.sections.append(pdfs.Section(text_of("receipt_cancelled", lang),
                                         [("", text_of("receipt_cancelled_text", lang))]))
    who = "\n".join(postal_address(payer, lang, fee_settings(s).creditor_country)) if payer is not None else (
        item.payer_name or text_of("deleted_person", lang))
    doc.sections.append(pdfs.Section(text_of("receipt_from", lang), [("", who)]))
    rows: list[pdfs.Row] = [(what, money.format_amount(cents, run.currency, lang))
                            for what, cents in positions(item, lang)]
    doc.sections.append(pdfs.Section(text_of("receipt_for", lang), rows))
    received: list[pdfs.Row] = [
                (text_of("receipt_amount", lang), amount), (text_of("receipt_way", lang), text_of("method_cash", lang)),
                (text_of("receipt_date", lang), shown(pay.booked_on, lang))]
    if pay.note:
        received.append((text_of("receipt_note", lang), pay.note))
    received.append(("", text_of("receipt_text", lang, amount, shown(pay.booked_on, lang))))
    by = _actor_name(s, pay.actor)
    received.append((text_of("receipt_by", lang), f"{by}\n\n\n______________________________"))
    doc.sections.append(pdfs.Section(text_of("receipt_received", lang), received, keep_together=True))
    return doc


class EntryRef(In):
    id: int


@command("payment_receipt", "The receipt of a cash payment as PDF (numbered, in the payer's language; marked cancelled "
         "once the payment is reversed). Written to the audit log.", input=EntryRef, output=None, method="GET",
         path="/payments/entries/{id}/receipt", tag=TAG, audit=True, write=True)
def payment_receipt(ctx: Context, p: EntryRef) -> FileResult:
    modules.require(ctx, MODULE)
    s = ctx.session
    pay = s.get(Payment, p.id)
    if pay is None or pay.way != "cash" or pay.receipt_no is None:
        raise NotFound()
    rendered = pdfs.render(receipt(s, pay, ctx.lang))
    return FileResult(rendered.data, "application/pdf", "",
                      filename=f"{text_of('receipt_file', ctx.lang)}-"
                               f"{pay.receipt_label}.pdf")


# --- reminders -------------------------------------------------------------------------------------------------------

Level = Annotated[int, Field(ge=1, le=2)]  # dunning level


def period_text(run: FeeRun, lang: str) -> str:
    if run.kind == "extra":
        return shown(run.period_start, lang)
    return f"{shown(run.period_start, lang)} – {shown(run.period_end, lang)}"


def _reminder_doc(s: Session, item: FeeItem, level: int, due_on: str, lang: str, f=None, head=None) -> pdfs.Document:
    state = core.claim(s, item.id)
    return document(build(s, state.run, item, lang, f, head, level=level, open_cents=state.open_cents, due_on=due_on))


class PreviewIn(In):
    id: int  # the claim
    level: Level = 1
    due_on: date | None = None


@command("payment_reminder_pdf", "The reminder of one owed claim as PDF (level 1 or 2), asking for what is still open; "
         "records nothing (payment_remind does). Written to the audit log.", input=PreviewIn, output=None,
         method="GET", path="/payments/claims/{id}/reminder", tag=TAG, audit=True, write=True)
def payment_reminder_pdf(ctx: Context, p: PreviewIn) -> FileResult:
    modules.require(ctx, MODULE)
    s = ctx.session
    state = core.claim(s, p.id)
    _check_owed(state)
    due = (p.due_on or today() + timedelta(days=core.payment_settings(s).reminder_days)).isoformat()
    rendered = pdfs.render(_reminder_doc(s, state.item, p.level, due, ctx.lang))
    return FileResult(rendered.data, "application/pdf", "",
                      filename=f"{text_of('reminder_file', ctx.lang)}-{p.level}-{state.item.id}.pdf")


def _check_owed(state: core.ClaimState) -> None:
    if state.state not in core.OWED or state.open_cents <= 0:
        raise CommandError("payment_nothing_open", 409)
    if state.item.payer_member_id is None:
        raise CommandError("claim_without_payer", 409)


class RemindIn(In):
    item_ids: Annotated[list[int], Field(min_length=1, max_length=2000)]
    level: Level = 1
    way: Literal["email", "whatsapp", "print"] = "email"
    due_on: date | None = None  # default: today + reminder_days of the settings


class RemindOut(Out):
    reminded: int  # claims a reminder is on its way for
    without_email: int  # e-mail: payers nobody can be reached for (print theirs)
    skipped_waiting: int  # left out: a reminder of this level waits to go out already, or is listed to send by hand
    without_whatsapp: int  # WhatsApp: payers nobody can be reached for
    message_id: int | None  # e-mail and WhatsApp: follow it under Messages › Sent
    job_id: int | None  # print: follow the job, then fetch the file (payment_file_get with its target_id)


@command("payment_remind", "Remind payers of owed claims (dunning level 1 or 2; level 2 only after a level 1 went "
         "out): by e-mail in the background (kind \"duty\", the PDF attached; needs the module Messages with a mail "
         "server and the right to send messages), by WhatsApp as a text to those who agreed to it (over the club's "
         "number, else listed in the message to send from one's own phone), or as one PDF to print (in the "
         "background). A reminder counts once it went out: the message sent (by hand: ticked off), the PDF "
         "fetched.", input=RemindIn, output=RemindOut, method="POST",
         path="/payments/reminders", tag=TAG)
def payment_remind(ctx: Context, p: RemindIn) -> RemindOut:
    modules.require(ctx, MODULE)
    s = ctx.session
    ids = list(dict.fromkeys(p.item_ids))
    items = {i.id: i for i in s.scalars(select(FeeItem).where(FeeItem.id.in_(ids)))}
    if len(items) != len(ids):
        raise NotFound()
    states = core.claims(s, [items[i] for i in ids])
    if len(states) != len(ids):
        raise NotFound()
    for st in states:
        _check_owed(st)
        if p.level == 2 and st.reminder_level < 1:
            raise CommandError("reminder_needs_first", 409, st.item.payer_name)
    due = p.due_on or today() + timedelta(days=core.payment_settings(s).reminder_days)
    if due < today():
        raise CommandError("due_date_past", 400, today().isoformat())
    waiting = _on_its_way(s, ids, p.level) if p.way != "print" else set()
    states = [st for st in states if st.item.id not in waiting]
    if not states:
        raise CommandError("reminder_waiting", 409)
    message_id = job_id = None
    without = 0
    if p.way != "print":
        cfg = check_way(s, ctx, p.way)
        head = letterhead(s)
        periods = sorted({period_text(st.run, ctx.lang) for st in states})
        period = periods[0] if len(periods) == 1 else text_of("reminder_periods", ctx.lang, len(periods))
        m = Message(created_by=ctx.actor, audience_kind="members",
                    **messages.named((st.item.payer_member_id, st.item.payer_name) for st in states),
                    channels=p.way, whatsapp_mode=cfg.whatsapp_mode if p.way == "whatsapp" else "",
                    subject=text_of(f"pr_mail_subject_reminder{p.level}", ctx.lang, head.short,
                                                      period),
                    body=text_of("reminder_mail_body" if p.way == "email" else "reminder_whatsapp_body",
                                 ctx.lang, p.level, len(states)), reply_to=cfg.reply_to,
                    lang=ctx.lang, kind="duty", route=p.way, reminder_level=p.level)
        s.add(m)
        s.flush()
        for st in states:
            if not add_recipients(s, m, st.item, p.way, ctx.lang):
                without += 1
                continue
            s.add(PaymentReminder(item_id=st.item.id, level=p.level, due_on=due.isoformat(),
                                  open_cents=st.open_cents, way=p.way, message_id=m.id, actor=ctx.actor))
        if without == len(states):
            raise CommandError("no_recipients", 400)
        s.flush()
        messages.start_job(ctx, m)
        message_id = m.id
    else:
        row = PaymentFile(actor=ctx.actor, kind="reminders", lang=ctx.lang,
                          params=json.dumps({"items": ids, "level": p.level, "due_on": due.isoformat()}))
        s.add(row)
        s.flush()
        for st in states:
            s.add(PaymentReminder(item_id=st.item.id, level=p.level, due_on=due.isoformat(),
                                  open_cents=st.open_cents, way="print", file_id=row.id, actor=ctx.actor))
        job_id = worker.create(ctx, "payment_reminders", row.id, len(ids)).id
    return RemindOut(reminded=len(states) - without, without_email=without if p.way == "email" else 0,
                     skipped_waiting=len(waiting),
                     without_whatsapp=without if p.way == "whatsapp" else 0, message_id=message_id, job_id=job_id)


def reminder_sent(s: Session, message_id: int, item_id: int) -> None:
    """An e-mail or WhatsApp message of a reminder went out (messages.py): the reminder counts from now."""
    s.execute(update(PaymentReminder).where(PaymentReminder.message_id == message_id,
                                            PaymentReminder.item_id == item_id, PaymentReminder.sent_at.is_(None))
              .values(sent_at=utcnow()))


def reminded_again(s: Session, message_id: int, item_id: int) -> bool:
    """Whether a higher reminder than the one of this message went out or still waits to (one whose message was deleted
    unsent does not count)."""
    mine = select(PaymentReminder.level).where(PaymentReminder.message_id == message_id,
                                               PaymentReminder.item_id == item_id).scalar_subquery()
    return s.scalar(select(PaymentReminder.id).where(PaymentReminder.item_id == item_id,
                                                     PaymentReminder.level > mine,
                                                     PaymentReminder.sent_at.is_not(None)
                                                     | PaymentReminder.message_id.is_not(None)
                                                     | PaymentReminder.file_id.is_not(None)).limit(1)) is not None


def _on_its_way(s: Session, ids: list[int], level: int) -> set[int]:
    """The claims with a reminder of this level waiting to go out, or listed to send by hand, as long as the person
    may still get it."""
    rows = s.scalars(select(MessageRecipient).join(Message).where(
        MessageRecipient.fee_item_id.in_(ids), Message.reminder_level == level,
        MessageRecipient.status.in_(("pending", "sending", "open", "opened"))))
    return {r.fee_item_id for r in rows if r.fee_item_id is not None and not messages.still_reaches(s, r, "duty")}


def reminder_unsent(s: Session, message_id: int, item_id: int) -> None:
    """The tick of a reminder sent by hand was taken back: unless somebody else got it, it does not count."""
    if s.scalar(select(MessageRecipient.id).where(
            MessageRecipient.message_id == message_id, MessageRecipient.fee_item_id == item_id,
            MessageRecipient.status.in_(("sent", "demo", "done"))).limit(1)) is None:
        s.execute(update(PaymentReminder).where(PaymentReminder.message_id == message_id,
                                                PaymentReminder.item_id == item_id).values(sent_at=None))


def _progress(job_id: int, done: int) -> None:
    def save(s: Session) -> None:
        job = s.get(Job, job_id)
        if job is not None:
            job.done = done

    worker.write(save)


def _store(target_id: int | None, name: str, media: str, content: bytes) -> None:
    def save(s: Session) -> None:
        row = s.get(PaymentFile, target_id)
        if row is None:
            return
        stored = filestore.store().save(s, name, media, content, owner=f"payment_file:{row.id}",
                                        temporary=True)
        row.file_id = stored.id

    worker.write(save)


@worker.handler("payment_reminders")
def reminders_job(run_: worker.Run) -> Iterator[worker.Step]:
    with db.session() as s:
        row = s.get(PaymentFile, run_.target_id)
        if row is None:
            return
        params, lang = json.loads(row.params), row.lang
    ids, level, due = params["items"], params["level"], params["due_on"]
    out = pdfs.Renderer()
    for start in range(0, len(ids), BATCH):
        yield worker.Step("payment_reminders", 0.0)
        with db.session() as s:
            f, head = fee_settings(s), letterhead(s)
            for item_id in ids[start:start + BATCH]:
                item = s.get(FeeItem, item_id)
                try:
                    if item is None:
                        continue
                    state = core.claim(s, item.id)
                    if state.state not in core.OWED or state.open_cents <= 0:
                        continue  # paid meanwhile
                    out.add(_reminder_doc(s, item, level, due, lang, f, head))
                except (NotFound, CommandError):
                    continue
        _progress(run_.job_id, min(start + BATCH, len(ids)))
    yield worker.Step("payment_reminders", 0.0)
    if out.writer is None:
        return
    _store(run_.target_id, f"{text_of('reminder_file', lang)}-{level}-{today().isoformat()}.pdf", "application/pdf",
           out.finish().data)


@worker.handler("payment_open_items")
def open_items_job(run_: worker.Run) -> Iterator[worker.Step]:
    from .admin import ExportIn, export_file

    yield worker.Step("payment_open_items", 0.0)
    with db.session() as s:
        row = s.get(PaymentFile, run_.target_id)
        if row is None:
            return
        name, media, content = export_file(s, ExportIn.model_validate_json(row.params), row.lang)
    _store(run_.target_id, name, media, content)
    _progress(run_.job_id, 1)


def _expired(row: PaymentFile) -> bool:
    return datetime.now(UTC) - datetime.fromisoformat(row.created_at) > timedelta(minutes=KEEP_MINUTES)


def _drop(s: Session, row: PaymentFile) -> None:
    if row.file_id is not None and (stored := s.get(StoredFile, row.file_id)) is not None:
        filestore.delete(s, stored)
    s.delete(row)


def _busy() -> Select[int | None]:
    """The files of jobs still running."""
    return select(Job.target_id).where(Job.kind.in_(JOB_KINDS), Job.finished_at.is_(None))


def forget_member(s: Session, member_id: int) -> None:
    """A member is deleted for good: unfetched files may hold them, so they go (one being made is left; it goes
    unfetched within the hour)."""
    for row in s.scalars(select(PaymentFile).where(PaymentFile.id.not_in(_busy()))):
        _drop(s, row)


archive.on_forget(forget_member)


@worker.housekeeping
def clean_payment_files() -> None:
    limit = (datetime.now(UTC) - timedelta(minutes=KEEP_MINUTES)).replace(microsecond=0).isoformat()
    with db.session(write=True) as s:
        for row in s.scalars(select(PaymentFile).where(PaymentFile.created_at < limit,
                                                       PaymentFile.id.not_in(_busy()))):
            _drop(s, row)


class FileRef(In):
    id: int  # the job's target_id


@command("payment_file_get", "Fetch a file the payments made in the background (reminders to print, the open items) "
         "once, only who asked for it; it is deleted then (fetched reminders count as sent). Written to the audit "
         "log.", input=FileRef, output=None, method="GET", path="/payments/files/{id}", tag=TAG, write=True,
         audit=False)
def payment_file_get(ctx: Context, p: FileRef) -> FileResult:
    modules.require(ctx, MODULE)
    s = ctx.session
    row = s.get(PaymentFile, p.id)
    if row is None or row.actor != ctx.actor:
        raise NotFound()
    if _expired(row):
        raise CommandError("requests_file_gone", 410)
    if row.file_id is None:
        running = s.scalar(select(Job.id).where(Job.kind.in_(JOB_KINDS), Job.target_id == row.id,
                                                Job.finished_at.is_(None)))
        if running:
            raise CommandError("requests_file_not_ready", 409)
        raise CommandError("payment_file_empty", 404)
    stored = s.get(StoredFile, row.file_id)
    if stored is None:
        raise NotFound()
    content = filestore.read(stored)
    name, media = stored.name, stored.media_type
    if row.kind == "reminders":
        s.execute(update(PaymentReminder).where(PaymentReminder.file_id == row.id, PaymentReminder.sent_at.is_(None))
                  .values(sent_at=utcnow()))
    _drop(s, row)
    audit(ctx, "payment_file_get", str(p.id))
    return FileResult(content, media, "", filename=name)


# --- pre-notification of changed debits ------------------------------------------------------------------------------

def prenotice(s: Session, item: FeeItem, lang: str) -> tuple[str, list[str]]:
    """Subject and lines of the pre-notification of one debit (decisions 2026-12-21, "zu bestätigen"): day,
    amount, mandate, account, and what the amount holds."""
    run = s.get(FeeRun, item.run_id)
    if run is None:
        raise NotFound()
    head = letterhead(s)
    own = owntexts.load(s)
    amount = money.format_amount(item.amount_cents, run.currency, lang)
    day = shown(run.collection_date, lang)
    lines = [own.rich("prenotice_text", lang, date=day, amount=amount, mandate=item.mandate_ref or "",
                      account=item.iban_hint or "", creditor=head.name), ""]
    lines += [f"– {what}: {money.format_amount(cents, run.currency, lang)}" for what, cents in positions(item, lang)]
    return own("prenotice_subject", lang, club=head.short, date=day), lines


class PrenoticeOut(Out):
    message_id: int | None
    emails: int
    without_email: int


def prenotify(ctx: Context, run: FeeRun, *, released: bool = False) -> PrenoticeOut:
    """Send the pre-notifications of a run's changed debits by e-mail (kind duty) when the messages module can; who
    cannot be reached is on the PDF of fee_run_prenotices to print. `released`: the run waited for its release, so
    they do not wait again."""
    s = ctx.session
    items = changed_debits(s, run)
    cfg = messages.sending_settings(s)
    if not items or not (modules.enabled(s).get("messages") and messages.email_ready(cfg)):
        return PrenoticeOut(message_id=None, emails=0, without_email=len(items))
    m = Message(created_by=ctx.actor, audience_kind="members",
                **messages.named((i.payer_member_id, i.payer_name) for i in items), channels="email",
                subject=text_of("prenotice_subject", ctx.lang, letterhead(s).short,
                                shown(run.collection_date, ctx.lang)),
                body=text_of("prenotice_body", ctx.lang, len(items)), reply_to=cfg.reply_to, lang=ctx.lang,
                kind="duty", route="email", fee_run_id=run.id, purpose="prenotice")
    s.add(m)
    s.flush()
    emails = without = 0
    for item in items:
        people, _ = messages.resolve(s, messages.Audience(kind="members", ids=[item.payer_member_id or 0]), "email",
                                     "duty", ctx.lang)
        people = [x for x in people if x.email and x.contact_id is None]
        if not people:
            without += 1
        for x in people[:1]:
            s.add(MessageRecipient(message_id=m.id, member_id=x.member_id, contact_id=None, name=x.name,
                                   channel="email", address=x.email, lang=x.lang, status="pending",
                                   people=json.dumps([x.key]), as_member=True, fee_item_id=item.id))
            emails += 1
    if not emails:
        s.delete(m)
        return PrenoticeOut(message_id=None, emails=0, without_email=without)
    s.flush()
    messages.start_job(ctx, m, released=released)
    return PrenoticeOut(message_id=m.id, emails=emails, without_email=without)


class RunRef(In):
    id: int


@command("fee_run_prenotices", "The pre-notifications of a final run's debits whose amount differs from the fees "
         "alone (carried amounts, credits, further claims) as one PDF, one page each, to print for payers without "
         "e-mail. Written to the audit log.", input=RunRef, output=None, method="GET",
         path="/fees/runs/{id}/prenotices", tag=TAG, audit=True, write=True)
def fee_run_prenotices(ctx: Context, p: RunRef) -> FileResult:
    modules.require(ctx, MODULE)
    s = ctx.session
    run = s.get(FeeRun, p.id)
    if run is None or run.status != "final":
        raise NotFound()
    items = changed_debits(s, run)
    if not items:
        raise CommandError("payment_file_empty", 404)
    head, home = letterhead(s), fee_settings(s).creditor_country
    out = pdfs.Renderer()
    for item in items:
        payer = s.get(Member, item.payer_member_id) if item.payer_member_id else None
        lang = payer.language if payer is not None and payer.language in LANGUAGES else ctx.lang
        subject, lines = prenotice(s, item, lang)
        doc = letterhead_settings.document(None, lang, subject, head_=head.pdf, own=head.own,
                                           recipient=postal_address(payer, lang, home) if payer is not None else [],
                                           to=text_of("pr_to", lang),
                                           transliteration_note=text_of("doc_transliterated", lang))
        doc.sections.append(pdfs.Section(text_of("prenotice_head", lang), [("", x) for x in lines if x]))
        out.add(doc)
    return FileResult(out.finish().data, "application/pdf", "",
                      filename=f"{text_of('prenotice_file', ctx.lang)}-{run.id}.pdf")
