"""The steps of each guided procedure and how far they are. A step counts as done when somebody ticked it, or when the
data shows it by itself ("the group has its new coach"); it says so in words (`detail`). Nothing is stored for the
latter: what is undone elsewhere is open again here. Steps of modules that are switched off are left out."""

import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .. import backup, coachlinks, modules
from .. import settings as club_settings
from ..commands import Context
from ..config import settings
from ..dates import shown, today
from ..i18n import message
from ..links import usable
from ..models import AdminUser, Department, FeeRate, Member, MemberGroup, PersonalLink, SportGroup
from ..roles import allows, parse
from .models import GuidePerson, GuideRun

LEAD_ROLES = ("coach", "helper")


@dataclass
class Fact:
    """What the data says about a step: done by itself or not, and in words."""

    done: bool = False
    detail: str = ""
    waiting: bool = False  # cannot be done yet (the coach's link before the first day)


@dataclass
class Case:
    """A run with the people it is about, for the checks below."""

    ctx: Context
    run: GuideRun
    leaving: list[Member]
    joining: list[Member]

    @property
    def s(self) -> Session:
        return self.ctx.session

    def say(self, code: str, *args: object) -> str:
        return message(f"guide_{code}", self.ctx.lang, *args)

    def day(self, day: str | None) -> str:
        return shown(day, self.ctx.lang)

    @property
    def groups(self) -> dict[int, dict[str, Any]]:
        """What the run did with which group (schema.py)."""
        return {int(k): v for k, v in json.loads(self.run.groups).items()}


Check = Callable[[Case], Fact]


@dataclass
class Step:
    key: str
    check: Check | None = None  # None: only a person can say that it is done
    modules: tuple[str, ...] = ()  # left out unless one of them is switched on
    right: str = "any"  # what doing it needs; others see the step and whom to ask


def name_of(m: Member) -> str:
    return f"{m.first_name} {m.last_name}"


# --- first set-up ----------------------------------------------------------------------------------------------------

def _file(c: Case) -> Fact:
    from ..setup import Memory

    applied = club_settings.load(c.s, "setup", Memory).applied_at
    return Fact(True, c.say("is_file", c.day(applied))) if applied else Fact()


def _look(c: Case) -> Fact:
    name = club_settings.load(c.s, "look", club_settings.ClubLook).name
    own = name != club_settings.ClubLook().name
    return Fact(own, c.say("is_look", name) if own else "")


def _letterhead(c: Case) -> Fact:
    from ..letterhead import head, settings_of

    return Fact(True, c.say("is_letterhead")) if head(c.s, settings_of(c.s)).sender else Fact()


def _modules(c: Case) -> Fact:
    on = modules.enabled(c.s)
    offered = [k for k in on if not (settings().local and k in modules.SERVER_ONLY)]
    return Fact(False, c.say("is_modules", sum(on[k] for k in offered), len(offered)))


def _count(s: Session, model: type) -> int:
    return s.scalar(select(func.count()).select_from(model)) or 0


def _structure(c: Case) -> Fact:
    departments, groups = _count(c.s, Department), _count(c.s, SportGroup)
    return Fact(bool(departments or groups), c.say("is_structure", departments, groups))


def _members(c: Case) -> Fact:
    n = c.s.scalar(select(func.count()).select_from(Member).where(Member.archived_on.is_(None))) or 0
    return Fact(n > 0, c.say("is_members", n))


def _fees(c: Case) -> Fact:
    from ..feeruns import fee_settings, uses_sepa

    rates = _count(c.s, FeeRate)
    cfg = fee_settings(c.s)
    ready = bool(cfg.creditor_name and cfg.creditor_iban and cfg.creditor_id)
    text = c.say("is_rates", rates)
    if uses_sepa(c.s, cfg) and not ready:
        return Fact(False, f"{text}. {c.say('is_no_creditor')}")
    return Fact(rates > 0, text)


def _messages(c: Case) -> Fact:
    from ..messages import email_ready, load_settings

    return Fact(True, c.say("is_mail")) if email_ready(load_settings(c.s)) else Fact()


def _legal(c: Case) -> Fact:
    from ..terms import published

    docs = ("privacy",) if settings().local else ("privacy", "imprint")  # the desktop app has no public pages
    missing = [c.say(f"doc_{doc}") for doc in docs if published(c.s, doc).mode == "none"]
    say = "is_missing_docs_local" if settings().local else "is_missing_docs"
    return Fact(False, c.say(say, ", ".join(missing))) if missing else Fact(True)


