"""The calls to Docs (its README, "App link"): Vereinsheim acts there with a service token of its own as the app
`vereinsheim` and reaches only its own documents. Docs answers errors as {"detail", "code", …}."""

import base64
import contextlib
import http.client
import ipaddress
import json
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote, urlencode, urlsplit

from .. import demoguard
from ..plainhttp import OPENER

APP = "vereinsheim"  # the app name the service token in Docs must have
UPLOAD_TIMEOUT = 120.0  # Docs checks a file and reads its text before it answers
TIMEOUT = 20.0
PAGE = 500  # documents per list page (Docs' limit)
MAX_ANSWER = 20_000_000


class DocsError(Exception):
    """Docs cannot be used right now. `code` is an i18n key; `detail` a short text without secrets."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


class Refused(Exception):
    """Docs answered, but not with what was asked: its HTTP status, code and reasons."""

    def __init__(self, status: int, code: str, reason: str, body: dict[str, Any]):
        super().__init__(f"HTTP {status} {code}")
        self.status = status
        self.code = code
        self.reason = reason
        self.body = body


@dataclass(frozen=True)
class Remote:
    """A document of ours as Docs lists it."""

    id: str
    ref: str  # "" none
    bound: bool


@dataclass(frozen=True)
class Found:
    """A hit of Docs' search."""

    ref: str
    text: str


def url_problem(url: str) -> str | None:
    """Why an address cannot be used (an i18n key), or None. Plain http only inside the own network: the service token
    and the documents travel over it."""
    try:
        u = urlsplit(url)
        host = u.hostname or ""
        _ = u.port
    except ValueError:
        return "docs_bad_url"
    if u.scheme not in ("http", "https") or not host or u.username is not None or u.password is not None \
            or "?" in url or "#" in url or not url.isascii() or not url.isprintable() or " " in url:
        return "docs_bad_url"
    return "docs_plain_http" if u.scheme == "http" and not _own_network(host) else None


def _own_network(host: str) -> bool:
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        # a container's or a computer's plain name, or a name that only exists at home
        return "." not in host or host.endswith((".local", ".lan", ".internal", ".home.arpa", ".fritz.box"))
    return addr.is_private or addr.is_loopback


Transport = Callable[[str, str, bytes | None, dict[str, str], float], tuple[int, bytes]]


def http_transport(method: str, url: str, body: bytes | None, headers: dict[str, str],
                   timeout: float) -> tuple[int, bytes]:
    req = urllib.request.Request(url, data=body, headers=headers, method=method)  # noqa: S310 (url_problem)
    try:
        with OPENER.open(req, timeout=timeout) as resp:
            return resp.status, resp.read(MAX_ANSWER)
    except urllib.error.HTTPError as exc:
        with contextlib.suppress(OSError):
            return exc.code, exc.read(MAX_ANSWER)
        return exc.code, b""
    except http.client.HTTPException:  # something answers, but no web server
        raise DocsError("docs_not_docs") from None
    except (urllib.error.URLError, OSError, ValueError) as exc:
        reason = getattr(exc, "reason", exc)
        raise DocsError("docs_unreachable", type(reason).__name__) from None


TRANSPORT: list[Transport] = [http_transport]  # tests put a fake Docs here


