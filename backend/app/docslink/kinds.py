"""The kinds of documents that may have a copy in Docs. A kind is defined by where the app references its files, never
by a file's name: what no table references as such a document is never sent, and a copy whose reference is gone is
removed. The search (search.py) shows a document to whoever may download it here: the right of the same command, the
module switched on, and the same limits (`visible`)."""

from collections.abc import Callable, Collection
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Select, select
from sqlalchemy.orm import InstrumentedAttribute, Session

from .. import modules, roles
from ..assembly.models import AsmAttachment, AsmMeeting
from ..coachpay.models import CpDeclaration
from ..commands import REGISTRY, Context
from ..dates import shown
from ..donations.models import DonReceipt
from ..i18n import message
from ..models import Member, MemberDocument
from ..pettycash.core import own_box_ids
from ..pettycash.models import PcBox, PcEntry
from ..qualifications.models import QualRecord, QualType


@dataclass(frozen=True)
class Kind:
    key: str
    module: str  # "" the core
    command: str  # the download of the same document: its right counts
    file_id: InstrumentedAttribute[Any]  # the column that references the file
    title: Callable[[Session, int, str], str]
    ids: dict[str, InstrumentedAttribute[Any]]  # what the download's path needs
    default: bool = False
    # of these files the ones the caller may see (None: all)
    visible: Callable[[Context, Collection[int]], set[int]] | None = None

    def files(self) -> Select[Any]:
        return select(self.file_id).where(self.file_id.is_not(None))

    def paths(self, s: Session, file_ids: Collection[int]) -> dict[int, str]:
        """The download of each of these files, below /api/v1."""
        rows = s.execute(select(self.file_id, *self.ids.values()).where(self.file_id.in_(file_ids)))
        return {file_id: REGISTRY[self.command].path.format(**dict(zip(self.ids, found, strict=True)))
                for file_id, *found in rows}


def _name(m: Member | None, lang: str) -> str:
    return f"{m.first_name} {m.last_name}" if m is not None else message("deleted_person", lang)


# --- titles: what people look for in Docs ----------------------------------------------------------------------------

def _receipt_title(s: Session, file_id: int, lang: str) -> str:
    e, box = s.execute(select(PcEntry, PcBox).join(PcBox, PcBox.id == PcEntry.box_id)
                       .where(PcEntry.receipt_file_id == file_id)).one()
    return " · ".join(x for x in (message("docs_title_receipt", lang, box.name, e.label or e.number),
                                  shown(e.day, lang), e.text) if x)


def _minutes_title(s: Session, file_id: int, lang: str) -> str:
    m = s.scalars(select(AsmMeeting).where(AsmMeeting.file_id == file_id)).one()
    return message("docs_title_minutes", lang, m.title, shown(m.day, lang))


def _attachment_title(s: Session, file_id: int, lang: str) -> str:
    a, m = s.execute(select(AsmAttachment, AsmMeeting).join(AsmMeeting, AsmMeeting.id == AsmAttachment.meeting_id)
                     .where(AsmAttachment.file_id == file_id)).one()
    return message("docs_title_attachment", lang, m.title, shown(m.day, lang), a.name)


def _donation_title(s: Session, file_id: int, lang: str) -> str:
    r = s.scalars(select(DonReceipt).where(DonReceipt.file_id == file_id)).one()
    key = "docs_title_donation_cancelled" if r.status == "cancelled" else "docs_title_donation"
    return message(key, lang, r.number, r.donor_name)


def _member_title(s: Session, file_id: int, lang: str) -> str:
    d = s.scalars(select(MemberDocument).where(MemberDocument.file_id == file_id)).one()
    return f"{message(f'doc_{d.kind}_title', lang)} · {_name(s.get(Member, d.member_id), lang)}"


def _declaration_title(s: Session, file_id: int, lang: str) -> str:
    d = s.scalars(select(CpDeclaration).where(CpDeclaration.file_id == file_id)).one()
    who = s.get(Member, d.member_id) if d.member_id is not None else None
    return message("docs_title_declaration", lang, d.year, _name(who, lang))


def _qualification_title(s: Session, file_id: int, lang: str) -> str:
    r, kind = s.execute(select(QualRecord, QualType).join(QualType, QualType.id == QualRecord.type_id)
                        .where(QualRecord.scan_file_id == file_id)).one()
    return f"{kind.name} · {_name(s.get(Member, r.member_id), lang)}"


# --- limits beyond the right -----------------------------------------------------------------------------------------

def _own_boxes(ctx: Context, ids: Collection[int]) -> set[int]:
    """Keepers of a cash box see the receipts of their own boxes only (pettycash.core.box_for)."""
    boxes = own_box_ids(ctx)
    if boxes is None:
        return set(ids)
    return {x for x in ctx.session.scalars(
        select(PcEntry.receipt_file_id).where(PcEntry.receipt_file_id.in_(ids), PcEntry.box_id.in_(boxes))) if x}


def _not_hidden_in_archive(ctx: Context, ids: Collection[int]) -> set[int]:
    """Archived members' documents: archive.check_may_read."""
    from ..archive import may_read_archived

    if may_read_archived(ctx):
        return set(ids)
    return {x for x in ctx.session.scalars(
        select(MemberDocument.file_id).join(Member, Member.id == MemberDocument.member_id)
        .where(MemberDocument.file_id.in_(ids), Member.archived_on.is_(None)))}


KINDS: dict[str, Kind] = {k.key: k for k in (
    Kind("receipt", "pettycash", "pettycash_receipt", PcEntry.receipt_file_id, _receipt_title,
         {"id": PcEntry.id}, True, _own_boxes),
    Kind("minutes", "assembly", "assembly_minutes_pdf", AsmMeeting.file_id, _minutes_title,
         {"id": AsmMeeting.id}, True),
    Kind("donation", "donations", "donation_receipt_file", DonReceipt.file_id, _donation_title,
         {"id": DonReceipt.id}, True),
    Kind("attachment", "assembly", "assembly_attachment_file", AsmAttachment.file_id, _attachment_title,
         {"id": AsmAttachment.id}),
    Kind("membership", "", "member_document_file", MemberDocument.file_id, _member_title,
         {"id": MemberDocument.member_id, "document_id": MemberDocument.id}, visible=_not_hidden_in_archive),
    Kind("declaration", "coachpay", "coachpay_declaration_file", CpDeclaration.file_id, _declaration_title,
         {"id": CpDeclaration.id}),
    Kind("qualification", "qualifications", "qualification_scan", QualRecord.scan_file_id, _qualification_title,
         {"id": QualRecord.id}),
)}


def allowed(ctx: Context, kind: Kind) -> bool:
    """Whether the caller may use the download of this kind at all."""
    return (ctx.rights is None or roles.allows(ctx.rights, REGISTRY[kind.command].right)) and (
        not kind.module or modules.enabled(ctx.session).get(kind.module, False))


def readable(ctx: Context, kind: Kind, file_ids: Collection[int]) -> set[int]:
    """Of these files the ones the caller could download as documents of this kind right now."""
    if not file_ids or not allowed(ctx, kind):
        return set()
    there = {x for x in ctx.session.scalars(kind.files().where(kind.file_id.in_(file_ids)))}
    return kind.visible(ctx, there) if kind.visible else there
