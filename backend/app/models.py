"""ORM classes for the tables made by `migrations.py` (the schema itself lives there; tests check both agree).

Times are ISO 8601 strings in UTC (`utcnow()`), dates ISO 8601 (`yyyy-mm-dd`), money in cents (int).
"""

from datetime import UTC, datetime

from sqlalchemy import ForeignKey
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


class Base(DeclarativeBase):
    pass


class Setting(Base):
    __tablename__ = "setting"
    key: Mapped[str] = mapped_column(primary_key=True)
    value: Mapped[str]


class AdminUser(Base):
    __tablename__ = "admin_user"
    id: Mapped[int] = mapped_column(primary_key=True)
    login: Mapped[str] = mapped_column(unique=True)
    name: Mapped[str] = mapped_column(default="")
    email: Mapped[str] = mapped_column(default="")
    password_hash: Mapped[str]
    language: Mapped[str] = mapped_column(default="")
    disabled: Mapped[bool] = mapped_column(default=False)
    # comma-separated roles (roles.py); accounts from before roles existed are board
    roles: Mapped[str] = mapped_column(default="board")
    created_at: Mapped[str] = mapped_column(default=utcnow)


class AdminSession(Base):
    __tablename__ = "admin_session"
    id: Mapped[int] = mapped_column(primary_key=True)
    token_hash: Mapped[str] = mapped_column(unique=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("admin_user.id", ondelete="CASCADE"))
    created_at: Mapped[str] = mapped_column(default=utcnow)
    expires_at: Mapped[str]


class ApiToken(Base):
    __tablename__ = "api_token"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    token_hash: Mapped[str] = mapped_column(unique=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("admin_user.id", ondelete="CASCADE"))
    roles: Mapped[str] = mapped_column(default="board")  # acts with these, as far as its owner still has them
    created_at: Mapped[str] = mapped_column(default=utcnow)
    last_used_at: Mapped[str | None] = mapped_column(default=None)


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[str] = mapped_column(default=utcnow)
    actor: Mapped[str]
    command: Mapped[str]
    target: Mapped[str] = mapped_column(default="")
    detail: Mapped[str] = mapped_column(default="{}")


class Department(Base):
    """A part of the club with its own fees (Abteilung / Vereinsbereich), e.g. football, gymnastics."""

    __tablename__ = "department"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(unique=True)
    description: Mapped[str] = mapped_column(default="")
    sort: Mapped[int] = mapped_column(default=0)
    # Main contact person and deputy; empty = inherited from above (structure.py)
    contact_member_id: Mapped[int | None] = mapped_column(ForeignKey("member.id", ondelete="SET NULL"), default=None)
    deputy_member_id: Mapped[int | None] = mapped_column(ForeignKey("member.id", ondelete="SET NULL"), default=None)


class SportGroup(Base):
    """A training group, in a department or on its own (every level of structure is optional); attendance lists
    are kept per group."""

    __tablename__ = "sport_group"
    id: Mapped[int] = mapped_column(primary_key=True)
    department_id: Mapped[int | None] = mapped_column(ForeignKey("department.id", ondelete="RESTRICT"), default=None)
    name: Mapped[str]
    description: Mapped[str] = mapped_column(default="")
    sort: Mapped[int] = mapped_column(default=0)
    # Main contact person and deputy; empty = inherited from above (structure.py)
    contact_member_id: Mapped[int | None] = mapped_column(ForeignKey("member.id", ondelete="SET NULL"), default=None)
    deputy_member_id: Mapped[int | None] = mapped_column(ForeignKey("member.id", ondelete="SET NULL"), default=None)


class Family(Base):
    __tablename__ = "family"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    payer_member_id: Mapped[int | None] = mapped_column(ForeignKey("member.id", ondelete="SET NULL"), default=None)
    notes: Mapped[str] = mapped_column(default="")
    created_at: Mapped[str] = mapped_column(default=utcnow)
    updated_at: Mapped[str] = mapped_column(default=utcnow, onupdate=utcnow)


