// Uygulama çerçevesi: yan menü, geri düğmesi ve sayfa alanı. Ekip seçimi sayfa başlığında çizilir.
import Box from "@mui/material/Box";
import { useState } from "react";
import Button from "@mui/material/Button";
import { SideMenu, TeamChoice } from "../components/Chrome.jsx";
import { TeamSlot } from "../components/ui.jsx";
import { me, selectedTeam } from "../lib/session.js";
import { ICONS, menuGroups } from "./menu.js";

// Ayrıntı ekranlarında "Geri": uygulama içinde gezildiyse önceki ekran, doğrudan açıldıysa üst liste.
// Projeler, ortak adımlar, veri tabloları, setler ve planlar listede yoktur: oradaki #/sayfa/<no> ayrı ekran
// değil, listenin üstünde açılan düzenleme panelidir (panelin kendi kapatma düğmesi var).
const PARENTS = { runs: "#/tests", tests: "#/tests", record: "#/tests", batches: "#/plans", history: "#/history" };
let moves = 0;
window.addEventListener("hashchange", () => { moves += 1; });
function backTo(page) {
  const detail = page === "record" || location.hash.split("/")[2];
  if (!detail || !PARENTS[page]) return null;
  return () => { if (moves) history.back(); else location.hash = PARENTS[page]; };
}

const pinned = () => localStorage.getItem("menuPinned") === "1";

export default function Shell({ page, onTeam, onLogout, children }) {
  const [isPinned, setPinned] = useState(pinned);
  const [open, setOpen] = useState(false);
  // Menüden sayfa seçilince menü kapanır; fare menüden çıkana kadar yeniden açılmaz.
  // Yoksa açık menü, yeni sayfanın solundaki düğme ve kutuların üstünde kalır.
  const [quiet, setQuiet] = useState(false);
  const click = (event) => {
    const link = event.target.closest(".side a");
    if (link) { link.blur(); setQuiet(true); setOpen(false); } // odak kalırsa menü açık kalır (klavyeyle seçim)
    if (!event.target.closest(".side")) setOpen(false);
  };
  const move = (event) => { if (quiet && !event.target.closest(".side")) setQuiet(false); };
  const onBack = backTo(page);
  const names = ["shell", isPinned && "pinned", quiet && "quiet", open && "open"].filter(Boolean).join(" ");
  return (
    <Box className={names} onClick={click} onMouseMove={move}>
      <Box className="desk chrome">
        <SideMenu page={page} groups={menuGroups()} icons={ICONS} user={`${me.username} · ${me.role}`} pinned={isPinned}
          onLogout={onLogout} onLeave={() => setQuiet(false)} onOpen={() => setOpen((value) => !value)}
          onPin={() => {
            localStorage.setItem("menuPinned", isPinned ? "0" : "1");
            setPinned(!isPinned);
            return !isPinned;
          }} />
      </Box>
      <Box component="main" key={page}> {/* sayfa değişince kaydırma başa döner */}
        {onBack && <Button variant="outlined" size="small" onClick={onBack} sx={{ alignSelf: "flex-start", mb: 1, flexShrink: 0 }}>← Geri</Button>}
        <TeamSlot.Provider value={me.teams.length > 0 && (
          <TeamChoice team={selectedTeam()} onTeam={onTeam} teamName={me.teams[0]?.name}
            teams={me.teams.length > 1 ? me.teams.map((t) => [String(t.id), t.name]) : null} />
        )}>
          {children}
        </TeamSlot.Provider>
      </Box>
    </Box>
  );
}
