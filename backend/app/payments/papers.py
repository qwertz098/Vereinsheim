"""Papers of the payment status: the cash receipt, and reminders (dunning levels 1 and 2) as PDF or by e-mail.

A reminder is the payment request of the claim (payrequests.py) titled "Reminder" or "Second reminder", asking for
what is still open by a new day; by e-mail it goes through the messages' outbox as kind "duty" (obligatory: opting
out of information does not stop it), each recipient with their own amount, reference and PDF. Printing many
reminders runs in the background; the PDF is fetched once by who asked, at the latest within an hour.
"""

import json
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Literal

from pydantic import Field
from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from .. import archive, db, filestore, messages, modules, money, pdfs, worker
from ..commands import CommandError, Context, FileResult, NotFound, audit, command
from ..dates import shown, today
from ..feeruns import MODULE, fee_settings
from ..i18n import LANGUAGES
from ..i18n import message as text_of
from ..models import AdminUser, FeeItem, Job, Member, Message, MessageRecipient, StoredFile
from ..payrequests import _address, _positions, build, document, letterhead
from ..schemas import In, Out
from . import core
from .models import Payment, PaymentFile, PaymentReminder

TAG = "payments"
worker.MODULE_OF["payment_reminders"] = MODULE
BATCH = 25
KEEP_MINUTES = 60


# --- the cash receipt ------------------------------------------------------------------------------------------------

def _actor_name(s: Session, actor: str) -> str:
    if actor.startswith("admin:"):
        user = s.scalar(select(AdminUser).where(AdminUser.login == actor.split(":", 1)[1]))
        if user is not None:
            return user.name or user.login
    return ""


