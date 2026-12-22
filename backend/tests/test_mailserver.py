"""The module "mail": desired state from Vereinsheim's data, sync against a fake Stalwart (JMAP over a replaced
transport, no container), idempotence, contact person changes, locking, secrets, fail-closed sender checks."""

import base64
import json
import logging

import pytest

from app import mailrules, stalwart, worker

from .conftest import delete_member

USER_ROLE = "b"  # the server's own role of ordinary accounts
SINGLETONS = {"MtaOutboundStrategy": {"route": stalwart.DEFAULT_ROUTE, "tls": stalwart.DEFAULT_TLS_EXPR},
              "MtaStageRcpt": {"script": {"match": {}, "else": "false"}}, "Bootstrap": {},
              "Authentication": {"defaultUserRoleIds": {USER_ROLE: True}}}
API_PASSWORD = "api-secret-not-for-logs-0123456789"
RELAY_PASSWORD = "relay-secret-not-for-logs"


class FakeStalwart:
    """Enough of Stalwart's JMAP management API: x:<Object>/query, /get (with #ids), /set, actions. As seen on the
    real server (1.3.2): expressions always come with a `match`, and one left out of an update keeps the old one; a
    script loses its last line break; secrets are shown as "****"; easy passwords are refused; an account needs a
    right for every object and action, and may only make or change accounts with rights it has itself; the session
    names no version."""

    def __init__(self) -> None:
        self.objects: dict[str, dict[str, dict]] = {}
        self.singletons = json.loads(json.dumps(SINGLETONS))
        self.next = 1
        self.sets: list[tuple[str, dict]] = []
        self.logins = {"admin": API_PASSWORD}
        self.down = False
        self.refuse: set[str] = set()  # object kinds whose /set fails
        self.version = ""
        self.caller = ""

    def add(self, obj: str, **fields) -> str:
        oid = f"i{self.next}"
        self.next += 1
        self.objects.setdefault(obj, {})[oid] = {"id": oid, **fields}
        return oid

    def authorized(self, header: str) -> bool:
        if not header.startswith("Basic "):
            return False
        user, _, password = base64.b64decode(header[6:]).decode().partition(":")
        self.caller = user
        return self.logins.get(user) == password

    def __call__(self, url, body, headers, timeout):
        if self.down:
            raise stalwart.MailServerError("mail_unreachable", "ConnectionRefusedError")
        if not self.authorized(headers.get("Authorization", "")):
            return 401, b""
        if url == "http://mail:8080/jmap/session":
            caps = {"urn:stalwart:jmap": {"version": self.version}} if self.version else {}
            return 200, json.dumps({"capabilities": caps}).encode()
        assert url == "http://mail:8080/jmap/"
        req = json.loads(body)
        assert req["using"] == stalwart.USING
        results: dict[str, dict] = {}
        out = []
        for method, args, tag in req["methodCalls"]:
            obj, verb = method[2:].split("/")
            if not self.allowed(obj, verb, args):
                out.append(["error", {"type": "forbidden", "description": "You are not authorized to perform this "
                                      "action"}, tag])
                continue
            answer = getattr(self, verb)(obj, args, results)
            results[tag] = answer
            out.append([method, answer, tag])
        return 200, json.dumps({"methodResponses": out}).encode()

    def roles_of_caller(self) -> set[str] | None:
        """The roles of the account that signs in; None: the recovery administrator, who may do everything."""
        if self.caller == "admin":
            return None
        account = self.named("Account", self.caller.partition("@")[0])
        return {k for k, on in account["roles"].get("roleIds", {USER_ROLE: True}).items() if on}

    def allowed(self, obj: str, verb: str, args: dict) -> bool:
        roles = self.roles_of_caller()
        if roles is None:
            return True
        rights = {p for r in roles if r in self.objects.get("Role", {})
                  for p, on in self.objects["Role"][r]["enabledPermissions"].items() if on}
        if obj == "Action":
            wanted = {"sysActionCreate"} | {f"action{x['@type']}" for x in args["create"].values()}
        elif verb == "set":
            wanted = {f"sys{obj}{op}" for op, key in (("Create", "create"), ("Update", "update"),
                                                      ("Destroy", "destroy")) if args.get(key)}
        else:
            wanted = {f"sys{obj}{verb.capitalize()}"}
        return wanted <= rights

    def refused(self, obj: str, fields: dict) -> dict | None:
        """Why the server does not take these fields."""
        if obj == "Account":
            roles = self.roles_of_caller()
            if roles is not None and USER_ROLE not in roles:  # for every change, even of the quota
                return {"type": "forbidden", "description": "You are not authorized to grant permissions: emailSend, "
                                                            "emailReceive and 291 more"}
            for cred in stalwart.as_list(fields.get("credentials")):
                if "passwor" in cred["secret"].lower() and " " not in cred["secret"]:
                    return {"type": "invalidProperties", "description": "Password is too weak. This is similar to a "
                                                                        "commonly used password."}
        if obj == "Domain":
            provider = (fields.get("certificateManagement") or {}).get("acmeProviderId")
            if provider and provider not in self.objects.get("AcmeProvider", {}):
                return {"type": "invalidProperties", "description": "ACME provider not found"}
        return None

    @staticmethod
    def stored(old: dict, fields: dict) -> dict:
        """The object after an update: expressions are merged, everything else is replaced."""
        new = {**old, **fields}
        for k, v in fields.items():
            if isinstance(v, dict) and "else" in v:
                new[k] = {"match": {}, **(old.get(k) or {}), **v}
        if "contents" in fields:
            new["contents"] = fields["contents"].rstrip("\n")
        return new

    def query(self, obj, args, _):
        items = list(self.objects.get(obj, {}).values())
        for k, v in (args.get("filter") or {}).items():
            items = [x for x in items if str(x.get(k)) == str(v)]
        return {"ids": [x["id"] for x in items]}

    def get(self, obj, args, results):
        if obj in self.singletons:
            return {"list": [{"id": "singleton", **self.singletons[obj]}]}
        ids = args.get("ids")
        if "#ids" in args:
            ids = results[args["#ids"]["resultOf"]]["ids"]
        found = [json.loads(json.dumps(self.objects[obj][i])) for i in ids]
        for item in found:
            for cred in stalwart.as_list(item.get("credentials")):
                cred["secret"] = "****"
            if isinstance((item.get("auth") or {}).get("secret"), dict):
                item["auth"]["secret"]["secret"] = "****"
        return {"list": found}

    def set(self, obj, args, _):
        self.sets.append((obj, args))
        if obj in self.refuse:
            key = next(iter(args.get("create") or args.get("update") or {"x": 1}))
            return {"notUpdated": {key: {"type": "invalidProperties", "description": "refused by the fake"}}}
        answer: dict = {}
        if obj in self.singletons:
            self.singletons[obj] = self.stored(self.singletons[obj], args["update"]["singleton"])
            return {"updated": {"singleton": None}}
        for key, fields in (args.get("create") or {}).items():
            if obj == "Action":
                answer.setdefault("created", {})[key] = {"id": "action"}
                continue
            if obj in ("Account", "MailingList") and fields["name"] in {
                    x.get("name") for o in ("Account", "MailingList") for x in self.objects.get(o, {}).values()}:
                answer.setdefault("notCreated", {})[key] = {"type": "alreadyExists"}
                continue
            if (problem := self.refused(obj, fields)) is not None:
                answer.setdefault("notCreated", {})[key] = problem
                continue
            oid = self.add(obj, **self.stored({}, fields))
            answer.setdefault("created", {})[key] = {"id": oid}
            if obj == "Account":
                self._login(oid)
        for oid, fields in (args.get("update") or {}).items():
            if (problem := self.refused(obj, fields)) is not None:
                answer.setdefault("notUpdated", {})[oid] = problem
                continue
            self.objects[obj][oid] = self.stored(self.objects[obj][oid], fields)
            answer.setdefault("updated", {})[oid] = None
            if obj == "Account":
                self._login(oid)
        for oid in args.get("destroy") or []:
            del self.objects[obj][oid]
            answer.setdefault("destroyed", []).append(oid)
        return answer

    def _login(self, oid: str) -> None:
        acc = self.objects["Account"][oid]
        creds = stalwart.as_list(acc.get("credentials"))
        domain = next(d["name"] for d in self.objects["Domain"].values() if d["id"] == acc["domainId"])
        if creds:
            self.logins[f"{acc['name']}@{domain}"] = creds[0]["secret"]

    def named(self, obj: str, name: str) -> dict | None:
        return next((x for x in self.objects.get(obj, {}).values() if x.get("name") == name), None)

    def reloads(self) -> int:
        return sum(1 for obj, _ in self.sets if obj == "Action")


