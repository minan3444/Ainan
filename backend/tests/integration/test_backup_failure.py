"""Yedek / geri yükleme, hata nedeni önerisi ve taslak denetimi."""
import sqlite3
import zipfile
from contextlib import closing

import pytest
from sqlalchemy.engine import URL

from app.adapters.ops import backup
from app.application.generate import _parse
from app.domain.failure import likely_cause


def _project(root):
    (root / "data").mkdir(parents=True)
    with closing(sqlite3.connect(root / "data" / "tap.db")) as db, db:
        db.execute("create table t (v text)")
        db.execute("insert into t values ('ilk')")
    (root / "data" / "master.key").write_bytes(b"anahtar")
    (root / "artifacts" / "run1").mkdir(parents=True)
    (root / "artifacts" / "run1" / "1.png").write_bytes(b"png")
    return URL.create("sqlite", database=(root / "data" / "tap.db").as_posix())


def test_backup_and_restore_round_trip_without_the_key(tmp_path):
    url = _project(tmp_path / "eski")
    saved = backup.create(tmp_path / "eski", url, tmp_path / "yedek")
    assert "master.key" not in zipfile.ZipFile(saved).namelist()

    new = tmp_path / "yeni"
    target = URL.create("sqlite", database=(new / "data" / "tap.db").as_posix())
    assert backup.restore(new, target, saved) == 2
    with closing(sqlite3.connect(target.database)) as db:
        assert db.execute("select v from t").fetchone() == ("ilk",)
    assert (new / "artifacts" / "run1" / "1.png").read_bytes() == b"png"

    with pytest.raises(ValueError, match="--force"):
        backup.restore(new, target, saved)
    backup.restore(new, target, saved, force=True)
    assert list((new / "data").glob("tap.db.*.eski"))  # eski veritabanı silinmez


def test_key_is_included_only_on_request(tmp_path):
    url = _project(tmp_path)
    saved = backup.create(tmp_path, url, tmp_path / "y", with_key=True)
    assert "master.key" in zipfile.ZipFile(saved).namelist()


def test_restore_refuses_paths_outside_the_project(tmp_path):
    bad = tmp_path / "kotu.zip"
    with zipfile.ZipFile(bad, "w") as archive:
        archive.writestr("artifacts/../../disari.txt", "x")
    with pytest.raises(ValueError, match="geçersiz yol"):
        backup.restore(tmp_path / "p", URL.create("sqlite", database="x.db"), bad)
    assert not (tmp_path / "disari.txt").exists()


@pytest.mark.parametrize("status, errors, tries, expected", [
    ("passed", [], 1, ""),
    ("passed", [], 2, "Kararsız"),
    ("failed", ["Locator expected to be visible"], 1, "Öğe bulunamadı"),
    ("failed", ["Page.goto: net::ERR_NAME_NOT_RESOLVED"], 1, "Ortam"),
    ("failed", ["Locator expected to contain text"], 1, "Beklenen sonuç"),
    ("failed", ["Error: strict mode violation: resolved to 3 elements"], 1, "Seçici"),
    ("error", ["'parola' sırrı tanımlı değil"], 1, "Test verisi"),
    ("failed", ["bilinmeyen bir şey"], 1, "Belirlenemedi"),
    ("queued", [], 1, ""),
])
def test_likely_cause(status, errors, tries, expected):
    result = likely_cause(status, errors, tries)
    assert result.startswith(expected) if expected else result == ""


def test_draft_with_a_nameless_role_is_rejected():
    reply = ('{"name": "x", "steps": [{"action": "goto", "url": "{{base_url}}"},'
             '{"action": "assert_visible", "target": {"role": "button"}}]}')
    with pytest.raises(ValueError, match="name zorunlu"):
        _parse(reply, "bir şey")
