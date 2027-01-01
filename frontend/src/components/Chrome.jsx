// Uygulama çerçevesi: yan menü ve üst çubuk. Açılma / daralma davranışı app.css'tedir.
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import IconButton from "@mui/material/IconButton";
import ListItemButton from "@mui/material/ListItemButton";
import ListSubheader from "@mui/material/ListSubheader";
import Typography from "@mui/material/Typography";
import { useState } from "react";
import { Choice } from "./ui.jsx";

const Icon = ({ path }) => <svg className="icon" viewBox="0 0 24 24" aria-hidden="true"><path d={path} /></svg>;

export function SideMenu({ page, groups, icons, user, pinned, onPin, onOpen, onLeave, onLogout }) {
  const [isPinned, setPinned] = useState(pinned);
  return (
    <>
      <IconButton className="menu-open" aria-label="Menü" onClick={(e) => { e.stopPropagation(); onOpen(); }}
        sx={{ display: "none", "@media (max-width: 720px)": { display: "inline-flex" } }}>☰</IconButton>
      <Box component="nav" className="side" aria-label="Ana menü" onMouseLeave={onLeave}>
        <Box className="brand">
          <Box component="img" src="mark.png" alt="" />
          <Box component="span">Ainan</Box>
          <IconButton className="pin" title="Menüyü sabitle / bırak" aria-label="Menüyü sabitle" aria-pressed={isPinned}
            onClick={(e) => { setPinned(onPin()); e.currentTarget.blur(); }}>
            <Icon path={icons.pin} />
          </IconButton>
        </Box>
        {groups.map(([title, links]) => [
          title && <ListSubheader key={title} component="p" className="group" disableSticky disableGutters
            sx={{ lineHeight: 1.5, bgcolor: "transparent" }}>{title}</ListSubheader>,
          ...links.map(([hash, icon, label]) => (
            <ListItemButton key={hash} component="a" href={hash} title={label} disableRipple
              aria-current={page === hash.slice(2) ? "page" : undefined}>
              <Icon path={icons[icon]} />
              <Box component="span">{label}</Box>
            </ListItemButton>
          )),
        ])}
        <Box className="user">
          <Box component="span">{user}</Box>
          <Button variant="outlined" size="small" title="Çıkış" disableRipple onClick={onLogout} sx={{ minWidth: 0 }}>
            <Icon path={icons.logout} />
            <Box component="span">Çıkış</Box>
          </Button>
        </Box>
      </Box>
    </>
  );
}

// Geri düğmesi solda, ekip seçimi sağda.
export function TopBar({ onBack, teamName, teams, team, onTeam }) {
  return (
    <Box sx={{ display: "flex", alignItems: "center", gap: 1.5, mb: 1, flexShrink: 0 }}>
      {onBack && <Button variant="outlined" size="small" onClick={onBack}>← Geri</Button>}
      <Box sx={{ ml: "auto" }}>
        {teams
          ? <Choice label="Ekip" value={team} onChange={onTeam} options={teams} empty="Tüm ekiplerim" />
          : teamName && <Typography variant="body2" color="text.secondary">{teamName}</Typography>}
      </Box>
    </Box>
  );
}
