"""Review of the club's own touch (Fable, 2026-12-21): one test per finding, each seen failing without its fix; the
map of findings to tests is in docs/testing.md."""

import io
import json

import pypdf
import pytest
from PIL import Image
from reportlab.pdfbase import pdfmetrics
from sqlalchemy import select, text

from app import commands, db, letterhead, outbox, payrequests, pdfs, terms, worker
from app.models import FeeItem, PersonalLink
from tests.conftest import make_client

from .test_attendance import Club, caller, today
from .test_currency import chf_club
from .test_currency import final_run as chf_run
from .test_feeruns import setup_club
from .test_messages import FakeSmtp
from .test_payments import by_payer, final_run
from .test_pettycash import book, box, fetch
from .test_portal import SIG, person, token_of

API = "/api/v1"
MM = 72 / 25.4


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    monkeypatch.setattr(outbox, "smtp_connect", FakeSmtp)
    monkeypatch.setattr(worker, "THROTTLE_SCALE", 0.0)
    yield
    assert worker.wait(10)


def ok(r, status=200):
    assert r.status_code == status, r.text
    return r.json()


def placed(data: bytes, page: int = 0) -> list[tuple[str, float, float, str, float]]:
    """Every piece of text of a page: text, mm from the left, mm from the top, font, right end in mm."""
    out = []

    def visit(value, cm, tm, font, size):
        if value.strip():
            name = str((font or {}).get("/BaseFont", ""))
            x, y = tm[4] * cm[0] + cm[4], tm[5] * cm[3] + cm[5]
            face = pdfs.BOLD if "SemiBold" in name else pdfs.REGULAR
            out.append((value.strip(), x / MM, 297 - y / MM, name,
                        (x + pdfmetrics.stringWidth(value.strip(), face, size or 1)) / MM))

    pypdf.PdfReader(io.BytesIO(data)).pages[page].extract_text(visitor_text=visit)
    return out


def png(width: int, height: int) -> bytes:
    raw = io.BytesIO()
    Image.new("RGB", (width, height), "red").save(raw, "PNG")
    return raw.getvalue()


# --- 1, 2: the cached address form -----------------------------------------------------------------------------------

def test_1_a_coach_link_with_a_pin_saves_after_a_read(admin):
    club = Club(admin)
    call = caller(club.link(pin="4711"), "4711")
    ok(call("sessions"))  # a read session, then a write session: another bind of the same database
    saved = ok(call("session/save", **club.ref(today()), entries=[{"member_id": club.kid, "status": "present"}]))
    assert saved["session"]["present"] == 1
    # also as the first command after a start or a change of the form (nothing cached)
    commands.forget_address_form()
    ok(call("session/save", **club.ref(today()), entries=[{"member_id": club.adult, "status": "present"}]))


def test_2_a_preview_that_sets_the_form_leaves_nothing_cached(admin):
    setup_club(admin)
    final_run(admin)
    file = json.dumps({"format": "vereinsheim-setup", "version": 1, "club": {"address_form": "du", "name": "TSV"},
                       "letterhead": {"sender": "Weg 1"}})
    ok(admin.post(f"{API}/consents/texts", json={"topic": "privacy", "required": True,
                                                 "content": {"de": {"title": "Datenschutz", "body": "x"}}}))
    link = ok(admin.post(f"{API}/portal/links", json={"label": "x"}))
    ok(admin.post(f"{API}/setup/preview", json={"text": file}))
    # the next request that writes, as the preview did, answers in the form the club has
    # (the same client: a new one would open the database again, with nothing cached)
    r = admin.post(f"{API}/public/join/submit", headers={"Accept-Language": "de"}, json={
        "token": token_of(link), "person": person(), "answers": {}, "signature": SIG, "signed_by": "Eva Neu"})
    assert "Sie nicht aufnehmen" in r.json()["detail"]
    assert ok(admin.get(f"{API}/public/club/look"))["address"] == "sie"
    with db.session() as s:
        item = s.scalars(select(FeeItem).where(FeeItem.payer_name == "Ida Muster")).one()
        token = commands.ADDRESS.set(commands.address_form(s))
        _, body, _ = payrequests.mail(s, item.id, "de", "Ida")
        commands.ADDRESS.reset(token)
    assert "überweisen Sie" in body
    # applied, it holds at once
    ok(admin.post(f"{API}/setup/apply", json={"text": file}))
    assert ok(admin.get(f"{API}/public/club/look"))["address"] == "du"


