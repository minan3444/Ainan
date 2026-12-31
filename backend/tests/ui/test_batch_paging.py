"""Toplu koşum: sayfa sayfa gelir, sayılar tümünü gösterir, süzme ve arama sunucuda."""
import re

from playwright.sync_api import expect

from app.adapters.access.vault import Vault
from app.adapters.ops.config import load_config
from app.api.main import create_app
from test_platform import SOURCE, client, db  # noqa: F401  (fixtures)
from test_recording_ui import signed_in_browser


def test_batch_is_paged_and_filtered(db, tmp_path):  # noqa: F811
    app = create_app(db, tmp_path / "art", ["testserver"], load_config(), Vault(tmp_path / "k"))
    admin = client(app, "admin")
    ids = [admin.post("/api/tests", json={"source": SOURCE.replace("name: ", f"name: S{n:02d} ")}).json()["id"]
           for n in range(30)]
    batch = admin.post("/api/quick-runs", json={"test_ids": ids, "name": "otuz", "environment_id": 1}).json()["id"]

    def get(query=""):
        return admin.get(f"/api/batches/{batch}{query}").json()

    first, second = get("?page=1"), get("?page=2")
    assert (first["total"], first["found"], len(first["runs"]), len(second["runs"])) == (30, 30, 25, 5)
    assert not {r["id"] for r in first["runs"]} & {r["id"] for r in second["runs"]}
    assert len(get()["runs"]) == 30 and get("?page=9")["page"] == 2
    assert get("?page=1&result=passed")["found"] == 0 and get("?page=1&q=S07")["found"] == 1

    with signed_in_browser(app) as page:
        page.goto(page.url.split("#")[0] + f"#/batches/{batch}")
        rows = page.get_by_role("row").filter(has_text="Sırada")
        expect(rows).to_have_count(25)
        page.get_by_role("button", name="Sonraki sayfa").click()
        expect(rows).to_have_count(5)
        page.get_by_role("link", name=re.compile("TC-")).first.click()
        page.get_by_role("button", name=re.compile("Geri")).click()
        expect(rows).to_have_count(5)  # geri dönünce aynı sayfa
        search = page.get_by_label("Koşumlarda test ara")
        search.press_sequentially("S07", delay=50)
        expect(rows).to_have_count(1)
        page.wait_for_timeout(2500)  # yenilenme yazı kutusunu bozmaz
        expect(search).to_be_focused()
        expect(search).to_have_value("S07")
        expect(page.get_by_text("30 test", exact=False)).to_be_visible()
