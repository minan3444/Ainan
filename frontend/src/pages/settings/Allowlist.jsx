import AddIcon from "@mui/icons-material/Add";
import DeleteIcon from "@mui/icons-material/DeleteOutlined";
import EditIcon from "@mui/icons-material/EditOutlined";
import LockIcon from "@mui/icons-material/LockOutlined";
import SearchIcon from "@mui/icons-material/Search";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Chip from "@mui/material/Chip";
import Drawer from "@mui/material/Drawer";
import IconButton from "@mui/material/IconButton";
import InputAdornment from "@mui/material/InputAdornment";
import Paper from "@mui/material/Paper";
import Table from "@mui/material/Table";
import TableBody from "@mui/material/TableBody";
import TableCell from "@mui/material/TableCell";
import TableContainer from "@mui/material/TableContainer";
import TableHead from "@mui/material/TableHead";
import TablePagination from "@mui/material/TablePagination";
import TableRow from "@mui/material/TableRow";
import TextField from "@mui/material/TextField";
import ToggleButton from "@mui/material/ToggleButton";
import ToggleButtonGroup from "@mui/material/ToggleButtonGroup";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { useState } from "react";
import { Message, problemKind } from "../../components/messages.jsx";
import { confirm } from "../../lib/dialogs.jsx";
import AddressDrawer, { KINDS } from "./AddressDrawer.jsx";

const surface = { border: "1px solid var(--line)", borderRadius: "14px", boxShadow: "none", overflow: "hidden", flexShrink: 0 };
const head = { fontSize: 12, fontWeight: 600, textTransform: "none", letterSpacing: 0, color: "text.secondary", whiteSpace: "nowrap" };
const COLUMNS = ["Domain / Adres", "Tür", "Açıklama", "Ekleyen", "Eklenme Tarihi", "İşlemler"];

function Stat({ label, value, note }) {
  return (
    <Box sx={{ flex: "1 1 150px", px: 2.5, py: 1.75, borderLeft: "1px solid var(--line)", ml: "-1px" }}>
      <Typography variant="body2" color="text.secondary">{label}</Typography>
      <Box sx={{ display: "flex", alignItems: "baseline", gap: 1 }}>
        <Typography sx={{ fontSize: 26, fontWeight: 650, lineHeight: 1.3 }}>{value}</Typography>
        <Typography variant="caption" color="text.secondary">{note}</Typography>
      </Box>
    </Box>
  );
}