def receipt(s: Session, pay: Payment, lang: str) -> pdfs.Document:
    item = s.get(FeeItem, pay.item_id)
    if item is None:
        raise NotFound()
    run = core.claim(s, item.id).run
    payer = s.get(Member, item.payer_member_id) if item.payer_member_id else None
    lang = payer.language if payer is not None and payer.language in LANGUAGES else lang
    head = letterhead(s)
    amount = money.format_amount(pay.amount_cents, run.currency, lang)
    doc = pdfs.Document(title=text_of("receipt_title", lang, pay.receipt_no or ""), club=head.name, logo=head.logo,
                        footer=text_of("doc_footer", lang, head.name, shown(pay.created_at[:10], lang)),
                        transliteration_note=text_of("doc_transliterated", lang))
    who = "\n".join(_address(payer)) if payer is not None else (item.payer_name or text_of("deleted_person", lang))
    doc.sections.append(pdfs.Section(text_of("receipt_from", lang), [("", who)]))
    rows = [(what, money.format_amount(cents, run.currency, lang)) for what, cents in _positions(item, lang)]
    doc.sections.append(pdfs.Section(text_of("receipt_for", lang), rows))
    received = [(text_of("receipt_amount", lang), amount), (text_of("receipt_way", lang), text_of("method_cash", lang)),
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


@command("payment_receipt", "The receipt of a cash payment as PDF (numbered, in the payer's language). Written to the "
         "audit log.", input=EntryRef, output=None, method="GET", path="/payments/entries/{id}/receipt", tag=TAG,
         audit=True, write=True)
def payment_receipt(ctx: Context, p: EntryRef) -> FileResult:
    modules.require(ctx, MODULE)
    s = ctx.session
    pay = s.get(Payment, p.id)
    if pay is None or pay.way != "cash" or pay.receipt_no is None:
        raise NotFound()
    rendered = pdfs.render(receipt(s, pay, ctx.lang))
    return FileResult(rendered.data, "application/pdf", "",
                      filename=f"{text_of('receipt_file', ctx.lang)}-{pay.receipt_no}.pdf")


# --- reminders -------------------------------------------------------------------------------------------------------

Level = Annotated[int, Field(ge=1, le=2)]  # dunning level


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
    way: Literal["email", "print"] = "email"
    due_on: date | None = None  # default: today + reminder_days of the settings


class RemindOut(Out):
    reminded: int
    without_email: int  # e-mail: payers nobody can be reached for (print theirs)
    message_id: int | None  # e-mail: follow it under Messages › Sent
    job_id: int | None  # print: follow the job, then fetch the file (payment_file_get with its target_id)


def _may_send(ctx: Context) -> bool:
    from .. import roles

    return ctx.rights is None or roles.allows(ctx.rights, "messages")


@command("payment_remind", "Remind payers of owed claims (dunning level 1 or 2): by e-mail in the background (kind "
         "\"duty\", the PDF attached; needs the module Messages with a mail server and the right to send messages), "
         "or as one PDF to print (in the background). Each reminder is recorded at its claim.", input=RemindIn,
         output=RemindOut, method="POST", path="/payments/reminders", tag=TAG)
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
    due = p.due_on or today() + timedelta(days=core.payment_settings(s).reminder_days)
    if due < today():
        raise CommandError("due_date_past", 400, today().isoformat())
    message_id = job_id = None
    without = 0
    if p.way == "email":
        if not _may_send(ctx):
            raise CommandError("forbidden", 403)
        cfg = messages.sending_settings(s)
        if not modules.enabled(s).get("messages") or not messages.email_ready(cfg):
            raise CommandError("requests_need_messages", 409)
        head = letterhead(s)
        m = Message(created_by=ctx.actor, audience_kind="members",
                    audience_names=json.dumps([st.item.payer_name for st in states], ensure_ascii=False),
                    channels="email", subject=text_of(f"pr_mail_subject_reminder{p.level}", ctx.lang, head.short, ""),
                    body=text_of("reminder_mail_body", ctx.lang, p.level, len(states)), reply_to=cfg.reply_to,
                    lang=ctx.lang, kind="duty", route="email", reminder_level=p.level)
        s.add(m)
        s.flush()
        emails = 0
        for st in states:
            people, _ = messages.resolve(s, messages.Audience(kind="members", ids=[st.item.payer_member_id or 0]),
                                         "email", "duty", ctx.lang)
            people = [x for x in people if x.email]
            if not people:
                without += 1
                continue
            seen: set[str] = set()
            for x in people:
                if x.email.lower() in seen:
                    continue
                seen.add(x.email.lower())
                s.add(MessageRecipient(message_id=m.id, member_id=x.member_id, contact_id=x.contact_id, name=x.name,
                                       channel="email", address=x.email, lang=x.lang, status="pending",
                                       people=json.dumps([x.key]), as_member=x.contact_id is None,
                                       about=", ".join(x.about) if x.contact_id else "", fee_item_id=st.item.id))
                emails += 1
            s.add(PaymentReminder(item_id=st.item.id, level=p.level, due_on=due.isoformat(),
                                  open_cents=st.open_cents, way="email", message_id=m.id, actor=ctx.actor))
        if not emails:
            raise CommandError("no_recipients", 400)
        s.flush()
        messages.start_job(ctx, m)
        message_id = m.id
    else:
        for st in states:
            s.add(PaymentReminder(item_id=st.item.id, level=p.level, due_on=due.isoformat(),
                                  open_cents=st.open_cents, way="print", actor=ctx.actor))
        row = PaymentFile(actor=ctx.actor, kind="reminders", lang=ctx.lang,
                          params=json.dumps({"items": ids, "level": p.level, "due_on": due.isoformat()}))
        s.add(row)
        s.flush()
        job_id = worker.create(ctx, "payment_reminders", row.id, len(ids)).id
    return RemindOut(reminded=len(states) - without, without_email=without, message_id=message_id, job_id=job_id)


def _progress(job_id: int, done: int) -> None:
    def save(s: Session) -> None:
        job = s.get(Job, job_id)
        if job is not None:
            job.done = done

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
    content = out.finish().data
    name = f"{text_of('reminder_file', lang)}-{level}-{today().isoformat()}.pdf"

    def save(s: Session) -> None:
        row = s.get(PaymentFile, run_.target_id)
        if row is None:
            return
        stored = filestore.store().save(s, name, "application/pdf", content, encrypt=True,
                                        owner=f"payment_file:{row.id}", temporary=True)
        row.file_id = stored.id

    worker.write(save)


def _expired(row: PaymentFile) -> bool:
    return datetime.now(UTC) - datetime.fromisoformat(row.created_at) > timedelta(minutes=KEEP_MINUTES)


def _drop(s: Session, row: PaymentFile) -> None:
    if row.file_id is not None and (stored := s.get(StoredFile, row.file_id)) is not None:
        filestore.delete(s, stored)
    s.delete(row)


def _busy() -> Select[int | None]:  # the files of jobs still running
    query: Select[int | None] = select(Job.target_id).where(Job.kind == "payment_reminders",
                                                                   Job.finished_at.is_(None))
    return query


def forget_member(s: Session, member_id: int) -> None:
    """A member is deleted for good: unfetched files of reminders may hold them, so they go (one being made is left;
    it goes unfetched within the hour)."""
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


@command("payment_file_get", "Fetch a file the payments made in the background (the reminders to print) once, only "
         "who asked for it; it is deleted then. Written to the audit log.", input=FileRef, output=None, method="GET",
         path="/payments/files/{id}", tag=TAG, write=True, audit=False)
def payment_file_get(ctx: Context, p: FileRef) -> FileResult:
    modules.require(ctx, MODULE)
    s = ctx.session
    row = s.get(PaymentFile, p.id)
    if row is None or row.actor != ctx.actor:
        raise NotFound()
    if _expired(row):
        raise CommandError("requests_file_gone", 410)
    if row.file_id is None:
        running = s.scalar(select(Job.id).where(Job.kind == "payment_reminders", Job.target_id == row.id,
                                                Job.finished_at.is_(None)))
        if running:
            raise CommandError("requests_file_not_ready", 409)
        raise CommandError("payment_file_empty", 404)
    stored = s.get(StoredFile, row.file_id)
    if stored is None:
        raise NotFound()
    content = filestore.read(stored)
    name, media = stored.name, stored.media_type
    _drop(s, row)
    audit(ctx, "payment_file_get", str(p.id))
    return FileResult(content, media, "", filename=name)

