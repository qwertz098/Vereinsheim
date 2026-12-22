"""The link to Docs (decisions 2026-12-20 and 2026-12-22): readable copies of the chosen kinds of documents in Docs,
sent and removed in the background, and the answer to Docs' question who may read one. `FakeDocs` answers like the
real one where it matters (tried against qwertz098/Docs, branch claude/general-app-link, 2026-12-22)."""

import base64
import hashlib
import itertools
import json
from urllib.parse import parse_qs, urlsplit

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import select

from app import backup, db, filestore, roles
from app.assembly.models import AsmAttachment, AsmBody, AsmMeeting
from app.coachpay.models import CpDeclaration
from app.commands import REGISTRY
from app.docslink import client as docs_client
from app.docslink import core, sync
from app.docslink.kinds import KINDS
from app.docslink.models import DocsCopy
from app.donations.models import DonDonor, DonReceipt
from app.models import AdminUser, AuditLog, Member, MemberDocument, StoredFile
from app.pettycash.models import PcBox, PcEntry, PcKeeper
from app.privacy import texts
from app.qualifications.models import QualRecord, QualType

from .conftest import make_client
from .test_registry import account

API = "/api/v1"
TOKEN = "app_" + "s" * 43
DOCS = "http://docs:8080"
MODULES = {k.module: True for k in KINDS.values() if k.module}


class FakeDocs:
    def __init__(self) -> None:
        self.docs: dict[str, dict] = {}
        self.trash: dict[str, dict] = {}
        self.link: dict | None = None
        self.quarantine: list[str] = []
        self.calls: list[tuple[str, str]] = []
        self.down = False
        self.answers: list = []  # (path part, status, body or None for "stored, but the answer got lost"), used once
        self.ids = itertools.count(1)

    def __call__(self, method, url, body, headers, timeout):
        u = urlsplit(url)
        path = u.path.removeprefix("/api/v1")
        self.calls.append((method, path))
        if self.down:
            raise docs_client.DocsError("docs_unreachable", "ConnectionRefusedError")
        if headers["Authorization"] != f"Bearer {TOKEN}":
            return 401, b'{"detail": "no", "code": "unauthenticated"}'
        for planned in list(self.answers):
            if planned[0] in path:
                self.answers.remove(planned)
                if planned[2] is None:
                    self.handle(method, path, parse_qs(u.query), json.loads(body or b"{}"))
                    raise docs_client.DocsError("docs_unreachable", "TimeoutError")
                return planned[1], json.dumps(planned[2]).encode()
        status, answer = self.handle(method, path, parse_qs(u.query), json.loads(body or b"{}"))
        return status, json.dumps(answer).encode() if answer is not None else b""

    def handle(self, method, path, query, p):
        parts = path.strip("/").split("/")
        if path == "/apps/links":
            self.link = p
            return 200, {"app": "vereinsheim"}
        if method == "GET" and path == "/documents":
            assert query["owner_app"] == ["vereinsheim"]
            items = [d for d in self.docs.values()
                     if query.get("external_ref_id", [d["external_ref"]["id"]])[0] == d["external_ref"]["id"]]
            at, limit = int(query["offset"][0]), int(query["limit"][0])
            return 200, {"total": len(items), "items": items[at:at + limit]}
        if path == "/documents/upload-base64":
            data = base64.b64decode(p["content_base64"])
            sha = hashlib.sha256(data).hexdigest()
            if b"BAD" in data:
                self.quarantine.append("q1")
                return 202, {"detail": "held", "code": "quarantined", "quarantine_id": "q1",
                             "check": {"status": "quarantined", "reasons": ["Active content."]}}
            for d in self.docs.values():
                if (d["external_ref"], d["sha"]) == (p["external_ref"], sha):
                    return 409, {"detail": "there", "code": "duplicate", "document_id": d["id"]}
            new = str(next(self.ids))
            self.docs[new] = {"id": new, "title": p["title"], "external_ref": p["external_ref"], "bound_at": None,
                              "sha": sha, "data": data.decode("latin-1"), "filename": p["filename"]}
            return 200, self.docs[new]
        if parts[0] == "quarantine":
            self.quarantine.remove(parts[1])
            return 204, None
        if parts[1] not in self.docs:
            return 404, {"detail": "not found", "code": "not_found"}
        if method == "DELETE":
            self.trash[parts[1]] = self.docs.pop(parts[1])
            return 200, {"message": "ok"}
        assert parts[2] == "bind"
        self.docs[parts[1]]["bound_at"] = "2026-12-22T00:00:00"
        return 200, self.docs[parts[1]]

    @property
    def titles(self) -> set[str]:
        return {d["title"] for d in self.docs.values()}