def test_2_an_uncommitted_form_is_never_cached(admin):
    from app import owntexts

    with pytest.raises(RuntimeError), db.session(write=True) as s:
        owntexts.set_address(s, "du")
        s.flush()
        assert commands.address_form(s) == "sie"  # what the database holds, not what this session is about to write
        raise RuntimeError("rolled back")
    assert ok(admin.get(f"{API}/public/club/look"))["address"] == "sie"


# --- 3: footer columns -----------------------------------------------------------------------------------------------

def test_3_footer_columns_wrap_and_never_lose_an_iban(admin):
    long = "Konto der Beispielbank: IBAN DE02 1203 0000 0000 2020 51 · BIC BYLADEM1001"[:70]
    ok(admin.patch(f"{API}/club/letterhead", json={"footer": [long, "\n".join([long] * 4), "A\nB"]}))
    with db.session() as s:
        doc = letterhead.document(s, "de", "Brief")
        doc.sections = [pdfs.Section(f"Abschnitt {i}", [("Zeile", "Wert " * 30)] * 5) for i in range(8)]
        data = pdfs.render(doc).data
    pages = pypdf.PdfReader(io.BytesIO(data)).pages
    for page in pages:
        assert page.extract_text().replace("\n", " ").count("DE02 1203 0000 0000 2020 51") == 5
    found = placed(data)
    foot = min(y for value, _, y, _, _ in found if value.startswith("Konto der"))
    assert max(y for value, _, y, _, _ in found if value.startswith("Wert")) < foot - 3  # the text ends above it
    # and all of it is on the page (the total of pages is a form of its own: no position to read)
    assert max(y for value, _, y, _, _ in found if not value.isdigit()) < 292


# --- 4: DIN 5008 -----------------------------------------------------------------------------------------------------

def letter(form: str, *, logo: bytes | None = None, position: str = "right", sender=("Weg 1", "50667 Köln"),
           recipient=("Erika Mustermann", "Musterstraße 1", "12345 Stadt"), line="TSV · Weg 1 · 50667 Köln") -> bytes:
    lh = pdfs.Letterhead(name="TSV Beispiel", logo=logo, logo_position=position, sender=list(sender),
                         sender_line=line, window=form)
    return pdfs.render(pdfs.Document(title="Brief", club="TSV", letterhead=lh, recipient=list(recipient),
                                     to="An")).data


@pytest.mark.parametrize(("form", "top", "text_from", "folds"), [("a", 27, 80, (87, 192)), ("b", 45, 98, (105, 210))])
def test_4a_7_address_zone_and_fold_marks_of_both_forms(form, top, text_from, folds, monkeypatch):
    lines: list[tuple[float, float, float, float]] = []
    original = pdfs.Canvas.line

    def keep(self, x1, y1, x2, y2):
        lines.append((x1 / MM, 297 - y1 / MM, x2 / MM, 297 - y2 / MM))
        original(self, x1, y1, x2, y2)

    monkeypatch.setattr(pdfs.Canvas, "line", keep)
    at = {value: (x, y) for value, x, y, _, _ in placed(letter(form))}
    x, y = at["Erika Mustermann"]
    assert abs(x - 25) < 0.5
    assert top + 17.7 < y < top + 17.7 + 6  # the address zone begins 17.7 mm below the field's edge in both forms
    assert at["12345 Stadt"][1] < top + 45
    assert top < at["TSV · Weg 1 · 50667 Köln"][1] < top + 17.7
    assert at["Brief"][1] > text_from
    marks = sorted(round(y1) for x1, y1, x2, _ in lines if x2 < 12)
    assert marks == sorted([*folds, 148]) or marks == sorted([*folds, 149])


@pytest.mark.parametrize("position", ["left", "right"])
def test_4b_the_logo_stays_out_of_the_address_field(position, monkeypatch):
    drawn: list[float] = []
    original = pdfs.Canvas.drawImage

    def keep(self, image, x, y, **kw):
        drawn.append(297 - y / MM)  # the logo's lower edge, from the top
        return original(self, image, x, y, **kw)

    monkeypatch.setattr(pdfs.Canvas, "drawImage", keep)
    for form, top in (("a", 27), ("b", 45)):
        letter(form, logo=png(300, 100), position=position)
        assert drawn.pop() <= top, form


def test_4c_long_lines_stay_in_their_field():
    wide = "W" * 58
    found = placed(letter("b", recipient=(wide, "Weg 1", "12345 Stadt"), sender=(wide, "Weg 1"), line="W" * 80))
    long = [f for f in found if f[0].startswith("WWW")]
    assert len(long) == 3
    for value, x, _, _, right in long:
        assert right <= (105 if x < 100 else 190) + 0.5, (value, x, right)