@pytest.fixture
def fake(monkeypatch):
    server = FakeStalwart()
    monkeypatch.setattr(stalwart, "TRANSPORT", [server])
    monkeypatch.setattr(worker, "THROTTLE_SCALE", 0.0)
    monkeypatch.setenv("VH_MAIL_WORKER", "0")
    monkeypatch.setenv("VH_MAIL_ADMIN_PASSWORD", API_PASSWORD)
    for name in ("VH_MAIL_API_URL", "VH_MAIL_DOMAIN", "VH_MAIL_HOST", "VH_SITE"):
        monkeypatch.delenv(name, raising=False)
    from app import mailcommands
    mailcommands._STATUS.clear()
    return server


@pytest.fixture
def mail(admin, fake):
    assert admin.patch("/api/v1/club/modules", json={"mail": True}).json()["mail"] is True
    r = admin.patch("/api/v1/mail/settings", json={
        "domain": "tsv.example", "hostname": "mail.tsv.example", "outgoing": "relay",
        "relay_host": "smtp.provider.example", "relay_user": "tsv", "relay_secret": RELAY_PASSWORD})
    assert r.status_code == 200, r.text
    return admin


def member(client, first: str, email: str = "", **extra) -> int:
    r = client.post("/api/v1/members", json={"first_name": first, "last_name": "Test", "email": email,
                                              "joined_on": "2020-01-01", **extra})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def sync(client) -> dict:
    r = client.post("/api/v1/mail/sync")
    assert r.status_code == 200, r.text
    assert worker.wait(10)
    job = client.get(f"/api/v1/jobs/{r.json()['id']}").json()
    assert job["status"] in ("done", "failed"), job
    entry = client.get("/api/v1/mail/sync/log").json()["items"][0]
    entry["job"] = job
    return entry


def names(entry: dict) -> list[str]:
    return [f"{c['area']} {c['action']} {c['name']}" for c in entry["changes"]]


# --- module, secrets, access -----------------------------------------------------------------------------------------

def test_module_off_by_default(admin, fake):
    assert admin.get("/api/v1/public/club/modules").json()["mail"] is False
    r = admin.get("/api/v1/mail/status")
    assert r.status_code == 409 and r.json()["code"] == "module_off"
    assert admin.get("/api/v1/public/mail/autoconfig").status_code == 404


def test_secrets_are_never_returned_or_logged(mail, fake, caplog):
    caplog.set_level(logging.DEBUG)
    out = mail.get("/api/v1/mail/settings").json()
    assert out["relay_secret_set"] is True and "api_secret" not in json.dumps(out)
    text = json.dumps(out)
    assert API_PASSWORD not in text and RELAY_PASSWORD not in text
    assert sync(mail)["ok"]
    assert mail.get("/api/v1/mail/status").json()["server"] == "ready"
    from app import db
    from app.models import AuditLog, Setting
    with db.session() as s:
        details = " ".join(a.detail for a in s.query(AuditLog))
        stored = " ".join(x.value for x in s.query(Setting))
    assert "relay_secret" in details and RELAY_PASSWORD not in details
    assert RELAY_PASSWORD not in stored  # encrypted
    assert API_PASSWORD not in caplog.text and RELAY_PASSWORD not in caplog.text
    route = fake.named("MtaRoute", stalwart.RELAY_ROUTE)
    assert route["auth"]["secret"]["secret"] == RELAY_PASSWORD
    assert RELAY_PASSWORD not in json.dumps(mail.get("/api/v1/mail/sync/log").json())


def test_api_address_cannot_be_changed_in_the_app(mail):
    r = mail.patch("/api/v1/mail/settings", json={"api_url": "http://evil.example"})
    assert r.status_code == 422
    assert mail.get("/api/v1/mail/settings").json()["api_url"] == "http://mail:8080"


def test_short_recovery_password_is_refused(mail, fake, monkeypatch):
    monkeypatch.setenv("VH_MAIL_ADMIN_PASSWORD", "short-password")
    status = mail.get("/api/v1/mail/status").json()
    assert status["server"] == "weak_secret" and "24" in status["server_text"]
    r = mail.get("/api/v1/mail/sync/preview")
    assert r.status_code == 409 and r.json()["code"] == "mail_weak_secret"


