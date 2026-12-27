"""The club's own touch (decisions 2026-12-21, "Individueller Touch"): address form Du/Sie, own texts with checked
placeholders, the letterhead of every PDF (DIN 5008 address field, footer columns, page numbers), receipt numbers,
the terms with their version recorded at sign-up."""

import io
import re
from pathlib import Path

import pypdf
import pytest
from sqlalchemy import select

from app import db, i18n, letterhead, outbox, owntexts, payrequests, pdfs, richtext, worker
from app.models import FeeItem, FeeRun
from app.payments import papers
from app.payments.models import Payment
from tests.conftest import make_client

from .test_feeruns import setup_club
from .test_messages import FakeSmtp, setup_mail
from .test_payments import final_run
from .test_portal import SIG, person, token_of

API = "/api/v1"
DU = re.compile(r"\b(du|dein\w*|dich|dir|Du|Dein\w*|Dich|Dir)\b|(^|[.:!?,]\s+|\n)(Gib|Wähle|Öffne|Melde|Tippe|"
                r"Schreib|Trag|Lade|Klicke|Prüfe|Sende|Nimm|Halte|Lies|Frag|Wende|Scanne|Zahle|Bezahle|Überweise|"
                r"Füll|Leg|Sprich|Bitte ihn)\b")
SIE = re.compile(r"\b(Sie|Ihnen|Ihr\w*)\b")
# German texts where "Sie" or "Ihr…" means "she/they/its", not the formal "you" (the reason beside each)
NOT_ADDRESSING = {
    "import_notes_example": "board's import template, addresses the board",
    "import_help_departments": "\"Sie müssen …\": the departments",
    "demo_blocked": "\"Sie hat …\": the demo",
    "backup_export_readme": "\"Sie enthält …\": the file",
    "docexport_readme": "\"Sie enthalten …\": the files",
}


@pytest.fixture(autouse=True)
def no_mail(monkeypatch):
    FakeSmtp.sent, FakeSmtp.refuse, FakeSmtp.logins = [], set(), []
    monkeypatch.setattr(outbox, "smtp_connect", FakeSmtp)
    monkeypatch.setattr(worker, "THROTTLE_SCALE", 0.0)
    yield
    assert worker.wait(10)


def ok(r, status=200):
    assert r.status_code == status, r.text
    return r.json()


def pdf_text(data: bytes) -> str:
    return "\n".join(page.extract_text() for page in pypdf.PdfReader(io.BytesIO(data)).pages)


# --- address form -----------------------------------------------------------------------------------------------------

def test_every_member_facing_text_has_both_forms_or_is_neutral():
    """Formal German ("de") never says du; the informal variant ("de@du") never says Sie; a text that says Sie has an
    informal variant; texts for the board are not affected and have no variant."""
    wrong = []
    for code, texts in i18n.MESSAGES.items():
        de, du = texts.get("de", ""), texts.get("de@du")
        if du is not None:
            if not i18n.member_facing(code):
                wrong.append((code, "variant of a text members do not read"))
            if SIE.search(du):
                wrong.append((code, "informal variant says Sie"))
            if du.count("{") != de.count("{"):
                wrong.append((code, "placeholders differ"))
        if i18n.member_facing(code) and DU.search(de):
            wrong.append((code, "formal text says du"))
        if SIE.search(de) and du is None and code not in NOT_ADDRESSING:
            wrong.append((code, "says Sie without an informal variant"))
    assert wrong == []
    assert set(NOT_ADDRESSING) <= set(i18n.MESSAGES)


def test_both_forms_render_for_every_member_facing_text():
    for code, texts in i18n.MESSAGES.items():
        if not i18n.member_facing(code):
            continue
        args = [f"x{i}" for i in range(10)]  # more than any text takes; the rest is ignored
        formal = i18n.message(code, "de", *args, form="sie")
        informal = i18n.message(code, "de", *args, form="du")
        assert formal and informal, code
        assert i18n.message(code, "en", *args, form="du") == i18n.message(code, "en", *args, form="sie"), code
        if "de@du" in texts:
            assert formal != informal, code


