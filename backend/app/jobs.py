"""Work that runs by itself: once at start, then whenever the club's date has changed and once more at 03:00 (one
task in the web process). The nightly backup is asked on every wake whether it is due (`backup.tick` decides: its
hour, and again an hour later after a failure). The task wakes every hour rather than sleeping until a fixed time, so
a server that was suspended or whose clock jumped catches up within the hour. Each job opens its own write session
(`write=True`: BEGIN IMMEDIATE takes the write lock first, so a job and a command never write past each other) and
every failure is logged without ending the loop; the board sees on the start page which part of the daily job failed
(`failures`)."""

import asyncio
import logging
from collections.abc import Callable
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from pydantic import BaseModel
from sqlalchemy.orm import Session

from . import db
from . import settings as club_settings
from .config import settings

log = logging.getLogger("vereinsheim.jobs")
RUN_AT_HOUR = 3  # local time of the club: after midnight, so a period that ended yesterday is seen at once
WAKE_SECONDS = 3600


FAILED_KEY = "daily_failed"


class Failed(BaseModel):
    """Parts of the daily job that failed at the last run -> the club's day it began. A part is a module's key,
    "archive" (the retention marks), or "consents" and "automails" (the automatic e-mails)."""

    since: dict[str, str] = {}


def failures(s: Session) -> dict[str, str]:
    return club_settings.load(s, FAILED_KEY, Failed).since


def step[T](failed: set[str], part: str, what: str, work: Callable[[Session], T]) -> T | None:
    """One step of the daily job in a transaction of its own: a failure is logged, noted, and stops no other step."""
    try:
        with db.session(write=True) as s:
            return work(s)
    except Exception:
        log.exception("daily job: %s failed (%s)", what, part)
        failed.add(part)
        return None


def run_daily() -> None:
    from . import archive, feeruns
    from .payments import core as payments

    failed: set[str] = set()
    for run_id in step(failed, "fees", "automatic draft fee runs", feeruns.auto_draft) or []:
        log.info("made the draft fee run %s automatically", run_id)
    # SEPA debits whose collection lies far enough back count as collected (unless returned)
    if booked := step(failed, "fees", "taking SEPA debits as collected", payments.book_assumed):
        log.info("%d SEPA debits taken as collected", booked)
    if due := archive.run_daily(failed):
        log.info("%d archived members are past their retention period", due)
    try:
        _note(failed)
    except Exception:
        log.exception("daily job: noting its failures failed")


def _note(failed: set[str]) -> None:
    with db.session() as s:
        before = failures(s)
    if failed != set(before):
        day = _now().date().isoformat()
        with db.session(write=True) as s:
            club_settings.store(s, FAILED_KEY, Failed(since={x: before.get(x, day) for x in sorted(failed)}))


def backup_tick() -> None:
    """The nightly backup decides itself whether it is due (its hour, retried after a failure); see backup.py.
    Not in the public demo: its club is invented and replaced every night."""
    from . import backup

    if settings().demo:
        backup._clean_scratch()  # leftovers of runs, if any; the demo refuses backups and its reset clears the rest
        return

    backup.tick()


def due(last: datetime | None, now: datetime) -> bool:
    """Run now? At the first look, when the club's date changed since the last run, and once in the hour RUN_AT_HOUR."""
    if last is None or now.date() != last.date():
        return True
    return now.hour == RUN_AT_HOUR and last.hour != RUN_AT_HOUR


def seconds_until_next_wake(now: datetime) -> float:
    """Until the next full hour (at least a minute)."""
    target = now.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    return max(60.0, min(WAKE_SECONDS, (target - now).total_seconds()))


def _now() -> datetime:
    return datetime.now(ZoneInfo(settings().timezone))


async def loop() -> None:
    from .shared import core as shared

    last: datetime | None = None
    try:
        while True:
            try:
                now = _now()
                if due(last, now) and shared.may_write():  # else the computer that works does it
                    last = now
                    await asyncio.to_thread(run_daily)
                try:
                    await asyncio.to_thread(backup_tick)
                except Exception:
                    log.exception("nightly backup check failed")
                await asyncio.sleep(seconds_until_next_wake(_now()))
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("daily jobs failed")
                await asyncio.sleep(60)
    finally:
        log.info("the task for daily jobs has ended")

