import json

import pytest

from app.adapters.ops.config import load_config
from app.adapters.ops.files import parse_test
from app.adapters.ops.logs import log, register_secret, run_id, setup_logging
from app.domain.values import Secrets, render
from test_run import ROOT, run

FIXTURE = (ROOT / "backend/tests/fixtures/demo_login.html").as_uri()
SECRET_VALUE = "demo-only-pass"
TEST = """
name: sırlı giriş
steps:
  - {action: goto, url: "{{base}}"}
  - {action: fill, target: {label: "Kullanıcı adı"}, value: demo}
  - {action: fill, target: {label: "Şifre"}, value: "{{secret:demo_password}}"}
  - {action: click, target: {role: button, name: Giriş}}
  - {action: assert_text, target: {text: Hoş}, value: geldiniz}
teardown:
  - {action: goto, url: "{{base}}"}
"""


def secrets(sites):
    return Secrets({"demo_password": sites}, {"TAP_SECRET_DEMO_PASSWORD": SECRET_VALUE})


def test_variables_are_replaced_and_secrets_kept():
    assert render({"a": ["{{x}}/y", "{{secret:s}}"]}, {"x": "1"}) == {"a": ["1/y", "{{secret:s}}"]}
    with pytest.raises(ValueError, match="tanımsız"):
        render("{{yok}}", {})


def test_secret_only_opens_on_bound_site():
    assert secrets(["app.test"]).resolve("{{secret:demo_password}}", "app.test:443") == (SECRET_VALUE, True)
    for site in ("evil.test", "app.test.evil", "file"):
        with pytest.raises(PermissionError):
            secrets(["app.test"]).resolve("{{secret:demo_password}}", site)


@pytest.mark.parametrize("step", [
    '{action: goto, url: "http://x.test/{{secret:s}}"}',
    '{action: assert_text, target: {text: a}, value: "{{secret:s}}"}',
])
def test_secret_is_rejected_outside_fill(step):
    with pytest.raises(ValueError, match="sır yalnızca"):
        parse_test(f"name: n\nsteps:\n  - {step}\n  - {{action: assert_visible, target: {{text: a}}}}", {})


def test_secret_login_and_teardown(tmp_path):
    test = parse_test(TEST, {"base": FIXTURE})
    passed, results, _ = run(test, tmp_path, secrets=secrets(["file"]))
    assert passed and len(results) == 6


def test_unbound_secret_fails_but_teardown_runs(tmp_path):
    setup_logging(tmp_path)
    passed, results, _ = run(parse_test(TEST, {"base": FIXTURE}), tmp_path, secrets=secrets([]))
    assert not passed
    assert [r.number for r in results] == [1, 2, 3, 6]
    assert SECRET_VALUE not in (tmp_path / "tap.jsonl").read_text(encoding="utf-8")


def test_log_is_json_with_run_id_and_masking(tmp_path):
    setup_logging(tmp_path)
    register_secret("cok-gizli-deger")
    token = run_id.set("abc")
    log.info("olay", extra={"data": {"note": "x cok-gizli-deger y", "password": "p",
                                     "nested": [{"api_token": "t"}]}})
    run_id.reset(token)
    entry = json.loads((tmp_path / "tap.jsonl").read_text(encoding="utf-8"))
    assert entry["event"] == "olay" and entry["run_id"] == "abc" and entry["level"] == "INFO"
    assert entry["note"] == "x *** y" and entry["password"] == "***"
    assert entry["nested"] == [{"api_token": "***"}]


def test_project_config_loads():
    assert load_config().variables == {}
