from sqlalchemy import select

from app import db
from app.models import Application, PersonalLink
from tests.conftest import make_client

from .conftest import delete_member

IBAN = "DE89370400440532013000"
SIG = {"strokes": [[[0.1, 0.5], [0.3, 0.4], [0.5, 0.6], [0.7, 0.4], [0.9, 0.5]]], "ratio": 3}


def texts(admin):
    privacy = admin.post("/api/v1/consents/texts", json={
        "topic": "privacy", "required": True,
        "content": {"en": {"title": "Privacy", "body": "We keep …"}, "de": {"title": "Datenschutz", "body": "Wir …"}}})
    photos = admin.post("/api/v1/consents/texts", json={
        "topic": "photos", "content": {"de": {"title": "Fotos", "body": "Fotos auf der Homepage"}}})
    return privacy.json(), photos.json()


def person(**kw):
    return {"first_name": "Mia", "last_name": "Neu", "birth_date": "2014-05-01", "street": "Weg 1",
            "postcode": "50667", "city": "Köln", "email": "mia@example.org",
            "contacts": [{"kind": "guardian", "name": "Eva Neu", "phone": "0221 1"}], **kw}


def token_of(made):
    assert made["path"].startswith("/join#")
    return made["path"].split("#", 1)[1]


def test_whole_sign_up(admin):
    privacy, photos = texts(admin)
    admin.patch("/api/v1/fees/settings", json={"creditor_name": "TSV", "creditor_iban": "DE02120300000000202051",
                                               "creditor_id": "DE98ZZZ09999999999"})
    made = admin.post("/api/v1/portal/links", json={"label": "Mia (Probetraining)"}).json()
    token = token_of(made)
    stranger = make_client()  # the public page needs no sign-in
    page = stranger.post("/api/v1/public/join/page", json={"token": token}, headers={"Accept-Language": "de"}).json()
    assert [t["title"] for t in page["texts"]] == ["Datenschutz", "Fotos"]
    assert "TSV" in page["mandate"]["mandate_text"] and "DE98ZZZ09999999999" in page["mandate"]["mandate_text"]
    body = {"token": token, "person": person(), "account_holder": "Eva Neu", "iban": IBAN, "signature": SIG,
            "signed_by": "Eva Neu",
            "answers": {str(privacy["id"]): True, str(photos["id"]): False}}
    assert stranger.post("/api/v1/public/join/submit", json=body).json()["code"] == "mandate_required"
    body["mandate_agreed"] = True
    assert stranger.post("/api/v1/public/join/submit", json=body).json() == {"ok": True}
    # the link is used up
    assert stranger.post("/api/v1/public/join/page", json={"token": token}).json()["code"] == "link_invalid"
    # the data is encrypted at rest
    with db.session() as s:
        assert IBAN not in s.scalars(select(Application)).one().data_enc
    apps = admin.get("/api/v1/portal/applications").json()["items"]
    assert apps[0]["display_name"] == "Mia Neu" and apps[0]["link_label"] == "Mia (Probetraining)"
    detail = admin.get(f"/api/v1/portal/applications/{apps[0]['id']}").json()
    assert detail["iban_masked"] == "DE89 •••• 3000"
    accepted = admin.post(f"/api/v1/portal/applications/{apps[0]['id']}/accept", json={"joined_on": "2026-01-01"})
    member = admin.get(f"/api/v1/members/{accepted.json()['member_id']}").json()
    assert member["has_iban"] and member["mandate_signed_on"] and member["contacts"][0]["name"] == "Eva Neu"
    answers = {a["topic"]: a["agreed"] for a in admin.get(f"/api/v1/members/{member['id']}/consents").json()["items"]}
    assert answers == {"privacy": True, "photos": False}
    again = admin.post(f"/api/v1/portal/applications/{apps[0]['id']}/accept", json={})
    assert again.json()["code"] == "application_done"


def test_required_text_and_bad_tokens(admin):
    texts(admin)
    token = token_of(admin.post("/api/v1/portal/links", json={}).json())
    c = make_client()
    r = c.post("/api/v1/public/join/submit", json={"token": token, "person": person(), "answers": {},
                                                   "signature": SIG, "signed_by": "Eva Neu"})
    assert r.json()["code"] == "consent_required"
    assert c.post("/api/v1/public/join/page", json={"token": "x" * 43}).json()["code"] == "link_invalid"


