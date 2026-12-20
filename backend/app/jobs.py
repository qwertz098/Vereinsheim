"""Work that runs by itself: once at start, then whenever the club's date has changed and once more at 03:00 (one
task in the web process). The task wakes every hour rather than sleeping until a fixed time, so a server that was
suspended or whose clock jumped catches up within the hour. Each job opens its own write session (`write=True`:
BEGIN IMMEDIATE takes the write lock first, so a job and a command never write past each other) and every failure is
logged without ending the loop."""

import asyncio
import logging
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from . import db
from .config import settings

log = logging.getLogger("vereinsheim.jobs")
RUN_AT_HOUR = 3  # local time of the club: after midnight, so a period that ended yesterday is seen at once
WAKE_SECONDS = 3600


def run_daily() -> None:
    from . import feeruns

    with db.session(write=True) as s:
        made = feeruns.auto_draft(s)
    for run_id in made:
        log.info("made the draft fee run %s automatically", run_id)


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
    last: datetime | None = None
    try:
        while True:
            try:
                now = _now()
                if due(last, now):
                    last = now
                    await asyncio.to_thread(run_daily)
                await asyncio.sleep(seconds_until_next_wake(_now()))
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("daily jobs failed")
                await asyncio.sleep(60)
    finally:
        log.info("the task for daily jobs has ended")

