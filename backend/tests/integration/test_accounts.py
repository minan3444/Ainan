"""Test kullanıcısı havuzu: paralel koşum aynı kullanıcıyı alamaz, parola hiçbir yerde görünmez."""
from dataclasses import replace

import pytest

from app.adapters.persistence import repository
from app.adapters.running.execution import execute
from app.adapters.ops.config import load_config
from app.domain.values import Secrets
from test_platform import PASSWORD, SOURCE, app, client, db  # noqa: F401  (fixtures)

POOL = {"musteri": (("test01", "p1"), ("test02", "p2"))}


def test_parallel_runs_get_different_users_and_wait_when_full(db):  # noqa: F811
    with db.begin() as session:
        test = repository.save_test(session, SOURCE + "account: musteri\n", "t").id
        plain = repository.save_test(session, SOURCE.replace("name: ", "name: b ", 1), "t").id
        for wanted in (test, test, test, plain):
            repository.enqueue(session, wanted, 1, "t")
    taken = []
    for _ in range(4):
        with db.begin() as session:
            run = repository.claim_next(session, accounts=POOL)
            taken.append(run and (run.account, run.id, repository.account_of(run, POOL)))
    # üçüncü havuz koşumu bekler, havuzsuz koşum onun yüzünden tıkanmaz
    assert [t[0] for t in taken[:3]] == ["test01", "test02", None] and taken[3] is None
    assert taken[0][2] == {"user": "test01", "password": "p1"} and taken[2][2] is None
    with db.begin() as session:
        session.get(repository.Run, taken[0][1]).status = "passed"
    with db.begin() as session:
        assert repository.claim_next(session, accounts=POOL).account == "test01"


def test_password_is_bound_to_its_own_secret_rules():
    secrets = Secrets({"p1": ["banka.test"]}, {"TAP_SECRET_P1": "gizli-1"}).alias("account", "p1")
    assert secrets.resolve("{{secret:account}}", "banka.test") == ("gizli-1", True)
    with pytest.raises(PermissionError):
        secrets.resolve("{{secret:account}}", "baska.test")


def test_unknown_pool_is_an_error(tmp_path):
    job = {"source": SOURCE + "account: yok\n", "variables": {"base_url": "http://x.test"}, "blocks": {},
           "row": 0, "known": {}, "account": None}
    status, error, *_ = execute(job, replace(load_config(), accounts={}), tmp_path, lambda r: None)
    assert status == "error" and "havuzu" in error


def test_remember_me_follows_admin_setting(app):  # noqa: F811
    admin, visitor = client(app, "admin"), client(app)
    sign_in = lambda remember: visitor.post(
        "/api/login", json={"username": "admin", "password": PASSWORD, "remember": remember}).headers["set-cookie"]
    assert visitor.get("/api/login-options").json() == {"remember": True}
    assert "Max-Age=28800" in sign_in(True) and "Max-Age" not in sign_in(False)
    assert client(app, "designer").put("/api/login-options", json={"remember": False}).status_code == 403
    assert admin.put("/api/login-options", json={"remember": False}).status_code == 200
    assert visitor.get("/api/login-options").json() == {"remember": False}
    assert "Max-Age" not in sign_in(True)  # kapalıyken istek gelse de kalıcı çerez verilmez
