// Adım türleri: adları, alanları ve okunur yazımı. Editör, koşum ve taslak ekranları kullanır.
export const ACTIONS = {
  // gezinme ve pencere
  goto: "Sayfaya git", back: "Geri git", forward: "İleri git", reload: "Sayfayı yenile",
  switch_window: "Pencereye geç", close_window: "Pencereyi kapat", switch_frame: "Çerçeveye (iframe) geç",
  // işlemler
  click: "Tıkla", double_click: "Çift tıkla", right_click: "Sağ tıkla", hover: "Üzerine gel", fill: "Alana yaz",
  select: "Listeden seç", check: "İşaretle", uncheck: "İşareti kaldır", press: "Tuşa bas", upload: "Dosya yükle",
  drag: "Sürükle bırak", scroll_to: "Öğeye kaydır", swipe: "Kaydır", wait: "Bekle (saniye)",
  dialog_answer: "Sıradaki uyarı kutusunu yanıtla",
  // doğrulamalar
  assert_visible: "Görünür olmalı", assert_hidden: "Görünmemeli", assert_text: "Metni içermeli",
  assert_exact_text: "Metin birebir aynı olmalı",
  assert_not_text: "Metni içermemeli", assert_value: "Alanın değeri olmalı", assert_count: "Öğe sayısı olmalı",
  assert_enabled: "Etkin olmalı", assert_disabled: "Pasif olmalı", assert_checked: "İşaretli olmalı",
  assert_unchecked: "İşaretsiz olmalı", assert_dialog: "Uyarı kutusunda yazmalı", assert_title: "Sayfa başlığı içermeli",
  assert_url: "Adres içermeli", assert_response: "API yanıtı doğru olmalı", assert_screenshot: "Görüntü aynı olmalı",
  assert_accessible: "Erişilebilirlik uygun olmalı", assert_number: "Tutar eşit olmalı",
  db_value: "Veritabanından değer al", use: "Ortak adım kullan" };
// yalnız değer isteyen / hiçbir alan istemeyen adımlar
export const VALUE_ONLY = { wait: "Kaç saniye (1-30)", switch_window: "new (yeni), main (ilk) veya adresin / başlığın parçası",
  switch_frame: "iframe CSS seçicisi veya main", assert_dialog: "Uyarı kutusundaki yazı", assert_title: "Başlığın içereceği metin",
  assert_url: "Adresin içereceği metin" };
export const NO_FIELD = ["back", "forward", "reload", "close_window"];
export const DIALOG_ANSWERS = [["accept", "Tamam"], ["dismiss", "İptal"]];
export const VALUE_NAMES = { new: "yeni pencere", main: "ilk pencere", accept: "Tamam", dismiss: "İptal" };
export const KEYS = ["Enter", "Tab", "Escape", "Space", "Backspace", "Delete", "Home", "End", "PageUp", "PageDown",
  "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight"];
export const SWIPES = [["up", "yukarı"], ["down", "aşağı"], ["left", "sola"], ["right", "sağa"]];
// Koşum ve taslak ekranlarında adımı okunur gösterir. step: nesne veya "eylem hedef" metni.
export const TARGET_NOUN = { button: "butonu", link: "bağlantısı", label: "alanı", text: "yazısı", combobox: "açılır listesi",
  checkbox: "onay kutusu", radio: "radyo butonu", tab: "sekmesi", menuitem: "menü öğesi" };
export function readableStep(step) {
  if (typeof step === "string") {
    const [, action, rest = ""] = step.match(/^(\w+)(?: ([\s\S]*))?$/) || [];
    if (!ACTIONS[action]) return step;
    const target = {};
    for (const [, key, quoted, plain] of rest.matchAll(/(\w+)=(?:(['"])?((?:\\.|(?!\2).)*)\2)/g)) target[key] = plain;
    const isTarget = /^(role|label|text|test_id|css)=/.test(rest);
    step = isTarget ? { action, target } : { action, value: rest };
  }
  const { action, target, url, value } = step;
  let what = "";
  if (target) {
    const kind = target.role || ["label", "text", "test_id", "css"].find((k) => target[k] != null);
    const name = target.name ?? target[kind];
    what = TARGET_NOUN[kind] ? `“${name}” ${TARGET_NOUN[kind]}` : `${kind}: ${name}`;
    if (target.nth != null && target.nth !== "") what += ` (sıra ${target.nth})`;
  }
  if (action === "db_value") return [ACTIONS[action], step.source && `${step.source} → {{${step.save_as}}}`].filter(Boolean).join(": ");
  const extra = url || (["switch_window", "switch_frame", "dialog_answer"].includes(action) && VALUE_NAMES[value]) || value || "";
  return [ACTIONS[action] || action, [what, extra].filter(Boolean).join(" → ")].filter(Boolean).join(": ");
}
export const VALUE_HINT = { fill: "Değer", assert_text: "Değer", assert_exact_text: "Metnin tamamı", select: "Seçenek adı", upload: "Dosya yolu (izinli klasörde)",
  drag: "Bırakılacak yerin yazısı", assert_value: "Değer",
  assert_number: "Tutar veya {{ad}}", assert_not_text: "Geçmemesi gereken metin", assert_count: "Sayı" };
export const TARGETS = { button: "Buton", link: "Bağlantı", label: "Alan (etiketiyle)", combobox: "Açılır liste", checkbox: "Onay kutusu",
  radio: "Radyo buton", tab: "Sekme", menuitem: "Menü öğesi", text: "Yazı", test_id: "Test kimliği", css: "CSS seçici", role: "Başka rol" };
// Kendi adıyla listelenen roller; öğe, ekranda görünen adıyla bulunur.
export const NAMED_ROLES = ["button", "link", "combobox", "checkbox", "radio", "tab", "menuitem"];

export function targetKind(target = {}) {
  if (NAMED_ROLES.includes(target.role)) return target.role;
  return target.role ? "role" : ["label", "text", "test_id", "css"].find((k) => target[k] != null) || "button";
}

export function newStep(action, blocks) {
  if (action === "goto") return { action, url: "{{base_url}}" };
  if (action === "use") return { action, value: blocks[0].name };
  if (action in VALUE_ONLY || action === "assert_screenshot") return { action, value: action === "switch_window" ? "new" : "" };
  if (action === "assert_accessible") return { action, value: "serious" };
  if (NO_FIELD.includes(action)) return { action };
  if (action === "dialog_answer") return { action, value: "accept" };
  if (action === "assert_response") return { action, url: "{{base_url}}" };
  if (action === "swipe") return { action, value: "up" };
  if (action === "db_value") return { action, source: "", value: "", save_as: "" };
  const labelled = ["fill", "select", "upload", "check", "uncheck", "assert_value", "assert_checked", "assert_unchecked"];
  const step = { action, target: labelled.includes(action) ? { label: "" } : { role: "button" } };
  if (action === "press") step.value = "Enter";
  else if (action in VALUE_HINT) step.value = "";
  return step;
}

export const NEW_CASE = () => ({ name: "Yeni test", screen: "", tags: [],
  steps: [{ action: "goto", url: "{{base_url}}" }, { action: "assert_visible", target: { text: "Giriş" } }] });

export const STEP_KIT = { ACTIONS, KEYS, SWIPES, TARGETS, NAMED_ROLES, VALUE_HINT, VALUE_ONLY, NO_FIELD, DIALOG_ANSWERS, targetKind, newStep };
