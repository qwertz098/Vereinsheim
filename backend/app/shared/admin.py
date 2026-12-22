"""Commands of the shared folder: how it stands, setting it up, taking over, choosing between two states."""

import contextlib
import time
from pathlib import Path
from typing import Annotated

from pydantic import Field, StringConstraints
from sqlalchemy import event

from .. import backup, crypto
from .. import settings as club_settings
from ..commands import CommandError, Context, NotFound, command
from ..config import settings
from ..i18n import message
from ..models import utcnow
from ..schemas import Empty, In, Name, Out, Password
from . import core, folder
from .folder import State, Worker

TAG = "shared"
FOUND_SECONDS = 5.0


class WorkerOut(Out):
    computer: str
    since: str
    seen: str
    stale: bool  # not heard of for a while: probably switched off
    clock: bool  # its clock is ahead of this one: the times say little


class ChoiceOut(Out):
    id: str
    computer: str
    at: str
    changes: int | None  # how many changes people made there since this computer took data over; None: not known
    changed_at: str  # the newest one


class SharedOut(Out):
    folder: str  # as it is used; "" none is chosen
    folder_problem: str  # why the chosen folder cannot be used, in the reader's language
    found: ChoiceOut | None  # before setting up: the club that lies in it already
    left: bool  # sharing through this folder was ended here: no note about it
    mode: core.Mode
    reason: core.Reason
    busy: str
    problem: str  # in the reader's language
    problem_code: str
    unreachable: bool
    held: core.Reason  # while working: why this computer's changes do not go into the folder although it is there
    computer: str
    other: WorkerOut | None
    number: int
    at: str  # of the state this computer's data comes from
    by: str
    choices: list[ChoiceOut]
    own_choice: bool
    own_changed: str  # when this computer's data was changed last, while there is a choice
    own_changes: int
    waiting: int  # documents that have not arrived in the folder yet
    unsent: list[str]  # documents that cannot be written into it (some of them)
    unsent_count: int
    replaced: int
    readable: bool
    has_key: bool
    min_key: int  # letters of a new key


def _choice(s: State) -> ChoiceOut:
    known = core.kept.base and core.kept.base in s.ancestors
    return ChoiceOut(id=s.id, computer=s.computer, at=s.at, changed_at=s.changed_at,
                     changes=max(s.changes - core.kept.changes, 0) if known else None)


def _worker(w: Worker | None) -> WorkerOut | None:
    return WorkerOut(computer=w.computer, since=w.since, seen=w.seen, stale=core.stale(w),
                     clock=core.clock_differs(w)) if w else None


def _found(root: Path) -> ChoiceOut | None:
    """The club in a folder that is not set up yet. The page asks often: a slow drive is asked every few seconds."""
    view = core.view
    if not view.found_at or time.monotonic() - view.found_at > FOUND_SECONDS:
        view.found, view.found_at = None, time.monotonic()
        with contextlib.suppress(OSError):
            view.found = next(iter(folder.look(root).heads), None)
    return _choice(view.found) if view.found else None


def _state(ctx: Context) -> SharedOut:
    view, kept, picked = core.view, core.kept, settings().shared_dir
    place, trouble, found = kept.folder, "", None
    if view.mode == "off" and picked is not None:
        try:
            root = core.chosen()
            place = str(root)
            found = _found(root)
        except CommandError as exc:
            place, trouble = str(picked), exc.text(ctx.lang)
    problem = view.failed or view.problem
    changes, changed = core.changes_since(ctx.session, kept) if view.own_choice else (0, "")
    return SharedOut(folder=place, folder_problem=trouble, found=found, left=bool(kept.left) and kept.left == place,
                     mode=view.mode, reason=view.reason, busy=view.busy,
                     problem=message(problem[0], ctx.lang, *problem[1]) if problem else "",
                     problem_code=problem[0] if problem else "", held=view.held,
                     unreachable=view.unreachable, computer=core.computer_name(), other=_worker(view.other),
                     number=kept.number, at=kept.at, by=kept.by, choices=[_choice(c) for c in view.choices],
                     own_choice=view.own_choice, own_changed=changed or kept.changed_at, own_changes=changes,
                     waiting=view.waiting, unsent=sorted(view.unsent.values())[:5], unsent_count=len(view.unsent),
                     replaced=view.replaced, readable=kept.readable, min_key=backup.MIN_KEY,
                     has_key=bool(backup.load_config(ctx.session).key_enc))


def _shared(ctx: Context, set_up: bool = True) -> None:
    if not settings().local:
        raise NotFound()
    if set_up != (core.view.mode != "off"):
        raise CommandError("shared_changed", 409)


def _after(ctx: Context, what: str, work) -> SharedOut:  # noqa: ANN001
    """The task begins once this command's own entry in the audit log is written."""
    if core.view.busy:
        raise CommandError("shared_task_running", 409)
    core.view.found_at = 0.0
    event.listen(ctx.session, "after_commit", lambda _s: core.in_background(what, work), once=True)
    out = _state(ctx)
    out.busy, out.problem = what, ""
    return out


