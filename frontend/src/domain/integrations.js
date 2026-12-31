// Yapay zekâ sağlayıcıları ve entegrasyon kartları.
export const PROVIDERS = {
  anthropic: { label: "Claude (Anthropic)", url: "https://api.anthropic.com", model: "claude-opus-5-6" },
  gemini: { label: "Gemini (Google)", url: "https://generativelanguage.googleapis.com", model: "gemini-3.8-flash" },
  openai_compatible: { label: "Qwen / yerel model (OpenAI uyumlu: vLLM, Ollama)", url: "http://localhost:11434/v1", model: "" },
};

export const INTEGRATIONS = {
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
