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
    language: Mapped[str] = mapped_column(default="")
    joined_on: Mapped[str]
    notice_on: Mapped[str | None] = mapped_column(default=None)  # the day the notice to leave came in
    left_on: Mapped[str | None] = mapped_column(default=None)  # the last day of membership
    family_id: Mapped[int | None] = mapped_column(ForeignKey("family.id", ondelete="SET NULL"), default=None)
    account_holder: Mapped[str] = mapped_column(default="")
    iban_enc: Mapped[str] = mapped_column(default="")  # encrypted (crypto.py)
    iban_hint: Mapped[str] = mapped_column(default="")  # masked, for lists: "DE89 •••• 3000"
    bic: Mapped[str] = mapped_column(default="")
    mandate_ref: Mapped[str | None] = mapped_column(unique=True, default=None)
    mandate_signed_on: Mapped[str | None] = mapped_column(default=None)
    notes: Mapped[str] = mapped_column(default="")
    created_at: Mapped[str] = mapped_column(default=utcnow)
    updated_at: Mapped[str] = mapped_column(default=utcnow, onupdate=utcnow)

    departments: Mapped[list["MemberDepartment"]] = relationship(
        cascade="all, delete-orphan", order_by="MemberDepartment.joined_on")
    groups: Mapped[list["MemberGroup"]] = relationship(cascade="all, delete-orphan")
    contacts: Mapped[list["MemberContact"]] = relationship(cascade="all, delete-orphan", order_by="MemberContact.sort")


class MemberDepartment(Base):
    """Membership in a department from `joined_on` to `left_on` (inclusive); the fees follow it."""

    __tablename__ = "member_department"
    id: Mapped[int] = mapped_column(primary_key=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("member.id", ondelete="CASCADE"))
    department_id: Mapped[int] = mapped_column(ForeignKey("department.id", ondelete="RESTRICT"))
    joined_on: Mapped[str]
    left_on: Mapped[str | None] = mapped_column(default=None)


class MemberGroup(Base):
    __tablename__ = "member_group"
    member_id: Mapped[int] = mapped_column(ForeignKey("member.id", ondelete="CASCADE"), primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("sport_group.id", ondelete="CASCADE"), primary_key=True)
    role: Mapped[str] = mapped_column(default="participant")  # participant | coach | helper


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
    receives_messages: Mapped[bool] = mapped_column(default=True)  # club messages also go to this contact
    notes: Mapped[str] = mapped_column(default="")
    sort: Mapped[int] = mapped_column(default=0)
