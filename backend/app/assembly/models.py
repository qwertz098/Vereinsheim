"""ORM classes of assemblies and bodies (tables in `schema.py`). Days as yyyy-mm-dd, times as HH:MM (the club's local
time), stamps as UTC ISO; lists as JSON text."""

from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from ..models import Base, utcnow


class AsmBody(Base):
    """A body of the club with its rules from the statutes."""

    __tablename__ = "asm_body"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(unique=True)
    kind: Mapped[str] = mapped_column(default="general")  # general | board | department | youth | committee | other
    department_id: Mapped[int | None] = mapped_column(ForeignKey("department.id", ondelete="SET NULL"), default=None)
    invite_days: Mapped[int] = mapped_column(default=14)  # full days between the invitation and the meeting
    invite_forms: Mapped[str] = mapped_column(default='["email","post"]')  # email | post | website
    motion_days: Mapped[int] = mapped_column(default=7)  # motions in by this many days before the meeting
    voters: Mapped[str] = mapped_column(default="members")  # members | department | offices
    min_age: Mapped[int | None] = mapped_column(default=None)  # on the meeting's day
    max_age: Mapped[int | None] = mapped_column(default=None)  # youth assemblies
    min_months: Mapped[int] = mapped_column(default=0)  # months of membership on the meeting's day
    active_only: Mapped[bool] = mapped_column(default=False)  # only members in a group on the meeting's day
    paused_vote: Mapped[bool] = mapped_column(default=False)  # members whose membership rests that day vote too
    minors: Mapped[str] = mapped_column(default="none")  # none | guardians_invited | guardians_vote
    proxies: Mapped[bool] = mapped_column(default=False)
    proxy_limit: Mapped[int] = mapped_column(default=1)  # proxies one present member may carry
    quorum_kind: Mapped[str] = mapped_column(default="none")  # none | count | percent (of those entitled)
    quorum_value: Mapped[int] = mapped_column(default=0)
    abstentions_count: Mapped[bool] = mapped_column(default=False)  # abstentions count as votes cast
    calendar: Mapped[bool] = mapped_column(default=True)  # meetings get a (draft) date on the website
    active: Mapped[bool] = mapped_column(default=True)
    sort: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[str] = mapped_column(default=utcnow)


class AsmOffice(Base):
    """An office of a body (chair, deputy, treasurer …) with its seats and its term."""

    __tablename__ = "asm_office"
    id: Mapped[int] = mapped_column(primary_key=True)
    body_id: Mapped[int] = mapped_column(ForeignKey("asm_body.id", ondelete="RESTRICT"))
    name: Mapped[str]
    kind: Mapped[str] = mapped_column(default="other")
    seats: Mapped[int] = mapped_column(default=1)
    term_years: Mapped[int] = mapped_column(default=2)  # 0: open-ended
    until_successor: Mapped[bool] = mapped_column(default=True)  # stays in office after its end until a successor
    active: Mapped[bool] = mapped_column(default=True)
    sort: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[str] = mapped_column(default=utcnow)


class AsmMeeting(Base):
    __tablename__ = "asm_meeting"
    id: Mapped[int] = mapped_column(primary_key=True)
    body_id: Mapped[int] = mapped_column(ForeignKey("asm_body.id", ondelete="RESTRICT"))
    title: Mapped[str]
    kind: Mapped[str] = mapped_column(default="ordinary")  # ordinary | extraordinary
    day: Mapped[str]
    start_time: Mapped[str | None] = mapped_column(default=None)
    end_time: Mapped[str | None] = mapped_column(default=None)
    place: Mapped[str] = mapped_column(default="")
    online_url: Mapped[str] = mapped_column(default="")
    status: Mapped[str] = mapped_column(default="planned")  # planned | invited | open | closed | cancelled
    invited_on: Mapped[str | None] = mapped_column(default=None)  # the club's local day of the first invitation
    invite_forms: Mapped[str] = mapped_column(default="[]")
    invite_note: Mapped[str] = mapped_column(default="")
    latest_invite_on: Mapped[str | None] = mapped_column(default=None)  # the deadline as it was when inviting
    entitled_count: Mapped[int] = mapped_column(default=0)  # those entitled to vote when it was opened
    rules: Mapped[str] = mapped_column(default="")  # the body's rules when it was opened (core.held_body)
    hp_event_id: Mapped[int | None] = mapped_column(ForeignKey("hp_event.id", ondelete="SET NULL"), unique=True,
                                                    default=None)
    hp_post_id: Mapped[int | None] = mapped_column(ForeignKey("hp_post.id", ondelete="SET NULL"), unique=True,
                                                   default=None)
    chair_name: Mapped[str] = mapped_column(default="")
    taker_name: Mapped[str] = mapped_column(default="")
    opened_at: Mapped[str | None] = mapped_column(default=None)
    closed_at: Mapped[str | None] = mapped_column(default=None)
    minutes_intro: Mapped[str] = mapped_column(default="")
    minutes_end: Mapped[str] = mapped_column(default="")
    chair_signature: Mapped[str | None] = mapped_column(default=None)  # JSON strokes or typed name
    chair_signed_by: Mapped[str] = mapped_column(default="")
    chair_signed_at: Mapped[str | None] = mapped_column(default=None)
    taker_signature: Mapped[str | None] = mapped_column(default=None)
    taker_signed_by: Mapped[str] = mapped_column(default="")
    taker_signed_at: Mapped[str | None] = mapped_column(default=None)
    file_id: Mapped[int | None] = mapped_column(ForeignKey("stored_file.id", ondelete="RESTRICT"), default=None)
    locked_at: Mapped[str | None] = mapped_column(default=None)
    minutes_sent_at: Mapped[str | None] = mapped_column(default=None)  # the signed minutes went out by e-mail
    cancel_reason: Mapped[str] = mapped_column(default="")
    told_at: Mapped[str | None] = mapped_column(default=None)  # those invited were told of the cancellation
    created_by: Mapped[str] = mapped_column(default="")
    created_at: Mapped[str] = mapped_column(default=utcnow)
    updated_at: Mapped[str] = mapped_column(default=utcnow, onupdate=utcnow)