export default function Allowlist({ allowlist, api }) {
  const [data, setData] = useState(allowlist);
  const [search, setSearch] = useState("");
  const [kind, setKind] = useState("all");
  const [page, setPage] = useState(0);
  const [perPage, setPerPage] = useState(10);
  const [editing, setEditing] = useState(null); // {} = yeni kayıt
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false); // kayıt sürerken panel kapanmaz, hata kaybolmaz
  const [notice, setNotice] = useState(null);

  const { items, editable } = data;
  const wanted = search.trim().toLowerCase(); // "tr" kuralı "API"yi "apı" yapar
  const found = items.filter((i) => (kind === "all" || i.kind === kind) && `${i.host} ${i.note}`.toLowerCase().includes(wanted));
  const current = Math.min(page, Math.max(0, Math.ceil(found.length / perPage) - 1));
  const count = (test) => items.filter(test).length;
  const reload = async () => setData(await api("/allowlist"));

  const edit = (item) => { setEditing(item); setOpen(true); };
  const save = async ({ id, kind: target, address, note }) => {
    if (id) await api(`/allowlist/${id}`, "PUT", { kind: target, host: address, note });
    else {
      const { added } = await api("/allowlist", "POST", { kind: target, text: `${address} ${note.replace(/[\s\u0000-\u001f\u007f-\u009f]+/g, " ")}` }); // sunucu satır satır okur: açıklama ikinci adres olamaz
      if (!added) throw new Error("Bu adres bu türde zaten listede.");
    }
    await reload();
    setOpen(false);
    setNotice(["success", id ? "Adres güncellendi" : "Adres eklendi"]);
  };
  const remove = async (item) => {
    if (!await confirm(`${item.host} listeden silinsin mi? Bu adrese giden testler çalışmaz.`)) return;
    try {
      await api(`/allowlist/${item.id}`, "DELETE");
      await reload();
      setNotice(["success", `${item.host} silindi`]);
    } catch (error) {
      setNotice([problemKind(error), error.message]);
    }
  };

  return (
    <>
      <Box sx={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 2, flexWrap: "wrap" }}>
        <Box>
          <Typography component="h2" sx={{ fontSize: 20, fontWeight: 650, m: 0 }}>İzin Verilen Siteler</Typography>
          <Typography variant="body2" color="text.secondary">Test otomasyonunun erişebileceği adresleri yönetin.</Typography>
        </Box>
        {editable && <Button variant="contained" size="large" disableElevation startIcon={<AddIcon />} onClick={() => edit({})}>Adres Ekle</Button>}
      </Box>
      {!editable && (
        <Typography variant="body2" color="text.secondary">
          Bu kurulumda liste yalnız config/tap.yaml dosyasından değiştirilir. Arayüzden eklemek için dosyada allowlist_editable: true yapıp uygulamayı yeniden başlatın.
        </Typography>
      )}

      <Paper sx={{ ...surface, display: "flex", flexWrap: "wrap" }}>
        <Stat label="Toplam İzinli Adres" value={items.length} note="adres" />
        <Stat label="Test Edilen Siteler" value={count((i) => i.kind === "test")} note={`${count((i) => i.kind === "integration")} entegrasyon sunucusu`} />
        <Stat label="Sistem Tanımlı Adresler" value={count((i) => !i.id)} note="kurulum dosyasından" />
      </Paper>

      <Paper sx={surface}>
        <Box sx={{ display: "flex", gap: 1.5, p: 2, flexWrap: "wrap", alignItems: "center" }}>
          <TextField size="small" placeholder="Adres veya açıklama ara" value={search}
            onChange={(e) => { setSearch(e.target.value); setPage(0); }} sx={{ flex: "1 1 260px", maxWidth: 360 }}
            slotProps={{ htmlInput: { "aria-label": "Adres ara" },
              input: { startAdornment: <InputAdornment position="start"><SearchIcon fontSize="small" /></InputAdornment> } }} />
          <ToggleButtonGroup size="small" exclusive color="primary" value={kind} aria-label="Tür süzgeci"
            onChange={(e, v) => { if (v) { setKind(v); setPage(0); } }} sx={{ ml: "auto" }}>
            <ToggleButton value="all" sx={{ px: 2 }}>Tümü</ToggleButton>
            {Object.entries(KINDS).map(([key, label]) => <ToggleButton key={key} value={key} sx={{ px: 2 }}>{label}</ToggleButton>)}
          </ToggleButtonGroup>
        </Box>
        <TableContainer sx={{ borderTop: "1px solid var(--line)" }}>
          {/* app.css son sütunu sağa yapıştırır; bu tabloda gerek yok */}
          <Table size="small" sx={{ minWidth: 820, "& td": { py: 1.25 }, "&& td, && th": { position: "static", width: "auto" } }}>
            <TableHead>
              <TableRow>{COLUMNS.map((c) => <TableCell key={c} sx={head} align={c === "İşlemler" ? "right" : "left"}>{c}</TableCell>)}</TableRow>
            </TableHead>
            <TableBody>
              {found.slice(current * perPage, (current + 1) * perPage).map((item) => (
                <TableRow key={item.id ?? `${item.kind}-${item.host}`} hover>
                  <TableCell sx={{ fontWeight: 600 }}>{item.host}</TableCell>
                  <TableCell><Chip size="small" variant="outlined" color={item.kind === "test" ? "primary" : "default"} label={KINDS[item.kind]} /></TableCell>
                  <TableCell sx={{ color: "text.secondary", minWidth: 190 }}>{item.note || "—"}</TableCell>
                  <TableCell>{item.id ? item.added_by : "Sistem"}</TableCell>
                  <TableCell sx={{ color: "text.secondary", whiteSpace: "nowrap" }}>{item.created_at ? new Date(item.created_at).toLocaleDateString("tr-TR") : "—"}</TableCell>
                  <TableCell align="right" sx={{ whiteSpace: "nowrap" }}>
                    {!item.id && (
                      <Tooltip title="Kurulum dosyasında tanımlı; buradan değiştirilemez">
                        <LockIcon fontSize="small" sx={{ color: "text.disabled", mr: 0.75, verticalAlign: "middle" }} />
                      </Tooltip>
                    )}
                    {item.id && editable && (
                      <>
                        <Tooltip title="Düzenle"><IconButton size="small" aria-label={`${item.host} düzenle`} onClick={() => edit(item)}><EditIcon fontSize="small" /></IconButton></Tooltip>
                        <Tooltip title="Sil"><IconButton size="small" aria-label={`${item.host} sil`} sx={{ "&:hover": { color: "error.main" } }}
                          onClick={() => remove(item)}><DeleteIcon fontSize="small" /></IconButton></Tooltip>
                      </>
                    )}
                  </TableCell>
                </TableRow>
              ))}
              {!found.length && (
                <TableRow><TableCell colSpan={COLUMNS.length} align="center" sx={{ py: "40px !important", color: "text.secondary" }}>
                  {items.length ? <>Aramanıza uyan adres yok. <Button size="small" onClick={() => { setSearch(""); setKind("all"); }}>Süzgeci temizle</Button></> : "Henüz adres yok."}
                </TableCell></TableRow>
              )}
            </TableBody>
          </Table>
        </TableContainer>
        <TablePagination component="div" count={found.length} page={current} rowsPerPage={perPage} rowsPerPageOptions={[10, 25, 50]}
          onPageChange={(e, value) => setPage(value)} onRowsPerPageChange={(e) => { setPerPage(Number(e.target.value)); setPage(0); }}
          labelRowsPerPage="Sayfa başına" labelDisplayedRows={({ from, to, count: total }) => `${from}–${to} / ${total}`} />
      </Paper>

      <Drawer anchor="right" open={open} slotProps={{ paper: { sx: { width: 440, maxWidth: "100%" } } }}>
        {editing && <AddressDrawer key={editing.id || "new"} item={editing} busy={busy} setBusy={setBusy} onClose={() => setOpen(false)} onSave={save} />}
      </Drawer>
      {notice && <Message kind={notice[0]} text={notice[1]} onClose={() => setNotice(null)} />}
    </>
  );
}
