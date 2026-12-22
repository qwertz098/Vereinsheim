"""The link to Docs (decisions 2026-12-20 and 2026-12-22): readable copies of the chosen kinds of documents in Docs,
sent and removed in the background, and the search that shows what one may open here. `FakeDocs` answers like the real
one where it matters (tried against qwertz098/Docs, 2026-12-22)."""

import base64
import hashlib
import io
import itertools
import json
import socket
import threading
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from cryptography.fernet import Fernet
from PIL import Image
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
        self.readers: bool | None = None
        self.asked: list[dict] = []  # searches
        self.quarantine: list[str] = []
        self.reads: dict = {"doc_date": "2026-03-12", "amount": 17.96, "currency": "EUR", "correspondent": "REWE"}
        self.unsure: set[str] = set()
        self.inspected: list[dict] = []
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
        if path == "/apps/readers":
            self.readers = p["allow"]
            return 200, {"app": "vereinsheim", "readers": p["allow"]}
        if method == "GET" and path == "/documents":
            assert query["owner_app"] == ["vereinsheim"]
            items = [d for d in self.docs.values()
                     if all(query.get(f"external_ref_{k}", [v])[0] == v for k, v in d["external_ref"].items())
                     and query.get("q", [""])[0].lower() in d.get("data", "").lower()]
            if "q" in query:
                self.asked.append(query)
                items = [{**d, "snippet": f"… {d['data']} …"} for d in items]
            at, limit = int(query["offset"][0]), int(query["limit"][0])
            return 200, {"total": len(items), "items": items[at:at + limit]}
        if path == "/files/inspect":
            self.inspected.append(p)
            read = {"suggestions": {k: {"value": v, "check": "check" if k in self.unsure else "found"}
                                    for k, v in self.reads.items()}}
            return 200, {"filename": p["filename"], "check": {"status": "clean", "reasons": []}, "read": read}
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
        if method == "PATCH":
            self.docs[parts[1]]["title"] = p["title"]
            return 200, self.docs[parts[1]]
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
    return c.post(f"{API}/docs/link", json={"url": DOCS, "token": TOKEN, **changes})


def link(c) -> dict:
    return ok(c.get(f"{API}/docs/link"))


def everything_on(c) -> None:
    ok(c.patch(f"{API}/docs/link", json={"kinds": dict.fromkeys(KINDS, True)}))


def copies() -> list[DocsCopy]:
    with db.session() as s:
        return list(s.scalars(select(DocsCopy).order_by(DocsCopy.id)))


def file(s, name: str, data: bytes = b"%PDF one") -> int:
    return filestore.store().save(s, name, "application/pdf", data, "test").id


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


def search(c, q: str = "%PDF") -> dict[str, list[dict]] | str:
    """The hits by kind, or the code of the refusal."""
    r = c.post(f"{API}/documents/search", json={"q": q})
    return {k["kind"]: k["items"] for k in r.json()["kinds"]} if r.status_code == 200 else r.json()["code"]


def offered(c) -> bool:
    return "documents.search" in ok(c.get(f"{API}/me"))["rights"]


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
    assert docs.titles == {"Receipt Kiosk B-1 · 12 March 2026 · Bälle",
                           "Minutes · Jahreshauptversammlung · 1 March 2026",
                           "Donation receipt 2026-0001 · Erika Extern"}
    assert all(d["bound_at"] and d["data"].startswith("%PDF") for d in docs.docs.values())
    everything_on(club)
    sync.run()
    assert len(docs.docs) == len(KINDS) == len(made) and {c.state for c in copies()} == {"stored"}
    assert {(k["kind"], k["stored"]) for k in link(club)["kinds"]} == {(k, 1) for k in KINDS}
    with db.session() as s:
        for f in s.scalars(select(StoredFile)):
            assert b"%PDF" not in (filestore._folder()._path(f.location)).read_bytes()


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
    assert state["refused"] == [{"kind": "receipt", "name": "r1.pdf", "reason": "held"}]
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
    ((403, {"code": "app_only"}), "docs_wrong_app"), ((405, {}), "docs_too_old"),
    ((404, {}), "docs_too_old"), ((400, {"detail": "no"}), "docs_refused")])
def test_a_refused_link_says_what_to_do(club, docs, answer, code):
    docs.answers.append(("/apps/readers", *answer))
    assert connect(club).json()["code"] == code and link(club)["connected"] is False