class Member(Base):
    """One person. Every person of a family membership is a member of their own (plan, "Mitglieder")."""

    __tablename__ = "member"
    id: Mapped[int] = mapped_column(primary_key=True)
    member_no: Mapped[str | None] = mapped_column(unique=True, default=None)
    first_name: Mapped[str]
    last_name: Mapped[str]
    birth_date: Mapped[str | None] = mapped_column(default=None)
    gender: Mapped[str] = mapped_column(default="")  # "" | f | m | d
    street: Mapped[str] = mapped_column(default="")
    postcode: Mapped[str] = mapped_column(default="")
    city: Mapped[str] = mapped_column(default="")
    country: Mapped[str] = mapped_column(default="DE")
    phone: Mapped[str] = mapped_column(default="")
    email: Mapped[str] = mapped_column(default="")
    whatsapp_on: Mapped[str | None] = mapped_column(default=None)  # the day the member agreed to WhatsApp messages
    info_opt_out: Mapped[bool] = mapped_column(default=False)  # no information messages (obligatory ones still come)
    language: Mapped[str] = mapped_column(default="")
    joined_on: Mapped[str]
    notice_on: Mapped[str | None] = mapped_column(default=None)  # the day the notice to leave came in
    left_on: Mapped[str | None] = mapped_column(default=None)  # the last day of membership
    # withdrawn before the membership began (cancelled before joined_on): it never took effect, no fees, not a member
    # on any day; the record stays for the documents (and may be archived)
    withdrawn_on: Mapped[str | None] = mapped_column(default=None)
    # archived (archive.py): a former member hidden from lists, searches, pickers, messages and exports; the data
    # stays and counts in statistics of earlier days. retention_due_on: the day the daily job found the retention
    # period over (a notice offers the final deletion; nothing is deleted by itself)
    archived_on: Mapped[str | None] = mapped_column(default=None)
    retention_due_on: Mapped[str | None] = mapped_column(default=None)
    family_id: Mapped[int | None] = mapped_column(ForeignKey("family.id", ondelete="SET NULL"), default=None)
    account_holder: Mapped[str] = mapped_column(default="")
    iban_enc: Mapped[str] = mapped_column(default="")  # encrypted (crypto.py)
    iban_hint: Mapped[str] = mapped_column(default="")  # masked, for lists: "DE89 •••• 3000"
    bic: Mapped[str] = mapped_column(default="")
    mandate_ref: Mapped[str | None] = mapped_column(unique=True, default=None)
    mandate_signed_on: Mapped[str | None] = mapped_column(default=None)
    # SEPA amendment details (amendments.py): the mandate as the bank last saw it, kept while a change of reference,
    # IBAN or the club's creditor data waits for its first debit. prev_mandate_ref set: reference and IBAN before the
    # change; prev_creditor_*: the club's creditor identifier and name before their change. amend_run_id: the final run
    # that carried the details (delivered once that run is final; a cancelled run leaves them pending)
    prev_mandate_ref: Mapped[str | None] = mapped_column(default=None)
    prev_iban_enc: Mapped[str] = mapped_column(default="")  # encrypted like the IBAN
    prev_creditor_id: Mapped[str | None] = mapped_column(default=None)
    prev_creditor_name: Mapped[str | None] = mapped_column(default=None)
    # the signature day of a mandate that was removed: a new one is not signed before it
    prev_signed_on: Mapped[str | None] = mapped_column(default=None)
    amend_run_id: Mapped[int | None] = mapped_column(default=None)
    # changed or debited again after amend_run_id: such runs with the prev_* values before each (JSON list, encrypted),
    # should one be cancelled
    amend_before_enc: Mapped[str] = mapped_column(default="")
    # earlier references of the current mandate (changed as amendments, JSON list): a return on one of them still
    # stops direct debits; a new mandate empties it
    mandate_aliases: Mapped[str] = mapped_column(default="[]")
    # account details that are no IBAN (a US account with routing number …), encrypted like the IBAN; for lists only
    # the masked hint ("•••• 6789")
    account_enc: Mapped[str] = mapped_column(default="")
    account_hint: Mapped[str] = mapped_column(default="")
    notes: Mapped[str] = mapped_column(default="")
    import_batch: Mapped[str | None] = mapped_column(default=None)  # the member list import that made the member
    import_line: Mapped[int | None] = mapped_column(default=None)  # its line in that file
    created_at: Mapped[str] = mapped_column(default=utcnow)
    updated_at: Mapped[str] = mapped_column(default=utcnow, onupdate=utcnow)

    departments: Mapped[list["MemberDepartment"]] = relationship(
        cascade="all, delete-orphan", order_by="MemberDepartment.joined_on")
    earlier: Mapped[list["MemberPeriod"]] = relationship(
        cascade="all, delete-orphan", order_by="MemberPeriod.joined_on")
    pauses: Mapped[list["MemberPause"]] = relationship(
        cascade="all, delete-orphan", order_by="MemberPause.first_day")
    groups: Mapped[list["MemberGroup"]] = relationship(cascade="all, delete-orphan", order_by="MemberGroup.since")
    contacts: Mapped[list["MemberContact"]] = relationship(cascade="all, delete-orphan", order_by="MemberContact.sort")