class Client:
    def __init__(self, url: str, token: str, lang: str = "de"):
        self.base = url.rstrip("/") + "/api/v1"
        self._headers = {"Authorization": f"Bearer {token}", "Accept": "application/json", "Accept-Language": lang}

    def _call(self, method: str, path: str, body: dict[str, Any] | None = None, timeout: float = TIMEOUT) -> Any:
        if demoguard.active():
            raise DocsError("demo_blocked")
        headers = dict(self._headers)
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        status, raw = TRANSPORT[0](method, self.base + path, data, headers, timeout)
        if status == 401:
            raise DocsError("docs_unauthorized")
        if status in (429, 502, 503, 504) or 300 <= status < 400:
            raise DocsError("docs_unreachable", f"HTTP {status}")
        try:
            answer = json.loads(raw) if raw else {}
        except ValueError:
            if status < 500:
                raise DocsError("docs_not_docs") from None  # some other page answers at this address
            answer = {}
        if status in (200, 201, 204):
            return answer
        found = answer if isinstance(answer, dict) else {}
        reasons = found.get("reasons")
        detail = found.get("detail")
        text = " ".join(str(x) for x in reasons) if isinstance(reasons, list) and reasons else \
            detail if isinstance(detail, str) else ""
        raise Refused(status, str(found.get("code") or ""), text[:300], found)

    def documents(self, ref: str = "") -> Iterator[Remote]:
        """Our documents in Docs (not those in its trash), all or those of one reference."""
        offset = 0
        while True:
            query: dict[str, Any] = {"owner_app": APP, "limit": PAGE, "offset": offset}
            if ref:
                query["external_ref_id"] = ref
            answer = self._call("GET", f"/documents?{urlencode(query)}")
            items = answer.get("items") if isinstance(answer, dict) else None
            if not isinstance(items, list):
                raise DocsError("docs_not_docs")
            for x in items:
                if not isinstance(x, dict) or not x.get("id"):
                    raise DocsError("docs_not_docs")
                yield Remote(str(x["id"]), str((x.get("external_ref") or {}).get("id") or ""), bool(x.get("bound_at")))
            offset += len(items)
            if len(items) < PAGE:
                return

    def let_groups_read(self, allow: bool) -> None:
        """Whether Docs' administrators may give groups of theirs read access to our documents (Docs' README, "Groups
        that read an app's documents"); nobody has it by default, and False takes back what was given. Only our own
        service token may say so."""
        self._call("POST", "/apps/readers", {"allow": allow})

    def search(self, q: str, kind: str, offset: int, limit: int, timeout: float) -> list[Found]:
        """Our documents of a kind with these words, best first (Docs ranks 500 at most)."""
        query = {"owner_app": APP, "external_ref_kind": kind, "q": q, "offset": offset, "limit": limit}
        answer = self._call("GET", f"/documents?{urlencode(query)}", timeout=timeout)
        items = answer.get("items") if isinstance(answer, dict) else None
        if not isinstance(items, list) or not all(isinstance(x, dict) for x in items):
            raise DocsError("docs_not_docs")
        return [Found(str((x.get("external_ref") or {}).get("id") or ""), str(x.get("snippet") or "")[:500])
                for x in items]

    def read(self, name: str, media_type: str, data: bytes, timeout: float) -> dict[str, Any]:
        """What Docs recognises on a file (its README, `file_inspect`): field → value. Docs stores nothing; a file its
        check holds back is not read, which finds nothing. What Docs itself is unsure of is left out,
        but for the currency: it is unsure of every one written as a sign ($)."""
        answer = self._call("POST", "/files/inspect", {
            "filename": name, "content_type": media_type, "ops": ["read"],
            "amounts": "gross",  # what was paid; a Docs that does not know the choice yet answers the total as it reads it
           
            "content_base64": base64.b64encode(data).decode()}, timeout)
        if not isinstance(answer, dict) or "check" not in answer:
            raise DocsError("docs_not_docs")
        read = answer.get("read")
        found = read.get("suggestions") if isinstance(read, dict) else None
        if not isinstance(found, dict):
            return {}
        return {k: v.get("value") for k, v in found.items()
                if isinstance(v, dict) and (v.get("check") == "found" or k == "currency")}

    def upload(self, *, name: str, media_type: str, title: str, kind: str, ref: str, data: bytes) -> str:
        """Send a file; returns the document's id. The same file for the same reference is there already when an
        earlier answer got lost: then that document."""
        try:
            answer = self._call("POST", "/documents/upload-base64", {
                "filename": name, "content_type": media_type, "title": title[:300], "owner_app": APP,
                "external_ref": {"app": APP, "kind": kind, "id": ref},
                "content_base64": base64.b64encode(data).decode()}, UPLOAD_TIMEOUT)
        except Refused as exc:
            if exc.code == "duplicate" and exc.body.get("document_id"):
                return str(exc.body["document_id"])
            if exc.code == "quarantined" and exc.body.get("quarantine_id"):
                self._discard(str(exc.body["quarantine_id"]))
            raise
        if not isinstance(answer, dict) or not answer.get("id"):
            raise DocsError("docs_not_docs")
        return str(answer["id"])

    def _discard(self, quarantine_id: str) -> None:
        """A file Docs holds back does not stay there: the original is here."""
        self._call("POST", f"/quarantine/{quote(quarantine_id, safe='')}/discard", {"reason": "kept in Vereinsheim"})

    def bind(self, document_id: str) -> None:
        self._call("POST", f"/documents/{quote(document_id, safe='')}/bind", {})

    def rename(self, document_id: str, title: str) -> None:
        self._call("PATCH", f"/documents/{quote(document_id, safe='')}", {"title": title[:300]})

    def delete(self, document_id: str) -> None:
        """Into Docs' trash, which nobody reads and which empties itself after 30 days; gone already is fine."""
        try:
            self._call("DELETE", f"/documents/{quote(document_id, safe='')}")
        except Refused as exc:
            if exc.status != 404:
                raise
