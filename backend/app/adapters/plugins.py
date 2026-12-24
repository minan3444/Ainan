"""Eklenti yükleyici: plugins/<ad>/plugin.yaml + main.py içindeki register(registry).

Eklenti sunucuda çalışan koddur. Bu yüzden yalnız config/tap.yaml'da adı VE main.py özeti yazılı
olan yüklenir; dosya değişirse yeniden onay gerekir. Bozuk eklenti sistemi durdurmaz.
"""
import hashlib
import importlib.util
import logging
from collections.abc import Mapping
from pathlib import Path

import yaml

from tap_sdk import API_VERSION, Registry, RunFinished

log = logging.getLogger("tap")


def digest(folder: Path) -> str:
    return hashlib.sha256((folder / "main.py").read_bytes()).hexdigest()


def load(folder: Path, allowed: Mapping[str, str]) -> Registry:
    registry = Registry()
    for name, expected in allowed.items():
        plugin = folder / name
        try:
            if Path(name).name != name:
                raise ValueError("eklenti adı klasör adı olmalı")
            manifest = yaml.safe_load((plugin / "plugin.yaml").read_text(encoding="utf-8"))
            if str(manifest.get("core_api")) != API_VERSION:
                raise ValueError(f"core_api {API_VERSION} değil")
            if digest(plugin) != str(expected).lower():
                raise ValueError("main.py özeti ayardakiyle aynı değil")
            spec = importlib.util.spec_from_file_location(f"tap_plugin_{name}", plugin / "main.py")
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            staged = Registry()  # yarıda kalan kayıt sisteme karışmasın
            module.register(staged)
            registry.run_listeners += staged.run_listeners
            log.info("plugin_loaded", extra={"data": {"plugin": name}})
        except Exception:
            log.exception("plugin_error", extra={"data": {"plugin": name}})
    return registry


def run_finished(registry: Registry | None, event: RunFinished) -> None:
    for listener in registry.run_listeners if registry else ():
        try:
            listener(event)
        except Exception:
            log.exception("plugin_error", extra={"data": {"run": event.run_id}})