def _accounts_text(c: Case) -> tuple[int, str]:
    users = list(c.s.scalars(select(AdminUser).where(AdminUser.disabled.is_(False)).order_by(AdminUser.id)))
    board, backups = ([u.name or u.login for u in users if role in parse(u.roles)] for role in ("board", "backup"))
    nobody = c.say("is_nobody")
    return len(board), c.say("is_accounts", ", ".join(board) or nobody, ", ".join(backups) or nobody)


def _accounts(c: Case) -> Fact:
    board, text = _accounts_text(c)
    return Fact(board > 1, text)


def _backup(c: Case) -> Fact:
    last, _ = backup.health()
    return Fact(True, c.say("is_backup", c.day(last))) if last else Fact(False, c.say("is_no_backup"))


# --- coaches ---------------------------------------------------------------------------------------------------------

def lead_rows(s: Session, member_id: int, day: str) -> list[tuple[MemberGroup, str]]:
    """The groups a member leads today or later, with their names."""
    return [(row, name) for row, name in s.execute(select(MemberGroup, SportGroup.name).join(SportGroup).where(
        MemberGroup.member_id == member_id, MemberGroup.role.in_(LEAD_ROLES),
        or_(MemberGroup.until.is_(None), MemberGroup.until >= day))
        .order_by(SportGroup.sort, SportGroup.name.collate("vh_fold"), MemberGroup.since)).all()]


def _leads_text(c: Case, m: Member, none: str = "is_leads_none") -> str:
    day = today().isoformat()
    names = []
    for row, name in lead_rows(c.s, m.id, day):
        if row.role == "helper":
            name = c.say("is_helper", name)
        if row.since > day:
            names.append(c.say("is_from", name, c.day(row.since)))
        else:
            names.append(c.say("is_until", name, c.day(row.until)) if row.until else name)
    return c.say("is_leads", ", ".join(names)) if names else c.say(none)


def _person(c: Case) -> Fact:
    if not c.joining:
        return Fact()
    ok = all(m.email or m.phone for m in c.joining)
    return Fact(ok, c.say("is_reachable" if ok else "is_unreachable"))


def _proof(c: Case) -> Fact:
    """Whether a valid proof is on file, no more: the same the membership role learns when it saves a coach's groups.
    Asked for the groups the person leads now or soon, in a handover also for those they are to take over."""
    from ..qualifications import core, rules

    if not c.joining:
        return Fact()
    m, day = c.joining[0], today()
    cfg = core.load_settings(c.s)
    minors = core.minors_groups(c.s, day)
    rows = [row for row, _ in lead_rows(c.s, m.id, day.isoformat())]
    rows += [row for who in c.leaving for row, _ in lead_rows(c.s, who.id, day.isoformat())
             if not c.groups.get(row.group_id, {}).get("first")]  # those taken over already are among the person's own
    leads = [rules.Lead(gid, role, gid in minors) for gid, role in sorted({(row.group_id, row.role) for row in rows})]
    person = core.overrides(c.s, [m.id]).get(m.id)
    needed = core.needed_of(cfg, leads, person)
    # nothing asks for one yet: a proof already there still counts, by what the club asks of its coaches (or helpers)
    level = next((x for x in (needed, cfg.coach_needs, cfg.helper_needs) if x != "none"), None)
    certs = core.certificates_of(c.s, [m.id]).get(m.id, [])
    if level and core.proof(cfg, certs, level, day).state in ("valid", "due"):
        return Fact(True, c.say("is_proof"))
    # the caller who may not enter it learns who does
    enters = c.ctx.rights is None or allows(c.ctx.rights, "qualifications.certificates")
    ask = "" if enters else f" {c.say('is_proof_ask')}"
    if needed != "none":
        return Fact(False, c.say("is_no_proof") + ask)
    if not level or leads or (person is not None and person.requirement != "auto"):
        return Fact(True, c.say("is_proof_off"))
    return Fact(False, c.say("is_proof_later") + ask)


def _assign(c: Case) -> Fact:
    if not c.joining:
        return Fact()
    # groups led before do not count: a helper who becomes a coach has this step still to do
    rows = lead_rows(c.s, c.joining[0].id, today().isoformat())
    new = any(row.group_id in c.groups or row.since >= c.run.created_at[:10] for row, _ in rows)
    return Fact(new, _leads_text(c, c.joining[0]))