@command("shared_state", "Desktop app: the folder shared with other computers, whether this one works or only reads "
         "and why (empty on a server).", input=Empty, output=SharedOut, method="GET", path="/shared", tag=TAG)
def shared_state(ctx: Context, _: Empty) -> SharedOut:
    return _state(ctx)


class StartIn(In):
    computer: Name
    readable: bool = True
    """Receipts, minutes, applications and proofs lie in the folder as normal files anybody who reaches it can open."""
    passphrase: Password | None = None
    """The backup key, when none is set yet: it encrypts the data in the folder and opens it on other computers."""


@command("shared_start", "Desktop app: share this computer's data through the chosen folder. In the background.",
         input=StartIn, output=SharedOut, method="POST", path="/shared/start", tag=TAG)
def shared_start(ctx: Context, p: StartIn) -> SharedOut:
    _shared(ctx, set_up=False)
    core.chosen()
    cfg = backup.load_config(ctx.session)
    if not cfg.key_enc:
        if not p.passphrase or len(p.passphrase) < backup.MIN_KEY:
            raise CommandError("weak_backup_key", 400, backup.MIN_KEY)
        club_settings.store(ctx.session, "backup", cfg.model_copy(
            update={"key_enc": crypto.encrypt(p.passphrase), "key_set_at": utcnow()}))
    return _after(ctx, "start", lambda: core.start(p.computer, p.readable, "de" if ctx.lang == "de" else "en"))


class JoinIn(In):
    computer: Name
    passphrase: Password


@command("shared_join", "Desktop app: take over the club in the chosen folder with its key; what was on this computer "
         "is backed up first. Also after the key was changed on another computer. In the background.", input=JoinIn,
         output=SharedOut, method="POST", path="/shared/join", tag=TAG)
def shared_join(ctx: Context, p: JoinIn) -> SharedOut:
    if not settings().local:
        raise NotFound()
    if core.view.mode == "working":
        raise CommandError("shared_changed", 409)
    return _after(ctx, "join", lambda: core.join(p.computer, p.passphrase))


@command("shared_take", "Desktop app: work on this computer from now on; another one that says to be working only "
         "reads then. In the background.", input=Empty, output=SharedOut, method="POST", path="/shared/take", tag=TAG)
def shared_take(ctx: Context, _: Empty) -> SharedOut:
    _shared(ctx)
    return _after(ctx, "take", core.take)


@command("shared_release", "Desktop app: write the last changes into the folder and only read from now on, so another "
         "computer can work. In the background.", input=Empty, output=SharedOut, method="POST", path="/shared/release",
         tag=TAG)
def shared_release(ctx: Context, _: Empty) -> SharedOut:
    _shared(ctx)
    if core.view.mode != "working":
        raise CommandError("shared_changed", 409)
    return _after(ctx, "release", core.release)


class ChooseIn(In):
    state: Annotated[str, StringConstraints(max_length=40)] = ""
    """The state that counts from now on; empty: this computer's data."""
    shown: list[Annotated[str, StringConstraints(max_length=40)]] | None = Field(default=None, max_length=100)
    """The states the page offered: when another one has arrived since, nothing is decided."""
    passphrase: Password | None = None
    """The backup key of that state, when it is not this computer's."""


@command("shared_choose", "Desktop app: which of two states counts from now on, or this computer's data instead of one "
         "that cannot be read. The other one is backed up on the computer that made it. In the background.",
         input=ChooseIn, output=SharedOut, method="POST", path="/shared/choose", tag=TAG)
def shared_choose(ctx: Context, p: ChooseIn) -> SharedOut:
    _shared(ctx)
    if core.view.reason not in ("conflict", *core.UNREADABLE) and core.view.held not in core.UNREADABLE:
        raise CommandError("shared_changed", 409)
    return _after(ctx, "choose", lambda: core.choose(p.state, p.shown, p.passphrase or ""))


class ChangeIn(In):
    computer: Name
    readable: bool


@command("shared_change", "Desktop app: this computer's name for the others, and whether documents lie readable in the "
         "folder. In the background.", input=ChangeIn, output=SharedOut, method="PUT", path="/shared", tag=TAG)
def shared_change(ctx: Context, p: ChangeIn) -> SharedOut:
    _shared(ctx)
    if core.view.mode != "working":
        raise CommandError("shared_reading", 409)
    return _after(ctx, "documents", lambda: core.change(p.computer, p.readable))


class LeaveIn(In):
    anyway: bool = False
    """Also when the folder cannot be reached: the others miss the last changes and go on seeing this one at work."""


@command("shared_leave", "Desktop app: stop sharing on this computer; it keeps its data, the folder stays as it is.",
         input=LeaveIn, output=SharedOut, method="POST", path="/shared/leave", tag=TAG)
def shared_leave(ctx: Context, p: LeaveIn) -> SharedOut:
    _shared(ctx)
    return _after(ctx, "leave", lambda: core.leave(p.anyway))
