"""Kuru koşum: öğeleri arar, hiçbir şeyi değiştirmez; CSV yükleme tarayıcıda denenir."""
from playwright.sync_api import expect

from test_platform import SOURCE, app, client, db  # noqa: F401  (fixtures)
from test_recording_ui import signed_in_browser


def test_dry_run_looks_but_does_not_touch(app):  # noqa: F811
    designer = client(app, "designer")
    reply = designer.post("/api/drafts/check", json={"source": SOURCE, "environment_id": 1})
    states = [s["state"] for s in reply.json()["steps"]]
    # goto, iki alan bulundu (yazılmadı), düğme bulundu (tıklanmadı), sonrası denenemez
    assert states == ["found", "found", "found", "found", "skipped"]
    assert "demo-only-pass" not in reply.text
    wrong = SOURCE.replace('name: "Giriş"}', 'name: "Yok"}')
    states = [s["state"] for s in designer.post("/api/drafts/check", json={
        "source": wrong, "environment_id": 1}).json()["steps"]]
    assert states[3] == "missing"
    assert client(app, "viewer").post("/api/drafts/check", json={"source": SOURCE, "environment_id": 1}).status_code == 403


def test_editor_dry_run_and_csv(app, tmp_path):  # noqa: F811
    admin = client(app, "admin")
    test = admin.post("/api/tests", json={"source": SOURCE}).json()["id"]
    csv = tmp_path / "veri.csv"
    csv.write_text("kullanici,beklenen\ndemo,Merhaba\n", encoding="utf-8-sig")
    with signed_in_browser(app) as page:
        page.goto(page.url.split("#")[0] + f"#/tests/{test}")
        page.get_by_role("button", name="Dene", exact=True).click()
        expect(page.get_by_text("Denenemedi")).to_be_visible()
        page.get_by_role("tab", name="Test verisi").click()
        page.get_by_label("CSV dosyası").set_input_files(str(csv))
        expect(page.get_by_label("Test verisi")).to_have_value("kullanici;beklenen\ndemo;Merhaba\n")
