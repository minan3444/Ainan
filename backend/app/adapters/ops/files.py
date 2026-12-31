"""Test ve ayar dosyalarını okur."""
import os
from dataclasses import dataclass, field, replace
from collections.abc import Callable
from pathlib import Path

import yaml

from app.adapters.access import license
from app.domain.features import FEATURES
from app.adapters.running.devices import Device
from app.adapters.running.devices import parse as parse_devices
from app.adapters.access.directory import DirectorySettings
from app.adapters.connectors.notify_settings import NotifySettings
from app.adapters.connectors.notify_settings import parse as parse_notify
from app.domain.model import TestCase
from app.domain.policy import UrlPolicy
from app.domain.values import Secrets, render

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


class _NoAliasLoader(yaml.SafeLoader):
    """Takma adlar (&a / *a) küçük bir dosyayı belleği dolduracak kadar büyütebilir."""

    def compose_node(self, parent, index):
        if self.check_event(yaml.AliasEvent):
            raise ValueError("YAML takma adı (*) kullanılamaz")
        return super().compose_node(parent, index)


def load_yaml(text: str) -> dict:
    data = yaml.load(text, Loader=_NoAliasLoader)
    if not isinstance(data, dict):
        raise ValueError("anahtar/değer yapısı bekleniyor")
    return data


def expand(data: dict, blocks: dict[str, list]) -> dict:
    """"use" adımlarını bloğun adımlarıyla değiştirir."""
    for section in ("setup", "steps", "teardown"):
        if not isinstance(data.get(section), list):
            continue
        steps = []
        for step in data[section]:
            if isinstance(step, dict) and step.get("action") == "use":
                if step.get("value") not in blocks:
                    raise ValueError(f"adım bloğu bulunamadı: {step.get('value')}")
                steps.extend(blocks[step["value"]])
            else:
                steps.append(step)
        data[section] = steps
    return data


def to_yaml(data: dict) -> str:
    return yaml.safe_dump(data, allow_unicode=True, sort_keys=False)


def parse_test(text: str, variables: dict[str, str], base: Path | None = None,
               blocks: dict[str, list] | None = None, row: int = 0) -> TestCase:
    """Göreli url'ler yalnızca dosyadan okunan testlerde (base verilince) çözülür."""
    data = expand(load_yaml(text), blocks or {})
    rows = data.pop("data", None)
    if isinstance(rows, list) and rows:
        if not 0 <= row < len(rows) or not isinstance(rows[row], dict):
            raise ValueError("veri satırı bulunamadı")
        variables = {**variables, **{str(k): str(v) for k, v in rows[row].items()}}
    data = render(data, variables)
    if rows is not None:
        data["data"] = rows
    for section in ("setup", "steps", "teardown"):
        steps = data.get(section)
        for step in steps if isinstance(steps, list) else []:
            url = step.get("url") if isinstance(step, dict) else None
            if base and isinstance(url, str) and "://" not in url:
                step["url"] = (base / url).resolve().as_uri()
    return TestCase.model_validate(data)


def load_test(path: Path, variables: dict[str, str] | None = None, row: int = 0) -> TestCase:
    return parse_test(path.read_text(encoding="utf-8"), variables or {}, path.resolve().parent,
                      row=row)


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
