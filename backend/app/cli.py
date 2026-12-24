"""Kullanım: tap run tests/login.yaml   (çıkış kodu: 0 geçti, 1 kaldı, 2 hata)"""
import argparse
import sys
import uuid
from pathlib import Path

import yaml
from playwright.sync_api import Error

from app.adapters.files import ROOT, load_config, load_test
from app.adapters.logs import log, run_id, setup_logging
from app.adapters.runners.web import WebRunner
from app.application.run_test import run_test


def _show(r):
    print(f"  {'PASS' if r.passed else 'FAIL'}  {r.number}. {r.description}")
    if r.error:
        print(f"        neden: {r.error}")
    if r.screenshot:
        print(f"        ekran görüntüsü: {r.screenshot}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="tap")
    run = parser.add_subparsers(dest="command", required=True).add_parser("run")
    run.add_argument("test", type=Path)
    args = parser.parse_args(argv)
    try:
        setup_logging(ROOT / "logs")
        run_id.set(uuid.uuid4().hex)
        config = load_config()
        test = load_test(args.test, config.variables)
        print(f"Test: {test.name}")
        log.info("run_started", extra={"data": {"test": test.name}})
        with WebRunner(config, ROOT / "artifacts" / run_id.get()) as runner:
            passed = run_test(test, runner, _show)
        log.info("run_finished", extra={"data": {"test": test.name, "passed": passed}})
    except (OSError, ValueError, yaml.YAMLError, Error) as exc:
        # pydantic'in ValidationError'ı ValueError'dur; girilen değerleri yazdırma.
        errors = getattr(exc, "errors", None)
        message = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in errors()) \
            if callable(errors) else str(exc).splitlines()[0]
        log.error("run_error", extra={"data": {"type": type(exc).__name__, "message": message}})
        print(f"HATA: {message}", file=sys.stderr)
        return 2
    for url in dict.fromkeys(runner.blocked):
        print(f"  UYARI engellenen istek: {url}")
    print("SONUÇ: GEÇTİ" if passed else "SONUÇ: KALDI")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