def elsewhere(s: Session, run: GuideRun, member_id: int) -> set[int]:
    """The groups a person hands over in other runs: under way, or finished with the last day still ahead."""
    others = s.execute(select(GuideRun.groups, GuideRun.finished_on).join(GuidePerson).where(
        GuidePerson.member_id == member_id, GuidePerson.side == "leaving", GuideRun.id != run.id,
        GuideRun.kind == "coach_change"))
    ends = {(row.group_id, row.until) for row, _ in lead_rows(s, member_id, today().isoformat())}
    return {int(g) for groups, finished in others for g, x in json.loads(groups).items()
            if not finished or (int(g), x["last"]) in ends}


def _before_handover(c: Case) -> bool:
    """A change of coach with everything still in the old hands: what follows the handover has to wait."""
    day = today().isoformat()
    return c.run.kind == "coach_change" and not c.groups and any(
        row.until is None for m in c.leaving for row, _ in lead_rows(c.s, m.id, day))


def _handover(c: Case) -> Fact:
    """Every group of this run has left the one and reached the other; or nothing is led any more without it."""
    day = today().isoformat()
    text = [f"{name_of(m)}: {_leads_text(c, m, 'is_leads_no_more')}" for m in c.leaving]
    text += [f"{name_of(m)}: {_leads_text(c, m)}" for m in c.joining]
    still = {row.group_id for m in c.leaving for row, _ in lead_rows(c.s, m.id, day) if row.until is None}
    reached = {row.group_id for m in c.joining for row, _ in lead_rows(c.s, m.id, day)}
    left = still - {g for g, x in c.groups.items() if x["afterwards"] == "helper"}
    if c.groups:
        done = not left & set(c.groups) and (not c.joining or set(c.groups) <= reached)
    else:
        done = not still and (not c.joining or bool(reached))
        if any(elsewhere(c.s, c.run, m.id) for m in c.leaving):
            done = False
            text.append(c.say("is_elsewhere"))
    return Fact(done, "\n".join(text))


def _pay(c: Case) -> Fact:
    from ..coachpay.core import rate_book, resolve_rate

    if not c.joining:
        return Fact()
    m, day = c.joining[0], today().isoformat()
    if not (m.iban_enc or m.account_enc):
        return Fact(False, c.say("is_no_account"))
    book = rate_book(c.s)
    for row, _name in lead_rows(c.s, m.id, day):
        group = c.s.get_one(SportGroup, row.group_id)
        if resolve_rate(book, row.role, max(day, row.since), m.id, row.group_id, group.department_id):
            return Fact(True, c.say("is_account"))
    return Fact(False, c.say("is_no_rate"))


def _open_link(s: Session, member_id: int) -> PersonalLink | None:
    return next((link for link in s.scalars(select(PersonalLink).where(
        PersonalLink.kind == coachlinks.KIND, PersonalLink.member_id == member_id)) if usable(link, coachlinks.KIND)),
        None)


def _link(c: Case) -> Fact:
    if not c.joining:
        return Fact()
    m, day = c.joining[0], today().isoformat()
    if _open_link(c.s, m.id):
        return Fact(True, c.say("is_link"))
    begins = min((row.since for row, _ in lead_rows(c.s, m.id, day)), default=None)
    if begins is not None and begins > day:
        return Fact(False, c.say("is_link_later", c.day(begins)), waiting=True)
    return Fact(False, c.say("is_no_link"))


def _old_link(c: Case) -> Fact:
    from ..homepage.models import HpCoach

    m, day = c.leaving[0], today().isoformat()
    if _before_handover(c):
        return Fact(False, c.say("is_after_handover"), waiting=True)
    on = modules.enabled(c.s)
    if on.get("homepage") and (site := c.s.get(HpCoach, m.id)) is not None:
        ids = json.loads(site.department_ids)
        if not (c.ctx.rights is None or allows(c.ctx.rights, "homepage")):
            return Fact(False, c.say("is_writes_some"))
        names = list(c.s.scalars(select(Department.name).where(Department.id.in_(ids)).order_by(Department.sort)))
        return Fact(False, c.say("is_writes", ", ".join(names if not site.club_wide else
                                                        [*names, c.say("is_club")])))
    link = _open_link(c.s, m.id)
    if link is None:
        return Fact(True, c.say("is_link_gone"))
    rows = [row for row, _ in lead_rows(c.s, m.id, day)]
    if any(row.until is None for row in rows):
        return Fact(True, c.say("is_link_kept"))
    if rows:
        return Fact(False, c.say("is_link_ending", c.day(max(row.until or "" for row in rows))))
    # no group is led, no website part: what a former coach may still look up or confirm is no reason to wait
    opens = coachlinks.opened(c.s, link, m, on)
    still = [c.say(f"opens_{part}") for part in ("payments", "qualifications", "workhours") if getattr(opens, part)]
    return Fact(True, c.say("is_link_still", ", ".join(still)) if still else c.say("is_link_empty"))


