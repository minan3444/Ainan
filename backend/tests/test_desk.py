"""QA çalışma masası (Material UI): kalan testler, hızlı başlatma, sığma ve güvenlik politikası."""
import re

import pytest
from playwright.sync_api import expect

from test_recording_ui import app, client, db, fake_record, signed_in_browser  # noqa: F401


@pytest.mark.parametrize("width, height", [(1366, 700), (1920, 960)])
def test_desk_shows_quick_start_and_runs_a_set(app, width, height):  # noqa: F811
    admin = client(app, "admin")
    test_id = admin.post("/api/tests", json={"source": fake_record(None, "", "Masa testi", None)}).json()["id"]
    environment = admin.get("/api/environments").json()[0]["id"]
    admin.post("/api/suites", json={"name": "Duman", "test_ids": [test_id]})
    with signed_in_browser(app) as page:
        violations, errors = [], []
        page.on("console", lambda m: violations.append(m.text) if "Content Security Policy" in m.text else None)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.set_viewport_size({"width": width, "height": height})
        page.reload()
        page.get_by_role("link", name="Genel bakış").click()
        expect(page.get_by_role("heading", name="Bugün ilgilenmen gerekenler")).to_be_visible()
        expect(page.get_by_role("region", name="Kalan testler (0)")).to_be_visible()
        # Material stilleri uygulanmış olmalı (kart gölgesi), politika gevşetilmeden
        assert page.evaluate("() => getComputedStyle(document.querySelector('.desk section')).boxShadow") != "none"
        assert page.evaluate("() => { const m = document.querySelector('main');"
                             " return [m.scrollHeight - m.clientHeight, m.scrollWidth - m.clientWidth] }") == [0, 0]
        page.get_by_role("button", name="Koş: Duman").click()
        expect(page).to_have_url(re.compile("#/batches/"))
        page.set_viewport_size({"width": 390, "height": 844})
        page.get_by_role("button", name="Menü").click()
        page.get_by_role("link", name="Genel bakış").click()
        expect(page.get_by_role("region", name="Son koşumlar")).to_be_visible()
        assert page.evaluate("() => document.documentElement.scrollWidth <= innerWidth")
        assert not violations and not errors and environment