def test_own_api_account_replaces_the_recovery_admin(mail, fake, monkeypatch):
    sync(mail)
    r = mail.post("/api/v1/mail/connect")
    assert r.status_code == 200, r.text
    assert r.json()["api_account"] == "vereinsheim-api@tsv.example"
    account = fake.named("Account", "vereinsheim-api")
    role = next(iter(fake.objects["Role"].values()))
    # with the rights of ordinary accounts too: the server lets nobody hand out rights he does not have
    assert stalwart.as_set(account["roles"]["roleIds"]) == {role["id"], USER_ROLE}
    assert "sysmailinglistcreate" in stalwart.as_set(role["enabledPermissions"])
    assert "sysaccountdestroy" in stalwart.as_set(role["enabledPermissions"])
    # the recovery administrator is gone: Vereinsheim still works with its own account
    monkeypatch.delenv("VH_MAIL_ADMIN_PASSWORD")
    del fake.logins["admin"]
    from app import mailcommands
    mailcommands._STATUS.clear()
    status = mail.get("/api/v1/mail/status").json()
    assert status["server"] == "ready" and status["own_account"] is True
    assert sync(mail)["ok"]
    # its own account is not reported as an orphan mailbox
    assert mail.get("/api/v1/mail/mailboxes").json()["orphans"] == []
    # and it can do all the work: mailboxes, changed settings with their reload, a restricted list
    vol = member(mail, "Vera", "vera@home.example")
    r = mail.post("/api/v1/mail/mailboxes", json={"member_id": vol, "local": "vera"})
    assert r.status_code == 200, r.text
    mail.post("/api/v1/mail/lists", json={"local": "alle", "kind": "club"})
    mail.patch("/api/v1/mail/settings", json={"outgoing": "direct"})
    reloads = fake.reloads()
    entry = sync(mail)
    assert entry["ok"], entry
    assert fake.reloads() == reloads + 1 and fake.named("MailingList", "alle")


def test_own_account_gets_new_rights_through_the_recovery_admin(mail, fake):
    sync(mail)
    assert mail.post("/api/v1/mail/connect").status_code == 200
    role = next(iter(fake.objects["Role"].values()))
    role["enabledPermissions"] = {"authenticate": True}  # as made by an older version
    assert mail.post("/api/v1/mail/connect").status_code == 200  # .env still has the recovery administrator
    assert set(next(iter(fake.objects["Role"].values()))["enabledPermissions"]) == set(stalwart.API_PERMISSIONS)
    assert "actionReloadSettings" in stalwart.API_PERMISSIONS


RIGHTS_BEFORE = [p for p in stalwart.API_PERMISSIONS
                 if "MtaTlsStrategy" not in p and p not in ("authenticate", "actionReloadSettings")]


@pytest.fixture
def old_account(mail, fake, monkeypatch):
    """An installation of an older version after the update: Vereinsheim's own account has fewer rights (not those of
    ordinary accounts either), and the recovery administrator is gone."""
    from app import db, mailcommands, mailserver
    vol = member(mail, "Vera", "vera@home.example")
    sync(mail)
    assert mail.post("/api/v1/mail/mailboxes", json={"member_id": vol, "local": "vera"}).status_code == 200
    assert mail.post("/api/v1/mail/connect").status_code == 200
    role = next(iter(fake.objects["Role"].values()))
    role["enabledPermissions"] = stalwart.jset(RIGHTS_BEFORE)
    fake.named("Account", "vereinsheim-api")["roles"]["roleIds"] = {role["id"]: True}
    with db.session(write=True) as s:
        cfg = mailserver.load_config(s)
        cfg.api_rights = ""
        mailserver.club_settings.store(s, "mail", cfg)
    monkeypatch.delenv("VH_MAIL_ADMIN_PASSWORD")
    del fake.logins["admin"]
    mailcommands._STATUS.clear()
    return mail


def test_an_older_own_account_says_what_to_do(old_account, fake, monkeypatch):
    mail = old_account
    for lang, words in (("en", "lacks rights"), ("de", "fehlen Rechte")):
        head = {"Accept-Language": lang}
        status = mail.get("/api/v1/mail/status", headers=head).json()
        assert status["server"] == "rights_old" and words in status["server_text"]
        assert "VH_MAIL_ADMIN_PASSWORD" in status["server_text"]
        preview = mail.get("/api/v1/mail/sync/preview", headers=head)
        assert preview.status_code == 200 and any(words in w for w in preview.json()["warnings"])
    # addresses still follow; a mailbox cannot be locked (as on the real server), and the reason is named
    mail.post("/api/v1/mail/addresses", json={"local": "info", "kind": "function", "member_ids": [1]})
    mail.patch("/api/v1/mail/settings", json={"relay_host": "smtp.other.example"})
    assert sync(mail)["ok"] and fake.named("MailingList", "info")
    assert fake.named("MtaRoute", stalwart.RELAY_ROUTE)["host"] == "smtp.provider.example"  # left as it was
    out = mail.patch("/api/v1/mail/mailboxes/1", json={"locked": True}).json()
    assert "lacks rights" in out["server_error"]
    entry = sync(mail)
    assert not entry["ok"] and "lacks rights" in entry["error"]
    r = mail.post("/api/v1/mail/connect")
    assert r.status_code == 409 and r.json()["code"] == "mail_recovery_refused"
    # the remedy: the recovery administrator back, the account made again
    monkeypatch.setenv("VH_MAIL_ADMIN_PASSWORD", API_PASSWORD)
    fake.logins["admin"] = API_PASSWORD
    assert mail.post("/api/v1/mail/connect").status_code == 200
    assert mail.get("/api/v1/mail/status").json()["server"] == "ready"
    from app import mailserver
    mailserver.tick(mailserver.time.monotonic())  # what was left undone comes by itself, not only after an hour
    assert stalwart.locked(fake.named("Account", "vera"))
    assert fake.named("MtaRoute", stalwart.RELAY_ROUTE)["host"] == "smtp.other.example"


def test_making_the_account_names_the_access_that_was_refused(mail, fake):
    sync(mail)
    assert mail.post("/api/v1/mail/connect").status_code == 200
    fake.logins.pop("admin")  # gone on the mail server, still in .env; the own account works
    assert mail.get("/api/v1/mail/status").json()["server"] == "ready"
    r = mail.post("/api/v1/mail/connect")
    assert r.status_code == 502 and r.json()["code"] == "mail_recovery_refused"
    assert "VH_MAIL_ADMIN_PASSWORD" in r.json()["detail"]


