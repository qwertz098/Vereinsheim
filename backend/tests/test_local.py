"""The desktop app (app/local.py, app/desktop.py): who gets in, the optional password, what needs a server,
the data key that travels in the backup, and the process itself."""

import json
import re
import subprocess
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from http.cookiejar import CookieJar
from pathlib import Path, PureWindowsPath

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import backup, backupfile, config, crypto, db, filestore, keyrotation, local, localdata, migrations, modules
from app.models import AdminUser, Member
from tests.conftest import ADMIN, make_client

KEY = "a backup key for tests"
IBAN = "DE02120300000000202051"


@pytest.fixture
def desktop(monkeypatch) -> TestClient:
    for name in ("VH_DEV", "VH_DATA_KEY", "VH_ADMIN_LOGIN", "VH_ADMIN_PASSWORD"):
        monkeypatch.delenv(name)
    monkeypatch.setenv("VH_LOCAL", "1")
    config.settings.cache_clear()
    from app.main import create_app

    c = TestClient(create_app(), client=("127.0.0.1", 50000), base_url="http://127.0.0.1:8766")
    c.headers["X-Vereinsheim"] = "1"
    return c


@pytest.fixture
def window(desktop) -> TestClient:
    """The app's window, let in with its ticket."""
    r = desktop.get(local.OPEN_PATH, params={"ticket": local.new_ticket()}, follow_redirects=False)
    assert (r.status_code, r.headers["location"]) == (303, "/admin/guides")  # an empty club
    return desktop


def test_the_window_gets_in_with_its_ticket_once_and_may_do_everything(desktop):
    assert desktop.get("/api/v1/me").status_code == 401  # another program or user of the computer
    ticket = local.new_ticket()
    desktop.get(local.OPEN_PATH, params={"ticket": ticket}, follow_redirects=False)
    me = desktop.get("/api/v1/me").json()
    assert me["login"] == local.LOGIN
    assert {"club", "backup", "members.delete", "bank"} <= set(me["rights"])
    desktop.cookies.clear()
    desktop.get(local.OPEN_PATH, params={"ticket": ticket}, follow_redirects=False)  # used
    assert desktop.get("/api/v1/me").status_code == 401


def test_an_old_or_made_up_ticket_gives_nothing(desktop, monkeypatch):
    monkeypatch.setattr(local, "TICKET_SECONDS", -1)
    assert local.redeem(local.new_ticket()) is None
    assert local.redeem("made up") is None


def test_writes_need_the_header_of_the_web_app(window):
    del window.headers["X-Vereinsheim"]
    assert window.patch("/api/v1/club/modules", json={"fees": False}).status_code == 403


def test_another_host_name_gets_nothing(window):
    """DNS rebinding: a web page whose name points at 127.0.0.1."""
    assert window.get("/api/v1/me", headers={"Host": "evil.example:8766"}).status_code == 404
    assert window.get("/health", headers={"Host": "localhost:8766"}).status_code == 200


def test_password_on_change_and_off(window):
    put = lambda **body: window.put("/api/v1/local/password", json=body)  # noqa: E731
    assert window.get("/api/v1/local").json()["password"] is False
    assert put(new_password="short").status_code == 400
    assert put(new_password="correct horse").json()["password"] is True
    assert put(new_password="another horse").status_code == 400  # needs the current one
    assert put(current_password="wrong").status_code == 400

    window.cookies.clear()  # the app is opened again: the ticket alone is not enough
    window.get(local.OPEN_PATH, params={"ticket": local.new_ticket()}, follow_redirects=False)
    assert window.get("/api/v1/me").status_code == 401
    login = lambda pw: window.post("/api/v1/auth/login", json={"login": "local", "password": pw})  # noqa: E731
    assert login("wrong").status_code == 401
    assert login("correct horse").status_code == 200
    assert window.get("/api/v1/me").status_code == 200
    assert put(current_password="correct horse").json()["password"] is False


def test_without_a_password_nobody_signs_in_with_one(desktop):
    assert desktop.get("/api/v1/auth/setup").json() == {"needs_setup": False, "reopen": True}
    r = desktop.post("/api/v1/auth/login", json={"login": "local", "password": localdata.NO_PASSWORD})
    assert r.status_code == 401


