import json
from pathlib import Path

import pytest

from app import setup
from app.setup import SetupFile, parse
from app.setup_prompt import EXAMPLES, PROMPTS

DOCS = Path(__file__).resolve().parents[2] / "docs"

FILE = {
    "format": "vereinsheim-setup",
    "version": 1,
    "source": {"website": "https://www.sv-gruenwald.de"},
    "club": {"name": "SV Grünwald", "short_name": "SVG", "primary": "#1F5FA8",
             "logo_url": "https://www.sv-gruenwald.de/logo.png"},
    "modules": {"messages": False},
    "contacts": {"contact": "Erika Muster", "deputy": "Nobody Known"},
    "departments": [
        {"name": "Turnen", "description": "Turnen für alle", "contact": "Muster, Erika",
         "groups": [{"name": "Kinderturnen", "description": "Mo 16 Uhr"}]},
        {"name": "Fußball"},
    ],
    "groups": [{"name": "Lauftreff"}],
    "fees": {
        "settings": {"period_months": 6, "notice_weeks": 6, "creditor_name": "SV Grünwald",
                     "creditor_iban": "DE75 5121 0800 1245 1261 99", "creditor_id": "DE13ZZZ00000012345",
                     "admission_from": "2027-01-01"},
        "categories": [{"name": "Kinder", "age_from": 0, "age_to": 17}],
        "rates": [
            {"kind": "person", "amount": "60,00", "valid_from": "2027-01-01"},
            {"kind": "person", "category": "Kinder", "amount": 5, "per": "month", "valid_from": "2027-01-01"},
            {"kind": "person", "department": "Turnen", "amount": "24", "per": "year", "valid_from": "2027-01-01"},
            {"kind": "admission", "amount": "20", "per": "once", "valid_from": "2027-01-01"},
        ],
    },
    "consents": [{"topic": "privacy", "required": True,
                  "content": {"de": {"title": "Datenschutz", "body": "Wir verarbeiten …"}}}],
    "notes": ["Fee rules of 2024."],
    "open_questions": ["Creditor ID still valid?"],
    "guesses": [{"path": "club.primary", "note": "from the logo"}],
}


def text(data) -> str:
    return json.dumps(data, ensure_ascii=False)


def member(admin, first, last, **kw):
    r = admin.post("/api/v1/members", json={"first_name": first, "last_name": last, "joined_on": "2020-01-01", **kw})
    assert r.status_code == 200, r.text
    return r.json()


def by_section(result, section):
    return [s for s in result["steps"] if s["section"] == section]


def test_preview_writes_nothing(admin):
    member(admin, "Erika", "Muster")
    r = admin.post("/api/v1/setup/preview", json={"text": text(FILE)})
    assert r.status_code == 200, r.text
    result = r.json()
    assert not result["applied"] and result["problems"] == []
    assert {s["action"] for s in result["steps"]} <= {"create", "update", "draft"}
    assert result["counts"]["create"] == 2 + 2 + 1 + 4  # departments, groups, category, rates
    assert result["logo_url"].endswith("logo.png") and result["open_questions"] == ["Creditor ID still valid?"]
    assert result["open_contacts"] == [{"where": "Club", "role": "deputy", "name": "Nobody Known",
                                        "reason": "not_found"}]
    rates = by_section(result, "rate")
    assert [x["after"]["amount"] for x in rates] == ["60.00", "30.00", "12.00", "20.00"]  # per month / year
    # the club's own IBAN in full, so the board can check it
    assert by_section(result, "fee_settings")[0]["after"]["creditor_iban"] == "DE75512108001245126199"
    # the guess is shown on its step
    assert by_section(result, "club")[0]["guesses"] == ["club.primary: from the logo"]
    # nothing written
    assert admin.get("/api/v1/departments").json()["items"] == []
    assert admin.get("/api/v1/public/club/look").json()["name"] == "Vereinsheim"
    assert admin.get("/api/v1/fees/rates").json()["items"] == []
    assert admin.get("/api/v1/setup").json()["drafts"] == []