def test_wrong_credentials_and_unreachable(mail, fake):
    fake.logins = {}
    assert mail.get("/api/v1/mail/status").json()["server"] == "unauthorized"
    entry = sync(mail)
    assert entry["ok"] is False and entry["job"]["status"] == "failed"
    assert entry["error"] and "refused" in entry["error"]
    fake.down = True
    from app import mailcommands
    mailcommands._STATUS.clear()
    assert mail.get("/api/v1/mail/status").json()["server"] == "unreachable"
    r = mail.get("/api/v1/mail/sync/preview")
    assert r.status_code == 502 and r.json()["code"] == "mail_unreachable"


def test_repeated_failures_are_collapsed_and_back_off(mail, fake):
    from datetime import UTC, datetime, timedelta

    from app import db, mailserver
    fake.down = True
    sync(mail)
    sync(mail)
    log = mail.get("/api/v1/mail/sync/log").json()["items"]
    assert len(log) == 1 and log[0]["repeats"] == 2
    with db.session() as s:
        state = mailserver.load_state(s)
    assert state.failures == 2
    now = datetime.fromisoformat(state.last_sync_at)
    assert not mailserver._due(state, now + timedelta(minutes=14))
    assert mailserver._due(state, now + timedelta(minutes=16))
    assert mailrules.backoff_seconds(9) == 3600
    assert mailserver._due(mailserver.MailState(), datetime.now(UTC))


def test_mail_network_never_reaches_the_administration(client, monkeypatch):
    from app import config
    monkeypatch.setenv("VH_UNTRUSTED_NETS", "192.168.1.0/24")
    config.settings.cache_clear()
    r = client.get("/api/v1/mail/status", headers={"X-Vereinsheim-Site": "admin"})
    assert r.status_code == 404
    monkeypatch.setenv("VH_UNTRUSTED_NETS", "172.31.251.0/24")
    config.settings.cache_clear()
    assert client.get("/api/v1/mail/status").status_code == 401


# --- sync -------------------------------------------------------------------------------------------------------------

def test_sync_creates_everything_reloads_and_is_idempotent(mail, fake):
    trainer = member(mail, "Tina", "tina@home.example")
    kid = member(mail, "Kai", "", contacts=[{"kind": "guardian", "name": "Mama", "email": "mama@home.example"}])
    group = mail.post("/api/v1/groups", json={"name": "U12 Jungs", "contact_member_id": trainer}).json()
    mail.patch(f"/api/v1/members/{kid}", json={"groups": [{"group_id": group["id"], "role": "participant"}]})
    mail.patch(f"/api/v1/members/{trainer}", json={"groups": [{"group_id": group["id"], "role": "coach"}]})
    mail.patch("/api/v1/club/contacts", json={"contact_member_id": trainer})
    gen = mail.post("/api/v1/mail/addresses/generate").json()["items"]
    assert [a["local"] for a in gen] == ["abuse", "postmaster", "u12-jungs"]
    assert gen[2]["recipients"] == ["tina@home.example"]
    assert any("tina@home.example" in w for w in gen[2]["warnings"])  # forwards outside the domain
    r = mail.post("/api/v1/mail/lists", json={"local": "gruppe-u12", "kind": "group", "ref_id": group["id"]})
    assert r.status_code == 200, r.text
    lst = r.json()["items"][0]
    assert lst["recipients"] == 2 and lst["senders"] == ["tina@home.example"]

    preview = mail.get("/api/v1/mail/sync/preview").json()
    assert [c["area"] for c in preview["changes"]] == ["domain"]  # the rest needs the domain's id
    entry = sync(mail)
    assert entry["ok"], entry
    assert entry["job"]["status"] == "done" and entry["job"]["done"] >= 5
    assert fake.named("Domain", "tsv.example")
    assert fake.reloads() == 1  # once, after the settings changed
    u12 = fake.named("MailingList", "u12-jungs")
    assert stalwart.as_set(u12["recipients"]) == {"tina@home.example"}
    assert u12["description"].startswith(stalwart.MARKER)
    assert stalwart.as_set(fake.named("MailingList", "gruppe-u12")["recipients"]) == \
        {"tina@home.example", "mama@home.example"}
    assert fake.singletons["MtaOutboundStrategy"]["route"] == stalwart.RELAY_ROUTE_EXPR
    assert fake.singletons["MtaStageRcpt"]["script"] == stalwart.LIST_SCRIPT_EXPR
    script = fake.named("SieveSystemScript", stalwart.LIST_SCRIPT)["contents"]
    assert 'envelope :user "to" "gruppe-u12", envelope :domain "to" "tsv.example"' in script
    assert 'envelope :user "from" "tina"' in script
    acme = next(iter(fake.objects["AcmeProvider"].values()))
    assert acme["challengeType"] == "Http01"
    assert fake.named("Domain", "tsv.example")["certificateManagement"]["acmeProviderId"] == acme["id"]

    count = len(fake.sets)
    assert mail.get("/api/v1/mail/sync/preview").json()["changes"] == []
    assert sync(mail)["changes"] == []
    assert len(fake.sets) == count
    assert mail.get("/api/v1/mail/status").json()["pending_changes"] is False


def test_lists_are_not_set_up_without_a_working_sender_check(mail, fake):
    m = member(mail, "Tina", "tina@home.example")
    mail.post("/api/v1/mail/lists", json={"local": "alle", "kind": "club"})
    mail.post("/api/v1/mail/addresses", json={"local": "kasse", "kind": "function", "member_ids": [m]})
    fake.refuse.add("Action")  # the reload fails
    sync(mail)
    assert fake.named("MailingList", "kasse")  # function addresses need no sender check
    assert fake.named("MailingList", "alle") is None
    log = mail.get("/api/v1/mail/sync/log").json()["items"][0]
    assert not log["ok"] and any(f["action"] == "reload" for f in log["failed"])
    # a script set up by hand at RCPT: the list stays away, with a warning
    fake.refuse.clear()
    fake.singletons["MtaStageRcpt"]["script"] = {"else": "'other'"}
    warnings = mail.get("/api/v1/mail/sync/preview").json()["warnings"]
    assert any("alle" in w for w in warnings)
    sync(mail)
    assert fake.named("MailingList", "alle") is None
    fake.singletons["MtaStageRcpt"]["script"] = stalwart.NO_SCRIPT
    sync(mail)
    assert fake.named("MailingList", "alle")
    # broken again later: the list that exists is removed (fail closed)
    fake.singletons["MtaStageRcpt"]["script"] = {"else": "'other'"}
    sync(mail)
    assert fake.named("MailingList", "alle") is None


