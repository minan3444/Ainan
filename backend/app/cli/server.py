"""Sunucuyu ve uzak koşum ajanını çalıştıran komutlar."""
import os
import sys
import threading
from pathlib import Path

import uvicorn
from cryptography import x509

from app.adapters.access.vault import Vault
from app.adapters.connectors import integrations, plugins
from app.adapters.ops.logs import register_secret, setup_logging
from app.adapters.persistence.db import connect
from app.adapters.running import agent as agent_client
from app.adapters.running.worker import start_workers
from app.api.main import create_app
from app.cli import admin, common


def cert_names(cert: Path) -> list[str]:
    loaded = x509.load_pem_x509_certificate(cert.read_bytes())
    try:
        names = loaded.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    except x509.ExtensionNotFound:
        return []
    return [str(entry.value).lower() for entry in names]


def agent(server: str, slots: int, ca_file: str | None, recording: bool = False,
          config: common.Config | None = None) -> int:
    token = os.environ.get("TAP_AGENT_TOKEN", "")
    if not token:
        print("HATA: TAP_AGENT_TOKEN tanımlı değil (.env dosyasına yazın)", file=sys.stderr)
        return 2
    register_secret(token)
    setup_logging(common.ROOT / "logs")
    print(f"Ajan çalışıyor: {server}  ({slots} tarayıcı; durdurmak için Ctrl+C)")
    try:
        agent_client.work(server, token, config or common.load_config(), threading.Event(), slots, ca_file, recording)
    except KeyboardInterrupt:
        pass
    return 0


def serve(port: int, host: str = "127.0.0.1", cert: Path | None = None,
          key: Path | None = None) -> int:
    local = host in ("127.0.0.1", "localhost", "::1")
    if not local and not (cert and key):
        print("HATA: ağa açmak için HTTPS şart: --cert ve --key verin", file=sys.stderr)
        return 2
    admin.init()
    db, config, artifacts = connect(common.database_url()), common.load_config(), common.ROOT / "artifacts"
    db.configure(info={"four_eyes": config.four_eyes})
    stop = threading.Event()
    registry = plugins.load(common.ROOT / "plugins", config.plugins)
    vault = Vault(common.ROOT / "data" / "master.key")
    config = integrations.connect_events(db, config, vault, registry)
    workers = start_workers(db, config, artifacts, stop, registry, vault)
    names = ["127.0.0.1", "localhost", *config.server_names]
    scheme = "https" if cert else "http"
    if cert:  # sertifikanın kendi adları da kabul edilir (bilgisayarın adresi değişince sertifika yenilenir)
        names += [name for name in cert_names(Path(cert)) if name not in names]
    print(f"Dashboard: {scheme}://{config.server_names[-1] if config.server_names and host not in names[:2] else host}:{port}   (durdurmak için Ctrl+C)")
    try:
        app = create_app(db, artifacts, names, config,
                         vault, registry)
        uvicorn.run(app, host=host, port=port, log_level="warning", server_header=False,
                    ssl_certfile=cert, ssl_keyfile=key)
    finally:
        stop.set()
        for worker in workers:
            worker.join()
    return 0