def test_address_form_follows_the_setting_in_mails_pdfs_and_errors(admin):
    mum, kid, single, ida = setup_club(admin)
    admin.patch(f"{API}/members/{ida['id']}", json={"email": "ida@example.org", "language": "de"})
    admin.patch(f"{API}/members/{ida['id']}/fee", json={"payment_method": "transfer"})
    run = final_run(admin)
    setup_mail(admin)
    assert ok(admin.get(f"{API}/club/texts"))["address"] == "sie"
    ok(admin.post(f"{API}/fees/runs/{run['id']}/requests/send", json={}))
    assert worker.wait(10)
    formal = FakeSmtp.sent[-1].get_body(("plain",)).get_content()
    assert "Guten Tag Ida Muster" in formal and "überweisen Sie" in formal and "Sie erhalten" in formal
    assert ok(admin.patch(f"{API}/club/texts", json={"address": "du"}))["address"] == "du"
    ok(admin.post(f"{API}/fees/runs/{run['id']}/requests/send", json={"again": True}))
    assert worker.wait(10)
    mail = FakeSmtp.sent[-1]
    informal = mail.get_body(("plain",)).get_content()
    assert "Hallo Ida Muster" in informal and "überweise " in informal and "Du erhältst" in informal
    pdf = next(p for p in mail.iter_attachments() if p.get_filename().endswith(".pdf")).get_content()
    assert "Bitte überweise" in pdf_text(pdf)
    # an error a member reads on a public page, in the club's form
    made = ok(admin.post(f"{API}/portal/links", json={"label": "x"}))
    ok(admin.post(f"{API}/consents/texts", json={"topic": "privacy", "required": True,
                                                 "content": {"de": {"title": "Datenschutz", "body": "…"}}}))
    stranger = make_client()
    body = {"token": token_of(made), "person": person(), "answers": {}, "signature": SIG, "signed_by": "Eva Neu"}
    r = stranger.post(f"{API}/public/join/submit", json=body, headers={"Accept-Language": "de"})
    assert r.json()["code"] == "consent_required" and "dich nicht aufnehmen" in r.json()["detail"]
    admin.patch(f"{API}/club/texts", json={"address": "sie"})
    r = stranger.post(f"{API}/public/join/submit", json=body, headers={"Accept-Language": "de"})
    assert "Sie nicht aufnehmen" in r.json()["detail"]


# --- own texts --------------------------------------------------------------------------------------------------------

def test_placeholders_are_checked(admin):
    def code_of(code, text, lang="de"):
        return admin.patch(f"{API}/club/texts", json={"texts": {code: {lang: text}}}).json().get("code")

    assert code_of("pr_mail_subject", "Rechnung {verein}") == "own_text_placeholder_unknown"
    assert code_of("pr_mail_fees", "Bitte zahlen.") == "own_text_placeholder_missing"  # {amount} is required
    assert code_of("own_invite_join", "Hallo") == "own_text_placeholder_missing"  # {link}
    assert code_of("pr_mail_subject", "Rechnung {club.__class__}") == "own_text_braces"
    assert code_of("pr_mail_subject", "Rechnung {0}") == "own_text_braces"
    assert code_of("pr_mail_subject", "Zeile 1\nZeile 2") == "own_text_one_line"
    assert code_of("pr_mail_fees", "{amount} " + "x" * 2000) == "own_text_too_long"
    assert code_of("pr_mail_fees", "{amount}\tTab") == "own_text_control"
    assert code_of("no_such_text", "x") == "own_text_unknown"
    assert code_of("pr_mail_subject", "x", "fr") == "unknown_language"
    preview = ok(admin.post(f"{API}/club/texts/preview", json={"code": "pr_mail_fees", "lang": "de",
                                                               "text": "Für {names}: {amount} bis {due}."}))
    assert re.match(r"^Für Erika Mustermann, Max Mustermann: 60,00\s€ bis \d\d\.\d\d\.\d{4}\.$", preview["text"])
    default = ok(admin.post(f"{API}/club/texts/preview", json={"code": "own_join_intro", "lang": "de",
                                                               "address": "du"}))
    assert "füll das Formular aus" in default["text"]
    assert ok(admin.post(f"{API}/club/texts/preview", json={"code": "own_invite_join", "lang": "en"}))["text"]