@pytest.fixture
def docs(monkeypatch) -> FakeDocs:
    fake = FakeDocs()
    monkeypatch.setattr(docs_client, "TRANSPORT", [fake])
    return fake


@pytest.fixture
def club(admin):
    assert admin.patch(f"{API}/club/modules", json=MODULES).status_code == 200
    return admin


def ok(r):
    assert r.status_code == 200, r.text
    return r.json()


def connect(c, **changes):
    return c.post(f"{API}/docs/link", json={"url": DOCS, "own_url": "http://vereinsheim:8000", "token": TOKEN,
                                            **changes})


def link(c) -> dict:
    return ok(c.get(f"{API}/docs/link"))


def everything_on(c) -> None:
    ok(c.patch(f"{API}/docs/link", json={"kinds": dict.fromkeys(KINDS, True)}))


def copies() -> list[DocsCopy]:
    with db.session() as s:
        return list(s.scalars(select(DocsCopy).order_by(DocsCopy.id)))


def file(s, name: str, data: bytes = b"%PDF one") -> int:
    return filestore.store().save(s, name, "application/pdf", data, True, "test").id


def entry(s, box: PcBox, number: int = 1, data: bytes = b"%PDF receipt") -> PcEntry:
    e = PcEntry(box_id=box.id, number=number, label=f"B-{number}", day="2026-03-12", direction="out", amount=500,
                text="Bälle", receipt_file_id=file(s, f"r{number}.pdf", data), editable_until="2099-01-01T00:00:00")
    s.add(e)
    s.flush()
    return e


def kiosk(s) -> PcBox:
    box = PcBox(name="Kiosk", opening_on="2026-01-01")
    s.add(box)
    s.flush()
    return box


def one_receipt(data: bytes = b"%PDF receipt") -> int:
    with db.session(write=True) as s:
        return entry(s, kiosk(s), data=data).receipt_file_id


def one_of_each() -> dict[str, tuple[str, int]]:
    """A document of every kind; returns the path of its download here and its file."""
    with db.session(write=True) as s:
        m = Member(first_name="Mia", last_name="Muster", joined_on="2026-01-01")
        body = AsmBody(name="Mitgliederversammlung", kind="general")
        donor = DonDonor(name="Erika Extern")
        kind = QualType(name="C-Trainer")
        s.add_all([m, body, donor, kind])
        s.flush()
        e = entry(s, kiosk(s))
        meeting = AsmMeeting(body_id=body.id, title="Jahreshauptversammlung", day="2026-03-01", status="closed",
                             file_id=file(s, "minutes.pdf"))
        s.add(meeting)
        s.flush()
        attachment = AsmAttachment(meeting_id=meeting.id, file_id=file(s, "budget.pdf"), name="Haushalt.pdf")
        receipt = DonReceipt(number="2026-0001", year=2026, seq=1, kind="money", donor_id=donor.id,
                             donor_name="Erika Extern", issued_on="2026-03-01", period_start="2026-03-01",
                             period_end="2026-03-01", total=5000, currency="EUR", file_id=file(s, "z.pdf"))
        paper = MemberDocument(member_id=m.id, kind="application", file_id=file(s, "application.pdf"))
        declaration = CpDeclaration(member_id=m.id, year=2026, declared_on="2026-01-05", recorded_by="anna",
                                    file_id=file(s, "d.pdf"))
        proof = QualRecord(member_id=m.id, type_id=kind.id, obtained_on="2026-01-05", scan_file_id=file(s, "q.pdf"))
        s.add_all([attachment, receipt, paper, declaration, proof])
        s.flush()
        return {
            "receipt": (f"/pettycash/entries/{e.id}/receipt", e.receipt_file_id),
            "minutes": (f"/assembly/meetings/{meeting.id}/minutes.pdf", meeting.file_id),
            "attachment": (f"/assembly/attachments/{attachment.id}/file", attachment.file_id),
            "donation": (f"/donations/receipts/{receipt.id}/file", receipt.file_id),
            "membership": (f"/members/{m.id}/documents/{paper.id}", paper.file_id),
            "declaration": (f"/coachpay/declarations/{declaration.id}/file", declaration.file_id),
            "qualification": (f"/qualifications/records/{proof.id}/scan", proof.scan_file_id),
        }


