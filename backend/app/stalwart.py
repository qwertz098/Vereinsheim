"""Client for the management API of Stalwart (the mail server of the optional module "mail") and the comparison of
what Vereinsheim wants with what the server has.

Built against Stalwart 1.3 (stable line v1, first stable release 1.0 in November 2026) and tried out with its real
container (1.3.2, decisions 2026-12-22; the fake in tests/test_mailserver.py behaves the same where it matters).
Since 0.16 every setting and every account is a JMAP object behind one endpoint, `POST /jmap/`, with the capability
`urn:stalwart:jmap`; methods are named `x:<Object>/get|set|query` (the REST API of older versions is gone); actions
such as reloading the settings are created as `x:Action` objects. Encoding as in Stalwart's schema reference: a list
is a JSON object keyed "0", "1", … (as in the `match` of expressions), a set is an object whose keys map to `true`
(as in the examples, `"enabledPermissions": {}`). Both are made in one place (`jlist`, `jset`) and read leniently.

Objects Vereinsheim manages carry the marker `[vereinsheim]` at the start of their description; the sync changes
and removes only those. Accounts (mailboxes) are never removed by the sync: deleting one deletes its mail, so that
is a command of its own with a confirmation (mailserver.py).

Changes to the server's settings (outgoing route, the list script, the RCPT stage, certificates) take effect after
the action ReloadSettings; `apply` runs it after them and counts a failed reload as a failed sync. Restricted lists
(only allowed senders) are set up only when the script that checks the senders is in place and active; otherwise
they are left out (fail closed).
"""

import base64
import json
import logging
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from . import demoguard

log = logging.getLogger("vereinsheim.mail")

STALWART_VERSION = "1.3"  # what this client was written against (docs of December 2026)
STALWART_MAJOR = 1
USING = ["urn:ietf:params:jmap:core", "urn:stalwart:jmap"]
MARKER = "[vereinsheim]"
MAX_PASSWORD = 128  # Stalwart's default; it also refuses passwords that are easy to guess (zxcvbn)
RELAY_ROUTE = "vereinsheim-relay"
LIST_SCRIPT = "vereinsheim-lists"
# Expressions always name their "match", also an empty one: the server keeps the old one when it is left out.
DEFAULT_ROUTE = {"match": {"0": {"if": "is_local_domain(rcpt_domain)", "then": "'local'"}}, "else": "'mx'"}
RELAY_ROUTE_EXPR = {"match": {"0": {"if": "is_local_domain(rcpt_domain)", "then": "'local'"}},
                    "else": f"'{RELAY_ROUTE}'"}
# How outgoing mail is encrypted. Stalwart's default accepts any certificate after a first failure: fine between mail
# servers, but not for a relay, which gets the club's password. The relay has a strategy of its own that insists.
RELAY_TLS = "vereinsheim-relay"
RELAY_TLS_FIELDS = {"startTls": "require", "allowInvalidCerts": False}
DEFAULT_TLS_EXPR = {"match": {"0": {"if": "retry_num > 0 && last_error == 'tls'", "then": "'invalid-tls'"}},
                    "else": "'default'"}
RELAY_TLS_EXPR = {"match": {}, "else": f"'{RELAY_TLS}'"}
NO_SCRIPT = {"match": {}, "else": "false"}
LIST_SCRIPT_EXPR = {"match": {}, "else": f"'{LIST_SCRIPT}'"}
CONFIG_AREAS = ("route", "tls", "script", "acme")  # need ReloadSettings
# What Vereinsheim's own administrator account on the mail server may do (mailcommands.mail_connect), beside the
# rights of ordinary accounts: the server lets nobody give an account rights he does not have himself, and every
# mailbox gets those of the default user role. Each action needs a right of its own beside "sysActionCreate".
API_OBJECTS = ("Domain", "Account", "MailingList", "MtaRoute", "MtaTlsStrategy", "SieveSystemScript",
               "AcmeProvider", "DkimSignature")