def test_revoke_and_module_off(admin):
    made = admin.post("/api/v1/portal/links", json={}).json()
    admin.post(f"/api/v1/portal/links/{made['id']}/revoke")
    c = make_client()
    assert c.post("/api/v1/public/join/page", json={"token": token_of(made)}).status_code == 404
    other = admin.post("/api/v1/portal/links", json={}).json()
    admin.patch("/api/v1/club/modules", json={"portal": False})
    assert c.post("/api/v1/public/join/page", json={"token": token_of(other)}).json()["code"] == "link_invalid"
    assert admin.get("/api/v1/portal/links").json()["code"] == "module_off"


def test_public_site_reaches_only_public_routes(admin):
    token = token_of(admin.post("/api/v1/portal/links", json={}).json())
    public = {"X-Vereinsheim-Site": "public"}
    c = make_client()
    assert c.post("/api/v1/public/join/page", json={"token": token}, headers=public).status_code == 200
    assert c.get("/api/v1/portal/applications", headers=public).status_code == 404
    with db.session() as s:
        assert s.scalars(select(PersonalLink)).one().token_hash != token


def test_consent_overview_and_links(admin):
    privacy, photos = texts(admin)
    a = admin.post("/api/v1/members", json={"first_name": "A", "last_name": "A", "joined_on": "2020-01-01"}).json()
    b = admin.post("/api/v1/members", json={"first_name": "B", "last_name": "B", "joined_on": "2020-01-01"}).json()
    overview = admin.get("/api/v1/consents/overview").json()
    assert overview["members"] == 2 and overview["complete"] == 0
    made = admin.post("/api/v1/consents/links", json={"member_ids": [a["id"]]}).json()["items"][0]
    token = made["path"].split("#", 1)[1]
    c = make_client()
    page = c.post("/api/v1/public/consent/page", json={"token": token}).json()
    assert page["first_name"] == "A" and len(page["texts"]) == 2
    r = c.post("/api/v1/public/consent/answer", json={"token": token, "answers": {str(privacy["id"]): True,
                                                                                    str(photos["id"]): True}})
    assert r.json() == {"ok": True}
    admin.post(f"/api/v1/members/{b['id']}/consents", json={"answers": {str(privacy["id"]): True},
                                                             "via": "paper", "recorded_by": "Vorstand"})
    overview = admin.get("/api/v1/consents/overview").json()
    assert overview["complete"] == 1 and overview["missing"][0]["topics"] == ["photos"]
    # a new version makes everyone missing for that topic again
    admin.post("/api/v1/consents/texts", json={"topic": "photos",
                                               "content": {"de": {"title": "Fotos", "body": "Neu"}}})
    overview = admin.get("/api/v1/consents/overview").json()
    assert overview["complete"] == 0
    assert admin.delete("/api/v1/consents/texts/photos").json()["code"] == "topic_answered"


# --- review of step 4 ------------------------------------------------------------------------------------------------

def sign_up(admin, **body):
    privacy, photos = texts(admin)
    token = token_of(admin.post("/api/v1/portal/links", json={"label": "x"}).json())
    stranger = make_client()
    full = {"token": token, "person": person(), "answers": {str(privacy["id"]): True}, "signature": SIG,
            "signed_by": "Eva Neu", **body}
    r = stranger.post("/api/v1/public/join/submit", json=full)
    return stranger, full, r, privacy, photos


def test_deleting_the_member_deletes_the_sign_up(admin):
    sign_up(admin)
    a = admin.get("/api/v1/portal/applications").json()["items"][0]
    member_id = admin.post(f"/api/v1/portal/applications/{a['id']}/accept", json={}).json()["member_id"]
    detail = admin.get(f"/api/v1/portal/applications/{a['id']}").json()
    assert detail["person"] is None and detail["accepted_at"]  # only the proof is kept
    delete_member(admin, member_id)
    assert admin.get("/api/v1/portal/applications").json()["items"] == []