def ask(docs: FakeDocs, login: str, refs: list[dict], token: str | None = None, **headers) -> dict | int:
    r = make_client().post(f"{API}/docs/can-read", json={"user": login, "refs": refs}, headers={
        "Authorization": f"Bearer {token or docs.link['token']}", **headers})
    return r.json()["allow"] if r.status_code == 200 else r.status_code


def refs_of(docs: FakeDocs) -> list[dict]:
    return [d["external_ref"] for d in docs.docs.values()]


# --- sending ----------------------------------------------------------------------------------------------------------

def test_without_a_link_nothing_happens(club, docs):
    one_receipt()
    sync.run()
    assert docs.calls == [] and copies() == [] and link(club)["connected"] is False


def test_only_the_chosen_kinds_go_to_docs_and_stay_encrypted_here(club, docs):
    """Kristian, 2026-12-22: "Arten einzeln wählbar"; receipts, minutes and donation receipts are chosen at first."""
    made = one_of_each()
    ok(connect(club))
    sync.run()
    assert docs.titles == {"Beleg Kiosk B-1 · 12.03.2026 · Bälle", "Protokoll · Jahreshauptversammlung · 01.03.2026",
                           "Zuwendungsbestätigung 2026-0001 · Erika Extern"} or docs.titles == {
        "Receipt Kiosk B-1 · 12 March 2026 · Bälle", "Minutes · Jahreshauptversammlung · 1 March 2026",
        "Donation receipt 2026-0001 · Erika Extern"}
    assert all(d["bound_at"] and d["data"].startswith("%PDF") for d in docs.docs.values())
    everything_on(club)
    sync.run()
    assert len(docs.docs) == len(KINDS) == len(made) and {c.state for c in copies()} == {"stored"}
    assert {(k["kind"], k["stored"]) for k in link(club)["kinds"]} == {(k, 1) for k in KINDS}
    with db.session() as s:
        for f in s.scalars(select(StoredFile)):
            assert b"%PDF" not in (filestore._folder()._path(f)).read_bytes()


def test_files_that_are_no_documents_never_go(club, docs):
    """SEPA files, statements, pictures and prepared downloads are referenced by no kind."""
    with db.session(write=True) as s:
        file(s, "sepa-2026.xml", b"<Document/>")
    ok(connect(club))
    everything_on(club)
    sync.run()
    assert docs.docs == {} and copies() == []


def test_a_kind_switched_off_leaves_docs(club, docs):
    one_of_each()
    ok(connect(club))
    sync.run()
    ok(club.patch(f"{API}/docs/link", json={"kinds": {"receipt": False}}))
    sync.run()
    assert len(docs.docs) == 2 and not any("Kiosk" in x for x in docs.titles) and len(docs.trash) == 1


def test_a_deleted_or_replaced_document_leaves_docs(club, docs):
    old = one_receipt()
    ok(connect(club))
    sync.run()
    with db.session(write=True) as s:
        e = s.scalars(select(PcEntry)).one()
        e.receipt_file_id = file(s, "better.pdf", b"%PDF better")
        s.flush()
        filestore.delete(s, s.get(StoredFile, old))
    sync.run()
    assert [d["data"] for d in docs.docs.values()] == ["%PDF better"] and len(docs.trash) == 1


def test_docs_away_then_back(club, docs, monkeypatch):
    """Nothing is lost while Docs is down, the page says so, and the tries get rarer."""
    ok(connect(club))
    one_receipt()
    docs.down = True
    sync.run()
    state = link(club)
    assert "ConnectionRefusedError" in state["error"] and state["next_try_at"]
    calls = len(docs.calls)
    sync.run()  # too early
    assert len(docs.calls) == calls
    docs.down = False
    ok(club.post(f"{API}/docs/link/run", json={}))
    sync.run()
    assert len(docs.docs) == 1 and link(club)["error"] == "" and link(club)["last_ok_at"]


