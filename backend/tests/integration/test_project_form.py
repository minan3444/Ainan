"""Proje formu: ekip seçimi ve tanımlanan ekranlar."""
from test_platform import app, client, db  # noqa: F401  (fixtures)


def test_project_is_saved_with_team_and_screens(app):  # noqa: F811
    admin = client(app, "admin")
    team = admin.get("/api/me").json()["teams"][0]["id"]
    body = {"name": "Kredi", "team_id": team, "screens": [" Giriş ", "Başvuru", "Giriş", ""]}
    assert admin.post("/api/projects", json=body).status_code == 201
    (found,) = [p for p in admin.get("/api/projects").json() if p["name"] == "Kredi"]
    assert found["team_id"] == team and found["defined"] == ["Giriş", "Başvuru"]
    assert found["screens"] == ["Başvuru", "Giriş"]
    assert admin.put(f"/api/projects/{found['id']}", json={"name": "Kredi 2"}).status_code == 200
    (renamed,) = [p for p in admin.get("/api/projects").json() if p["name"] == "Kredi 2"]
    assert renamed["defined"] == ["Giriş", "Başvuru"]  # ekran gönderilmezse korunur
    assert admin.post("/api/projects", json={"name": "Yok", "team_id": 999}).status_code == 422
