import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Chip from "@mui/material/Chip";
import Link from "@mui/material/Link";
import Paper from "@mui/material/Paper";
import Typography from "@mui/material/Typography";
import { DataTable, Header, useAttempt } from "../../components/ui.jsx";

const STATE = { pending: ["Bekliyor", "default"], approved: ["Onaylandı", "success"], rejected: ["Reddedildi", "error"] };
const code = (text) => ({ text, node: <Box component="code" sx={{ wordBreak: "break-all" }}>{text}</Box> });

export default function ProposalsPage({ proposals, sorting, compare, canDesign, onDecide }) {
  const [error, attempt] = useAttempt();
  const rows = proposals.map((p) => ({
    key: p.id,
    cells: [
      { text: p.test, node: <Link href={`#/runs/${p.run_id}`} underline="hover">{p.test}</Link> },
      code(p.old), code(p.new), { text: `%${p.confidence}` }, { text: p.reason },
      { text: STATE[p.status][0], node: <Chip size="small" variant="outlined" color={STATE[p.status][1]} label={STATE[p.status][0]} /> },
    ],
    actions: p.status === "pending" && canDesign ? (
      <Box sx={{ display: "flex", gap: 1, justifyContent: "flex-end" }}>
        <Button size="small" variant="contained" onClick={attempt(() => onDecide(p.id, "approve"))}>Onayla</Button>
        <Button size="small" color="error" onClick={attempt(() => onDecide(p.id, "reject"))}>Reddet</Button>
      </Box>
    ) : p.decided_by || "",
  }));
  return (
    <>
      <Header title="Öneriler" />
      <Typography color="text.secondary">
        Bulunamayan öğeler için yapay zekânın önerdiği yeni hedefler. Onaylarsanız senaryoya yeni bir sürüm eklenir; eski koşumun sonucu değişmez.
      </Typography>
      {error}
      <Paper sx={{ p: 2, display: "flex", flexDirection: "column", flex: 1, minHeight: 320 }}>
        <DataTable id="proposals" columns={["Test", "Eski hedef", "Yeni hedef", "Güven", "Gerekçe", "Durum"]} rows={rows} actions
          sorting={sorting} compare={compare} empty="Henüz öneri yok. Öğe bulunamayan bir koşumda 'Yeni hedef öner' butonunu kullanın." />
      </Paper>
    </>
  );
}
