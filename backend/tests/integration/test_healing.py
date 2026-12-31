"""Öneri akışı: maskeli özet, onaylanmadan değişmeme, sonucun değişmemesi (model taklit edilir)."""
import os
from dataclasses import replace

import pytest

from app.adapters.persistence import repository, stats
from app.adapters.persistence.db import AiDecision, RunStep
from app.adapters.ops.config import ROOT, load_config
from app.adapters.ops.files import parse_test
from app.adapters.running.runners.web import WebRunner
from app.adapters.assistant.llm import LLMError, OpenAICompatible
from app.adapters.access.vault import Vault
from app.adapters.running.worker import run_one
from app.api.main import create_app
from app.application.evaluate import evaluate_healing, patient
from app.application.heal import propose
from app.application.run_test import run_test
from app.domain.model import Target
from app.domain.page import interactive_summary
from test_platform import SOURCE, app, client, db  # noqa: F401  (fixtures)


def test_summary_keeps_only_masked_element_names():
    snapshot = '''- textbox "Şifre": cok-gizli
- paragraph: Sayın Ayşe, bakiyeniz 1500
- link "Hesap 1234 5678 9012"
- button "Merhaba demo-kullanici"'''
    assert interactive_summary(snapshot, {"demo-kullanici"}) == (
        '- textbox "Şifre"\n- link "Hesap ***"\n- button "Merhaba ***"')


def test_proposal_must_exist_on_page_and_is_retried():
    replies = iter(['{"target":{"role":"button","name":"Sil"},"confidence":99,"reason":"x"}',
                    '{"target":{"role":"button","name":"Oturum aç"},"confidence":80,"reason":"ad değişmiş"}'])
    found, attempts = propose(lambda s, u: next(replies), "click", Target(role="button", name="Giriş"),
                              '- button "Oturum aç"')
    assert (found.target.name, found.confidence, attempts) == ("Oturum aç", 80, 2)
    assert propose(lambda s, u: '{"target": null}', "click", Target(text="a"), "-")[0] is None


def test_nothing_changes_until_a_person_approves(db, tmp_path, monkeypatch):  # noqa: F811
    config = replace(load_config(), timeout_ms=1500, healing=False)
    app = create_app(db, tmp_path / "art", ["testserver"], config, Vault(tmp_path / "k"))  # noqa: F811
    admin = client(app, "admin")
    broken = SOURCE.replace('name: "Giriş"}', 'name: "Devam"}')
    assert broken != SOURCE
    test = admin.post("/api/tests", json={"source": broken}).json()["id"]

    def run():
        job = admin.post("/api/runs", json={"test_id": test, "environment_id": 1}).json()["id"]
        while run_one(db, config, tmp_path / "art"):
            pass
        return admin.get(f"/api/runs/{job}").json()

    failed = run()
    step = next(s for s in failed["steps"] if not s["passed"])
    assert failed["status"] == "failed" and step["can_suggest"]
    with db.begin() as session:
        page = session.get(RunStep, (failed["id"], step["number"])).page
    assert 'button "Giriş"' in page and "demo-only-pass" not in page and "Devam" not in page

    admin.put("/api/settings/ai", json={"provider": "openai_compatible", "model": "m",
                                        "base_url": "http://localhost:11434/v1"})
    asked = []
    reply = '{"target":{"role":"button","name":"Giriş"},"confidence":90,"reason":"adı farklı"}'
    monkeypatch.setattr(OpenAICompatible, "complete", lambda self, s, u: asked.append(u) or reply)
    url = f"/api/runs/{failed['id']}/steps/{step['number']}/proposal"
    assert client(app, "viewer").post(url).status_code == 403
    first = admin.post(url).json()["proposal"]
    assert admin.post(url).json()["proposal"]["id"] == first["id"] and len(asked) == 1  # tekrar sorulmaz
    assert admin.get(f"/api/tests/{test}").json()["version"] == 1          # henüz değişmedi
    assert admin.get(f"/api/runs/{failed['id']}").json()["status"] == "failed"

    assert client(app, "viewer").post(f"/api/proposals/{first['id']}/approve").status_code == 403
    assert admin.post(f"/api/proposals/{first['id']}/approve").json()["status"] == "approved"
    assert admin.post(f"/api/proposals/{first['id']}/reject").status_code == 422
    assert admin.get(f"/api/tests/{test}").json()["version"] == 2
    assert run()["status"] == "passed"
    assert admin.get(f"/api/runs/{failed['id']}").json()["status"] == "failed"  # eski sonuç değişmez
    with db.begin() as session:
        saved = session.query(AiDecision).one()
        assert (saved.kind, saved.outcome, saved.attempts, saved.prompt_version) == ("healing", "proposed", 1, "heal_v1")