# --- what people hold ------------------------------------------------------------------------------------------------

def _holds(c: Case, people: list[Member]) -> list[str]:
    from ..facilities.models import FacItem, FacKey, FacKeyIssue, FacLending

    ids = [m.id for m in people]
    names = {m.id: name_of(m) for m in people}
    keys = select(FacKeyIssue.member_id, FacKey.number).join(FacKey, FacKey.id == FacKeyIssue.key_id).where(
        FacKeyIssue.member_id.in_(ids), FacKeyIssue.returned_on.is_(None), FacKeyIssue.lost_on.is_(None))
    items = select(FacLending.member_id, FacItem.name).join(FacItem, FacItem.id == FacLending.item_id).where(
        FacLending.member_id.in_(ids), FacLending.returned_on.is_(None))
    out = [*c.s.execute(keys.order_by(FacKeyIssue.id)).all(), *c.s.execute(items.order_by(FacLending.id)).all()]
    return [f"{thing} ({names[mid]})" if len(people) > 1 and mid else thing for mid, thing in out]


def _returned(c: Case) -> Fact:
    if not c.leaving:
        return Fact()
    held = _holds(c, c.leaving)
    return Fact(False, c.say("is_out", ", ".join(held))) if held else Fact(True, c.say("is_nothing_out"))


def _handed_out(c: Case) -> Fact:
    held = _holds(c, c.joining) if c.joining else []
    return Fact(True, c.say("is_has", ", ".join(held))) if held else Fact()


# --- contact persons -------------------------------------------------------------------------------------------------

def contact_places(c: Case) -> list[str]:
    """Where a leaving person is still contact person or deputy. A coach who goes on leading some groups is right to
    be named there, for their departments and the club; only the groups they gave up count."""
    from ..structure import ClubContacts

    ids = {m.id for m in c.leaving}
    kept: set[int] = set()
    if c.run.kind == "coach_change":
        kept = {row.group_id for m in c.leaving for row, _ in lead_rows(c.s, m.id, today().isoformat())
                if row.until is None}
    out = []
    if not kept:
        club = club_settings.load(c.s, "contacts", ClubContacts)
        if ids & {club.contact_member_id, club.deputy_member_id}:
            out.append(c.say("is_club"))
        out += c.s.scalars(select(Department.name).where(or_(
            Department.contact_member_id.in_(ids), Department.deputy_member_id.in_(ids))).order_by(Department.sort))
    out += c.s.scalars(select(SportGroup.name).where(SportGroup.id.not_in(kept), or_(
        SportGroup.contact_member_id.in_(ids), SportGroup.deputy_member_id.in_(ids))).order_by(SportGroup.sort))
    return out


def _contacts(c: Case) -> Fact:
    if not c.leaving:
        return Fact()
    if _before_handover(c):
        return Fact(False, c.say("is_after_handover"), waiting=True)
    places = contact_places(c)
    return Fact(False, c.say("is_contact", ", ".join(places))) if places else Fact(True, c.say("is_no_contact"))


# --- the board -------------------------------------------------------------------------------------------------------

