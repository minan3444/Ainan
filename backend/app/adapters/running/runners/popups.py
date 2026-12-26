"""Açılır pencereleri kapatma. Yalnız "Sayfaya git" adımında kullanıcı işaretlerse çalışır."""
import re

from playwright.sync_api import Error, Page
from playwright.sync_api import TimeoutError as PlaywrightTimeout

# Sayfanın her yerinde güvenle tıklanabilecek adlar: neyi kapattığını söyleyenler
PHRASE = re.compile(r"(pencere|popup|pop-up|modal|reklam|duyuru).*kapat|close (popup|pop-up|dialog|modal)", re.I)
# Tek başına "Kapat" veya "×" yalnız bir açılır kutunun içindeyken tıklanır ("Hesap kapat" tıklanmasın)
BARE = re.compile(r"^\s*(×|✕|✖|x|kapat|close|dismiss)\s*$", re.I)
BOXES = ("[role=dialog], [role=alertdialog], [aria-modal=true], [class*=popup i], [class*=pop-up i], "
         "[class*=modal i], [class*=lightbox i], [id*=popup i], [id*=modal i]")
APPEAR_MS = 3000  # sayfa açıldıktan sonra pencerenin belirmesi için beklenen süre


def _close_button(page: Page):
    boxes = page.locator(BOXES)
    return (boxes.get_by_role("button", name=BARE)
            .or_(boxes.get_by_role("link", name=BARE))
            .or_(boxes.locator("[aria-label*=close i], [aria-label*=kapat i], [class*=close i]"))
            .or_(page.get_by_role("button", name=PHRASE))
            .or_(page.get_by_role("link", name=PHRASE))
            .locator("visible=true").first)


def close(page: Page) -> int:
    """Açık olanları kapatır; sonradan çıkanlar için adımlardan önce çalışan bir gözcü bırakır.
    Kapatılamayan pencere testi durdurmaz: engel olursa ilgili adım kendi hatasını verir."""
    # Sayfa açılırken kendiliğinden çıkan pencere / sekme kapatılır. Dinleyici sonunda kaldırılır:
    # sonraki adımlarda tıklayarak açılan pencere testin parçasıdır.
    def shut(other):
        other.close()

    page.on("popup", shut)
    button, closed = _close_button(page), 0
    for wait in (APPEAR_MS, 500, 500):
        try:
            button.wait_for(state="visible", timeout=wait)
            button.click(timeout=2000)
            closed += 1
        except (PlaywrightTimeout, Error):
            break
    page.add_locator_handler(button, lambda found: found.click(timeout=2000), no_wait_after=True, times=5)
    page.remove_listener("popup", shut)
    return closed