def test_own_text_wins_and_reset_brings_the_default_back(admin):
    mum, kid, single, ida = setup_club(admin)
    final_run(admin)
    texts = ok(admin.patch(f"{API}/club/texts", json={"texts": {
        "pr_mail_subject": {"de": "Beitrag {period} – {club}"},
        "pr_mail_fees": {"de": "Für {names} sind {amount} fällig. <b>{due}</b> {amount}?"},
        "doc_footer": {"en": "{club} · Bank: Sparkasse · {date}"}}}))
    own = {t["code"]: t for t in texts["items"]}
    assert own["pr_mail_subject"]["own"] == {"de": "Beitrag {period} – {club}"}
    assert own["pr_mail_subject"]["defaults"]["de"] == "Zahlungsaufforderung: {club}, Beiträge {period}"
    with db.session() as s:
        item = s.scalars(select(FeeItem).join(FeeRun).where(FeeItem.payer_name == "Ida Muster")).one()
        subject, body, files = payrequests.mail(s, item.id, "de", "Ida")
        en_subject, _, en_files = payrequests.mail(s, item.id, "en", "Ida")
    assert subject.startswith("Beitrag 01.01.2026") and subject.endswith("– Vereinsheim")
    # the club's own words go in as they are: no HTML is read, a value is never read as a placeholder again
    body = richtext.text(body)
    assert re.search(r"Für Ida Muster sind 60,00\s€ fällig\. <b>[\d.]*</b> 60,00\s€\?", body), body
    assert en_subject.startswith("Payment request")  # only German was replaced
    assert "Bank: Sparkasse" in pdf_text(en_files[0][2])
    ok(admin.patch(f"{API}/club/texts", json={"texts": {"pr_mail_subject": {"de": ""}}}))
    with db.session() as s:
        subject, _, _ = payrequests.mail(s, item.id, "de", "Ida")
    assert subject.startswith("Zahlungsaufforderung")
    # also where the default has a placeholder that must not be missing
    for text in ("Für {names}: {amount}", ""):
        ok(admin.patch(f"{API}/club/texts", json={"texts": {"pr_mail_fees": {"de": text}}}))
    assert "pr_mail_subject" not in {t["code"] for t in ok(admin.get(f"{API}/club/texts"))["items"] if t["own"]}


def test_values_are_never_read_as_placeholders_or_formats():
    assert owntexts.fill("{name}: {amount}", {"name": "{amount}", "amount": "5"}) == "{amount}: 5"
    texts = owntexts.Texts({"pr_mail_hello": {"de": "Moin {name}!"}})
    assert texts("pr_mail_hello", "de", name="{0} <x>") == "Moin {0} <x>!"
    assert texts("pr_mail_hello", "en", name="Ann") == "Hello Ann,"


def test_portal_texts_and_invitations(admin, client):
    look = client.get(f"{API}/public/club/texts").json()
    assert look["address"] == "sie" and "Bitte füllen Sie" in look["html"]["own_join_intro"]["de"]
    admin.patch(f"{API}/club/look", json={"name": "TSV Beispiel"})
    admin.patch(f"{API}/club/texts", json={"address": "du", "texts": {"own_consent_done": {"en": "Thanks, {club}!"}}})
    look = client.get(f"{API}/public/club/texts").json()
    assert "Bitte füll das" in look["html"]["own_join_intro"]["de"] and "TSV Beispiel" in \
        look["html"]["own_join_intro"]["de"]
    assert look["html"]["own_consent_done"]["en"].strip() == "<p>Thanks, TSV Beispiel!</p>"
    invite = ok(admin.post(f"{API}/club/texts/invite", json={
        "code": "own_invite_cancel", "lang": "de", "link": "https://tsv.example/cancel#abc", "first_name": "Mia",
        "valid_until": "2027-01-31"}))["text"]
    assert invite.startswith("Hallo Mia,") and "https://tsv.example/cancel#abc" in invite and "31.01.2027" in invite