def test_wrong_token_and_no_token(club, docs):
    assert connect(club, token="x" * 30).json()["code"] == "docs_unauthorized"
    assert connect(club, token="").json()["code"] == "docs_token_missing"


def test_the_token_is_stored_encrypted_and_never_answered(club, docs):
    ok(connect(club))
    with db.session() as s:
        stored = core.load(s).model_dump_json()
        audit = [a.detail for a in s.scalars(select(AuditLog).where(AuditLog.command.like("docs_%")))]
    assert TOKEN not in stored and TOKEN not in json.dumps(link(club)) and TOKEN not in str(audit)
    assert len(audit) == 1


def test_docs_is_told_that_its_administrators_may_give_groups_the_right_to_read(club, docs):
    """Kristian, 2026-12-22: "Bestimmte rechte in Docs sollten dort natürlich auch den Zugriff ermöglichen, zumindest
    lesend". Docs is given no address and no token of this server."""
    ok(connect(club))
    assert docs.readers is True and not [c for c in docs.calls if "links" in c[1]]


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
    assert search(club) == "docs_search_off" and not offered(club)
    sync.run()
    assert docs.docs == {} and copies() == [] and link(club)["connected"] is False
    assert docs.readers is False  # whoever connects next starts with no group reading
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
    ok(connect(club, token=""))  # the stored token stays


# --- searching --------------------------------------------------------------------------------------------------------

def test_everyone_finds_exactly_what_they_may_download_here(club, docs):
    """Kristian, 2026-12-22, on access through Vereinsheim instead of accounts in Docs: "Ja". For every role and kind: a
    hit exactly when the download works, and the hit's path is that download."""
    made = one_of_each()
    ok(connect(club))
    everything_on(club)
    sync.run()
    wrong = []
    for role in (*roles.ROLES, "none"):
        c = account(club, f"d-{role}", [] if role == "none" else [role])
        may = {kind: path for kind, (path, _) in made.items() if c.get(API + path).status_code == 200}
        found = search(c)
        if found == "docs_search_off":
            found = {}
        if {kind: hits[0]["path"] for kind, hits in found.items()} != may or (may and not offered(c)):
            wrong.append((role, may, found))
    assert wrong == []
    assert len(search(club)) == len(KINDS)


def test_the_kinds_download_command_exists():
    for kind in KINDS.values():
        assert REGISTRY[kind.command].output is None and not REGISTRY[kind.command].path.startswith("/public/")


def test_a_keeper_finds_the_receipts_of_their_own_box_only(club, docs):
    kim_c = account(club, "kim", ["pettycash"])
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
    assert [h["text"] for h in search(kim_c)["receipt"]] == ["… %PDF own …"]
    assert len(search(club)["receipt"]) == 2


def test_archived_members_documents_and_switched_off_modules(club, docs):
    one_of_each()
    ok(connect(club))
    everything_on(club)
    sync.run()
    mo = account(club, "mo", ["messages"])
    assert search(mo)["membership"]
    with db.session(write=True) as s:
        m = s.scalars(select(Member)).one()
        m.left_on, m.archived_on = "2026-02-01", "2026-03-01"
    assert "membership" not in search(mo) and "membership" in search(club)
    ok(club.patch(f"{API}/club/modules", json={"donations": False}))
    assert "donation" not in search(club)


def test_a_document_is_not_found_once_its_kind_is_off_or_it_is_deleted(club, docs):
    """At once, before the copy is removed."""
    old = one_receipt()
    ok(connect(club))
    sync.run()
    assert search(club)["receipt"]
    with db.session(write=True) as s:
        s.scalars(select(PcEntry)).one().receipt_file_id = file(s, "new.pdf")
        s.flush()
        filestore.delete(s, s.get(StoredFile, old))
    assert search(club) == {}
    ok(club.patch(f"{API}/docs/link", json={"kinds": dict.fromkeys(KINDS, False)}))
    assert search(club) == "docs_search_off" and not offered(club) and docs.docs


def test_a_hit_docs_should_not_have_answered_is_dropped(club, docs):
    """What Docs says is never taken for a right: an unknown reference or one of another kind is left out."""
    one_of_each()
    ok(connect(club))
    sync.run()
    minutes = next(d for d in docs.docs.values() if d["external_ref"]["kind"] == "minutes")
    for ref in ("999", minutes["external_ref"]["id"]):
        docs.docs[f"x{ref}"] = {**minutes, "external_ref": {"app": "vereinsheim", "kind": "receipt", "id": ref}}
    assert len(search(club)["receipt"]) == 1