def test_a_damaged_password_file_does_not_open_the_app(desktop):
    (config.settings().data_dir / localdata.PASSWORD_FILE).write_text("{")
    with pytest.raises(ValueError):
        local.redeem(local.new_ticket())


def test_signing_out_ends_the_session(window):
    assert window.post("/api/v1/auth/logout").status_code == 200
    assert not local._SESSIONS or window.get("/api/v1/me").status_code == 401


def test_what_needs_a_server_is_off_and_makes_no_links(window):
    wanted = dict.fromkeys(["portal", "homepage", "mail", "memberarea", "fees"], True)
    on = window.patch("/api/v1/club/modules", json=wanted).json()
    assert (on["portal"], on["homepage"], on["mail"], on["memberarea"], on["fees"]) == (False,) * 4 + (True,)
    look = window.get("/api/v1/public/club/look").json()
    assert look["local"] is True and look["public_url"] == ""
    mid = window.post("/api/v1/members", json={"first_name": "Eva", "last_name": "Kern",
                                              "joined_on": "2026-01-01"}).json()["id"]
    r = window.post("/api/v1/consents/links", json={"member_ids": [mid]})
    assert (r.status_code, r.json()["code"]) == (409, "needs_server")


def test_an_empty_club_starts_with_the_guided_procedures(window):
    where = lambda: window.get(local.OPEN_PATH, params={"ticket": local.new_ticket()},  # noqa: E731
                               follow_redirects=False).headers["location"]
    assert where() == "/admin/guides"
    assert window.post("/api/v1/guides", json={"kind": "setup"}).status_code == 200
    assert where() == "/admin"
    assert window.get(local.OPEN_PATH, params={"ticket": "made up"}, follow_redirects=False).headers["location"] \
        == "/admin"


def test_an_empty_club_starts_there_with_a_password_too(window):
    assert window.put("/api/v1/local/password", json={"new_password": "correct horse"}).status_code == 200
    where = lambda t: window.get(local.OPEN_PATH, params={"ticket": t},  # noqa: E731
                                 follow_redirects=False).headers["location"]
    window.cookies.clear()
    assert where(local.new_ticket()) == "/admin/guides"  # the sign-in stands before it and leads there
    assert window.get("/api/v1/me").status_code == 401
    with db.session(write=True) as s:
        s.add(Member(first_name="Eva", last_name="Kern", joined_on="2026-01-01"))
    assert where(local.new_ticket()) == "/admin"


def test_the_set_up_file_leaves_out_what_only_a_server_has(window):
    from app.setup_prompt import PROMPTS

    text = json.dumps({"format": "vereinsheim-setup", "version": 1, "club": {"short_name": "TSV"},
                       "modules": {"portal": True, "homepage": False, "attendance": True},
                       "terms": {"imprint_url": "https://tsv.example/impressum"}})
    for way in ("preview", "apply"):
        got = window.post(f"/api/v1/setup/{way}", json={"text": text}).json()
        assert [p["path"] for p in got["problems"]] == ["modules.portal", "terms"], got
        assert all("server" in p["text"] for p in got["problems"])
        assert {x["section"] for x in got["steps"]} == {"club", "modules"}
        assert next(x for x in got["steps"] if x["section"] == "modules")["after"].keys() <= {"attendance"}
    schema = window.get("/api/v1/setup/schema").json()
    assert "terms" not in schema["properties"] and "TermsPart" not in schema["$defs"]
    assert "portal" not in json.dumps(schema)
    for lang in ("de", "en"):
        prompt = window.get("/api/v1/setup/prompt", params={"lang": lang}).json()["text"]
        assert not re.search(r"portal|reads and publishes|veröffentlicht sie|terms_url|imprint_url|\"terms\"", prompt)
        assert len(PROMPTS[lang]) - len(prompt) > 250
        example = prompt[prompt.rindex('{\n  "format"'):]
        assert json.loads(example[:example.rindex("}") + 1])["letterhead"]


