"""The shared folder itself (see the package): states, their order, and who is working. No database, no settings."""

import contextlib
import json
import os
import re
import time
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

STATES = "Vereinsheim-Stand"  # the folder with the states; what marks a shared folder
CLUB = "Vereinsheim"  # made inside a chosen folder that holds other things too
FORMAT = 1
KEEP_STATES = 10  # the newest ones
KEEP_DAYS = 30  # older ones go in any case, so deleted people are gone from the folder by then
KEEP_REST = 7  # days for halves of states: what a deletion or a broken transfer left
ANCESTORS = 500  # how far back a state names the ones it comes from
UNKNOWN = 10**6  # schema version of a state this version cannot even describe
_STATE = re.compile(r"^state-(\d{6,})-([0-9a-f]{12})\.(vhbak|json)$")
_WORKER = re.compile(r"^working-([0-9a-f]{12})\.json$")


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def new_id() -> str:
    return uuid.uuid4().hex[:12]


@dataclass(frozen=True)
class State:
    id: str
    number: int
    ancestors: tuple[str, ...]  # nearest first
    discarded: tuple[str, ...]  # those of them that were not chosen when there were two: their data is not in here
    at: str
    computer: str
    computer_id: str
    sha256: str
    size: int
    schema_version: int
    changes: int = 0  # how many changes people had made in this data since it was shared
    changed_at: str = ""  # the newest of them

    @property
    def inside(self) -> dict[str, Any]:
        """What the encrypted part repeats: the description beside it could be anybody's (`core.adopt`)."""
        return {k: list(v) if isinstance(v, tuple) else v for k, v in asdict(self).items()
                if k not in ("sha256", "size")}

    @property
    def stem(self) -> str:
        return f"state-{self.number:06d}-{self.id}"


@dataclass
class Seen:
    states: dict[str, State] = field(default_factory=dict)  # whole ones
    arriving: bool = False  # the newest one is not here completely yet
    halves: tuple[str, ...] = ()  # names (without ending) of all that are not whole
    top: int = 0  # the highest number of all, also of those

    @property
    def heads(self) -> list[State]:
        """The states no other one comes from, newest first: one, unless two computers worked at the same time."""
        older = {a for s in self.states.values() for a in s.ancestors}
        return sorted((s for s in self.states.values() if s.id not in older), key=lambda s: (s.number, s.at),
                      reverse=True)


@dataclass(frozen=True)
class Worker:
    computer: str
    computer_id: str
    since: str
    seen: str


def root_of(picked: Path) -> Path:
    """The folder that is used when somebody picks `picked`: the club's folder in it, itself when it is empty, else a
    new folder in it, so documents do not end up between somebody's other files."""
    if (picked / STATES).is_dir():
        return picked
    if (picked / CLUB / STATES).is_dir():
        return picked / CLUB
    with contextlib.suppress(OSError):
        if not any(not p.name.startswith(".") and p.name.lower() != "desktop.ini" for p in picked.iterdir()):
            return picked
    return picked / CLUB


# --- reading and writing ----------------------------------------------------------------------------------------------

def patiently[T](work: Callable[[], T], attempts: int = 8) -> T:
    """On Windows the cloud's program or a virus scanner holds a new file for a moment."""
    for n in range(1, attempts):
        try:
            return work()
        except PermissionError:
            time.sleep(0.2 * n)
    return work()


def put(root: Path, path: Path, content: bytes) -> None:
    """The whole file or nothing under its name. Never makes `root`: a drive that is not there would get a folder of its
    name on this computer."""
    if not root.is_dir():
        raise FileNotFoundError(str(root))
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{uuid.uuid4().hex[:8]}.partial")
    try:
        with tmp.open("wb") as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        patiently(lambda: tmp.replace(path))
    finally:
        with contextlib.suppress(OSError):
            tmp.unlink(missing_ok=True)


def _json(path: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):  # not there yet, or half of it
        return None
    return data if isinstance(data, dict) else None


def _state(path: Path) -> State | None:
    data = _json(path)
    try:
        if data is None or not isinstance(data["format"], int):
            return None
        if data["format"] > FORMAT:  # of a newer version: what can be read of it, never its data
            m = _STATE.match(path.name)
            before = data["ancestors"] if isinstance(data.get("ancestors"), list) else []
            return State(id=m[2], number=int(m[1]), ancestors=tuple(map(str, before)), discarded=(),
                         at=str(data.get("at", "")), computer=str(data.get("computer", "")),
                         computer_id=str(data.get("computer_id", "")), sha256="", size=-1,
                         schema_version=UNKNOWN) if m else None
        s = State(id=str(data["id"]), number=int(data["number"]), ancestors=tuple(map(str, data["ancestors"])),
                  discarded=tuple(map(str, data["discarded"])), at=str(data["at"]), computer=str(data["computer"]),
                  computer_id=str(data["computer_id"]), sha256=str(data["sha256"]), size=int(data["size"]),
                  schema_version=int(data["schema_version"]), changes=int(data.get("changes", 0)),
                  changed_at=str(data.get("changed_at", "")))
    except (KeyError, TypeError, ValueError):
        return None
    return s if s.stem == path.stem else None