class MemberPeriod(Base):
    """An earlier membership of someone who left and joined again; the current one is on the member itself."""

    __tablename__ = "member_period"
    id: Mapped[int] = mapped_column(primary_key=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("member.id", ondelete="CASCADE"))
    joined_on: Mapped[str]
    notice_on: Mapped[str | None] = mapped_column(default=None)
    left_on: Mapped[str]


class MemberPause(Base):
    """A time the membership rests (a year abroad, parental leave …), first and last day included; without a last day
    until further notice. The person stays a member; what rests is decided by the fees, assemblies, work hours … No
    reason is stored: it would often be health data. Only the days within a membership count."""

    __tablename__ = "member_pause"
    id: Mapped[int] = mapped_column(primary_key=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("member.id", ondelete="CASCADE"))
    first_day: Mapped[str]
    last_day: Mapped[str | None] = mapped_column(default=None)


class MemberDepartment(Base):
    """Membership in a department from `joined_on` to `left_on` (inclusive); the fees follow it."""

    __tablename__ = "member_department"
    id: Mapped[int] = mapped_column(primary_key=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("member.id", ondelete="CASCADE"))
    department_id: Mapped[int] = mapped_column(ForeignKey("department.id", ondelete="RESTRICT"))
    joined_on: Mapped[str]
    left_on: Mapped[str | None] = mapped_column(default=None)


class MemberGroup(Base):
    """Membership in a training group from `since` to `until` (inclusive; None: open). Leaving a group ends the row
    instead of deleting it, so counts for an earlier day stay right (Kristian, 2026-12-21)."""

    __tablename__ = "member_group"
    id: Mapped[int] = mapped_column(primary_key=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("member.id", ondelete="CASCADE"))
    group_id: Mapped[int] = mapped_column(ForeignKey("sport_group.id", ondelete="CASCADE"))
    role: Mapped[str] = mapped_column(default="participant")  # participant | coach | helper
    since: Mapped[str]
    until: Mapped[str | None] = mapped_column(default=None)


class MemberContact(Base):
    """Someone to reach about a member: a guardian (parent of a child), an emergency contact or another person."""

    __tablename__ = "member_contact"
    id: Mapped[int] = mapped_column(primary_key=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("member.id", ondelete="CASCADE"))
    kind: Mapped[str]  # guardian | emergency | other
    name: Mapped[str]
    relation: Mapped[str] = mapped_column(default="")
    phone: Mapped[str] = mapped_column(default="")
    email: Mapped[str] = mapped_column(default="")
    whatsapp_on: Mapped[str | None] = mapped_column(default=None)
    info_opt_out: Mapped[bool] = mapped_column(default=False)
    receives_messages: Mapped[bool] = mapped_column(default=True)  # club messages also go to this contact
    notes: Mapped[str] = mapped_column(default="")
    sort: Mapped[int] = mapped_column(default=0)