def test_apply_and_again(admin):
    erika = member(admin, "Erika", "Muster")
    applied = admin.post("/api/v1/setup/apply", json={"text": text(FILE)}).json()
    assert applied["applied"] and "error" not in applied["counts"]
    look = admin.get("/api/v1/public/club/look").json()
    assert (look["name"], look["short_name"], look["primary"]) == ("SV Grünwald", "SVG", "#1f5fa8")
    assert admin.get("/api/v1/public/club/modules").json()["messages"] is False
    structure = admin.get("/api/v1/departments").json()
    turnen = next(d for d in structure["items"] if d["name"] == "Turnen")
    assert turnen["contacts"]["own_contact_member_id"] == erika["id"]
    assert [g["name"] for g in turnen["groups"]] == ["Kinderturnen"]
    assert [g["name"] for g in structure["groups_without_department"]] == ["Lauftreff"]
    assert admin.get("/api/v1/club/contacts").json()["own_contact_member_id"] == erika["id"]
    fees = admin.get("/api/v1/fees/settings").json()
    assert fees["ready"] and fees["creditor_iban"] == "DE75512108001245126199"
    assert fees["admission_from"] == "2027-01-01"
    assert sorted(r["amount_cents"] for r in admin.get("/api/v1/fees/rates").json()["items"]) == [
        1200, 2000, 3000, 6000]
    # consent texts are drafts, not published
    assert admin.get("/api/v1/consents/texts").json()["items"] == []
    state = admin.get("/api/v1/setup").json()
    assert [d["topic"] for d in state["drafts"]] == ["privacy"]
    assert state["notes"] == ["Fee rules of 2024."] and state["open_contacts"][0]["name"] == "Nobody Known"

    # the same file again changes nothing
    again = admin.post("/api/v1/setup/apply", json={"text": text(FILE)}).json()
    assert set(again["counts"]) == {"unchanged"}, again["steps"]
    assert len(admin.get("/api/v1/departments").json()["items"]) == 2
    assert len(admin.get("/api/v1/fees/rates").json()["items"]) == 4

    # every applied change is in the audit log, by field names
    from sqlalchemy import select

    from app import db
    from app.models import AuditLog
    with db.session() as s:
        commands = [a.command for a in s.scalars(select(AuditLog))]
    assert "setup_apply" in commands and "department_create" in commands and "fee_rate_create" in commands


def test_updates_existing_by_name(admin):
    made = admin.post("/api/v1/departments", json={"name": "turnen", "description": "alt"}).json()
    data = {"version": 1, "departments": [{"name": "Turnen", "description": "neu"}],
            "fees": {"rates": [{"amount": "60", "valid_from": "2027-01-01"}]}}
    first = admin.post("/api/v1/setup/apply", json={"text": text(data)}).json()
    step = by_section(first, "department")[0]
    assert step["action"] == "update" and step["before"] == {"description": "alt"}
    deps = admin.get("/api/v1/departments").json()["items"]
    assert [(d["id"], d["description"]) for d in deps] == [(made["id"], "neu")]
    data["fees"]["rates"][0]["amount"] = "66"
    second = admin.post("/api/v1/setup/apply", json={"text": text(data)}).json()
    rate = by_section(second, "rate")[0]
    assert rate["action"] == "update" and rate["before"] == {"amount": "60.00"} and rate["after"]["amount"] == "66.00"


def test_partial_file_and_fenced(admin):
    fenced = "Here is your file:\n```json\n" + text({"version": 1, "club": {"name": "SV Nur Name"}}) + "\n```\nBye"
    result = admin.post("/api/v1/setup/apply", json={"text": fenced}).json()
    assert [s["section"] for s in result["steps"]] == ["club"]
    assert admin.get("/api/v1/public/club/look").json()["name"] == "SV Nur Name"
    empty = admin.post("/api/v1/setup/apply", json={"text": "{}"}).json()
    assert empty["steps"] == [] and empty["problems"][0]["path"] == "version"


