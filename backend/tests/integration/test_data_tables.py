"""Ortak veri tabloları, satır adı ve boş hücre denetimi."""
import pytest
from sqlalchemy import select

from app.adapters.ops.config import load_config
from app.adapters.ops.files import parse_test
from app.adapters.persistence import library, repository
from app.adapters.persistence.db import Run, Test
from app.adapters.running.worker import run_one
from app.domain.values import row_name
from test_platform import PASSWORD, app, client, db  # noqa: F401  (fixtures)

ROWS = [{"satir_adi": "giriş düğmesi", "dugme": "Giriş"}, {"satir_adi": "", "dugme": "Yok böyle düğme"}]
SOURCE = ('{"name": "tablolu", "data_table": "Düğmeler", "steps": [{"action": "goto", "url": "{{base_url}}"},'
          ' {"action": "assert_visible", "target": {"role": "button", "name": "{{dugme}}"}}]}')


def test_shared_table_runs_each_row_with_its_name(app, db, tmp_path):  # noqa: F811
    api = client(app, "designer")
    assert api.post("/api/tests", json={"source": SOURCE}).status_code == 422  # tablo yok
    table = api.post("/api/data-tables", json={"name": "Düğmeler", "rows": ROWS}).json()["id"]
    test_id = api.post("/api/tests", json={"source": SOURCE}).json()["id"]
    assert api.post("/api/runs", json={"test_id": test_id, "environment_id": 1}).status_code < 300
    # tablo sonradan değişse de kuyruktaki koşum girdiği satırla koşar
    changed = [{"dugme": "Başka"}]
    assert api.put(f"/api/data-tables/{table}", json={"name": "Düğmeler", "rows": changed}).status_code == 200
    config = load_config()
    config = config.__class__(**{**config.__dict__, "timeout_ms": 2000})
    while run_one(db, config, tmp_path / "art"):
        pass
    with db.begin() as session:
        runs = {str(row_name(r.data_row, r.data_label)): r.status for r in session.scalars(select(Run))}
    assert runs == {"1 · giriş düğmesi": "passed", "2": "failed"}, runs


def test_table_rules(app):  # noqa: F811
    api = client(app, "designer")
    body = {"name": "Düğmeler", "rows": ROWS}
    table = api.post("/api/data-tables", json=body).json()["id"]
    assert api.post("/api/data-tables", json=body).status_code == 422                    # aynı ad
    assert api.put(f"/api/data-tables/{table}", json={**body, "name": "x"}).status_code == 422
    for rows in ([{"a b": "1"}], [{"a": "1"}, {"b": "2"}], [{"base_url": "x"}], []):
        assert api.post("/api/data-tables", json={"name": "y", "rows": rows}).status_code == 422, rows
    both = SOURCE[:-1] + ', "data": [{"dugme": "a"}]}'
    assert api.post("/api/tests", json={"source": both}).status_code == 422
    test_id = api.post("/api/tests", json={"source": SOURCE}).json()["id"]
    refused = api.delete(f"/api/data-tables/{table}")
    assert refused.status_code == 422 and "1 test" in refused.json()["detail"]
    assert client(app, "viewer").delete(f"/api/data-tables/{table}").status_code == 403
    assert api.post("/api/tests/delete", json={"test_ids": [test_id]}).status_code == 200
    assert client(app, "runner").delete(f"/api/data-tables/{table}").status_code == 200
    assert api.get("/api/data-tables").json() == []


def test_blank_cell_or_blank_text_is_not_a_check():
    base = "name: t\nsteps:\n  - {action: assert_text, target: {text: a}, value: \"%s\"}\n"
    with pytest.raises(ValueError, match="2. veri satırında 'toplam' boş"):
        parse_test(base % "{{toplam}}" + "data:\n  - {toplam: '1'}\n  - {toplam: ' '}\n", {})
    with pytest.raises(ValueError, match="boş metinle"):
        parse_test(base % " ", {})
    parse_test(base % "Toplam {{toplam}}" + "data:\n  - {toplam: ''}\n", {})  # sabit yazı kaldı
    # "alan boş olmalı" gerçek bir kontroldür
    parse_test((base % "{{toplam}}").replace("assert_text", "assert_value") + "data:\n  - {toplam: ''}\n", {})
    target = ("name: t\nsteps:\n  - {action: assert_visible, target: {role: button, name: '{{dugme}}'}}\n"
              "data:\n  - {dugme: ''}\n")
    with pytest.raises(ValueError, match="'dugme' boş"):  # boş adlı hedef her düğmeyle eşleşirdi
        parse_test(target, {})
    with pytest.raises(ValueError, match="yalnız Ainan"):
        parse_test(base % "a" + "data_table: x\n", {})


def test_table_editor_cannot_approve_own_data(db):  # noqa: F811
    with db.begin() as session:
        library.save_table(session, "ayse", None, "Düğmeler", ROWS[:1])
        test_id = repository.save_test(session, SOURCE, "mehmet").id
    with db.begin() as session, pytest.raises(ValueError, match="en son siz"):
        repository.approve(session, "ayse", test_id, 1, "")
    with db.begin() as session:
        stamp = repository.content_stamp(session, session.get(Test, test_id))
        assert "Giriş" in repository.approve(session, "can", test_id, 1, stamp).versions[-1].approved_source
