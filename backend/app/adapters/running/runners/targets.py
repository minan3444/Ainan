"""Adımın hedefini sayfada bulma ve üzerinde işlem yapma (WebRunner'ın parçası)."""
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import TimeoutError as PlaywrightTimeout

from app.adapters.ops.config import ROOT
from app.adapters.ops.logs import log, register_secret
from app.adapters.running.runners import healing
from app.domain.model import Step, Target


# adım -> yazının ardından aranacak kutu (XPath koşulu)
FIELDS_AFTER = {
    "fill": "self::textarea or (self::input and not(@type='hidden' or @type='submit' or @type='button' "
            "or @type='checkbox' or @type='radio' or @type='image'))",
    "select": "self::select",
}


class Targets:
    def _fill(self, step: Step, locator):
        url = urlsplit(self.page.url)
        site = "file" if url.scheme == "file" else url.netloc.lower()
        value, is_secret = self.secrets.resolve(step.value, site)
        if is_secret:
            register_secret(value)
        if len(value) >= 3:
            self.entered.add(value)
        locator.fill(value)

    def _locate(self, step: Step):
        """(locator, yedek seçici veya None). Asıl hedef bulunursa bilgisi öğrenilir."""
        locator = self._field(step, self._find(step.target))
        if self.known is None or self.frame or not healing.applies(step):
            return locator, None
        step_key = healing.key(step)
        try:
            locator.wait_for(state="visible", timeout=self.timeout)
        except PlaywrightTimeout:
            found = healing.find(self.page, self.known.get(step_key))
            if not found:
                raise
            log.warning("locator_healed", extra={"data": {"selector": found[1]}})
            return found
        self.learned[step_key] = {"page": healing.page_identity(self.page),
                                  "candidates": locator.evaluate(healing.CAPTURE)}
        return locator, None

    def _field(self, step: Step, locator):
        """Yazısı kutuya bağlı olmayan formlar: hedef bir kutu değilse görünen yazıdan sonra gelen ilk kutu."""
        t = step.target
        name = t.label or t.text or (t.name if t.role in ("textbox", "combobox") else None)
        if step.action not in FIELDS_AFTER or not name or t.nth is not None:
            return locator
        caption = self.root.get_by_text(name, exact=True)
        try:
            locator.or_(caption).first.wait_for(state="visible", timeout=self.timeout)
        except PlaywrightTimeout:
            return locator
        if locator.count() and locator.first.evaluate(
                "e => e.matches('input, textarea, select, [contenteditable]') || !!e.control"):
            return locator
        beside = caption.locator(f"xpath=following::*[{FIELDS_AFTER[step.action]}][1]")
        return beside if beside.count() == 1 else locator  # yazı birden çok yerdeyse tahmin edilmez

    def _find(self, t: Target):
        found = self._match(t)
        return found if t.nth is None else found.nth(t.nth)

    def _match(self, t: Target):
        if t.css:
            return self.root.locator(f"css={t.css}")
        if t.role:
            return self.root.get_by_role(t.role, name=t.name, exact=True) if t.name \
                else self.root.get_by_role(t.role)
        if t.label:
            # <label> içine sarılmış listelerde etiket metni seçenekleri de içerir; erişilebilir ad doğrudur.
            return self.root.get_by_label(t.label, exact=True).or_(
                self.root.get_by_role("combobox", name=t.label, exact=True))
        if t.text:
            return self.root.get_by_text(t.text).or_(self.root.get_by_alt_text(t.text, exact=True))
        return self.root.get_by_test_id(t.test_id)

    def _act(self, step: Step, locator):
        if step.action == "fill":
            self._fill(step, locator)
        elif step.action == "click":
            locator.click()
        elif step.action == "hover":
            locator.hover()
        elif step.action == "select":
            locator.select_option(label=step.value)
        elif step.action == "press":
            locator.press(step.value)
        elif step.action == "double_click":
            locator.dblclick()
        elif step.action == "right_click":
            locator.click(button="right")
        elif step.action == "check":
            locator.check()
        elif step.action == "uncheck":
            locator.uncheck()
        elif step.action == "scroll_to":
            locator.scroll_into_view_if_needed()
        elif step.action == "drag":
            locator.drag_to(self.root.get_by_text(step.value, exact=True))
        else:
            locator.set_input_files(self._upload_path(step.value))

    def _upload_path(self, name: str) -> Path:
        """Yalnız izinli klasörlerdeki dosya yüklenir: test yazan, sunucudan dosya sızdıramaz."""
        if name.replace("\\", "/").startswith("//"):  # ağ yolu çözülürken bile dışarı bağlanılır
            raise PermissionError("dosya izinli klasörlerde değil (config/tap.yaml file_roots)")
        path = (ROOT / name).resolve()
        if not self.policy.allows(path.as_uri()):
            raise PermissionError("dosya izinli klasörlerde değil (config/tap.yaml file_roots)")
        if not path.is_file():
            raise PermissionError("yüklenecek dosya bulunamadı")
        return path

    def _optional(self, step: Step) -> bool:
        locator = self._find(step.target)
        try:
            locator.wait_for(state="visible", timeout=min(self.timeout, 3000))
        except PlaywrightTimeout:
            return False
        self._act(step, locator)
        return True
