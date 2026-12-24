"""40 kişilik ekip: aynı anda giriş, sayfalar ve koşum başlatma (tek bilgisayarda, SQLite)."""
import time
from concurrent.futures import ThreadPoolExecutor

import httpx

from app.adapters import repository, security
from app.adapters.files import load_config
from app.adapters.worker import run_one
from test_dashboard import server  # noqa: F401  (fixture: gerçek uvicorn sunucusu)
from test_platform import PASSWORD, SOURCE, db  # noqa: F401

USERS = 40


def test_forty_users_at_once(server, db, tmp_path):  # noqa: F811
    with db.begin() as session:
        for i in range(USERS):
            security.create_user(session, f"qa{i}", PASSWORD, "runner")
        test_id = repository.save_test(session, SOURCE, "admin").id

    def journey(i):
        with httpx.Client(base_url=server, timeout=60, headers={"X-Requested-With": "tap"}) as api:
            codes = [api.post("/api/login", json={"username": f"qa{i}",
                                                  "password": PASSWORD}).status_code]
            codes += [api.get(path).status_code
                      for path in ("/api/me", "/api/dashboard", "/api/tests", "/api/batches")]
            codes.append(api.post("/api/runs", json={"test_id": test_id,
                                                     "environment_id": 1}).status_code)
            return codes

    started = time.perf_counter()
    with ThreadPoolExecutor(USERS) as pool:
        results = list(pool.map(journey, range(USERS)))
    seconds = time.perf_counter() - started
    print(f"{USERS} kullanıcı, {USERS * 6} istek: {seconds:.1f} sn")
    assert results == [[200, 200, 200, 200, 200, 202]] * USERS, results
    assert seconds < 60