def test_own_texts_are_markdown_and_values_are_not(admin, client):
    admin.patch(f"{API}/club/look", json={"name": "TSV *Beispiel* <b>"})
    ok(admin.patch(f"{API}/club/texts", json={"texts": {
        "own_join_intro": {"en": "## Welcome\n\n- [our rules]({club})\n- **{club}**\n\n<script>x</script>"},
        "own_invite_cancel": {"en": "**Hello {first_name}**\n\n[Cancel here]({link}) or {link}"}}}))
    shown = client.get(f"{API}/public/club/texts").json()["html"]["own_join_intro"]["en"]
    assert "<h2>Welcome</h2>" in shown and "<strong>TSV *Beispiel* &lt;b&gt;</strong>" in shown
    assert "<script" not in shown and "<em>" not in shown
    out = ok(admin.post(f"{API}/club/texts/invite", json={
        "code": "own_invite_cancel", "lang": "en", "link": "https://x.example/cancel#a_b_c", "first_name": "Mia *M*"}))
    # what is copied into a chat has no marks, and the link is whole
    assert out["text"] == ("Hello Mia *M*\n\nCancel here (https://x.example/cancel#a_b_c) or "
                           "https://x.example/cancel#a_b_c")
    assert out["html"].count('href="https://x.example/cancel#a_b_c"') == 2
    items = {t["code"]: t["markdown"] for t in ok(admin.get(f"{API}/club/texts"))["items"]}
    assert items["pr_mail_fees"] and items["own_join_intro"]
    assert not items["pr_mail_subject"] and not items["mail_footer_member"] and not items["doc_footer"]
    plain = ok(admin.post(f"{API}/club/texts/preview", json={"code": "doc_footer", "lang": "en", "text": "**{club}**"}))
    assert plain["text"].startswith("**") and plain["html"] == ""


# --- letterhead -------------------------------------------------------------------------------------------------------

FOOTER = ["Vorstand: Erika Muster\nMax Muster", "IBAN DE02 1203 0000 0000 2020 51", "Amtsgericht Köln VR 4711"]


def letterhead_on(admin, **extra):
    return ok(admin.patch(f"{API}/club/letterhead", json={
        "sender": "Sportweg 1\n50667 Köln", "footer": FOOTER, "window": "b", **extra}))


def test_every_generator_uses_the_letterhead():
    """No PDF is made without the letterhead: every document comes from letterhead.document (the made-up shop
    receipts of the demo are the one exception: they are no club papers)."""
    root = Path(__file__).parents[1] / "app"
    direct = [str(p.relative_to(root)) for p in root.rglob("*.py")
              if "pdfs.Document(" in p.read_text(encoding="utf-8")]
    assert sorted(direct) == ["letterhead.py", "pettycash/demo.py"]


def test_letterhead_in_letters_receipts_and_documents(admin, monkeypatch):
    letterhead_on(admin)
    made: list[pdfs.Document] = []
    original = pdfs.Renderer.add

    def keep(self, doc):
        made.append(doc)
        original(self, doc)

    monkeypatch.setattr(pdfs.Renderer, "add", keep)
    mum, kid, single, ida = setup_club(admin)
    admin.patch(f"{API}/members/{ida['id']}/fee", json={"payment_method": "cash"})
    admin.patch(f"{API}/club/letterhead", json={"cash_format": "Q-{year}-{number}", "digits": 4})
    run = final_run(admin)
    item = next(i for i in ok(admin.get(f"{API}/fees/runs/{run['id']}"))["items"] if i["payer_name"] == "Ida Muster")
    request = admin.get(f"{API}/fees/runs/{run['id']}/requests/{item['id']}", headers={"Accept-Language": "de"})
    text = pdf_text(request.content)
    for part in ("Vereinsheim", "Sportweg 1", "Vorstand: Erika Muster", "Amtsgericht Köln VR 4711", "Seite 1 von"):
        assert part in text, part
    paid = ok(admin.post(f"{API}/payments/claims/{item['id']}/payments", json={"amount_cents": 6000, "way": "cash"}))
    receipt = admin.get(f"{API}/payments/entries/{paid['entries'][0]['id']}/receipt")
    assert "Q-2026-0001" in pdf_text(receipt.content) and "Q-2026-0001" in receipt.headers["content-disposition"]
    with db.session() as s:
        assert "Quittung Nr. Q-2026-0001" in pdf_text(pdfs.render(papers.receipt(
            s, s.get(Payment, paid["entries"][0]["id"]), "de")).data)
    m = ok(admin.post(f"{API}/members", json={"first_name": "Kai", "last_name": "Ende", "joined_on": "2020-01-01"}))
    ok(admin.post(f"{API}/members/{m['id']}/cancel", json={"notice_on": "2026-05-19"}))
    preview = admin.get(f"{API}/club/letterhead/preview")
    assert preview.status_code == 200 and preview.content.startswith(b"%PDF")
    assert len(made) >= 4
    for doc in made:
        assert doc.letterhead is not None and doc.letterhead.footer_columns[2] == ["Amtsgericht Köln VR 4711"]
        assert doc.page_label