def test_many_hits_the_first_of_each_kind(club, docs, monkeypatch):
    from app.docslink import search as docs_search

    monkeypatch.setattr(docs_search, "SHOWN", 3)
    monkeypatch.setattr(docs_search, "STEP", 2)
    with db.session(write=True) as s:
        box = kiosk(s)
        for n in range(1, 5):
            entry(s, box, n, b"%%PDF ball %d" % n)
    ok(connect(club))
    sync.run()

    def kind(q: str) -> dict:
        return ok(club.post(f"{API}/documents/search", json={"q": q}))["kinds"][0]

    assert (len(kind("ball")["items"]), kind("ball")["more"]) == (3, True)
    assert (len(kind("ball 2")["items"]), kind("ball 2")["more"]) == (1, False)
    monkeypatch.setattr(docs_search, "SHOWN", 4)
    assert (len(kind("ball")["items"]), kind("ball")["more"]) == (4, False)


def test_more_hits_than_are_looked_through_are_named(club, docs, monkeypatch):
    """Review of the search, 3: a keeper's own receipts may rank behind the best 500; "more" is said only of hits they
    may open."""
    from app.docslink import search as docs_search

    monkeypatch.setattr(docs_search, "STEP", 2)
    monkeypatch.setattr(docs_search, "MOST", 4)
    kim = account(club, "kim", ["pettycash"])
    with db.session(write=True) as s:
        own, other = kiosk(s), PcBox(name="Fest", opening_on="2026-01-01")
        s.add(other)
        s.flush()
        who = s.scalars(select(AdminUser.id).where(AdminUser.login == "kim")).one()
        s.add(PcKeeper(box_id=own.id, admin_user_id=who))
        for n in range(1, 6):
            entry(s, other, n, b"%%PDF ball %d" % n)
    ok(connect(club))
    sync.run()
    found = ok(kim.post(f"{API}/documents/search", json={"q": "ball"}))["kinds"]
    assert found == [{"kind": "receipt", "items": [], "more": False, "cut": True}]


def test_a_slow_docs_does_not_block_the_server(club, docs, monkeypatch):
    """Review of the search, 2: one deadline for all questions of a search, and few searches at once."""
    from app.docslink import search as docs_search

    one_receipt()
    ok(connect(club))
    sync.run()
    given: list[float] = []

    def slow(method, url, body, headers, timeout):
        given.append(timeout)
        return docs(method, url, body, headers, timeout)

    monkeypatch.setattr(docs_client, "TRANSPORT", [slow])
    assert search(club)["receipt"] and max(given) <= docs_search.WITHIN
    monkeypatch.setattr(docs_search, "WITHIN", 0.0)
    assert search(club) == "docs_unreachable"
    monkeypatch.setattr(docs_search, "AT_ONCE", threading.BoundedSemaphore(1))
    with docs_search.AT_ONCE:
        assert search(club) == "docs_search_busy"
    assert search(club) == "docs_unreachable"  # given back after an error too


def test_signs_alone_are_no_search(club, docs):
    """Review of the search, 4: Docs takes them for "everything"."""
    one_receipt()
    ok(connect(club))
    sync.run()
    for q in ("??", '""', "§§"):
        assert club.post(f"{API}/documents/search", json={"q": q}).status_code == 422
    assert docs.asked == []


def test_searching_while_docs_is_away_or_refuses(club, docs):
    one_receipt()
    ok(connect(club))
    sync.run()
    docs.answers += [("/documents", 401, {}), ("/documents", 500, {"detail": "oops"}),
                     ("/documents", 200, {"items": [1]})]
    assert [search(club) for _ in range(3)] == ["docs_unauthorized", "docs_refused", "docs_not_docs"]
    docs.down = True
    assert search(club) == "docs_unreachable"


def test_the_words_are_not_written_down_and_not_searched_by_strangers(club, docs):
    one_receipt()
    ok(connect(club))
    sync.run()
    search(club, "receipt")
    assert docs.asked[0]["q"] == ["receipt"] and docs.asked[0]["owner_app"] == ["vereinsheim"]
    with db.session() as s:
        said = [a.detail for a in s.scalars(select(AuditLog).where(AuditLog.command == "documents_search"))]
    assert len(said) == 1 and "receipt" not in str(said)
    assert make_client().post(f"{API}/documents/search", json={"q": "receipt"}).status_code == 401
    assert club.post(f"{API}/documents/search", json={"q": "x"}).status_code == 422


