"""Uygulama ayarı (config/tap.yaml)."""
import os
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path

from app.adapters.access import license
from app.adapters.access.directory import DirectorySettings
from app.adapters.connectors.notify_settings import NotifySettings
from app.adapters.connectors.notify_settings import parse as parse_notify
from app.adapters.ops.files import load_yaml
from app.adapters.running.devices import Device
from app.adapters.running.devices import parse as parse_devices
from app.domain.features import FEATURES
from app.domain.policy import UrlPolicy
from app.domain.values import Secrets

ROOT = Path(__file__).resolve().parents[4]


@dataclass(frozen=True)
class Config:
    policy: UrlPolicy
    secrets: Secrets
    variables: dict[str, str]
    timeout_ms: int = 5000
    browser_channel: str | None = None
    browser: str = "chromium"  # ortam değişkeni "browser" bunu geçersiz kılar
    baseline_dir: Path = ROOT / "data" / "baselines"  # görüntü referansları
    visual_tolerance: float = 0.1  # farklı piksel yüzdesi
    llm_allowed_urls: tuple[str, ...] = ()
    llm_ca_file: str | None = None
    integration_hosts: tuple[str, ...] = ()  # Jira / Teams isteği yalnız bu sunuculara gider
    teams_webhook: Callable[[], str | None] | None = None  # uygulamada kayıtlı adres (çalışırken bağlanır)
    healing: bool = True
    four_eyes: bool = False
    retention_days: int = 0
    max_request_mb: int = 2  # tek isteğin gövdesi (uzak makine için en az 10)
    quarantine_days: int = 0
    healing_alarm_percent: int = 5
    features: frozenset[str] = frozenset(FEATURES)
    accounts: dict[str, tuple[tuple[str, str], ...]] = field(default_factory=dict)  # havuz -> (kullanıcı, sır adı)
    server_runs: bool = True
    server_parallel: int = 1
    server_names: tuple[str, ...] = ()
    plugins: dict[str, str] = field(default_factory=dict)
    devices: tuple[Device, ...] = ()
    ldap: DirectorySettings | None = None
    retries: int = 0
    local_recording: bool = True
    notify: NotifySettings | None = None
    allowlist_editable: bool = False  # yönetici izinli sunucuları arayüzden de ekleyebilsin mi
    # uygulamada kayıtlı ayarlar (çalışırken bağlanır); dosyadaki ayar her zaman önce gelir
    extra_integration_hosts: Callable[[], frozenset[str]] | None = None
    saved_ldap: Callable[[], DirectorySettings | None] | None = None
    saved_smtp: Callable[[], NotifySettings | None] | None = None

    def hosts_for_integrations(self) -> tuple[str, ...]:
        extra = self.extra_integration_hosts() if self.extra_integration_hosts else ()
        return (*self.integration_hosts, *extra)

    def current_ldap(self) -> DirectorySettings | None:
        return self.ldap or (self.saved_ldap() if self.saved_ldap else None)

    def current_notify(self) -> NotifySettings | None:
        if (self.notify and self.notify.host) or not self.saved_smtp:
            return self.notify
        saved = self.saved_smtp()
        if not saved:
            return self.notify
        return replace(saved, webhook=bool(self.notify and self.notify.webhook))


def _directory(data: dict) -> DirectorySettings | None:
    if not data.get("url"):
        return None
    return DirectorySettings(
        url=data["url"] if isinstance(data["url"], str) else tuple(data["url"]), base_dn=data["base_dn"], bind_dn=data["bind_dn"],
        bind_password=os.environ.get("TAP_LDAP_BIND_PASSWORD", ""),
        user_filter=data.get("user_filter") or "(sAMAccountName={username})",
        group_roles=data.get("group_roles") or {}, group_teams=data.get("group_teams") or {},
        ca_file=data.get("ca_file") or None,
        nested_groups=bool(data.get("nested_groups", False)),
        recheck_minutes=int(data.get("recheck_minutes", 15)))


def load_config(path: Path = ROOT / "config" / "tap.yaml") -> Config:
    data = load_yaml(path.read_text(encoding="utf-8"))
    roots = [ROOT / r for r in data.get("file_roots") or []]
    return Config(
        policy=UrlPolicy(data.get("allowed_hosts") or [], roots),
        secrets=Secrets(data.get("secrets") or {}, os.environ),
        variables={k: str(v) for k, v in (data.get("variables") or {}).items()},
        timeout_ms=int(data.get("timeout_ms", 5000)),
        browser_channel=data.get("browser_channel") or None,
        browser=str(data.get("browser") or "chromium"),
        baseline_dir=ROOT / str(data.get("baseline_dir") or "data/baselines"),
        visual_tolerance=float(data.get("visual_tolerance", 0.1)),
        llm_allowed_urls=tuple(data.get("llm_allowed_urls") or ()),
        llm_ca_file=data.get("llm_ca_file") or None,
        integration_hosts=tuple(str(h) for h in data.get("integration_hosts") or ()),
        allowlist_editable=data.get("allowlist_editable") is True,
        healing=bool(data.get("healing", True)),
        four_eyes=bool(data.get("four_eyes", False)),
        retention_days=int(data.get("retention_days", 0)),
        max_request_mb=max(1, int(data.get("max_request_mb", 2))),
        quarantine_days=int(data.get("quarantine_days", 0)),
        healing_alarm_percent=int(data.get("healing_alarm_percent", 5)),
        features=license.enabled(data.get("disabled_features") or [],
                                 ROOT / str(data["license_file"]) if data.get("license_file") else None,
                                 str(data.get("license_public_key") or "")),
        accounts={str(name): tuple((str(a["user"]), str(a["password"])) for a in entries or ())
                  for name, entries in (data.get("accounts") or {}).items()},
        ldap=_directory(data.get("ldap") or {}),
        server_runs=bool(data.get("server_runs", True)),
        server_parallel=min(8, max(1, int(data.get("server_parallel", 1)))),
        server_names=tuple(data.get("server_names") or ()),
        plugins=dict(data.get("plugins") or {}),
        retries=max(0, min(int(data.get("retries") or 0), 3)),
        local_recording=data.get("local_recording", True) is not False,
        notify=parse_notify(data.get("notify") or {}),
        devices=parse_devices(data.get("devices") or {}),
    )
