// Form ile adım yazma: test düzenleyici ve ortak adımlar ekranı kullanır. steps dizisi yerinde değişir.
import DragIcon from "@mui/icons-material/DragIndicator";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Checkbox from "@mui/material/Checkbox";
import FormControlLabel from "@mui/material/FormControlLabel";
import IconButton from "@mui/material/IconButton";
import TextField from "@mui/material/TextField";
import { useReducer, useRef, useState } from "react";
import { Choice, bar } from "./ui.jsx";
import { Message } from "./messages.jsx";

const ids = new WeakMap(); // satır kimliği adım nesnesine bağlı: taşınan satır içeriğini korur
let lastId = 0;
const keyOf = (step) => ids.get(step) || ids.set(step, ++lastId).get(step);

const LEVELS = [["critical", "yalnız kritik"], ["serious", "ciddi ve üstü"], ["moderate", "orta ve üstü"], ["minor", "hepsi"]];
const METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE"].map((m) => [m, m]);
const headerText = (headers) => Object.entries(headers || {}).map(([k, v]) => `${k}: ${v}`).join("\n");
const parseHeaders = (text) => Object.fromEntries(text.split("\n").filter((line) => line.trim()).map((line) => {
  const at = line.indexOf(":");
  return at < 0 ? [line.trim(), ""] : [line.slice(0, at).trim(), line.slice(at + 1).trim()];
}));