def test_without_docs_there_is_nothing_to_search(club, docs):
    assert search(club) == "docs_search_off" and not offered(club)


def test_docs_network_reaches_nothing(club, docs, monkeypatch):
    """compose.docs.yaml: Docs asks this server nothing, and the administration never answers to its network."""
    from fastapi.testclient import TestClient

    from app import config
    from app.main import create_app

    monkeypatch.setenv("VH_UNTRUSTED_NETS", "172.31.253.0/24")
    config.settings.cache_clear()
    ok(connect(club))
    c = TestClient(create_app(), client=("172.31.253.3", 50000))
    for path in ("docs/can-read", "auth/login", "documents/search"):
        assert c.post(f"{API}/{path}", json={}).status_code in (403, 404), path
    assert make_client().post(f"{API}/docs/can-read", json={"user": "anna", "refs": []}).status_code in (401, 404, 405)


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
    assert len(docs.calls) == before and search(club) == "docs_search_off"
    r = club.post(f"{API}/docs/link/run", json={})
    assert (r.json()["code"], r.json()["count"]) == ("docs_unknown_documents", 1)
    ok(club.post(f"{API}/docs/link/run", json={"remove_unknown": True}))
    sync.run()
    assert [d["data"] for d in docs.docs.values()] == ["%PDF receipt"]


# --- reading a receipt while it is booked -----------------------------------------------------------------------------

def photo() -> str:
    out = io.BytesIO()
    Image.new("RGB", (60, 90), "white").save(out, "PNG")
    return "data:image/png;base64," + base64.b64encode(out.getvalue()).decode()


def read(c, box: int, receipt: str = ""):
    return c.post(f"{API}/pettycash/receipts/read", json={"box_id": box, "receipt": receipt or photo()})


def a_box(**changes) -> int:
    with db.session(write=True) as s:
        box = kiosk(s)
        for k, v in changes.items():
            setattr(box, k, v)
        return box.id


def reads(c) -> bool:
    return "receipts.read" in ok(c.get(f"{API}/me"))["rights"]


def test_a_receipt_is_read_and_stored_nowhere(club, docs):
    """Kristian, 2026-12-22 (card): "Belege auslesen"."""
    box = a_box()
    ok(connect(club))
    assert reads(club)
    assert ok(read(club, box)) == {"day": "2026-03-12", "amount": 1796}
    sent = docs.inspected[0]
    assert sent["amounts"] == "gross"  # what was paid
    assert sent["ops"] == ["read"] and sent["content_type"] == "image/jpeg"  # made anew: no camera data leaves
    assert docs.docs == {} and copies() == []
    with db.session() as s:
        assert s.scalars(select(StoredFile)).all() == [] and s.scalars(select(PcEntry)).all() == []


@pytest.mark.parametrize(("found", "answer"), [
    ({}, (None, None)),
    ({"doc_date": "2025-12-31", "amount": 5}, (None, 500)),  # before the box opened
    ({"doc_date": "2999-01-01", "amount": 0}, (None, None)),
    ({"doc_date": "12.03.2026", "amount": "much"}, (None, None)),
    ({"doc_date": None, "amount": float("nan")}, (None, None)),
    ({"doc_date": ["x"], "amount": 1e300}, (None, None)),
    ({"doc_date": "2026-03-12", "amount": -3.5}, ("2026-03-12", None)),
    ({"amount": 12.5, "currency": "CHF"}, (None, None)),  # not what it cost the box
    ({"amount": 0.29}, (None, 29)),
])
def test_only_what_can_be_booked_is_suggested(club, docs, found, answer):
    box = a_box()
    ok(connect(club))
    docs.reads = found
    got = ok(read(club, box))
    assert (got["day"], got["amount"]) == answer


def test_what_docs_is_unsure_of_is_not_suggested(club, docs):
    box = a_box()
    ok(connect(club))
    docs.unsure = {"doc_date"}  # day and month could be swapped
    assert ok(read(club, box)) == {"day": None, "amount": 1796}
    docs.unsure, docs.reads["currency"] = {"currency"}, "USD"  # written as "$"
    assert ok(read(club, box))["amount"] is None