class StoredFile(Base):
    """A file in the file store (filestore.py): where it lies and what it is; the bytes are not in the database."""

    __tablename__ = "stored_file"
    id: Mapped[int] = mapped_column(primary_key=True)
    store: Mapped[str]  # folder | docs
    owner: Mapped[str] = mapped_column(default="")  # what the file belongs to, e.g. "fee_run:3"
    name: Mapped[str]
    media_type: Mapped[str]
    size: Mapped[int]
    sha256: Mapped[str]
    location: Mapped[str]
    encrypted: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[str] = mapped_column(default=utcnow)


class FeeCategory(Base):
    """A reduced fee (children, pensioners …); with an age range given by age, else set on the member by hand."""

    __tablename__ = "fee_category"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(unique=True)
    age_from: Mapped[int | None] = mapped_column(default=None)
    age_to: Mapped[int | None] = mapped_column(default=None)
    sort: Mapped[int] = mapped_column(default=0)


class FeeRate(Base):
    """A fee per period from `valid_from` on: for a person (by category) or a family; per department or the base."""

    __tablename__ = "fee_rate"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str]  # person | family
    department_id: Mapped[int | None] = mapped_column(ForeignKey("department.id", ondelete="CASCADE"), default=None)
    category_id: Mapped[int | None] = mapped_column(ForeignKey("fee_category.id", ondelete="CASCADE"), default=None)
    amount_cents: Mapped[int]
    valid_from: Mapped[str]


class MemberFee(Base):
    """The fee details of a member (module "fees"): a category set by hand, or exempt (honorary members)."""

    __tablename__ = "member_fee"
    member_id: Mapped[int] = mapped_column(ForeignKey("member.id", ondelete="CASCADE"), primary_key=True)
    category_id: Mapped[int | None] = mapped_column(ForeignKey("fee_category.id", ondelete="SET NULL"), default=None)
    exempt: Mapped[bool] = mapped_column(default=False)
    # how the member pays: "" the club's default (SEPA direct debit where the club collects, else transfer) |
    # sepa | transfer | cash (feeruns.payment_method)
    payment_method: Mapped[str] = mapped_column(default="")
    # the signed mandate says bank fees of a return the payer caused are passed on (set from a sign-up whose mandate
    # had the clause; by hand otherwise): only then a return fee is charged (payments, decisions 2026-12-21)
    fee_clause: Mapped[bool] = mapped_column(default=False)


class FeeRun(Base):
    """The fees of one period: a draft to check, then final with its SEPA file."""

    __tablename__ = "fee_run"
    id: Mapped[int] = mapped_column(primary_key=True)
    period_start: Mapped[str]
    period_end: Mapped[str]
    # main | supplement (what the main run of the period missed) | extra (further claims asked for at once with
    # payment requests, e.g. a return debit fee: payments/claims.py; no period of its own, final from the start)
    kind: Mapped[str] = mapped_column(default="main")
    status: Mapped[str] = mapped_column(default="draft")  # draft | final | cancelled
    collection_date: Mapped[str | None] = mapped_column(default=None)
    message_id: Mapped[str | None] = mapped_column(default=None)
    file_id: Mapped[int | None] = mapped_column(ForeignKey("stored_file.id", ondelete="RESTRICT"), default=None)
    total_cents: Mapped[int] = mapped_column(default=0)
    file_cents: Mapped[int] = mapped_column(default=0)  # what the SEPA file collects
    file_count: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[str] = mapped_column(default=utcnow)
    finalized_at: Mapped[str | None] = mapped_column(default=None)
    downloaded_at: Mapped[str | None] = mapped_column(default=None)  # first download of the file
    cancelled_at: Mapped[str | None] = mapped_column(default=None)
    cancel_reason: Mapped[str] = mapped_column(default="")
    auto: Mapped[bool] = mapped_column(default=False)  # made by Vereinsheim after the period ended (automatic draft)
    currency: Mapped[str] = mapped_column(default="EUR")  # the club's currency when the run was made
    due_on: Mapped[str | None] = mapped_column(default=None)  # final: by when payment requests ask to pay
    # family fees the family cap brought to nothing (JSON list of keys f:<family>:<department or 0>): no line in the
    # run, but the run says so and a supplementary run counts them as settled (feeruns._compute)
    capped_free: Mapped[str] = mapped_column(default="[]")


