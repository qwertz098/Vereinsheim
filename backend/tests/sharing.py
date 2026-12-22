"""Two computers with one folder between them, for the tests of app/shared (conftest.py makes the fixtures
known)."""

import ast
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app import config, db, filestore, local, worker
from app.models import AuditLog, Member
from app.pettycash.models import PcBox, PcEntry
from app.shared import core, folder

KEY = "a key for both computers"
PDF = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"


class Computer:
    """One computer. Only one process runs in the tests, so each switches to its own data (`on`)."""

    def __init__(self, name: str, tmp: Path, monkeypatch, shared: Path):
        self.name, self.data, self.patch, self.shared = name, tmp / name, monkeypatch, shared
        self.client: TestClient | None = None
        self.memory: dict = {}

    def open(self) -> "Computer":
        Computer.leave_current()
        self._env()
        from app.main import create_app

        self.client = TestClient(create_app(), client=("127.0.0.1", 50000), base_url="http://127.0.0.1:8766")
        self.client.headers["X-Vereinsheim"] = "1"
        self.client.get(local.OPEN_PATH, params={"ticket": local.new_ticket()}, follow_redirects=False)
        Computer.current = self
        return self

    def _env(self) -> None:
        self.patch.setenv("VH_DATA_DIR", str(self.data))
        self.patch.setenv("VH_SHARED_DIR", str(self.shared))
        config.settings.cache_clear()

    current: "Computer | None" = None
    NAMES = ("kept", "view", "_since", "_said", "_written", "_checked", "_seen_files", "_eager", "_fetched", "_owed")

    @staticmethod
    def leave_current() -> None:
        c = Computer.current
        if c:
            c.memory = {n: getattr(core, n) for n in Computer.NAMES}
            worker.shutdown()
        Computer.current = None

    def on(self) -> "Computer":
        """Go on with this computer, whose app stayed open."""
        if Computer.current is not self:
            Computer.leave_current()
            self._env()
            db.open_db(config.settings().db_path)
            for n, v in self.memory.items():
                setattr(core, n, v)
            if core.may_write():
                worker.start()
            Computer.current = self
        return self

    def close(self) -> None:
        self.on()
        worker.shutdown()
        core.on_closing()
        Computer.current = None

    def crash(self) -> None:
        self.on()
        worker.shutdown()
        Computer.current = None

    def look(self, later: float = 0) -> dict:
        """The next look at the folder; `later`: so many minutes later."""
        self.on()
        if later:
            real = core._ago
            self.patch.setattr(core, "_ago", lambda at, minutes: real(at, minutes - later))
            self.patch.setattr(core, "_quiet", lambda: True)
        with core._turn:
            core.look()
        if later:
            self.patch.undo_ago()
        return self.state()

    def state(self) -> dict:
        r = self.client.get("/api/v1/shared")
        assert r.status_code == 200, r.text
        return r.json()

    def ask(self, what: str, **body) -> dict:
        self.on()
        method = "PUT" if what == "" else "POST"
        r = self.client.request(method, f"/api/v1/shared{'/' + what if what else ''}", json=body)
        assert r.status_code == 200, r.text
        end = time.monotonic() + 60
        while core.view.busy and time.monotonic() < end:
            time.sleep(0.01)
        return self.state()

    def add(self, first: str) -> int:
        self.on()
        r = self.client.post("/api/v1/members", json={"first_name": first, "last_name": "Kern",
                                                      "joined_on": "2026-01-01"})
        assert r.status_code == 200, r.text
        return r.json()["id"]

    def names(self) -> set[str]:
        self.on()
        with db.session() as s:
            return set(s.scalars(select(Member.first_name)))


@pytest.fixture
def shared(tmp_path) -> Path:
    path = tmp_path / "OneDrive"
    path.mkdir()
    return path


