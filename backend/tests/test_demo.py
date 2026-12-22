"""The demo club (seed), demo mode (no password, nothing leaves the server, visitors cannot lock each other out) and
its reset."""

import importlib.resources
import json
import socket
import sqlite3
from datetime import UTC, date, datetime, timedelta

import pytest
import xmlschema
from sqlalchemy import func, select

from app import config, crypto, db, demo, demogate, demoguard, iban, outbox
from app.demo import __main__ as demo_cli
from app.models import AdminUser, Application, FeeRun, Job, Member, MessageRecipient, Setting, StoredFile

from .conftest import ADMIN, make_client

SCHEMA = xmlschema.XMLSchema(str(importlib.resources.files("sepaxml") / "schemas" / "pain.008.001.08.xsd"))
REAL_LOOKING_IBAN = "DE89370400440532013000"  # the standard example IBAN, not one of the demo's


@pytest.fixture(autouse=True)
def no_guard_after():
    yield
    demoguard._enforce = False  # an audit hook cannot be removed; the tests switch it off again
    demogate.BUCKETS.clear()


@pytest.fixture
def demo_env(monkeypatch):
    monkeypatch.setenv("VH_DEMO", "1")
    monkeypatch.delenv("VH_ADMIN_LOGIN", raising=False)
    config.settings.cache_clear()


def _client():
    c = make_client()
    c.headers["X-Vereinsheim"] = "1"
    return c


def _counts() -> dict[str, int]:
    with db.session() as s:
        return {
            "members": s.scalar(select(func.count()).select_from(Member)) or 0,
            "applications": s.scalar(select(func.count()).select_from(Application)) or 0,
        }


def _cooldown_over() -> None:
    earlier = (datetime.now(UTC) - timedelta(minutes=6)).replace(microsecond=0).isoformat()
    with db.session(write=True) as s:
        row = s.get(Setting, demo.MARKER)
        row.value = json.dumps({**json.loads(row.value), "reset_at": earlier})


# --- the club --------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("lang", ["de", "en"])
def test_seed_fills_an_empty_database_with_valid_data(demo_env, lang, monkeypatch):
    monkeypatch.setenv("VH_DEMO_LANG", lang)
    config.settings.cache_clear()
    c = _client()  # the demo server seeds its empty database at start
    assert _counts() == {"members": 19, "applications": 2}
    assert c.get("/api/v1/me").json()["login"] == "demo"
    look = c.get("/api/v1/public/club/look").json()
    assert look["name"] == ("Die Vereinsheimer e. V." if lang == "de" else "Sporting Chance Club")
    assert look["demo"] is True
    members = c.get("/api/v1/members", params={"status": "all", "limit": 100}).json()["items"]
    assert {m["status"] for m in members} >= {"active", "leaving", "left"}
    assert len(members) == 18  # the archived former member is not listed ...
    archived = c.get("/api/v1/members/archive").json()
    assert archived["total"] == 1 and archived["due"] == 1  # ... but in the archive, past its retention period
    with db.session() as s:
        ibans = [crypto.decrypt(m.iban_enc) for m in s.scalars(select(Member).where(Member.iban_enc != ""))]
        run = s.scalar(select(FeeRun))
        assert run is not None and run.status == "final"
        statuses = set(s.scalars(select(MessageRecipient.status)))
    assert ibans and all(iban.problem(x) is None and x in demoguard.TEST_IBANS for x in ibans)
    assert statuses <= {"demo", "open"}  # e-mails "would be sent", WhatsApp by hand
    file = c.get(f"/api/v1/fees/runs/{run.id}/file")
    assert file.status_code == 200
    SCHEMA.validate(file.content.decode())
    assert "DE98ZZZ09999999999" in file.content.decode()
    assert len(c.get("/api/v1/portal/applications").json()["items"]) == 2
    assert c.get("/api/v1/consents/overview").status_code == 200
    info = c.get("/api/v1/public/demo").json()
    assert info["demo"] is True and info["lang"] == lang and info["last_reset"]


def test_seed_is_deterministic(tmp_path):
    def names(path):
        demo.build(path, "de")
        engine = db.make_engine(path)
        with db.session_for(engine) as s:
            out = [(m.member_no, m.first_name, m.last_name, m.birth_date) for m in
                   s.scalars(select(Member).order_by(Member.id))]
        engine.dispose()
        return out

    first, second = names(tmp_path / "a.sqlite3"), names(tmp_path / "b.sqlite3")
    assert first == second and len(first) == 19