def test_contact_person_change_follows(mail, fake):
    anna = member(mail, "Anna", "anna@x.example")
    bert = member(mail, "Bert", "bert@x.example")
    mail.patch("/api/v1/club/contacts", json={"contact_member_id": anna, "deputy_member_id": bert})
    r = mail.post("/api/v1/mail/addresses", json={"local": "vorstand", "kind": "club", "who": "both", "board": True})
    assert r.json()["items"][0]["recipients"] == ["anna@x.example", "bert@x.example"]
    sync(mail)
    sync(mail)
    carl = member(mail, "Carl", "carl@x.example")
    mail.patch("/api/v1/club/contacts", json={"contact_member_id": carl})
    assert mail.get("/api/v1/mail/status").json()["pending_changes"] is True
    changes = mail.get("/api/v1/mail/sync/preview").json()["changes"]
    assert [(c["area"], c["action"], c["name"]) for c in changes] == [("list", "update", "vorstand")]
    sync(mail)
    assert stalwart.as_set(fake.named("MailingList", "vorstand")["recipients"]) == {"carl@x.example", "bert@x.example"}


def test_former_members_and_bad_addresses_are_left_out(mail, fake):
    anna = member(mail, "Anna", "anna@x.example")
    gone = member(mail, "Otto", "otto@x.example", left_on="2021-12-31")
    bad = member(mail, "Bea", "bea@-x.example")
    r = mail.post("/api/v1/mail/addresses", json={"local": "kasse", "kind": "function",
                                                   "member_ids": [anna, gone, bad]})
    item = r.json()["items"][0]
    assert item["recipients"] == ["anna@x.example"]
    assert any("Otto" in w for w in item["warnings"]) and any("Bea" in w for w in item["warnings"])


def test_opt_out_is_respected_by_information_lists(mail, fake):
    member(mail, "Anna", "anna@x.example")
    member(mail, "Bert", "bert@x.example", info_opt_out=True)
    mail.post("/api/v1/mail/lists", json={"local": "alle", "kind": "club"})
    lst = mail.get("/api/v1/mail/lists").json()["items"][0]
    assert lst["recipients"] == 1
    mail.patch(f"/api/v1/mail/lists/{lst['id']}", json={"duty": True})
    assert mail.get("/api/v1/mail/lists").json()["items"][0]["recipients"] == 2


def test_function_without_anyone_is_not_created(mail, fake):
    mail.post("/api/v1/mail/addresses", json={"local": "kasse", "kind": "function", "member_ids": []})
    sync(mail)
    assert fake.named("MailingList", "kasse") is None
    warnings = mail.get("/api/v1/mail/sync/preview", headers={"Accept-Language": "de"}).json()["warnings"]
    assert any("kasse@tsv.example" in w and "niemanden" in w for w in warnings)


def test_removed_address_is_removed_and_foreign_objects_stay(mail, fake):
    anna = member(mail, "Anna", "anna@x.example")
    did = fake.add("Domain", name="tsv.example")
    fake.add("MailingList", name="info", domainId=did, description="made by hand", recipients={"a@b.example": True})
    a = mail.post("/api/v1/mail/addresses", json={"local": "kasse", "kind": "function", "member_ids": [anna]})
    sync(mail)
    assert fake.named("MailingList", "kasse")
    mail.delete(f"/api/v1/mail/addresses/{a.json()['items'][0]['id']}")
    sync(mail)
    assert fake.named("MailingList", "kasse") is None
    assert fake.named("MailingList", "info")  # not ours: untouched


def test_relay_password_only_over_a_checked_connection(mail, fake):
    """Stalwart's own strategy takes any certificate after the first failure; the relay gets one that never does."""
    sync(mail)
    tls = fake.named("MtaTlsStrategy", stalwart.RELAY_TLS)
    assert tls["startTls"] == "require" and tls["allowInvalidCerts"] is False
    # nothing of the server's own rules is left in the expression ("invalid-tls" after a failure)
    assert fake.singletons["MtaOutboundStrategy"]["tls"] == {"match": {}, "else": f"'{stalwart.RELAY_TLS}'"}
    tls["allowInvalidCerts"] = True  # changed by hand: put right again
    fake.objects["MtaTlsStrategy"][tls["id"]] = tls
    sync(mail)
    assert fake.named("MtaTlsStrategy", stalwart.RELAY_TLS)["allowInvalidCerts"] is False
    # direct delivery: the server's own rules again
    mail.patch("/api/v1/mail/settings", json={"outgoing": "direct"})
    sync(mail)
    assert fake.named("MtaTlsStrategy", stalwart.RELAY_TLS) is None
    assert fake.singletons["MtaOutboundStrategy"]["tls"] == stalwart.DEFAULT_TLS_EXPR
    # changed by hand: left alone, with a warning
    fake.singletons["MtaOutboundStrategy"]["tls"] = {"match": {}, "else": "'mine'"}
    warnings = mail.get("/api/v1/mail/sync/preview").json()["warnings"]
    assert any("encryption" in w for w in warnings)


def test_relay_and_its_encryption_are_one_decision(mail, fake):
    out = lambda: fake.singletons["MtaOutboundStrategy"]  # noqa: E731
    preview = lambda: mail.get("/api/v1/mail/sync/preview").json()["warnings"]  # noqa: E731
    out()["tls"] = mine = {"match": {}, "else": "'invalid-tls'"}
    entry = sync(mail)
    assert entry["ok"] and {"route create vereinsheim-relay", "tls create vereinsheim-relay"} <= set(names(entry))
    assert out()["route"] == stalwart.DEFAULT_ROUTE and out()["tls"] == mine  # the relay is not used without protection
    assert any("does not go through the provider" in w for w in preview())
    out()["route"] = stalwart.RELAY_ROUTE_EXPR  # changed while the relay is in use: said, not touched
    assert any("password may be sent" in w for w in preview())
    # a way chosen by hand: its encryption is not touched either
    out()["route"], out()["tls"] = {"match": {}, "else": f"'{stalwart.RELAY_ROUTE}'"}, stalwart.DEFAULT_TLS_EXPR
    assert sync(mail)["ok"] and out()["tls"] == stalwart.DEFAULT_TLS_EXPR
    out()["tls"] = stalwart.RELAY_TLS_EXPR
    mail.patch("/api/v1/mail/settings", json={"outgoing": "direct"})
    assert sync(mail)["ok"] and out()["tls"] == stalwart.RELAY_TLS_EXPR
    # and what it names stays
    assert fake.named("MtaRoute", stalwart.RELAY_ROUTE) and fake.named("MtaTlsStrategy", stalwart.RELAY_TLS)


