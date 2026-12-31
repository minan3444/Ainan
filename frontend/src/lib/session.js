// Oturum açan kullanıcı, yetkileri ve seçili ekip. Seçili ekip yalnız bir süzgeçtir; yetkiyi sunucu denetler.
const LEVELS = ["viewer", "runner", "designer", "admin"];

export let me = null;
export const setMe = (value) => { me = value; };

export const can = (role) => LEVELS.indexOf(me.role) >= LEVELS.indexOf(role);
export const has = (feature) => me.features.includes(feature); // kapalı özellik menüde görünmez
export const teamName = (id) => me.teams.find((t) => t.id === id)?.name || "—";

export const selectedTeam = () => (me.teams.some((t) => String(t.id) === localStorage.getItem("team")) ? localStorage.getItem("team")
  : me.teams.length > 1 || !me.teams.length ? "" : String(me.teams[0].id));

// Birden çok ekibin kayıtları birlikte listelenirken "Ekip" sütunu eklenir.
export const allTeams = () => me.teams.length > 1 && !localStorage.getItem("team");

// İlk girişte (veya başka kullanıcıdan kalan seçimde) ilk ekip seçilir; "" = tüm ekipler.
export function chooseTeam() {
  const stored = localStorage.getItem("team");
  if (me.teams.length > 1 && stored !== "" && !me.teams.some((t) => String(t.id) === stored)) {
    localStorage.setItem("team", me.teams[0].id);
  }
}