@pytest.fixture
def computers(tmp_path, monkeypatch, shared):
    for name in ("VH_DEV", "VH_DATA_KEY", "VH_ADMIN_LOGIN", "VH_ADMIN_PASSWORD"):
        monkeypatch.delenv(name)
    monkeypatch.setenv("VH_LOCAL", "1")
    ago, quiet = core._ago, core._quiet

    def undo() -> None:
        monkeypatch.setattr(core, "_ago", ago)
        monkeypatch.setattr(core, "_quiet", quiet)

    monkeypatch.undo_ago = undo
    a, b = Computer("Kasse", tmp_path, monkeypatch, shared), Computer("Vorstand", tmp_path, monkeypatch, shared)
    yield a, b
    if Computer.current:
        worker.shutdown()
    Computer.current = None
    core.kept, core.view = core.Kept(), core.View()


@pytest.fixture
def two(computers) -> tuple[Computer, Computer]:
    """Both take part; the second one is closed again, the first works."""
    a, b = computers
    a.open()
    a.add("Anna")
    got = a.ask("start", computer="Kasse", passphrase=KEY)
    assert (got["mode"], got["problem"]) == ("working", "")
    b.open()
    got = b.ask("join", computer="Vorstand", passphrase=KEY)
    assert (got["mode"], got["reason"], got["problem"]) == ("reading", "busy", ""), got
    b.close()
    return a.on(), b


def both_changed(two) -> tuple[Computer, Computer]:
    """The folder reached one of them late: both worked on the same state."""
    a, b = two
    a.look(later=70)
    b.open()
    b.ask("take")
    b.add("Berta")
    b.look(later=5)
    a.add("Arno")
    got = a.look(later=5)
    assert (got["mode"], got["reason"]) == ("reading", "conflict"), got
    assert [c["computer"] for c in got["choices"]] == ["Vorstand"] and got["own_choice"] and got["own_changed"]
    return a, b


def store(owner: str, name: str, data: bytes) -> str:
    with db.session(write=True) as s:
        row = filestore.store().save(s, name, "application/pdf", data, owner)
        s.add(AuditLog(actor="admin:local", command="test_change"))
        return row.location


def stored_kinds() -> set[str]:
    """What the code gives as owner of a stored file (`f"<kind>:{…}"`), in every call of the store's `save`."""
    kinds = set()
    for path in Path("app").rglob("*.py"):
        for call in ast.walk(ast.parse(path.read_text())):
            if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == "save"
                    and ast.unparse(call.func.value) in ("store", "filestore.store()")):
                continue
            owner = next((k.value for k in call.keywords if k.arg == "owner"), None) or call.args[4]
            first = owner.values[0] if isinstance(owner, ast.JoinedStr) else owner
            if isinstance(first, ast.Constant):
                kinds.add(str(first.value).partition(":")[0])
            else:  # a copy keeps the owner; anything else would hide a kind from the tests
                assert isinstance(owner, ast.Attribute) and owner.attr == "owner", f"{path}: {ast.unparse(owner)}"
    return kinds


def files(root: Path) -> list[str]:
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()
                  and folder.STATES not in p.parts and p.suffix != ".txt")


def cash_entry(c: Computer, text: str = "Bälle: neu?") -> str:
    c.on()
    c.client.patch("/api/v1/club/modules", json={"pettycash": True})
    with db.session(write=True) as s:
        if s.get(PcBox, 1) is None:
            s.add(PcBox(id=1, name="Kasse", opening_on="2026-01-01"))
            s.flush()
        number = (s.scalar(select(func.max(PcEntry.number))) or 0) + 1
        row = PcEntry(box_id=1, number=number, label="0012", day="2026-03-12", direction="out", amount=100, text=text)
        s.add(row)
        s.flush()
        entry = row.id
    return store(f"pc_entry:{entry}", "scan.PDF", PDF)


def state(id_: str, number: int, *ancestors: str) -> folder.State:
    return folder.State(id_, number, ancestors, (), folder.now(), "C", "c", "", 0, 1)
