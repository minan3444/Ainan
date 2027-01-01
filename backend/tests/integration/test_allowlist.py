"""Arayüzden izinli sunucu ekleme ve dört entegrasyonun iki güvenli bağlantı yolu."""
import dataclasses

import pytest

from app.adapters.access import allowlist
from app.adapters.connectors import integrations
from app.adapters.ops.config import load_config
from app.adapters.access.vault import Vault
from app.api.main import create_app
from app.domain.policy import UrlPolicy

from test_platform import db  # noqa: F401  (fixtures)
from test_integrations import _client

LDAP = {"mode": "ldaps", "base_dn": "DC=kurum,DC=local", "bind_dn": "CN=svc,DC=kurum,DC=local",
        "admin_group": "CN=yonetici,DC=kurum,DC=local", "team_groups": "Kredi = CN=kredi,DC=kurum,DC=local"}


@pytest.fixture
def editable(db, tmp_path):  # noqa: F811
    config = dataclasses.replace(load_config(), allowlist_editable=True, integration_hosts=(), ldap=None,
                                 notify=None, policy=UrlPolicy(["127.0.0.1"], []))
    return create_app(db, tmp_path / "art", ["testserver"], config, Vault(tmp_path / "k"))


@pytest.mark.parametrize("text, host", [
    ("Test.Kurum.local", "test.kurum.local"), ("https://qa.kurum.local:8443/giris?x=1", "qa.kurum.local:8443"),
    ("10.1.2.3", "10.1.2.3")])
def test_address_is_normalized(text, host):
    assert allowlist.normalize(text) == host


@pytest.mark.parametrize("text", [
    "*", "*.kurum.local", "", "localhost", "127.0.0.1", "127.1", "2130706433", "0x7f.0.0.1", "169.254.169.254",
    "0.0.0.0", "metadata.google.internal", "http://ad:parola@site.com", "site.com\\..", "a b"])
def test_dangerous_addresses_are_refused(text):
    with pytest.raises(ValueError):
        allowlist.normalize(text)


def test_admin_adds_and_removes_and_policy_follows(editable):
    admin = _client(editable, "admin")
    assert admin.post("/api/allowlist", json={"kind": "test", "text": "test.kurum.local Kredi\nqa.kurum.local"}).json() == {"added": 2}
    listing = admin.get("/api/allowlist").json()
    assert listing["editable"]
    added = {i["host"]: i for i in listing["items"] if i["id"]}
    assert added["test.kurum.local"]["note"] == "Kredi" and added["test.kurum.local"]["added_by"] == "admin"
    refused = admin.post("/api/allowlist", json={"kind": "test", "text": "yeni.kurum.local\n*"})
    assert refused.status_code == 422
    assert len(admin.get("/api/allowlist").json()["items"]) == len(listing["items"])  # hiçbiri eklenmez
    assert admin.delete(f"/api/allowlist/{added['qa.kurum.local']['id']}").status_code == 200
    assert "qa.kurum.local" not in str(admin.get("/api/allowlist").json())


def test_live_policy_without_restart(db, tmp_path):  # noqa: F811
    config = dataclasses.replace(load_config(), allowlist_editable=True, policy=UrlPolicy([], []))
    live = integrations.apply_saved(db, config, Vault(tmp_path / "k"))
    assert not live.policy.allows("https://site.kurum.local/a")
    with db.begin() as session:
        allowlist.add(session, "admin", "test", "site.kurum.local")
    assert live.policy.allows("https://site.kurum.local/a")
    closed = integrations.apply_saved(db, dataclasses.replace(config, allowlist_editable=False), Vault(tmp_path / "k"))
    assert not closed.policy.allows("https://site.kurum.local/a")  # ayar kapalıysa kayıt dikkate alınmaz


def test_only_admin_and_only_when_enabled(editable, db, tmp_path):  # noqa: F811
    assert _client(editable, "designer").get("/api/allowlist").status_code == 403
    closed = create_app(db, tmp_path / "art2", ["testserver"],
                        dataclasses.replace(load_config(), allowlist_editable=False), Vault(tmp_path / "k"))
    assert _client(closed, "admin").post("/api/allowlist", json={"kind": "test", "text": "a.kurum.local"}).status_code == 403