@pytest.mark.parametrize("kind", ["MtaRoute", "MtaTlsStrategy"])
def test_the_relay_is_used_only_when_route_and_encryption_are_there(mail, fake, kind):
    fake.refuse.add(kind)
    entry = sync(mail)
    assert not entry["ok"] and any("step before" in f["error"] for f in entry["failed"])
    german = mail.get("/api/v1/mail/sync/log", headers={"Accept-Language": "de"}).json()["items"][0]["failed"]
    assert any(f["error"].startswith("unverändert, weil ein Schritt") for f in german)  # final review c 13
    out = lambda: fake.singletons["MtaOutboundStrategy"]  # noqa: E731
    assert out() == {"route": stalwart.DEFAULT_ROUTE, "tls": stalwart.DEFAULT_TLS_EXPR}
    fake.refuse.clear()
    assert sync(mail)["ok"]
    assert out()["route"] == stalwart.RELAY_ROUTE_EXPR and out()["tls"] == stalwart.RELAY_TLS_EXPR
    # back to direct delivery: nothing is removed that is still in use
    mail.patch("/api/v1/mail/settings", json={"outgoing": "direct"})
    fake.refuse.add("MtaOutboundStrategy")
    assert not sync(mail)["ok"]
    assert fake.named("MtaRoute", stalwart.RELAY_ROUTE) and fake.named("MtaTlsStrategy", stalwart.RELAY_TLS)


def test_certificates_are_managed_also_when_only_the_provider_was_made(mail, fake):
    fake.refuse.add("Domain")
    did = fake.add("Domain", name="tsv.example", certificateManagement={"@type": "Manual"})
    assert not sync(mail)["ok"]  # the provider is made, telling the domain to use it fails
    fake.refuse.clear()
    assert sync(mail)["ok"]
    provider = next(iter(fake.objects["AcmeProvider"]))
    assert len(fake.objects["AcmeProvider"]) == 1
    assert fake.objects["Domain"][did]["certificateManagement"]["acmeProviderId"] == provider


# --- mailboxes -------------------------------------------------------------------------------------------------------

def test_mailbox_create_lock_password_delete(mail, fake):
    vol = member(mail, "Vera", "vera@home.example")
    sync(mail)
    r = mail.post("/api/v1/mail/mailboxes", json={"member_id": vol, "local": "vera", "quota_mb": 100})
    assert r.status_code == 200, r.text
    password = r.json()["password"]
    assert len(password) == 23 and r.json()["mailbox"]["on_server"] == "active"
    account = fake.named("Account", "vera")
    assert stalwart.as_list(account["credentials"])[0]["secret"] == password
    assert account["quotas"] == {"maxDiskQuota": 100 * 1024 * 1024}
    from app import db
    from app.models import AuditLog, Setting
    with db.session() as s:
        assert password not in " ".join(x.value for x in s.query(Setting))
        audit = list(s.query(AuditLog).filter(AuditLog.command == "mail_mailbox_create"))
        assert password not in " ".join(x.detail for x in audit) and audit[0].target == str(vol)

    mail.post("/api/v1/mail/addresses", json={"local": "jugend", "kind": "function", "member_ids": [vol]})
    assert mail.get("/api/v1/mail/addresses").json()["items"][0]["recipients"] == ["vera@tsv.example"]

    # locking acts on the server at once
    out = mail.patch(f"/api/v1/mail/mailboxes/{vol}", json={"locked": True}).json()
    assert out["items"][0]["on_server"] == "locked" and out["server_error"] == ""
    assert stalwart.locked(fake.named("Account", "vera"))
    # locked: the function address falls back to her own e-mail
    assert mail.get("/api/v1/mail/addresses").json()["items"][0]["recipients"] == ["vera@home.example"]
    out = mail.patch(f"/api/v1/mail/mailboxes/{vol}", json={"locked": False}).json()
    assert out["items"][0]["on_server"] == "active"

    # the server is away: the wish is kept and the answer says so
    fake.down = True
    out = mail.patch(f"/api/v1/mail/mailboxes/{vol}", json={"locked": True}).json()
    assert out["items"][0]["locked"] is True and out["items"][0]["on_server"] == "unknown" and out["server_error"]
    fake.down = False
    sync(mail)
    assert stalwart.locked(fake.named("Account", "vera"))

    r = mail.post(f"/api/v1/mail/mailboxes/{vol}/password")
    assert r.status_code == 200 and r.json()["password"] != password

    r = mail.request("DELETE", f"/api/v1/mail/mailboxes/{vol}", json={"confirm": "vera"})
    assert r.status_code == 400 and r.json()["code"] == "mail_confirm_delete"
    assert fake.named("Account", "vera")
    r = mail.request("DELETE", f"/api/v1/mail/mailboxes/{vol}", json={"confirm": "Vera@tsv.example"})
    assert r.status_code == 200 and r.json()["items"] == []
    assert fake.named("Account", "vera") is None


def test_mailbox_create_adopts_and_orphans_can_be_removed(mail, fake):
    vol = member(mail, "Vera", "vera@home.example")
    sync(mail)
    did = fake.named("Domain", "tsv.example")["id"]
    fake.add("Account", name="vera", domainId=did, description=f"{stalwart.MARKER} member {vol}")
    fake.add("Account", name="old", domainId=did, description=f"{stalwart.MARKER} member 99")
    fake.add("MailingList", name="info", domainId=did, description="by hand", recipients={})
    assert mail.get("/api/v1/mail/mailboxes").json()["orphans"] == ["old@tsv.example", "vera@tsv.example"]
    r = mail.post("/api/v1/mail/mailboxes", json={"member_id": vol, "local": "vera"})
    assert r.status_code == 200, r.text  # taken over
    assert len([a for a in fake.objects["Account"].values() if a["name"] == "vera"]) == 1
    other = member(mail, "Ines", "ines@home.example")
    r = mail.post("/api/v1/mail/mailboxes", json={"member_id": other, "local": "info"})
    assert r.status_code == 409 and r.json()["code"] == "mail_address_taken"
    r = mail.request("DELETE", "/api/v1/mail/orphans", json={"local": "old", "confirm": "old@tsv.example"})
    assert r.status_code == 200 and r.json()["orphans"] == []
    assert fake.named("Account", "old") is None


