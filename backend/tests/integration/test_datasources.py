"""Veritabanından değer alma: sorgu kuralları, tutar karşılaştırma, yetkiler, koşum ve ajan."""
from decimal import Decimal

import pytest
from sqlalchemy import create_engine

from app.adapters.connectors import sqlsource
from app.adapters.ops.config import load_config
from app.adapters.ops.files import parse_test
from app.adapters.persistence import datasources
from app.adapters.running import agent as agent_client
from app.adapters.access.vault import Vault
from app.adapters.running.worker import run_one
from app.application.run_test import run_test
from app.domain.data_checks import amount, check_read_only, expected_amount
from app.domain.model import StepResult
from test_agents import register, remote
from test_run import ROOT
from test_platform import app, client, db  # noqa: F401  (fixtures)

PAGE = """<!doctype html><meta charset="utf-8"><p id="bakiye">1.692,67 TL</p><p id="eksi">-$2300.00</p>
<label>Hesap <input id="hesap"></label><p id="yazilan"></p>
<script>hesap.oninput = () => yazilan.textContent = hesap.value</script>"""


@pytest.mark.parametrize("sql", [
    "SELECT bakiye FROM hesap WHERE no = '1'", "  with x as (select 1 a) select a from x;",
    "SELECT 'update; delete' AS metin -- drop", "SELECT [update] FROM t /* insert */"])
def test_read_queries_are_accepted(sql):
    check_read_only(sql)


@pytest.mark.parametrize("sql", [
    "UPDATE hesap SET bakiye = 0", "DELETE FROM hesap", "SELECT 1; DROP TABLE hesap", "SELECT 1 DELETE FROM hesap",
    "SELECT * INTO kopya FROM hesap", "EXEC sp_who", "with x as (select 1) delete from hesap",
    "SELECT 1 WAITFOR DELAY '00:01'", "-- SELECT\nTRUNCATE TABLE hesap",
    # sunucunun başka okuduğu yazımlarla denetimi atlatma
    "SELECT ARRAY[']']; COMMIT; DELETE FROM t; SELECT '1'", "SELECT $$'$$; COMMIT; DELETE FROM t; SELECT '1'",
    "SELECT 1 /* /* */ ' */ DELETE FROM t -- '", "SELECT 1 AS [a]]'] DELETE FROM t --'",
    "SELECT 1DELETE FROM t COMMIT", "SELECT 1 COMMIT", "SELECT E'\\'; DELETE FROM t --'", "SELECT 1 -- x\rDELETE FROM t"])
def test_writing_queries_are_refused(sql):
    with pytest.raises(ValueError):
        check_read_only(sql)


@pytest.mark.parametrize("shown, value", [
    ("1.692,67 TL", "1692.67"), ("$1,692.67", "1692.67"), ("-$2300.00", "-2300"), ("(45,00)", "-45"),
    ("1.692", "1692"), ("0,125", "0.125"), ("1.234.567", "1234567"), ("2 500,5 ₺", "2500.5"), ("12,5-", "-12.5"),
    ("Bakiye (TL): 100,00", "100"), ("E-Hesap bakiyesi: 100,00", "100"), ("–100,00", "-100")])
def test_amounts_are_read_in_both_notations(shown, value):
    assert amount(shown) == Decimal(value)
    assert expected_amount("1692.67") == Decimal("1692.67")  # veritabanı sayısı: nokta ondalıktır
    assert expected_amount("1.000") == 1000                  # elle yazılan


@pytest.mark.parametrize("shown", ["", "yok", "12345 nolu hesap: 100 TL", "1.23.45", "12,34,56"])
def test_unclear_amounts_are_refused(shown):
    with pytest.raises(ValueError):
        amount(shown)


def case(steps: str) -> str:
    return "name: db\nsteps:\n" + steps


QUERY = '  - {action: db_value, source: Kredi, value: "SELECT bakiye FROM hesap WHERE no = 1", save_as: bakiye}\n'
USE = '  - {action: assert_number, target: {css: "#bakiye"}, value: "{{bakiye}}"}\n'


def test_saved_value_is_kept_for_the_run_and_must_come_first():
    steps = parse_test(case(QUERY + USE), {}).steps
    assert steps[1].value == "{{bakiye}}"
    for broken in (USE + QUERY,  # önce kullanılmış
                   QUERY + '  - {action: assert_title, value: "{{bakiye}}"}\n',  # açıklamaya sızardı
                   QUERY + '  - {action: click, target: {text: "{{bakiye}}"}}\n',
                   QUERY.replace("SELECT bakiye", "DELETE"), QUERY.replace("source: Kredi, ", ""),
                   '  - {action: click, target: {text: a}, source: Kredi}\n'):
        with pytest.raises(ValueError):
            parse_test(case(broken), {})


