// Entegrasyonlar sayfası: solda kategoriler, sağda kartlar; karta tıklayınca ayarı altında açılır.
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
  const notice = h("p", { class: "notice", role: "status" });
  const run = (task, success) => async () => {
    notice.textContent = "Bekleyin…";
    try {
      await task();
      notice.textContent = success;
    } catch (error) { notice.textContent = error.message; }
  };
  const form = (title, ...body) => panel(title, h("div", { class: "form" }, body, notice));
  const info = (title, ...lines) => panel(title, ...lines.map((line) => h("p", { class: "muted" }, line)));

  const connected = {
    anthropic: current?.provider === "anthropic" && current.has_key,
    gemini: current?.provider === "gemini" && current.has_key,
    openai_compatible: current?.provider === "openai_compatible",
    jira: Boolean(state.jira), teams: Boolean(state.teams) || state.webhook_file,
    smtp: state.smtp, ldap: state.ldap,
  };

  const aiForm = () => {
    const provider = h("select", {}, Object.entries(PROVIDERS).map(([id, p]) => h("option", { value: id }, p.label)));
    const model = h("input", { autocomplete: "off" });
    const url = h("select", {}, urls.map((u) => h("option", { value: u }, u)));
    const secret = h("input", { type: "password", autocomplete: "off" });
    const preset = () => {
      const saved = current?.provider === provider.value;
      model.value = saved ? current.model : PROVIDERS[provider.value].model;
      url.value = saved ? current.base_url : PROVIDERS[provider.value].url;
      if (!url.value) url.selectedIndex = 0; // varsayılan adres ayarda yoksa ilk izinli adres
      secret.placeholder = saved && current.has_key ? "Kayıtlı (değiştirmek için yenisini yazın)" : "API anahtarı";
    };
    provider.addEventListener("change", preset);
    provider.value = selected;
    preset();
    const save = run(async () => {
      await api("/settings/ai", "PUT", { provider: provider.value, model: model.value, base_url: url.value, api_key: secret.value });
      secret.value = "";
      secret.placeholder = "Kaydedildi (değiştirmek için yenisini yazın)";
    }, "Kaydedildi");
    return form("Yapay zekâ sağlayıcısı",
      field("Sağlayıcı", provider), field("Model", model), field("Adres", url), field("API anahtarı", secret),
      h("div", { class: "actions" },
        h("button", { class: "primary", onclick: save }, "Kaydet"),
        h("button", { onclick: run(() => api("/settings/ai/test", "POST"), "Bağlantı başarılı") }, "Bağlantıyı dene")),
      h("p", { class: "muted" }, "Aynı anda tek sağlayıcı kullanılır; son kaydedilen geçerlidir."));
  };

  // Jira ve Teams: kaydet, dene, bağlantıyı kaldır
  const connection = (name, title, fields, body, hint) => {
    const save = run(async () => {
      await api(`/integrations/${name}`, "PUT", body());
      render();
    }, "Kaydedildi");
    return form(title, ...fields,
      h("p", { class: "muted" }, hint),
      h("p", { class: "muted" }, state.hosts.length ? `İzinli sunucular: ${state.hosts.join(", ")}`
        : "Henüz izinli sunucu yok: config/tap.yaml → integration_hosts listesine sunucu adını ekleyip uygulamayı yeniden başlatın."),
      h("div", { class: "actions" },
        h("button", { class: "primary", onclick: save }, "Kaydet"),
        state[name] && h("button", { onclick: run(() => api(`/integrations/${name}/test`, "POST"), "Bağlantı başarılı") }, "Bağlantıyı dene"),
        state[name] && h("button", { onclick: run(async () => {
          if (!window.confirm(`${title} bağlantısı kaldırılsın mı?`)) return;
          await api(`/integrations/${name}`, "DELETE");
          render();
        }, "") }, "Bağlantıyı kaldır")));
  };
  const jiraForm = () => {
    const url = h("input", { value: state.jira?.url, placeholder: "https://jira.kurum.local" });
    const project = h("input", { value: state.jira?.project, placeholder: "ör. QA" });
    const secret = h("input", { type: "password", autocomplete: "off",
      placeholder: state.jira ? "Kayıtlı (değiştirmek için yenisini yazın)" : "Kişisel erişim anahtarı" });
    return connection("jira", "Jira", [field("Jira adresi", url), field("Proje anahtarı", project), field("Erişim anahtarı", secret)],
      () => ({ url: url.value, project: project.value, secret: secret.value }),
      "Kayda yalnız senaryo adı ve koşum numarası yazılır. Jira Server / Data Center içindir.");
  };
  const teamsForm = () => {
    const secret = h("input", { type: "password", autocomplete: "off",
      placeholder: state.teams ? `Kayıtlı: ${state.teams.url}` : "https://…" });
    return connection("teams", "Microsoft Teams", [field("Webhook adresi", secret)], () => ({ secret: secret.value }),
      "Mesajda yalnız test adları ve sayılar bulunur. \"Bağlantıyı dene\" kanala bir deneme mesajı yollar.");
  };

  // CI/CD ve MCP: Ainan anahtar verir, karşı taraf bu anahtarla bağlanır
  const keyForm = (title, intro, example) => {
    const name = h("input", { placeholder: "ör. azure-kredi", maxlength: 64 });
    const team = h("select", {}, teams.map((t) => h("option", { value: t.id }, t.name)));
    const created = h("div", { role: "status" });
    const add = run(async () => {
      const reply = await api("/agents", "POST", { name: name.value, kind: "pipeline", group: "", team_id: Number(team.value) });
      created.replaceChildren(
        h("p", {}, "Anahtar yalnız şimdi gösteriliyor. Kopyalayın; sayfadan ayrılınca bir daha görülemez."),
        h("pre", {}, example(reply.token)));
    }, "Anahtar oluşturuldu");
    return form(title, h("p", { class: "muted" }, intro), field("Anahtar adı", name), field("Ekip", team),
      h("div", { class: "actions" }, h("button", { class: "primary", onclick: add }, "Anahtar oluştur")), created);
  };
  const pipeline = (title) => () => keyForm(title,
    "Pipeline'a gizli değişken olarak TAP_PIPELINE_TOKEN ekleyin ve aşağıdaki komutu bir adım olarak çalıştırın. Anahtarlar Ayarlar → Koşum makineleri listesinden kapatılır.",
    (token) => `TAP_PIPELINE_TOKEN=${token}\ntap plan "<plan adı>" --server ${location.origin} --junit sonuc.xml`);

  const forms = {
    anthropic: aiForm, gemini: aiForm, openai_compatible: aiForm, jira: jiraForm, teams: teamsForm,
    azure: pipeline("Azure DevOps"), jenkins: pipeline("Jenkins"),
    mcp: () => keyForm("MCP", "Asistanınızın MCP ayarına aşağıdaki adresi ve başlığı yazın. Anahtar yalnız seçtiğiniz ekibi görür.",
      (token) => `Adres: ${location.origin}/api/mcp\nAuthorization: Bearer ${token}`),
    smtp: () => info("E-posta", state.smtp ? "Tanımlı." : "Tanımlı değil.",
      "config/tap.yaml → notify.smtp bölümünden ayarlanır; parola .env içinde TAP_SMTP_PASSWORD."),
    ldap: () => info("LDAP / Active Directory", state.ldap ? "Tanımlı." : "Tanımlı değil.",
      "config/tap.yaml → ldap bölümünden ayarlanır; servis parolası .env içinde TAP_LDAP_BIND_PASSWORD."),
  };

  const card = ([id, title, text, letters]) => h("a", { class: "tile", href: `#/integrations/${key}/${id}`,
    "aria-current": id === selected && "true" },
  h("span", { class: `logo logo-${id}`, "aria-hidden": "true" }, letters), h("b", {}, title), h("small", {}, text),
  id in connected && h("span", { class: `badge ${connected[id] ? "passed" : "queued"}` }, connected[id] ? "Bağlı" : "Tanımlı değil"));

  const content = () => [h("div", { class: "tiles" }, cards.map(card)), forms[selected]()];
  return sectionPage("integrations", "Entegrasyonlar", Object.entries(INTEGRATIONS).map(([id, [label]]) => [id, label]),
    key, { [key]: content }, null);
}