@pytest.mark.parametrize("day", [date(2027, 1, 1), date(2027, 7, 1), date(2026, 12, 31)])
def test_seed_works_on_any_day(tmp_path, monkeypatch, day):
    import app.dates
    import app.db
    from app.main import load_commands

    load_commands()  # the seed runs through the commands; without this the test only passed after others

    class Fixed(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.combine(day, datetime.min.time().replace(hour=12), tz)

    monkeypatch.setattr(app.dates, "datetime", Fixed)
    app.db.open_db(tmp_path / "live.sqlite3")  # as in the server, where the club is built beside the open database
    demo.build(tmp_path / "club.sqlite3", "en")


# --- 1: visitors cannot lock each other out ---------------------------------------------------------------------------

def test_visitors_cannot_touch_accounts_or_sign_in(demo_env):
    c = _client()
    refused = [
        c.post("/api/v1/admin-users", json={"login": "mallory", "password": "a long password 1"}),
        c.patch("/api/v1/admin-users/1", json={"roles": []}),
        c.delete("/api/v1/admin-users/1"),
        c.patch("/api/v1/me", json={"name": "Mallory"}),
        c.post("/api/v1/api-tokens", json={"name": "x"}),
        c.post("/api/v1/auth/login", json=ADMIN),
    ]
    assert [r.status_code for r in refused] == [403] * len(refused)
    assert all(r.json()["code"] == "demo_blocked" for r in refused)
    assert c.patch("/api/v1/me", json={"language": "en"}).status_code == 200  # the language switch stays


def test_the_demo_board_keeps_every_right_whatever_its_row_says(demo_env):
    c = _client()
    with db.session(write=True) as s:
        board = s.scalar(select(AdminUser).where(AdminUser.login == "demo"))
        board.roles = "[]"  # as if someone had taken its roles away
    assert c.get("/api/v1/fees/runs").status_code == 200
    assert c.get("/api/v1/backup").status_code == 200
    # a visitor's own cookie or token counts for nothing in the demo
    c.cookies.set("vh_session", "forged")
    assert c.get("/api/v1/me", headers={"Authorization": "Bearer vh_forged"}).json()["login"] == "demo"


def test_visitors_reset_publicly_at_most_every_five_minutes(demo_env):
    c = make_client()  # no header, no account: the reset is public
    r = c.post("/api/v1/public/demo/reset", json={})
    assert r.status_code == 429 and r.json()["code"] == "demo_reset_wait"
    _cooldown_over()
    _client().post("/api/v1/members", json={"first_name": "Guest", "last_name": "Visitor", "joined_on": "2026-01-01"})
    r = c.post("/api/v1/public/demo/reset", json={})
    assert r.status_code == 200, r.text
    assert r.json()["reset_in_seconds"] > 0
    assert _counts()["members"] == 19


def test_the_demo_domain_is_no_place_for_real_data(demo_env):
    c = _client()
    member = c.patch("/api/v1/members/1", json={"iban": REAL_LOOKING_IBAN})
    assert member.status_code == 400 and member.json()["code"] == "demo_iban"
    assert c.patch("/api/v1/members/1", json={"iban": demoguard.TEST_IBANS[3]}).status_code == 200
    assert c.patch("/api/v1/club/look", json={"name": "Real Bank"}).json()["code"] == "demo_blocked"
    assert c.patch("/api/v1/club/look", json={"primary": "#123456"}).status_code == 200
    assert c.post("/api/v1/portal/links", json={"label": "x"}).json()["code"] == "demo_blocked"
    page = c.get("/robots.txt")
    assert "Disallow: /" in page.text and page.headers["x-robots-tag"] == "noindex"


# --- 2: disk and a complete reset ------------------------------------------------------------------------------------

def test_reset_replaces_everything_and_clears_leftovers(demo_env):
    c = _client()
    data = config.settings().data_dir
    with db.session() as s:
        kept = {row.location for row in s.scalars(select(StoredFile))}
    made = c.post("/api/v1/members", json={"first_name": "Guest", "last_name": "Visitor", "joined_on": "2026-01-01"})
    assert made.status_code == 200, made.text
    (data / "files" / "2026").mkdir(parents=True, exist_ok=True)
    (data / "files" / "2026" / "upload-of-a-visitor.pdf").write_bytes(b"%PDF")
    leftovers = [data / ".tmp", data / ".restore-ab12", data / ".files-before-restore-cd34", data / ".ssh",
                 data / "backups"]
    for folder in leftovers:
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "x").write_bytes(b"x")
    (data / "backup-state.json").write_text("{}")
    demo.reset()
    assert _counts()["members"] == 19
    assert c.get("/api/v1/members", params={"q": "Visitor"}).json()["total"] == 0
    assert not any(p.exists() for p in [*leftovers, data / "backup-state.json"])
    with db.session() as s:
        now_kept = {row.location for row in s.scalars(select(StoredFile))}
    files = {p.relative_to(data / "files").as_posix() for p in (data / "files").rglob("*") if p.is_file()}
    assert files == now_kept and len(files) == len(kept)