def test_4d_the_plain_head_prints_every_sender_line():
    sender = [f"Zeile {i}" for i in range(1, 9)]
    lh = pdfs.Letterhead(name="TSV", sender=sender, logo=png(300, 100))
    data = pdfs.render(pdfs.Document(title="Kassenbuch", club="TSV", letterhead=lh)).data
    at = {value: y for value, _, y, _, _ in placed(data)}
    assert set(sender) <= set(at) and at["Kassenbuch"] > at["Zeile 8"]


# --- 5: the terms of use ---------------------------------------------------------------------------------------------

def publish(admin, wording: str, **kw) -> dict:
    out = ok(admin.post(f"{API}/club/terms", json={"doc": "terms", "mode": "text", "text": {"en": wording}, **kw}))
    return out["items"][0]


def new_member(admin, first: str, **kw) -> int:
    return ok(admin.post(f"{API}/members", json={"first_name": first, "last_name": "Muster",
                                                 "joined_on": "2020-01-01", **kw}))["id"]


def open_terms(admin) -> set[str]:
    return {m["first_name"] for m in ok(admin.get(f"{API}/consents/overview"))["missing"] if "terms" in m["topics"]}


def confirmation(admin, member_id: int):
    """The texts of a member's new confirmation link, and how to answer them."""
    made = ok(admin.post(f"{API}/consents/links", json={"member_ids": [member_id]}))["items"][0]
    stranger, token = make_client(), made["path"].split("#", 1)[1]
    page = ok(stranger.post(f"{API}/public/consent/page", json={"token": token}))

    def answer(**by_topic: bool):
        ids = {t["topic"]: str(t["id"]) for t in page["texts"]}
        return stranger.post(f"{API}/public/consent/answer", json={
            "token": token, "answers": {ids[k]: v for k, v in by_topic.items()}})
    return {t["topic"]: t for t in page["texts"]}, answer


def signs_up(admin, *, agree: bool, child=True):
    """A sign-up with the current terms (a child: the guardian signs and answers)."""
    link = ok(admin.post(f"{API}/portal/links", json={"label": "x"}))
    stranger = make_client()
    page = ok(stranger.post(f"{API}/public/join/page", json={"token": token_of(link)}))
    shown = {t["topic"]: t for t in page["texts"]}
    assert shown["terms"]["required"]
    body = {"token": token_of(link), "person": person(**({} if child else {"birth_date": "1990-01-01"})),
            "answers": {str(shown["terms"]["id"]): True} if agree else {}, "signature": SIG, "signed_by": "Eva Neu"}
    r = stranger.post(f"{API}/public/join/submit", json=body)
    if not agree:
        assert r.json()["code"] == "consent_required"
        return None
    ok(r)
    waiting = ok(admin.get(f"{API}/portal/applications"))["items"][0]
    return ok(admin.post(f"{API}/portal/applications/{waiting['id']}/accept", json={"joined_on": "2026-01-01"}))[
        "member_id"]


def terms_answer(admin, member_id: int) -> tuple:
    a = next(x for x in ok(admin.get(f"{API}/members/{member_id}/consents"))["items"] if x["topic"] == "terms")
    return a["agreed"], a["version"]


def test_5_terms_only_for_new_sign_ups(admin):
    """The default, for a first version and for a change: nobody who is a member already is open or asked."""
    old = new_member(admin, "Alt")
    first = publish(admin, "# One")
    assert first["ask_members"] is False and first["versions"][0]["ask_members"] is False
    signs_up(admin, agree=False)
    new = signs_up(admin, agree=True)
    ok(admin.post(f"{API}/consents/texts", json={"topic": "photos", "content": {"en": {"title": "P", "body": "x"}}}))
    assert open_terms(admin) == set()
    assert [a["topic"] for a in ok(admin.get(f"{API}/members/{old}/consents"))["items"]] == ["photos"]
    shown, answer = confirmation(admin, old)
    assert set(shown) == {"photos"}
    ok(answer(photos=True))
    second = publish(admin, "# Two")
    assert [(v["version"], v["ask_members"]) for v in second["versions"]] == [(2, False), (1, False)]
    assert open_terms(admin) == set()
    assert terms_answer(admin, new) == (True, 1)  # the agreement stays, for the version it was given to
    assert second["accepted"] == 1
    assert terms_answer(admin, signs_up(admin, agree=True)) == (True, 2)