def test_consents_are_dated_on_the_sign_up_day(admin):
    sign_up(admin)
    with db.session(write=True) as s:
        s.scalars(select(Application)).one().created_at = "2026-12-01T10:00:00+00:00"
    a = admin.get("/api/v1/portal/applications").json()["items"][0]
    member_id = admin.post(f"/api/v1/portal/applications/{a['id']}/accept", json={}).json()["member_id"]
    rows = admin.get(f"/api/v1/members/{member_id}/consents/history").json()["items"]
    assert [r["at"][:10] for r in rows] == ["2026-12-01"] and rows[0]["recorded_by"] == "Eva Neu"


def test_strangers_cannot_set_other_contact_fields(admin):
    _, _, r, *_ = sign_up(admin, person=person(contacts=[
        {"kind": "other", "name": "X", "whatsapp_on": "2020-01-01", "notes": "N"}]))
    assert r.status_code == 422
    _, _, r, *_ = sign_up(admin, person=person(contacts=[{"kind": "guardian", "name": "A"}] * 3))
    assert r.status_code == 422
    _, _, r, *_ = sign_up(admin, wants_to_join_on="1950-01-01")
    assert r.status_code == 422


def test_child_needs_a_guardian(admin):
    _, _, r, *_ = sign_up(admin, person=person(contacts=[]))
    assert r.json()["code"] == "guardian_required"
    _, _, r, *_ = sign_up(admin, person=person(birth_date="1990-01-01", contacts=[]))
    assert r.status_code == 200


def test_board_sees_the_versions_answered(admin):
    sign_up(admin)
    admin.post("/api/v1/consents/texts", json={"topic": "privacy", "required": True,
                                               "content": {"en": {"title": "Privacy 2", "body": "…"}}})
    a = admin.get("/api/v1/portal/applications").json()["items"][0]
    answers = admin.get(f"/api/v1/portal/applications/{a['id']}").json()["answers"]
    assert answers == [{"id": answers[0]["id"], "topic": "privacy", "title": "Privacy", "version": 1,
                        "current": False, "agreed": True}]


def test_repeated_send_is_received(admin):
    stranger, full, r, *_ = sign_up(admin)
    assert r.json() == {"ok": True}
    assert stranger.post("/api/v1/public/join/submit", json=full).json() == {"ok": True}
    changed = {**full, "message": "other"}
    assert stranger.post("/api/v1/public/join/submit", json=changed).json()["code"] == "link_invalid"
    assert len(admin.get("/api/v1/portal/applications").json()["items"]) == 1


def test_required_text_message_in_the_readers_language(admin):
    privacy, _ = texts(admin)
    token = token_of(admin.post("/api/v1/portal/links", json={}).json())
    r = make_client().post("/api/v1/public/join/submit", json={"token": token, "person": person(), "answers": {},
                                                               "signature": SIG, "signed_by": "Eva Neu"},
                           headers={"Accept-Language": "de"})
    assert r.json()["code"] == "consent_required" and "„Datenschutz“" in r.json()["detail"]


def test_valid_link_passes_a_full_guess_limit(admin):
    from app import links

    token = token_of(admin.post("/api/v1/portal/links", json={}).json())
    stranger = make_client()
    for _ in range(links.GUESS_LIMIT):
        stranger.post("/api/v1/public/join/page", json={"token": "x" * 43})
    assert stranger.post("/api/v1/public/join/page", json={"token": "y" * 43}).status_code == 429
    assert stranger.post("/api/v1/public/join/page", json={"token": token}).status_code == 200


def test_old_sign_ups_are_deleted(admin):
    sign_up(admin)
    with db.session(write=True) as s:
        s.scalars(select(Application)).one().created_at = "2020-01-01T00:00:00+00:00"
        for link in s.scalars(select(PersonalLink)):
            link.used_at = "2020-01-01T00:00:00+00:00"
    listed = admin.get("/api/v1/portal/applications").json()
    assert listed["items"] == [] and listed["keep_days"] == 90
    assert admin.get("/api/v1/portal/links").json()["items"] == []