def test_a_full_demo_takes_no_more_changes_but_can_be_reset(demo_env, monkeypatch):
    monkeypatch.setenv("VH_DEMO_MAX_DATA_MB", "20")
    config.settings.cache_clear()
    c = _client()
    big = config.settings().data_dir / ".tmp" / "big"
    big.parent.mkdir(exist_ok=True)
    big.write_bytes(b"\0" * 21_000_000)
    demo._size_cache.clear()
    r = c.post("/api/v1/members", json={"first_name": "A", "last_name": "B", "joined_on": "2026-01-01"})
    assert r.status_code == 507 and r.json()["code"] == "demo_full"
    _cooldown_over()
    assert c.post("/api/v1/public/demo/reset", json={}).status_code == 200
    assert not big.exists()
    assert c.post("/api/v1/members", json={"first_name": "A", "last_name": "B",
                                           "joined_on": "2026-01-01"}).status_code == 200


def test_backups_stay_closed_in_the_demo(demo_env):
    c = _client()
    assert c.post("/api/v1/backup/run", json={}).json()["code"] == "demo_blocked"
    assert c.post("/api/v1/backup/files/x.vhbak/restore", json={"confirm": "x"}).json()["code"] == "demo_blocked"
    assert c.get("/api/v1/system").json()["backup_overdue"] is False  # no nightly backups to miss


# --- 4: demo and sample ----------------------------------------------------------------------------------------------

def test_a_sample_club_is_no_demo(monkeypatch):
    monkeypatch.delenv("VH_ADMIN_LOGIN", raising=False)
    config.settings.cache_clear()
    assert demo_cli.main(["seed", "--lang", "en"]) == 0
    with db.session() as s:
        assert demo.marker(s)["kind"] == "sample" and not demo.is_demo(s)
    assert demo_cli.main(["seed"]) == 1  # not empty: refused without --replace
    assert demo_cli.main(["seed", "--replace"]) == 0
    c = make_client()
    assert c.get("/api/v1/auth/setup").json() == {"needs_setup": True}  # whoever tries it out signs up first
    assert c.post("/api/v1/auth/setup", json={"login": "kim", "password": "a long password 1"}).status_code == 200
    with db.session() as s:
        assert demo.marker(s) is None  # from now on the club's own data
    monkeypatch.setenv("VH_DEMO", "1")
    config.settings.cache_clear()
    with pytest.raises(SystemExit):
        make_client()  # demo mode never opens it


def test_demo_refuses_a_real_database(admin, monkeypatch):
    admin.post("/api/v1/members", json={"first_name": "Real", "last_name": "Member", "joined_on": "2026-01-01"})
    monkeypatch.setenv("VH_DEMO", "1")
    config.settings.cache_clear()
    with pytest.raises(SystemExit):
        make_client()


def test_the_demo_of_an_earlier_state_is_made_anew(demo_env):
    """Its club is invented: an update does not stop the demo server (final review c 4)."""
    _client()
    db.engine().dispose()
    path = config.settings().db_path
    conn = sqlite3.connect(path)
    conn.execute("DROP TABLE qual_reminder")
    conn.commit()
    conn.close()
    assert _client().get("/api/v1/public/demo").json()["demo"] is True
    with db.session() as s:
        assert demo.is_demo(s) and s.scalar(select(func.count()).select_from(Member)) > 0


def test_an_empty_database_has_no_rows_at_all(tmp_path):
    engine = db.make_engine(tmp_path / "x.sqlite3")
    with db.session_for(engine, write=True) as s:
        assert demo.is_empty(s)
        s.add(Setting(key="anything", value="1"))
        s.flush()
        assert not demo.is_empty(s)
    engine.dispose()


def test_reset_is_refused_outside_demo_mode(admin):
    r = admin.post("/api/v1/public/demo/reset", json={})
    assert r.status_code == 409 and r.json()["code"] == "demo_off"
    assert admin.get("/api/v1/public/demo").json()["demo"] is False
    with pytest.raises(Exception, match="demo"):
        demo.reset()


# --- 7: reset races --------------------------------------------------------------------------------------------------

def test_building_never_touches_the_live_database(demo_env, tmp_path):
    _client()
    before = _counts()
    with db.session() as s:
        stamp = demo.marker(s)["reset_at"]
    with demoguard.seeding(), pytest.raises(RuntimeError):
        db.session().__enter__()  # the guard: a build cannot reach the live club
    demo.build(tmp_path / "aside.sqlite3", "en")
    assert _counts() == before
    with db.session() as s:
        assert demo.marker(s)["reset_at"] == stamp and demo.marker(s)["lang"] == "de"


def test_swap_is_atomic_for_an_open_reader(demo_env):
    _client()
    reader = db.session()
    s = reader.__enter__()
    before = s.scalar(select(func.count()).select_from(Member))
    with db.session(write=True) as w:
        w.add(Member(first_name="Extra", last_name="Person", joined_on="2026-01-01"))
    demo.replace("de")
    assert s.scalar(select(func.count()).select_from(Member)) == before
    reader.__exit__(None, None, None)
    assert _counts()["members"] == 19