function Row({ step, index, blocks, readOnly, apiOnly, home, kit, update, move, replace, pick, tools, drag }) {
  const n = index + 1;
  const input = (label, value, onInput, hint, extra) => (
    <TextField size="small" value={value ?? ""} placeholder={hint || label} disabled={readOnly} sx={{ flex: 1, minWidth: 150 }}
      onChange={(e) => { onInput(e.target.value); update(); }} slotProps={{ htmlInput: { "aria-label": `${label} ${n}` } }} {...extra} />
  );
  const choose = (label, options, value, onChange) => (
    <Choice label={`${label} ${n}`} value={value ?? ""} options={options} sx={{ minWidth: 130 }} disabled={readOnly}
      onChange={(v) => { onChange(v); update(); }} />
  );
  const tick = (label, text, title, checked, onChange) => (
    <FormControlLabel label={text} title={title} sx={{ m: 0, color: "text.secondary" }} control={
      <Checkbox size="small" checked={checked} disabled={readOnly} onChange={(e) => { onChange(e.target.checked); update(); }}
        slotProps={{ input: { "aria-label": `${label} ${n}` } }} />} />
  );
  // Boş bırakılan isteğe bağlı alan adımdan silinir.
  const optional = (key, label, hint, convert = (v) => v) => input(label, step[key], (v) => {
    if (v === "") delete step[key]; else step[key] = convert(v);
  }, hint);
  const set = (key) => (v) => { step[key] = v; };

  const fields = () => {
    if (kit.NO_FIELD.includes(step.action)) return null;
    if (step.action in kit.VALUE_ONLY) return input("Değer", step.value, set("value"), kit.VALUE_ONLY[step.action]);
    switch (step.action) {
      case "goto":
        // Boş kutu "ortamın ana sayfası" demektir; {{base_url}} yazımı kullanıcıya gösterilmez.
        return (<>{input("Adres", step.url === "{{base_url}}" ? "" : step.url, (v) => { step.url = v || "{{base_url}}"; },
          home ? `Ortamın ana sayfası (${home})` : "Ortamın ana sayfası")}
          {tick("Açılır pencereyi kapat", "pop-up kapat", "Sayfada açılır pencere çıkarsa kapatılır", Boolean(step.close_popups),
            (on) => { if (on) step.close_popups = true; else delete step.close_popups; })}</>);
      case "assert_screenshot": return input("Referans adı", step.value, set("value"), "Referans görüntü adı (ör. ana-sayfa)");
      case "assert_accessible": return choose("Düzey", LEVELS, step.value, set("value"));
      case "dialog_answer": // soru kutusuna yazılacak metin YAML'dan verilebilir; listede korunur
        return choose("Cevap", kit.DIALOG_ANSWERS.some(([v]) => v === step.value) ? kit.DIALOG_ANSWERS
          : [...kit.DIALOG_ANSWERS, [step.value, step.value]], step.value, set("value"));
      case "assert_response":
        return (<>{choose("Yöntem", METHODS, step.method || "GET", set("method"))}
          {input("Adres", step.url, set("url"), "Adres")}
          {optional("body", "Gövde", "İstek gövdesi (JSON)")}
          <TextField multiline minRows={2} size="small" defaultValue={headerText(step.headers)} sx={{ flex: "1 1 260px" }}
            placeholder={"Başlıklar, satır başına bir tane\nAuthorization: Bearer {{secret:ad}}"}
            onChange={(e) => { const headers = parseHeaders(e.target.value); if (Object.keys(headers).length) step.headers = headers; else delete step.headers; }}
            slotProps={{ htmlInput: { "aria-label": `Başlıklar ${n}`, spellCheck: false, readOnly } }} />
          {optional("status", "Durum kodu", "200", Number)}
          {optional("value", "Yanıtta geçmeli", "Yanıtta geçmeli")}</>);
      case "swipe": return choose("Yön", kit.SWIPES, step.value, set("value"));
      case "db_value": {
        // Listede olmayan (başka ekibin ya da silinmiş) bağlantı adı görünür kalır.
        const names = !step.source || kit.sources.includes(step.source) ? kit.sources : [...kit.sources, step.source];
        return (<>
          {choose("Veritabanı", [["", names.length ? "Bağlantı seçin" : "Tanımlı bağlantı yok"], ...names.map((x) => [x, x])], step.source, set("source"))}
          {input("Sorgu", step.value, set("value"), "SELECT bakiye FROM hesap WHERE hesap_no = '12345'", { multiline: true, sx: { flex: "3 1 320px" } })}
          {input("Değişken adı", step.save_as, set("save_as"), "Değişken adı (ör. bakiye)")}
        </>);
      }
      case "use": return choose("Blok", blocks.map((b) => [b.name, b.name]), step.value, set("value"));
      default: {
        const kind = kit.targetKind(step.target);
        const named = (k) => kit.NAMED_ROLES.includes(k);
        const main = named(kind) ? step.target.name : kind === "role" ? step.target.role : step.target[kind];
        const target = (k, value, name) => {
          const nth = step.target.nth;
          step.target = named(k) ? { role: k, ...(value && { name: value }) }
            : k === "role" ? { role: value, ...(name && { name }) } : { [k]: value };
          if (nth != null) step.target.nth = nth;
        };
        return (<>
          {choose("Öğe türü", Object.entries(kit.TARGETS), kind, (k) => target(k, main || ""))}
          {input("Öğe", main, (v) => target(kind, v, step.target.name), kind === "role" ? "Rol (ör. heading)" : "Ekranda görünen ad")}
          {kind === "role" && input("Ad", step.target.name, (v) => target("role", step.target.role, v), "Ad (isteğe bağlı)")}
          {step.action in kit.VALUE_HINT && input("Değer", step.value, set("value"), kit.VALUE_HINT[step.action])}
          {step.action === "press" && choose("Tuş", kit.KEYS.map((k) => [k, k]), step.value, set("value"))}
          {input("Sıra", step.target.nth == null ? "" : step.target.nth + 1,
            (v) => { if (Number(v) >= 1) step.target.nth = Number(v) - 1; else delete step.target.nth; }, "Kaçıncı",
            { type: "number", sx: { width: 110 } })}
          {(step.action === "click" || step.action === "hover") && tick("İsteğe bağlı", "isteğe bağlı", "Öğe görünmezse adım atlanır",
            Boolean(step.optional), set("optional"))}
        </>);
      }
    }
  };
  const actions = Object.entries(kit.ACTIONS).filter(([key]) => (key !== "use" || blocks.length) && (!apiOnly || key === "use" || key === "assert_response"));
  return (
    // Satır tutamaçtan sürüklenir; bırakılacağı yer çizgiyle gösterilir.
    <Box onDragOver={drag?.over(index)} onDrop={drag?.drop(index)} onDragLeave={drag?.leave}
      sx={{ ...bar, mb: 1, borderRadius: 1, outline: drag?.target === index ? "2px dashed" : "none", outlineColor: "primary.main" }}>
      {drag && (
        <Box component="span" draggable onDragStart={drag.start(index)} onDragEnd={drag.end} aria-label={`${n}. adımı sürükle`} role="img"
          title="Sürükleyip bırakın" sx={{ display: "flex", cursor: "grab", color: "text.disabled" }}><DragIcon fontSize="small" /></Box>
      )}
      {pick}
      {readOnly ? <Box component="b" sx={{ minWidth: 20, color: "text.secondary" }}>{n}</Box> : (
        // Numarayı değiştirmek adımı o sıraya taşır (Enter ya da başka yere tıklayınca).
        <TextField key={n} size="small" defaultValue={n} title="Sırayı değiştirmek için yeni numarayı yazın" sx={{ width: 52 }}
          onFocus={(e) => e.target.select()} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); e.target.blur(); } }}
          onBlur={(e) => { const to = Math.trunc(Number(e.target.value)); if (to >= 1 && to !== n) move(index, to - 1); else e.target.value = n; }}
          slotProps={{ htmlInput: { "aria-label": `${n}. adımın sırası`, inputMode: "numeric", style: { textAlign: "center" } } }} />
      )}
      {choose("Eylem", actions, step.action, (action) => replace(kit.newStep(action, blocks)))}
      {fields()}
      {tools}
    </Box>
  );
}