def test_invalid_values_reported_not_applied(admin):
    data = {
        "version": 1,
        "club": {"name": "SV Gut", "primary": "rot", "slogan": "Sport!"},
        "modules": {"bowling": True, "fees": "yes"},
        "departments": [{"description": "no name"}, {"name": "Turnen"}],
        "fees": {"settings": {"creditor_iban": "DE00 1234", "period_months": 5, "notice_weeks": 4},
                 "rates": [{"department": "Schach", "amount": "10", "valid_from": "2027-01-01"},
                           {"amount": "-3", "valid_from": "2027-01-01"},
                           {"kind": "family", "category": "Kinder", "amount": "1", "valid_from": "2027-01-01"}]},
        "consents": [{"topic": "privacy", "content": {"fr": {"title": "x", "body": "y"}}}],
        "extra": 1,
    }
    result = admin.post("/api/v1/setup/apply", json={"text": text(data)}, headers={"Accept-Language": "de"}).json()
    paths = {p["path"] for p in result["problems"]}
    assert {"club.primary", "club.slogan", "modules.bowling", "modules.fees", "departments[0].name",
            "fees.settings.period_months", "fees.rates[1].amount", "extra"} <= paths
    # the valid rest is applied
    look = admin.get("/api/v1/public/club/look").json()
    assert look["name"] == "SV Gut" and look["primary"] == "#1f6fd1"
    assert [d["name"] for d in admin.get("/api/v1/departments").json()["items"]] == ["Turnen"]
    steps = {(s["section"], s["path"]): s for s in result["steps"]}
    # the bad IBAN fails in the command: only it is left out, reported in German
    settings = steps[("fee_settings", "fees.settings")]
    assert settings["action"] == "update" and "falsche Länge" in settings["text"]
    assert settings["after"] == {"notice_weeks": "4"}
    stored = admin.get("/api/v1/fees/settings").json()
    assert stored["notice_weeks"] == 4 and stored["creditor_iban"] == "" and stored["period_months"] == 6
    assert steps[("rate", "fees.rates[0]")]["action"] == "skip" and "Schach" in steps[("rate", "fees.rates[0]")]["text"]
    assert steps[("rate", "fees.rates[2]")]["action"] == "skip"  # unknown category Kinder
    assert steps[("consent", "consents[0]")]["action"] == "error"
    assert admin.get("/api/v1/setup").json()["drafts"] == []


def test_wrong_files_refused(admin):
    assert admin.post("/api/v1/setup/preview", json={"text": "no json"}).json()["code"] == "setup_not_json"
    assert admin.post("/api/v1/setup/preview", json={"text": '{"version": 2}'}).json()["code"] == "setup_version"
    r = admin.post("/api/v1/setup/preview", json={"text": '{"format": "other"}'})
    assert r.status_code == 400 and r.json()["code"] == "setup_wrong_format"


def test_fee_parts_skipped_when_module_off(admin):
    data = {"version": 1, "modules": {"fees": False}, "fees": {"categories": [{"name": "Kinder"}]}}
    result = admin.post("/api/v1/setup/apply", json={"text": text(data)}).json()
    assert by_section(result, "category")[0]["action"] == "skip"
    # switching it on in the same file applies the fee parts
    data["modules"]["fees"] = True
    result = admin.post("/api/v1/setup/apply", json={"text": text(data)}).json()
    assert by_section(result, "category")[0]["action"] == "create"


def test_drafts_publish_and_delete(admin):
    admin.post("/api/v1/setup/apply", json={"text": text(FILE)})
    data = {"version": 1, "consents": [{"topic": "rules", "content": {"de": {"title": "Regeln", "body": "…"}}}]}
    admin.post("/api/v1/setup/apply", json={"text": text(data)})
    state = admin.get("/api/v1/setup").json()
    assert sorted(d["topic"] for d in state["drafts"]) == ["privacy", "rules"]
    edited = {"de": {"title": "Datenschutzhinweise", "body": "Geprüft vom Vorstand."}}
    state = admin.post("/api/v1/setup/drafts/privacy/publish", json={"content": edited}).json()
    assert [d["topic"] for d in state["drafts"]] == ["rules"]
    live = admin.get("/api/v1/consents/texts").json()["items"]
    assert live[0]["topic"] == "privacy" and live[0]["required"] and live[0]["content"]["de"]["title"] == (
        "Datenschutzhinweise")
    assert admin.delete("/api/v1/setup/drafts/rules").json()["drafts"] == []
    assert admin.delete("/api/v1/setup/drafts/rules").status_code == 404
    # a draft equal to the published text is "unchanged"
    same = {"version": 1, "consents": [{"topic": "privacy", "required": True, "content": edited}]}
    result = admin.post("/api/v1/setup/preview", json={"text": text(same)}).json()
    assert result["steps"][0]["action"] == "unchanged"
    cleared = admin.delete("/api/v1/setup/notes").json()
    assert cleared["notes"] == [] and cleared["open_contacts"] == []