class FeeItem(Base):
    """What one payer owes in a run; `lines` (JSON) says for whom and what."""

    __tablename__ = "fee_item"
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("fee_run.id", ondelete="CASCADE"))
    payer_member_id: Mapped[int | None] = mapped_column(ForeignKey("member.id", ondelete="SET NULL"), default=None)
    family_id: Mapped[int | None] = mapped_column(ForeignKey("family.id", ondelete="SET NULL"), default=None)
    payer_name: Mapped[str]
    amount_cents: Mapped[int]
    problem: Mapped[str] = mapped_column(default="")  # why it is not in the SEPA file (see feeruns.PROBLEMS)
    lines: Mapped[str] = mapped_column(default="[]")
    # as written to the SEPA file (kept for matching bank statements and return debits)
    end_to_end_id: Mapped[str] = mapped_column(default="")
    mandate_ref: Mapped[str] = mapped_column(default="")
    iban_hint: Mapped[str] = mapped_column(default="")
    # the SEPA amendment details the debit carried (amendments.KINDS, comma separated; "" = none)
    amendment: Mapped[str] = mapped_column(default="")
    # members deleted for good whose data is still in this item (feeforget.py): {"payer": true, "members": [ids]};
    # anonymised once the run's own retention period is over, then "{}" again
    forgotten: Mapped[str] = mapped_column(default="{}")


class PersonalLink(Base):
    """A link with a token for one person and one purpose (links.py); only the token's SHA-256 is stored."""

    __tablename__ = "personal_link"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str]  # join | consent | cancel | unsubscribe | coach | …
    token_hash: Mapped[str] = mapped_column(unique=True)
    member_id: Mapped[int | None] = mapped_column(ForeignKey("member.id", ondelete="CASCADE"), default=None)
    group_id: Mapped[int | None] = mapped_column(ForeignKey("sport_group.id", ondelete="CASCADE"), default=None)
    label: Mapped[str] = mapped_column(default="")
    single_use: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[str] = mapped_column(default=utcnow)
    expires_at: Mapped[str | None] = mapped_column(default=None)
    used_at: Mapped[str | None] = mapped_column(default=None)
    revoked_at: Mapped[str | None] = mapped_column(default=None)
    # optional short PIN asked on every use (coach links): salted SHA-256 "salt$hash", "" = none (coachlinks.py)
    pin_hash: Mapped[str] = mapped_column(default="")
    # wrong PINs in a row (counted before comparing, cleared by a right one or a new PIN); at coachlinks.PIN_BLOCK
    # the link is locked until the board sets a new PIN or makes a new link
    pin_failures: Mapped[int] = mapped_column(default=0)


class ConsentText(Base):
    """One version of a text people agree to or acknowledge (privacy information, club rules, photos …).
    `content` is JSON {language: {title, body}}; a new wording is a new version, old ones stay for the record."""

    __tablename__ = "consent_text"
    id: Mapped[int] = mapped_column(primary_key=True)
    topic: Mapped[str]
    version: Mapped[int]
    required: Mapped[bool] = mapped_column(default=False)
    # an editorial correction (typo, wording): answers to the versions before it stay valid
    editorial: Mapped[bool] = mapped_column(default=False)
    # the terms of use (topic "terms", terms.py): existing members are asked for this version too; if not, only who
    # signs up. Every other topic asks everybody.
    ask_members: Mapped[bool] = mapped_column(default=True)
    content: Mapped[str]
    created_at: Mapped[str] = mapped_column(default=utcnow)
    retired_at: Mapped[str | None] = mapped_column(default=None)  # set on every version of a topic no longer asked