def test_5_terms_asked_of_existing_members_too(admin):
    """First version and change with "also ask": open until agreed, answered through the confirmation link; an open
    agreement never blocks the other texts; a later version for new sign-ups only closes it for everybody."""
    old, lazy = new_member(admin, "Alt"), new_member(admin, "Lazy")
    ok(admin.post(f"{API}/consents/texts", json={"topic": "photos", "content": {"en": {"title": "P", "body": "x"}}}))
    assert publish(admin, "# One", ask_members=True)["ask_members"] is True
    assert open_terms(admin) == {"Alt", "Lazy"}
    shown, answer = confirmation(admin, lazy)
    assert set(shown) == {"photos", "terms"} and shown["terms"]["required"] is False
    ok(answer(photos=True))  # the terms left open: still a member, still shown as open
    assert open_terms(admin) == {"Alt", "Lazy"}
    assert ok(admin.get(f"{API}/members/{lazy}"))["left_on"] is None
    _, answer = confirmation(admin, old)
    ok(answer(terms=True, photos=False))
    assert open_terms(admin) == {"Lazy"} and terms_answer(admin, old) == (True, 1)
    # a correction of the wording keeps the choice and the agreements
    assert publish(admin, "# One.", editorial=True)["ask_members"] is True
    assert open_terms(admin) == {"Lazy"}
    # a change that asks: everybody without an agreement to it is open again
    publish(admin, "# Two", ask_members=True)
    assert open_terms(admin) == {"Alt", "Lazy"}
    _, answer = confirmation(admin, old)
    ok(answer(terms=True))
    assert open_terms(admin) == {"Lazy"} and terms_answer(admin, old) == (True, 3)
    # then one for new sign-ups only: nobody is open, what was agreed stays
    last = publish(admin, "# Three")
    assert [v["ask_members"] for v in last["versions"]] == [False, True, True, True]
    assert open_terms(admin) == set() and terms_answer(admin, old) == (True, 3) and last["accepted"] == 1
    shown, _ = confirmation(admin, lazy)
    assert set(shown) == {"photos"}


def test_5_the_guardian_answers_the_terms_for_a_child(admin):
    publish(admin, "# One")
    child = signs_up(admin, agree=True)
    assert terms_answer(admin, child) == (True, 1)
    publish(admin, "# Two", ask_members=True)
    assert open_terms(admin) == {"Mia"}
    shown, answer = confirmation(admin, child)
    assert "terms" in shown
    ok(answer(terms=True))
    assert open_terms(admin) == set() and terms_answer(admin, child) == (True, 2)


def test_5_the_generic_consent_commands_refuse_the_terms(admin):
    ok(admin.post(f"{API}/club/terms", json={"doc": "terms", "mode": "text", "text": {"en": "# Terms"}}))
    assert admin.post(f"{API}/consents/texts/terms/retire", json={}).json()["code"] == "terms_reserved"
    assert admin.delete(f"{API}/consents/texts/terms").json()["code"] == "terms_reserved"
    assert ok(admin.get(f"{API}/club/terms"))["items"][0]["mode"] == "text"


def test_5_the_setup_file_makes_the_terms_of_use_a_draft(admin):
    file = json.dumps({"format": "vereinsheim-setup", "version": 1, "terms": {"terms_url": "https://tsv.example/agb"}})
    done = ok(admin.post(f"{API}/setup/apply", json={"text": file}))
    assert [(x["section"], x["action"]) for x in done["steps"]] == [("terms", "draft")]
    assert ok(admin.get(f"{API}/club/terms"))["items"][0]["mode"] == "none"
    assert ok(admin.get(f"{API}/consents/texts"))["items"] == []
    again = ok(admin.post(f"{API}/setup/preview", json={"text": file}))
    assert [x["action"] for x in again["steps"]] == ["unchanged"]
    assert [d["topic"] for d in ok(admin.get(f"{API}/setup"))["drafts"]] == ["terms"]
    state = ok(admin.post(f"{API}/setup/drafts/terms/publish", json={}))
    assert state["drafts"] == []
    published = ok(admin.get(f"{API}/club/terms"))["items"][0]
    assert (published["mode"], published["url"], published["version"]) == ("link", "https://tsv.example/agb", 1)
    assert published["ask_members"] is False
    again = ok(admin.post(f"{API}/setup/preview", json={"text": file}))
    assert [x["action"] for x in again["steps"]] == ["unchanged"]
    # a text under "consents" with this topic goes the same way; the board may ask the members with it
    file = json.dumps({"format": "vereinsheim-setup", "version": 1, "consents": [
        {"topic": "terms", "content": {"de": {"title": "Bedingungen", "body": "# Neu"}}}]})
    ok(admin.post(f"{API}/setup/apply", json={"text": file}))
    ok(admin.post(f"{API}/setup/drafts/terms/publish", json={"ask_members": True}))
    published = ok(admin.get(f"{API}/club/terms"))["items"][0]
    assert published["ask_members"] is True
    assert (published["mode"], published["text"], published["version"]) == ("text", {"de": "# Neu"}, 2)