def test_password_link(mail, fake):
    vol = member(mail, "Vera", "vera@home.example")
    sync(mail)
    mail.post("/api/v1/mail/mailboxes", json={"member_id": vol, "local": "vera"})
    link = mail.post(f"/api/v1/mail/mailboxes/{vol}/link").json()
    token = link["path"].split("#", 1)[1]
    page = mail.post("/api/v1/public/mail/password/page", json={"token": token}).json()
    assert page["max_length"] == stalwart.MAX_PASSWORD
    assert page["address"] == "vera@tsv.example"
    r = mail.post("/api/v1/public/mail/password", json={"token": token, "password": "short"})
    assert r.status_code == 422
    # too easy for the mail server: said in Vereinsheim's words, and the link still works
    r = mail.post("/api/v1/public/mail/password", json={"token": token, "password": "passwort1234"},
                  headers={"Accept-Language": "de"})
    assert r.status_code == 422 and r.json()["code"] == "mail_password_weak" and "erraten" in r.json()["detail"]
    r = mail.post("/api/v1/public/mail/password", json={"token": token, "password": "a b" * 43})
    assert r.status_code == 422 and r.json()["code"] == "invalid_input"  # longer than the server takes
    r = mail.post("/api/v1/public/mail/password", json={"token": token, "password": "my own long password"})
    assert r.status_code == 200, r.text
    assert stalwart.as_list(fake.named("Account", "vera")["credentials"])[0]["secret"] == "my own long password"
    r = mail.post("/api/v1/public/mail/password", json={"token": token, "password": "another long password"})
    assert r.status_code == 404  # once


def test_sync_never_deletes_a_mailbox(mail, fake):
    vol = member(mail, "Vera", "vera@home.example")
    sync(mail)
    mail.post("/api/v1/mail/mailboxes", json={"member_id": vol, "local": "vera"})
    assert delete_member(mail, vol).status_code == 200
    entry = sync(mail)
    assert "account lock vera" in names(entry)
    assert fake.named("Account", "vera") and stalwart.locked(fake.named("Account", "vera"))
    box = mail.get("/api/v1/mail/mailboxes").json()["items"][0]
    assert box["member_status"] == "deleted" and box["locked_effective"] is True
    assert not any(obj == "Account" and args.get("destroy") for obj, args in fake.sets)


def test_left_member_mailbox_is_locked(mail, fake):
    vol = member(mail, "Vera", "vera@home.example")
    sync(mail)
    mail.post("/api/v1/mail/mailboxes", json={"member_id": vol, "local": "vera"})
    mail.patch(f"/api/v1/members/{vol}", json={"left_on": "2021-12-31"})
    sync(mail)
    assert stalwart.locked(fake.named("Account", "vera"))


def test_address_names_are_unique_and_reserved(mail, fake):
    a = member(mail, "Anna", "anna@x.example")
    assert mail.post("/api/v1/mail/addresses", json={"local": "vorstand", "kind": "club"}).status_code == 200
    r = mail.post("/api/v1/mail/lists", json={"local": "Vorstand", "kind": "club"})
    assert r.status_code == 409 and r.json()["code"] == "mail_address_taken"
    assert mail.post("/api/v1/mail/lists", json={"local": "postmaster", "kind": "club"}).json()["code"] == \
        "mail_reserved"
    assert mail.post("/api/v1/mail/addresses", json={"local": "postmaster", "kind": "club"}).status_code == 200
    assert mail.post("/api/v1/mail/addresses", json={"local": "a b", "kind": "club"}).status_code == 422
    assert mail.post("/api/v1/mail/addresses", json={"local": "x", "kind": "group", "ref_id": 999}).status_code == 400
    r = mail.post("/api/v1/mail/addresses", json={"local": "y", "kind": "function", "member_ids": [a, 999]})
    assert r.status_code == 400
    r = mail.post("/api/v1/mail/lists", json={"local": "z", "kind": "club", "extra_senders": [""]})
    assert r.status_code == 422
    mail.post("/api/v1/mail/addresses", json={"local": "vereinsheim", "kind": "club"})
    r = mail.patch("/api/v1/mail/settings", json={"send_via_own": True})
    assert r.status_code == 409 and r.json()["code"] == "mail_address_taken"


def test_domain_from_env_is_read_only_and_host_differs_from_site(admin, fake, monkeypatch):
    monkeypatch.setenv("VH_MAIL_DOMAIN", "club.example")
    monkeypatch.setenv("VH_MAIL_HOST", "mail.club.example")
    admin.patch("/api/v1/club/modules", json={"mail": True})
    out = admin.get("/api/v1/mail/settings").json()
    assert out["domain"] == "club.example" and out["domain_from_env"] is True
    r = admin.patch("/api/v1/mail/settings", json={"domain": "other.example"})
    assert r.status_code == 409 and r.json()["code"] == "mail_domain_from_env"
    monkeypatch.setenv("VH_SITE", "mail.club.example")
    r = admin.patch("/api/v1/mail/settings", json={"auto_sync": False})
    assert r.status_code == 409 and r.json()["code"] == "mail_host_is_site"


def test_direct_delivery_removes_relay_after_the_strategy(mail, fake):
    sync(mail)
    assert fake.named("MtaRoute", stalwart.RELAY_ROUTE)
    mail.patch("/api/v1/mail/settings", json={"outgoing": "direct"})
    changes = mail.get("/api/v1/mail/sync/preview").json()["changes"]
    assert [(c["name"], c["action"]) for c in changes][:2] == [("outbound", "update"),
                                                              (stalwart.RELAY_ROUTE, "delete")]
    sync(mail)
    assert fake.named("MtaRoute", stalwart.RELAY_ROUTE) is None
    assert fake.singletons["MtaOutboundStrategy"]["route"] == stalwart.DEFAULT_ROUTE
    mail.patch("/api/v1/mail/settings", json={"outgoing": "relay"})
    sync(mail)
    mail.patch("/api/v1/mail/settings", json={"relay_secret": "new-relay-secret"})
    changes = mail.get("/api/v1/mail/sync/preview").json()["changes"]
    assert [(c["area"], c["action"]) for c in changes] == [("route", "update")]
    fake.refuse.add("MtaRoute")
    sync(mail)
    assert [(c["area"], c["action"]) for c in mail.get("/api/v1/mail/sync/preview").json()["changes"]] == \
        [("route", "update")]  # not marked as sent while it failed
    fake.refuse.clear()
    sync(mail)
    assert fake.named("MtaRoute", stalwart.RELAY_ROUTE)["auth"]["secret"]["secret"] == "new-relay-secret"