def test_contacts_ambiguous(admin):
    member(admin, "Max", "Muster")
    member(admin, "Max", "Muster", birth_date="1990-01-01")
    data = {"version": 1, "departments": [{"name": "Turnen", "contact": "Max Muster"}]}
    result = admin.post("/api/v1/setup/preview", json={"text": text(data)}).json()
    assert result["open_contacts"][0]["reason"] == "ambiguous"


def test_schema_and_prompt(admin):
    r = admin.get("/api/v1/setup/schema")
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    schema = r.json()
    assert schema["title"] == "Vereinsheim setup file" and "departments" in schema["properties"]
    de = admin.get("/api/v1/setup/prompt", headers={"Accept-Language": "de"}).json()
    assert de["lang"] == "de" and "Einrichtungsdatei" in de["text"]
    assert admin.get("/api/v1/setup/prompt", params={"lang": "en"}).json()["text"] == PROMPTS["en"]


@pytest.mark.parametrize("lang", ["en", "de"])
def test_example_in_prompt_is_a_valid_file(lang):
    SetupFile.model_validate_json(EXAMPLES[lang])
    parsed, problems = parse(EXAMPLES[lang], lang)
    assert len(parsed.rates) == 5
    # copied as it is, its bank data are refused and its names flagged
    paths = {p.path for p in problems}
    assert {"fees.settings.creditor_iban", "fees.settings.creditor_id", "club.name"} <= paths
    assert parsed.fee_settings is not None and parsed.fee_settings.creditor_iban is None


@pytest.mark.parametrize("lang", ["en", "de"])
def test_prompt_lists_every_field(lang):
    models = [setup.SourcePart, setup.ClubPart, setup.ContactsPart, setup.DepartmentPart, setup.GroupPart,
              setup.FeeSettingsPart, setup.CategoryPart, setup.RatePart, setup.ConsentPart, setup.GuessPart,
              setup.LetterheadPart, setup.TermsPart,
              setup.SetupFile]
    names = {name for model in models for name in model.model_fields}
    missing = {n for n in names if n not in PROMPTS[lang]}
    assert not missing
    for value in ("quarter", "half_year", "once", "admission", "1, 3, 6"):
        assert value in PROMPTS[lang]


def test_guide_holds_the_prompt():
    assert PROMPTS["en"] in (DOCS / "guide.md").read_text()
    assert PROMPTS["de"] in (DOCS / "de" / "guide.md").read_text()


def test_setup_needs_admin(client):
    assert client.post("/api/v1/setup/preview", json={"text": "{}"}).status_code == 401


def test_invalid_rate_field_drops_the_rate(admin):
    admin.post("/api/v1/departments", json={"name": "Turnen"})
    rates = [
        {"amount": "30", "per": "quarter", "valid_from": "2027-01-01"},  # allowed: converted to the period
        {"kind": "child", "amount": "5", "valid_from": "2027-01-01"},
        {"category": ["Kinder"], "amount": "5", "valid_from": "2027-01-01"},
        {"department": "", "amount": "7", "valid_from": "2027-01-01"},
        {"amount": "8", "per": "once", "valid_from": "2027-01-01"},
        {"kind": "admission", "amount": "9", "per": "month", "valid_from": "2027-01-01"},
        {"kind": "admission", "amount": "10", "valid_from": "2027-01-01"},
    ]
    result = admin.post("/api/v1/setup/apply", json={"text": text({"version": 1, "fees": {"rates": rates}})},
                        headers={"Accept-Language": "de"}).json()
    assert [(s["path"], s["after"]["amount"]) for s in by_section(result, "rate")] == [
        ("fees.rates[0]", "60.00"), ("fees.rates[6]", "10.00")]
    left_out = {p["path"] for p in result["problems"] if "ganze Eintrag" in p["text"]}
    assert left_out == {f"fees.rates[{i}]" for i in range(1, 6)}
    texts = " ".join(p["text"] for p in result["problems"])
    assert "„once“ nur für Aufnahmegebühren" in texts and "erlaubt:" in texts
    assert sorted(r["amount_cents"] for r in admin.get("/api/v1/fees/rates").json()["items"]) == [1000, 6000]