class Consent(Base):
    """Who agreed (or declined) which version of a text, when and how; the newest row per topic counts."""

    __tablename__ = "consent"
    id: Mapped[int] = mapped_column(primary_key=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("member.id", ondelete="CASCADE"))
    text_id: Mapped[int] = mapped_column(ForeignKey("consent_text.id", ondelete="RESTRICT"))
    agreed: Mapped[bool]
    at: Mapped[str] = mapped_column(default=utcnow)
    via: Mapped[str]  # portal | link | admin | coach | paper
    recorded_by: Mapped[str] = mapped_column(default="")  # who took an oral or paper consent


class Application(Base):
    """What someone sent through the sign-up portal, until the board accepts (a member is made) or deletes it.
    The data (with the IBAN) is stored encrypted."""

    __tablename__ = "application"
    id: Mapped[int] = mapped_column(primary_key=True)
    link_id: Mapped[int | None] = mapped_column(ForeignKey("personal_link.id", ondelete="SET NULL"), default=None)
    display_name: Mapped[str]
    data_enc: Mapped[str]
    submit_hash: Mapped[str] = mapped_column(default="")  # SHA-256 of what was sent: a repeated send is "received"
    created_at: Mapped[str] = mapped_column(default=utcnow)
    accepted_at: Mapped[str | None] = mapped_column(default=None)
    # the member made from it; deleting the member deletes the application with it
    member_id: Mapped[int | None] = mapped_column(ForeignKey("member.id", ondelete="CASCADE"), default=None)


class AdmissionFee(Base):
    """An admission fee due on joining the club (department None) or a department. The amount comes from the rates
    in force on `due_on` and is fixed when a final fee run charges it (`run_id`): `amount_cents` the gross fee,
    `charged_cents` what was charged after the waiver. A department with charged admission fees cannot be deleted."""

    __tablename__ = "admission_fee"
    id: Mapped[int] = mapped_column(primary_key=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("member.id", ondelete="CASCADE"))
    department_id: Mapped[int | None] = mapped_column(ForeignKey("department.id", ondelete="RESTRICT"), default=None)
    due_on: Mapped[str]
    waived_all: Mapped[bool] = mapped_column(default=False)
    waived_cents: Mapped[int] = mapped_column(default=0)
    waive_reason: Mapped[str] = mapped_column(default="")
    run_id: Mapped[int | None] = mapped_column(ForeignKey("fee_run.id", ondelete="SET NULL"), default=None)
    amount_cents: Mapped[int] = mapped_column(default=0)
    charged_cents: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[str] = mapped_column(default=utcnow)


class Job(Base):
    """Work that runs in the background (worker.py) with its progress: sending a message to many, later others."""

    __tablename__ = "job"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str]  # what runs, e.g. "message"
    target_id: Mapped[int | None] = mapped_column(default=None)  # what it works on, e.g. the message id
    status: Mapped[str] = mapped_column(default="queued")  # queued | running | done | cancelled | interrupted | failed
    total: Mapped[int] = mapped_column(default=0)
    done: Mapped[int] = mapped_column(default=0)
    failed: Mapped[int] = mapped_column(default=0)
    actor: Mapped[str] = mapped_column(default="")
    error: Mapped[str] = mapped_column(default="")  # why the whole job failed (not a single recipient)
    created_at: Mapped[str] = mapped_column(default=utcnow)
    started_at: Mapped[str | None] = mapped_column(default=None)
    finished_at: Mapped[str | None] = mapped_column(default=None)


class MessageFile(Base):
    """A file that goes out with a message's e-mails. `number` is how the text names a picture (`picture:<number>`);
    one the text does not show is an attachment. Gone with the message's text (messages.py)."""

    __tablename__ = "message_file"
    id: Mapped[int] = mapped_column(primary_key=True)
    message_id: Mapped[int] = mapped_column(ForeignKey("message.id", ondelete="CASCADE"))
    file_id: Mapped[int] = mapped_column(ForeignKey("stored_file.id", ondelete="RESTRICT"), unique=True)
    number: Mapped[int]


