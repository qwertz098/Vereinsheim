"""Privacy notice generator: every module has its paragraph and only modules switched on appear, the questionnaire's
checks, answers put in as text (no Markdown, no HTML), versions with comparison and publishing on the terms page, the
AI prompt without member data, the German text in the club's address form, the supervisory authorities."""

from datetime import date
from typing import get_args

import pytest

from app import archive, consents, db, modules, portal, terms, worker
from app import settings as club_settings
from app.competitions import settings as comp_settings
from app.homepage import topics as hp_topics
from app.homepage.markdown import render
from app.models import Application
from app.privacy import answers, authorities, facts, texts

from .test_owntexts import DU, SIE

API = "/api/v1"

FULL = {"controller_address": "Sportplatzweg 1\n12345 Beispielstadt", "controller_email": "vorstand@tsv.example.org",
        "representatives": "Erika Mustermann (1. Vorsitzende)", "hosting": "provider",
        "hosting_provider": "Hetzner Online GmbH, Gunzenhausen", "hosting_location": "Deutschland", "state": "BY"}

# a heading or phrase that only the module's paragraph writes, per language
MARK = {"fees": ("**Beiträge und Zahlungen.**", "**Fees and payments.**"),
        "portal": ("**Aufnahmeantrag online.**", "**Online membership application.**"),
        "attendance": ("**Anwesenheitslisten.**", "**Attendance lists.**"),
        "messages": ("**Nachrichten.**", "**Messages.**"),
        "exports": ("**Listen, Statistiken und Verbandsmeldungen.**",
                    "**Lists, statistics and reports to federations.**"),
        "mail": ("**E-Mail-Postfächer des Vereins.**", "**Club mailboxes.**"),
        "homepage": ("**Website.**", "**Website.**"),
        "pettycash": ("**Handkasse.**", "**Petty cash.**"),
        "coachpay": ("**Übungsleiter-Abrechnung.**", "**Coach payments.**"),
        "competitions": ("**Wettkämpfe.**", "**Competitions.**"),
        "training": ("**Trainingsplan.**", "**Training plan.**"),
        "donations": ("**Spenden.**", "**Donations.**"),
        "workhours": ("**Arbeitsstunden.**", "**Work hours.**"),
        "honours": ("**Jubiläen und Ehrungen.**", "**Anniversaries and honours.**"),
        "assembly": ("**Versammlungen und Gremien.**", "**Assemblies and bodies.**"),
        "facilities": ("**Hallen und Inventar.**", "**Halls and inventory.**"),
        "qualifications": ("**Qualifikationen und Führungszeugnisse.**", "**Qualifications and police certificates.**"),
        "memberarea": ("**Mitgliederbereich.**", "**Members' area.**"),
        "badges": ("**Sportabzeichen.**", "**Sports Badge.**")}


def ok(r, status=200):
    assert r.status_code == status, r.text
    return r.json()


def _facts(form="sie", **on: bool) -> facts.Facts:
    return facts.Facts(local=False, modules={k: on.get(k, False) for k in modules.MODULES}, club_name="TSV Beispiel",
                       address_form=form, retention_years=10, signup_keep_days=90, message_keep_days=90, email="smtp",
                       auto_mails=["join", "consents", "cancellation"],
                       mail_relay_host="relay.example.org", mail_lock_when_left=True, whatsapp="api", sepa=True,
                       backups=True, backups_nightly=True, backup_keep_daily=14, backup_keep_monthly=12,
                       backup_host="github.com", photos_consent=True, results_consent=True, training_feedback=True,
                       badge_coaches=True, coach_consents=True, absences=True, certificate_keep_months=6,
                       docs_kinds=list(texts.DOCS_KINDS), docs_reads_receipts=True, vpn=True)


def test_every_module_has_a_paragraph():
    """A new module must say what it processes: add its paragraph to texts.MODULE_TEXTS (or return "" there when it
    processes no personal data) and a mark here."""
    assert set(texts.MODULE_TEXTS) == set(modules.MODULES)
    assert set(MARK) == set(modules.MODULES)
    a = answers.Answers(**FULL)
    for key in modules.MODULES:
        for i, lang in enumerate(texts.LANGS):
            assert MARK[key][i] in texts.MODULE_TEXTS[key](_facts(**{key: True}), a, lang), (key, lang)


@pytest.mark.parametrize("key", sorted(modules.MODULES))
def test_a_module_appears_only_when_it_is_on(key):
    a = answers.Answers(**FULL)
    for i, lang in enumerate(texts.LANGS):
        on = texts.generate(_facts(**{key: True}), a, lang, date(2026, 12, 21))
        off = texts.generate(_facts(), a, lang, date(2026, 12, 21))
        assert MARK[key][i] in on and MARK[key][i] not in off, (key, lang)


def test_everything_on_fits_the_terms_page():
    a = answers.Answers(**FULL, dpo=True, dpo_contact="Datenschutz GmbH", federations="Landessportbund Bayern",
                        insurance="ARAG", other_recipients="Steuerberater", extra="Eigene Hinweise.",
                        backup_provider="GitHub Inc., USA", backup_third_country=True, email_provider="Strato AG")
    for lang in texts.LANGS:
        md = texts.generate(_facts(**dict.fromkeys(modules.MODULES, True)), a, lang, date(2026, 12, 21))
        assert len(md) < terms.MAX_TEXT, (lang, len(md))
        assert "Vorlage – keine Rechtsberatung" in md or "Template – not legal advice" in md


