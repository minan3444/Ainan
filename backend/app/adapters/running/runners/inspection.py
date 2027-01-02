"""Koşum dışı sayfa incelemesi: taslak doğrulama, sayfa özeti, kuru koşum (WebRunner'ın parçası)."""
import re

from playwright.sync_api import Error, expect

from app.adapters.running.runners import popups, unnamed
from app.domain.model import Step


# Yalnız koşumda anlamı olanlar: kuru koşumda denenmez
RUN_ONLY = ("wait", "reload", "forward", "switch_window", "close_window", "switch_frame",
            "dialog_answer", "assert_dialog", "assert_title", "assert_count")


def _not_the_page(response) -> bool:
    """Hata sayfası ya da 202: bazı siteler otomatik tarayıcıya asıl sayfa yerine boş bir robot denetimi verir."""
    return bool(response) and (response.status >= 400 or response.status == 202)


class Inspection:
    def hidden_target(self, url: str, steps: list) -> str | None:
        """Taslaktaki ilk hedeflerden sayfada görünmeyen biri varsa adını döndürür (hiçbirine tıklanmaz)."""
        if not steps or not self.policy.allows(url):
            return None
        if _not_the_page(self.page.goto(url)):
            return None  # doğrulanacak sayfa gelmedi; taslak bu yüzden reddedilmez
        self._check_location()
        popups.close(self.page)
        for step in steps:
            # koşumdaki gibi: yazısı kutuya bağlı olmayan formda yazıdan sonraki kutu da sayılır
            if not self._field(step, self._match(step.target)).locator("visible=true").count():
                return step.target.describe()
        return None

    def describe_page(self, url: str) -> str:
        """Sayfanın erişilebilirlik özeti (rol ve adlar)."""
        if not self.policy.allows(url):
            raise PermissionError("adres izin listesinde değil (config/tap.yaml)")
        response = self.page.goto(url)
        self._check_location()
        if _not_the_page(response):  # bu sayfadan taslak üretilmez
            raise Error(f"sayfa {response.status} döndürdü")
        self.popups_closed = popups.close(self.page)  # reklam penceresi öğeleri örtmesin
        self.unnamed = unnamed.find(self.page, self.want_images)
        return self.page.locator("body").aria_snapshot()[:8000]

    def check(self, steps: list[Step]) -> list[dict]:
        """Kuru koşum: sayfa açılır ve öğeler aranır; hiçbir şey yazılmaz, tıklanmaz, gönderilmez.
        Sayfayı değiştirecek ilk adımdan sonrası doğrulanamaz. Geçti / kaldı kararı değildir."""
        results, unknown = [], False
        for number, step in enumerate(steps, 1):
            what = step.url if step.action == "goto" else step.target.describe() if step.target else step.value or ""
            state = "skipped"
            if not unknown and step.action not in RUN_ONLY and step.action != "db_value":  # sorgu koşumda çalışır
                try:
                    if step.action == "goto":
                        if not self.policy.allows(step.url):
                            raise PermissionError("adres izin listesinde değil")
                        self.page.goto(step.url)
                    elif step.action == "assert_url":
                        expect(self.page).to_have_url(re.compile(re.escape(step.value)), timeout=self.timeout)
                    elif step.action == "assert_hidden":
                        expect(self._find(step.target)).to_be_hidden(timeout=self.timeout)
                    elif step.action == "assert_text" and "{{" not in step.value:
                        expect(self._find(step.target)).to_contain_text(step.value, timeout=self.timeout)
                    elif step.action == "assert_exact_text" and "{{" not in step.value:
                        expect(self._find(step.target)).to_have_text(step.value, timeout=self.timeout)
                    elif step.target:
                        expect(self._field(step, self._find(step.target))).to_be_visible(timeout=self.timeout)
                    if step.action not in ("back", "swipe", "assert_response"):
                        self._check_location()
                        state = "found"
                except (Error, AssertionError, PermissionError):
                    state = "skipped" if step.optional else "missing"
            results.append({"number": number, "description": f"{step.action} {what}".strip(), "state": state})
            unknown = unknown or step.action in (
                "click", "double_click", "right_click", "drag", "check", "uncheck", "press", "select", "back",
                "forward", "reload", "swipe", "switch_window", "switch_frame", "close_window") and not step.optional
        return results
