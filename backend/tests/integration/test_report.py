"""Kanıt raporu: içerik, kaçışlama, ekip sınırı ve denetim kaydı."""
from app.adapters.ops.config import load_config
from app.adapters.running.worker import run_one
from test_platform import SOURCE, app, client, db  # noqa: F401  (fixtures)


def test_evidence_report_for_run_and_batch(app, db, tmp_path):  # noqa: F811
    admin = client(app, "admin")
    test = admin.post("/api/tests", json={"source": SOURCE.replace("name: ", "name: <script>x</script> ", 1).replace("Hoş geldiniz", "Olmayan yazı")}).json()["id"]
    suite = admin.post("/api/suites", json={"name": "s", "test_ids": [test]}).json()["id"]
    batch = admin.post(f"/api/suites/{suite}/runs", json={"environment_id": 1}).json()["id"]
    while run_one(db, load_config(), tmp_path / "art"):
        pass
    run = admin.get(f"/api/batches/{batch}").json()["runs"][0]["id"]
    for path in (f"runs/{run}", f"batches/{batch}"):
        reply = admin.get(f"/api/{path}/report.html")
        assert reply.status_code == 200 and "attachment" in reply.headers["content-disposition"]
        text = reply.text
        assert "<script>x" not in text and "&lt;script&gt;x" in text  # kaçışlandı
        assert "data:image/png;base64," in text and "Koşumu başlatan" in text and "admin" in text
        assert "Denetim kaydı zinciri</th><td>bütün" in text
        assert "demo-only-pass" not in text  # girilen değer rapora yazılmaz
    assert "report.created" in [e["action"] for e in admin.get("/api/audit").json()["entries"]]
    assert client(app).get(f"/api/runs/{run}/report.html").status_code == 401
    assert admin.get("/api/runs/yok/report.html").status_code == 404
