// Sunucu istekleri tek yerden. 401 gelince uygulama giriş ekranına döner.
let unauthorized = () => {};
export const onUnauthorized = (handler) => { unauthorized = handler; };

export async function api(path, method = "GET", body) {
  const response = await fetch("/api" + path, {
    method,
    headers: { "Content-Type": "application/json", "X-Requested-With": "tap", "X-Project": localStorage.getItem("team") || "" },
    body: body && JSON.stringify(body),
  });
  const data = await response.json().catch(() => ({}));
  if (response.ok) return data;
  if (response.status === 401 && path !== "/login") unauthorized();
  const problem = new Error(typeof data.detail === "string" ? data.detail : "İstek başarısız");
  problem.status = response.status; // 422 alan denetimidir: ekranda "Kontrol edin" başlığıyla gösterilir
  throw problem;
}