def test_the_german_text_keeps_one_address_form():
    """Every module and option: with Sie no text says du, with Du none says Sie; English is the same in both."""
    a = answers.Answers(**{**FULL, "state": "other"}, authority_other="Behörde", dpo=True, dpo_contact="x",
                        hosting_third_country=True, federations="Verband", backup_third_country=True)
    on = dict.fromkeys(modules.MODULES, True)
    day = date(2026, 12, 21)
    for more in ({}, {"whatsapp": "links", "photos_consent": False, "results_consent": False,
                      "training_feedback": False, "sepa": False, "email": "own", "backup_host": "",
                      "backups_nightly": False, "mail_relay_host": "",
                      "mail_lock_when_left": False, "docs_kinds": [], "docs_reads_receipts": False},
                 {"local": True, "shared": "readable"}, {"local": True, "shared": "sealed"}):
        formal, informal = _facts(**on).model_copy(update=more), _facts("du", **on).model_copy(update=more)
        sie, du = texts.generate(formal, a, "de", day), texts.generate(informal, a, "de", day)
        assert SIE.search(sie) and not DU.search(sie), DU.search(sie)
        assert DU.search(du) and not SIE.search(du), SIE.search(du)
        assert texts.generate(formal, a, "en", day) == texts.generate(informal, a, "en", day)


def test_the_shared_folder_is_told():
    """app/shared: where the folder lies, that documents may be readable there, and nothing about it without one."""
    a = answers.Answers(**FULL, shared_provider="Wolke GmbH", shared_third_country=True)
    on, day = dict.fromkeys(modules.MODULES, True), date(2026, 12, 21)
    for lang, marks in (("de", ("Ordner", "verschlüsselt abgelegten Scan", "lesbare Dateien", "von anderen Rechnern")),
                        ("en", ("folder", "a scan stored encrypted", "readable files", "from other computers"))):
        text = {way: texts.generate(_facts(**on).model_copy(update={"local": True, "shared": way}), a, lang, day)
                for way in ("none", "sealed", "readable")}
        assert "Wolke" not in text["none"] and marks[3] in text["none"]
        for way in ("sealed", "readable"):
            assert text[way].count("Wolke GmbH") == 2 and marks[0] in text[way] and marks[3] not in text[way]
        assert marks[1] in text["sealed"] and marks[2] not in text["sealed"]
        assert marks[1] not in text["readable"] and marks[2] in text["readable"]
        own = a.model_copy(update={"shared_hosting": "own"})
        assert "Wolke" not in texts.generate(
            _facts(**on).model_copy(update={"local": True, "shared": "readable"}), own, lang, day)
    assert "shared_provider" in answers.missing(answers.Answers(**FULL), {"shared": "sealed"})
    assert "shared_provider" not in answers.missing(answers.Answers(**FULL), {"shared": "none"})


def test_authorities_match_the_questionnaire():
    assert set(get_args(answers.State)) == {"", "other", *authorities.AUTHORITIES}
    assert len(authorities.AUTHORITIES) == 16
    assert all(a.url.startswith("https://") for a in authorities.AUTHORITIES.values())
    md = texts.generate(_facts(), answers.Answers(**FULL), "de", date(2026, 12, 21))
    assert "Bayerisches Landesamt für Datenschutzaufsicht" in md


def test_answers_are_text_never_markdown_or_html():
    evil = "[klick](javascript:alert(1)) <script>alert(1)</script> **fett** # Titel\n- Liste\n1. Punkt"
    a = answers.Answers(**{**FULL, "controller_name": evil, "controller_address": evil, "representatives": evil,
                           "state": "other", "authority_other": evil, "federations": evil})
    for lang in texts.LANGS:
        html = render(texts.generate(_facts(exports=True), a, lang, date(2026, 12, 21)))
        assert "<script" not in html and "javascript:" not in html.replace("[klick](javascript:", "")
        assert "<a " not in html  # the only links come from the authority, which is "other" here
        assert "<strong>fett</strong>" not in html and "<h1>Titel" not in html and "<li>Liste" not in html
        assert "**fett**" in html  # shown as typed


def test_questionnaire_checks(admin):
    out = ok(admin.get(f"{API}/privacy/answers"))
    assert out["answers"]["hosting"] == "provider" and len(out["authorities"]) == 16
    r = admin.patch(f"{API}/privacy/answers", json={"controller_email": "kein-mail"})
    assert r.status_code == 422 and r.json()["fields"] == ["controller_email"]
    for bad in ({"state": "XX"}, {"hosting": "cloud"}, {"unknown": 1}, {"controller_name": "x" * 201}):
        assert admin.patch(f"{API}/privacy/answers", json=bad).status_code == 422, bad
    draft = ok(admin.get(f"{API}/privacy/draft"))
    assert draft["missing"] == ["controller_address", "controller_email", "hosting_provider", "state"]
    r = admin.post(f"{API}/privacy/versions", json={})
    assert r.status_code == 409 and r.json()["code"] == "privacy_incomplete"
    assert r.json()["fields"] == draft["missing"] and "controller_address" not in r.json()["detail"]  # no raw names
    ok(admin.patch(f"{API}/privacy/answers", json={**FULL, "dpo": True, "state": "other"}))
    assert ok(admin.get(f"{API}/privacy/draft"))["missing"] == ["dpo_contact", "authority_other"]
    ok(admin.patch(f"{API}/privacy/answers", json={"dpo": False, "state": "BY"}))
    assert ok(admin.get(f"{API}/privacy/draft"))["missing"] == []


def test_the_draft_follows_the_modules_and_settings(admin):
    ok(admin.patch(f"{API}/privacy/answers", json=FULL))
    ok(admin.patch(f"{API}/club/modules", json={"pettycash": True, "fees": False}))
    ok(admin.patch(f"{API}/members/archive/settings", json={"retention_years": 7}))
    draft = ok(admin.get(f"{API}/privacy/draft"))
    assert draft["facts"]["modules"]["pettycash"] and draft["facts"]["retention_years"] == 7
    assert "**Handkasse.**" in draft["text"]["de"] and "**Petty cash.**" in draft["text"]["en"]
    assert "**Beiträge und Zahlungen.**" not in draft["text"]["de"]
    assert "plus 7 Jahre" in draft["text"]["de"] and "<h1>" in draft["html"]["de"]
    # e-mail through a provider asks who it is
    ok(admin.patch(f"{API}/messages/settings", json={"smtp_host": "mail.example.org", "sender_address": "a@b.de"}))
    assert ok(admin.get(f"{API}/privacy/draft"))["missing"] == ["email_provider"]


