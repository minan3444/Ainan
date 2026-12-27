// Ayarlar ve Entegrasyonlar: solda başlık listesi, sağda seçilen başlığın içeriği. Adres: #/<sayfa>/<bölüm>
import Box from "@mui/material/Box";
import List from "@mui/material/List";
import ListItemButton from "@mui/material/ListItemButton";
import ListSubheader from "@mui/material/ListSubheader";
import Paper from "@mui/material/Paper";
import Typography from "@mui/material/Typography";
import { CardTitle, Header } from "./ui.jsx";

export default function Sections({ page, title, sections, current, children }) {
  return (
    <>
      <Header title={title} />
      <div className="sections">
        <Paper component="nav" className="menu" aria-label={`${title} bölümleri`} sx={{ p: 1 }}>
          <List dense disablePadding>
            {sections.map(([key, label, group], i) => [
              group && group !== sections[i - 1]?.[2] && <ListSubheader key={group} disableSticky sx={{ bgcolor: "transparent", lineHeight: "32px" }}>{group}</ListSubheader>,
              <ListItemButton key={key} component="a" href={`#/${page}/${key}`} selected={key === current}
                aria-current={key === current ? "page" : undefined} sx={{ borderRadius: 2 }}>{label}</ListItemButton>,
            ])}
          </List>
        </Paper>
        <Box className="sections-content" sx={{ display: "flex", flexDirection: "column", gap: 1.5, maxWidth: 1100 }}>{children}</Box>
      </div>
    </>
  );
}

export const Card = ({ title, children }) => (
  <Paper sx={{ p: 2, display: "flex", flexDirection: "column", gap: 1.5, flexShrink: 0, overflow: "auto" }}>
    <CardTitle>{title}</CardTitle>
    {children}
  </Paper>
);

export const Muted = ({ children }) => <Typography variant="body2" color="text.secondary">{children}</Typography>;
