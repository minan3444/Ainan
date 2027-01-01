"""tap temizle: yalnız etiketli testler gider, onaysız silinmez, önce yedek alınır."""
import re
import time

from playwright.sync_api import expect
from sqlalchemy import make_url, select
from test_platform import SOURCE, client, db  # noqa: F401  (fixtures)
from test_recording_ui import signed_in_browser

from app.adapters.access.vault import Vault
from app.adapters.ops.config import load_config
from app.adapters.persistence.db import Run, Suite, Test, TestVersion
from app.api.main import create_app
from app.cli import admin, common


def test_delete_by_tag(db, tmp_path, monkeypatch):  # noqa: F811
    app = create_app(db, tmp_path / "artifacts", ["testserver"], load_config(), Vault(tmp_path / "k"))
    api = client(app, "admin")
    add = lambda source: api.post("/api/tests", json={"source": source}).json()["id"]
    mine = add(SOURCE)
    sample = add(SOURCE.replace("name: ", "tags: [ornek]\nname: Örnek ", 1))
    batch = api.post("/api/quick-runs", json={"test_ids": [mine, sample], "name": "iki", "environment_id": 1})
    assert batch.status_code == 202, batch.text
    with db() as session:
        url = session.get_bind().url
    monkeypatch.setattr(common, "database_url", lambda: make_url(url))
    monkeypatch.setattr(common, "ROOT", tmp_path)

    monkeypatch.setattr("builtins.input", lambda _: "")
    assert admin.delete_tests("ornek") == 0
    assert api.get(f"/api/tests/{sample}").status_code == 200  # onaysız silinmez

    monkeypatch.setattr("builtins.input", lambda _: "sil")
    assert admin.delete_tests("ornek") == 0
    assert [t["id"] for t in api.get("/api/tests").json()] == [mine]
    assert list((tmp_path / "data" / "yedek").glob("*.zip"))
    with db() as session:
        assert session.scalars(select(Suite.test_ids)).all() == [[mine]]
        assert len(session.scalars(select(Run.id)).all()) == 1
        assert not session.scalars(select(TestVersion).where(TestVersion.test_id == sample)).all()

    time.sleep(1)  # yedek adı saniyeye göre
    assert admin.delete_tests(None) == 0
    with db() as session:
        assert not session.scalars(select(Test)).all() and not session.scalars(select(Run)).all()


def test_delete_from_screen(db, tmp_path):  # noqa: F811
    app = create_app(db, tmp_path, ["testserver"], load_config(), Vault(tmp_path / "k"))
    api = client(app, "admin")
    first = api.post("/api/tests", json={"source": SOURCE}).json()["id"]
    second = api.post("/api/tests", json={"source": SOURCE}).json()["id"]
    assert client(app, "viewer").post("/api/tests/delete", json={"test_ids": [first]}).status_code == 403
    assert api.post("/api/tests/delete", json={"test_ids": [first, 999]}).status_code == 404  # hiçbiri silinmez
    assert client(app, "runner").post("/api/tests/delete", json={"test_ids": [first]}).json() == {"deleted": 1}
    assert [t["id"] for t in api.get("/api/tests").json()] == [second]


def test_delete_button(db, tmp_path):  # noqa: F811
    app = create_app(db, tmp_path, ["testserver"], load_config(), Vault(tmp_path / "k"))
    api = client(app, "admin")
    api.post("/api/tests", json={"source": SOURCE})
    with signed_in_browser(app) as page:
        page.goto(page.url.split("#")[0] + "#/tests")
        page.get_by_role("checkbox", name="Görünen testlerin hepsini seç").check()
        page.get_by_role("button", name="Seçilenleri sil (1)").click()
        page.get_by_role("dialog").get_by_role("button", name=re.compile("Evet|Yes|Tamam")).click()
        expect(page.get_by_text("Henüz test yok", exact=False)).to_be_visible()
    assert api.get("/api/tests").json() == []
