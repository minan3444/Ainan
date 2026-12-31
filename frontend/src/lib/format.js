export const when = (iso) => new Date(iso).toLocaleString("tr-TR");

// Tarih (25.12.2026 14:00) ve sayı ("12 sn", "%80") metin gibi değil değerine göre sıralanır.
function sortValue(text) {
  const date = text.match(/^(\d{2})\.(\d{2})\.(\d{4})(.*)$/);
  if (date) return `${date[3]}${date[2]}${date[1]}${date[4]}`;
  const number = text.match(/^%?(-?\d+(\.\d+)?)( sn)?$/);
  return number ? Number(number[1]) : text;
}

export function compareCells(a, b) {
  const x = sortValue(a), y = sortValue(b);
  return typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y), "tr", { numeric: true });
}

export const batchLine = (b) => `${b.passed} geçti · ${b.failed} kaldı · ${b.error} hata · ${b.queued + b.running + b.cancelling} bekliyor${b.cancelled ? ` · ${b.cancelled} iptal` : ""}`;

// Uzun dönemlerde sütunlar okunabilsin diye günler haftalara toplanır.
export function buckets(trend) {
  if (trend.length <= 30) return trend.map((t) => ({ ...t, label: t.day.slice(8), name: t.day }));
  const weeks = [];
  for (let end = trend.length; end > 0; end -= 7) {
    const days = trend.slice(Math.max(0, end - 7), end);
    weeks.unshift({
      label: `${days[0].day.slice(8)}.${days[0].day.slice(5, 7)}`,
      name: `${days[0].day} – ${days[days.length - 1].day}`,
      passed: days.reduce((sum, t) => sum + t.passed, 0),
      failed: days.reduce((sum, t) => sum + t.failed, 0),
    });
  }
  return weeks;
}
