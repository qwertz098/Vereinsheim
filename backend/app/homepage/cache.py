"""What the public website may show, kept in memory so a photo request does not check consents every time.

The answers ("used by published content", "everybody on it agreed") change only when the website's content, tags,
consents, members or settings change: every flush that touches those tables bumps a counter (and again on commit,
so an answer computed between flush and commit is not kept), and a cached answer belongs to one counter value.
Changes made by another process (the CLI, a second worker) are seen after at most TTL seconds: the app runs one
web worker (compose), so in practice at once.
"""

import threading
import time
from collections.abc import Callable
from itertools import chain
from typing import Any

from sqlalchemy import event
from sqlalchemy.orm import Session

TTL = 60
WATCHED = {"consent", "consent_text", "member", "member_group", "setting", "hp_photo", "hp_photo_tag", "hp_post",
           "hp_post_page", "hp_page", "hp_event", "hp_event_photo"}
_lock = threading.Lock()
_version = 0
_store: dict[str, tuple[int, float, Any]] = {}


def bump() -> None:
    global _version
    with _lock:
        _version += 1
        _store.clear()


def version() -> int:
    return _version


def get[T](key: str, make: Callable[[], T]) -> T:
    """The cached value of `key`, made again when the content changed or it is older than TTL."""
    now = time.monotonic()
    current = _version
    with _lock:
        hit = _store.get(key)
    if hit and hit[0] == current and now - hit[1] < TTL:
        return hit[2]
    value = make()
    with _lock:
        if _version == current:
            _store[key] = (current, now, value)
    return value


@event.listens_for(Session, "after_flush")
def _flushed(session: Session, _: object) -> None:
    for obj in chain(session.new, session.dirty, session.deleted):
        table = getattr(obj, "__tablename__", "")
        if table in WATCHED:
            session.info["hp_changed"] = True
            bump()
            return


@event.listens_for(Session, "before_commit")
def _committing(session: Session) -> None:
    if session.info.get("hp_changed"):
        bump()


@event.listens_for(Session, "after_commit")
def _committed(session: Session) -> None:
    if session.info.pop("hp_changed", False):
        bump()


@event.listens_for(Session, "do_orm_execute")
def _bulk(state: Any) -> None:
    """Bulk UPDATE and DELETE statements (such as removing a member's groups) bypass the flush."""
    if state.is_update or state.is_delete:
        table = getattr(getattr(state.statement, "table", None), "name", "")
        if table in WATCHED:
            state.session.info["hp_changed"] = True
            bump()