class Message(Base):
    """A message the club sent (module "messages"): to whom (as chosen), by which channels, and its text. The body is
    cleared after the retention time (messages.py); the log of recipients stays."""

    __tablename__ = "message"
    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[str] = mapped_column(default=utcnow)
    created_by: Mapped[str] = mapped_column(default="")
    audience_kind: Mapped[str]  # members | group | department | club
    audience_names: Mapped[str] = mapped_column(default="[]")  # JSON: names of the members, groups or departments
    # JSON: kind "members": ids, in the order of the names (0: no member)
    audience_ids: Mapped[str] = mapped_column(default="[]")
    channels: Mapped[str]  # comma-separated: email, whatsapp
    whatsapp_mode: Mapped[str] = mapped_column(default="")  # "" | links (by hand) | api (club number)
    subject: Mapped[str] = mapped_column(default="")
    body: Mapped[str] = mapped_column(default="")
    reply_to: Mapped[str] = mapped_column(default="")
    lang: Mapped[str] = mapped_column(default="en")  # the language for recipients without one of their own
    kind: Mapped[str] = mapped_column(default="info")  # info (members may opt out) | duty (obligatory: fees, meeting)
    route: Mapped[str] = mapped_column(default="both")  # both | email | whatsapp | whatsapp_else_email
    body_cleared_at: Mapped[str | None] = mapped_column(default=None)
    # payment requests of a fee run: each recipient gets the text and PDF of their own claim (fee_item_id)
    fee_run_id: Mapped[int | None] = mapped_column(ForeignKey("fee_run.id", ondelete="SET NULL"), default=None)
    # payment reminders (payments): 1 or 2; each recipient gets the reminder of their claim (fee_item_id)
    reminder_level: Mapped[int] = mapped_column(default=0)
    # "prenotice": each recipient gets the pre-notification of their changed debit (fee_item_id; payments/papers.py)
    purpose: Mapped[str] = mapped_column(default="")


class MessageRecipient(Base):
    """One address a message goes to by one channel; people sharing an address get it once (`about` names them)."""

    __tablename__ = "message_recipient"
    id: Mapped[int] = mapped_column(primary_key=True)
    message_id: Mapped[int] = mapped_column(ForeignKey("message.id", ondelete="CASCADE"))
    member_id: Mapped[int | None] = mapped_column(ForeignKey("member.id", ondelete="SET NULL"), default=None)
    contact_id: Mapped[int | None] = mapped_column(ForeignKey("member_contact.id", ondelete="SET NULL"), default=None)
    name: Mapped[str]
    about: Mapped[str] = mapped_column(default="")  # who else it is for: the members of contacts, others sharing it
    people: Mapped[str] = mapped_column(default="[]")  # JSON keys of everyone at this address: "m<id>", "c<id>"
    as_member: Mapped[bool] = mapped_column(default=False)  # one of them is a member (the footer says so)
    channel: Mapped[str]  # email | whatsapp
    address: Mapped[str] = mapped_column(default="")  # e-mail address or phone digits; cleared with the body
    lang: Mapped[str] = mapped_column(default="")
    # pending (the server sends) | sending (handed to the server, no answer yet) | sent | failed | skipped (consent
    # or address gone before sending) | open (to send by hand) | opened (WhatsApp opened) | done (ticked off)
    status: Mapped[str] = mapped_column(default="pending")
    error: Mapped[str] = mapped_column(default="")
    external_id: Mapped[str] = mapped_column(default="")  # the WhatsApp message id
    sent_at: Mapped[str | None] = mapped_column(default=None)
    fee_item_id: Mapped[int | None] = mapped_column(ForeignKey("fee_item.id", ondelete="SET NULL"), default=None)
    # an e-mail a module makes for this recipient ("<kind>:<id>", messages.MAIL_BUILDERS; a coach's statement)
    mail_ref: Mapped[str] = mapped_column(default="")


class MessageSignature(Base):
    """Who signed the paper in one recipient's e-mail on screen and how (membership_letter.py), encrypted. Gone once it
    is sent, after a day at the latest (messages.drop_old_signatures)."""

    __tablename__ = "message_signature"
    id: Mapped[int] = mapped_column(primary_key=True)
    recipient_id: Mapped[int] = mapped_column(ForeignKey("message_recipient.id", ondelete="CASCADE"), unique=True)
    signature_enc: Mapped[str]