def test_din_5008_address_field_and_fold_marks(admin):
    letterhead_on(admin, sender_line="TSV · Sportweg 1 · 50667 Köln")
    with db.session() as s:
        doc = letterhead.document(s, "de", "Brief", recipient=["Erika Mustermann", "Musterstraße 1", "12345 Stadt"],
                                  to="An")
        data = pdfs.render(doc).data
        no_window = pdfs.render(letterhead.document(s, "de", "Ohne Anschrift")).data
    found: dict[str, tuple[float, float]] = {}

    def visit(text, cm, tm, font, size):
        if text.strip():
            found.setdefault(text.strip(), (tm[4], tm[5]))

    pypdf.PdfReader(io.BytesIO(data)).pages[0].extract_text(visitor_text=visit)
    mm = 72 / 25.4
    x, y = found["Erika Mustermann"]
    top = (297 - y / mm)  # mm from the top of the page
    assert 25 - 0.5 <= x / mm <= 25 + 0.5  # 20 mm field edge + 5 mm inside
    assert 45 + 17.7 <= top <= 45 + 45  # inside the address zone of form B
    rx, ry = found["TSV · Sportweg 1 · 50667 Köln"]
    assert 45 < 297 - ry / mm < 45 + 17.7  # the return address in the zone above it
    assert 297 - found["Brief"][1] / mm >= 98  # the text begins below the field
    # a document without an address (the cash book, an application) keeps the plain head
    assert "Ohne Anschrift" in pdf_text(no_window)


def test_letterhead_settings_are_checked(admin):
    assert admin.patch(f"{API}/club/letterhead", json={"sender": "\n".join(["x"] * 9)}).json()["code"] == \
        "lh_too_many_lines"
    assert admin.patch(f"{API}/club/letterhead", json={"footer": ["a", "b", "c", "d"]}).status_code == 422
    for bad in ("Q-{year}", "Q-{number}-{box}", "{number}{", "{number} {name}"):
        assert admin.patch(f"{API}/club/letterhead", json={"cash_format": bad}).json()["code"] == \
            "receipt_format_bad", bad
    out = ok(admin.patch(f"{API}/club/letterhead", json={"petty_format": "{box}/{year}/{number}", "digits": 3}))
    assert out["petty_example"].endswith("/007") and out["cash_example"] == "042"
    assert letterhead.receipt_label("K-{number}", 0, 12) == "K-12"


# --- terms ------------------------------------------------------------------------------------------------------------

