"""ORM classes of competitions (tables in `schema.py`). Days as yyyy-mm-dd, measured values as integers in thousandths
of the discipline's unit, entry fees in minor units of the club's currency."""

from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from ..models import Base, utcnow


class CompDiscipline(Base):
    """What is measured: `measure` time (value in milliseconds), distance (millimetres), points or number
    (thousandths), or place (no value, only the place counts); `better` says which way is better; `team` marks a
    team discipline (relay, match)."""

    __tablename__ = "comp_discipline"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(unique=True)
    measure: Mapped[str] = mapped_column(default="time")  # time | distance | points | number | place
    unit: Mapped[str] = mapped_column(default="")  # shown after the value ("m", "pts", "kg"); time has none
    decimals: Mapped[int] = mapped_column(default=2)
    better: Mapped[str] = mapped_column(default="lower")  # lower | higher
    allow_negative: Mapped[bool] = mapped_column(default=False)  # points below zero (penalties); off by default
    team: Mapped[bool] = mapped_column(default=False)
    department_id: Mapped[int | None] = mapped_column(ForeignKey("department.id", ondelete="SET NULL"), default=None)
    active: Mapped[bool] = mapped_column(default=True)
    sort: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[str] = mapped_column(default=utcnow)


class CompEvent(Base):
    """A competition: a league match, a tournament, a championship, a race … on `start_date` (to `end_date`)."""

    __tablename__ = "comp_event"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    start_date: Mapped[str]
    end_date: Mapped[str | None] = mapped_column(default=None)
    place: Mapped[str] = mapped_column(default="")
    kind: Mapped[str] = mapped_column(default="")  # a key of the settings' list (league, tournament …) or a name
    level: Mapped[str] = mapped_column(default="")  # likewise (club, district, state, national, international)
    department_id: Mapped[int | None] = mapped_column(ForeignKey("department.id", ondelete="SET NULL"), default=None)
    group_id: Mapped[int | None] = mapped_column(ForeignKey("sport_group.id", ondelete="SET NULL"), default=None)
    # the website's calendar date of this competition (module "homepage"); one date belongs to one competition
    hp_event_id: Mapped[int | None] = mapped_column(ForeignKey("hp_event.id", ondelete="SET NULL"), unique=True,
                                                    default=None)
    results_public: Mapped[bool] = mapped_column(default=False)  # the website shows the results with the date
    note: Mapped[str] = mapped_column(default="")
    created_by: Mapped[str] = mapped_column(default="")
    created_at: Mapped[str] = mapped_column(default=utcnow)
    updated_at: Mapped[str] = mapped_column(default=utcnow, onupdate=utcnow)


class CompTeam(Base):
    """A team at one event: a group (`group_id`) or put together for the day; its people in `CompTeamMember`."""

    __tablename__ = "comp_team"
    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("comp_event.id", ondelete="CASCADE"))
    name: Mapped[str]
    group_id: Mapped[int | None] = mapped_column(ForeignKey("sport_group.id", ondelete="SET NULL"), default=None)
    created_at: Mapped[str] = mapped_column(default=utcnow)


class CompTeamMember(Base):
    __tablename__ = "comp_team_member"
    team_id: Mapped[int] = mapped_column(ForeignKey("comp_team.id", ondelete="CASCADE"), primary_key=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("member.id", ondelete="CASCADE"), primary_key=True)


class CompEntry(Base):
    """One start of a member (or a team) in a discipline at an event. `member_id` and `team_id` empty with
    `forgotten`: the member was deleted for good; the result stays as "(deleted person)"."""

    __tablename__ = "comp_entry"
    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("comp_event.id", ondelete="CASCADE"))
    member_id: Mapped[int | None] = mapped_column(ForeignKey("member.id", ondelete="SET NULL"), default=None)
    team_id: Mapped[int | None] = mapped_column(ForeignKey("comp_team.id", ondelete="CASCADE"), default=None)
    forgotten: Mapped[bool] = mapped_column(default=False)
    discipline_id: Mapped[int | None] = mapped_column(ForeignKey("comp_discipline.id", ondelete="RESTRICT"),
                                                      default=None)
    category: Mapped[str] = mapped_column(default="")  # free: "women", "open", a weight class …
    age_class: Mapped[str] = mapped_column(default="")
    age_class_by_hand: Mapped[bool] = mapped_column(default=False)  # else worked out from the birth date
    state: Mapped[str] = mapped_column(default="planned")  # planned | registered | started | dns | dsq
    place: Mapped[int | None] = mapped_column(default=None)
    value: Mapped[int | None] = mapped_column(default=None)  # thousandths of the unit (time: milliseconds)
    fee: Mapped[int | None] = mapped_column(default=None)  # entry fee, informational (minor units)
    note: Mapped[str] = mapped_column(default="")
    created_by: Mapped[str] = mapped_column(default="")
    created_at: Mapped[str] = mapped_column(default=utcnow)
    updated_at: Mapped[str] = mapped_column(default=utcnow, onupdate=utcnow)


class CompDownload(Base):
    """A file of competitions asked for (results, ranking or records as Excel or CSV), made by a background job and
    fetched once by who asked; the file is temporary (deleted when fetched, at the latest after an hour)."""

    __tablename__ = "comp_download"
    id: Mapped[int] = mapped_column(primary_key=True)
    actor: Mapped[str]
    lang: Mapped[str] = mapped_column(default="en")
    params: Mapped[str] = mapped_column(default="{}")  # JSON: what, season, department, group, format, encoding …
    file_id: Mapped[int | None] = mapped_column(ForeignKey("stored_file.id", ondelete="SET NULL"), default=None)
    created_at: Mapped[str] = mapped_column(default=utcnow)
