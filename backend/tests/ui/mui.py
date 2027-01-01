"""Material UI açılır listesi (Select) için test yardımcıları."""
from playwright.sync_api import Locator


def choose(box: Locator, value: str | None = None, *, label: str | None = None) -> None:
    box.click()
    menu = box.page.get_by_role("listbox")
    if label is None:
        by_value = menu.locator(f'[role=option][data-value="{value}"]')
        (by_value if by_value.count() else menu.get_by_role("option", name=value, exact=True)).click()
    else:
        menu.get_by_role("option", name=label, exact=True).click()
    box.page.locator(".MuiMenu-root").wait_for(state="detached")


def chosen(box: Locator) -> Locator:
    """Seçili değeri taşıyan gizli girdi (to_have_value için)."""
    return box.locator("xpath=following-sibling::input[1]")