def test_no_reset_while_a_job_runs(demo_env):
    _client()
    with db.session(write=True) as s:
        s.add(Job(kind="message", target_id=1, total=1, actor="test", status="running"))
    with pytest.raises(Exception, match="background"):
        demo.reset()


# --- 9 and the rest of the gate --------------------------------------------------------------------------------------

def test_bodies_are_counted_as_they_arrive(demo_env):
    c = _client()

    def chunks():
        for _ in range(30):
            yield b"x" * 100_000

    r = c.post("/api/v1/members", content=chunks(), headers={"Content-Type": "application/json"})
    assert r.status_code == 413 and r.json()["code"] == "demo_too_large"
    assert r.headers["referrer-policy"] == "no-referrer"  # the gate sits inside SecurityHeaders
    assert c.get("/api/v1/public/demo").headers["x-vereinsheim-demo-reset"]


def test_writes_are_throttled_per_address(demo_env, monkeypatch):
    # The clock stands still, so a slow machine cannot refill tokens between the requests (this test was flaky).
    monkeypatch.setattr(demogate.time, "monotonic", lambda: 1000.0)
    c = _client()
    codes = [c.patch("/api/v1/me", json={"language": "de"}).status_code for _ in range(demogate.BURST + 5)]
    assert codes.count(429) == 5 and codes[0] == 200


def test_nothing_leaves_the_server(demo_env, monkeypatch, tmp_path):
    from app import backupgit, stalwart

    c = _client()

    def no_way_out(*_a):
        raise AssertionError("nothing may be sent in the demo")

    monkeypatch.setattr(outbox, "smtp_connect", no_way_out)
    monkeypatch.setattr(outbox, "http_post", no_way_out)
    sent = c.post("/api/v1/messages", json={"audience": {"kind": "club"}, "route": "email", "kind": "duty",
                                            "subject": "Test", "body": "Hello"})
    assert sent.status_code == 200, sent.text
    assert {r["status"] for r in sent.json()["recipients"]} == {"demo"}
    test = c.post("/api/v1/messages/settings/test", json={"channel": "email", "to": "x@example.org"})
    assert test.status_code == 409 and test.json()["code"] == "demo_not_sent"
    with pytest.raises(stalwart.MailServerError) as caught:
        stalwart.Client("http://mail:8080", "vh", "x").call([("Core/echo", {})])
    assert caught.value.code == "demo_blocked"
    target = backupgit.Target(url="https://git.example.org/club/backups.git", branch="main", auth="https")
    with pytest.raises(backupgit.RepoError) as refused:
        backupgit.test(target, tmp_path)
    assert refused.value.code == "demo_blocked"
    # behind that: no connection, datagram, name lookup or other program at all
    with pytest.raises(demoguard.Blocked):
        socket.create_connection(("192.0.2.1", 25), timeout=1)
    with pytest.raises(demoguard.Blocked):
        socket.getaddrinfo("smtp.example.org", 25)
    with pytest.raises(demoguard.Blocked):
        socket.gethostbyname("smtp.example.org")
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp, pytest.raises(demoguard.Blocked):
        udp.sendto(b"x", ("192.0.2.1", 53))
    import subprocess

    with pytest.raises(demoguard.Blocked):
        subprocess.run(["true"], check=False)  # noqa: S607


def test_the_demo_board_has_every_role_and_the_mail_addresses(demo_env):
    c = _client()
    assert set(c.get("/api/v1/me").json()["roles"]) >= {"board", "treasurer", "members", "messages", "backup"}
    assert c.get("/api/v1/mail/addresses").json()["items"]


def test_the_first_reset_catches_up_after_a_missed_one(demo_env):
    now = datetime(2026, 12, 21, 9, 0, tzinfo=UTC)
    assert demo.first_due(now - timedelta(days=2), now) <= now  # the server slept through a reset
    assert demo.first_due(now - timedelta(minutes=5), now) > now
    assert demo.first_due(None, now) == now


def test_admin_nets_open_to_all_only_for_the_demo(monkeypatch):
    monkeypatch.setenv("VH_ADMIN_NETS", "0.0.0.0/0,::/0")
    with pytest.raises(config.ConfigError):
        config.load()
    monkeypatch.setenv("VH_DEMO", "1")
    monkeypatch.setenv("VH_BACKUP_DIR", "/mnt/nas")
    cfg = config.load()
    assert cfg.demo and cfg.backup_dir_env is None  # the demo never writes to a club's NAS


def test_without_demo_the_administration_needs_a_sign_in(client):
    assert client.get("/api/v1/me").status_code == 401
    assert client.get("/api/v1/public/club/look").json()["demo"] is False


# --- review findings without a test of their own above ----------------------------------------------------------------

