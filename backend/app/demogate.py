"""The public demo's gate in front of the app (VH_DEMO=1 only), inside SecurityHeaders so its answers carry them too:

- request bodies of at most VH_DEMO_MAX_BODY bytes, counted as they arrive (also chunked ones), refused with 413;
- no more changes once the data folder holds more than VH_DEMO_MAX_DATA_MB (until the next reset; the reset itself
  stays allowed);
- at most WRITES_PER_MINUTE changes per client address (a token bucket in memory: the demo runs as one process);
- every answer says `X-Robots-Tag: noindex` and names the last reset (`X-Vereinsheim-Demo-Reset`), so the web app
  notices a reset made meanwhile and starts again from the first page.
"""

import asyncio
import threading
import time
from typing import Any

from starlette.requests import Request

from . import demo
from .api import error_response
from .commands import CommandError

WRITES_PER_MINUTE = 60
BURST = 30
RESET_PATH = "/api/v1/public/demo/reset"
_READS = {"GET", "HEAD", "OPTIONS"}


class _Buckets:
    """Per client address: tokens refill at WRITES_PER_MINUTE, at most BURST; one write takes one."""

    def __init__(self) -> None:
        self._tokens: dict[str, tuple[float, float]] = {}
        self._lock = threading.Lock()

    def take(self, key: str) -> bool:
        now = time.monotonic()
        with self._lock:
            if len(self._tokens) > 20_000:  # strangers: the table must not grow without end
                self._tokens = {k: v for k, v in self._tokens.items() if now - v[1] < 120}
            tokens, at = self._tokens.get(key, (float(BURST), now))
            tokens = min(float(BURST), tokens + (now - at) * WRITES_PER_MINUTE / 60)
            if tokens < 1:
                self._tokens[key] = (tokens, now)
                return False
            self._tokens[key] = (tokens - 1, now)
            return True

    def clear(self) -> None:
        with self._lock:
            self._tokens.clear()


BUCKETS = _Buckets()


class DemoGate:
    def __init__(self, app: Any, max_body: int, max_data_bytes: int):
        self.app = app
        self.max_body = max_body
        self.max_data_bytes = max_data_bytes

    async def _refuse(self, scope: Any, receive: Any, send: Any, error: CommandError) -> None:
        await error_response(Request(scope), error)(scope, receive, send)

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        method = scope.get("method", "GET")
        if method not in _READS:
            client = scope.get("client") or ("", 0)
            if not BUCKETS.take(str(client[0])):
                await self._refuse(scope, receive, send, CommandError("demo_slow_down", 429, retry_after=5))
                return
            if scope.get("path") != RESET_PATH and await asyncio.to_thread(demo.data_size) > self.max_data_bytes:
                await self._refuse(scope, receive, send, CommandError("demo_full", 507))
                return
            # read the whole body first (it is small or refused), counting what really arrives
            chunks: list[bytes] = []
            size = 0
            more = True
            while more:
                message = await receive()
                if message["type"] != "http.request":
                    break
                chunk = message.get("body", b"")
                size += len(chunk)
                if size > self.max_body:
                    await self._refuse(scope, receive, send,
                                       CommandError("demo_too_large", 413, max(1, self.max_body // 1_000_000)))
                    return
                chunks.append(chunk)
                more = message.get("more_body", False)
            body = b"".join(chunks)
            sent = False

            async def replay() -> dict[str, Any]:
                nonlocal sent
                if not sent:
                    sent = True
                    return {"type": "http.request", "body": body, "more_body": False}
                return await receive()  # after the body: the disconnect

            receive = replay
        reset_at = (await asyncio.to_thread(demo.stamp)).encode()

        async def send_with_headers(message: dict[str, Any]) -> None:
            if message["type"] == "http.response.start":
                message = {**message, "headers": [*message.get("headers", []), (b"x-robots-tag", b"noindex"),
                                                  (b"x-vereinsheim-demo-reset", reset_at)]}
            await send(message)

        await self.app(scope, receive, send_with_headers)
