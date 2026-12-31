// Bir yükleyici { Page, props } döndürür; "poll" verilirse o kadar ms sonra veri yeniden istenir.
import { compareCells } from "../lib/format.js";
import { allTeams, can } from "../lib/session.js";
import { listFilters, sorting } from "../lib/viewState.js";

export const screen = (Page, props, extra) => ({
  Page,
  props: { ...props, teamColumn: allTeams(), filters: listFilters, sorting, compare: compareCells,
    canDesign: can("designer"), canRun: can("runner") },
  ...extra,
});

// Adres zaten oradaysa veri yenilenir, değilse oraya gidilir.
export const goTo = (hash, refresh) => { if (location.hash === hash) refresh(); else location.hash = hash; };

// Kaydedilince liste sayfasına döner.
export const saveItem = (api, page, current, refresh) => async (body) => {
  await api(current ? `/${page}/${current.id}` : `/${page}`, current ? "PUT" : "POST", body);
  goTo(`#/${page}`, refresh);
};
