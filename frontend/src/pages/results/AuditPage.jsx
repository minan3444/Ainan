import Chip from "@mui/material/Chip";
import Paper from "@mui/material/Paper";
import { DataTable, Header } from "../../components/ui.jsx";

export default function AuditPage({ intact, entries, sorting, compare }) {
  return (
    <>
      <Header title="Denetim kaydı">
        <Chip color={intact ? "success" : "error"} variant="outlined" label={intact ? "Zincir sağlam" : "ZİNCİR BOZUK"} />
      </Header>
      <Paper sx={{ p: 2, display: "flex", flexDirection: "column", flex: 1, minHeight: 320 }}>
        <DataTable id="audit" columns={["Zaman", "Kim", "İşlem", "Ayrıntı"]} sorting={sorting} compare={compare} empty="Kayıt yok."
          rows={entries.map((e, index) => ({ key: index, cells: [{ text: e.when }, { text: e.actor }, { text: e.action }, { text: e.detail }] }))} />
      </Paper>
    </>
  );
}
