// Ayarlar sayfası: ortam, ekip, kullanıcı, makine, görünüm ve parola.
const ROLE_NAMES = { viewer: "İzleyici", runner: "Koşucu", designer: "Tasarımcı", admin: "Yönetici" };

const KINDS = { agent: "Koşum makinesi", pipeline: "Pipeline anahtarı" };

// Ajan boştayken birkaç saniyede bir iş ister; koşum sırasında da kalp atışı yollar.
function machineState(m) {
  if (m.kind === "pipeline") return "—";
  const online = m.active && m.last_seen && Date.now() - new Date(m.last_seen) < 60000;
  return h("span", { class: `badge ${online ? "passed" : "failed"}` }, online ? "Açık" : "Kapalı");
}

const CAPABILITY_NAMES = { web: "Web", android: "Android", ios: "iOS", record: "Kayıt" };

// Anahtar yalnız oluşturulduğu anda gösterilir.
async function machinesPanel(teams, notice) {
  const machines = await api("/agents");
  const kind = h("select", { "aria-label": "Tür" }, Object.entries(KINDS).map(([v, t]) => h("option", { value: v }, t)));
  const name = h("input", { "aria-label": "Makine adı", placeholder: "Ad (ör. vm01)" });
  const group = h("input", { "aria-label": "Grup", placeholder: "Grup (isteğe bağlı)" });
  const team = h("select", { "aria-label": "Anahtar ekibi" }, teams.map((t) => h("option", { value: t.id }, t.name)));
  team.hidden = true;
  kind.addEventListener("change", () => {
    team.hidden = kind.value !== "pipeline";
    group.hidden = kind.value === "pipeline";
  });
  const created = h("div", { role: "status" });
  const add = action(notice, async () => {
    const agent = kind.value === "agent";
    const reply = await api("/agents", "POST", { name: name.value, kind: kind.value,
      group: agent ? group.value : "", team_id: agent ? null : Number(team.value) });
    const variable = agent ? "TAP_AGENT_TOKEN" : "TAP_PIPELINE_TOKEN";
    const command = agent ? `tap agent --server ${location.origin}` : `tap plan "<plan adı>" --server ${location.origin} --junit sonuc.xml`;
    created.replaceChildren(
      h("p", {}, "Anahtar yalnız şimdi gösteriliyor. Kopyalayın; sayfadan ayrılınca bir daha görülemez."),
      h("pre", {}, `${variable}=${reply.token}\n${command}`));
  });
  const row = (m) => {
    const active = h("input", { type: "checkbox", "aria-label": `${m.name} etkin` });
    active.checked = m.active;
    const groupName = h("input", { "aria-label": `${m.name} grubu`, value: m.group || "" });
    groupName.hidden = m.kind === "pipeline";
    const can_ = (m.platforms || "").split(",").map((p) => CAPABILITY_NAMES[p]).filter(Boolean).join(", ");
    return [m.name, KINDS[m.kind], machineState(m), can_ || "—", groupName, m.last_seen ? when(m.last_seen) : "hiç", active,
      h("button", { onclick: action(notice, async () => {
        await api(`/agents/${m.id}`, "PUT", { group: groupName.value, active: active.checked });
        notice.textContent = "Makine güncellendi";
      }) }, "Kaydet")];
  };
  return panel("Koşum makineleri ve pipeline anahtarları",
    table(["Ad", "Tür", "Durum", "Yapabildikleri", "Grup", "Son görülme", "Etkin", ""], machines.map(row), "Henüz uzak makine yok; testler sunucuda koşar."),
    h("div", { class: "actions" }, kind, name, group, team, h("button", { onclick: add }, "Anahtar oluştur")),
    created);
}

// Solda başlık listesi, sağda seçilen başlığın içeriği. Adres: #/<sayfa>/<bölüm>
async function sectionPage(page, title, allowed, id, content, notice) {
  const current = (allowed.find(([key]) => key === id) || allowed[0])[0];
  const menu = h("nav", { class: "panel menu", "aria-label": `${title} bölümleri` }, allowed.map(([key, label]) =>
    h("a", { href: `#/${page}/${key}`, "aria-current": key === current && "page" }, label)));
  return [head(title), notice,
    h("div", { class: "sections" }, menu, h("div", { class: "sections-content" }, await content[current]()))];
}

function appearancePanel() {
  const choice = ([value, label]) => {
    const radio = h("input", { type: "radio", name: "theme", value });
    radio.checked = savedTheme() === value;
    radio.addEventListener("change", () => { localStorage.setItem("theme", value); applyTheme(); });
    return h("label", { class: "check" }, radio, label);
  };
  return panel("Görünüm",
    h("p", { class: "muted" }, "Seçim bu tarayıcıda saklanır. Giriş sayfası her zaman koyudur."),
    h("div", { class: "actions" }, [["dark", "Karanlık tema"], ["light", "Aydınlık tema"]].map(choice)));
}

const SETTING_SECTIONS = [["environments", "Ortamlar"], ["teams", "Ekipler"], ["users", "Kullanıcılar"],
  ["machines", "Koşum makineleri"], ["appearance", "Görünüm"], ["password", "Parolam"]];