@pytest.fixture
def bank(tmp_path, monkeypatch):
    """Gerçek sunucu yerine geçici bir SQLite dosyası."""
    path = f"sqlite:///{(tmp_path / 'banka.db').as_posix()}"
    setup = create_engine(path)
    with setup.begin() as connection:
        connection.exec_driver_sql("CREATE TABLE hesap (no INTEGER, bakiye TEXT, ad TEXT)")
        connection.exec_driver_sql("INSERT INTO hesap VALUES (1, '1692.67', 'gizli-musteri-adi'), (2, '5', 'b')")
    setup.dispose()
    seen = []

    def engine_for(kind, host, port, database, username, password, verify):
        seen.append((username, password))
        return create_engine(path)

    monkeypatch.setattr(sqlsource, "engine_for", engine_for)
    return seen


def connect(admin, teams=None):
    account = admin.post("/api/data-sources/accounts",
                         json={"name": "okuyucu", "username": "ro_user", "password": "db-parolasi-123"}).json()["id"]
    reply = admin.post("/api/data-sources/connections", json={
        "name": "Kredi", "kind": "mssql", "host": "dbtest", "database": "kredi", "account_id": account, "teams": teams})
    assert reply.status_code == 201, reply.text
    return account, reply.json()["id"]


def test_only_admin_manages_and_the_password_is_never_returned(app, bank):  # noqa: F811
    admin, designer = client(app, "admin"), client(app, "designer")
    account, connection = connect(admin)
    shown = admin.get("/api/data-sources").text
    assert "db-parolasi-123" not in shown and "ro_user" in shown
    assert designer.get("/api/data-sources").status_code == 403
    assert designer.post("/api/data-sources/accounts", json={"name": "x", "username": "y", "password": "z"}).status_code == 403
    assert designer.get("/api/data-sources/names").json() == ["Kredi"]
    assert client(app, "viewer").get("/api/data-sources/names").status_code == 403
    assert admin.post(f"/api/data-sources/connections/{connection}/test").status_code == 200
    assert bank[-1] == ("ro_user", "db-parolasi-123")
    # boş parola: değişmez; kullanılan kullanıcı silinemez; bağlantı metnine ek ayar sokulamaz
    assert admin.put(f"/api/data-sources/accounts/{account}", json={"name": "okuyucu", "username": "ro2"}).status_code == 200
    admin.post(f"/api/data-sources/connections/{connection}/test")
    assert bank[-1] == ("ro2", "db-parolasi-123")
    assert admin.delete(f"/api/data-sources/accounts/{account}").status_code == 422
    bad = {"name": "k", "kind": "mssql", "host": "x;Trusted_Connection=yes", "database": "d"}
    assert admin.post("/api/data-sources/connections", json=bad).status_code == 422
    assert admin.delete(f"/api/data-sources/connections/{connection}").status_code == 200
    assert admin.delete(f"/api/data-sources/accounts/{account}").status_code == 200


def test_a_team_cannot_use_another_teams_connection(app, db, tmp_path, bank):  # noqa: F811
    admin = client(app, "admin")
    other = admin.post("/api/teams", json={"name": "Kartlar"}).json()["id"]
    connect(admin, teams=[other])
    with pytest.raises(ValueError, match="bu ekibe açık değil"):
        datasources.query(db, Vault(tmp_path / "k"), 1, "Kredi", "SELECT 1")
    assert datasources.query(db, Vault(tmp_path / "k"), other, "Kredi", "SELECT 1") == "1"


@pytest.mark.parametrize("sql, message", [
    ("SELECT bakiye FROM hesap WHERE no = 9", "kayıt bulamadı"), ("SELECT bakiye FROM hesap", "tek satır"),
    ("SELECT bakiye, ad FROM hesap WHERE no = 1", "tek sütun"), ("SELECT yok FROM hesap", "sorgu çalışmadı")])
def test_a_query_must_return_exactly_one_value(bank, sql, message):
    with pytest.raises(ValueError, match=message):
        sqlsource.fetch_value(sqlsource.engine_for("mssql", "h", None, "d", "", "", True), sql)


def web_case(tmp_path, extra=""):
    """Koşulacak senaryo; sayfa dosya olarak izinli klasörde durmalı."""
    page = ROOT / "backend/tests/fixtures/_db_sayfa.html"
    page.write_text(PAGE, encoding="utf-8")
    name = "SELECT ad FROM hesap WHERE no = 1"
    return page, case(
        f'  - {{action: goto, url: "{page.resolve().as_uri()}"}}\n' + QUERY + USE +
        f'  - {{action: db_value, source: Kredi, value: "{name}", save_as: ad}}\n'
        '  - {action: fill, target: {label: Hesap}, value: "{{ad}}"}\n'
        '  - {action: assert_text, target: {css: "#yazilan"}, value: "{{ad}}"}\n' + extra)