def test_accuracy_is_measured_on_golden_cases():
    none = evaluate_healing(lambda s, u: '{"target": null}')
    assert none == {"prompt": "heal_v1", "total": 6, "passed": 1}  # yalnız "uygun öğe yok" doğru
    assert evaluate_healing(lambda s, u: "bozuk")["passed"] == 0


def test_alarm_needs_enough_runs_and_exceeds_limit(db):  # noqa: F811
    with db.begin() as session:
        test = repository.save_test(session, SOURCE, "t").id
        for number in range(20):
            job = repository.enqueue(session, test, 1, "t")[0]
            job.status = "passed"
            session.add(RunStep(run_id=job.id, number=1, description="click x", passed=True,
                                healed="css" if number < 2 else None))
    with db.begin() as session:
        alarm = stats.dashboard(session, 14, None, None, False, 5)["healing_alarm"]
        assert alarm == {"percent": 10.0, "limit": 5, "runs": 2}
        assert stats.dashboard(session, 14, None, None, False, 15)["healing_alarm"] is None


def test_evaluation_waits_on_rate_limit_only():
    waits, replies = [], iter([LLMError("kota (HTTP 429)"), "tamam", LLMError("anahtar (HTTP 401)")])

    def complete(system, user):
        reply = next(replies)
        if isinstance(reply, Exception):
            raise reply
        return reply

    ask = patient(complete, LLMError, waits.append)
    assert ask("s", "u") == "tamam" and waits == [20]
    with pytest.raises(LLMError):
        ask("s", "u")
    assert waits == [20]


def test_healed_pass_waits_for_review(app, db):  # noqa: F811
    with db.begin() as session:
        test = repository.save_test(session, SOURCE, "t").id
        job = repository.enqueue(session, test, 1, "t")[0]
        job.status, run_id = "passed", job.id
        session.add(RunStep(run_id=run_id, number=1, description="click x", passed=True, healed="css"))
    designer = client(app, "designer")
    assert designer.get(f"/api/runs/{run_id}").json()["review"]
    assert client(app, "runner").post(f"/api/runs/{run_id}/review").status_code == 403
    assert "BEKLİYOR" in designer.get(f"/api/runs/{run_id}/report.html").text
    assert designer.post(f"/api/runs/{run_id}/review").status_code == 200
    detail = designer.get(f"/api/runs/{run_id}").json()
    assert not detail["review"] and detail["reviewed_by"] == "designer" and detail["status"] == "passed"
    assert designer.post(f"/api/runs/{run_id}/review").status_code == 422


def test_changed_page_is_healed_from_the_previous_run(tmp_path):
    """demo_login_v2.html'de düğmenin kimliği değişmiştir. İzlemek için: AINAN_GOSTER=1"""
    fixtures = ROOT / "backend" / "tests" / "fixtures"
    config = replace(load_config(), timeout_ms=1500, healing=True)
    show = bool(os.getenv("AINAN_GOSTER"))

    def run(page, known, last):
        case = parse_test(f"""name: İyileştirme
steps:
  - {{action: goto, url: "{(fixtures / page).as_uri()}"}}
  - {{action: fill, target: {{label: Kullanıcı adı}}, value: demo}}
  - {{action: fill, target: {{label: Şifre}}, value: demo-only-pass}}
  - {{action: click, target: {{css: "#login-btn"}}}}
  - {last}
""", {})
        results = []
        with WebRunner(config, tmp_path, known, headless=not show) as runner:
            passed = run_test(case, runner, results.append)
            if show:
                runner.page.wait_for_timeout(3000)
            return passed, results, runner.learned

    welcome = "{action: assert_visible, target: {text: Hoş geldiniz}}"
    passed, results, learned = run("demo_login.html", {}, welcome)
    assert passed and not any(r.healed for r in results)

    passed, results, _ = run("demo_login_v2.html", {}, welcome)  # hatırlanan bilgi yoksa kalır
    assert not passed

    passed, results, _ = run("demo_login_v2.html", learned, welcome)
    assert passed and results[3].healed == 'button:text-is("Giriş")'

    old_button = '{action: assert_visible, target: {css: "#login-btn"}}'  # doğrulama iyileştirilmez
    passed, results, _ = run("demo_login_v2.html", learned, old_button)
    assert not passed and not results[-1].healed