def test_versions_compare_and_publish(admin):
    ok(admin.patch(f"{API}/privacy/answers", json=FULL))
    v1 = ok(admin.post(f"{API}/privacy/versions", json={"note": "first"}))
    assert v1["item"]["version"] == 1 and not v1["item"]["edited"] and v1["facts"]["club_name"]
    edited = v1["text"]["de"] + "\nEin eigener Satz.\n"
    v2 = ok(admin.post(f"{API}/privacy/versions", json={"text": {"de": edited}}))
    assert v2["item"]["edited"] and v2["text"]["de"].endswith("Ein eigener Satz.\n")
    assert v2["text"]["en"] == v1["text"]["en"]  # the language not edited is the draft
    diff = ok(admin.get(f"{API}/privacy/diff", params={"a": v1["item"]["id"], "b": v2["item"]["id"], "lang": "de"}))
    assert diff["added"] == 2 and diff["removed"] == 0  # the empty line and the sentence
    assert {"op": "+", "text": "Ein eigener Satz."} in diff["lines"]
    assert ok(admin.get(f"{API}/privacy/diff", params={"a": v1["item"]["id"], "b": v2["item"]["id"],
                                                         "lang": "en"}))["added"] == 0
    # too long for the terms page
    r = admin.post(f"{API}/privacy/versions", json={"text": {"de": "x" * (terms.MAX_TEXT + 1)}})
    assert r.status_code == 400 and r.json()["code"] == "privacy_too_long"
    ok(admin.post(f"{API}/privacy/versions", json={"text": {"de": "x" * terms.MAX_TEXT}}))  # exactly the limit
    ok(admin.delete(f"{API}/privacy/versions/{v2['item']['id'] + 1}"))
    # publish: the next version of the terms page's privacy document
    out = ok(admin.post(f"{API}/privacy/versions/{v1['item']['id']}/publish", json={}))
    assert out["published_version"] == 1 and [i["live"] for i in out["items"]] == [False, True]
    out = ok(admin.post(f"{API}/privacy/versions/{v2['item']['id']}/publish", json={}))
    assert out["published_version"] == 2 and [i["live"] for i in out["items"]] == [True, False]
    with db.session() as s:
        stored = terms.published(s, "privacy")
    assert stored.mode == "text" and stored.version == 2 and stored.text["de"].endswith("Ein eigener Satz.")
    # a published version stays, another can go
    r = admin.delete(f"{API}/privacy/versions/{v1['item']['id']}")
    assert r.status_code == 409 and r.json()["code"] == "privacy_published_stays"
    v3 = ok(admin.post(f"{API}/privacy/versions", json={}))
    ok(admin.delete(f"{API}/privacy/versions/{v3['item']['id']}"))
    assert admin.get(f"{API}/privacy/versions/{v3['item']['id']}").status_code == 404
    assert [i["version"] for i in ok(admin.get(f"{API}/privacy/versions"))["items"]] == [2, 1]


def test_the_notice_follows_the_clubs_address_form(admin):
    ok(admin.patch(f"{API}/privacy/answers", json=FULL))
    formal = ok(admin.post(f"{API}/privacy/versions", json={}))
    assert "Ihre Rechte" in formal["text"]["de"]
    ok(admin.patch(f"{API}/club/texts", json={"address": "du"}))
    draft = ok(admin.get(f"{API}/privacy/draft"))
    assert "Deine Rechte" in draft["text"]["de"] and "Your rights" in draft["text"]["en"]
    assert '"address_form": "du"' in ok(admin.get(f"{API}/privacy/prompt"))["prompt"]
    kept = ok(admin.get(f"{API}/privacy/versions/{formal['item']['id']}"))
    assert kept["text"] == formal["text"]


def test_the_terms_page_shows_the_published_version(admin):
    def live():
        out = ok(admin.get(f"{API}/privacy/versions"))
        return out["items"][0]["live"], out["published_elsewhere"], out["published_version"]

    ok(admin.patch(f"{API}/privacy/answers", json=FULL))
    v = ok(admin.post(f"{API}/privacy/versions", json={}))["item"]["id"]
    ok(admin.post(f"{API}/privacy/versions/{v}/publish", json={}))
    page = ok(admin.get(f"{API}/public/club/terms/page", params={"doc": "privacy"},
                        headers={"Accept-Language": "de"}))
    assert page["mode"] == "text" and page["version"] == 1 and "Mitgliederverwaltung" in page["html"]
    assert live() == (True, False, 1)
    # the board writes its own text on the terms page: the generator's version is no longer what members read
    ok(admin.post(f"{API}/club/terms", json={"doc": "privacy", "mode": "text", "text": {"de": "Eigenes"}}))
    assert live() == (False, True, 2)
    v = ok(admin.post(f"{API}/privacy/versions", json={}))["item"]["id"]
    ok(admin.post(f"{API}/privacy/versions/{v}/publish", json={}))
    assert live() == (True, False, 3)
    ok(admin.post(f"{API}/club/terms/remove", json={"doc": "privacy"}))
    assert live() == (False, False, 0)


