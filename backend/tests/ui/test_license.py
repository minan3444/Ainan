"""Lisans imzası ve kapalı özelliğin API + menüde görünmemesi."""
import json
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest
from playwright.sync_api import expect

from app.adapters.access import license
from app.adapters.ops.config import load_config
from app.adapters.access.vault import Vault
from app.api.main import create_app
from app.cli import main
from test_platform import client, db  # noqa: F401  (fixtures)
from test_recording_ui import signed_in_browser


def test_only_signed_unexpired_license_opens_features(tmp_path):
    public = license.keygen(tmp_path)
    private = tmp_path / "license-private.key"
    file = tmp_path / "license.json"
    file.write_text(license.sign(private, "Örnek Banka", "pro", "2099-01-01"), encoding="utf-8")
    assert license.enabled([], file, public) == {"ai", "recording", "pipeline"}
    assert license.enabled(["ai"], file, public) == {"recording", "pipeline"}
    with pytest.raises(ValueError, match="süresi"):
        license.read(file, public, date(2100, 1, 1))
    data = json.loads(file.read_text(encoding="utf-8"))
    data["features"].append("mobile")  # elle eklenen özellik imzayı bozar
    file.write_text(json.dumps(data), encoding="utf-8")
    assert license.enabled([], file, public) == frozenset()
    assert license.enabled([], tmp_path / "yok.json", public) == frozenset()
    assert license.enabled([], None, "") == {"ai", "recording", "pipeline", "mobile"}  # anahtar yoksa aranmaz


def test_quick_cli_commands_run(tmp_path, capsys):
    """Hızlı komutlar uçtan uca açılır (eksik import gibi hatalar burada yakalanır)."""
    assert main(["license"]) == 0 and main(["plugins"]) == 0
    assert main(["license", "keygen", "--folder", str(tmp_path)]) == 0
    assert main(["license", "sign", "--key", str(tmp_path / "license-private.key"),
                 "--customer", "Örnek", "--package", "core", "--expires", "2099-01-01"]) == 0
    assert '"package": "core"' in capsys.readouterr().out


def test_health_needs_no_login(db, tmp_path):  # noqa: F811
    app = create_app(db, tmp_path / "art", ["testserver"], load_config(), Vault(tmp_path / "k"))
    assert client(app).get("/health").json() == {"status": "ok"}


def test_regulated_example_config_is_strict():
    strict = load_config(Path(__file__).parents[3] / "deploy/tap.regulated.yaml")
    assert strict.four_eyes and not strict.healing and strict.retention_days == 90
    assert not strict.policy.allows("https://ornek.com")


def test_disabled_feature_is_refused_and_hidden(db, tmp_path):  # noqa: F811
    config = replace(load_config(), features=frozenset({"recording"}))
    app = create_app(db, tmp_path / "art", ["testserver"], config, Vault(tmp_path / "k"))
    admin = client(app, "admin")
    assert admin.get("/api/settings/ai").status_code == 403
    assert admin.get("/api/proposals").status_code == 403
    assert admin.get("/api/devices").status_code == 403
    assert admin.get("/api/tests").status_code == 200  # temel ürün açık
    with signed_in_browser(app) as page:
        expect(page.get_by_role("link", name="Testler")).to_be_visible()
        expect(page.get_by_role("link", name="Öneriler")).to_have_count(0)
        expect(page.get_by_role("link", name="Cihazlar")).to_have_count(0)
