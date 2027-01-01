// Ortak parçalar: açılır bölüm, dosya seçme, onay penceresi, cihaz hazırlama adımları.
import Box from "@mui/material/Box";
import ExpandMoreIcon from "@mui/icons-material/ExpandMore";
import Accordion from "@mui/material/Accordion";
import AccordionDetails from "@mui/material/AccordionDetails";
import AccordionSummary from "@mui/material/AccordionSummary";
import Button from "@mui/material/Button";
import List from "@mui/material/List";
import ListItem from "@mui/material/ListItem";

export const Fold = ({ title, children }) => (
  <Accordion disableGutters variant="outlined" slotProps={{ transition: { unmountOnExit: true } }} sx={{ flex: "none" }}>
    <AccordionSummary expandIcon={<ExpandMoreIcon />}>{title}</AccordionSummary>
    <AccordionDetails sx={{ display: "flex", flexDirection: "column", gap: 1.5 }}>{children}</AccordionDetails>
  </Accordion>
);

const hidden = { position: "absolute", width: 1, height: 1, opacity: 0, overflow: "hidden" };
export const FilePick = ({ label, accept, onChange, children }) => (
  <Button component="label" variant="outlined" size="small" sx={{ alignSelf: "flex-start" }}>
    {children}
    <Box component="input" type="file" accept={accept} aria-label={label} onChange={onChange} style={hidden} />
  </Button>
);

const STEPS = ["Cihazı hazırlayın: USB ile telefon takın (geliştirici modu açık) veya emülatör / simülatör başlatın.",
  "Aynı makinede Appium sunucusunu başlatın (varsayılan adres http://127.0.0.1:4723).",
  'Cihazlar ekranından ekleyin ve "Bağlantıyı dene" ile doğrulayın. Ayrıntı: docs/KURULUM.md, Mobil.'];
export const DeviceSteps = () => (
  <List component="ol" dense sx={{ listStyle: "decimal", pl: 3, color: "text.secondary" }}>
    {STEPS.map((step) => <ListItem key={step} sx={{ display: "list-item", py: 0, px: 0.5 }}>{step}</ListItem>)}
  </List>
);