def test_the_prompt_holds_no_member_data(admin):
    ok(admin.patch(f"{API}/privacy/answers", json=FULL))
    dep = ok(admin.post(f"{API}/departments", json={"name": "Geheimabteilung"}))
    ok(admin.post(f"{API}/members", json={"first_name": "Zacharias", "last_name": "Quaxenbrink",
                                         "joined_on": "2020-01-01", "email": "zq@private.example",
                                         "phone": "+49 170 5550123", "iban": "DE89 3704 0044 0532 0130 00",
                                         "account_holder": "Zacharias Quaxenbrink",
                                         "street": "Geheimgasse 7", "birth_date": "2011-05-05"}))
    for ui, target in (("de", "de"), ("en", "en"), ("de", "en")):
        p = ok(admin.get(f"{API}/privacy/prompt", params={"target": target},
                         headers={"Accept-Language": ui}))["prompt"]
        for secret in ("Zacharias", "Quaxenbrink", "zq@private", "5550123", "DE89", "0532", "Geheimgasse",
                       "2011-05-05", dep["name"]):
            assert secret not in p, secret
        assert "Sportplatzweg 1" in p  # the club's own answers are in it
        if ui == target == "en":
            assert "Datenschutzerklärung" not in p and "Improve the wording" in p
    assert "Verbessere" in ok(admin.get(f"{API}/privacy/prompt", headers={"Accept-Language": "de"}))["prompt"]


def test_the_audit_log_holds_no_answers(admin):
    from tests.test_scenarios import audit_rows

    ok(admin.patch(f"{API}/privacy/answers", json=FULL))
    ok(admin.post(f"{API}/privacy/versions", json={"note": "Zweitschrift"}))
    for row in audit_rows():
        blob = f"{row.target} {row.detail}"
        for value in ("Sportplatzweg", "vorstand@", "Hetzner", "Zweitschrift"):
            assert value not in blob, (row.command, value)


# --- review 2026-12-21 (Fable) ----------------------------------------------------------------------------------------

DAY = date(2026, 12, 21)


def _text(lang="de", a=None, on=(), **more) -> str:
    f = _facts(**dict.fromkeys(on, True)).model_copy(update=more)
    return texts.generate(f, answers.Answers(**{**FULL, **(a or {})}), lang, DAY)


def _draft(admin) -> dict:
    return ok(admin.get(f"{API}/privacy/draft"))


def test_1_12_retention_says_what_the_app_does():
    """The app reminds of archived members, the board deletes by hand; books are anonymised; the rest is named too."""
    assert "Nothing is ever deleted by itself" in " ".join(archive.__doc__.split())  # changes that? change the notice
    de, en = _text(), _text("en")
    assert "löschen sie dann" not in de and "erinnert die Vereinssoftware den Vorstand" in " ".join(de.split())
    assert "and then delete it" not in en and "by hand, it is not deleted automatically" in en
    assert "Protokoll der Änderungen" in de and "Log of changes" in en
    marks = {"fees": ("Buchungsunterlagen (Beitragsläufe und Zahlungen)",
                      "Bookkeeping records (fee runs and payments)"),
             "coachpay": ("Buchungsunterlagen (Übungsleiter-Abrechnungen)", "Bookkeeping records (coach payments)"),
             "pettycash": ("Buchungen der Handkasse: dauerhaft", "Petty cash entries: permanently"),
             "attendance": ("Anwesenheitslisten: mit Namen, bis", "Attendance lists: with names until"),
             "competitions": ("Wettkampfergebnisse: mit Namen, bis", "Competition results: with names until"),
             "portal": ("Nicht angenommene Aufnahmeanträge: 90 Tage", "Applications not accepted: 90 days"),
             "donations": ("Spenden und Zuwendungsbestätigungen: bis",
                           "Donations and donation receipts: until"),
             "messages": ("Adressen im Versandprotokoll: 90 Tage", "addresses in the message log: 90 days")}
    for key, both in marks.items():
        for lang, mark in zip(texts.LANGS, both, strict=True):
            assert mark in _text(lang, on=(key,)) and mark not in _text(lang), (key, lang)


def test_police_certificates_are_named_with_what_is_noted_and_how_long(admin):
    on = ("qualifications",)
    de, en = _text(on=on), _text("en", on=on)
    assert "eine Kopie oder seinen Inhalt speichern wir nicht" in de and "never store the certificate, a copy" in en
    assert "§ 72a Abs. 5 SGB VIII" in de and "Kinderschutz" in de
    assert "spätestens 6 Monate nach dem Ende" in de and "at the latest 6 months after the activity ends" in en
    assert "spätestens einen Monat nach" in _text(on=on, certificate_keep_months=1)
    assert "sofort nach dem Ende" in _text(on=on, certificate_keep_months=0)
    assert "Übungsleiter-Seite" in de and "Trainerlizenzen erscheinen" not in de
    assert "Trainerlizenzen erscheinen" in _text(on=(*on, "coachpay"))
    ok(admin.patch(f"{API}/club/modules", json={"qualifications": True}))
    ok(admin.patch(f"{API}/qualifications/settings", json={"retention_months": 3}))
    assert "spätestens 3 Monate nach dem Ende" in _draft(admin)["text"]["de"]


def test_2_own_mail_server_only_when_it_really_sends(admin):
    ok(admin.patch(f"{API}/privacy/answers", json=FULL))
    ok(admin.patch(f"{API}/club/modules", json={"mail": True}))
    ok(admin.patch(f"{API}/mail/settings", json={"send_via_own": True}))
    assert _draft(admin)["facts"]["email"] == "none"  # switched on, but not set up, and no SMTP account either
    ok(admin.patch(f"{API}/messages/settings", json={"smtp_host": "smtp.gmail.com", "sender_address": "a@b.de"}))
    draft = _draft(admin)
    assert draft["facts"]["email"] == "smtp" and draft["missing"] == ["email_provider"]
    ok(admin.patch(f"{API}/privacy/answers", json={"email_provider": "Google"}))
    assert "E-Mail-Versand: Google" in _draft(admin)["text"]["de"]
    ok(admin.patch(f"{API}/mail/settings", json={"domain": "tsv.example.org", "hostname": "mail.tsv.example.org"}))
    draft = _draft(admin)
    assert draft["facts"]["email"] == "own" and "E-Mail-Versand:" not in draft["text"]["de"]