API_SINGLETONS = ("MtaOutboundStrategy", "MtaStageRcpt")
API_PERMISSIONS = sorted(
    {"authenticate", "sysActionCreate", "actionReloadSettings"}
    | {f"sys{o}{op}" for o in API_OBJECTS for op in ("Get", "Query", "Create", "Update", "Destroy")}
    | {f"sys{o}{op}" for o in API_SINGLETONS for op in ("Get", "Update")})


class MailServerError(Exception):
    """The mail server could not be reached or refused a call. `code` is an i18n key (mail_unreachable,
    mail_unauthorized, mail_refused, mail_rights_old, mail_password_weak); `detail` a short text without secrets
    (JMAP error type and description)."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


# --- wire encoding ---------------------------------------------------------------------------------------------------

def jlist(items: list[Any]) -> dict[str, Any]:
    return {str(i): v for i, v in enumerate(items)}


def jset(items: Any) -> dict[str, bool]:
    return {str(x): True for x in sorted(items)}


def as_list(value: Any) -> list[Any]:
    if isinstance(value, dict):
        return [value[k] for k in sorted(value, key=lambda k: int(k) if str(k).isdigit() else 0)]
    return list(value or [])


def as_set(value: Any) -> set[str]:
    if isinstance(value, dict):
        return {str(k).lower() for k, v in value.items() if v}
    return {str(x).lower() for x in (value or [])}


def ids_on(value: Any) -> list[str]:
    """The ids of a set as the server wrote them (`as_set` drops their case)."""
    if isinstance(value, dict):
        return [str(k) for k, on in value.items() if on]
    return [str(x) for x in (value or [])]


def same_expression(have: Any, want: dict[str, Any]) -> bool:
    """Whether the server's expression is `want`: the server always answers with a (possibly empty) `match`."""
    if not isinstance(have, dict):
        return False  # an expression is always an object
    return (as_list(have.get("match")), have.get("else")) == (as_list(want.get("match")), want.get("else"))


def _problem(obj: dict[str, Any] | None) -> str:
    obj = obj or {}
    kind, text = str(obj.get("type", "invalid")), str(obj.get("description") or "")[:200]
    return f"{kind}: {text}" if text else kind


# --- transport -------------------------------------------------------------------------------------------------------

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None  # a redirect would carry the credentials elsewhere: answer as it is (an error)


# No proxy from the environment (the API is on the internal network) and no redirects.
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())

Transport = Callable[[str, bytes | None, dict[str, str], float], tuple[int, bytes]]


def http_transport(url: str, body: bytes | None, headers: dict[str, str], timeout: float) -> tuple[int, bytes]:
    """POST (GET without body). Only http/https URLs from the environment reach here."""
    if not url.startswith(("http://", "https://")):
        raise MailServerError("mail_unreachable", "bad URL")
    req = urllib.request.Request(url, data=body, headers=headers,  # noqa: S310 (scheme checked above)
                                 method="POST" if body is not None else "GET")
    try:
        with _OPENER.open(req, timeout=timeout) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, b""
    except (urllib.error.URLError, OSError) as exc:
        raise MailServerError("mail_unreachable", type(exc).__name__) from None


# Tests replace this with a fake server.
TRANSPORT: list[Transport] = [http_transport]


