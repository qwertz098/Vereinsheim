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
ANCESTORS = 500  # how far back a state names the ones it comes from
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

    @property
    def stem(self) -> str:
        return f"state-{self.number:06d}-{self.id}"


@dataclass
class Seen:
    states: dict[str, State] = field(default_factory=dict)  # whole ones
    arriving: bool = False  # the newest one is not here completely yet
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

def patiently[T](work: Callable[[], T], attempts: int = 5) -> T:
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
        if data is None or data["format"] != FORMAT:
            return None
        s = State(id=str(data["id"]), number=int(data["number"]), ancestors=tuple(map(str, data["ancestors"])),
                  discarded=tuple(map(str, data["discarded"])), at=str(data["at"]), computer=str(data["computer"]),
                  computer_id=str(data["computer_id"]), sha256=str(data["sha256"]), size=int(data["size"]),
                  schema_version=int(data["schema_version"]))
    except (KeyError, TypeError, ValueError):
        return None
    return s if s.stem == path.stem else None


def look(root: Path) -> Seen:
    """What states lie in the folder. Raises OSError when it cannot be reached."""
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
    unfinished = 0
    for stem in parts:
        state = _state(folder / f"{stem}.json")
        try:
            whole = state is not None and (folder / f"{stem}.vhbak").stat().st_size == state.size
        except OSError:
            whole = False
        if state is not None and whole:
            seen.states[state.id] = state
        else:
            unfinished = max(unfinished, int(stem.split("-")[1]))
    # an unfinished one below the newest is a deletion that has not arrived completely
    seen.arriving = unfinished > 0 and unfinished >= max((s.number for s in seen.states.values()), default=0)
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
    put(root, folder / f"{state.stem}.json", json.dumps({"format": FORMAT, **asdict(state)}, indent=1).encode())


def archive_of(root: Path, state: State) -> Path:
    return root / STATES / f"{state.stem}.vhbak"


def prune(root: Path, seen: Seen) -> None:
    """Remove old states, never the newest ones nothing comes from."""
    heads = {h.id for h in seen.heads}
    ordered = sorted(seen.states.values(), key=lambda s: s.number, reverse=True)
    old = (datetime.now(UTC) - timedelta(days=KEEP_DAYS)).isoformat()
    for n, s in enumerate(ordered):
        if s.id not in heads and (n >= KEEP_STATES or s.at < old):
            for ending in ("json", "vhbak"):
                with contextlib.suppress(OSError):
                    (root / STATES / f"{s.stem}.{ending}").unlink(missing_ok=True)
    for p in (root / STATES).glob(".*.partial"):  # left by a computer that was switched off
        with contextlib.suppress(OSError):
            if time.time() - p.stat().st_mtime > 86400:
                p.unlink(missing_ok=True)


# --- who is working ---------------------------------------------------------------------------------------------------

def workers(root: Path) -> list[Worker]:
    """The computers that say they are working, the one that began last first."""
    found = []
    folder = root / STATES
    if folder.is_dir():
        for p in folder.iterdir():
            m = _WORKER.match(p.name)
            data = _json(p) if m else None
            if m and data:
                found.append(Worker(str(data.get("computer", "")), m[1], str(data.get("since", "")),
                                    str(data.get("seen", ""))))
    return sorted(found, key=lambda w: w.since, reverse=True)


def _worker(root: Path, computer_id: str) -> Path:
    return root / STATES / f"working-{computer_id}.json"


def say_working(root: Path, computer: str, computer_id: str, since: str) -> None:
    put(root, _worker(root, computer_id), json.dumps({"computer": computer, "since": since, "seen": now()}).encode())


def stop_working(root: Path, computer_id: str) -> None:
    patiently(lambda: _worker(root, computer_id).unlink(missing_ok=True))
