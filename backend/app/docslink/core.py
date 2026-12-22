"""Settings and state of the link to Docs, and what both sides of it need."""

import logging

from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import crypto
from .. import settings as club_settings
from .client import Client, DocsError
from .kinds import KINDS

log = logging.getLogger("vereinsheim.docs")
KEY = "docs"
STATE_KEY = "docs_state"


class DocsConfig(BaseModel):
    """What the board set (stored under "docs"). Secrets only encrypted or as a hash, never answered."""

    url: str = ""  # "" not connected
    own_url: str = ""  # where Docs reaches Vereinsheim
    web_url: str = ""  # Docs in the browser, for a link on the page ("" none; never called from here)
    token_enc: str = ""  # the service token Docs gave us
    read_token_hash: str = ""  # SHA-256 of the token Docs shows when it asks who may read (ask.py)
    kinds: dict[str, bool] = {}  # only what differs from the kinds' own default
    lang: str = "de"  # titles in Docs and its reasons
    # Nothing is sent, removed or answered until the board says so: a restored database may be older than Docs, or be a
    # second copy of the club on another server
    paused: bool = False
    leaving: bool = False  # disconnecting: the copies are being removed, then the link is forgotten

    def on(self, kind: str) -> bool:
        return self.kinds.get(kind, KINDS[kind].default)

    @property
    def answers(self) -> bool:
        """Whether Docs' question who may read is answered."""
        return bool(self.url and self.read_token_hash) and not self.paused and not self.leaving


class DocsState(BaseModel):
    """How the last run went (stored under "docs_state", written by sync.py)."""

    last_ok_at: str = ""
    error: str = ""  # an i18n key
    detail: str = ""
    failures: int = 0
    next_try_at: str = ""  # after a failure: not before
    checked_on: str = ""  # the day both sides were compared last


def load(s: Session) -> DocsConfig:
    return club_settings.load(s, KEY, DocsConfig)


def load_state(s: Session) -> DocsState:
    return club_settings.load(s, STATE_KEY, DocsState)


def store(s: Session, cfg: DocsConfig) -> None:
    club_settings.store(s, KEY, cfg)


def store_state(s: Session, state: DocsState) -> None:
    club_settings.store(s, STATE_KEY, state)


def client(cfg: DocsConfig) -> Client:
    try:
        return Client(cfg.url, crypto.decrypt(cfg.token_enc), cfg.lang)
    except crypto.InvalidToken as exc:
        raise DocsError("data_key_wrong") from exc


def reencrypt_settings(s: Session) -> int:
    """For `cli rotate-key`: the service token with the first key; returns how many secrets."""
    cfg = load(s)
    if not cfg.token_enc:
        return 0
    store(s, cfg.model_copy(update={"token_enc": crypto.reencrypt(cfg.token_enc)}))
    return 1


def after_restore(restored: str | None, live: str | None, had_database: bool) -> str | None:
    """The stored link ("docs" as JSON) a restored database gets: this server's own, never the backup's (a backup tried
    out on another server must not touch the club's documents in Docs), and paused either way, because the database
    may now be older than Docs. On a server without a database yet, the backup's link, paused."""
    found = live if had_database else restored
    if found is None:
        return None
    return DocsConfig.model_validate_json(found).model_copy(update={"paused": True}).model_dump_json()