def test_own_sending_account_and_transport(mail, fake):
    from app import db, mailserver
    with db.session() as s:
        assert mailserver.mail_transport(s) is None
        assert mailserver.mail_backup_note(s) == {"code": "mail_backup_note", "volumes": ["mail-data", "mail-etc"]}
    mail.patch("/api/v1/mail/settings", json={"send_via_own": True})
    sync(mail)
    account = fake.named("Account", "vereinsheim")
    with db.session() as s:
        t = mailserver.mail_transport(s)
    assert t is not None and t.host == "mail.tsv.example" and t.port == 465 and t.implicit_tls
    assert t.user == "vereinsheim@tsv.example"
    assert stalwart.as_list(account["credentials"])[0]["secret"] == t.password


def test_status_version_warning(mail, fake):
    sync(mail)
    fake.version = "2.0.0"
    from app import mailcommands
    mailcommands._STATUS.clear()
    assert "2.0.0" in mail.get("/api/v1/mail/status").json()["version_warning"]


def test_dns_records_and_autoconfig(mail, fake):
    sync(mail)
    did = fake.named("Domain", "tsv.example")["id"]
    fake.add("DkimSignature", **{"@type": "Dkim1Ed25519Sha256", "domainId": did, "selector": "v1-ed25519",
                                 "publicKey": "AAAA", "stage": "active"})
    out = mail.get("/api/v1/mail/dns").json()
    kinds = {(r["type"], r["name"]) for r in out["records"]}
    assert ("MX", "tsv.example") in kinds and ("TXT", "_dmarc.tsv.example") in kinds
    assert ("TXT", "v1-ed25519._domainkey.tsv.example") in kinds
    assert not any(r["type"] == "PTR" for r in out["records"])
    mail.patch("/api/v1/mail/settings", json={"outgoing": "direct"})
    assert any(r["type"] == "PTR" for r in mail.get("/api/v1/mail/dns").json()["records"])
    mail.patch("/api/v1/club/look", json={"name": "TSV <&> Beispiel"})
    r = mail.get("/api/v1/public/mail/autoconfig", params={"emailaddress": "vera@tsv.example"})
    assert r.status_code == 200 and "<hostname>mail.tsv.example</hostname>" in r.text
    assert "TSV &lt;&amp;&gt; Beispiel" in r.text


def test_server_setup_sends_bootstrap(mail, fake):
    assert mail.post("/api/v1/mail/setup").status_code == 200
    boot = fake.singletons["Bootstrap"]
    assert boot["defaultDomain"] == "tsv.example" and boot["requestTlsCertificate"] is False
    assert boot["tracer"] == {"@type": "Stdout"}


# --- pure rules ------------------------------------------------------------------------------------------------------

def test_list_script_rules():
    script = mailrules.list_script("club.example", {"b": {"S@y.example", "vorstand@club.example", "bad"},
                                                    "a": set()})
    assert script == mailrules.list_script("club.example", {"a": set(), "b": {"vorstand@club.example",
                                                                             "s@y.example"}})
    assert 'envelope :user "from" "s"' in script and 'envelope :domain "from" "y.example"' in script
    own = mailrules.sender_condition("vorstand+x@club.example", "club.example")
    assert '"vorstand"' in own and "authenticated_as" in own  # own domain only when signed in
    assert "authenticated_as" not in mailrules.sender_condition("s@y.example", "club.example")
    assert "550 5.7.1" in script
    # nobody may write; the user part is compared, so "a+x@" (which the server delivers to the list) counts as well
    assert 'if allof(envelope :user "to" "a", envelope :domain "to" "club.example") {' in script
    assert 'envelope :is "to"' not in script
    assert "ü" in mailrules.list_script("club.example", {"x": {"jürgen@y.example"}})


def test_slug_and_addresses():
    assert mailrules.slug("Fußball Ü30") == "fussball-ue30"
    assert mailrules.slug("Jürgen Müller", ".") == "juergen.mueller"
    assert mailrules.slug("!!!") == "x"
    assert mailrules.valid_address("a@b.example") and not mailrules.valid_address("a@b")
    assert mailrules.base_address("Anna+Training@X.example") == ("anna", "x.example")


def test_wire_encoding():
    assert stalwart.ids_on({"aB": True, "c": False}) == ["aB"] == stalwart.ids_on(["aB"]) and not stalwart.ids_on(None)
    assert stalwart.jlist(["a", "b"]) == {"0": "a", "1": "b"}
    assert stalwart.as_list({"1": "b", "0": "a"}) == ["a", "b"]
    assert stalwart.as_set({"a": True, "b": False}) == {"a"}
    assert stalwart.as_set(["A"]) == {"a"}


def test_messages_send_through_the_own_server(mail, fake, monkeypatch):
    from app import messages, outbox

    seen: list = []

    class Smtp:
        def __init__(self, cfg, password):
            seen.append((cfg.smtp_host, cfg.smtp_port, cfg.smtp_security, cfg.smtp_user, password))

        def send_message(self, msg):
            seen.append(("from", str(msg["From"])))

        def quit(self):
            pass

        def close(self):
            pass

    monkeypatch.setattr(outbox, "smtp_connect", Smtp)
    monkeypatch.setattr(messages.TEST_THROTTLE, "attempt", lambda *_a, **_k: 0)
    mail.patch("/api/v1/messages/settings", json={"smtp_host": "smtp.other.example",
                                                  "sender_address": "info@x.example"})
    r = mail.post("/api/v1/messages/settings/test", json={"channel": "email", "to": "a@b.example"})
    assert r.status_code == 200, r.text
    assert seen[0][:2] == ("smtp.other.example", 587)  # switch off: the SMTP account of the messages settings
    seen.clear()
    mail.patch("/api/v1/mail/settings", json={"send_via_own": True})
    r = mail.post("/api/v1/messages/settings/test", json={"channel": "email", "to": "a@b.example"})
    assert r.status_code == 200, r.text
    from app import db, mailserver
    with db.session() as s:
        t = mailserver.mail_transport(s)
    assert seen[0] == ("mail.tsv.example", 465, "tls", "vereinsheim@tsv.example", t.password)
    assert "vereinsheim@tsv.example" in seen[1][1]
    # the settings page still shows what is set there
    assert mail.get("/api/v1/messages/settings").json()["smtp_host"] == "smtp.other.example"