def test_a_slow_reading_blocks_nobody(club, docs, monkeypatch):
    from app.docslink import reading

    box = a_box()
    ok(connect(club))

    def slow(method, url, body, headers, timeout):
        with db.session(write=True) as s:  # somebody else books while Docs reads
            s.get(PcBox, box).note = "written meanwhile"
        return docs(method, url, body, headers, timeout)

    monkeypatch.setattr(docs_client, "TRANSPORT", [slow])
    assert ok(read(club, box))["amount"] == 1796
    with db.session() as s:
        assert s.get(PcBox, box).note == "written meanwhile"
        row = s.scalars(select(AuditLog).where(AuditLog.command == "pettycash_receipt_read")).one()
        assert row.target == str(box)

    class Full:
        def acquire(self, timeout: float) -> bool:
            return False

    monkeypatch.setattr(reading, "AT_ONCE", Full())
    assert read(club, box).json()["code"] == "docs_read_busy"


def test_the_demo_reads_no_receipts(club, docs, monkeypatch):
    from app import demoguard

    ok(connect(club))
    monkeypatch.setattr(demoguard, "active", lambda: True)
    assert not reads(club)


def test_receipts_are_read_only_where_they_may_go_to_docs(club, docs):
    box = a_box()
    assert not reads(club) and read(club, box).json()["code"] == "docs_read_off"
    ok(connect(club))
    ok(club.patch(f"{API}/docs/link", json={"kinds": {"receipt": False}}))
    assert not reads(club) and read(club, box).json()["code"] == "docs_read_off"
    ok(club.patch(f"{API}/docs/link", json={"kinds": {"receipt": True}}))
    pause()
    assert not reads(club) and read(club, box).json()["code"] == "docs_read_off"
    assert docs.inspected == []


def test_a_keeper_reads_for_their_own_box_only(club, docs):
    ok(connect(club))
    kim = account(club, "kim", ["pettycash"])
    with db.session(write=True) as s:
        box, other = kiosk(s), PcBox(name="Fest", opening_on="2026-01-01")
        s.add(other)
        s.flush()
        who = s.scalars(select(AdminUser.id).where(AdminUser.login == "kim")).one()
        s.add(PcKeeper(box_id=box.id, admin_user_id=who))
        mine, others = box.id, other.id
    assert reads(kim) and ok(read(kim, mine))["amount"] == 1796
    assert read(kim, others).status_code in (403, 404)
    assert len(docs.inspected) == 1
    assert not reads(account(club, "homer", ["homepage"]))


def test_reading_fails_without_harm(club, docs, monkeypatch):
    from app.docslink import reading

    box = a_box()
    ok(connect(club))
    assert read(club, box, "data:application/pdf;base64,AAAA").json()["code"] == "pc_bad_receipt"
    assert docs.inspected == []  # a file that cannot be booked goes nowhere
    docs.answers += [("/files/inspect", 401, {}), ("/files/inspect", 500, {"detail": "oops"}),
                     ("/files/inspect", 200, []),
                     ("/files/inspect", 200, {"check": {"status": "suspicious"}, "read": None, "skipped": ["read"]})]
    assert [read(club, box).json()["code"] for _ in range(3)] == ["docs_unauthorized", "docs_refused", "docs_not_docs"]
    assert ok(read(club, box)) == {"day": None, "amount": None}  # held back by Docs' check
    docs.down = True
    assert read(club, box).json()["code"] == "docs_unreachable"
    docs.down = False
    assert ok(read(club, box))["amount"] == 1796  # the places are given back
    given: list[float] = []

    def watching(method, url, body, headers, timeout):
        given.append(timeout)
        return docs(method, url, body, headers, timeout)

    monkeypatch.setattr(docs_client, "TRANSPORT", [watching])
    ok(read(club, box))
    assert given == [reading.WITHIN]


# --- the privacy notice -----------------------------------------------------------------------------------------------

def test_the_privacy_notice_names_what_goes_to_docs(club, docs):
    def text(lang: str) -> str:
        return ok(club.get(f"{API}/privacy/draft"))["text"][lang]

    assert "Dokumentenablage" not in text("de")
    ok(connect(club))
    assert "(Software Docs): Kassenbelege, Protokolle, Zuwendungsbestätigungen." in text("de")
    assert "um Tag und Betrag vorzuschlagen" in text("de") and "does not store it for that" in text("en")
    one_receipt()
    sync.run()
    ok(club.patch(f"{API}/docs/link", json={"kinds": {"receipt": False}}))
    with db.session(write=True) as s:  # copies left there although nothing new goes
        s.add(DocsCopy(kind="receipt", ref="receipt:999", file_id=999))
    assert "Kassenbelege" in text("de") and "um Tag und Betrag vorzuschlagen" not in text("de")
    ok(club.patch(f"{API}/docs/link", json={"kinds": {"receipt": True}}))
    everything_on(club)
    assert "membership applications and other papers of the membership" in text("en")
    ok(club.patch(f"{API}/club/modules", json={"donations": False}))
    assert "Zuwendungsbestätigungen." not in text("de").split("(Software Docs)")[1].split("Zweck")[0]
    assert set(texts.DOCS_KINDS) == set(KINDS)