export default function StepsEditor({ steps, blocks, readOnly, shareable, apiOnly, home, kit, api, extra }) {
  const [, update] = useReducer((n) => n + 1, 0);
  const [chosen, setChosen] = useState([]);
  const [name, setName] = useState("");
  const [notice, setNotice] = useState("");
  const move = (from, to) => { steps.splice(Math.min(to, steps.length - 1), 0, ...steps.splice(from, 1)); update(); };
  const dragged = useRef(null); // yalnız bu listenin satırları; başka yerden sürüklenen kabul edilmez
  const [target, setTarget] = useState(null);
  const finish = () => { dragged.current = null; setTarget(null); };
  const drag = {
    target,
    start: (i) => (e) => {
      dragged.current = i;
      e.dataTransfer.effectAllowed = "move";
      e.dataTransfer.setData("text/plain", String(i + 1));
      e.dataTransfer.setDragImage(e.currentTarget.parentElement, 12, 12);
    },
    over: (i) => (e) => { if (dragged.current !== null) { e.preventDefault(); setTarget(i); } },
    leave: (e) => { if (!e.currentTarget.contains(e.relatedTarget)) setTarget(null); },
    drop: (i) => (e) => {
      if (dragged.current === null) return;
      e.preventDefault();
      if (dragged.current !== i) move(dragged.current, i);
      finish();
    },
    end: finish,
  };
  const add = (step) => { steps.push(step); update(); };
  const share = async () => {
    try {
      const picked = steps.filter((s) => chosen.includes(s));
      const saved = { name: name.trim(), steps: structuredClone(picked) };
      await api("/blocks", "POST", saved);
      blocks.push(saved);
      // seçilenlerin yerine tek "ortak adım" satırı gelir
      steps.splice(steps.indexOf(picked[0]), 0, { action: "use", value: saved.name });
      picked.forEach((s) => steps.splice(steps.indexOf(s), 1));
      setChosen([]);
      setName("");
      setNotice(`"${saved.name}" ortak adım olarak kaydedildi.`);
    } catch (error) { setNotice(error.message); }
  };
  const tool = (label, symbol, onClick) => <IconButton size="small" aria-label={label} onClick={onClick}>{symbol}</IconButton>;

  return (
    <Box>
      {steps.map((step, i) => (
        <Row key={keyOf(step)} step={step} index={i} blocks={blocks} readOnly={readOnly} apiOnly={apiOnly} home={home} kit={kit} update={update} move={move}
          replace={(next) => { steps[i] = next; }} drag={readOnly ? null : drag}
          pick={shareable && !readOnly && step.action !== "use" && (
            <Checkbox size="small" checked={chosen.includes(step)} slotProps={{ input: { "aria-label": `${i + 1}. adımı seç` } }}
              onChange={(e) => setChosen(e.target.checked ? [...chosen, step] : chosen.filter((s) => s !== step))} />
          )}
          tools={!readOnly && (
            <Box sx={{ ml: "auto", whiteSpace: "nowrap" }}>
              {tool(`${i + 1}. adımı sil`, "✕", () => { steps.splice(i, 1); setChosen(chosen.filter((s) => s !== step)); update(); })}
            </Box>
          )} />
      ))}
      {!readOnly && (
        <Box sx={bar}>
          <Button size="small" variant="outlined" onClick={() => add(kit.newStep(apiOnly ? "assert_response" : "click", blocks))}>+ Adım ekle</Button>
          {shareable && (
            <Button size="small" onClick={() => {
              if (blocks.length) add(kit.newStep("use", blocks));
              else setNotice('Henüz ortak adım yok. Adımları işaretleyip "ortak adım yap" diyerek oluşturun.');
            }}>+ Ortak adım ekle</Button>
          )}
          {extra}
          {notice && <Message text={notice} onClose={() => setNotice("")} />}
        </Box>
      )}
      {shareable && !readOnly && chosen.length > 0 && (
        <Box sx={{ ...bar, mt: 1 }}>
          <TextField size="small" value={name} onChange={(e) => setName(e.target.value)} placeholder="Ortak adım adı (ör. Giriş yap)"
            slotProps={{ htmlInput: { "aria-label": "Ortak adım adı", maxLength: 100 } }} sx={{ minWidth: 260 }} />
          <Button size="small" variant="contained" onClick={share}>Seçilenleri ortak adım yap</Button>
        </Box>
      )}
    </Box>
  );
}