def test_3_the_relay_of_the_own_mail_server_is_a_recipient(admin):
    ok(admin.patch(f"{API}/privacy/answers", json=FULL))
    ok(admin.patch(f"{API}/club/modules", json={"mail": True}))
    ok(admin.patch(f"{API}/mail/settings", json={"outgoing": "relay", "relay_host": "smtp.relay.example"}))
    draft = _draft(admin)
    assert draft["facts"]["mail_relay_host"] == "smtp.relay.example" and draft["missing"] == ["mail_relay_provider"]
    ok(admin.patch(f"{API}/privacy/answers", json={"mail_relay_provider": "Relay AG"}))
    draft = _draft(admin)
    assert draft["missing"] == [] and "Mailservers: Relay AG (Auftragsverarbeiter)" in draft["text"]["de"]
    assert "mail server: Relay AG (processor)" in draft["text"]["en"]
    ok(admin.patch(f"{API}/mail/settings", json={"outgoing": "direct"}))
    assert _draft(admin)["facts"]["mail_relay_host"] == ""
    ok(admin.patch(f"{API}/mail/settings", json={"outgoing": "relay"}))
    assert _draft(admin)["facts"]["mail_relay_host"]
    ok(admin.patch(f"{API}/club/modules", json={"mail": False}))
    assert _draft(admin)["facts"]["mail_relay_host"] == ""


def test_4_third_countries_are_asked_for_every_recipient():
    none = ("keine personenbezogenen Daten in Länder außerhalb", "no personal data to countries outside")
    ticks = {"hosting_third_country": ("Hosting", "hosting"),
             "email_third_country": ("E-Mail-Versand", "sending e-mail"),
             "mail_relay_third_country": ("Zustellung der E-Mails unseres Mailservers",
                                          "delivering the e-mail of our mail server"),
             "other_third_country": ("weitere oben genannte Empfänger", "other recipients named above")}
    for i, lang in enumerate(texts.LANGS):
        assert none[i] in _text(lang, whatsapp="off")
        assert none[i] not in _text(lang, whatsapp="api") and "Meta Platforms, Inc." in _text(lang, whatsapp="api")
        for tick, names in ticks.items():
            md = _text(lang, {tick: True}, whatsapp="off")
            assert none[i] not in md and f": {names[i]}. " in md, (tick, lang)
            assert texts.placeholders(md), tick
            md = _text(lang, {tick: True, "third_country_basis": "Standardvertragsklauseln"}, whatsapp="off")
            assert "Standardvertragsklauseln." in md and not texts.placeholders(md), tick
        assert none[i] not in _text(lang, {"backup_third_country": True}, whatsapp="off")
        # a tick left from a provider no longer used says nothing
        assert none[i] in _text(lang, {"email_third_country": True, "backup_third_country": True,
                                       "mail_relay_third_country": True}, whatsapp="off", email="own", backup_host="",
                                mail_relay_host="")


def test_5_only_what_is_encrypted_is_called_so():
    everything = tuple(modules.MODULES)
    assert "abgelegte Dateien (z. B. Anträge, Belege, Bilder) verschlüsselt gespeichert" in _text()
    assert "stored files (e.g. applications, receipts, pictures) are stored encrypted" in _text("en")
    assert "Bankdaten verschlüsselt" not in _text(on=everything)
    assert "bank details are stored encrypted" not in _text("en", on=everything)


def test_6_7_backups_as_they_are_made(admin):
    ok(admin.patch(f"{API}/privacy/answers", json=FULL))
    draft = _draft(admin)  # a fresh club: nightly is set, but without a key no backup is made
    assert not draft["facts"]["backups"] and not draft["facts"]["backups_nightly"]
    for lang, words in (("de", ("Wir sichern", "Sicherungen:")), ("en", ("We back up", "Backups:"))):
        assert not any(w in draft["text"][lang] for w in words), lang
    ok(admin.post(f"{API}/backup/key", json={"passphrase": "correct horse battery staple 42"}))
    draft = _draft(admin)
    assert "Wir sichern die Daten jede Nacht verschlüsselt." in draft["text"]["de"]
    assert "Tagessicherungen (14) und Monatssicherungen (12)" in draft["text"]["de"]
    ok(admin.patch(f"{API}/backup/settings", json={"nightly": False, "keep_monthly": 0, "keep_daily": 5}))
    draft = _draft(admin)
    assert "Wir sichern die Daten verschlüsselt." in draft["text"]["de"]
    assert "Tagessicherungen (5);" in draft["text"]["de"] and "Monatssicherungen" not in draft["text"]["de"]
    assert "daily ones (5);" in draft["text"]["en"]
    # copies pushed by hand lie on the Git server too
    ok(admin.patch(f"{API}/backup/settings", json={"repo_url": "git@GitHub.com:club/backup.git",
                                                   "repo_nightly": False}))
    draft = _draft(admin)
    assert draft["facts"]["backup_host"] == "github.com" and draft["missing"] == ["backup_provider"]
    ok(admin.patch(f"{API}/privacy/answers", json={"backup_provider": "GitHub Inc."}))
    assert "Datensicherung: GitHub Inc. (nur verschlüsselt)" in _draft(admin)["text"]["de"]


