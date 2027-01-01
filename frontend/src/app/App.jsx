// Adres değişince sayfanın verisi yüklenir; veri gelene kadar eski sayfa ekranda kalır.
import Box from "@mui/material/Box";
import { useCallback, useEffect, useRef, useState } from "react";
import { api, onUnauthorized } from "../lib/api.js";
import { isAsking, mayLeave } from "../lib/guard.js";
import { chooseTeam, me, setMe } from "../lib/session.js";
import { resetTeamFilters } from "../lib/viewState.js";
import { Header } from "../components/ui.jsx";
import LoginPage, { NewPasswordPage } from "../pages/account/LoginPage.jsx";
import { loaderFor } from "../routes/index.js";
import PageBoundary, { PageError } from "./PageBoundary.jsx";
import Shell from "./Shell.jsx";
import { applyTheme, Themed } from "./theme.jsx";

export default function App() {
  const [shown, setShown] = useState(null); // { login } veya { page, view, key }
  const latest = useRef(0); // eskiyen yükleme ekrana yazmaz
  const timer = useRef(null);
  const address = useRef(location.hash);

  // mustChange: oturum açık ama kullanıcı önce kendi parolasını belirlemeli.
  const showLogin = useCallback((mustChange = false) => {
    setMe(null);
    clearTimeout(timer.current);
    applyTheme("dark"); // logo ve uzay sahnesi koyu zemin için çizildi
    setShown({ login: mustChange ? NewPasswordPage : LoginPage, key: ++latest.current });
  }, []);

  const load = useCallback(async () => {
    clearTimeout(timer.current);
    const current = ++latest.current;
    const [, page = "", id, sub] = location.hash.split("/");
    try {
      if (!me) {
        setMe(await api("/me"));
        chooseTeam();
      }
      if (me.must_change_password) return showLogin(true);
      applyTheme(); // sayfalar çizilmeden önce: Material UI rengini o andaki temadan alır
      const view = await loaderFor(page)({ id, sub, refresh: load, selectTeam });
      if (current !== latest.current) return undefined;
      setShown({ page, view, key: view.keep ? "keep" : current });
      if (view.poll) timer.current = setTimeout(load, view.poll);
    } catch (problem) {
      if (me && current === latest.current) setShown({ page, problem, key: current });
    }
    return undefined;
  }, [showLogin]);

  async function selectTeam(value) {
    if (!await mayLeave()) return;
    localStorage.setItem("team", value);
    resetTeamFilters();
    // açık kayıt öbür ekibe ait olabilir: ayrıntıdan listeye dönülür
    const [, page = "", id] = location.hash.split("/");
    if (id) location.hash = `#/${page}`; else load();
  }

  async function logout() {
    if (!await mayLeave()) return;
    await api("/logout", "POST");
    showLogin();
  }

  useEffect(() => {
    onUnauthorized(() => showLogin());
    const changed = async () => {
      if (isAsking() || location.hash === address.current) return;
      if (!await mayLeave()) { history.pushState(null, "", address.current || "#/"); return; }
      address.current = location.hash;
      load();
    };
    window.addEventListener("hashchange", changed);
    load();
    return () => { window.removeEventListener("hashchange", changed); clearTimeout(timer.current); };
  }, [load, showLogin]);

  if (!shown) return null;
  if (shown.login) {
    const Form = shown.login;
    return (
      <Themed>
        <Box className="login-page">
          {["sky", "orbit", "planet"].map((part) => <Box key={part} className={part} aria-hidden="true" />)}
          <Box className="desk"><Form key={shown.key} api={api} onSignedIn={load} onLogout={logout} /></Box>
        </Box>
      </Themed>
    );
  }
  const { page, view, problem, key } = shown;
  return (
    <Themed>
      <Shell page={page} onTeam={selectTeam} onLogout={logout}>
        {problem
          ? <Box className="desk" key={key}><Header /><PageError error={problem} /></Box>
          : <Box className="desk-page" key={page}><Box className="desk"><PageBoundary key={key}><view.Page {...view.props} /></PageBoundary></Box></Box>}
      </Shell>
    </Themed>
  );
}