# --- review of 2026-12-22 (the numbers are its findings, docs/testing.md) ---------------------------------------------

def later(**changes: object) -> None:
    """As if the last run was on an earlier day."""
    with db.session(write=True) as s:
        core.store_state(s, core.load_state(s).model_copy(update={"checked_on": "2026-01-01", "next_try_at": "",
                                                                  **changes}))


def pause() -> None:
    with db.session(write=True) as s:
        core.store(s, core.load(s).model_copy(update={"paused": True}))


def test_review_1_a_trial_copy_cannot_clear_the_clubs_documents(club, docs):
    one_receipt()
    ok(connect(club))
    sync.run()
    pause()
    assert club.post(f"{API}/docs/link/disconnect", json={}).json()["code"] == "docs_paused"
    ok(club.post(f"{API}/docs/link/disconnect", json={"leave_copies": True}))
    sync.run()
    assert len(docs.docs) == 1 and docs.trash == {} and link(club)["connected"] is False


def test_review_3_kinds_are_chosen_before_anything_goes(club, docs):
    one_of_each()
    assert connect(club, kinds={"odd": True}).json()["code"] == "docs_unknown_kind"
    ok(club.patch(f"{API}/club/modules", json={"donations": False}))
    ok(connect(club, kinds={"receipt": False, "membership": True}))
    sync.run()
    assert {d["external_ref"]["kind"] for d in docs.docs.values()} == {"minutes", "membership"}
    ok(club.patch(f"{API}/club/modules", json={"donations": True}))
    sync.run()
    assert "donation" in {d["external_ref"]["kind"] for d in docs.docs.values()}


def test_review_4_the_notice_says_the_copies_are_readable(club, docs):
    ok(connect(club))
    text = ok(club.get(f"{API}/privacy/draft"))["text"]["de"]
    assert "dort nicht verschlüsselt gespeichert" in text and "Bankverbindungen auf Aufnahmeanträgen" not in text
    everything_on(club)
    assert "Bankverbindungen auf Aufnahmeanträgen" in ok(club.get(f"{API}/privacy/draft"))["text"]["de"]


def test_review_5_an_unreadable_file_does_not_stop_the_others(club, docs, monkeypatch):
    with db.session(write=True) as s:
        box = kiosk(s)
        bad = entry(s, box, 1, b"%PDF 1").receipt_file_id
        gone = entry(s, box, 2, b"%PDF 2").receipt_file_id
        entry(s, box, 3, b"%PDF 3")
    ok(connect(club))
    read = filestore.read

    def broken(f):
        if f.id in (bad, gone):
            raise PermissionError if f.id == bad else FileNotFoundError
        return read(f)

    monkeypatch.setattr(filestore, "read", broken)
    sync.run()
    assert [d["data"] for d in docs.docs.values()] == ["%PDF 3"]
    assert [c.state for c in copies()] == ["refused", "waiting", "stored"]  # a missing file gets a second look
    ok(club.post(f"{API}/docs/link/run", json={}))
    sync.run()
    assert len({r["reason"] for r in link(club)["refused"]}) == 2 and link(club)["error"] == ""


def test_review_5_an_unexpected_error_is_shown_and_waits(club, docs, monkeypatch):
    one_receipt()
    ok(connect(club))
    monkeypatch.setattr(sync, "_find_new", lambda: 1 / 0)
    sync.run()
    assert "ZeroDivisionError" in link(club)["error"] and link(club)["next_try_at"]


@pytest.mark.parametrize(("answer", "code"), [
    (b"220 mail.example.org ESMTP\r\n", "docs_not_docs"),
    (b"HTTP/1.1 200 OK\r\nContent-Length: 4\r\n\r\n<ht>", "docs_not_docs"),
    (b"HTTP/1.1 404 Not Found\r\nContent-Length: 4\r\n\r\n<ht>", "docs_not_docs"),
    (b"HTTP/1.1 302 Found\r\nLocation: http://elsewhere/\r\nContent-Length: 0\r\n\r\n", "docs_unreachable"),
    (b'HTTP/1.1 200 OK\r\nContent-Length: 13\r\n\r\n{"items":[1]}', "docs_not_docs")])