def _offices(c: Case) -> Fact:
    """Offices of bodies of the kind "board": the end of the leaving ones' terms is entered (also when
    it is today, the day of the election), everybody joining has a term, begun or about to."""
    from ..assembly.models import AsmBody, AsmOffice, AsmTerm

    if not modules.enabled(c.s).get("assembly") or not (c.leaving or c.joining):
        return Fact()
    ids = [m.id for m in [*c.leaving, *c.joining]]
    day = today().isoformat()
    terms = c.s.execute(select(AsmTerm.member_id, AsmTerm.ended_on).join(AsmOffice, AsmOffice.id == AsmTerm.office_id)
                        .join(AsmBody, AsmBody.id == AsmOffice.body_id)
                        .where(AsmBody.kind == "board", AsmTerm.member_id.in_(ids),
                               or_(AsmTerm.ended_on.is_(None), AsmTerm.ended_on >= day))).all()
    unending = {mid for mid, ended_on in terms if ended_on is None}
    still = [name_of(m) for m in c.leaving if m.id in unending]
    without = [name_of(m) for m in c.joining if m.id not in {mid for mid, _ in terms}]
    if not still and not without:
        return Fact(True, c.say("is_offices_done"))
    nobody = c.say("is_nobody")
    return Fact(False, c.say("is_offices", ", ".join(still) or nobody, ", ".join(without) or nobody))


def _board_accounts(c: Case) -> Fact:
    """Never done by itself: accounts are not tied to members, so only a person knows whose is whose."""
    return Fact(False, _accounts_text(c)[1])


COACH_LINK = ("attendance", "competitions", "training", "facilities", "badges")

STEPS: dict[str, list[Step]] = {
    "setup": [
        Step("file", _file, right="club"),
        Step("look", _look, right="club"),
        Step("modules", _modules, right="club"),
        Step("letterhead", _letterhead, right="club"),
        Step("structure", _structure, right="members"),
        Step("members", _members, right="members"),
        Step("fees", _fees, ("fees",), "fees"),
        Step("messages", _messages, ("messages",), "club"),
        Step("legal", _legal, right="club"),
        Step("accounts", _accounts, right="club"),
        Step("backup", _backup, right="backup"),
    ],
    "coach_new": [
        Step("person", _person, right="members"),
        Step("proof", _proof, ("qualifications",), "qualifications"),
        Step("groups", _assign, right="members"),
        Step("pay", _pay, ("coachpay",), "coachpay"),
        Step("keys", _handed_out, ("facilities",), "facilities"),
        Step("link", _link, COACH_LINK, "attendance"),
        Step("briefing"),
    ],
    "coach_change": [
        Step("proof", _proof, ("qualifications",), "qualifications"),
        Step("handover", _handover, right="members"),
        Step("contacts", _contacts, right="members"),
        Step("pay", _pay, ("coachpay",), "coachpay"),
        Step("settle", None, ("coachpay",), "coachpay"),
        Step("return", _returned, ("facilities",), "facilities"),
        Step("link", _link, COACH_LINK, "attendance"),
        Step("old_link", _old_link, (*COACH_LINK, "homepage", "coachpay", "workhours",
                                                       "qualifications"), "attendance"),
        Step("inform"),
        Step("briefing"),
    ],
    "board_change": [
        Step("offices", _offices),
        Step("register"),
        Step("accounts", _board_accounts, right="club"),
        Step("backup_access", right="backup"),
        Step("bank"),
        Step("cash", None, ("pettycash",), "pettycash.all"),
        Step("contacts", _contacts, right="members"),
        Step("papers", right="club"),
        Step("mail", None, ("mail",), "club"),
        Step("return", _returned, ("facilities",), "facilities"),
        Step("others"),
    ],
}
# steps that are about somebody taking over: left out while nobody does (a group handed over to nobody yet)
NEEDS_JOINING = {"proof", "pay", "link"}
# what the desktop app does not have: other accounts, and links for people who are elsewhere; mail is a module
NEEDS_SERVER = {"accounts", "link", "old_link"}


def of(case: Case) -> list[Step]:
    on = modules.enabled(case.s)
    return [x for x in STEPS[case.run.kind] if (not x.modules or any(on.get(m) for m in x.modules))
            and not (x.key in NEEDS_JOINING and not case.joining)
            and not (x.key in NEEDS_SERVER and settings().local)]


def may(ctx: Context, step: Step) -> bool:
    return ctx.rights is None or allows(ctx.rights, step.right)


def case_of(ctx: Context, run: GuideRun) -> Case:
    people = ctx.session.execute(select(Member, GuidePerson.side).join(GuidePerson, GuidePerson.member_id == Member.id)
                                 .where(GuidePerson.run_id == run.id)
                                 .order_by(Member.last_name.collate("vh_fold"), Member.first_name.collate("vh_fold"))
                                 ).all()
    return Case(ctx, run, [m for m, side in people if side == "leaving"],
                [m for m, side in people if side == "joining"])