def test_a_lost_answer_makes_no_second_copy(club, docs):
    one_receipt()
    ok(connect(club))
    docs.answers.append(("upload", 0, None))
    sync.run()
    assert len(docs.docs) == 1 and copies()[0].state == "waiting"
    ok(club.post(f"{API}/docs/link/run", json={}))
    sync.run()
    assert len(docs.docs) == 1 and copies()[0].state == "stored"


def test_a_copy_whose_answer_got_lost_goes_with_its_document(club, docs):
    one_receipt()
    ok(connect(club))
    docs.answers.append(("upload", 0, None))
    sync.run()
    ok(club.patch(f"{API}/docs/link", json={"kinds": {"receipt": False}}))
    with db.session(write=True) as s:
        core.store_state(s, core.DocsState(checked_on="2999-01-01"))
    sync.run()
    assert docs.docs == {} and copies() == []


def test_a_document_docs_refuses_is_named_and_does_not_stay_there(club, docs):
    one_receipt(b"%PDF BAD")
    ok(connect(club))
    sync.run()
    state = link(club)
    assert state["refused"] == [{"kind": "receipt", "name": "r1.pdf", "reason": "held"}] or \
        state["refused"][0]["reason"] == "Active content."
    assert docs.quarantine == [] and docs.docs == {} and state["error"] == ""
    before = len(docs.calls)
    sync.run()
    assert len(docs.calls) == before  # not again and again


def test_one_stumble_does_not_stop_the_others(club, docs):
    with db.session(write=True) as s:
        box = kiosk(s)
        for n in range(1, 4):
            entry(s, box, n, b"%%PDF %d" % n)
    ok(connect(club))
    docs.answers.append(("upload", 500, {"detail": "oops"}))
    sync.run()
    assert len(docs.docs) == 2 and sorted(c.state for c in copies()) == ["stored", "stored", "waiting"]


def test_what_docs_lost_is_sent_again(club, docs):
    """Docs went back to a backup of its own."""
    one_receipt()
    ok(connect(club))
    sync.run()
    docs.docs.clear()
    with db.session(write=True) as s:
        core.store_state(s, core.load_state(s).model_copy(update={"checked_on": "2026-01-01"}))
    sync.run()
    assert len(docs.docs) == 1


def test_more_documents_than_one_page(club, docs, monkeypatch):
    monkeypatch.setattr(docs_client, "PAGE", 2)
    with db.session(write=True) as s:
        box = kiosk(s)
        for n in range(1, 6):
            entry(s, box, n, b"%%PDF %d" % n)
    ok(connect(club))
    sync.run()
    ok(club.post(f"{API}/docs/link/run", json={}))
    sync.run()
    assert len(docs.docs) == 5 and docs.trash == {}


# --- connecting and disconnecting -------------------------------------------------------------------------------------

@pytest.mark.parametrize(("url", "code"), [
    ("ftp://docs", "docs_bad_url"), ("http://user:pw@docs", "docs_bad_url"), ("http://docs?x", "docs_bad_url"),
    ("http://docs:99999", "docs_bad_url"), ("http://docs.example.org", "docs_plain_http"),
    ("http://8.8.8.8", "docs_plain_http")])
def test_addresses_that_do_not_work_or_leak(club, docs, url, code):
    r = connect(club, url=url)
    assert (r.status_code, r.json()["code"]) == (422, code) and docs.calls == []


@pytest.mark.parametrize("url", ["https://docs.example.org/", "http://192.168.1.5:8080", "http://docs.fritz.box",
                                 "http://[fd00::1]:8080"])
def test_addresses_that_work(club, docs, url):
    ok(connect(club, url=url))
    assert link(club)["url"] == url.rstrip("/")


@pytest.mark.parametrize(("answer", "code"), [
    ((403, {"code": "links_by_app"}), "docs_wrong_app"), ((409, {"code": "env_link"}), "docs_env_link"),
    ((404, {}), "docs_too_old"), ((400, {"detail": "no"}), "docs_refused")])