def test_review_5_whatever_answers_at_the_address(answer, code):
    """The real transport against a socket."""
    with socket.create_server(("127.0.0.1", 0)) as server:
        def serve() -> None:
            conn, _ = server.accept()
            with conn:
                conn.recv(65536)
                conn.sendall(answer)

        threading.Thread(target=serve, daemon=True).start()
        c = docs_client.Client(f"http://127.0.0.1:{server.getsockname()[1]}", TOKEN)
        with pytest.raises(docs_client.DocsError) as caught:
            list(c.documents())
        assert caught.value.code == code


def test_review_6_refused_documents_go_again_once_a_day(club, docs):
    one_receipt()
    ok(connect(club))
    docs.answers.append(("upload", 202, {"code": "quarantined", "detail": "The scan does not answer."}))
    sync.run()
    assert copies()[0].state == "refused"
    later()
    sync.run()
    assert copies()[0].state == "stored"
    with db.session(write=True) as s:
        row = s.scalars(select(DocsCopy)).one()
        row.state, row.attempts, row.document_id = "refused", sync.DAILY_TRIES, ""
        docs.docs.clear()
    later()
    sync.run()
    assert copies()[0].state == "refused" and docs.docs == {}


def test_review_7_a_new_server_keeps_the_backups_link_paused():
    stored = core.DocsConfig(url=DOCS, token_enc="x").model_dump_json()
    own = core.DocsConfig(url="http://own").model_dump_json()
    for live, url in ((None, DOCS), (own, "http://own")):
        found = core.DocsConfig.model_validate_json(core.after_restore(stored, live))
        assert (found.url, found.paused) == (url, True)
    assert core.after_restore(None, None) is None


def test_review_8_no_error_without_a_next_try(club, docs):
    """The page writes both as one sentence."""
    one_receipt()
    ok(connect(club))
    sync.run()
    for path in ("run", "disconnect"):
        later()
        docs.down = True
        sync.run()
        assert link(club)["error"] and link(club)["next_try_at"]
        ok(club.post(f"{API}/docs/link/{path}", json={}))
        assert link(club)["error"] == ""


def test_review_9_titles_follow(club, docs):
    one_of_each()
    ok(connect(club))
    sync.run()
    with db.session(write=True) as s:
        s.scalars(select(PcEntry)).one().text = "Netze"
        s.scalars(select(DonReceipt)).one().status = "cancelled"
    later()
    sync.run()
    assert any("Netze" in x for x in docs.titles) and any("(cancelled)" in x for x in docs.titles)
    before = len([c for c in docs.calls if c[0] == "PATCH"])
    later()
    sync.run()
    assert before == 2 == len([c for c in docs.calls if c[0] == "PATCH"])


def test_review_10_a_restore_waits_for_the_run_and_the_run_ends(club, docs, monkeypatch):
    with db.session(write=True) as s:
        box = kiosk(s)
        for n in range(1, 6):
            entry(s, box, n, b"%%PDF %d" % n)
    ok(connect(club))
    inside, go = threading.Event(), threading.Event()

    def slow(method, url, body, headers, timeout):
        if "upload" in url:
            inside.set()
            assert go.wait(10)
        return docs(method, url, body, headers, timeout)

    monkeypatch.setattr(docs_client, "TRANSPORT", [slow])
    runner = threading.Thread(target=sync.run)
    runner.start()
    assert inside.wait(10)
    threading.Timer(0.2, go.set).start()
    with sync.held():
        assert len(docs.docs) == 1  # the document under way, no further one
        sync.run()  # refused while held
        assert len(docs.docs) == 1
    runner.join(10)