def look(root: Path, given_up: frozenset[str] = frozenset()) -> Seen:
    """What states lie in the folder. `given_up`: halves nobody waits for any more. Raises OSError when the folder
    cannot be reached."""
    if not root.is_dir():
        raise FileNotFoundError(str(root))
    seen = Seen()
    folder = root / STATES
    if not folder.is_dir():
        return seen
    parts: dict[str, set[str]] = {}
    for p in folder.iterdir():
        if m := _STATE.match(p.name):
            parts.setdefault(p.stem, set()).add(m[3])
            seen.top = max(seen.top, int(m[1]))
    halves = []
    for stem in sorted(parts):
        state = _state(folder / f"{stem}.json")
        try:
            size = (folder / f"{stem}.vhbak").stat().st_size
            whole = state is not None and state.size in (size, -1)
        except OSError:
            whole = False
        if state is not None and whole:
            seen.states[state.id] = state
        else:
            halves.append(stem)
    # one below the newest is a deletion that has not arrived completely
    newest = max((s.number for s in seen.states.values()), default=0)
    seen.halves = tuple(halves)
    seen.arriving = any(int(h.split("-")[1]) >= newest for h in halves if h not in given_up)
    return seen


def write_state(root: Path, state: State, archive: Path) -> None:
    """The state first, then the file that describes it: without that it does not count."""
    folder = root / STATES
    folder.mkdir(parents=True, exist_ok=True)
    tmp = folder / f".{state.stem}.partial"
    try:
        with archive.open("rb") as src, tmp.open("wb") as dst:
            while block := src.read(1024 * 1024):
                dst.write(block)
            dst.flush()
            os.fsync(dst.fileno())
        patiently(lambda: tmp.replace(folder / f"{state.stem}.vhbak"))
    finally:
        with contextlib.suppress(OSError):
            tmp.unlink(missing_ok=True)
    try:
        put(root, folder / f"{state.stem}.json", json.dumps({"format": FORMAT, **asdict(state)}, indent=1).encode())
    except BaseException:  # alone it would look like a state that is still coming
        drop_state(root, state.stem)
        raise


def drop_state(root: Path, stem: str) -> None:
    for ending in ("json", "vhbak"):
        with contextlib.suppress(OSError):
            (root / STATES / f"{stem}.{ending}").unlink(missing_ok=True)


def archive_of(root: Path, state: State) -> Path:
    return root / STATES / f"{state.stem}.vhbak"


def prune(root: Path, seen: Seen) -> None:
    """Remove old states, never the newest ones nothing comes from."""
    heads = {h.id for h in seen.heads}
    ordered = sorted(seen.states.values(), key=lambda s: s.number, reverse=True)
    old = (datetime.now(UTC) - timedelta(days=KEEP_DAYS)).isoformat()
    for n, s in enumerate(ordered):
        if s.id not in heads and (n >= KEEP_STATES or s.at < old):
            drop_state(root, s.stem)
    for stem in seen.halves:
        for ending in ("json", "vhbak"):
            _drop_old(root / STATES / f"{stem}.{ending}", KEEP_REST)
    for p in (root / STATES).glob(".*.partial"):  # left by a computer that was switched off
        _drop_old(p, 1)


def _drop_old(path: Path, days: int) -> None:
    with contextlib.suppress(OSError):
        if time.time() - path.stat().st_mtime > days * 86400:
            path.unlink(missing_ok=True)


# --- who is working ---------------------------------------------------------------------------------------------------

def workers(root: Path) -> list[Worker]:
    """The computers that say they are working, the one that began last first."""
    found = []
    folder = root / STATES
    if folder.is_dir():
        for p in folder.iterdir():
            m = _WORKER.match(p.name)
            data = _json(p) if m else None
            if m and data and _is_time(data.get("since")):  # else damaged: nobody could ever take over from it
                found.append(Worker(str(data.get("computer", "")), m[1], data["since"], str(data.get("seen", ""))))
    return sorted(found, key=lambda w: (w.since, w.computer_id), reverse=True)


def unclear(root: Path) -> list[str]:
    """Notes that cannot be read: half of one that is just arriving, or a damaged one."""
    known = {w.computer_id for w in workers(root)}
    there = [m[1] for p in (root / STATES).glob("working-*.json") if (m := _WORKER.match(p.name))]
    return [n for n in there if n not in known]


def _is_time(text: object) -> bool:
    try:
        return isinstance(text, str) and datetime.fromisoformat(text).tzinfo is not None
    except ValueError:
        return False


def _worker(root: Path, computer_id: str) -> Path:
    return root / STATES / f"working-{computer_id}.json"


def say_working(root: Path, computer: str, computer_id: str, since: str) -> None:
    put(root, _worker(root, computer_id), json.dumps({"computer": computer, "since": since, "seen": now()}).encode())


def stop_working(root: Path, computer_id: str) -> None:
    patiently(lambda: _worker(root, computer_id).unlink(missing_ok=True))