def test_a_refused_link_says_what_to_do(club, docs, answer, code):
    docs.answers.append(("/apps/links", *answer))
    assert connect(club).json()["code"] == code and link(club)["connected"] is False


def test_wrong_token_and_no_token(club, docs):
    assert connect(club, token="x" * 30).json()["code"] == "docs_unauthorized"
    assert connect(club, token="").json()["code"] == "docs_token_missing"


def test_the_token_is_stored_encrypted_and_never_answered(club, docs):
    ok(connect(club))
    with db.session() as s:
        stored = core.load(s).model_dump_json()
        audit = [a.detail for a in s.scalars(select(AuditLog).where(AuditLog.command.like("docs_%")))]
    for secret in (TOKEN, docs.link["token"]):
        assert secret not in stored and secret not in json.dumps(link(club)) and secret not in str(audit)
    assert len(audit) == 1


def test_a_link_set_on_docs_server(club, docs):
    """DOCS_APP_VEREINSHEIM_CAN_READ_TOKEN: Docs keeps its own, so Vereinsheim is told it."""
    ok(connect(club, read_token="r" * 40))
    assert docs.link is None
    r = make_client().post(f"{API}/docs/can-read", json={"user": "anna", "refs": []},
                           headers={"Authorization": f"Bearer {'r' * 40}"})
    assert r.json() == {"allow": {}}


def test_documents_of_another_vereinsheim_are_named_first(club, docs):
    """A second copy of the club (a trial on another server) must not clear away the first one's documents."""
    docs.docs["9"] = {"id": "9", "title": "x", "external_ref": {"id": "other"}, "bound_at": "x", "sha": ""}
    r = connect(club)
    assert (r.status_code, r.json()["code"], r.json()["count"]) == (409, "docs_unknown_documents", 1)
    ok(connect(club, remove_unknown=True))
    sync.run()
    assert "9" in docs.trash


def test_disconnecting_removes_the_copies(club, docs):
    one_of_each()
    ok(connect(club))
    sync.run()
    assert ok(club.post(f"{API}/docs/link/disconnect", json={}))["leaving"] is True
    assert connect(club).json()["code"] == "docs_leaving"
    assert ask(docs, "anna", refs_of(docs)) == 401
    sync.run()
    assert docs.docs == {} and copies() == [] and link(club)["connected"] is False
    with db.session() as s:
        assert len(list(s.scalars(select(StoredFile)))) == len(KINDS)


def test_disconnecting_from_a_docs_that_is_gone(club, docs):
    one_receipt()
    ok(connect(club))
    sync.run()
    docs.down = True
    assert ok(club.post(f"{API}/docs/link/disconnect", json={"leave_copies": True}))["connected"] is False
    assert copies() == []


def test_another_docs_only_after_disconnecting(club, docs):
    one_receipt()
    ok(connect(club))
    sync.run()
    assert connect(club, url="http://other:8080").json()["code"] == "docs_other_address"
    ok(connect(club, own_url="http://renamed:8000", token=""))
    assert docs.link["url"] == "http://renamed:8000"


def test_the_address_for_the_browser_is_only_a_link(club, docs):
    assert connect(club, web_url="javascript:alert(1)").json()["code"] == "docs_bad_url"
    ok(connect(club, web_url="http://docs.example.org/"))  # never called, so no rule about encryption
    assert link(club)["web_url"] == "http://docs.example.org"


# --- who may read -----------------------------------------------------------------------------------------------------

def test_docs_lets_everyone_read_exactly_what_they_may_download_here(club, docs):
    """For every role and kind: Docs' question gets yes exactly when the download of the same document works."""
    made = one_of_each()
    ok(connect(club))
    everything_on(club)
    sync.run()
    by_kind = {d["external_ref"]["kind"]: d["external_ref"] for d in docs.docs.values()}
    wrong = []
    for role in (*roles.ROLES, "none"):
        c = account(club, f"d-{role}", [] if role == "none" else [role])
        allow = ask(docs, f"d-{role}", list(by_kind.values()))
        for kind, (path, _) in made.items():
            may = c.get(API + path).status_code == 200
            if allow[f"{kind}:{by_kind[kind]['id']}"] != may:
                wrong.append((role, kind, may))
    assert wrong == []
    assert all(ask(docs, "ANNA", list(by_kind.values())).values())  # logins do not mind case