def test_review_10_a_deleted_document_does_not_wait_for_a_long_run(club, docs, monkeypatch):
    monkeypatch.setattr(sync, "REMOVE_EVERY", 2)
    old = one_receipt()
    ok(connect(club))
    sync.run()
    with db.session(write=True) as s:
        box = s.scalars(select(PcBox)).one()
        for n in range(2, 6):
            entry(s, box, n, b"%%PDF %d" % n)
    seen: list[bool] = []

    def watching(method, url, body, headers, timeout):
        if "upload" in url and not seen:
            with db.session(write=True) as s:
                s.scalars(select(PcEntry).where(PcEntry.receipt_file_id == old)).one().receipt_file_id = \
                    file(s, "new.pdf", b"%PDF new")
            seen.append(True)
        if method == "DELETE":
            seen.append(len(docs.docs) < 5)
        return docs(method, url, body, headers, timeout)

    monkeypatch.setattr(docs_client, "TRANSPORT", [watching])
    sync.run()
    assert seen == [True, True]


def test_review_11_the_daily_comparison_writes_nothing_when_nothing_differs(club, docs, monkeypatch):
    one_receipt()
    ok(connect(club))
    sync.run()
    with db.session() as s:
        c = core.client(core.load(s))
    monkeypatch.setattr(sync.worker, "write", lambda _: pytest.fail("wrote"))
    sync.compare(c)


@pytest.mark.parametrize("status", [404, 409])
def test_review_14_a_document_gone_before_it_was_confirmed_is_sent_again(club, docs, status):
    one_receipt()
    ok(connect(club))
    docs.answers.append(("/bind", status, {"code": "in_trash"}))
    sync.run()
    assert copies()[0].state == "waiting"
    docs.docs.clear()
    sync.run()
    assert copies()[0].state == "stored" and len(docs.docs) == 1


def test_review_14_a_token_that_may_not_upload_stops_the_run(club, docs):
    one_receipt()
    ok(connect(club))
    docs.answers.append(("upload", 403, {"code": "owner_app"}))
    sync.run()
    assert "vereinsheim" in link(club)["error"] and copies()[0].state == "waiting"


def test_review_14_another_data_key_is_named(club, docs, monkeypatch):
    from app import config, crypto

    ok(connect(club))
    monkeypatch.setenv("VH_DATA_KEY", Fernet.generate_key().decode())
    config.settings.cache_clear()
    crypto._fernet.cache_clear()
    sync.run()
    assert link(club)["error"]
    assert club.post(f"{API}/docs/link/run", json={}).status_code == 200


def test_review_14_the_thread_runs_wakes_and_ends(club, docs, monkeypatch):
    ran = threading.Event()
    monkeypatch.setattr(sync, "run", ran.set)
    sync.start()
    try:
        assert ran.wait(5)
        ran.clear()
        sync.wake()
        assert ran.wait(5)  # not only after a minute
    finally:
        sync.shutdown(5)
    assert not sync._thread.is_alive()
    sync._stop.clear()


def test_review_14_every_kind_has_its_names(club):
    root = Path(__file__).resolve().parents[2] / "frontend/src/locales"
    for lang in ("en", "de"):
        names = json.loads((root / f"{lang}.json").read_text())["settings"]["docs"]["kinds"]
        assert set(names) == set(KINDS) and all(v["name"] and v["text"] for v in names.values())


def test_files_stored_unencrypted_go_too(club, docs):
    """Encryption becomes a setting of the server: the copy is read through the file store either way."""
    ok(club.put(f"{API}/backup/file-encryption", json={"encrypted": False}))
    one_receipt(b"%PDF plain")
    with db.session() as s:
        assert s.scalars(select(StoredFile)).one().encrypted is False
    ok(connect(club))
    sync.run()
    assert [d["data"] for d in docs.docs.values()] == ["%PDF plain"]


def test_the_desktop_app_has_no_docs(club, docs, monkeypatch):
    """A server's backup opened there brings its link along: nothing is asked, sent or offered."""
    from dataclasses import replace

    from app.config import settings
    from app.docslink import admin

    one_receipt()
    ok(connect(club))
    sync.run()
    before = len(docs.calls)
    desktop = replace(settings(), local=True)
    for module in (core, admin):
        monkeypatch.setattr(module, "settings", lambda: desktop)
    sync.run()
    with db.session() as s:
        assert core.load(s).url == "" and core.load(s).active is False
        from app.privacy import facts
        assert facts.collect(s).docs_kinds == []
    from app.commands import CommandError, Context
    from app.docslink import search as docs_search
    with db.session() as s:
        ctx = Context(session=s, actor="anna")
        assert docs_search.rights(ctx) == []
        with pytest.raises(CommandError) as refused:
            admin.docs_link_connect(ctx, admin.ConnectIn(url=DOCS, token=TOKEN))
        assert refused.value.code == "docs_needs_server"
    assert len(docs.calls) == before