def test_the_procedures_have_no_steps_for_a_server(window):
    """Kristian, 2026-12-22: „Der ganze online Kram ist ja eher nix für die Desktop App“."""
    window.patch("/api/v1/club/modules", json={m: True for m in ("attendance", "coachpay", "workhours", "facilities",
                                                                 "qualifications", "training", "competitions")})
    group = window.post("/api/v1/groups", json={"name": "Kinder", "department_id": window.post(
        "/api/v1/departments", json={"name": "Turnen"}).json()["id"]}).json()["id"]
    old, new = (window.post("/api/v1/members", json={
        "first_name": name, "last_name": "Kern", "joined_on": "2020-01-01", "birth_date": "1980-01-01",
        "groups": [{"group_id": group, "role": "coach", "since": "2020-01-01"}]}).json()["id"] for name in "AB")
    for body in ({"kind": "setup"}, {"kind": "coach_new", "joining": [new]},
                 {"kind": "coach_change", "leaving": [old], "joining": [new]},
                 {"kind": "board_change", "leaving": [old], "joining": [new]}):
        run = window.post("/api/v1/guides", json=body)
        assert run.status_code == 200, run.text
        found = {x["key"]: x for x in run.json()["steps"]}
        assert len(found) > 4 and not found.keys() & {"accounts", "link", "old_link", "mail"}
        if "legal" in found:  # no public pages, so no imprint is asked for
            assert "mprint" not in found["legal"]["detail"] and found["legal"]["detail"]


def test_only_texts_the_desktop_app_uses_can_be_replaced(window):
    assert {x["group"] for x in window.get("/api/v1/club/texts").json()["items"]} == {"mail", "pdf"}


def test_only_cancellations_are_confirmed_by_themselves(window):
    """Sign-ups and consent requests need the site; their switches and texts are not there (automails.offered)."""
    from app import automails

    url = "/api/v1/messages/automatic"
    assert window.patch("/api/v1/club/modules", json={"messages": True}).status_code == 200
    r = window.patch("/api/v1/messages/settings", json={"smtp_host": "localhost", "sender_address": "c@example.org"})
    assert r.status_code == 200, r.text
    for kind in ("join", "consents"):
        assert window.patch(url, json={kind: True}).json()["code"] == "needs_server"
    state = window.patch(url, json={"cancellation": True}).json()
    assert state["cancellation"] and state["email_ready"] and not state["links_ready"]
    with db.session() as s:
        assert [k for k in automails.KINDS if automails.on(s, k)] == ["cancellation"]
    codes = {x["code"] for x in window.get("/api/v1/club/texts").json()["items"]}
    assert "auto_cancelled" in codes and not [c for c in codes if c.startswith(("auto_join", "auto_consent"))]


def test_the_desktop_commands_do_nothing_on_a_server(admin):
    assert admin.get("/api/v1/local").json() == {"password": False, "data_dir": ""}
    assert admin.put("/api/v1/local/password", json={"new_password": "correct horse"}).status_code == 404
    assert admin.get(local.OPEN_PATH, params={"ticket": local.new_ticket()}).status_code == 404


def test_local_and_demo_exclude_each_other(monkeypatch):
    monkeypatch.setenv("VH_LOCAL", "1")
    monkeypatch.setenv("VH_DEMO", "1")
    with pytest.raises(config.ConfigError):
        config.load()


# --- the data key -----------------------------------------------------------------------------------------------------

def test_the_key_is_made_once_and_never_replaced(tmp_path):
    database = tmp_path / "x.sqlite3"
    first = localdata.keys(tmp_path, database)
    database.touch()
    assert localdata.keys(tmp_path, database) == first
    (tmp_path / localdata.KEY_FILE).unlink()
    with pytest.raises(localdata.KeyMissing):  # a new key could not read the bank data
        localdata.keys(tmp_path, database)
    if sys.platform != "win32":
        localdata.write_private(tmp_path / localdata.KEY_FILE, "k")
        assert (tmp_path / localdata.KEY_FILE).stat().st_mode & 0o077 == 0


def desktop_backup(window, tmp_path: Path) -> Path:
    """A member with an IBAN on the desktop, and the encrypted backup of it."""
    r = window.post("/api/v1/members", json={"first_name": "Eva", "last_name": "Kern", "iban": IBAN,
                                            "account_holder": "Eva Kern",
                                            "joined_on": "2026-01-01"})
    assert r.status_code == 200, r.text
    path = tmp_path / "desktop.vhbak"
    manifest = backup.write_backup(path, KEY)
    assert manifest.data_key == ",".join(config.settings().data_keys)
    return path