class Client:
    def __init__(self, url: str, user: str, secret: str, timeout: float = 20.0, own: bool = False):
        self.base = url.rstrip("/")
        self.timeout = timeout
        self.own = own  # Vereinsheim's own account: a missing right means it was made by an older version
        if secret.startswith("API_"):
            self._auth = f"Bearer {secret}"
        else:
            self._auth = "Basic " + base64.b64encode(f"{user}:{secret}".encode()).decode()

    def _refused(self, problem: dict[str, Any] | None) -> MailServerError:
        old = self.own and (problem or {}).get("type") == "forbidden"
        return MailServerError("mail_rights_old" if old else "mail_refused", _problem(problem))

    def call(self, calls: list[tuple[str, dict[str, Any]]]) -> list[dict[str, Any]]:
        """Run method calls in one request; returns their answers in order. A method error raises."""
        if demoguard.active():
            raise MailServerError("demo_blocked")  # the public demo has no mail server
        body = json.dumps({"using": USING, "methodCalls": [[m, a, f"c{i}"] for i, (m, a) in enumerate(calls)]})
        headers = {"Content-Type": "application/json", "Accept": "application/json", "Authorization": self._auth}
        status, raw = TRANSPORT[0](self.base + "/jmap/", body.encode(), headers, self.timeout)
        if status in (401, 403):
            raise MailServerError("mail_unauthorized")
        if status != 200:
            raise MailServerError("mail_refused", f"HTTP {status}")
        try:
            answers = json.loads(raw)["methodResponses"]
        except (ValueError, KeyError, TypeError):
            raise MailServerError("mail_refused", "not a JMAP answer") from None
        out = []
        for name, args, _ in answers:
            if name == "error":
                raise self._refused(args)
            out.append(args)
        return out

    def version(self) -> str:
        """The server's version from its JMAP session, if it names one ("" otherwise)."""
        if demoguard.active():
            return ""
        try:
            status, raw = TRANSPORT[0](self.base + "/jmap/session", None, {"Authorization": self._auth},
                                       self.timeout)
            caps = json.loads(raw).get("capabilities", {}) if status == 200 else {}
        except (MailServerError, ValueError, AttributeError):
            return ""
        own = caps.get("urn:stalwart:jmap") if isinstance(caps, dict) else None
        return str(own.get("version", "")) if isinstance(own, dict) else ""

    def all(self, obj: str, filter_: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        return self.fetch({obj: filter_})[obj]

    def fetch(self, kinds: dict[str, dict[str, Any] | None]) -> dict[str, list[dict[str, Any]]]:
        """Every object of several kinds in one request (query, then get by back-reference)."""
        calls: list[tuple[str, dict[str, Any]]] = []
        for obj, filter_ in kinds.items():
            n = len(calls)
            calls.append((f"x:{obj}/query", {"filter": filter_} if filter_ else {}))
            calls.append((f"x:{obj}/get", {"#ids": {"resultOf": f"c{n}", "name": f"x:{obj}/query", "path": "/ids"}}))
        answers = self.call(calls)
        return {obj: list(answers[2 * i + 1].get("list", [])) for i, obj in enumerate(kinds)}

    def singleton(self, obj: str) -> dict[str, Any]:
        found = self.call([(f"x:{obj}/get", {"ids": ["singleton"]})])[0].get("list", [])
        return found[0] if found else {}

    def set(self, obj: str, *, create: dict[str, Any] | None = None, update: dict[str, Any] | None = None,
            destroy: list[str] | None = None) -> dict[str, Any]:
        args: dict[str, Any] = {}
        if create:
            args["create"] = create
        if update:
            args["update"] = update
        if destroy:
            args["destroy"] = destroy
        answer = self.call([(f"x:{obj}/set", args)])[0]
        problems = {**(answer.get("notCreated") or {}), **(answer.get("notUpdated") or {}),
                    **(answer.get("notDestroyed") or {})}
        if problems:
            problem = next(iter(problems.values())) or {}
            if str(problem.get("description", "")).startswith("Password is too weak"):
                raise MailServerError("mail_password_weak")
            raise self._refused(problem)
        return answer

    def create(self, obj: str, fields: dict[str, Any]) -> str:
        return str(self.set(obj, create={"n": fields})["created"]["n"]["id"])

    def reload(self) -> None:
        self.set("Action", create={"r": {"@type": "ReloadSettings"}})


# --- what Vereinsheim wants and what the server has ------------------------------------------------------------------

@dataclass
class ListSpec:
    """A mailing list on the server: function addresses (forwarding to the person in charge) and distribution lists."""

    recipients: set[str]
    description: str
    senders: set[str] | None = None  # None: anyone may write (function addresses)


@dataclass
class AccountSpec:
    quota_bytes: int
    locked: bool
    description: str
    password: str = ""  # only for accounts made here with a known password (Vereinsheim's sending account)


@dataclass
class RelaySpec:
    host: str
    port: int
    implicit_tls: bool
    user: str
    secret: str
    fingerprint: str  # changes when any of the above changes (the server does not show the secret)


Warning = tuple[str, tuple[Any, ...]]


@dataclass
class Desired:
    domain: str
    lists: dict[str, ListSpec] = field(default_factory=dict)
    accounts: dict[str, AccountSpec] = field(default_factory=dict)
    relay: RelaySpec | None = None  # None: deliver directly (MX)
    script: str = ""  # the Sieve script for the allowed senders (mailrules.list_script)
    warnings: list[Warning] = field(default_factory=list)


@dataclass
class Remote:
    """What the server has."""

    domain: dict[str, Any] | None
    lists: dict[str, dict[str, Any]]
    accounts: dict[str, dict[str, Any]]
    routes: dict[str, dict[str, Any]]
    tls: dict[str, dict[str, Any]] | None  # None: the own account may not read them (made by an older version)
    scripts: dict[str, dict[str, Any]]
    acme: list[dict[str, Any]]
    strategy: dict[str, Any]
    rcpt: dict[str, Any]

    def taken(self) -> set[str]:
        """Every local part in use on the domain: accounts, lists and their aliases."""
        out = set(self.lists) | set(self.accounts)
        for obj in [*self.lists.values(), *self.accounts.values()]:
            out |= {str(a.get("name", "")).lower() for a in as_list(obj.get("aliases"))}
        return out


def read(client: Client, domain: str) -> Remote:
    got = client.fetch({"Domain": None, "MailingList": None, "Account": None, "MtaRoute": None,
                        "SieveSystemScript": None, "AcmeProvider": None})
    try:  # on its own: addresses and lists still follow with the rights of an older version
        tls = {str(r.get("name", "")): r for r in client.all("MtaTlsStrategy")}
    except MailServerError as exc:
        if exc.code != "mail_rights_old":
            raise
        tls = None
    dom = next((d for d in got["Domain"] if str(d.get("name", "")).lower() == domain), None)
    did = str(dom["id"]) if dom else None

    def on_domain(items: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
        return {str(x.get("name", "")).lower(): x for x in items if did is not None and str(x.get("domainId")) == did}

    singles = client.call([("x:MtaOutboundStrategy/get", {"ids": ["singleton"]}),
                           ("x:MtaStageRcpt/get", {"ids": ["singleton"]})])
    first = [(a.get("list") or [{}])[0] for a in singles]
    return Remote(dom, on_domain(got["MailingList"]), on_domain(got["Account"]),
                  {str(r.get("name", "")): r for r in got["MtaRoute"]}, tls,
                  {str(x.get("name", "")): x for x in got["SieveSystemScript"]}, got["AcmeProvider"],
                  first[0], first[1])


@dataclass
class Change:
    area: str  # domain | list | account | route | tls | script | acme
    action: str  # create | update | delete | lock | unlock | keep | reload
    name: str
    detail: str = ""
    restricted: bool = False  # a list only allowed senders may write to
    remote_id: str = ""
    run: Callable[["Client"], None] | None = field(default=None, repr=False, compare=False)
    needs: "list[Change]" = field(default_factory=list, repr=False, compare=False)  # not run when one of them failed


@dataclass
class Plan:
    changes: list[Change]
    warnings: list[Warning]
    relay_fingerprint: str = ""
    senders_checked: bool = True  # the script and the RCPT stage are (or will be) in place

    @property
    def visible(self) -> list[Change]:
        return [c for c in self.changes if c.run is not None]


def ours(obj: dict[str, Any] | None) -> bool:
    return obj is not None and str(obj.get("description") or "").startswith(MARKER)


def locked(account: dict[str, Any]) -> bool:
    perms = account.get("permissions") or {}
    return perms.get("@type") in ("Merge", "Replace") and "authenticate" in as_set(perms.get("disabledPermissions"))


def lock_permissions(is_locked: bool) -> dict[str, Any]:
    # A locked account keeps its mail but cannot sign in: every credential needs the permission "authenticate".
    if is_locked:
        return {"@type": "Merge", "enabledPermissions": {}, "disabledPermissions": jset(["authenticate"])}
    return {"@type": "Inherit"}


def quota_of(account: dict[str, Any]) -> int:
    return int((account.get("quotas") or {}).get("maxDiskQuota") or 0)


def quotas(quota_bytes: int) -> dict[str, int]:
    return {"maxDiskQuota": quota_bytes} if quota_bytes else {}


def _plan_lists(remote: Remote, want: Desired, did: str) -> tuple[list[Change], list[Warning]]:
    changes: list[Change] = []
    warnings: list[Warning] = []
    for local, spec in sorted(want.lists.items()):
        have = remote.lists.get(local)
        body = {"description": spec.description, "recipients": jset(spec.recipients)}
        restricted = spec.senders is not None
        if local in remote.accounts or (have is not None and not ours(have)):
            warnings.append(("mail_warn_taken", (f"{local}@{want.domain}",)))
            continue
        if have is None:
            def create(c: Client, local: str = local, body: dict[str, Any] = body) -> None:
                c.create("MailingList", {"name": local, "domainId": did, **body})
            changes.append(Change("list", "create", local, str(len(spec.recipients)), restricted, run=create))
        elif as_set(have.get("recipients")) != {r.lower() for r in spec.recipients} or \
                have.get("description") != spec.description:
            def update(c: Client, oid: str = str(have["id"]), body: dict[str, Any] = body) -> None:
                c.set("MailingList", update={oid: body})
            changes.append(Change("list", "update", local, str(len(spec.recipients)), restricted, str(have["id"]),
                                  run=update))
        elif restricted:  # unchanged, but kept only while the sender check works
            changes.append(Change("list", "keep", local, "", True, str(have["id"])))
    for local, have in sorted(remote.lists.items()):
        if ours(have) and local not in want.lists:
            def delete(c: Client, oid: str = str(have["id"])) -> None:
                c.set("MailingList", destroy=[oid])
            changes.append(Change("list", "delete", local, run=delete))
    return changes, warnings


def _plan_accounts(remote: Remote, want: Desired, did: str) -> tuple[list[Change], list[Warning]]:
    changes: list[Change] = []
    warnings: list[Warning] = []
    for local, acc in sorted(want.accounts.items()):
        have = remote.accounts.get(local)
        if have is None:
            if local in remote.lists:
                warnings.append(("mail_warn_taken", (f"{local}@{want.domain}",)))
                continue
            new: dict[str, Any] = {"@type": "User", "name": local, "domainId": did, "description": acc.description,
                                   "roles": {"@type": "User"}, "quotas": quotas(acc.quota_bytes),
                                   "permissions": lock_permissions(acc.locked)}
            if acc.password:
                new["credentials"] = jlist([{"@type": "Password", "secret": acc.password}])

            def create(c: Client, new: dict[str, Any] = new) -> None:
                c.create("Account", new)
            changes.append(Change("account", "create", local, run=create))
            continue
        if not ours(have):
            warnings.append(("mail_warn_taken", (f"{local}@{want.domain}",)))
            continue
        update: dict[str, Any] = {}
        if locked(have) != acc.locked:
            update["permissions"] = lock_permissions(acc.locked)
        if quota_of(have) != acc.quota_bytes:
            update["quotas"] = quotas(acc.quota_bytes)
        if have.get("description") != acc.description:
            update["description"] = acc.description
        if update:
            action = "update" if "permissions" not in update else ("lock" if acc.locked else "unlock")

            def change(c: Client, oid: str = str(have["id"]), update: dict[str, Any] = update) -> None:
                c.set("Account", update={oid: update})
            changes.append(Change("account", action, local, run=change))
    for local, have in sorted(remote.accounts.items()):
        if ours(have) and local not in want.accounts and not str(have.get("description")).endswith(" api"):
            warnings.append(("mail_warn_orphan_account", (f"{local}@{want.domain}",)))
    return changes, warnings


def _plan_strategy(remote: Remote, relaying: bool) -> tuple[Change | None, list[Warning]]:
    """Which way outgoing mail takes and how it is encrypted: one decision, because the relay gets the club's
    password. The relay is used only together with its encryption rule; what somebody changed by hand stays."""
    now = {"route": remote.strategy.get("route"), "tls": remote.strategy.get("tls")}
    direct: dict[str, dict[str, Any]] = {"route": DEFAULT_ROUTE, "tls": DEFAULT_TLS_EXPR}
    relayed: dict[str, dict[str, Any]] = {"route": RELAY_ROUTE_EXPR, "tls": RELAY_TLS_EXPR}
    custom = {k for k, v in now.items()
              if v is not None and not same_expression(v, direct[k]) and not same_expression(v, relayed[k])}
    if "route" in custom:
        return None, [("mail_warn_route_custom", ())]
    if "tls" in custom and relaying:
        open_relay = same_expression(now["route"], RELAY_ROUTE_EXPR)
        return None, [("mail_warn_tls_relay_open" if open_relay else "mail_warn_tls_no_relay", ())]
    wanted = relayed if relaying else direct
    fields = {k: v for k, v in wanted.items() if k not in custom and not same_expression(now[k], v)}
    warnings: list[Warning] = [("mail_warn_tls_custom", ())] if custom else []
    if not fields:
        return None, warnings

    def set_strategy(c: Client) -> None:
        c.set("MtaOutboundStrategy", update={"singleton": fields})
    return Change("route", "update", "outbound", "relay" if relaying else "direct", run=set_strategy), warnings


def _plan_outgoing(remote: Remote, want: Desired, applied: str) -> tuple[list[Change], list[Warning], str]:
    if remote.tls is None:
        return [], [("mail_rights_old", ())], applied
    changes: list[Change] = []
    route, tls = remote.routes.get(RELAY_ROUTE), remote.tls.get(RELAY_TLS)
    strategy, warnings = _plan_strategy(remote, want.relay is not None)
    if want.relay is not None:
        relay = want.relay
        auth = {"@type": "Basic", "username": relay.user, "secret": {"@type": "Value", "secret": relay.secret}} \
            if relay.user else {"@type": "None"}
        body = {"@type": "Relay", "host": relay.host, "port": relay.port, "protocol": "smtp",
                "implicitTls": relay.implicit_tls, "description": f"{MARKER} relay (smarthost)", "auth": auth}
        where = f"{relay.host}:{relay.port}"
        if route is None:
            def create(c: Client) -> None:
                c.create("MtaRoute", {"name": RELAY_ROUTE, **body})
            changes.append(Change("route", "create", RELAY_ROUTE, where, run=create))
        elif relay.fingerprint != applied or route.get("host") != relay.host or \
                int(route.get("port") or 0) != relay.port:
            def update(c: Client, oid: str = str(route["id"])) -> None:
                c.set("MtaRoute", update={oid: body})
            changes.append(Change("route", "update", RELAY_ROUTE, where, run=update))
        if tls is None:
            def create_tls(c: Client) -> None:
                c.create("MtaTlsStrategy", {"name": RELAY_TLS, "description": f"{MARKER} relay: always encrypted",
                                            **RELAY_TLS_FIELDS})
            changes.append(Change("tls", "create", RELAY_TLS, run=create_tls))
        elif any(tls.get(k) != v for k, v in RELAY_TLS_FIELDS.items()):
            def update_tls(c: Client, oid: str = str(tls["id"])) -> None:
                c.set("MtaTlsStrategy", update={oid: dict(RELAY_TLS_FIELDS)})
            changes.append(Change("tls", "update", RELAY_TLS, run=update_tls))
        if strategy is not None:  # route and encryption first, then point to them
            strategy.needs = list(changes)
            changes.append(strategy)
        return changes, warnings, relay.fingerprint
    if strategy is not None:
        changes.append(strategy)  # first away from the relay, then remove it
    away = list(changes)
    if warnings:
        return changes, warnings, applied  # rules made by hand may still name the relay
    if route is not None and ours(route):
        def delete(c: Client, oid: str = str(route["id"])) -> None:
            c.set("MtaRoute", destroy=[oid])
        changes.append(Change("route", "delete", RELAY_ROUTE, run=delete, needs=away))
    if tls is not None and ours(tls):
        def delete_tls(c: Client, oid: str = str(tls["id"])) -> None:
            c.set("MtaTlsStrategy", destroy=[oid])
        changes.append(Change("tls", "delete", RELAY_TLS, run=delete_tls, needs=away))
    return changes, warnings, ""


def _plan_script(remote: Remote, want: Desired) -> tuple[list[Change], list[Warning], bool]:
    """The script for the allowed senders and the RCPT stage that runs it; False when the stage runs another
    script (then restricted lists are not set up)."""
    changes: list[Change] = []
    have = remote.scripts.get(LIST_SCRIPT)
    if have is None:
        def create(c: Client) -> None:
            c.create("SieveSystemScript", {"name": LIST_SCRIPT, "contents": want.script, "isActive": True,
                                           "description": f"{MARKER} allowed senders of lists"})
        changes.append(Change("script", "create", LIST_SCRIPT, run=create))
    elif str(have.get("contents")).strip() != want.script.strip() or \
            not have.get("isActive"):  # the server drops the last line break
        def update(c: Client, oid: str = str(have["id"])) -> None:
            c.set("SieveSystemScript", update={oid: {"contents": want.script, "isActive": True}})
        changes.append(Change("script", "update", LIST_SCRIPT, run=update))
    current = remote.rcpt.get("script")
    if same_expression(current, LIST_SCRIPT_EXPR):
        return changes, [], True
    if current is not None and not same_expression(current, NO_SCRIPT):
        return changes, [("mail_warn_script_custom", ())], False

    def set_rcpt(c: Client) -> None:
        c.set("MtaStageRcpt", update={"singleton": {"script": LIST_SCRIPT_EXPR}})
    changes.append(Change("script", "update", "rcpt", run=set_rcpt))
    return changes, [], True


def _plan_acme(remote: Remote, want: Desired) -> list[Change]:
    """Certificates by HTTP-01: Caddy passes the challenge for the mail host name on (port 80 belongs to Caddy, so
    Stalwart's default TLS-ALPN-01 on port 443 cannot work). Without a provider, one is made and the domain's
    certificates are managed with it (also when only the second step failed before); an existing provider is switched
    to HTTP-01. The server registers with Let's Encrypt at once: without a way there, creating it fails."""
    changes = []
    for acme in remote.acme:
        if acme.get("challengeType") != "Http01":
            def set_acme(c: Client, oid: str = str(acme["id"])) -> None:
                c.set("AcmeProvider", update={oid: {"challengeType": "Http01"}})
            changes.append(Change("acme", "update", str(acme.get("description") or acme["id"]), "Http01",
                                  run=set_acme))
    dom = remote.domain or {}
    did = str(dom.get("id", ""))
    if (dom.get("certificateManagement") or {}).get("@type") == "Automatic":
        return changes

    def manage(c: Client, provider: str) -> None:
        c.set("Domain", update={did: {"certificateManagement": {"@type": "Automatic", "acmeProviderId": provider}}})

    made = next((str(a["id"]) for a in remote.acme if ours(a)), "")
    if not remote.acme:
        def create(c: Client) -> None:
            manage(c, c.create("AcmeProvider", {"description": f"{MARKER} Let's Encrypt (HTTP-01)",
                                                "challengeType": "Http01",
                                                "contact": jset([f"postmaster@{want.domain}"])}))
        changes.append(Change("acme", "create", "letsencrypt", "Http01", run=create))
    elif made:
        def use(c: Client) -> None:
            manage(c, made)
        changes.append(Change("acme", "update", "letsencrypt", want.domain, run=use))
    return changes


def plan(remote: Remote, want: Desired, applied_relay: str) -> Plan:
    """Compare the server with `want`; every change carries the call that makes it. `applied_relay` is the
    fingerprint of the relay settings last sent (the server never shows the relay password)."""
    if remote.domain is None:
        def create_domain(c: Client) -> None:
            c.create("Domain", {"name": want.domain, "description": f"{MARKER} club domain"})
        # Everything else needs the domain's id; the sync reads again and goes on.
        return Plan([Change("domain", "create", want.domain, run=create_domain)], list(want.warnings))
    did = str(remote.domain["id"])
    outgoing, w1, fingerprint = _plan_outgoing(remote, want, applied_relay)
    script, w2, checked = _plan_script(remote, want)
    lists, w3 = _plan_lists(remote, want, did)
    accounts, w4 = _plan_accounts(remote, want, did)
    p = Plan([*outgoing, *script, *_plan_acme(remote, want), *lists, *accounts],
             [*want.warnings, *w1, *w2, *w3, *w4], fingerprint, checked)
    if not checked:
        fail_closed(p)
    return p


def fail_closed(p: Plan) -> None:
    """Without a working sender check, restricted lists are not made, and existing ones are removed."""
    out = []
    for c in p.changes:
        if not c.restricted:
            out.append(c)
            continue
        p.warnings.append(("mail_warn_list_unchecked", (c.name,)))
        if c.remote_id:
            def delete(cl: Client, oid: str = c.remote_id) -> None:
                cl.set("MailingList", destroy=[oid])
            out.append(Change("list", "delete", c.name, run=delete))
    p.changes = out
    p.senders_checked = False


@dataclass
class Result:
    done: list[Change]
    failed: list[tuple[Change, str]]
    reloaded: bool = False


def apply(client: Client, p: Plan, progress: Callable[[Change, bool], None] | None = None) -> Result:
    """Run the changes: first the server's settings and the reload, then lists and accounts. When the sender check
    could not be put in place, restricted lists are left out (fail closed)."""
    result = Result([], [])

    def run(change: Change) -> bool:
        if change.run is None:
            return True
        try:
            if any(f is n for f, _ in result.failed for n in change.needs):
                raise MailServerError("mail_refused", "left as it is, because a step before it failed")
            change.run(client)
            result.done.append(change)
            ok = True
        except MailServerError as exc:
            log.warning("mail sync: %s %s %s failed: %s", change.area, change.action, change.name, exc.code)
            result.failed.append((change, exc.detail or exc.code))
            ok = False
        if progress is not None:
            progress(change, ok)
        return ok

    config = [c for c in p.changes if c.area in CONFIG_AREAS]
    script_ok = all([run(c) for c in config if c.area == "script"])
    for c in config:
        if c.area != "script":
            run(c)
    if any(c in result.done for c in config):
        try:
            client.reload()
            result.reloaded = True
        except MailServerError as exc:
            result.failed.append((Change("script", "reload", "settings"), exc.detail or exc.code))
            script_ok = False
    if not script_ok and p.senders_checked:
        fail_closed(p)
    for c in p.changes:
        if c.area not in CONFIG_AREAS:
            run(c)
    return result


def dkim_records(client: Client, domain_id: str, domain: str) -> list[tuple[str, str]]:
    """(name, TXT value) of the domain's active DKIM keys, as the server made them."""
    out = []
    for sig in client.all("DkimSignature", {"domainId": domain_id}):
        if sig.get("stage", "active") not in ("active", "pending") or not sig.get("publicKey"):
            continue
        kind = "ed25519" if "Ed25519" in str(sig.get("@type", "")) else "rsa"
        out.append((f"{sig.get('selector')}._domainkey.{domain}", f"v=DKIM1; k={kind}; p={sig['publicKey']}"))
    return sorted(out)