# --- 6: receipt labels -----------------------------------------------------------------------------------------------

def test_6_a_receipt_keeps_its_number_when_the_format_changes(admin):
    _, _, _, ida = setup_club(admin)
    admin.patch(f"{API}/members/{ida['id']}/fee", json={"payment_method": "cash"})
    final_run(admin)
    ok(admin.patch(f"{API}/club/letterhead", json={"cash_format": "Q-{year}-{number}", "digits": 4}))
    claim = by_payer(admin)["Ida Muster"]["item_id"]
    paid = ok(admin.post(f"{API}/payments/claims/{claim}/payments", json={"amount_cents": 1000, "way": "cash"}))
    entry = paid["entries"][0]
    label = entry["receipt_label"]
    assert label.startswith("Q-") and label.endswith("-0001")
    ok(admin.patch(f"{API}/club/letterhead", json={"cash_format": "R{number}", "digits": 0}))
    r = admin.get(f"{API}/payments/entries/{entry['id']}/receipt")
    assert label in r.headers["content-disposition"]
    assert any(label in value for value, *_ in placed(r.content))
    after = ok(admin.get(f"{API}/payments/claims/{claim}"))["entries"][0]
    assert after["receipt_label"] == label
    with pytest.raises(Exception, match="not changed"), db.session(write=True) as s:
        s.execute(text("UPDATE payment SET receipt_label = 'X' WHERE receipt_no = 1"))


def test_6_7_petty_cash_vouchers_and_the_cash_book_show_the_same_kept_label(admin):
    ok(admin.patch(f"{API}/club/modules", json={"pettycash": True}))
    assert admin.patch(f"{API}/club/letterhead", json={"petty_format": "K-{number}"}).json()["code"] == \
        "receipt_format_bad"  # every box counts from 1: without the box two vouchers would share a number
    ok(admin.patch(f"{API}/club/letterhead", json={"petty_format": "{box}/{number}", "digits": 3}))
    kiosk = box(admin, opening=5000)
    out = ok(book(admin, kiosk["id"], 1250, text="Bälle"))
    income = ok(book(admin, kiosk["id"], 500, direction="in", text="Kuchen"))
    assert (out["label"], income["label"]) == ("Kiosk/001", "Kiosk/002")
    ok(admin.patch(f"{API}/club/letterhead", json={"petty_format": "{box}-{year}-{number}"}))
    reversal = ok(admin.post(f"{API}/pettycash/entries/{out['id']}/reverse", json={"reason": "falsch"}))
    headers = {"Accept-Language": "de"}
    r = admin.get(f"{API}/pettycash/entries/{out['id']}/voucher", headers=headers)
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    shown = "\n".join(value for value, *_ in placed(r.content))
    for part in ("Auszahlungsbeleg Kiosk/001", "storniert", "Kiosk", "12,50", "Bälle", "Erhalten von",
                 "Für den Verein"):
        assert part in shown, part
    r = admin.get(f"{API}/pettycash/entries/{income['id']}/voucher", headers=headers)
    shown = "\n".join(value for value, *_ in placed(r.content))
    assert "Kassenbeleg Kiosk/002" in shown and "Eingezahlt von" in shown
    assert admin.get(f"{API}/pettycash/entries/99999/voucher").status_code == 404
    # the list, the PDF and the sheet name the entries like their vouchers
    rows = {e["id"]: e for e in ok(admin.get(f"{API}/pettycash/boxes/{kiosk['id']}/entries"))["items"]}
    assert rows[out["id"]]["label"] == "Kiosk/001"
    assert rows[out["id"]]["reversed_by_label"] == reversal["items"][0]["label"] != ""
    year = today().year
    pdf = fetch(admin, "/pettycash/book-pdf", box_id=kiosk["id"], year=year)
    assert "Kiosk/001" in pypdf.PdfReader(io.BytesIO(pdf.content)).pages[0].extract_text()
    csv = fetch(admin, "/pettycash/export", year=year, format="csv").content.decode("utf-8-sig")
    assert "Kiosk/001" in csv and "Kiosk/002" in csv


