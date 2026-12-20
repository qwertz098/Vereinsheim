def test_look_defaults_and_update(admin):
    assert admin.get("/api/v1/public/club/look").json()["name"] == "Vereinsheim"
    r = admin.patch("/api/v1/club/look", json={"name": "TSV Beispiel", "primary": "#AA0000"})
    assert r.status_code == 200
    assert r.json()["primary"] == "#aa0000"
    assert admin.get("/api/v1/public/club/look").json()["name"] == "TSV Beispiel"


def test_look_rejects_bad_values(admin):
    assert admin.patch("/api/v1/club/look", json={"primary": "red"}).status_code == 422
    assert admin.patch("/api/v1/club/look", json={"logo": "javascript:alert(1)"}).status_code == 422
    assert admin.patch("/api/v1/club/look", json={"name": ""}).status_code == 422