def test_8_channels_named_are_those_in_use(admin):
    on = ("messages",)
    for lang in texts.LANGS:
        for md in (_text(lang, {"whatsapp": False}, on, whatsapp="links"), _text(lang, on=on, whatsapp="off")):
            assert "WhatsApp" not in md and "Meta" not in md, lang
        # set up through the Cloud API it is in use, whatever the answer says
        assert "Meta Platforms Ireland" in _text(lang, {"whatsapp": False}, on, whatsapp="api")
    assert "(z. B. Eltern) per E-Mail und WhatsApp." in _text(on=on)
    assert "(z. B. Eltern) per E-Mail." in _text(on=on, whatsapp="off")
    assert "(z. B. Eltern) per WhatsApp." in _text(on=on, email="none")
    assert "(z. B. Eltern). Pflicht" in _text(on=on, email="none", whatsapp="off")
    ok(admin.patch(f"{API}/privacy/answers", json=FULL))
    assert _draft(admin)["facts"]["whatsapp"] == "links" and "WhatsApp" in _draft(admin)["text"]["de"]
    ok(admin.patch(f"{API}/privacy/answers", json={"whatsapp": False}))
    assert "WhatsApp" not in _draft(admin)["text"]["de"]
    ok(admin.patch(f"{API}/messages/settings", json={"whatsapp_mode": "api", "whatsapp_phone_number_id": "123",
                                                     "whatsapp_token": "t" * 40}))
    draft = _draft(admin)
    assert draft["facts"]["whatsapp"] == "api" and "WhatsApp Business Cloud API" in draft["text"]["de"]
    ok(admin.patch(f"{API}/club/modules", json={"messages": False}))
    assert _draft(admin)["facts"]["whatsapp"] == "off"


def test_9_unsubscribing_and_locked_mailboxes(admin):
    assert "Abmeldehinweis in jeder Informations-E-Mail" in _text(on=("messages",))
    assert "each news e-mail says how to unsubscribe" in _text("en", on=("messages",))
    assert "Abmeldehinweis" not in _text(on=("messages",), email="none")
    assert "Mitgliedschaftsbestätigung am Bildschirm" in _text(on=("messages",), email="smtp")
    assert "am Bildschirm" not in _text(on=("messages",), email="none")
    ok(admin.patch(f"{API}/privacy/answers", json=FULL))
    ok(admin.patch(f"{API}/club/modules", json={"mail": True}))
    draft = _draft(admin)
    assert "werden gesperrt" in draft["text"]["de"] and "are locked" in draft["text"]["en"]
    ok(admin.patch(f"{API}/mail/settings", json={"lock_when_left": False}))
    draft = _draft(admin)
    assert "werden gesperrt" not in draft["text"]["de"] and "are locked" not in draft["text"]["en"]


def test_10_old_sign_ups_go_without_anybody_opening_the_portal(client):
    assert portal._cleanup_hourly in worker._HOUSEKEEPING
    with db.session(write=True) as s:
        for at in ("2020-01-01T00:00:00+00:00", "2999-01-01T00:00:00+00:00"):
            s.add(Application(display_name="Alt", data_enc="x", created_at=at))
    worker._housekeeping()
    with db.session() as s:
        assert [a.created_at[:4] for a in s.query(Application)] == ["2999"]


def test_11_the_public_pages_are_described_whatever_module_they_belong_to():
    for lang, law in (("de", "§ 25 Abs. 2 TDDDG"), ("en", "§ 25(2) TDDDG")):
        for on in ((), ("portal",), ("attendance",), ("homepage",), ("messages",)):
            assert _text(lang, on=on).count(law) == 1, (lang, on)
    assert "Entwurf des Aufnahmeantrags" in _text(on=("portal",)) and "Entwurf des Aufnahmeantrags" not in _text()
    assert "Auf dem Gerät von Übungsleitern" in _text(on=("attendance",))
    assert "Auf dem Gerät von Übungsleitern" not in _text(on=("portal",))


def test_the_training_plan_and_its_feedback(admin):
    """Feedback is described only when the club asks for it: in the module's paragraph and in what a browser keeps."""
    on = ("training",)
    for lang, marks in (("de", ("Rückmeldung geben, anonym", "auf der Rückmeldeseite des Trainings")),
                        ("en", ("voluntary feedback", "on the training feedback page"))):
        for mark in marks:
            assert mark in _text(lang, on=on) and mark not in _text(lang, on=on, training_feedback=False), (lang, mark)
    assert "Übungsleiter-Seite" in _text(on=on)  # the coach's link works with this module alone
    three = _text(on=("attendance", "competitions", "training"))
    assert "- Anwesenheitslisten, Wettkampfergebnisse und Trainingspläne: mit Namen, bis" in three
    assert "- Trainingspläne: mit Namen, bis das Mitglied gelöscht wird" in _text(on=on)
    ok(admin.patch(f"{API}/privacy/answers", json=FULL))
    ok(admin.patch(f"{API}/club/modules", json={"training": True}))
    assert not _draft(admin)["facts"]["training_feedback"]  # off by default
    ok(admin.patch(f"{API}/training/settings", json={"participant_feedback": True}))
    assert _draft(admin)["facts"]["training_feedback"]
    ok(admin.patch(f"{API}/club/modules", json={"training": False}))
    assert not _draft(admin)["facts"]["training_feedback"]


def test_12_18_consent_topics_and_the_website(admin, monkeypatch):
    """Photos and results by name only with their topic, and results only where there is a website."""
    ok(admin.patch(f"{API}/privacy/answers", json=FULL))
    ok(admin.patch(f"{API}/club/modules", json={"competitions": True, "homepage": True}))
    draft = _draft(admin)
    assert not draft["facts"]["photos_consent"] and not draft["facts"]["results_consent"]
    assert "Ergebnisse veröffentlichen wir nicht mit Namen" in draft["text"]["de"]
    monkeypatch.setattr(hp_topics, "photos_topic", lambda s: "photos")
    monkeypatch.setattr(comp_settings, "results_topic", lambda s: "results")
    draft = _draft(admin)
    assert draft["facts"]["photos_consent"] and draft["facts"]["results_consent"]
    assert "wenn alle markierten Personen eingewilligt" in draft["text"]["de"]
    assert "Auf unserer Website erscheinen Ergebnisse" in draft["text"]["de"]
    ok(admin.patch(f"{API}/club/modules", json={"homepage": False}))
    draft = _draft(admin)
    assert not draft["facts"]["photos_consent"] and not draft["facts"]["results_consent"]
    assert "Website" not in draft["text"]["de"] and "website" not in draft["text"]["en"].lower()