def test_the_kinds_download_command_exists():
    for kind in KINDS.values():
        assert REGISTRY[kind.command].output is None and not REGISTRY[kind.command].path.startswith("/public/")


def test_a_keeper_reads_the_receipts_of_their_own_box_only(club, docs):
    account(club, "kim", ["pettycash"])
    with db.session(write=True) as s:
        own, other = kiosk(s), PcBox(name="Fest", opening_on="2026-01-01")
        s.add(other)
        s.flush()
        kim = s.scalars(select(AdminUser).where(AdminUser.login == "kim")).one()
        s.add(PcKeeper(box_id=own.id, admin_user_id=kim.id))
        entry(s, own, 1, b"%PDF own")
        entry(s, other, 2, b"%PDF other")
    ok(connect(club))
    sync.run()
    allow = ask(docs, "kim", refs_of(docs))
    assert {d["data"]: allow[f"receipt:{d['external_ref']['id']}"] for d in docs.docs.values()} == {
        "%PDF own": True, "%PDF other": False}


def test_archived_members_documents_and_switched_off_modules(club, docs):
    made = one_of_each()
    ok(connect(club))
    everything_on(club)
    sync.run()
    refs = refs_of(docs)
    account(club, "mo", ["messages"])
    assert [k for k, v in ask(docs, "mo", refs).items() if v and k.startswith("membership")]
    with db.session(write=True) as s:
        m = s.scalars(select(Member)).one()
        m.left_on, m.archived_on = "2026-02-01", "2026-03-01"
    assert not any(ask(docs, "mo", refs).values())
    assert any(k.startswith("membership") and v for k, v in ask(docs, "anna", refs).items())
    ok(club.patch(f"{API}/club/modules", json={"donations": False}))
    assert not any(v for k, v in ask(docs, "anna", refs).items() if k.startswith("donation"))
    assert made


def test_a_document_deleted_here_is_closed_there_at_once(club, docs):
    one_receipt()
    ok(connect(club))
    sync.run()
    refs = refs_of(docs)
    assert all(ask(docs, "anna", refs).values())
    ok(club.patch(f"{API}/docs/link", json={"kinds": {"receipt": False}}))
    assert not any(ask(docs, "anna", refs).values())  # before the copy is removed


def test_unknown_people_references_and_apps_get_no(club, docs):
    one_receipt()
    ok(connect(club))
    sync.run()
    ref = refs_of(docs)[0]
    key = f"receipt:{ref['id']}"
    assert ask(docs, "nobody", [ref]) == {key: False} and ask(docs, "", [ref]) == {key: False}
    assert ask(docs, "anna", [{**ref, "app": "erp"}]) == {key: False}
    assert ask(docs, "anna", [{**ref, "kind": "minutes"}]) == {f"minutes:{ref['id']}": False}
    assert ask(docs, "anna", [{"app": "vereinsheim", "kind": "docs-link-test", "id": "0"}]) == {
        "docs-link-test:0": False}
    account(club, "gone", ["board"])
    people = ok(club.get(f"{API}/admin-users"))
    who = next(u for u in people["items"] if u["login"] == "gone")
    ok(club.patch(f"{API}/admin-users/{who['id']}", json={"disabled": True}))
    assert ask(docs, "gone", [ref]) == {key: False}


def test_docs_network_reaches_the_question_and_nothing_else(club, docs, monkeypatch):
    """compose.docs.yaml: Docs' network is one the administration never answers to."""
    from fastapi.testclient import TestClient

    from app import config
    from app.main import create_app

    monkeypatch.setenv("VH_UNTRUSTED_NETS", "172.31.253.0/24")
    config.settings.cache_clear()
    ok(connect(club))
    c = TestClient(create_app(), client=("172.31.253.3", 50000))
    r = c.post(f"{API}/docs/can-read", json={"user": "anna", "refs": []},
               headers={"Authorization": f"Bearer {docs.link['token']}"})
    assert r.status_code == 200
    assert c.post(f"{API}/auth/login", json={"login": "anna", "password": "correct horse battery"}).status_code in (
        403, 404)


