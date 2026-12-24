"""Kullanım: tap run tests/login.yaml   (çıkış kodu: 0 geçti, 1 kaldı, 2 hata)"""
import argparse
import sys
from datetime import datetime
from pathlib import Path

import yaml
from playwright.sync_api import Error

from app.adapters.files import ROOT, load_config, load_test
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
        test = load_test(args.test)
        policy, timeout, channel = load_config()
        folder = ROOT / "artifacts" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        print(f"Test: {test.name}")
        with WebRunner(policy, folder, timeout, channel) as runner:
            passed = run_test(test, runner, _show)
    except (OSError, ValueError, yaml.YAMLError, Error) as exc:
        # pydantic'in ValidationError'ı ValueError'dur; girilen değerleri yazdırma.
        errors = getattr(exc, "errors", None)
        message = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in errors()) \
            if callable(errors) else str(exc).splitlines()[0]
        print(f"HATA: {message}", file=sys.stderr)
        return 2
    for url in dict.fromkeys(runner.blocked):
        print(f"  UYARI engellenen istek: {url}")
    print("SONUÇ: GEÇTİ" if passed else "SONUÇ: KALDI")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