def test_rate_without_start_day(admin):
    result = admin.post("/api/v1/setup/preview", json={"text": text(
        {"version": 1, "fees": {"rates": [{"amount": "60"}]}})}).json()
    step = by_section(result, "rate")[0]
    assert step["action"] == "create" and step["after"]["valid_from"].endswith("-01") and step["text"]


def test_null_never_clears(admin):
    admin.patch("/api/v1/fees/settings", json={"admission_from": "2027-01-01", "creditor_name": "SV"})
    data = {"version": 1, "fees": {"settings": {"admission_from": None, "creditor_name": None, "notice_weeks": 4}}}
    result = admin.post("/api/v1/setup/apply", json={"text": text(data)}).json()
    assert by_section(result, "fee_settings")[0]["after"] == {"notice_weeks": "4"}
    stored = admin.get("/api/v1/fees/settings").json()
    assert stored["admission_from"] == "2027-01-01" and stored["creditor_name"] == "SV"


def test_web_addresses_only(admin):
    data = {"version": 1, "source": {"website": "javascript:alert(1)"},
            "club": {"name": "SV", "logo_url": "www.sv.de/logo.png"}}
    result = admin.post("/api/v1/setup/apply", json={"text": text(data)}).json()
    assert {"source.website", "club.logo_url"} <= {p["path"] for p in result["problems"]}
    assert result["logo_url"] == "" and result["website"] == ""
    assert admin.get("/api/v1/public/club/look").json()["name"] == "SV"


def test_examples_of_the_prompt(admin):
    data = {"version": 1, "club": {"name": "TSV Beispielstadt"},
            "fees": {"settings": {"creditor_iban": "DE02120300000000202051", "creditor_id": "DE98ZZZ09999999999"}},
            "contacts": {"contact": "Erika Mustermann"}}
    result = admin.post("/api/v1/setup/preview", json={"text": text(data)}).json()
    problems = {p["path"]: p["text"] for p in result["problems"]}
    assert "example" in problems["fees.settings.creditor_iban"] and "fees.settings.creditor_id" in problems
    assert "club.name" in problems and "contacts.contact" in problems
    assert by_section(result, "fee_settings") == []  # nothing left to change


def test_memory_keeps_what_a_later_file_does_not_have(admin):
    first = {"version": 1, "club": {"logo_url": "https://sv.de/logo.svg"}, "notes": ["Note A"],
             "open_questions": ["Question A"], "consents": [
                 {"topic": "rules", "content": {"de": {"title": "Regeln", "body": "Alt"}}}]}
    admin.post("/api/v1/setup/apply", json={"text": text(first)})
    second = {"version": 1, "notes": ["Note B"], "consents": [
        {"topic": "rules", "content": {"de": {"title": "Regeln", "body": "Neu"}}}]}
    result = admin.post("/api/v1/setup/preview", json={"text": text(second)}).json()
    assert "Ersetzt" in by_section(
        admin.post("/api/v1/setup/preview", json={"text": text(second)}, headers={"Accept-Language": "de"}).json(),
        "consent")[0]["text"]
    assert result["counts"] == {"draft": 1}
    admin.post("/api/v1/setup/apply", json={"text": text(second)})
    state = admin.get("/api/v1/setup").json()
    assert state["logo_url"] == "https://sv.de/logo.svg" and state["open_questions"] == ["Question A"]
    assert state["notes"] == ["Note B"] and state["drafts"][0]["content"]["de"]["body"] == "Neu"