def test_18_the_other_facts_follow_their_settings(admin):
    ok(admin.patch(f"{API}/privacy/answers", json=FULL))
    with db.session(write=True) as s:
        club_settings.store(s, "portal", consents.portal_settings(s).model_copy(update={"keep_days": 33}))
    ok(admin.patch(f"{API}/messages/settings", json={"keep_days": 44}))
    draft = _draft(admin)
    assert draft["facts"]["signup_keep_days"] == 33 and "löschen wir nach 33 Tagen" in draft["text"]["de"]
    assert draft["facts"]["message_keep_days"] == 44 and "Adressen nach 44 Tagen" in draft["text"]["de"]
    assert draft["facts"]["sepa"] and "- Banken (SEPA-Lastschrift)" in draft["text"]["de"]
    ok(admin.patch(f"{API}/fees/settings", json={"direct_debit": False}))
    draft = _draft(admin)
    assert not draft["facts"]["sepa"] and "Lastschrift)" not in draft["text"]["de"]
    ok(admin.patch(f"{API}/fees/settings", json={"direct_debit": True}))
    ok(admin.patch(f"{API}/club/modules", json={"fees": False}))
    assert not _draft(admin)["facts"]["sepa"]


def test_18_recipients():
    a = {"email_provider": "Mailhaus", "backup_provider": "Githaus", "federations": "LSB", "insurance": "ARAG",
         "other_recipients": "Steuerbüro"}
    for lang, lines in (("de", ("Hosting: Hetzner Online GmbH, Gunzenhausen (Auftragsverarbeiter)",
                                "E-Mail-Versand: Mailhaus (Auftragsverarbeiter)",
                                "WhatsApp: Meta Platforms Ireland Ltd. (Auftragsverarbeiter)",
                                "Datensicherung: Githaus (nur verschlüsselt)", "Banken (SEPA-Lastschrift)",
                                "Verbände: LSB", "Versicherung im Schadensfall: ARAG", "Steuerbüro")),
                        ("en", ("Hosting: Hetzner Online GmbH, Gunzenhausen (processor)",
                                "Sending e-mail: Mailhaus (processor)",
                                "WhatsApp: Meta Platforms Ireland Ltd. (processor)",
                                "Backups: Githaus (encrypted only)",
                                "Banks (SEPA direct debit)", "Federations: LSB",
                                "Insurance in case of a claim: ARAG", "Steuerbüro"))):
        md = _text(lang, a, ("exports",)).splitlines()
        assert not [x for x in lines if f"- {x}" not in md], lang
        less = _text(lang, {"hosting": "own"}, (), email="own", whatsapp="links", backup_host="", sepa=False,
                     mail_relay_host="").splitlines()
        assert not [x for x in lines if f"- {x}" in less], lang


@pytest.mark.parametrize("state", sorted(authorities.AUTHORITIES))
def test_18_the_authority_of_each_state(state):
    names = {"BW": "Baden-Württemberg", "BY": "Bayerisches", "BE": "Berliner", "BB": "Brandenburg", "HB": "Bremen",
             "HH": "Hamburgische", "HE": "Hessische", "MV": "Mecklenburg-Vorpommern", "NI": "Niedersachsen",
             "NW": "Nordrhein-Westfalen", "RP": "Rheinland-Pfalz", "SL": "Saarland", "SN": "Sächsische",
             "ST": "Sachsen-Anhalt", "SH": "Schleswig-Holstein", "TH": "Thüringer"}
    for lang in texts.LANGS:
        line = [x for x in _text(lang, {"state": state}).splitlines() if "Art. 77" in x]
        assert len(line) == 1 and names[state] in line[0] and f"<{authorities.AUTHORITIES[state].url}>" in line[0]


def test_13_published_without_the_note_and_never_with_placeholders(admin):
    def page(lang="de"):
        return ok(admin.get(f"{API}/public/club/terms/page", params={"doc": "privacy"},
                            headers={"Accept-Language": lang}))["html"]

    ok(admin.patch(f"{API}/privacy/answers", json={**FULL, "hosting_third_country": True}))
    assert len(_draft(admin)["placeholders"]) == 2  # one per language
    item = ok(admin.post(f"{API}/privacy/versions", json={}))["item"]
    assert item["placeholders"] and item["created_by"] == "anna"
    r = admin.post(f"{API}/privacy/versions/{item['id']}/publish", json={"checked": True})
    assert r.status_code == 409 and r.json()["code"] == "privacy_placeholders"
    assert "[Angemessenheitsbeschluss" in r.json()["detail"]
    ok(admin.patch(f"{API}/privacy/answers", json={"third_country_basis": "Standardvertragsklauseln [SCC]"}))
    unchecked = ok(admin.post(f"{API}/privacy/versions", json={}))
    assert unchecked["item"]["placeholders"] == []
    ok(admin.post(f"{API}/privacy/versions/{unchecked['item']['id']}/publish", json={}))
    assert "keine Rechtsberatung" in page() and "not legal advice" in page("en")
    checked = ok(admin.post(f"{API}/privacy/versions", json={}))["item"]["id"]
    out = ok(admin.post(f"{API}/privacy/versions/{checked}/publish", json={"checked": True}))
    assert out["items"][0]["live"] and out["items"][0]["published_by"] == "anna"
    assert "Rechtsberatung" not in page() and "legal advice" not in page("en") and "Hier informieren wir Sie" in page()
    record = ok(admin.get(f"{API}/privacy/versions/{checked}"))  # the record is what members read
    assert "Rechtsberatung" not in record["text"]["de"] and record["text"]["de"].startswith("# Datenschutzerklärung")


