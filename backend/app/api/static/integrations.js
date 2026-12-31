// Entegrasyonlar sayfası (ekran: frontend/src/pages/IntegrationsPage.jsx): solda kategoriler, sağda kartlar; karta tıklayınca ayarı altında açılır.
// Adres: #/integrations/<kategori>/<kart>
const INTEGRATIONS = {
  ai: ["Yapay zekâ", [
    ["anthropic", "Claude", "Test taslağı, hata açıklaması ve hedef önerisi.", "C"],
    ["gemini", "Gemini", "Google AI Studio anahtarıyla.", "G"],
    ["openai_compatible", "Yerel model / Qwen", "vLLM, Ollama ve OpenAI uyumlu sunucular.", "Q"]]],
  project: ["Proje yönetimi", [["jira", "Jira", "Kalan koşum için otomatik hata kaydı.", "J"]]],
  cicd: ["CI/CD", [
    ["azure", "Azure DevOps", "Pipeline'dan plan koşun; test kalırsa dağıtım durur.", "Az"],
    ["jenkins", "Jenkins", "Aynı komut ve JUnit raporu.", "Je"]]],
  notify: ["Bildirim", [
    ["teams", "Microsoft Teams", "Toplu koşumda kalanları kanala yazar.", "T"],
    ["smtp", "E-posta", "Toplu koşum sonucunu e-postayla yollar.", "@"]]],
  auth: ["Giriş", [["ldap", "LDAP / Active Directory", "Kurum hesabıyla giriş.", "AD"]]],
  assistant: ["Asistan", [["mcp", "MCP", "Yapay zekâ asistanından test sorgulayın.", "M"]]],
};

async function integrationsPage(category, chosen) {
  const [{ current, allowed_urls: urls }, state, teams] = await Promise.all(
    [api("/settings/ai"), api("/integrations"), api("/teams")]);
  const key = INTEGRATIONS[category] ? category : "ai";
  const cards = INTEGRATIONS[key][1];
  const preferred = key === "ai" && current ? current.provider : cards[0][0];
  const selected = (cards.find(([id]) => id === chosen) || cards.find(([id]) => id === preferred))[0];
  const connected = {
    anthropic: current?.provider === "anthropic" && current.has_key,
    gemini: current?.provider === "gemini" && current.has_key,
    openai_compatible: current?.provider === "openai_compatible",
    jira: Boolean(state.jira), teams: Boolean(state.teams) || state.webhook_file,
    smtp: state.smtp_file || Boolean(state.smtp), ldap: state.ldap_file || Boolean(state.ldap),
  };
  return mountPage("integrations", {
    sections: Object.entries(INTEGRATIONS).map(([id, [label]]) => [id, label]), category: key, cards, selected, connected,
    current, urls, providers: PROVIDERS, state, teams, api, refresh: () => render(),
  });
}