class AsmMotion(Base):
    __tablename__ = "asm_motion"
    id: Mapped[int] = mapped_column(primary_key=True)
    meeting_id: Mapped[int] = mapped_column(ForeignKey("asm_meeting.id", ondelete="CASCADE"))
    member_id: Mapped[int | None] = mapped_column(ForeignKey("member.id", ondelete="SET NULL"), default=None)
    name: Mapped[str] = mapped_column(default="")
    title: Mapped[str]
    text: Mapped[str] = mapped_column(default="")
    received_on: Mapped[str]
    status: Mapped[str] = mapped_column(default="received")  # received | admitted | rejected | withdrawn
    created_at: Mapped[str] = mapped_column(default=utcnow)


class AsmItem(Base):
    """An item of the agenda; for a vote its counts and outcome, for an election its office, seats and candidates."""

    __tablename__ = "asm_item"
    id: Mapped[int] = mapped_column(primary_key=True)
    meeting_id: Mapped[int] = mapped_column(ForeignKey("asm_meeting.id", ondelete="CASCADE"))
    pos: Mapped[int] = mapped_column(default=0)
    title: Mapped[str]
    description: Mapped[str] = mapped_column(default="")
    kind: Mapped[str] = mapped_column(default="info")  # info | resolution | statute | election
    majority: Mapped[str] = mapped_column(default="simple")  # simple | absolute | two_thirds | three_quarters
    abstentions_count: Mapped[bool | None] = mapped_column(default=None)  # None: the body's rule
    secret: Mapped[bool] = mapped_column(default=False)
    office_id: Mapped[int | None] = mapped_column(ForeignKey("asm_office.id", ondelete="SET NULL"), default=None)
    office_name: Mapped[str] = mapped_column(default="")  # its name at the ballot (the minutes print it)
    seats: Mapped[int] = mapped_column(default=1)
    motion_id: Mapped[int | None] = mapped_column(ForeignKey("asm_motion.id", ondelete="SET NULL"), default=None)
    yes: Mapped[int | None] = mapped_column(default=None)
    no: Mapped[int | None] = mapped_column(default=None)
    abstain: Mapped[int | None] = mapped_column(default=None)
    invalid: Mapped[int | None] = mapped_column(default=None)
    ballots: Mapped[int | None] = mapped_column(default=None)
    present_votes: Mapped[int | None] = mapped_column(default=None)  # votes present when it was decided
    outcome: Mapped[str] = mapped_column(default="")  # adopted | rejected | elected | tie | none
    resolution: Mapped[str] = mapped_column(default="")  # the wording decided
    notes: Mapped[str] = mapped_column(default="")  # the minutes of the item
    rounds: Mapped[str] = mapped_column(default="[]")  # earlier ballots of an election (a tie, a second round)
    voted_at: Mapped[str | None] = mapped_column(default=None)
    applied_at: Mapped[str | None] = mapped_column(default=None)  # election: office holders updated
    created_at: Mapped[str] = mapped_column(default=utcnow)


