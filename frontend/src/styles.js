import createCache from "@emotion/cache";

// İçerik güvenlik politikası satır içi <style> etiketine izin vermez. Politikayı gevşetmek yerine
// kurallar, tarayıcının izin verdiği bellek içi stil sayfasına (adoptedStyleSheets) yazılır.
export function createStyleCache() {
  const sheet = new CSSStyleSheet();
  document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];
  const cache = createCache({ key: "mui" });
  Object.getPrototypeOf(cache.sheet).insert = (rule) => {
    try {
      sheet.insertRule(rule, sheet.cssRules.length);
    } catch {
      // Tarayıcının tanımadığı ön ekli seçiciler atlanır.
    }
  };
  return cache;
}
