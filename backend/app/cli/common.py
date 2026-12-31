"""Komutların ortak parçaları. ROOT ve load_config tek yerden okunur (testler burayı değiştirir)."""
import os

from sqlalchemy.engine import URL

from app.adapters.ops.config import ROOT, Config, load_config  # noqa: F401  (komutlar buradan okur)
from app.adapters.persistence import database


def show(r):
    print(f"  {'PASS' if r.passed else 'FAIL'}  {r.number}. {r.description}")
    if r.error:
        print(f"        neden: {r.error}")
    if r.evidence:
        print("        " + r.evidence.replace("\n", "\n        "))
    if r.healed:
        print(f"        iyileştirildi, yedek seçici: {r.healed}")
    if r.screenshot:
        print(f"        ekran görüntüsü: {r.screenshot}")


def database_url() -> URL:
    return database.database_url(os.environ, ROOT)
