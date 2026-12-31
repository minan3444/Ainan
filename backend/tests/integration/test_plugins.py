import shutil

from app.adapters.connectors import plugins
from app.adapters.ops.config import ROOT, load_config
from app.adapters.running.worker import run_one
from test_platform import SOURCE, app, client, db  # noqa: F401  (fixtures)
from tap_sdk import RunFinished


def make(folder, name, code, api="1"):
    target = folder / name
    target.mkdir()
    (target / "plugin.yaml").write_text(f'name: {name}\ncore_api: "{api}"\n', encoding="utf-8")
    (target / "main.py").write_text(code, encoding="utf-8")
    return plugins.digest(target)


GOOD = "seen = []\ndef register(r):\n    r.on_run_finished(seen.append)\n"


def test_only_pinned_working_plugins_load(tmp_path):
    good = make(tmp_path, "iyi", GOOD)
    allowed = {"iyi": good, "bozuk": make(tmp_path, "bozuk", "def register(r):\n    raise OSError\n"),
               "eski": make(tmp_path, "eski", GOOD, api="0"), "degisen": good,
               "yok": "x", "../iyi": good}
    make(tmp_path, "degisen", GOOD + "# sonradan değişti\n")
    make(tmp_path, "izinsiz", "raise SystemExit('çalışmamalı')\n")
    registry = plugins.load(tmp_path, allowed)
    assert len(registry.run_listeners) == 1
    assert plugins.load(tmp_path, {}).run_listeners == []


def test_listener_errors_do_not_stop_others(tmp_path):
    registry, seen = plugins.load(tmp_path, {}), []
    registry.on_run_finished(lambda e: 1 / 0)
    registry.on_run_finished(seen.append)
    plugins.run_finished(registry, RunFinished("1", "t", "passed", None))
    assert len(seen) == 1


def test_example_plugin_is_told_about_runs(app, db, tmp_path):  # noqa: F811
    shutil.copytree(ROOT / "plugins" / "kalan_bildirimi", tmp_path / "plugins" / "kalan_bildirimi")
    registry = plugins.load(tmp_path / "plugins", {
        "kalan_bildirimi": plugins.digest(tmp_path / "plugins" / "kalan_bildirimi")})
    admin = client(app, "admin")
    test = admin.post("/api/tests", json={"source": SOURCE.replace("Hoş geldiniz", "Yok")}).json()
    admin.post("/api/runs", json={"test_id": test["id"], "environment_id": 1})
    assert run_one(db, load_config(), tmp_path / "art", registry)
    assert "failed" in (tmp_path / "logs" / "kalanlar.txt").read_text(encoding="utf-8")
