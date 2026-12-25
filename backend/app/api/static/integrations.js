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
    smtp: state.smtp_file || Boolean(state.smtp), ldap: state.ldap_file || Boolean(state.ldap),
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

  // Jira, Teams, e-posta ve LDAP: kaydet, dene, bağlantıyı kaldır
  const connection = (name, title, fields, body, hint) => {
    const save = run(async () => {
      await api(`/integrations/${name}`, "PUT", body());
      render();
    }, "Kaydedildi");
    return form(title, ...fields,
      h("p", { class: "muted" }, hint),
      h("p", { class: "muted" }, state.hosts.length ? `${state.hosts.length} izinli sunucu tanımlı. ` : "Henüz izinli sunucu yok. ",
        h("a", { href: "#/settings/allowlist" }, "İzin verilen siteler")),
      h("div", { class: "actions" },
        h("button", { class: "primary", onclick: save }, "Kaydet"),
        state[name] && h("button", { onclick: run(() => api(`/integrations/${name}/test`, "POST"), "Bağlantı başarılı") }, "Bağlantıyı dene"),
        state[name] && h("button", { onclick: run(async () => {
          if (!window.confirm(`${title} bağlantısı kaldırılsın mı?`)) return;
          await api(`/integrations/${name}`, "DELETE");
          render();
        }, "") }, "Bağlantıyı kaldır")));
  };
  const input = (value, placeholder, type) => h("input", { value: value || "", placeholder, type: type || "text", autocomplete: "off" });
  const secretInput = (name, label) => input("", state[name]?.has_secret ? "Kayıtlı (değiştirmek için yenisini yazın)" : label, "password");

  // En çok iki bağlantı yolu; seçime göre yalnız o yolun alanları görünür.
  const modes = (name, choices) => {
    const select = h("select", {}, choices.map(([value, label]) => h("option", { value }, label)));
    select.value = state[name]?.options.mode || choices[0][0];
    return select;
  };
  const only = (select, mode, node) => {
    const toggle = () => { node.hidden = select.value !== mode; };
    select.addEventListener("change", toggle);
    toggle();
    return node;
  };

  const jiraForm = () => {
    const saved = state.jira?.options || {};
    const mode = modes("jira", [["server", "Server / Data Center"], ["cloud", "Cloud (e-posta ile)"]]);
    const url = input(state.jira?.url, "https://jira.kurum.local");
    const project = input(state.jira?.project, "ör. QA");
    const email = input(saved.email, "ad.soyad@kurum.com");
    const secret = secretInput("jira", "Erişim veya API anahtarı");
    return connection("jira", "Jira",
      [field("Jira türü", mode), field("Jira adresi", url), field("Proje anahtarı", project),
        only(mode, "cloud", field("Hesap e-postası", email)), field("Erişim anahtarı", secret)],
      () => ({ url: url.value, project: project.value, secret: secret.value, options: { mode: mode.value, email: email.value } }),
      "Kayda yalnız senaryo adı ve koşum numarası yazılır.");
  };
  const teamsForm = () => {
    const secret = input("", state.teams ? `Kayıtlı: ${state.teams.url}` : "https://…", "password");
    return connection("teams", "Microsoft Teams", [field("Webhook adresi", secret)], () => ({ secret: secret.value }),
      "Mesajda yalnız test adları ve sayılar bulunur. \"Bağlantıyı dene\" kanala bir deneme mesajı yollar.");
  };
  const smtpForm = () => {
    if (state.smtp_file) return info("E-posta", "Kurulum dosyasında tanımlı (config/tap.yaml → notify.smtp); o ayar kullanılır.");
    const saved = state.smtp?.options || {};
    const mode = modes("smtp", [["starttls", "STARTTLS (genellikle 587)"], ["ssl", "SSL/TLS (genellikle 465)"]]);
    const host = input(state.smtp?.url, "smtp.kurum.local");
    const port = input(saved.port, "boş: 587 veya 465");
    const sender = input(saved.sender, "ainan@kurum.com");
    const to = input(saved.to, "qa@kurum.com, ekip@kurum.com");
    const user = input(saved.user, "boş: oturum açılmaz");
    const secret = secretInput("smtp", "Parola");
    return connection("smtp", "E-posta",
      [field("Güvenlik", mode), field("Sunucu", host), field("Port", port), field("Gönderen", sender),
        field("Alıcılar", to), field("Kullanıcı adı", user), field("Parola", secret)],
      () => ({ url: host.value, secret: secret.value, options: { mode: mode.value, port: port.value,
        sender: sender.value, to: to.value, user: user.value } }),
      "Bağlantı her iki yolda da şifrelidir. \"Bağlantıyı dene\" e-posta göndermez.");
  };
  const ldapForm = () => {
    if (state.ldap_file) return info("LDAP / Active Directory", "Kurulum dosyasında tanımlı (config/tap.yaml → ldap); o ayar kullanılır.");
    const saved = state.ldap?.options || {};
    const mode = modes("ldap", [["ldaps", "LDAPS (636)"], ["starttls", "STARTTLS (389)"]]);
    const url = input(state.ldap?.url, "ldaps://dc1.kurum.local");
    mode.addEventListener("change", () => { url.placeholder = mode.value === "ldaps" ? "ldaps://dc1.kurum.local" : "ldap://dc1.kurum.local"; });
    const fields = {
      base_dn: ["Arama kökü (base DN)", "DC=kurum,DC=local"],
      bind_dn: ["Servis hesabı (bind DN)", "CN=svc-ainan,OU=Servis,DC=kurum,DC=local"],
      user_filter: ["Kullanıcı süzgeci", "(sAMAccountName={username})"],
      admin_group: ["Yönetici grubu (DN)", "CN=ainan-yonetici,OU=Gruplar,DC=kurum,DC=local"],
      designer_group: ["Tasarımcı grubu (DN)", "CN=ainan-tasarimci,…"],
      runner_group: ["Koşucu grubu (DN)", "CN=ainan-kosucu,…"],
      viewer_group: ["İzleyici grubu (DN)", "CN=ainan-izleyici,…"],
    };
    const inputs = Object.fromEntries(Object.entries(fields).map(([key, [, hint]]) => [key, input(saved[key], hint)]));
    const teamsBox = h("textarea", { class: "data", placeholder: "Her satıra: Ekip adı = CN=grup,OU=…,DC=…" });
    teamsBox.value = saved.team_groups || "";
    const secret = secretInput("ldap", "Servis hesabı parolası");
    return connection("ldap", "LDAP / Active Directory",
      [field("Güvenlik", mode), field("Sunucu adresi", url),
        ...Object.entries(fields).map(([key, [label]]) => field(label, inputs[key])),
        field("Ekip grupları", teamsBox), field("Servis parolası", secret)],
      () => ({ url: url.value, secret: secret.value, options: { mode: mode.value, team_groups: teamsBox.value,
        ...Object.fromEntries(Object.entries(inputs).map(([key, node]) => [key, node.value])) } }),
      "Parola şifreli bağlantı kurulmadan gönderilmez. Eşleşen grubu olmayan kullanıcı giremez; yerel yönetici hesabı çalışmaya devam eder.");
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
    smtp: smtpForm, ldap: ldapForm,
  };

  const card = ([id, title, text, letters]) => h("a", { class: "tile", href: `#/integrations/${key}/${id}`,
    "aria-current": id === selected && "true" },
  h("span", { class: `logo logo-${id}`, "aria-hidden": "true" }, letters), h("b", {}, title), h("small", {}, text),
  id in connected && h("span", { class: `badge ${connected[id] ? "passed" : "queued"}` }, connected[id] ? "Bağlı" : "Tanımlı değil"));

  const content = () => [h("div", { class: "tiles" }, cards.map(card)), forms[selected]()];
  return sectionPage("integrations", "Entegrasyonlar", Object.entries(INTEGRATIONS).map(([id, [label]]) => [id, label]),
    key, { [key]: content }, null);
}