def iban_of_eva() -> str:
    with db.session() as s:
        return crypto.decrypt(s.query(Member).filter(Member.first_name == "Eva").one().iban_enc)


def test_only_encrypted_backups_of_the_desktop_hold_the_key(window, tmp_path, monkeypatch):
    assert backup.write_backup(tmp_path / "plain.tar.gz", None).data_key == ""
    monkeypatch.delenv("VH_LOCAL")
    monkeypatch.setenv("VH_DATA_KEY", Fernet.generate_key().decode())
    config.settings.cache_clear()
    assert backup.write_backup(tmp_path / "server.vhbak", KEY).data_key == ""


def test_a_new_computer_reads_the_bank_data_of_the_old_one(window, tmp_path, monkeypatch):
    path = desktop_backup(window, tmp_path)
    monkeypatch.setenv("VH_DATA_DIR", str(tmp_path / "new computer"))
    config.settings.cache_clear()
    db.open_db(config.settings().db_path)
    own = config.settings().data_keys
    assert backup.test_restore(path, KEY)["ok"]
    done = backup.restore(path, KEY, KEY)
    assert done.data_key_fits is True
    assert iban_of_eva() == IBAN
    assert config.settings().data_keys[0] == own[0]
    assert len(localdata.read_keys(config.settings().data_dir)) == 2


