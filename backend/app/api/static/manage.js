// Ortam ve kullanıcı yönetimi, parola değiştirme.
const ROLE_NAMES = { viewer: "İzleyici", runner: "Koşucu", designer: "Tasarımcı", admin: "Yönetici" };

async function managePage() {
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
  const sections = [head("Yönetim"), notice];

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
      return [e.name, address, h("button", { onclick: action(notice, async () => {
        await api(`/environments/${e.id}`, "PUT", { name: e.name, variables: { ...e.variables, base_url: address.value } });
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
    sections.push(
      panel("Ortamlar",
        h("p", { class: "muted" }, "Adresin sunucusu config/tap.yaml içindeki allowed_hosts listesinde de olmalıdır."),
        table(["Ortam", "Başlangıç adresi", ""], environments.map(environmentRow), "Ortam yok."),
        h("div", { class: "actions" }, name, url, h("button", { onclick: addEnvironment }, "Ortam ekle"))),
      panel("Ekipler",
        h("p", { class: "muted" }, "Her ekip yalnız kendi senaryo, set, plan ve sonuçlarını görür. Yönetici hepsini görür."),
        h("p", {}, teams.map((t) => t.name).join(", ")),
        h("div", { class: "actions" }, teamName, h("button", { onclick: addTeam }, "Ekip ekle"))),
      panel("Kullanıcılar",
        table(["Kullanıcı", "Rol", "Ekipler", "Etkin", "Parola sıfırla", ""], users.map(userRow), ""),
        h("div", { class: "actions" }, username, userPassword, role, newTeams.node, h("button", { onclick: addUser }, "Kullanıcı ekle"))));
  }
  sections.push(panel("Parolamı değiştir",
    h("div", { class: "actions" }, oldPassword, newPassword, h("button", { onclick: changePassword }, "Parolayı değiştir"))));
  return sections;
}
