"""Vereinsheim as a desktop app: one computer, one person, no server and no Docker (Kristian, 2026-12-22: „Desktop App
für kleine Vereine mit nur einem rechner“). The window (desktop/, Tauri) starts this module with its own Python:

    python -m app.desktop --data <folder> [--web <folder>] [--backups <folder>] [--shared <folder>] [--port 8766]

- It listens on 127.0.0.1 only. The port is fixed where possible, because the window keeps its settings per address.
- It says what happens on standard output, one JSON object per line: {"state": "ready", "url": …} with the address the
  window opens, or {"state": "error", "code": …, "text": …}. As the address comes through this pipe, the window can
  never land on another program that took the port.
- It stops when standard input is closed, so it ends with the window, also when that crashed.
- One process per data folder: `server.lock`.

Who gets in is decided in local.py.
"""

import argparse
import contextlib
import json
import logging
import logging.handlers
import os
import socket
import sys
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import IO

log = logging.getLogger("vereinsheim.desktop")

DEFAULT_PORT = 8766


def say(**fields: str) -> None:
    print(json.dumps(fields), flush=True)


@contextlib.contextmanager
def data_lock(data: Path) -> Iterator[bool]:
    """Whether this process has the data folder for itself. The system frees the lock when the process ends."""
    with (data / "server.lock").open("a+b") as f:
        try:
            _lock_file(f)
        except OSError:
            yield False
            return
        yield True


def _lock_file(f: IO[bytes]) -> None:
    if sys.platform == "win32":
        import msvcrt

        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl

        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)


def listen(port: int) -> socket.socket:
    """A socket on 127.0.0.1: the wanted port, else one of the next, else any."""
    for candidate in [*range(port, port + 20), 0]:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if sys.platform == "win32":  # there REUSEADDR would let two programs share a port
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("127.0.0.1", candidate))
            return sock
        except OSError:
            sock.close()
    raise OSError("no free port on 127.0.0.1")


def _log_to(folder: Path) -> None:
    folder.mkdir(mode=0o700, exist_ok=True)
    handler = logging.handlers.RotatingFileHandler(folder / "server.log", maxBytes=2_000_000, backupCount=3,
                                                   encoding="utf-8")
    logging.basicConfig(level=logging.INFO, handlers=[handler],
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def serve(data: Path, port: int) -> int:
    import uvicorn

    from . import local
    from .main import create_app

    try:
        app = create_app()
    except SystemExit as exc:  # a setting or the database does not fit: its cause says what to do
        say(state="error", code="start", text=str(exc.__cause__ or exc))
        return 2
    local.account()
    sock = listen(port)

    class Server(uvicorn.Server):
        async def startup(self, sockets: list[socket.socket] | None = None) -> None:
            await super().startup(sockets)
            if self.started:
                base = f"http://127.0.0.1:{sock.getsockname()[1]}"
                say(state="ready", url=f"{base}{local.OPEN_PATH}?ticket={local.new_ticket()}")

    server = Server(uvicorn.Config(app, log_config=None, access_log=False, proxy_headers=False,
                                   timeout_graceful_shutdown=5))

    def until_closed() -> None:
        while sys.stdin.buffer.read(1024):
            pass
        server.should_exit = True

    threading.Thread(target=until_closed, daemon=True, name="stdin").start()
    server.run(sockets=[sock])
    from .shared import core as shared

    if not shared.handed_over:
        say(state="not_shared")  # the last changes could not be written into the shared folder
    return 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.desktop", description="Vereinsheim on this computer only.")
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--web", type=Path)
    parser.add_argument("--backups", type=Path)
    parser.add_argument("--shared", type=Path, help="folder shared with other computers (app/shared)")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    a = parser.parse_args(argv)
    for name in [n for n in os.environ if n.startswith("VH_")]:  # nothing of the computer's environment counts
        del os.environ[name]
    os.umask(0o077)  # database, files and backups for this user only
    data = a.data.resolve()
    try:
        data.mkdir(parents=True, exist_ok=True, mode=0o700)
        _log_to(data / "logs")
        for folder in (data, data / "logs"):  # the window may have made them, readable for everybody
            folder.chmod(0o700)
        os.environ.update({"VH_LOCAL": "1", "VH_DATA_DIR": str(data)})
        if a.web:
            os.environ["VH_WEB_DIR"] = str(a.web.resolve())
        if a.backups:
            os.environ["VH_BACKUP_DIR"] = str(a.backups)
        if a.shared:
            os.environ["VH_SHARED_DIR"] = str(a.shared)
        with data_lock(data) as mine:
            if not mine:
                say(state="error", code="in_use", text=str(data))
                return 3
            return serve(data, a.port)
    except Exception as exc:
        log.exception("the app could not start")
        say(state="error", code="start", text=f"{type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