def test_a_server_takes_a_desktop_backup_with_its_own_key(window, tmp_path, monkeypatch):
    path = desktop_backup(window, tmp_path)
    monkeypatch.delenv("VH_LOCAL")
    monkeypatch.setenv("VH_DEV", "1")
    monkeypatch.setenv("VH_DATA_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("VH_DATA_DIR", str(tmp_path / "server"))
    monkeypatch.setenv("VH_ADMIN_LOGIN", ADMIN["login"])
    monkeypatch.setenv("VH_ADMIN_PASSWORD", ADMIN["password"])
    config.settings.cache_clear()
    server = make_client()
    server.headers["X-Vereinsheim"] = "1"
    server.post("/api/v1/auth/login", json=ADMIN)
    cookie = server.cookies["vh_session"]
    from app.auth import token_hash

    done = backup.restore(path, KEY, KEY, keep_session=token_hash(cookie))
    assert done.data_key_fits is True and done.session_kept
    assert iban_of_eva() == IBAN  # encrypted with the server's own key now
    # the desktop's account has no password: the person who restored keeps their own, else nobody could sign in
    assert server.get("/api/v1/me").json()["login"] == ADMIN["login"]


def test_a_value_no_key_can_read_does_not_cost_the_others(window, tmp_path, monkeypatch):
    """Review 1: the server's rotation of a desktop backup stopped at one unreadable value after the swap, and every
    IBAN was lost. The unpacked copy is rotated now, before anything is replaced; what no key reads stays as it is."""
    foreign = Fernet(Fernet.generate_key()).encrypt(b"x").decode()
    with db.session(write=True) as s:
        s.execute(text("INSERT INTO setting (key, value) VALUES ('foreign', :v)"),
                  {"v": json.dumps({"a_enc": foreign})})
    path = desktop_backup(window, tmp_path)
    monkeypatch.delenv("VH_LOCAL")
    monkeypatch.setenv("VH_DEV", "1")
    monkeypatch.setenv("VH_DATA_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("VH_DATA_DIR", str(tmp_path / "server"))
    config.settings.cache_clear()
    db.open_db(config.settings().db_path)
    assert backup.restore(path, KEY, KEY).data_key_fits is True
    assert iban_of_eva() == IBAN
    with db.session() as s:
        kept = json.loads(s.execute(text("SELECT value FROM setting WHERE key = 'foreign'")).scalar_one())
    assert kept == {"a_enc": foreign}


def test_a_restore_that_cannot_take_the_key_changes_nothing(window, tmp_path, monkeypatch):
    path = desktop_backup(window, tmp_path)
    monkeypatch.setenv("VH_DATA_DIR", str(tmp_path / "new computer"))
    config.settings.cache_clear()
    db.open_db(config.settings().db_path)
    monkeypatch.setattr(localdata, "add_keys", lambda *a: (_ for _ in ()).throw(OSError("disk full")))
    with pytest.raises(OSError, match="disk full"):
        backup.restore(path, KEY, KEY)
    with db.session() as s:
        assert s.query(Member).count() == 0


@pytest.mark.parametrize("copied", [False, True])
def test_a_restore_cut_off_between_files_and_database_is_put_right(window, copied):
    """Review 4: the file folder that has what the database names wins; `copied`: the database came through."""
    data = config.settings().data_dir
    with db.session(write=True) as s:
        row = filestore.store().save(s, "a.pdf", "application/pdf", b"x", owner="test")
    files, before = data / "files", data / ".files-before-restore-1"
    if copied:
        (before / "2020").mkdir(parents=True)
    else:
        files.rename(before)
        (files / "2020").mkdir(parents=True)
    (data / ".restore-1").mkdir()
    assert backup.finish_restore() is not copied
    assert filestore.read(row) == b"x"
    assert not list(data.glob(".files-before-restore-*")) and not list(data.glob(".restore-*"))


def set_key(c: TestClient) -> None:
    assert c.post("/api/v1/backup/key", json={"passphrase": KEY}).status_code == 200


def test_closing_backs_up_what_changed_since_the_last_backup(window):
    """Review 4: the daily backup is made when the app opens, so it does not hold the work of the day."""
    backup.on_closing()
    assert backup.backups() == []  # no backup key yet
    set_key(window)
    backup.on_closing()
    first = [b.name for b in backup.backups()]
    assert len(first) == 1
    backup.on_closing()
    assert [b.name for b in backup.backups()] == first  # nothing new
    r = window.post("/api/v1/members", json={"first_name": "Uta", "last_name": "Neu", "birth_date": "1990-01-01",
                                         "joined_on": "2026-01-01"})
    assert r.status_code == 200, r.text
    backup.on_closing()
    assert backup.read_state()["backup"]["name"] != first[0]
    assert len(backup.backups()) == 1  # one of each day stays


def test_the_hour_of_the_backup_does_not_count_on_a_desktop(window, monkeypatch):
    morning = datetime(2026, 12, 22, 1, 0, tzinfo=UTC)
    cfg = backup.BackupConfig(hour=22)
    assert backup.nightly_due(morning, cfg, {})
    assert not backup.nightly_due(morning, cfg, {"last_success_day": "2026-12-22"})
    monkeypatch.delenv("VH_LOCAL")
    monkeypatch.setenv("VH_DATA_KEY", Fernet.generate_key().decode())
    config.settings.cache_clear()
    assert not backup.nightly_due(morning, cfg, {})


def test_an_api_token_does_not_get_past_the_password(window):
    r = window.post("/api/v1/api-tokens", json={"name": "script"})
    assert r.status_code == 200, r.text
    bearer = {"Authorization": f"Bearer {r.json()['token']}"}
    window.cookies.clear()
    assert window.get("/api/v1/members", headers=bearer).status_code == 401


def test_the_session_lasts_as_long_as_the_program(desktop):
    r = desktop.get(local.OPEN_PATH, params={"ticket": local.new_ticket()}, follow_redirects=False)
    assert "max-age" not in r.headers["set-cookie"].lower()


def test_the_sign_in_page_knows_whether_there_is_a_password(window):
    assert window.get("/api/v1/auth/setup").json() == {"needs_setup": False, "reopen": True}
    window.put("/api/v1/local/password", json={"new_password": "correct horse battery"})
    assert window.get("/api/v1/auth/setup").json() == {"needs_setup": False, "reopen": False}


def test_a_hall_gets_no_calendar_link(window):
    window.patch("/api/v1/club/modules", json={"facilities": True})
    r = window.post("/api/v1/facilities", json={"name": "Halle", "kind": "hall"})
    assert r.status_code == 200, r.text
    assert window.post(f"/api/v1/facilities/{r.json()['id']}/feed").json()["code"] == "needs_server"


@pytest.mark.parametrize("lang", ["de", "de@du", "en"])
def test_the_privacy_notice_speaks_of_a_computer_not_of_a_server(window, lang):
    from app.privacy import answers, facts, texts

    with db.session() as s:
        f = facts.collect(s)
    assert f.local and not f.modules["portal"]
    f = f.model_copy(update={"modules": {k: k not in modules.SERVER_ONLY for k in modules.MODULES},
                             "backups_nightly": True, "backups": True,
                             "address_form": "du" if lang == "de@du" else "sie"})
    notice = texts.generate(f, answers.Answers(), lang[:2], date(2026, 12, 22))
    for word in ("Server", "server", "VPN", "Link", " link", "Internet setzen", "jede Nacht", "every night",
                 "Verwaltungskonten", "Administration accounts"):
        assert word not in notice, word
    assert ("Rechner des Vereins" if lang != "en" else "a computer of the club") in notice
    assert "hosting_provider" not in answers.missing(answers.Answers(), f.model_dump())
    # answers a server's backup brought along: nobody hosts a computer of the club
    hosted = answers.Answers(hosting="provider", hosting_provider="Hoster GmbH", hosting_third_country=True)
    assert "osting" not in (told := texts.generate(f, hosted, lang[:2], date(2026, 12, 22))) and "Hoster" not in told
    assert "Veröffentlichung von" not in told and "before publishing" not in told
    assert "für ihre Gruppen)" not in told and "for their groups)" not in told  # nobody but who works here sees data
    assert "und die Zuständigen" not in told and "those responsible by e-mail" not in told


def test_an_account_made_before_it_had_a_name_gets_one(desktop):
    with db.session(write=True) as s:
        s.get_one(AdminUser, local.account()).name = ""
    user = local.account()
    with db.session() as s:
        assert s.get_one(AdminUser, user).name == local.NAME
    assert local.account() == user


def test_accounts_of_a_restored_server_get_no_digest(window, monkeypatch):
    """The privacy notice names only the person themselves."""
    from app import messages
    from app.qualifications import core

    window.patch("/api/v1/club/modules", json={"qualifications": True, "messages": True})
    monkeypatch.setattr(messages, "email_ready", lambda *_: True)
    asked: list[int] = []
    monkeypatch.setattr(core, "due_items", lambda *_: [])
    monkeypatch.setattr(core, "digest_admins", lambda _s: asked.append(1) or [])
    with db.session(write=True) as s:
        core.remind(s, date(2026, 12, 22))
    assert asked == []


def test_what_was_in_force_is_said_so(window):
    """The desktop app publishes nothing, so it does not speak of it."""
    window.headers["Accept-Language"] = "de"
    run = window.post("/api/v1/guides", json={"kind": "setup"}).json()
    steps = {x["key"]: x for x in run["steps"]}
    assert "als gültig festgelegt" in json.dumps(steps["legal"], ensure_ascii=False)
    offered = len(modules.MODULES) - len(modules.SERVER_ONLY)
    assert f"von {offered}" in json.dumps(steps["modules"], ensure_ascii=False)


def test_folder_names_of_any_kind_work(tmp_path):
    """People have accounts named "Jörg #1": the data folder's path must not be read as an address."""
    folder = tmp_path / "Jörg #1 100%25?x"
    folder.mkdir()
    db.make_engine(folder / "club.sqlite3").dispose()
    backupfile.snapshot(folder / "club.sqlite3", folder / "copy.sqlite3")
    assert backupfile.check_database(folder / "copy.sqlite3")[1] == "ok"
    assert not migrations.gaps(folder / "copy.sqlite3")
    assert [p.name for p in tmp_path.iterdir()] == [folder.name]


def test_stored_paths_are_the_same_on_every_system(window, monkeypatch):
    """A backup made on Windows is restored on a server: the paths in it never hold a backslash."""
    monkeypatch.setattr(filestore, "Path", PureWindowsPath)
    monkeypatch.setattr(filestore.FolderStore, "_write", lambda *a: None)
    store = filestore.FolderStore(PureWindowsPath("C:/club/files"))
    with db.session(write=True) as s:
        row = store.save(s, "a.pdf", "application/pdf", b"x", owner="test")
        assert re.fullmatch(r"\d{4}/[0-9a-f]{32}-a\.pdf", row.location)
        s.info.clear()
        s.rollback()


def test_rotation_reaches_every_encrypted_column(admin, monkeypatch):
    """Found by name, so the coach payments' accounts and the mail server's secrets are covered too."""
    old = config.settings().data_keys[0]
    with db.session(write=True) as s:
        s.execute(text("INSERT INTO cp_run (id, period_start, period_end, currency, created_by, created_at) "
                       "VALUES (1, '2026-01-01', '2026-01-31', 'EUR', 'x', '2026-02-01')"))
        s.execute(text("INSERT INTO cp_item (run_id, name, account_enc) VALUES (1, 'Eva', :v)"),
                  {"v": crypto.encrypt(IBAN)})
        s.execute(text("INSERT INTO setting (key, value) VALUES ('nested', :v)"),
                  {"v": json.dumps({"a": [{"secret_enc": crypto.encrypt("s")}]})})
    new = Fernet.generate_key().decode()
    monkeypatch.setenv("VH_DATA_KEY", f"{new},{old}")
    config.settings.cache_clear()
    keyrotation.rotate()
    monkeypatch.setenv("VH_DATA_KEY", new)
    config.settings.cache_clear()
    with db.session() as s:
        assert crypto.decrypt(s.execute(text("SELECT account_enc FROM cp_item")).scalar_one()) == IBAN
        nested = json.loads(s.execute(text("SELECT value FROM setting WHERE key = 'nested'")).scalar_one())
        assert crypto.decrypt(nested["a"][0]["secret_enc"]) == "s"


def test_the_manifest_without_a_key_looks_as_before():
    raw = backupfile.Manifest(app_version="1", schema_version=1, created_at="x").to_json()
    assert b'"data_key"' not in raw


# --- the process ------------------------------------------------------------------------------------------------------

def start(data: Path) -> subprocess.Popen[str]:
    return subprocess.Popen([sys.executable, "-m", "app.desktop", "--data", str(data), "--port", "18766"],  # noqa: S603
                            cwd=Path(__file__).parents[1], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)


@pytest.mark.skipif(sys.platform == "win32", reason="file modes of POSIX")
def test_other_users_cannot_look_into_the_data_folder(tmp_path):
    """The window makes the folder for its own log first, readable for everybody."""
    (tmp_path / "club" / "logs").mkdir(parents=True, mode=0o755)
    p = start(tmp_path / "club")
    try:
        assert json.loads(p.stdout.readline())["state"] == "ready"
        assert [(tmp_path / "club" / x).stat().st_mode & 0o777 for x in (".", "logs")] == [0o700, 0o700]
    finally:
        p.communicate(timeout=60)


def test_the_process_opens_the_window_and_ends_with_it(tmp_path):
    first = start(tmp_path / "club")
    try:
        ready = json.loads(first.stdout.readline())
        assert ready["state"] == "ready", ready
        assert ready["url"].startswith("http://127.0.0.1:")
        browser = urllib.request.build_opener(urllib.request.ProxyHandler({}),
                                              urllib.request.HTTPCookieProcessor(CookieJar()))
        base = ready["url"].split("/local/")[0]
        with pytest.raises(urllib.error.HTTPError):  # /admin: no web app in this test
            browser.open(ready["url"])
        assert json.load(browser.open(f"{base}/api/v1/me"))["login"] == "local"

        second = start(tmp_path / "club")  # the same data folder: refused, the first goes on
        assert json.loads(second.stdout.readline())["code"] == "in_use"
        assert second.wait(20) == 3

        first.stdin.close()  # the window is gone
        assert first.wait(20) == 0
    finally:
        first.kill()
    assert (tmp_path / "club" / "logs" / "server.log").stat().st_size > 0


def test_a_start_that_fails_says_why(tmp_path):
    (tmp_path / "vereinsheim.sqlite3").touch()
    p = start(tmp_path)
    said = json.loads(p.stdout.readline())
    assert said["state"] == "error" and localdata.KEY_FILE in said["text"]
    p.communicate(timeout=20)


def test_two_threads_at_the_first_start_get_the_same_key(tmp_path):
    with ThreadPoolExecutor(8) as pool:
        found = set(pool.map(lambda _: localdata.keys(tmp_path / "data", tmp_path / "data" / "x.sqlite3"), range(16)))
    assert found == {localdata.read_keys(tmp_path / "data")}