class AsmCandidate(Base):
    __tablename__ = "asm_candidate"
    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("asm_item.id", ondelete="CASCADE"))
    member_id: Mapped[int | None] = mapped_column(ForeignKey("member.id", ondelete="SET NULL"), default=None)
    name: Mapped[str]
    votes: Mapped[int | None] = mapped_column(default=None)
    elected: Mapped[bool] = mapped_column(default=False)
    accepted: Mapped[bool] = mapped_column(default=False)
    # the earlier ballot (1, 2 …) that elected them: seat kept, not standing in a further ballot
    elected_in: Mapped[int | None] = mapped_column(default=None)
    sort: Mapped[int] = mapped_column(default=0)


class AsmAttachment(Base):
    __tablename__ = "asm_attachment"
    id: Mapped[int] = mapped_column(primary_key=True)
    meeting_id: Mapped[int] = mapped_column(ForeignKey("asm_meeting.id", ondelete="CASCADE"))
    item_id: Mapped[int | None] = mapped_column(ForeignKey("asm_item.id", ondelete="SET NULL"), default=None)
    file_id: Mapped[int] = mapped_column(ForeignKey("stored_file.id", ondelete="RESTRICT"))
    name: Mapped[str]
    created_at: Mapped[str] = mapped_column(default=utcnow)


class AsmTerm(Base):
    """Who held an office from when to when. `end_on` is the planned end of the term, `ended_on` the day it really
    ended (with `end_reason`); a term past its `end_on` without `ended_on` lasts until a successor (statutes)."""

    __tablename__ = "asm_term"
    id: Mapped[int] = mapped_column(primary_key=True)
    office_id: Mapped[int] = mapped_column(ForeignKey("asm_office.id", ondelete="RESTRICT"))
    member_id: Mapped[int | None] = mapped_column(ForeignKey("member.id", ondelete="SET NULL"), default=None)
    name: Mapped[str]
    start_on: Mapped[str]
    end_on: Mapped[str | None] = mapped_column(default=None)
    ended_on: Mapped[str | None] = mapped_column(default=None)
    end_reason: Mapped[str] = mapped_column(default="")  # term | resigned | left | archived | replaced | removed
    meeting_id: Mapped[int | None] = mapped_column(ForeignKey("asm_meeting.id", ondelete="SET NULL"), default=None)
    item_id: Mapped[int | None] = mapped_column(ForeignKey("asm_item.id", ondelete="SET NULL"), default=None)
    note: Mapped[str] = mapped_column(default="")
    created_at: Mapped[str] = mapped_column(default=utcnow)


class AsmInvitation(Base):
    """One invitation: to a member, or to a guardian of a minor (`guardian`); by e-mail through the outbox
    (`message_recipient.mail_ref` "assembly:<id>") or by post (a letter in the PDF to print)."""

    __tablename__ = "asm_invitation"
    id: Mapped[int] = mapped_column(primary_key=True)
    meeting_id: Mapped[int] = mapped_column(ForeignKey("asm_meeting.id", ondelete="CASCADE"))
    member_id: Mapped[int | None] = mapped_column(ForeignKey("member.id", ondelete="SET NULL"), default=None)
    contact_id: Mapped[int | None] = mapped_column(ForeignKey("member_contact.id", ondelete="SET NULL"), default=None)
    name: Mapped[str]
    channel: Mapped[str]  # email | post
    guardian: Mapped[bool] = mapped_column(default=False)
    resting: Mapped[bool] = mapped_column(default=False)  # it said that there is no vote: the membership rests
    message_id: Mapped[int | None] = mapped_column(default=None)
    made_on: Mapped[str]  # the club's local day it was made (sent or put in the letters)
    printed_at: Mapped[str | None] = mapped_column(default=None)
    replaced_day: Mapped[str | None] = mapped_column(default=None)  # the meeting moved from this day: invited anew
    created_at: Mapped[str] = mapped_column(default=utcnow)


class AsmAttendee(Base):
    """A line of the check-in list: a member present (`member`), a guardian voting for a minor (`guardian`, the
    minor's `member_id`), a member represented by a present one (`proxy`, carried by `holder_id`) or a guest without
    a vote (`guest`)."""

    __tablename__ = "asm_attendee"
    id: Mapped[int] = mapped_column(primary_key=True)
    meeting_id: Mapped[int] = mapped_column(ForeignKey("asm_meeting.id", ondelete="CASCADE"))
    member_id: Mapped[int | None] = mapped_column(ForeignKey("member.id", ondelete="SET NULL"), default=None)
    name: Mapped[str]
    role: Mapped[str] = mapped_column(default="member")
    for_name: Mapped[str] = mapped_column(default="")  # guardian: the minor's name
    holder_id: Mapped[int | None] = mapped_column(ForeignKey("asm_attendee.id", ondelete="CASCADE"), default=None)
    arrived_at: Mapped[str] = mapped_column(default=utcnow)
    left_at: Mapped[str | None] = mapped_column(default=None)
