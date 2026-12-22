"""The calendar as an iCalendar feed (RFC 5545) to subscribe to on a phone. Dates with a time are given in UTC
(converted from the club's time zone), all-day dates as DATE values with the day after as the end."""

import re
from collections.abc import Iterable
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from .models import HpEvent

_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


def escape_text(text: str) -> str:
    text = _CONTROL.sub("", text.replace("\r\n", "\n").replace("\r", "\n"))
    return (text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
            .replace("\r\n", "\\n").replace("\n", "\\n").replace("\r", "\\n"))


def fold_line(line: str) -> str:
    """Lines of at most 75 octets; continuation lines start with a space (never splitting a UTF-8 character)."""
    if len(line.encode()) <= 75:
        return line
    out: list[str] = []
    current, size = "", 0
    for ch in line:
        n = len(ch.encode())
        if size + n > (75 if not out else 74):
            out.append(current)
            current, size = "", 0
        current += ch
        size += n
    out.append(current)
    return "\r\n ".join(out)


def utc_time(day: str, clock: str, zone: ZoneInfo) -> str:
    local = datetime.combine(date.fromisoformat(day), time.fromisoformat(clock), zone)
    return local.astimezone(ZoneInfo("UTC")).strftime("%Y%m%dT%H%M%SZ")


def _stamp(iso: str) -> str:
    return datetime.fromisoformat(iso).astimezone(ZoneInfo("UTC")).strftime("%Y%m%dT%H%M%SZ")


def calendar(events: Iterable[HpEvent], *, name: str, host: str, timezone: str, describe: dict[int, str],
             urls: dict[int, str], attachments: dict[int, str] | None = None) -> str:
    zone = ZoneInfo(timezone)
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Vereinsheim//Homepage//EN", "CALSCALE:GREGORIAN",
             "METHOD:PUBLISH", f"X-WR-CALNAME:{escape_text(name)}", f"X-WR-TIMEZONE:{timezone}",
             "REFRESH-INTERVAL;VALUE=DURATION:PT6H", "X-PUBLISHED-TTL:PT6H"]
    for e in events:
        lines += ["BEGIN:VEVENT", f"UID:event-{e.id}@{host}", f"DTSTAMP:{_stamp(e.updated_at)}",
                  f"SEQUENCE:{e.sequence}", f"SUMMARY:{escape_text(e.title)}"]
        last = e.end_date or e.start_date
        if e.start_time is None:
            lines.append(f"DTSTART;VALUE=DATE:{e.start_date.replace('-', '')}")
            after = (date.fromisoformat(last) + timedelta(days=1)).isoformat()
            lines.append(f"DTEND;VALUE=DATE:{after.replace('-', '')}")
        else:
            lines.append(f"DTSTART:{utc_time(e.start_date, e.start_time, zone)}")
            end_time = e.end_time or (e.start_time if e.end_date else None)
            if end_time:
                lines.append(f"DTEND:{utc_time(last, end_time, zone)}")
            else:
                lines.append("DURATION:PT1H")
        if e.place:
            lines.append(f"LOCATION:{escape_text(e.place)}")
        if text := describe.get(e.id):
            lines.append(f"DESCRIPTION:{escape_text(text)}")
        if url := urls.get(e.id):
            lines.append(f"URL:{url}")
        if attachment := (attachments or {}).get(e.id):
            lines.append(f"ATTACH:{attachment}")
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "".join(fold_line(line) + "\r\n" for line in lines)
