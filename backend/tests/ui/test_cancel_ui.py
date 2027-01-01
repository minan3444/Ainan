"""Gerçek tarayıcıda: sıradaki koşumu tek tek ve toplu iptal etme."""
from playwright.sync_api import expect
from test_data_reports import make_plan
from test_platform import SOURCE, client, db  # noqa: F401  (fixtures)
from test_recording_ui import signed_in_browser

from app.adapters.access.vault import Vault
from app.adapters.ops.config import load_config
from app.api.main import create_app


def test_cancel_buttons(db, tmp_path):  # noqa: F811
    app = create_app(db, tmp_path / "art", ["testserver"], load_config(), Vault(tmp_path / "k"))
    admin = client(app, "admin")
    make_plan(admin)
    plan = admin.get("/api/plans").json()[0]["id"]
    batch = admin.post(f"/api/plans/{plan}/runs").json()["id"]
    test = admin.post("/api/tests", json={"source": SOURCE.replace("name: ", "name: Tek ")}).json()["id"]
    job = admin.post("/api/runs", json={"test_id": test, "environment_id": 1}).json()["id"]
    with signed_in_browser(app) as page:
        base = page.url.split("#")[0]
        page.goto(base + f"#/runs/{job}")
        page.get_by_role("button", name="Koşumu iptal et").click()
        page.get_by_role("button", name="Hayır").click()
        expect(page.get_by_text("Sırada").first).to_be_visible()  # vazgeçince bir şey olmaz
        page.get_by_role("button", name="Koşumu iptal et").click()
        page.get_by_role("button", name="Evet").click()
        expect(page.get_by_text("İptal", exact=True)).to_be_visible()
        expect(page.get_by_role("button", name="Koşumu iptal et")).to_have_count(0)
        page.goto(base + f"#/batches/{batch}")
        page.screenshot(path=r"C:\Users\minan\AppData\Local\Temp\claude\s\447295466120\scratchpad\iptal-once.png")
        page.get_by_role("button", name="Kalanları durdur").click()
        page.get_by_role("button", name="Evet").click()
        expect(page.get_by_role("button", name="Kalanları durdur")).to_have_count(0)
        expect(page.get_by_text("iptal", exact=False).first).to_be_visible()
        page.screenshot(path=r"C:\Users\minan\AppData\Local\Temp\claude\s\447295466120\scratchpad\iptal-sonra.png")