ROOT = __import__("pathlib").Path(__file__).resolve().parents[2]


def test_the_demo_stack_keeps_to_its_own_settings_and_network():
    """Finding 3 (settings file) and 6 (no way out): read as text, the tests run without a YAML parser."""
    compose = (ROOT / "compose.demo.yaml").read_text()
    assert "name: vereinsheim-demo" in compose
    assert compose.count("path: .env.demo") == 2  # app and Caddy read the demo's file
    app_env = compose.split("    environment:\n", 1)[1].split("    volumes:", 1)[0]
    lines = [line.strip() for line in app_env.splitlines()]
    keys = {line.split(":")[0] for line in lines if line and not line.startswith("#")}
    assert keys == {"VH_DEMO", "VH_ADMIN_NETS", "FORWARDED_ALLOW_IPS"}  # nothing overrides the file's settings
    code = "\n".join(line for line in compose.splitlines() if not line.lstrip().startswith("#"))
    assert "VH_DEMO_LANG" not in code and "VH_SITE:" not in code
    app = compose.split("\n  app:\n", 1)[1].split("\n  caddy:\n", 1)[0]
    assert "internal: true" in compose and "      edge:\n" in app and "outside" not in app
    for page in ("docs/ops/demo.md", "docs/de/ops/demo.md", "compose.demo.yaml", "backend/app/demo/__main__.py"):
        for line in (ROOT / page).read_text().splitlines():
            if "docker compose" in line and "compose.demo.yaml" in line:
                assert "--env-file .env.demo" in line, f"{page}: {line}"


def test_caddy_of_the_demo_sends_hsts_only_for_a_real_domain_and_noindex():
    """Finding 11."""
    caddy = (ROOT / "caddy" / "Caddyfile.demo").read_text()
    site = caddy.split("{$VH_SITE} {", 1)[1]
    assert "import hsts-{$VH_HSTS:off}" in site and "Strict-Transport-Security" not in site
    assert 'X-Robots-Tag "noindex"' in site


def test_the_seed_data_is_clearly_invented(tmp_path):
    """Finding 12: invented bank code, the creditor's account apart from the members', clear puns."""
    assert all(x[4:12] == "00000000" and iban.problem(x) is None for x in demoguard.TEST_IBANS)
    demo.build(tmp_path / "club.sqlite3", "de")
    engine = db.make_engine(tmp_path / "club.sqlite3")
    with db.session_for(engine) as s:
        members = {crypto.decrypt(m.iban_enc) for m in s.scalars(select(Member).where(Member.iban_enc != ""))}
        fee = json.loads(s.get(Setting, "fees").value)
    engine.dispose()
    assert fee["creditor_iban"] not in members
    names = json.dumps(demo.CLUB, ensure_ascii=False) + json.dumps(demo.APPLICANTS, ensure_ascii=False)
    assert "Neele" not in names and "Petra Zinn" not in names


def test_the_web_app_uses_no_private_parts_of_the_api():
    """Finding 14."""
    for name in ("main.py", "demogate.py"):
        source = (ROOT / "backend" / "app" / name).read_text()
        assert "api._error" not in source and "import _error" not in source


def test_the_old_clubs_backup_job_is_forgotten(demo_env):
    """Finding 2: the backup page shows nothing of the club before the reset."""
    from app import backup

    _client()
    backup._JOB = backup.Job(kind="backup", ok=True, code="backup_done", finished_at="2026-12-20T03:00:00+00:00")
    demo.reset()
    assert backup.current_job().kind == "" and not backup.current_job().finished_at


# --- exports and statistics in the demo ------------------------------------------------------------------------------


def test_the_demo_has_group_history_for_the_statistics(demo_env):
    from app.models import MemberGroup

    c = _client()
    with db.session() as s:
        ended = list(s.scalars(select(MemberGroup).where(MemberGroup.until.is_not(None))))
    assert len(ended) == 5 and all(g.since <= g.until for g in ended)
    first_day = min(g.since for g in ended)
    switch = max(g.until for g in ended)
    early = c.get("/api/v1/statistics", params={"as_of": first_day}).json()
    now = c.get("/api/v1/statistics").json()
    groups_early = {g["key"]: g["count"] for g in early["by_group"]}
    groups_now = {g["key"]: g["count"] for g in now["by_group"]}
    assert groups_early != groups_now and early["years"] and switch < date.today().isoformat()
    member = next(m for m in c.get("/api/v1/members", params={"limit": 100}).json()["items"]
                  if m["first_name"] in ("Toni", "Toby"))
    rows = c.get(f"/api/v1/members/{member['id']}").json()["groups"]
    assert [r["current"] for r in rows].count(False) == 1 and [r["current"] for r in rows].count(True) == 1