def test_run_reads_from_the_database_and_never_stores_the_value(app, db, tmp_path, bank):  # noqa: F811
    admin = client(app, "admin")
    connect(admin)
    page, source = web_case(tmp_path, '  - {action: assert_number, target: {css: "#eksi"}, value: "{{bakiye}}"}\n')
    try:
        test_id = admin.post("/api/tests", json={"source": source}).json()["id"]
        job = admin.post("/api/runs", json={"test_id": test_id, "environment_id": 1}).json()["id"]
        config = load_config()
        object.__setattr__(config, "timeout_ms", 3000)
        assert run_one(db, config, tmp_path / "art", vault=Vault(tmp_path / "k"))
        detail = admin.get(f"/api/runs/{job}").json()
    finally:
        page.unlink()
    assert [s["passed"] for s in detail["steps"]] == [True] * 6 + [False], detail
    assert detail["steps"][6]["error"] == "ekrandaki tutar beklenenle aynı değil"
    assert detail["steps"][1]["description"] == "db_value Kredi → bakiye"
    stored = str([{k: s[k] for k in ("description", "error") if k in s} for s in detail["steps"]])
    assert "gizli-musteri-adi" not in stored and "1692.67" not in stored


def test_agent_asks_the_server_for_the_value_by_step_number(app, db, tmp_path, bank):  # noqa: F811
    admin = client(app, "admin")
    connect(admin)
    machine = register(admin, "vm1")
    page, source = web_case(tmp_path)
    try:
        test_id = admin.post("/api/tests", json={"source": source}).json()["id"]
        job = admin.post("/api/runs", json={"test_id": test_id, "environment_id": 1, "target": "vm1"}).json()["id"]
        api = remote(app, machine["token"])
        assert agent_client.run_next(api, load_config(), tmp_path / "agent")
        assert admin.get(f"/api/runs/{job}").json()["status"] == "passed"
        # ajan yalnız süren işinin sorgu adımını isteyebilir
        admin.post("/api/runs", json={"test_id": test_id, "environment_id": 1, "target": "vm1"})
        taken = api.post("/api/agent/poll").json()["job"]["id"]
        sql = "SELECT bakiye FROM hesap WHERE no = 1"
        ask = lambda number, value=sql: api.post(f"/api/agent/jobs/{taken}/query",
                                                 json={"number": number, "source": "Kredi", "value": value})
        assert ask(2, "SELECT 1").status_code == 422             # başka sorgu çalıştırılamaz
        assert ask(2).json() == {"value": "1692.67"}
        assert ask(3).status_code == 422 and ask(99).status_code == 422
        body = {"number": 2, "source": "Kredi", "value": sql}
        assert api.post(f"/api/agent/jobs/{job}/query", json=body).status_code == 404
    finally:
        page.unlink()


class FakeRunner:
    def __init__(self):
        self.values = []

    def execute(self, number, step):
        self.values.append(step.value)
        return StepResult(number=number, description=step.action, passed=step.value != "bozuk",
                          evidence="konsol: GIZLI-123", error=None if step.value != "bozuk" else "x")


def test_saved_values_never_reach_evidence_and_unsafe_ones_are_refused():
    source = case(QUERY + '  - {action: fill, target: {label: a}, value: "{{bakiye}}"}\n'
                  '  - {action: assert_visible, target: {text: a}}\n'
                  'teardown:\n  - {action: fill, target: {label: a}, value: "eski {{bakiye}}"}\n')
    for answer in ("", "  ", "{{secret:password}}"):
        runner, results = FakeRunner(), []
        assert not run_test(parse_test(source, {}), runner, results.append, lambda n, s: answer)
        assert runner.values == [], answer  # sayfaya ne boş değer ne {{ad}} yazılır (temizlik dahil)
        assert [r.passed for r in results] == [False, False]
    runner, results = FakeRunner(), []
    assert run_test(parse_test(source, {}), runner, results.append, lambda n, s: "GIZLI-123")
    assert runner.values[0] == "GIZLI-123" and "GIZLI-123" not in str(results)


def test_query_name_must_not_hide_a_variable_or_data_column():
    with pytest.raises(ValueError, match="adını değiştirin"):
        parse_test(case(QUERY + USE), {"bakiye": "5"})
    with pytest.raises(ValueError, match="adını değiştirin"):
        parse_test(case(QUERY + USE) + "data:\n  - {bakiye: '5'}\n", {})
