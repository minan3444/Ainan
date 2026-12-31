"""LDAP girişi: sahte dizin sunucusu (ldap3 MOCK_SYNC) ile; gerçek sunucu gerekmez."""
import dataclasses

import pytest
from ldap3 import MOCK_SYNC, Connection, Server

from app.adapters.access import directory, security
from app.adapters.access.directory import DirectorySettings
from app.adapters.ops.config import load_config
from app.adapters.access.vault import Vault
from app.adapters.running.worker import recheck_directory
from app.api.main import create_app
from test_platform import PASSWORD, client, db  # noqa: F401  (db fixture)

REAL_CONNECT = directory._connect
BASE = "ou=kisiler,dc=kurum"
SERVICE = f"cn=servis,{BASE}"
ALI = f"cn=ali,{BASE}"
SETTINGS = DirectorySettings(
    url="ldaps://fake", base_dn=BASE, bind_dn=SERVICE, bind_password="test-service-pass",
    group_roles={"cn=testciler,dc=kurum": "designer", "cn=yonetim,dc=kurum": "admin"},
    group_teams={"cn=testciler,dc=kurum": "Varsayılan"})


@pytest.fixture
def people(monkeypatch):
    entries = {
        SERVICE: {"userPassword": "test-service-pass", "sAMAccountName": "servis"},
        ALI: {"userPassword": "test-ali-pass", "sAMAccountName": "ali",
              "memberOf": ["CN=Testciler,DC=kurum"]},
        f"cn=misafir,{BASE}": {"userPassword": "test-guest-pass", "sAMAccountName": "misafir"},
        f"cn=viewer,{BASE}": {"userPassword": "test-other-pass", "sAMAccountName": "viewer",
                              "memberOf": ["cn=yonetim,dc=kurum"]},
    }

    def open_as(dn, password):
        server = Server("fake")  # her bağlantıda güncel kayıtlar
        connection = Connection(server, user=dn, password=password, client_strategy=MOCK_SYNC)
        for name, attributes in entries.items():
            connection.strategy.add_entry(name, dict(attributes))
        return connection if connection.bind() else None

    monkeypatch.setattr(directory, "_connect", lambda settings: open_as)
    return entries


@pytest.fixture
def app(db, tmp_path, people):  # noqa: F811
    config = dataclasses.replace(load_config(), ldap=SETTINGS)
    return create_app(db, tmp_path / "art", ["testserver"], config, Vault(tmp_path / "k"))


def login(app, username, password):
    api = client(app)
    return api, api.post("/api/login", json={"username": username, "password": password})


def test_role_and_team_come_from_groups(app):
    api, reply = login(app, "Ali", "test-ali-pass")
    assert reply.status_code == 200
    me = api.get("/api/me").json()
    assert (me["username"], me["role"]) == ("ali", "designer")
    assert [t["name"] for t in me["teams"]] == ["Varsayılan"]
    change = {"old": "test-ali-pass", "new": "another-test-password"}
    assert api.post("/api/password", json=change).status_code == 422  # parola LDAP'ta değişir


@pytest.mark.parametrize("username, password", [
    ("ali", "yanlis-parola"),
    ("ali", ""),                       # boş parola: anonim bağlantı sayılmamalı
    ("misafir", "test-guest-pass"),    # yetkili grubu yok
    ("yok", "x-test-pass"),
    ("*", "test-ali-pass"),            # filtre enjeksiyonu
])
def test_rejected(app, username, password):
    assert login(app, username, password)[1].status_code == 401


def test_removed_group_removes_access(app, people):
    assert login(app, "ali", "test-ali-pass")[1].status_code == 200
    people[ALI]["memberOf"] = []
    assert login(app, "ali", "test-ali-pass")[1].status_code == 401


def test_local_account_wins_and_disabled_stays_out(app, db):  # noqa: F811
    api, reply = login(app, "viewer", PASSWORD)          # yerel "viewer" LDAP'takini gölgeler
    assert reply.status_code == 200 and api.get("/api/me").json()["role"] == "viewer"
    assert login(app, "viewer", "test-other-pass")[1].status_code == 401
    login(app, "ali", "test-ali-pass")
    admin, _ = login(app, "admin", PASSWORD)
    ali = next(u for u in admin.get("/api/users").json() if u["username"] == "ali")
    assert ali["source"] == "ldap"
    other = "viewer" if ali["role"] != "viewer" else "runner"
    assert admin.put(f"/api/users/{ali['id']}", json={"role": other, "active": True}).status_code == 422
    body = {"role": ali["role"], "active": False}
    assert admin.put(f"/api/users/{ali['id']}", json=body).status_code == 200
    assert login(app, "ali", "test-ali-pass")[1].status_code == 401


def test_plain_ldap_and_missing_service_password_are_refused(monkeypatch):
    with pytest.raises(ValueError, match="ldaps"):
        directory._connect(dataclasses.replace(SETTINGS, url="ldap://x"))
    empty = dataclasses.replace(SETTINGS, bind_password="")
    assert directory.authenticate(empty, "ali", "x", security.ROLES) is None


def test_disabled_account_and_revoked_sessions(app, db, people):  # noqa: F811
    config = dataclasses.replace(load_config(), ldap=SETTINGS)
    api, _ = login(app, "ali", "test-ali-pass")
    recheck_directory(db, config)
    assert api.get("/api/me").status_code == 200          # değişiklik yok: oturum sürer
    people[ALI]["userAccountControl"] = 514               # AD'de hesap kapatıldı
    assert login(app, "ali", "test-ali-pass")[1].status_code == 401
    recheck_directory(db, config)
    assert api.get("/api/me").status_code == 401


def test_outage_does_not_revoke_sessions(app, db, monkeypatch):  # noqa: F811
    api, _ = login(app, "ali", "test-ali-pass")
    monkeypatch.setattr(directory, "_connect", lambda settings: lambda dn, password: None)
    recheck_directory(db, dataclasses.replace(load_config(), ldap=SETTINGS))
    assert api.get("/api/me").status_code == 200


def test_nested_group_is_asked_with_the_ad_rule():
    asked = []

    class Entry:
        entry_dn = ALI
        entry_attributes_as_dict = {"memberOf": []}

    class Service:
        entries = []

        def search(self, base, query, attributes):
            asked.append(query)
            nested = directory.IN_CHAIN in query
            self.entries = [Entry()] if not nested or "testciler" in query else []

    settings = dataclasses.replace(SETTINGS, nested_groups=True)
    found = directory.lookup(settings, "ali", security.ROLES, lambda dn, password: Service())
    assert found[1].role == "designer" and any(directory.IN_CHAIN in q for q in asked)


def test_backup_servers_must_all_be_encrypted():
    with pytest.raises(ValueError, match="ldaps"):
        REAL_CONNECT(dataclasses.replace(SETTINGS, url=("ldaps://a", "ldap://b")))
    assert REAL_CONNECT(dataclasses.replace(SETTINGS, url=("ldaps://a", "ldaps://b")))


def test_login_attempts_are_limited(app):
    codes = [login(app, "yok", "x-test-pass")[1].status_code for _ in range(11)]
    assert codes[:10] == [401] * 10 and codes[10] == 429
    assert login(app, "ali", "test-ali-pass")[1].status_code == 200  # başkası etkilenmez