def test_exports_work_in_the_demo_and_go_with_a_reset(demo_env):
    from app import worker

    c = _client()
    data = config.settings().data_dir
    job = c.post("/api/v1/exports", json={"columns": ["last_name", "iban"], "format": "xlsx"}).json()
    assert worker.wait(10)
    assert c.get(f"/api/v1/jobs/{job['id']}").json()["status"] == "done"
    temporary = data / "files" / ".temporary"
    files = [p for p in temporary.iterdir() if p.is_file()]
    assert len(files) == 1
    demo._size_cache.clear()
    size = files[0].stat().st_size
    before = demo.data_size()
    files[0].unlink()  # the quota counts the hidden folder too
    demo._size_cache.clear()
    assert demo.data_size() == before - size
    # a second export waits unfetched; a reset clears it
    c.post("/api/v1/exports", json={"columns": ["last_name"], "format": "csv"})
    assert worker.wait(10)
    assert any(temporary.iterdir())
    demo.reset()
    assert not temporary.exists() or not any(p.is_file() for p in temporary.rglob("*"))
    assert c.get("/api/v1/exports/mine").json()["items"] == []


# --- the website of the demo club -------------------------------------------------------------------------------------

@pytest.mark.parametrize("lang", ["de", "en"])
def test_the_demo_club_has_a_website(demo_env, lang, monkeypatch):
    monkeypatch.setenv("VH_DEMO_LANG", lang)
    config.settings.cache_clear()
    c = _client()
    public = {"X-Vereinsheim-Site": "public"}
    site = c.get("/api/v1/public/homepage/site", headers=public).json()
    assert site["layout"] == "classic" and site["calendar_path"] and site["blog_path"]
    menu = {m["title"]: [x["title"] for x in m["children"]] for m in site["menu"]}
    club, board = ("Verein", "Vorstand") if lang == "de" else ("Club", "Board")
    assert menu[club] == [board]
    departments = c.get("/api/v1/homepage/structure").json()["departments"]
    assert {d["name"] for d in departments} <= set(menu)
    home = c.get("/api/v1/public/homepage/resolve", params={"path": ""}, headers=public).json()["home"]
    assert home["hero"] is not None and len(home["events"]) == 3 and len(home["posts"]) == 2
    assert sum(1 for p in home["posts"] if p["cover"]) == 1  # one post with a photo, one without
    photos = c.get("/api/v1/homepage/photos").json()["items"]
    assert photos and all(p["no_people"] and not p["tags"] and p["public"] for p in photos)
    cal = c.get("/api/v1/public/homepage/resolve", params={"path": site["calendar_path"]}, headers=public).json()
    assert cal["page"]["kind"] == "calendar"
    assert len(c.get("/api/v1/homepage/coaches").json()["items"]) == 1  # seeded; no new ones (next test)


def test_the_demo_website_keeps_its_identity_and_makes_no_links(demo_env):
    c = _client()
    member_id = c.get("/api/v1/homepage/coaches").json()["items"][0]["member_id"]
    r = c.post("/api/v1/coaches", json={"member_id": member_id})
    assert r.status_code == 403 and r.json()["code"] == "demo_blocked"
    for field, value in (("custom_css", "h1 { color: red }"), ("hero_title", "Bank login"),
                         ("hero_text", "x"), ("description", "x")):
        r = c.patch("/api/v1/homepage/design", json={field: value})
        assert r.status_code == 403 and r.json()["code"] == "demo_blocked", field
    assert c.patch("/api/v1/homepage/design", json={"layout": "magazine", "heading_font": "lora"}).status_code == 200
    assert c.post("/api/v1/homepage/pages", json={"title": "Trial page"}).status_code == 200


def test_the_demo_has_attendance_and_makes_no_coach_links(demo_env):
    c = _client()
    plan = c.get("/api/v1/attendance/schedules").json()["items"]
    assert len({s["group_id"] for s in plan}) == 5
    stats = c.get("/api/v1/attendance/statistics", params={"year": plan[0]["valid_from"][:4]}).json()
    links = c.get("/api/v1/coaches").json()["items"]
    assert any(r["link"] for r in links)  # seeded
    assert c.get("/api/v1/attendance/settings").json()["contact_ok"]
    r = c.post("/api/v1/coaches", json={"member_id": links[0]["member_id"]})
    assert r.status_code == 403 and r.json()["code"] == "demo_blocked"
    from app.dates import today

    month = c.get("/api/v1/attendance/month", params={"group_id": plan[0]["group_id"],
                                                     "month": today().strftime("%Y-%m")}).json()
    held = sum(r["present"] + r["excused"] + r["absent"] for r in month["rows"])
    assert held > 0 or today().day <= 7 or stats["groups"]