def test_confirmation_links_and_page(admin, monkeypatch):
    privacy, photos = texts(admin)
    m = admin.post("/api/v1/members", json={"first_name": "Jo", "last_name": "A", "joined_on": "2020-01-01"}).json()
    old = admin.post("/api/v1/members", json={"first_name": "Al", "last_name": "B", "joined_on": "2020-01-01",
                                              "left_on": "2021-01-01"}).json()
    assert admin.post("/api/v1/consents/links", json={"member_ids": [old["id"]]}).json()["code"] == \
        "member_not_current"
    made = admin.post("/api/v1/consents/links", json={"member_ids": [m["id"], m["id"]]}).json()["items"]
    assert len(made) == 1 and made[0]["name"] == "Jo A"
    token = made[0]["path"].split("#", 1)[1]
    admin.post(f"/api/v1/members/{m['id']}/consents", json={"answers": {str(photos["id"]): True}})
    stranger = make_client()
    page = stranger.post("/api/v1/public/consent/page", json={"token": token}).json()
    assert page["first_name"] == "Jo" and all(t["agreed"] is None for t in page["texts"])  # not prefilled
    admin.patch("/api/v1/portal/settings", json={"prefill_answers": True})
    page = stranger.post("/api/v1/public/consent/page", json={"token": token}).json()
    assert {t["topic"]: t["agreed"] for t in page["texts"]}["photos"] is True
    assert stranger.post("/api/v1/public/consent/answer", json={"token": token, "answers": {}}).json()["code"] == \
        "nothing_answered"


def test_editorial_correction_keeps_answers_and_retired_topics_are_not_asked(admin):
    privacy, photos = texts(admin)
    m = admin.post("/api/v1/members", json={"first_name": "Jo", "last_name": "A", "joined_on": "2020-01-01"}).json()
    admin.post(f"/api/v1/members/{m['id']}/consents", json={"answers": {str(privacy["id"]): True,
                                                                         str(photos["id"]): True}})
    admin.post("/api/v1/consents/texts", json={"topic": "privacy", "required": True, "editorial": True,
                                               "content": {"en": {"title": "Privacy", "body": "We keep (fixed)"}}})
    assert admin.get("/api/v1/consents/overview").json()["complete"] == 1
    versions = admin.get("/api/v1/consents/texts/privacy/versions").json()["items"]
    assert [v["version"] for v in versions] == [2, 1] and versions[0]["editorial"]
    admin.post("/api/v1/consents/texts/photos/retire", json={})
    topics = [t["topic"] for t in admin.get("/api/v1/consents/overview").json()["texts"]]
    assert topics == ["privacy"]
    new = admin.post("/api/v1/consents/texts", json={"content": {"de": {"title": "Vereinsregeln", "body": "…"}}})
    assert new.json()["topic"] == "vereinsregeln"


def test_photo_templates_can_be_published(admin):
    items = admin.get("/api/v1/consents/templates").json()["items"]
    assert [x["topic"] for x in items] == ["photos", "photos_website", "photos_social", "photos_press",
                                           "contact_public", "photos_print", "coach_contact",
                                           "results_public", "congratulations_public"]
    assert all(set(x["content"]) == {"en", "de"} for x in items)
    tpl = items[1]
    r = admin.post("/api/v1/consents/texts", json={"topic": tpl["topic"], "content": tpl["content"]})
    assert r.status_code == 200 and r.json()["topic"] == "photos_website" and r.json()["version"] == 1


def test_consent_texts_are_formatted(admin):
    """Consent texts are Markdown; what was typed as plain text keeps its lines, and HTML is only text."""
    body = "**Photos**\nof matches\n\n- website\n- <b>paper</b>"
    made = admin.post("/api/v1/consents/texts", json={
        "topic": "photos_md", "required": False, "content": {"en": {"title": "Photos", "body": body}}})
    assert made.status_code == 200, made.text
    html = made.json()["html"]["en"]
    assert "<strong>Photos</strong><br" in html and "<li>website</li>" in html and "<b>" not in html
    page = make_client().post("/api/v1/public/join/page", json={"token": token_of(admin.post(
        "/api/v1/portal/links", json={"label": "x"}).json())}).json()
    assert [x["html"] for x in page["texts"] if x["title"] == "Photos"] == [html]
