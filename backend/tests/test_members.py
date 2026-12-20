from sqlalchemy import select

from app import db
from app.models import AuditLog, Member

IBAN = "DE89 3704 0044 0532 0130 00"


def member(admin, **fields):
    body = {"first_name": "Mia", "last_name": "Muster", "joined_on": "2024-01-01", **fields}
    r = admin.post("/api/v1/members", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def test_create_numbers_and_get(admin):
    a = member(admin)
    b = member(admin, first_name="Max")
    assert (a["member_no"], b["member_no"]) == ("1", "2")
    got = admin.get(f"/api/v1/members/{a['id']}").json()
    assert got["status"] == "active" and got["first_name"] == "Mia"


def test_iban_encrypted_masked_and_audited(admin):
    m = member(admin, iban=IBAN, account_holder="Maria Muster")
    assert m["iban_masked"] == "DE89 •••• 3000" and m["has_iban"]
    assert m["mandate_ref"] == f"M-{m['member_no']}"
    with db.session() as s:
        row = s.get(Member, m["id"])
        assert "3704" not in row.iban_enc
    bank = admin.get(f"/api/v1/members/{m['id']}/bank").json()
    assert bank["iban"] == IBAN
    with db.session() as s:
        assert s.scalar(select(AuditLog).where(AuditLog.command == "member_bank_get")) is not None
        logged = " ".join(r.detail for r in s.scalars(select(AuditLog)))
    assert "3704" not in logged


def test_iban_checks(admin):
    r = admin.post("/api/v1/members", json={"first_name": "A", "last_name": "B", "joined_on": "2024-01-01",
                                            "iban": "DE89370400440532013001", "account_holder": "A B"})
    assert r.json()["code"] == "bad_iban_checksum"
    r = admin.post("/api/v1/members", json={"first_name": "A", "last_name": "B", "joined_on": "2024-01-01",
                                            "iban": IBAN})
    assert r.json()["code"] == "account_holder_missing"
    r = admin.post("/api/v1/members", json={"first_name": "A", "last_name": "B", "joined_on": "2024-01-01",
                                            "iban": "US12345678901234", "account_holder": "A B"})
    assert r.json()["code"] == "bad_iban_country"


def test_remove_iban(admin):
    m = member(admin, iban=IBAN, account_holder="M")
    r = admin.patch(f"/api/v1/members/{m['id']}", json={"iban": ""})
    assert r.json()["has_iban"] is False and r.json()["iban_masked"] == ""


def test_dates_checked(admin):
    r = admin.post("/api/v1/members", json={"first_name": "A", "last_name": "B", "joined_on": "2024-01-01",
                                            "left_on": "2023-12-31"})
    assert r.json()["code"] == "left_before_joined"
    m = member(admin)
    r = admin.patch(f"/api/v1/members/{m['id']}", json={"birth_date": "2025-01-01"})
    assert r.json()["code"] == "born_after_joined"


def test_status_and_list_filters(admin):
    member(admin, first_name="Aktiv")
    member(admin, first_name="Gekündigt", notice_on="2024-05-01", left_on="2099-06-30")
    member(admin, first_name="Weg", left_on="2024-06-30")
    names = lambda **q: [r["first_name"] for r in admin.get("/api/v1/members", params=q).json()["items"]]  # noqa: E731
    assert sorted(names()) == ["Aktiv", "Gekündigt"]
    assert names(status="left") == ["Weg"]
    assert names(status="leaving") == ["Gekündigt"]
    assert len(names(status="all")) == 3


def test_search_as_you_type(admin):
    member(admin, first_name="Johanna", last_name="Schmidt", city="Köln")
    member(admin, first_name="Jo", last_name="Meier")
    member(admin, first_name="50% Rabatt", last_name="Test")
    q = lambda text: [r["last_name"] for r in admin.get("/api/v1/members", params={"q": text}).json()["items"]]  # noqa: E731
    assert q("jo") == ["Meier", "Schmidt"]
    assert q("johanna sch") == ["Schmidt"]
    assert q("köln") == ["Schmidt"]
    assert q("%") == ["Test"]  # a % is searched for, not a wildcard


def test_paging(admin):
    for i in range(5):
        member(admin, last_name=f"N{i}")
    page = admin.get("/api/v1/members", params={"limit": 2, "offset": 2}).json()
    assert page["total"] == 5 and [r["last_name"] for r in page["items"]] == ["N2", "N3"]


def test_contacts_replace(admin):
    m = member(admin, birth_date="2015-03-01", contacts=[
        {"kind": "guardian", "name": "Eva Muster", "relation": "Mutter", "phone": "+49 170 1234567"},
        {"kind": "emergency", "name": "Opa", "phone": "0221 555"},
    ])
    assert [c["kind"] for c in m["contacts"]] == ["guardian", "emergency"]
    r = admin.patch(f"/api/v1/members/{m['id']}", json={"contacts": [{"kind": "guardian", "name": "Eva"}]})
    assert [c["name"] for c in r.json()["contacts"]] == ["Eva"]
    bad = admin.patch(f"/api/v1/members/{m['id']}", json={"contacts": [{"kind": "uncle", "name": "X"}]})
    assert bad.status_code == 422


def test_optional_structure_and_roles(admin):
    m = member(admin)
    # no structure at all is fine
    assert admin.get("/api/v1/departments").json() == {"items": [], "groups_without_department": []}
    free = admin.post("/api/v1/groups", json={"name": "Lauftreff"}).json()
    dep = admin.post("/api/v1/departments", json={"name": "Turnen"}).json()
    kids = admin.post("/api/v1/groups", json={"name": "Kinderturnen", "department_id": dep["id"]}).json()
    r = admin.patch(f"/api/v1/members/{m['id']}", json={
        "departments": [{"department_id": dep["id"], "joined_on": "2024-01-01"}],
        "groups": [{"group_id": free["id"]}, {"group_id": kids["id"], "role": "coach"}]})
    assert {(g["group"], g["role"]) for g in r.json()["groups"]} == {("Lauftreff", "participant"),
                                                                     ("Kinderturnen", "coach")}
    structure = admin.get("/api/v1/departments").json()
    assert structure["groups_without_department"][0]["members"] == 1
    assert structure["items"][0]["groups"][0]["coaches"] == 1
    coaches = admin.get("/api/v1/members", params={"group_id": kids["id"], "role": "coach"}).json()
    assert coaches["total"] == 1
    # a group moves out of its department
    moved = admin.patch(f"/api/v1/groups/{kids['id']}", json={"department_id": None}).json()
    assert moved["department_id"] is None


def test_department_delete_rules(admin):
    dep = admin.post("/api/v1/departments", json={"name": "Fußball"}).json()
    assert admin.post("/api/v1/departments", json={"name": "fußball"}).json()["code"] == "name_taken"
    m = member(admin, departments=[{"department_id": dep["id"], "joined_on": "2024-01-01"}])
    assert admin.delete(f"/api/v1/departments/{dep['id']}").json()["code"] == "department_in_use"
    admin.patch(f"/api/v1/members/{m['id']}", json={"departments": []})
    assert admin.delete(f"/api/v1/departments/{dep['id']}").status_code == 200


def test_contacts_inherit_from_above(admin):
    boss = member(admin, first_name="Vorstand")
    deputy = member(admin, first_name="Vize")
    trainer = member(admin, first_name="Trainerin")
    admin.patch("/api/v1/club/contacts", json={"contact_member_id": boss["id"], "deputy_member_id": deputy["id"]})
    dep = admin.post("/api/v1/departments", json={"name": "Turnen"}).json()
    assert dep["contacts"]["contact"]["source"] == "club"
    group = admin.post("/api/v1/groups", json={"name": "Kinder", "department_id": dep["id"],
                                               "contact_member_id": trainer["id"]}).json()
    assert group["contacts"]["contact"]["name"] == "Trainerin Muster"
    assert group["contacts"]["contact"]["source"] == "own"
    assert group["contacts"]["deputy"]["source"] == "club"
    admin.patch(f"/api/v1/departments/{dep['id']}", json={"deputy_member_id": trainer["id"]})
    again = admin.get("/api/v1/departments").json()["items"][0]["groups"][0]
    assert again["contacts"]["deputy"]["source"] == "department"
    cleared = admin.patch(f"/api/v1/groups/{group['id']}", json={"contact_member_id": None}).json()
    assert cleared["contacts"]["contact"]["source"] == "club"


def test_families(admin):
    mother = member(admin, first_name="Eva")
    child = member(admin, first_name="Ben", birth_date="2015-01-01")
    other = member(admin, first_name="Anna")
    f = admin.post("/api/v1/families", json={"name": "Familie Muster", "member_ids": [mother["id"], child["id"]],
                                             "payer_member_id": mother["id"]}).json()
    assert sorted(m["first_name"] for m in f["members"]) == ["Ben", "Eva"]
    bad = admin.patch(f"/api/v1/families/{f['id']}", json={"payer_member_id": other["id"]})
    assert bad.json()["code"] == "payer_not_in_family"
    # removing the payer from the family clears the payer
    r = admin.patch(f"/api/v1/families/{f['id']}", json={"member_ids": [child["id"]]}).json()
    assert r["payer_member_id"] is None
    assert admin.get(f"/api/v1/members/{mother['id']}").json()["family"] is None
    assert admin.delete(f"/api/v1/families/{f['id']}").status_code == 200
    assert admin.get(f"/api/v1/members/{child['id']}").json()["family"] is None


def test_delete_member_clears_references(admin):
    m = member(admin)
    admin.patch("/api/v1/club/contacts", json={"contact_member_id": m["id"]})
    assert admin.delete(f"/api/v1/members/{m['id']}").status_code == 200
    assert admin.get("/api/v1/club/contacts").json()["contact"] is None
    assert admin.get(f"/api/v1/members/{m['id']}").status_code == 404


def test_null_clears_and_required_stays(admin):
    m = member(admin, left_on="2030-06-30", city="Bonn")
    r = admin.patch(f"/api/v1/members/{m['id']}", json={"left_on": None, "city": None})
    assert r.json()["left_on"] is None and r.json()["city"] == ""
    assert admin.patch(f"/api/v1/members/{m['id']}", json={"first_name": None}).json()["code"] == "required"


def test_numbers_never_reused_and_mandate_safe(admin):
    a = member(admin)
    b = member(admin)
    admin.delete(f"/api/v1/members/{b['id']}")
    c = member(admin)
    assert c["member_no"] == "3" and c["id"] != b["id"]
    assert admin.post("/api/v1/members", json={"first_name": "X", "last_name": "Y", "joined_on": "2024-01-01",
                                               "member_no": "²"}).status_code == 422
    # IBAN added later gets the default reference too
    r = admin.patch(f"/api/v1/members/{a['id']}", json={"iban": IBAN, "account_holder": "A"})
    assert r.json()["mandate_ref"] == "M-1"
    assert admin.patch(f"/api/v1/members/{c['id']}", json={"mandate_ref": "m-1"}).json()["code"] == "mandate_ref_taken"


def test_deleted_contact_person_does_not_pass_to_a_newcomer(admin):
    m = member(admin)
    admin.patch("/api/v1/club/contacts", json={"contact_member_id": m["id"]})
    admin.delete(f"/api/v1/members/{m['id']}")
    member(admin, first_name="Stranger")
    assert admin.get("/api/v1/club/contacts").json()["contact"] is None


def test_family_payer_cleared_when_payer_moves(admin):
    a, b, c = member(admin, first_name="A"), member(admin, first_name="B"), member(admin, first_name="C")
    f1 = admin.post("/api/v1/families", json={"name": "F1", "member_ids": [a["id"], b["id"]],
                                              "payer_member_id": a["id"]}).json()
    admin.post("/api/v1/families", json={"name": "F2", "member_ids": [a["id"], c["id"]]})
    assert admin.get(f"/api/v1/families/{f1['id']}").json()["payer_member_id"] is None
    r = admin.patch(f"/api/v1/families/{f1['id']}", json={"payer_member_id": c["id"]})
    assert r.json()["code"] == "payer_not_in_family"


def test_leaving_ends_departments_and_counts(admin):
    dep = admin.post("/api/v1/departments", json={"name": "Turnen"}).json()
    g = admin.post("/api/v1/groups", json={"name": "G", "department_id": dep["id"]}).json()
    m = member(admin, departments=[{"department_id": dep["id"], "joined_on": "2024-01-01"}],
               groups=[{"group_id": g["id"], "role": "coach"}])
    r = admin.patch(f"/api/v1/members/{m['id']}", json={"left_on": "2024-06-30"}).json()
    assert r["departments"][0]["left_on"] == "2024-06-30"
    structure = admin.get("/api/v1/departments").json()["items"][0]
    assert structure["members"] == 0 and structure["groups"][0]["coaches"] == 0


def test_department_overlap_and_bounds(admin):
    dep = admin.post("/api/v1/departments", json={"name": "Turnen"}).json()
    rows = [{"department_id": dep["id"], "joined_on": "2024-01-01", "left_on": "2024-12-31"},
            {"department_id": dep["id"], "joined_on": "2024-06-01"}]
    r = admin.post("/api/v1/members", json={"first_name": "A", "last_name": "B", "joined_on": "2024-01-01",
                                            "departments": rows})
    assert r.json()["code"] == "department_overlap"
    r = admin.post("/api/v1/members", json={"first_name": "A", "last_name": "B", "joined_on": "2024-01-01",
                                            "departments": [{"department_id": dep["id"], "joined_on": "2023-01-01"}]})
    assert r.json()["code"] == "department_before_member"


def test_list_items_keep_their_ids(admin):
    m = member(admin, contacts=[{"kind": "guardian", "name": "Eva"}])
    cid = m["contacts"][0]["id"]
    r = admin.patch(f"/api/v1/members/{m['id']}", json={"contacts": [{"id": cid, "kind": "guardian",
                                                                       "name": "Eva M."}]}).json()
    assert r["contacts"][0]["id"] == cid and r["contacts"][0]["name"] == "Eva M."


def test_search_folds_umlauts_and_word_order(admin):
    member(admin, first_name="Özlem", last_name="Müller", contacts=[{"kind": "guardian", "name": "Hans Wagner"}])
    q = lambda text: admin.get("/api/v1/members", params={"q": text}).json()["total"]  # noqa: E731
    assert q("özlem") == 1 and q("OZLEM") == 1 and q("muller") == 1
    assert q("Müller, Özlem") == 1 and q("wagner") == 1 and q("müller x") == 0
    hits = admin.get("/api/v1/members/search", params={"q": "mul"}).json()["items"]
    assert hits[0]["last_name"] == "Müller" and "phone" not in hits[0]


def test_country_lowercase_and_status_upcoming(admin):
    m = member(admin, country="at", joined_on="2099-01-01")
    assert m["country"] == "AT" and m["status"] == "upcoming"
    assert admin.get("/api/v1/members").json()["total"] == 0