def test_13_what_counts_as_a_placeholder():
    authority, basis = texts.AUTHORITY[0], texts.TRANSFER_BASIS[0]
    assert texts.placeholders(f"Von {authority} und {basis}, {authority}") == [authority, basis]
    assert texts.placeholders("- [ ] Aushang prüfen, siehe Satzung [1], Kontakt [Vorstand]") == []
    assert texts.without_note("# T\n\n> Zitat\n\n> **Vorlage –\n> keine Rechtsberatung**\n\nText") == \
        "# T\n\n> Zitat\n\nText"


def test_14_a_version_is_published_once(admin):
    ok(admin.patch(f"{API}/privacy/answers", json=FULL))
    ids = [ok(admin.post(f"{API}/privacy/versions", json={}))["item"]["id"] for _ in range(2)]
    for i in ids:
        out = ok(admin.post(f"{API}/privacy/versions/{i}/publish", json={}))
    first = out["items"][1]
    for i in ids:  # the earlier one and the live one
        r = admin.post(f"{API}/privacy/versions/{i}/publish", json={})
        assert r.status_code == 409 and r.json()["code"] == "privacy_already_published"
    out = ok(admin.get(f"{API}/privacy/versions"))
    assert out["items"][1] == first and first["published_as"] == 1 and out["published_version"] == 2


def test_15_a_number_is_never_given_twice(admin):
    ok(admin.patch(f"{API}/privacy/answers", json=FULL))
    saved = [ok(admin.post(f"{API}/privacy/versions", json={}))["item"] for _ in range(2)]
    ok(admin.delete(f"{API}/privacy/versions/{saved[1]['id']}"))
    assert ok(admin.post(f"{API}/privacy/versions", json={}))["item"]["version"] == 3


def test_16_a_draft_too_long_is_reported(admin, monkeypatch):
    monkeypatch.setattr(terms, "MAX_TEXT", 20000)  # the generated notice stays below the real limit
    ok(admin.patch(f"{API}/club/modules", json=dict.fromkeys(modules.MODULES, True)))
    ok(admin.patch(f"{API}/privacy/answers", json={
        **FULL, "extra": "x" * 5000, "federations": "*" * 1000, "other_recipients": "*" * 1000}))  # "*" becomes "\\*"
    draft = _draft(admin)
    assert draft["too_long"] == [k for k, t in draft["text"].items() if len(t.strip()) > terms.MAX_TEXT] != []


def test_19_the_host_of_the_backup_address(admin):
    with db.session(write=True) as s:
        from app import backup

        for url, host in (("git@github.com:club/backup.git", "github.com"),
                          ("https://gitlab.example.org/club/b.git", "gitlab.example.org"),
                          ("ssh://git@codeberg.org:22/club/b.git", "codeberg.org"), ("https://[::1]/x", "::1"),
                          ("file:///srv/x", ""), ("/srv/x", ""), ("", "")):
            club_settings.store(s, "backup", backup.load_config(s).model_copy(update={"repo_url": url}))
            assert facts.collect(s).backup_host == host, url


def test_20_answers_read_like_text_in_the_markdown():
    md = _text(a={"controller_phone": "+49 123", "controller_name": "TSV\n- Beispiel", "other_recipients": "- Büro"})
    assert "Telefon: +49 123" in md  # no backslash in the middle of a line
    assert md.startswith("# Datenschutzerklärung – TSV - Beispiel\n")  # one line
    assert "- \\- Büro" in md  # at a line's start still text
    assert texts.esc("1. a\n2. b") == "1\\. a  \n2\\. b" and texts.esc("1. a\n2. b", True) == "1. a  \n2\\. b"


def test_22_the_preview_is_the_terms_page_renderer(admin):
    out = ok(admin.post(f"{API}/privacy/preview", json={"text": "**fett** <script>x</script>"}))
    assert out["html"] == render("**fett** <script>x</script>") and "<script" not in out["html"]


def test_the_notice_is_no_missing_page_of_the_website(admin):
    """/terms/privacy is the app's own page: with the website on it answered 404 to the first request."""
    from app.homepage import seo

    ok(admin.patch(f"{API}/club/modules", json={"homepage": True}))
    assert seo.respond(None, "terms/privacy", lambda: "page").status_code == 200
    assert seo.respond(None, "nowhere", lambda: "page").status_code == 404


def test_final_a4_brackets_in_the_boards_own_notes_do_not_block_publishing(admin):
    ok(admin.patch(f"{API}/privacy/answers", json={**FULL, "extra": "- [ ] Aushang prüfen, siehe Satzung [1]"}))
    assert _draft(admin)["placeholders"] == []
    item = ok(admin.post(f"{API}/privacy/versions", json={}))["item"]
    ok(admin.post(f"{API}/privacy/versions/{item['id']}/publish", json={}))


def test_final_a3_a6_members_donations_and_the_coachs_device():
    de, en = " ".join(_text(on=("donations",)).split()), " ".join(_text("en", on=("donations",)).split())
    assert "Spenden von Mitgliedern bleiben ihnen zugeordnet, bis das Mitglied gelöscht wird" in de
    assert "members' donations stay with the member until the member is deleted" in en
    only_training = _text(on=("training",))
    assert "Auf dem Gerät von Übungsleitern" in only_training and "gesendete Anwesenheiten" not in only_training
    assert "gesendete Anwesenheiten" in _text(on=("training", "attendance"))