class ReleaseHold(Base):
    """A fee run or a message that waits before it goes out (releases.py): one version of it, a change makes a new
    one."""

    __tablename__ = "release_hold"
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int | None] = mapped_column(ForeignKey("fee_run.id", ondelete="CASCADE"), default=None)
    message_id: Mapped[int | None] = mapped_column(ForeignKey("message.id", ondelete="CASCADE"), default=None)
    way: Mapped[str]  # delay | approval | both
    minutes: Mapped[int]  # the grace period
    # waiting (for somebody) | counting (until due_at) | released | withdrawn | failed
    state: Mapped[str]
    created_at: Mapped[str] = mapped_column(default=utcnow)
    created_by: Mapped[str]
    user_id: Mapped[int | None] = mapped_column(ForeignKey("admin_user.id", ondelete="SET NULL"), default=None)
    lang: Mapped[str] = mapped_column(default="en")
    params: Mapped[str] = mapped_column(default="{}")  # JSON: what a fee run is made final with (releases.RunPlan)
    approved_at: Mapped[str | None] = mapped_column(default=None)
    approved_by: Mapped[str] = mapped_column(default="")
    due_at: Mapped[str | None] = mapped_column(default=None)
    ended_at: Mapped[str | None] = mapped_column(default=None)
    ended_by: Mapped[str] = mapped_column(default="")
    error: Mapped[str] = mapped_column(default="")  # JSON: an error code with its values


class MemberDocument(Base):
    """A signed document of a member (documents.py): application or cancellation, a PDF in the file store."""

    __tablename__ = "member_document"
    id: Mapped[int] = mapped_column(primary_key=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("member.id", ondelete="CASCADE"))
    kind: Mapped[str]  # application | cancellation | withdrawal (cancelled before the membership began)
    file_id: Mapped[int] = mapped_column(ForeignKey("stored_file.id", ondelete="RESTRICT"))
    left_on: Mapped[str | None] = mapped_column(default=None)  # a cancellation: the last day it set
    link_id: Mapped[int | None] = mapped_column(ForeignKey("personal_link.id", ondelete="SET NULL"), default=None)
    submit_hash: Mapped[str | None] = mapped_column(default=None)  # sent through a link: to answer a repeated send
    transliterated: Mapped[bool] = mapped_column(default=False)  # names in a script the PDF font lacks
    withdrawn_at: Mapped[str | None] = mapped_column(default=None)  # the cancellation was taken back
    withdrawn_by: Mapped[str] = mapped_column(default="")
    created_at: Mapped[str] = mapped_column(default=utcnow)


class FeeRequestFile(Base):
    """All payment requests of a final fee run as one PDF (payrequests.py), made in the background and fetched once
    by who asked; deleted then, at the latest after an hour."""

    __tablename__ = "fee_request_file"
    id: Mapped[int] = mapped_column(primary_key=True)
    actor: Mapped[str]
    run_id: Mapped[int] = mapped_column(ForeignKey("fee_run.id", ondelete="CASCADE"))
    lang: Mapped[str] = mapped_column(default="en")
    file_id: Mapped[int | None] = mapped_column(ForeignKey("stored_file.id", ondelete="SET NULL"), default=None)
    created_at: Mapped[str] = mapped_column(default=utcnow)


class MemberExport(Base):
    """A member list export (exports.py) built in the background: what was asked (filters and columns, no personal
    data) and the file, which is fetched once and deleted after an hour at the latest."""

    __tablename__ = "member_export"
    id: Mapped[int] = mapped_column(primary_key=True)
    actor: Mapped[str]  # who asked; only they may fetch the file
    params: Mapped[str] = mapped_column(default="{}")
    file_id: Mapped[int | None] = mapped_column(ForeignKey("stored_file.id", ondelete="SET NULL"), default=None)
    created_at: Mapped[str] = mapped_column(default=utcnow)