def test_draft_over_a_live_text_is_said(admin):
    admin.post("/api/v1/consents/texts", json={"topic": "photos", "content": {"en": {"title": "Photos", "body": "a"}}})
    data = {"version": 1, "consents": [{"content": {"en": {"title": "Photos", "body": "b"}}}]}
    step = by_section(admin.post("/api/v1/setup/preview", json={"text": text(data)}).json(), "consent")[0]
    assert step["name"] == "photos" and "Version 1 is live" in step["text"]


def test_only_notes_can_be_applied(admin):
    result = admin.post("/api/v1/setup/apply", json={"text": text({"version": 1, "open_questions": "Fees?"})}).json()
    assert result["steps"] == [] and result["open_questions"] == ["Fees?"]
    assert admin.get("/api/v1/setup").json()["open_questions"] == ["Fees?"]


def test_contact_shows_which_member(admin):
    erika = member(admin, "Erika", "Muster", birth_date="1980-05-01")
    data = {"version": 1, "departments": [{"name": "Turnen", "contact": "Erika Muster"}]}
    step = by_section(admin.post("/api/v1/setup/preview", json={"text": text(data)}).json(), "department")[0]
    assert step["after"]["contact"] == f"Erika Muster (no. {erika['member_no']}, born 1980)"


def test_fenced_block_with_braces_around(admin):
    fenced = ("Use {this} file:\n```json\n" + text({"version": 1, "club": {"name": "SV Klammer"}}) +
              "\n```\nQuestions: {none}")
    result = admin.post("/api/v1/setup/preview", json={"text": fenced}).json()
    assert result["steps"][0]["after"]["name"] == "SV Klammer"


def test_deep_or_odd_json_is_no_500(admin):
    deep = '{"a": ' + "[" * 100_000 + "]" * 100_000 + "}"
    r = admin.post("/api/v1/setup/preview", json={"text": deep})
    assert r.status_code == 400 and r.json()["code"] == "setup_not_json"


def test_moderately_deep_json_is_refused_before_the_walk(admin):
    # 2000 levels parse without a RecursionError on every Python, so only the depth check stops them
    # (Python 3.14 in CI parsed even 100 000 levels and the recursive walk then failed with a 500).
    deep = '{"a": ' + "[" * 2000 + "]" * 2000 + "}"
    r = admin.post("/api/v1/setup/preview", json={"text": deep})
    assert r.status_code == 400 and r.json()["code"] == "setup_not_json"


def test_too_many_departments_said(admin):
    data = {"version": 1, "departments": [{"name": f"D{i}"} for i in range(101)]}
    result = admin.post("/api/v1/setup/preview", json={"text": text(data)}).json()
    assert any(p["path"] == "departments" for p in result["problems"])
    assert len(by_section(result, "department")) == 100


def test_years_bounded(admin):
    data = {"version": 1, "fees": {"rates": [{"amount": "1", "valid_from": "0027-01-01"}]}}
    result = admin.post("/api/v1/setup/preview", json={"text": text(data)}).json()
    assert by_section(result, "rate") == [] and any("1900" in p["text"] for p in result["problems"])


def test_family_cap_from_the_setup_file(admin):
    """Review 5 of the family cap: the setup file may switch on family_cap (only if the material says so); applying
    the same file again changes nothing, and a file without it leaves it."""
    data = {"format": "vereinsheim-setup", "version": 1, "fees": {"settings": {"family_cap": True}}}
    assert admin.get("/api/v1/fees/settings").json()["family_cap"] is False
    applied = admin.post("/api/v1/setup/apply", json={"text": text(data)}).json()
    assert applied["applied"], applied
    assert admin.get("/api/v1/fees/settings").json()["family_cap"] is True
    again = admin.post("/api/v1/setup/preview", json={"text": text(data)}).json()
    assert [s["action"] for s in by_section(again, "fee_settings")] == ["unchanged"]
    other = {"format": "vereinsheim-setup", "version": 1, "fees": {"settings": {"notice_weeks": 4}}}
    admin.post("/api/v1/setup/apply", json={"text": text(other)})
    assert admin.get("/api/v1/fees/settings").json()["family_cap"] is True
    assert "family_cap" in PROMPTS["en"] and "family_cap" in PROMPTS["de"]
