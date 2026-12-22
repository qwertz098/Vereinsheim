"""Searching the club's documents by what is in them: Docs has read the copies, Vereinsheim asks it with the service
token and answers only with documents the caller may download here at this moment (`kinds.readable`), each with the path
of that download. So people need no account in Docs, and what opens is always the original here."""

import threading
import time

from pydantic import Field

from .. import demoguard, roles
from ..commands import CommandError, Context, command
from ..schemas import In, Out
from . import core
from .client import Client, DocsError, Refused
from .kinds import KINDS, Kind, allowed, readable
from .models import DocsCopy

AT_ONCE = threading.BoundedSemaphore(3)  # searches: each holds a database connection while Docs answers
WITHIN = 15.0  # seconds for all questions of a search together
SHOWN = 20  # per kind
STEP = 100  # hits asked of Docs at once
MOST = 500  # hits Docs ranks per question


class SearchIn(In):
    q: str = Field(min_length=2, max_length=200, pattern=r"[\p{L}\p{N}]",  # Docs takes signs alone for "everything"
                   description="Words to look for, as in Docs' own search.")


class Hit(Out):
    title: str
    text: str  # the words around the hit, as Docs read them
    path: str  # the document's download here, below /api/v1


class KindHits(Out):
    kind: str
    items: list[Hit]
    more: bool  # there are further hits: look for something narrower
    cut: bool  # Docs had more hits than are looked through, some of the caller's own may be missing


class SearchOut(Out):
    kinds: list[KindHits]


def searchable(ctx: Context) -> list[Kind]:
    """The kinds that go to Docs and that the caller may open; none while the link does not work on them."""
    cfg = core.load(ctx.session)
    if demoguard.active() or not cfg.active:
        return []
    return [k for k in KINDS.values() if cfg.on(k.key) and allowed(ctx, k)]


def rights(ctx: Context) -> list[str]:
    """For /me: the page is offered to whoever could find something there."""
    return [roles.DOCUMENT_SEARCH] if searchable(ctx) else []


def _hits(ctx: Context, docs: Client, kind: Kind, q: str, until: float) -> KindHits:
    s = ctx.session
    found: list[Hit] = []
    for offset in range(0, MOST, STEP):
        left = until - time.monotonic()
        if left <= 0:
            raise DocsError("docs_unreachable", "TimeoutError")
        page = docs.search(q, kind.key, offset, STEP, left)
        files = {c.ref: c.file_id for c in s.query(DocsCopy).where(DocsCopy.kind == kind.key,
                                                                  DocsCopy.ref.in_([h.ref for h in page]))}
        may = readable(ctx, kind, files.values())
        paths = kind.paths(s, may)
        for h in page:
            file_id = files.get(h.ref)
            if file_id in paths:
                if len(found) == SHOWN:
                    return KindHits(kind=kind.key, items=found, more=True, cut=False)
                found.append(Hit(title=kind.title(s, file_id, ctx.lang), text=h.text, path=paths[file_id]))
        if len(page) < STEP:
            return KindHits(kind=kind.key, items=found, more=False, cut=False)
    return KindHits(kind=kind.key, items=found, more=False, cut=True)


@command("documents_search", "Search the club's documents by their text: petty cash receipts, minutes and whatever "
         "else has a copy in Docs. Answers only with documents the caller may download here, by kind, best hits first. "
         "Written to the audit log without the words.", input=SearchIn, output=SearchOut, method="POST",
         path="/documents/search", write=False, audit=True, tag="docs", right=roles.ANY)
def documents_search(ctx: Context, p: SearchIn) -> SearchOut:
    kinds = searchable(ctx)
    if not kinds:
        raise CommandError("docs_search_off", 409)
    if not AT_ONCE.acquire(timeout=2):
        raise CommandError("docs_search_busy", 503)
    try:
        until = time.monotonic() + WITHIN
        docs = core.client(core.load(ctx.session))
        found = [_hits(ctx, docs, k, p.q, until) for k in kinds]
    except DocsError as exc:
        raise CommandError(exc.code, 502 if exc.code == "docs_unreachable" else 409, exc.detail) from exc
    except Refused as exc:
        raise CommandError("docs_refused", 409, exc.reason or f"HTTP {exc.status}") from exc
    finally:
        AT_ONCE.release()
    return SearchOut(kinds=[k for k in found if k.items or k.cut])
