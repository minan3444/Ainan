// Sayfadan sayfaya (ve yenilemede) korunan süzgeç, sıralama ve sekme seçimleri.
export const filters = { days: "14", environment: "", screen: "" }; // genel bakış ve raporlar
export const listFilters = { project: "", screen: "", kind: "" }; // testler, setler ve planlar aynı seçimi kullanır
export const sorting = new Map(); // tablo -> { column, direction }
export const reportView = { tab: 0, onlyFailed: false };

export function resetTeamFilters() {
  filters.screen = ""; // ekran adı öbür ekipte olmayabilir
  Object.assign(listFilters, { project: "", screen: "" });
}
