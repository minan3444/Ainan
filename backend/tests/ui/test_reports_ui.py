import json

from playwright.sync_api import expect, sync_playwright

from app.adapters.ops.config import load_config
from test_products import PASSWORD, db, server  # noqa: F401  (fixtures)


def test_reports_keeps_all_rows_and_hides_the_queue_card_only_when_empty(server, db):  # noqa: F811
    """Koyu temada: kuyruk kartı yalnız 0 / 0 iken gizli; dağılımın dört satırı veri olsa da olmasa da kartın içinde görünür."""
    state = {}

    def fake(route):  # gerçek cevabın yalnız sayıları değiştirilir
        response = route.fetch()
        route.fulfill(response=response, body=json.dumps({**response.json(), **state}))

    empty = {"runs": 0, "passed": 0, "failed": 0, "pass_rate": None, "flaky": []}
    full = {"runs": 12, "passed": 8, "failed": 3, "pass_rate": 73, "flaky": [{"test": "A", "passed": 2, "failed": 1, "last_run": 1}]}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=load_config().browser_channel)
        page = browser.new_page(viewport={"width": 1280, "height": 720})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(server)
        page.get_by_placeholder("Kullanıcı adı").fill("admin")
        page.get_by_placeholder("Parola").fill(PASSWORD)
        page.get_by_role("button", name="Giriş yap").click()
        expect(page.get_by_role("link", name="Testler")).to_be_visible()
        page.evaluate("localStorage.setItem('theme', 'dark')")
        page.route("**/api/dashboard*", fake)
        cases = [(empty, 0, 0, 0), (full, 0, 0, 0), (full, 2, 0, 1), (empty, 0, 1, 1)]
        for data, queued, running, cards in cases:
            state.update(data, queued=queued, running=running)
            page.goto(f"{server}/#/reports")
            page.reload()
            expect(page.get_by_text("Koşum eğilimi")).to_be_visible()
            expect(page.locator(".card", has_text="Kuyrukta")).to_have_count(cards)
            rows = page.locator(".keys li")
            expect(rows).to_have_text([f"Geçti{data['passed']}", f"Kaldı / hata{data['failed']}",
                                       f"Bekleyen{data['runs'] - data['passed'] - data['failed']}", f"Kararsız test{len(data['flaky'])}"])
            # "görünür" yetmez: satır kartın altında kesilmemeli
            last = rows.last.bounding_box()
            card = page.locator("section", has=rows.last).last.bounding_box()
            assert last["y"] + last["height"] <= card["y"] + card["height"], (data["runs"], queued, running)
        page.get_by_text("Tablo olarak göster").click()
        expect(page.get_by_role("columnheader", name="Dönem")).to_be_visible()
        for tab in page.get_by_role("tab").all():
            tab.click()
            expect(page.get_by_role("tabpanel")).to_be_visible()
        assert not errors
        browser.close()