def test_demo_has_payments_and_a_sample_statement_that_fits(demo_env):
    """Payment status in the demo: most debits collected, one returned with its fee, a cash payment with a receipt,
    a transfer paid in full and one in part; the sample statement matches the open claims."""
    import base64

    from app import worker

    c = _client()
    page = c.get("/api/v1/payments/claims", params={"state": "all"}).json()
    states = [x["state"] for x in page["items"]]
    assert states.count("returned") == 1 and "paid" in states and "part" in states
    assert c.get("/api/v1/payments/further").json()["items"][0]["kind"] == "return_fee"
    cash = next(x for x in page["items"] if x["method"] == "cash" and x["state"] == "paid")
    entry = c.get(f"/api/v1/payments/claims/{cash['item_id']}").json()["entries"][0]
    assert entry["receipt_no"] == 1
    assert c.get(f"/api/v1/payments/entries/{entry['id']}/receipt").content.startswith(b"%PDF")
    sample = c.get("/api/v1/payments/imports/sample")
    assert sample.status_code == 200 and b"camt.053.001.08" in sample.content
    r = c.post("/api/v1/payments/imports", json={"file_name": "sample.xml",
                                                 "data": base64.b64encode(sample.content).decode()})
    assert r.status_code == 200, r.text
    assert worker.wait(20)
    rows = c.get(f"/api/v1/payments/imports/{r.json()['id']}").json()["rows"]
    assert {x["kind"] for x in rows} == {"credit", "return", "debit"}
    assert sum(1 for x in rows if x["suggested"]) >= 2  # by reference and the return by end-to-end id


def test_the_demo_has_competitions_with_personal_bests(demo_env):
    c = _client()
    assert c.get("/api/v1/public/club/modules").json()["competitions"]
    seasons = c.get("/api/v1/competitions/seasons").json()["seasons"]
    events = [e for s in seasons for e in c.get("/api/v1/competitions/events", params={"season": s}).json()["items"]]
    assert len(events) >= 5 and any(e["medals"][0] for e in events)
    assert any(e["start_date"] > e["updated_at"][:10] for e in events)  # one coming up
    runs = sorted((e for e in events if e["kind"] == "race"), key=lambda e: e["start_date"])
    later = c.get(f"/api/v1/competitions/events/{runs[-1]['id']}").json()
    assert any(x["pb"] for x in later["items"]) and not all(x["pb"] for x in later["items"])
    assert c.get("/api/v1/competitions/records").json()["items"]
    assert c.get("/api/v1/competitions/settings").json()["results_ok"]


def test_the_demo_has_a_training_plan_with_feedback(demo_env):
    from datetime import timedelta

    from app.dates import today

    c = _client()
    assert c.get("/api/v1/public/club/modules").json()["training"]
    exercises = c.get("/api/v1/training/exercises").json()["items"]
    assert len(exercises) >= 15 and len({e["department_name"] for e in exercises}) >= 3
    t = today()
    rows = c.get("/api/v1/training/sessions", params={"first": (t - timedelta(days=13)).isoformat(),
                                                      "last": (t + timedelta(days=7)).isoformat()}).json()["items"]
    planned = [r for r in rows if r["plan"]]
    assert planned and any(r["plan"]["reported"] for r in planned) and any(r["day"] > t.isoformat() for r in planned)
    assert c.get("/api/v1/training/templates").json()["items"]
    assert any(x["kind"] == "meso" for x in c.get("/api/v1/training/cycles").json()["items"])
    stats = c.get("/api/v1/training/statistics").json()
    assert stats["reported"] and stats["categories"] and any(m["answers"] for m in stats["months"])
    answered = [c.get(f"/api/v1/training/plans/{r['plan']['id']}").json()["answers"] for r in planned]
    assert any(a["shown"] and a["comments"] for a in answered)


def test_the_demo_has_donations_and_a_collective_receipt(demo_env):
    c = _client()
    assert c.get("/api/v1/public/club/modules").json()["donations"]
    settings = c.get("/api/v1/donations/settings").json()
    assert settings["can_issue"] and not settings["missing"]
    kinds = {d["kind"] for d in c.get("/api/v1/donations").json()["items"]}
    assert kinds == {"money", "in_kind", "expense"}
    receipts = c.get("/api/v1/donations/receipts").json()["items"]
    assert [r["kind"] for r in receipts] == ["collective"] and len(receipts[0]["lines"]) == 3
    assert c.get(f"/api/v1/donations/receipts/{receipts[0]['id']}/file").status_code == 200


def test_the_demo_has_a_summer_festival_and_an_anniversary(demo_env):
    c = _client()
    modules = c.get("/api/v1/public/club/modules").json()
    assert modules["workhours"] and modules["honours"]
    tasks = c.get("/api/v1/workhours/tasks").json()["items"]
    fest = next(t for t in tasks if len(t["slots"]) == 5)
    assert 0 < fest["signed"] < fest["needed"] and fest["waiting"] == 1  # the grill is full, one waits
    from app.dates import today

    year = today().year
    hours = c.get("/api/v1/workhours/bookings", params={"year": year}).json()
    assert hours["total"] > 0 and any(b["state"] == "proposed" for b in hours["items"])
    due = c.get("/api/v1/honours/due", params={"year": year}).json()["items"]
    assert any(d["honour_id"] for d in due) and any(not d["honour_id"] and d["years"] == 40 for d in due)