def _allow(admin, *hosts):
    assert admin.post("/api/allowlist", json={"kind": "integration", "text": "\n".join(hosts)}).status_code == 201


def test_ldap_from_the_screen(editable):
    admin = _client(editable, "admin")
    body = {"url": "ldaps://dc1.kurum.local", "secret": "gizli-parola", "options": LDAP}
    assert admin.put("/api/integrations/ldap", json=body).status_code == 422  # sunucu izinli değil
    _allow(admin, "dc1.kurum.local")
    assert admin.put("/api/integrations/ldap", json={**body, "url": "ldap://dc1.kurum.local"}).status_code == 422
    assert admin.put("/api/integrations/ldap", json=body).status_code == 200
    shown = admin.get("/api/integrations").json()["ldap"]
    assert shown["has_secret"] and "gizli-parola" not in str(shown)
    # sunucu değişince kayıtlı parola yeni adrese gönderilmez
    _allow(admin, "dc2.kurum.local")
    moved = admin.put("/api/integrations/ldap", json={**body, "url": "ldaps://dc2.kurum.local", "secret": ""})
    assert moved.status_code == 422


def test_saved_ldap_and_smtp_become_settings(db, tmp_path):  # noqa: F811
    vault = Vault(tmp_path / "k")
    hosts = ("dc1.kurum.local", "smtp.kurum.local")
    with db.begin() as session:
        integrations.save(session, vault, hosts, "admin", "ldap", "ldap://dc1.kurum.local", "", "p1",
                          {**LDAP, "mode": "starttls"})
        integrations.save(session, vault, hosts, "admin", "smtp", "smtp.kurum.local", "", "p2",
                          {"mode": "ssl", "sender": "a@kurum.local", "to": "b@kurum.local, c@kurum.local", "user": "a"})
    config = dataclasses.replace(load_config(), integration_hosts=hosts, ldap=None, notify=None)
    live = integrations.apply_saved(db, config, vault)
    ldap, mail = live.current_ldap(), live.current_notify()
    assert ldap.start_tls and ldap.bind_password == "p1" and ldap.group_teams == {"CN=kredi,DC=kurum,DC=local": "Kredi"}
    assert ldap.group_roles == {"CN=yonetici,DC=kurum,DC=local": "admin"}
    assert (mail.port, mail.ssl, mail.password, len(mail.to)) == (465, True, "p2", 2)
    blocked = integrations.apply_saved(db, dataclasses.replace(config, integration_hosts=()), vault)
    assert blocked.current_ldap() is None and blocked.current_notify() is None


def test_jira_cloud_needs_email(db, tmp_path):  # noqa: F811
    with db.begin() as session, pytest.raises(ValueError, match="e-posta"):
        integrations.save(session, Vault(tmp_path / "k"), ("x.atlassian.net",), "admin", "jira",
                          "https://x.atlassian.net", "QA", "t", {"mode": "cloud"})
    with integrations._jira_client("https://x.atlassian.net", "t", {"mode": "cloud", "email": "a@b.co"}) as http:
        assert http.auth is not None and "Authorization" not in http.headers


def test_admin_edits_an_address(editable):
    admin = _client(editable, "admin")
    admin.post("/api/allowlist", json={"kind": "test", "text": "a.kurum.local\nb.kurum.local"})
    ids = {i["host"]: i["id"] for i in admin.get("/api/allowlist").json()["items"] if i["id"]}
    put = lambda host, kind="test", key=ids["a.kurum.local"]: admin.put(
        f"/api/allowlist/{key}", json={"kind": kind, "host": host, "note": " Kredi "}).status_code
    assert put("*") == 422 and put("localhost") == 422 and put("b.kurum.local") == 422  # aynı kurallar
    assert put("c.kurum.local", key=999999) == 404
    assert _client(editable, "designer").put(f"/api/allowlist/{ids['a.kurum.local']}",
                                             json={"kind": "test", "host": "x.local"}).status_code == 403
    assert put("https://Yeni.kurum.local/giris") == 200
    row = next(i for i in admin.get("/api/allowlist").json()["items"] if i["id"] == ids["a.kurum.local"])
    assert (row["host"], row["note"], row["added_by"]) == ("yeni.kurum.local", "Kredi", "admin")