async function settingsPage(id) {
  const admin = can("admin");
  const notice = h("p", { class: "notice", role: "status" });
  const passwordInput = (label) => h("input", { type: "password", "aria-label": label, placeholder: label, autocomplete: "new-password" });
  const oldPassword = passwordInput("Mevcut parola");
  const newPassword = passwordInput("Yeni parola (en az 12 karakter)");
  const changePassword = action(notice, async () => {
    await api("/password", "POST", { old: oldPassword.value, new: newPassword.value });
    oldPassword.value = newPassword.value = "";
    notice.textContent = "Parola değiştirildi";
  });
  const allowed = admin ? SETTING_SECTIONS
    : SETTING_SECTIONS.filter(([key]) => key === "appearance" || key === "password");
  const content = { appearance: appearancePanel };
  content.password = () => panel("Parolamı değiştir",
    h("div", { class: "actions" }, oldPassword, newPassword, h("button", { onclick: changePassword }, "Parolayı değiştir")));

  if (admin) {
    const [environments, users, teams] = await Promise.all([api("/environments"), api("/users"), api("/teams")]);
    const teamName = h("input", { "aria-label": "Ekip adı", placeholder: "Ekip adı (ör. Kredi)" });
    const addTeam = action(notice, async () => {
      await api("/teams", "POST", { name: teamName.value });
      me = null; // ekip listesi yenilensin
      render();
    });
    const memberOf = (ids) => checklist(teams.map((t) => [t.id, t.name]), ids);
    const name = h("input", { "aria-label": "Ortam adı", placeholder: "Ortam adı (ör. test)" });
    const url = h("input", { class: "grow", "aria-label": "Başlangıç adresi", placeholder: "https://uygulama.kurum.local" });
    const addEnvironment = action(notice, async () => {
      await api("/environments", "POST", { name: name.value, variables: { base_url: url.value } });
      render();
    });
    const environmentRow = (e) => {
      const address = h("input", { class: "grow", "aria-label": `${e.name} adresi`, value: e.variables.base_url });
      const browser = h("select", { "aria-label": `${e.name} tarayıcısı` },
        [["", "Varsayılan"], ["chromium", "Chrome / Edge"], ["firefox", "Firefox"], ["webkit", "Safari (WebKit)"]]
          .map(([v, t]) => h("option", { value: v }, t)));
      browser.value = e.variables.browser || "";
      return [e.name, address, browser, h("button", { onclick: action(notice, async () => {
        const variables = { ...e.variables, base_url: address.value, browser: browser.value };
        if (!browser.value) delete variables.browser;
        await api(`/environments/${e.id}`, "PUT", { name: e.name, variables });
        notice.textContent = "Ortam kaydedildi";
      }) }, "Kaydet")];
    };
    const username = h("input", { "aria-label": "Yeni kullanıcı adı", placeholder: "Kullanıcı adı" });
    const userPassword = passwordInput("İlk parola");
    const roles = (value, label) => {
      const node = h("select", { "aria-label": label }, Object.entries(ROLE_NAMES).map(([v, t]) => h("option", { value: v }, t)));
      node.value = value;
      return node;
    };
    const role = roles("designer", "Yeni kullanıcı rolü");
    const newTeams = memberOf(teams.length === 1 ? [teams[0].id] : []);
    const addUser = action(notice, async () => {
      await api("/users", "POST", { username: username.value, password: userPassword.value, role: role.value, team_ids: newTeams.values() });
      render();
    });
    const userRow = (u) => {
      const select = roles(u.role, `${u.username} rolü`);
      const active = h("input", { type: "checkbox", "aria-label": `${u.username} etkin` });
      active.checked = u.active;
      const reset = passwordInput(`${u.username} için yeni parola`);
      const member = memberOf(u.team_ids);
      const ldap = u.source === "ldap";
      return [ldap ? `${u.username} (LDAP)` : u.username, select, member.node, active, ldap ? "LDAP'ta" : reset, h("button", { onclick: action(notice, async () => {
        await api(`/users/${u.id}`, "PUT", { role: select.value, active: active.checked, password: reset.value, team_ids: member.values() });
        reset.value = "";
        notice.textContent = "Kullanıcı güncellendi";
      }) }, "Güncelle")];
    };
    content.environments = () => panel("Ortamlar",
        h("p", { class: "muted" }, "Adresin sunucusu config/tap.yaml içindeki allowed_hosts listesinde de olmalıdır."),
        table(["Ortam", "Başlangıç adresi", "Tarayıcı", ""], environments.map(environmentRow), "Ortam yok."),
        h("div", { class: "actions" }, name, url, h("button", { onclick: addEnvironment }, "Ortam ekle")));
    content.teams = () => panel("Ekipler",
        h("p", { class: "muted" }, "Her ekip yalnız kendi senaryo, set, plan ve sonuçlarını görür. Yönetici hepsini görür."),
        h("p", {}, teams.map((t) => t.name).join(", ")),
        h("div", { class: "actions" }, teamName, h("button", { onclick: addTeam }, "Ekip ekle")));
    content.machines = () => machinesPanel(teams, notice);
    content.users = () => panel("Kullanıcılar",
        table(["Kullanıcı", "Rol", "Ekipler", "Etkin", "Parola sıfırla", ""], users.map(userRow), ""),
        h("div", { class: "actions" }, username, userPassword, role, newTeams.node, h("button", { onclick: addUser }, "Kullanıcı ekle")));
  }

  return sectionPage("settings", "Ayarlar", allowed, id, content, notice);
}