# --- 7: the Swiss payment part ---------------------------------------------------------------------------------------

def test_7_the_swiss_payment_part_is_set_in_liberation_sans(admin):
    anna, _, _ = chf_club(admin)
    run = chf_run(admin)
    item = next(i for i in ok(admin.get(f"{API}/fees/runs/{run['id']}"))["items"] if i["payer_name"] == "Anna Muster")
    data = admin.get(f"{API}/fees/runs/{run['id']}/requests/{item['id']}").content
    pages = len(pypdf.PdfReader(io.BytesIO(data)).pages)
    part = [(value, font) for value, _, y, font, _ in placed(data, pages - 1) if y > 297 - 105]
    assert any("CH93 0076 2011 6238 5295 7" in value for value, _ in part) and len(part) > 15
    assert {font.split("+")[-1] for _, font in part} == {"LiberationSans", "LiberationSans-Bold"}
    assert anna["id"]


# --- 8: links --------------------------------------------------------------------------------------------------------

def test_8_a_page_of_this_site_is_no_way_to_another_host():
    for good in ("/impressum", "/", "/verein/satzung", "https://tsv.example/imp"):
        assert terms._LINK.match(good), good
    for bad in ("//evil.example", "/\\evil.example", "\\\\evil.example", "http://tsv.example", "https://a b.example"):
        assert not terms._LINK.match(bad), bad


# --- 10: footer line, colours, days from the server ------------------------------------------------------------------

def test_10_the_clubs_footer_line_stays_and_the_module_adds_its_detail(admin):
    ok(admin.patch(f"{API}/club/modules", json={"pettycash": True}))
    ok(admin.patch(f"{API}/club/texts", json={"texts": {"doc_footer": {"en": "{club} · est. 1898"}}}))
    kiosk = box(admin)
    pdf = fetch(admin, "/pettycash/book-pdf", box_id=kiosk["id"], year=today().year)
    shown = " ".join(pypdf.PdfReader(io.BytesIO(pdf.content)).pages[0].extract_text().split())
    assert "est. 1898 · Cash book Kiosk" in shown
    import inspect

    from app.coachpay import runs

    source = inspect.getsource(runs.statement)
    assert "letterhead.add_to_footer(doc, " in source  # the same way for the coach statement


def test_10_a_long_footer_line_does_not_run_into_the_page_number(admin):
    ok(admin.patch(f"{API}/club/texts", json={"texts": {"doc_footer": {"de": "Ein langer Satz am Fuß " * 6}}}))
    with db.session() as s:
        data = pdfs.render(letterhead.document(s, "de", "Brief")).data
    found = placed(data)
    number = next(x for value, x, *_ in found if value.startswith("Seite 1"))
    foot = [f for f in found if "Satz" in f[0]]
    assert " ".join(f[0] for f in foot).count("Satz") == 6
    assert all(right < number for *_, right in foot)


def test_10_the_clubs_colour_ends_with_the_title(monkeypatch):
    strokes: list[tuple] = []
    original = pdfs.Canvas.line

    def keep(self, *a):
        strokes.append(tuple(self._strokeColorObj))
        original(self, *a)

    monkeypatch.setattr(pdfs.Canvas, "line", keep)
    lh = pdfs.Letterhead(name="TSV", colour="#1f6fd1")
    sig = pdfs.Signature([[(0.1, 0.5), (0.9, 0.5)]], 3, "Eva", "heute")
    pdfs.render(pdfs.Document(title="Antrag", club="TSV", letterhead=lh, sections=[pdfs.Section("U", [], [sig])]))
    assert len(strokes) == 2 and any(strokes[0])  # the rule under the head
    assert not any(strokes[1])  # the line under the signature: black


def test_10_the_day_a_link_ends_comes_from_the_server(admin):
    m = ok(admin.post(f"{API}/members", json={"first_name": "A", "last_name": "B", "joined_on": "2020-01-01"}))
    made = ok(admin.post(f"{API}/consents/links", json={"member_ids": [m["id"]]}))["items"][0]
    with db.session() as s:
        assert made["expires_at"] == s.scalars(select(PersonalLink.expires_at)).one()
    from app.mailcommands import LinkOut

    assert "expires_at" in LinkOut.model_fields