def test_the_question_needs_its_own_token_and_not_the_public_site(club, docs):
    ok(connect(club))
    assert ask(docs, "anna", [], token="x" * 43) == 401
    assert ask(docs, "anna", [], token=TOKEN) == 401  # the service token is for the other direction
    assert ask(docs, "anna", [], **{"X-Vereinsheim-Site": "public"}) == 404
    r = make_client().post(f"{API}/docs/can-read", json={"odd": 1})
    assert r.status_code == 401  # nothing about the input to strangers
    assert ask(docs, "anna", [{"kind": "receipt", "id": str(n)} for n in range(201)]) == 422
    # and Docs' token opens nothing else
    c = make_client()
    c.headers["Authorization"] = f"Bearer {docs.link['token']}"
    assert c.get(f"{API}/members").status_code == 401


# --- keys and backups -------------------------------------------------------------------------------------------------

def test_rotate_key_keeps_the_link(club, docs, monkeypatch):
    import os

    from app import cli, config, crypto

    ok(connect(club))
    monkeypatch.setenv("VH_DATA_KEY", f"{Fernet.generate_key().decode()},{os.environ['VH_DATA_KEY']}")
    config.settings.cache_clear()
    crypto._fernet.cache_clear()
    assert cli.main(["rotate-key"]) == 0
    monkeypatch.setenv("VH_DATA_KEY", os.environ["VH_DATA_KEY"].split(",")[0])
    config.settings.cache_clear()
    crypto._fernet.cache_clear()
    with db.session() as s:
        assert core.client(core.load(s))._headers["Authorization"] == f"Bearer {TOKEN}"


def restored(club) -> None:
    name = ok(club.get(f"{API}/backup"))["backups"][0]
    ok(club.post(f"{API}/backup/files/{name['name']}/restore", json={"confirm": name["day"]}))
    job = backup.wait_for_job()
    assert job.ok, (job.code, job.args)


def test_after_a_restore_the_link_waits_for_the_board(club, docs):
    """The restored state may be older than Docs: nothing is removed there before the board has seen how much."""
    ok(club.post(f"{API}/backup/key", json={"passphrase": "correct horse battery staple"}))
    one_receipt()
    ok(connect(club))
    sync.run()
    ok(club.post(f"{API}/backup/run", json={"push": False}))
    assert backup.wait_for_job().ok
    with db.session(write=True) as s:
        entry(s, s.scalars(select(PcBox)).one(), 2, b"%PDF later")
    sync.run()
    assert len(docs.docs) == 2
    restored(club)
    assert link(club)["paused"] is True
    before = len(docs.calls)
    sync.run()
    assert len(docs.calls) == before and ask(docs, "anna", refs_of(docs)) == 401
    r = club.post(f"{API}/docs/link/run", json={})
    assert (r.json()["code"], r.json()["count"]) == ("docs_unknown_documents", 1)
    ok(club.post(f"{API}/docs/link/run", json={"remove_unknown": True}))
    sync.run()
    assert [d["data"] for d in docs.docs.values()] == ["%PDF receipt"]


def test_a_backup_tried_out_elsewhere_does_not_know_the_link():
    link_ = core.DocsConfig(url=DOCS, token_enc="x").model_dump_json()
    assert core.after_restore(link_, None, had_database=True) is None
    own = core.after_restore(link_, core.DocsConfig(url="http://own").model_dump_json(), had_database=True)
    assert '"http://own"' in own and '"paused":true' in own
    assert '"paused":true' in core.after_restore(link_, None, had_database=False)


# --- the privacy notice -----------------------------------------------------------------------------------------------

def test_the_privacy_notice_names_what_goes_to_docs(club, docs):
    def text(lang: str) -> str:
        return ok(club.get(f"{API}/privacy/draft"))["text"][lang]

    assert "Dokumentenablage" not in text("de")
    ok(connect(club))
    assert "(Software Docs): Kassenbelege, Protokolle, Zuwendungsbestätigungen." in text("de")
    everything_on(club)
    assert "membership applications and other papers of the membership" in text("en")
    ok(club.patch(f"{API}/club/modules", json={"donations": False}))
    assert "Zuwendungsbestätigungen." not in text("de").split("(Software Docs)")[1].split("Zweck")[0]
    assert set(texts.DOCS_KINDS) == set(KINDS)
