"""Proje formu: ekip seçimi ve tanımlanan ekranlar."""
from test_platform import SOURCE, app, client, db  # noqa: F401  (fixtures)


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


def test_renaming_a_screen_updates_tests_and_suites(app):  # noqa: F811
    api = client(app, "admin")
    add = lambda name, project: api.post("/api/tests", json={"project": project, "source":
        SOURCE.replace("name: ", f"name: {name} ", 1) + "\nscreen: Giriş\n"}).json()["id"]
    web, mobile = add("Web", "Web"), add("Mobil", "Mobil")
    product = next(p for p in api.get("/api/projects").json() if p["name"] == "Web")
    api.post("/api/suites", json={"name": "Projeli", "screen": "Giriş", "product_id": product["id"]})
    api.post("/api/suites", json={"name": "Genel", "screen": "Giriş"})
    url = f"/api/projects/{product['id']}"
    removed = api.put(url, json={"name": "Web", "screens": []})
    assert removed.status_code == 422 and "1 testte" in removed.json()["detail"]
    assert api.put(url, json={"name": "Web", "screens": ["Oturum"], "renames": {"Giriş": "Oturum"}}).status_code == 200
    assert api.get(f"/api/tests/{web}").json()["case"]["screen"] == "Oturum"
    assert api.get(f"/api/tests/{mobile}").json()["case"]["screen"] == "Giriş"
    members = {s["name"]: sorted(s["member_ids"]) for s in api.get("/api/suites").json()}
    assert members == {"Projeli": [web], "Genel": sorted([web, mobile])}


def test_team_can_be_renamed(app):  # noqa: F811
    api = client(app, "admin")
    api.post("/api/teams", json={"name": "Kart"})
    teams = {t["name"]: t["id"] for t in api.get("/api/teams").json()}
    assert api.put(f"/api/teams/{teams['Kart']}", json={"name": "Kartlar"}).status_code == 200
    assert "Kartlar" in [t["name"] for t in api.get("/api/teams").json()]
    other = next(name for name in teams if name != "Kart")
    assert api.put(f"/api/teams/{teams['Kart']}", json={"name": other}).status_code == 422
