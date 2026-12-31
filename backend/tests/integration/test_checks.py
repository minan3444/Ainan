"""Tarayıcı seçimi, görüntü karşılaştırma ve erişilebilirlik (yerel sayfada, gerçek tarayıcıyla)."""
from dataclasses import replace
from pathlib import Path

import pytest
from PIL import Image

from app.adapters.ops.config import load_config
from app.adapters.running.runners import checks
from app.adapters.running.runners.web import WebRunner
from app.adapters.access.vault import Vault
from app.adapters.running.worker import run_one
from app.api.main import create_app
from app.domain.model import Step
from app.domain.policy import UrlPolicy
from test_platform import SOURCE, client, db  # noqa: F401  (fixtures)

PAGE = '<html lang="tr"><head><title>t</title></head><body><main><h1>Merhaba</h1></main></body></html>'


def setup(tmp_path: Path, html: str = PAGE, **changes):
    page = tmp_path / "p.html"
    page.write_text(html, encoding="utf-8")
    config = replace(load_config(), policy=UrlPolicy([], [tmp_path]), timeout_ms=1500,
                     variables={"base_url": "file://demo"}, baseline_dir=tmp_path / "ref", **changes)
    return config, page


@pytest.mark.parametrize("engine", ["chromium", "firefox", "webkit"])
def test_step_runs_on_each_engine(tmp_path, engine):
    config, page = setup(tmp_path)
    config = replace(config, variables={**config.variables, "browser": engine})
    with WebRunner(config, tmp_path / "out") as runner:
        assert runner.execute(1, Step(action="goto", url=page.as_uri())).passed
        assert runner.execute(2, Step(action="assert_visible", target={"text": "Merhaba"})).passed
        assert runner.page.context.browser.browser_type.name == engine


def test_unknown_browser_is_refused(tmp_path):
    config, _ = setup(tmp_path, browser="netscape")
    with pytest.raises(ValueError), WebRunner(config, tmp_path):
        pass


def test_screenshot_is_compared_and_can_be_approved(tmp_path):
    config, page = setup(tmp_path)
    shot = Step(action="assert_screenshot", value="ana")

    def run(job):
        with WebRunner(config, tmp_path / "art" / job, team=3) as runner:
            runner.execute(1, Step(action="goto", url=page.as_uri()))
            return runner.execute(2, shot)

    first = run("a")
    assert first.passed and "referans" in first.error
    assert run("b").passed and run("b").error is None
    page.write_text(PAGE.replace("Merhaba", "Güle güle herkese"), encoding="utf-8")
    changed = run("c")
    assert not changed.passed and "farklı" in changed.error and Path(changed.screenshot).is_file()
    checks.approve(tmp_path / "art", config.baseline_dir, "c", 2)
    assert run("d").passed
    with pytest.raises(LookupError):
        checks.approve(tmp_path / "art", config.baseline_dir, "a", 2)


def test_accessibility_reports_rule_names_only(tmp_path):
    config, page = setup(tmp_path, PAGE.replace("</main>", '<img src="x.png"><input value="gizli-veri"></main>'))
    with WebRunner(config, tmp_path / "out") as runner:
        runner.execute(1, Step(action="goto", url=page.as_uri()))
        failed = runner.execute(2, Step(action="assert_accessible", value="critical"))
    assert not failed.passed and "image-alt" in failed.error and "gizli-veri" not in failed.error
    good, page = setup(tmp_path)
    with WebRunner(good, tmp_path / "out") as runner:
        runner.execute(1, Step(action="goto", url=page.as_uri()))
        assert runner.execute(2, Step(action="assert_accessible", value="serious")).passed


def test_new_look_is_approved_through_the_api(db, tmp_path):  # noqa: F811
    config = replace(load_config(), timeout_ms=1500, baseline_dir=tmp_path / "ref")
    app = create_app(db, tmp_path / "art", ["testserver"], config, Vault(tmp_path / "k"))
    admin = client(app, "admin")
    source = SOURCE.rstrip() + '\n  - {action: assert_screenshot, value: ana}\n'
    test = admin.post("/api/tests", json={"source": source}).json()["id"]

    def run():
        job = admin.post("/api/runs", json={"test_id": test, "environment_id": 1}).json()["id"]
        while run_one(db, config, tmp_path / "art"):
            pass
        return job, admin.get(f"/api/runs/{job}").json()

    assert run()[1]["status"] == "passed"  # referans oluşur
    reference = next((tmp_path / "ref").rglob("*.png"))
    Image.new("RGB", (1280, 720), "black").save(reference)
    job, failed = run()
    step = failed["steps"][-1]
    assert failed["status"] == "failed" and step["screenshot"]
    url = f"/api/runs/{job}/steps/{step['number']}/baseline"
    assert client(app, "viewer").post(url).status_code == 403
    assert admin.post(url).status_code == 200
    assert run()[1]["status"] == "passed"