def test_the_demo_has_assemblies_with_signed_minutes_and_invitations(demo_env):
    c = _client()
    assert c.get("/api/v1/public/club/modules").json()["assembly"]
    bodies = c.get("/api/v1/assembly/bodies").json()
    board = next(b for b in bodies["items"] if b["kind"] == "board")
    assert len(board["offices"]) >= 5 and all(o["holders"] for o in board["offices"])
    assert bodies["expiring"]  # the deputy's term ends soon
    meetings = c.get("/api/v1/assembly/meetings").json()["items"]
    past = next(m for m in meetings if m["locked"])
    full = c.get(f"/api/v1/assembly/meetings/{past['id']}").json()
    assert full["chair_signed"] and full["taker_signed"] and full["present_votes"] > 0
    assert any(i["kind"] == "election" and i["applied_at"] for i in full["items"])
    assert c.get(f"/api/v1/assembly/meetings/{past['id']}/minutes.pdf").content.startswith(b"%PDF")
    coming = next(m for m in meetings if not m["locked"])
    assert coming["status"] == "invited" and not coming["late"]
    assert c.get(f"/api/v1/assembly/meetings/{coming['id']}").json()["motions"]


def test_the_demo_has_halls_with_bookings_inventory_and_keys(demo_env):
    c = _client()
    assert c.get("/api/v1/public/club/modules").json()["facilities"]
    halls = c.get("/api/v1/facilities").json()["items"]
    hall = next(f for f in halls if f["parent_id"] is None and f["kind"] == "hall")
    assert len([f for f in halls if f["parent_id"] == hall["id"]]) == 4  # three thirds and two of them together
    rows = c.get("/api/v1/facilities/schedules").json()["items"]
    assert rows and all(r["facility_id"] or r["matched_id"] for r in rows)  # the plan's places are facilities
    today = date.today()
    week = c.get("/api/v1/facilities/occupancy", params={"first": today.isoformat(),
                                                         "last": (today + timedelta(days=13)).isoformat()}).json()
    kinds = {x["kind"] for x in week["slots"]}
    assert {"training", "booking"} <= kinds
    assert any(x["booking_kind"] == "match" for x in week["slots"])
    notices = c.get("/api/v1/facilities/notices").json()
    assert notices["requests"] == 1 and notices["overdue"] == 1
    keys = c.get("/api/v1/facilities/keys").json()["items"]
    assert {k["state"] for k in keys} == {"issued", "available", "lost"}
    assert any(i["lent"] for i in c.get("/api/v1/facilities/items").json()["items"])


def test_the_demo_has_qualifications_with_an_expiring_licence_and_a_certificate_due(demo_env):
    c = _client()
    assert c.get("/api/v1/public/club/modules").json()["qualifications"]
    people = c.get("/api/v1/qualifications/overview").json()["people"]
    states = [r["state"] for p in people for r in p["records"]]
    assert "due" in states and "valid" in states and "expired" in states
    proofs = [p["proof"]["state"] for p in people if p["proof"]]
    assert "due" in proofs and "valid" in proofs and "missing" in proofs


def test_the_demo_opens_the_members_area_as_one_of_its_parents(demo_env):
    c = make_client(headers={"X-Vereinsheim": "1", "X-Vereinsheim-Site": "public"})
    assert c.get("/api/v1/public/my/options").json() == {"login": False, "mail": False, "demo": True}
    assert c.post("/api/v1/public/my/demo", json={}).status_code == 200
    start = c.get("/api/v1/public/my/start").json()
    assert start["people"][0]["me"] and len(start["people"]) > 1 and not start["can_login"]
    r = c.put("/api/v1/public/my/access", json={"login": "x", "new_password": "long enough pass"})
    assert r.status_code == 409 and r.json()["code"] == "ma_login_off"


def test_the_demo_parent_has_trainings_results_and_the_sports_badge(demo_env):
    """The members' area of the demo shows every page with something on it."""
    c = _client()
    c.headers["X-Vereinsheim-Site"] = "public"
    assert c.post("/api/v1/public/my/demo").status_code == 200
    parts = c.get("/api/v1/public/my/start").json()["parts"]
    assert {"attendance", "competitions", "badges"} <= set(parts)
    child = parts["badges"][0]
    training = c.get(f"/api/v1/public/my/attendance/{child}").json()
    assert any(x["absent"] for x in training["coming"])
    assert any(x["plan_id"] for x in [*training["coming"], *training["past"]])
    assert len(c.get(f"/api/v1/public/my/competitions/{child}").json()["results"]) >= 2