def test_terms_version_is_recorded_at_sign_up(admin, client):
    assert client.get(f"{API}/public/club/terms").json() == {"items": []}
    template = ok(admin.get(f"{API}/club/terms/template", params={"doc": "terms"}))["text"]
    assert template["de"].startswith("> **Vorlage – keine Rechtsberatung.**")
    ok(admin.post(f"{API}/club/terms", json={"doc": "terms", "mode": "text",
                                             "text": {"de": "# Bedingungen\n\n<script>x</script> [a](javascript:x)",
                                                      "en": "# Terms"}}))
    ok(admin.post(f"{API}/club/terms", json={"doc": "imprint", "mode": "link", "url": "https://tsv.example/imp"}))
    assert admin.post(f"{API}/club/terms", json={"doc": "privacy", "mode": "link", "url": "javascript:x"}).json()[
        "code"] == "terms_bad_link"
    assert admin.post(f"{API}/consents/texts", json={"topic": "terms", "content": {"en": {"title": "x", "body": "y"}}}
                      ).json()["code"] == "terms_reserved"
    public = client.get(f"{API}/public/club/terms").json()["items"]
    assert [(d["doc"], d["mode"], d["version"]) for d in public] == [("terms", "text", 1), ("imprint", "link", 1)]
    page = client.get(f"{API}/public/club/terms/page", params={"doc": "terms"},
                      headers={"Accept-Language": "de"}).json()
    assert "<h1>Bedingungen</h1>" in page["html"] and "<script>" not in page["html"]
    assert 'href="javascript' not in page["html"] and page["stamp"].startswith("Fassung 1 vom")
    ok(admin.post(f"{API}/club/terms", json={"doc": "terms", "mode": "text", "text": {"de": "# Bedingungen 2"}}))
    made = ok(admin.post(f"{API}/portal/links", json={"label": "x"}))
    stranger = make_client()
    join = stranger.post(f"{API}/public/join/page", json={"token": token_of(made)}).json()
    terms_text = next(t for t in join["texts"] if t["topic"] == "terms")
    body = {"token": token_of(made), "person": person(), "answers": {}, "signature": SIG, "signed_by": "Eva Neu"}
    assert stranger.post(f"{API}/public/join/submit", json=body).json()["code"] == "consent_required"
    body["answers"] = {str(terms_text["id"]): True}
    ok(stranger.post(f"{API}/public/join/submit", json=body))
    application = ok(admin.get(f"{API}/portal/applications"))["items"][0]
    member_id = ok(admin.post(f"{API}/portal/applications/{application['id']}/accept",
                              json={"joined_on": "2026-01-01"}))["member_id"]
    answers = ok(admin.get(f"{API}/members/{member_id}/consents"))["items"]
    assert [(a["topic"], a["version"], a["agreed"]) for a in answers] == [("terms", 2, True)]
    assert ok(admin.get(f"{API}/club/terms"))["items"][0]["accepted"] == 1
    ok(admin.post(f"{API}/club/terms/remove", json={"doc": "terms"}))
    assert [d["doc"] for d in client.get(f"{API}/public/club/terms").json()["items"]] == ["imprint"]


def test_setup_file_sets_address_form_letterhead_and_terms(admin):
    import json

    file = {"format": "vereinsheim-setup", "version": 1, "club": {"address_form": "du"},
            "letterhead": {"sender": "Sportweg 1\n50667 Köln", "footer": ["Vorstand: A", "Bank: B"]},
            "terms": {"imprint_url": "https://tsv.example/impressum", "privacy_url": "https://tsv.example/ds"}}
    preview = ok(admin.post(f"{API}/setup/preview", json={"text": json.dumps(file)}))
    assert {(s["section"], s["action"]) for s in preview["steps"]} == {("club", "update"), ("letterhead", "update"),
                                                                        ("terms", "update")}
    assert ok(admin.get(f"{API}/club/texts"))["address"] == "sie"  # the preview wrote nothing
    ok(admin.post(f"{API}/setup/apply", json={"text": json.dumps(file)}))
    assert ok(admin.get(f"{API}/club/texts"))["address"] == "du"
    assert ok(admin.get(f"{API}/club/letterhead"))["footer"] == ["Vorstand: A", "Bank: B"]
    docs = {d["doc"]: d for d in ok(admin.get(f"{API}/club/terms"))["items"]}
    assert docs["imprint"]["url"] == "https://tsv.example/impressum" and docs["privacy"]["mode"] == "link"
    again = ok(admin.post(f"{API}/setup/preview", json={"text": json.dumps(file)}))
    assert {s["action"] for s in again["steps"]} == {"unchanged"}
