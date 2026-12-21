"""Privacy notice generator: every module has its paragraph and only modules switched on appear, the questionnaire's
checks, answers put in as text (no Markdown, no HTML), versions with comparison and publishing on the terms page, the
AI prompt without member data, the German text in the club's address form, the supervisory authorities."""

from datetime import date
from typing import get_args

import pytest

from app import modules, terms
from app.homepage.markdown import render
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
        "competitions": ("**Wettkämpfe.**", "**Competitions.**")}


def ok(r, status=200):
    assert r.status_code == status, r.text
    return r.json()


def _facts(form="sie", **on: bool) -> facts.Facts:
    return facts.Facts(modules={k: on.get(k, False) for k in modules.MODULES}, club_name="TSV Beispiel",
                       address_form=form, retention_years=10, signup_keep_days=90, message_keep_days=90, email="smtp",
                       whatsapp="api", sepa=True, backups_nightly=True, backup_keep_daily=14, backup_keep_monthly=12,
                       backup_host="github.com", photos_consent=True, results_consent=True)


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
    for more in ({}, {"whatsapp": "links", "photos_consent": False, "results_consent": False, "sepa": False,
                      "email": "own", "backup_host": "", "backups_nightly": False}):
        formal, informal = _facts(**on).model_copy(update=more), _facts("du", **on).model_copy(update=more)
        sie, du = texts.generate(formal, a, "de", day), texts.generate(informal, a, "de", day)
        assert SIE.search(sie) and not DU.search(sie), DU.search(sie)
        assert DU.search(du) and not SIE.search(du), SIE.search(du)
        assert texts.generate(formal, a, "en", day) == texts.generate(informal, a, "en", day)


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
    assert r.status_code == 422
    # publish: the next version of the terms page's privacy document
    out = ok(admin.post(f"{API}/privacy/versions/{v1['item']['id']}/publish", json={}))
    assert out["published_version"] == 1 and [i["live"] for i in out["items"]] == [False, True]
    out = ok(admin.post(f"{API}/privacy/versions/{v2['item']['id']}/publish", json={}))
    assert out["published_version"] == 2 and [i["live"] for i in out["items"]] == [True, False]
    from app import db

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


def test_git_hosts_only():
    assert facts._host("git@github.com:club/backup.git") == "github.com"
    assert facts._host("https://user:token@gitlab.example.org/club/b.git") == "gitlab.example.org"
    assert facts._host("ssh://git@codeberg.org:22/club/b.git") == "codeberg.org"
    assert facts._host("nonsense") == ""
