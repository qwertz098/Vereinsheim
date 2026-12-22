"""Docs asks who may read a document: `POST /api/v1/docs/can-read` with the token Vereinsheim gave it (Docs' README,
"Can-read: Docs asks the app"). The answer is what the person could download here at this moment (`kinds.readable`), so
a role taken away counts in Docs within its cache time of a minute. Anything unclear is a no.

Not a command: another program calls it, with a token that is good for this question only, from a network that never
reaches the administration (compose.docs.yaml). The public site refuses it."""

import hmac
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import db, roles
from ..api import PREFIX, SITE_HEADER, _bearer
from ..auth import token_hash
from ..commands import CommandError, Context
from ..config import settings
from ..models import AdminUser
from . import core
from .client import APP
from .kinds import KINDS, readable
from .models import DocsCopy

MAX_REFS = 200

last_asked: list[datetime] = []  # when Docs asked last with the right token (this process; Settings › Docs shows it)


class Ref(BaseModel):
    app: str = ""
    kind: str = Field(max_length=40)
    id: str = Field(max_length=100)


class Question(BaseModel):
    user: str = Field(max_length=200)
    refs: list[Ref] = Field(max_length=MAX_REFS)


class Answer(BaseModel):
    allow: dict[str, bool]


def allowed(s: Session, login: str, refs: list[Ref]) -> dict[str, bool]:
    """{"kind:id": may the account `login` read it}. Docs and Vereinsheim know a person by the same login."""
    out = {f"{r.kind}:{r.id}": False for r in refs}
    user = s.scalars(select(AdminUser).where(AdminUser.login == login)).first() if login else None
    if user is None or user.disabled:
        return out
    ctx = Context(session=s, actor=f"docs:{user.login}", user_id=user.id,
                  rights=roles.rights_of(roles.parse(user.roles)))
    cfg = core.load(s)
    asked = {r.id for r in refs if r.app in ("", APP)}
    by_kind: dict[str, dict[int, str]] = {}
    for ref, kind, file_id in s.execute(select(DocsCopy.ref, DocsCopy.kind, DocsCopy.file_id)
                                        .where(DocsCopy.ref.in_(asked))):
        if kind in KINDS and cfg.on(kind):
            by_kind.setdefault(kind, {})[file_id] = ref
    for kind, files in by_kind.items():
        for file_id in readable(ctx, KINDS[kind], files):
            key = f"{kind}:{files[file_id]}"
            if key in out:
                out[key] = True
    return out


def _check_token(request: Request) -> None:
    """A dependency, so a stranger is refused before the question is read."""
    if settings().demo or request.headers.get(SITE_HEADER) == "public":
        raise CommandError("not_found", 404)
    token = _bearer(request)
    with db.session() as s:
        cfg = core.load(s)
    if not cfg.answers or not token or not hmac.compare_digest(token_hash(token), cfg.read_token_hash):
        raise CommandError("unauthenticated", 401)


def router() -> APIRouter:
    out = APIRouter(prefix=PREFIX)

    @out.post("/docs/can-read", response_model=Answer, include_in_schema=False)
    async def can_read(question: Question, _: Annotated[None, Depends(_check_token)]) -> Answer:
        def work() -> Answer:
            with db.session() as s:
                return Answer(allow=allowed(s, question.user, question.refs))

        answer = await run_in_threadpool(work)
        last_asked[:] = [datetime.now(UTC).replace(microsecond=0)]
        return answer

    return out
