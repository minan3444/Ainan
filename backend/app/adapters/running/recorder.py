"""Kayıt ederek senaryo oluşturma (`tap record <adres>`).

Kullanıcı açılan tarayıcıda ekranı kullanır; tıklama, yazma, seçme ve Enter adımlara dönüşür.
Alt + tıklama doğrulama ekler: rakamlı veya sayfada tekrar eden yazıda "metni içermeli", diğerlerinde
"görünür olmalı". Parola ve benzeri alanların değeri sayfadan hiç
alınmaz; yerine {{secret:...}} yazılır.
"""
import time
from collections.abc import Callable
from pathlib import Path

import yaml
from playwright.sync_api import Error, Page

from app.adapters.ops.config import Config
from app.adapters.running.runners.web import WebRunner
from app.domain.model import TestCase

MAX_SECONDS = 1800  # açık unutulan kayıt penceresi kapanır

SCRIPT = r"""
(() => {
  if (window !== window.top) return;  // iframe içi adımlar koşulamaz
  const SENSITIVE = /pass|şifre|sifre|parola|\bpin\b|cvv|cvc|kart|card|tckn|kimlik|iban|otp|token/i;
  const ROLES = { BUTTON: "button", A: "link" };
  const clean = (s) => (s || "").replace(/\s+/g, " ").trim();
  const roleOf = (el) => el.getAttribute("role") || ROLES[el.tagName]
    || (el.tagName === "INPUT" && ["submit", "button", "reset"].includes(el.type) ? "button" : null)
    || (el.tagName === "INPUT" && ["checkbox", "radio"].includes(el.type) ? el.type : null);
  const labelOf = (el) => {
    if (el.getAttribute("aria-label")) return clean(el.getAttribute("aria-label"));
    const label = el.labels && el.labels[0];
    if (!label) return "";
    const copy = label.cloneNode(true);
    copy.querySelectorAll("input, select, textarea").forEach((n) => n.remove());
    return clean(copy.textContent);
  };
  const nameOf = (el) => labelOf(el) || clean(el.tagName === "INPUT" ? el.value : el.innerText)
    || clean(el.getAttribute("title")) || clean(el.querySelector("img[alt]")?.alt);
  const cssOf = (el) => {
    if (el.id) return `#${CSS.escape(el.id)}`;
    if (el.name) return `${el.tagName.toLowerCase()}[name="${CSS.escape(el.name)}"]`;
    const parts = [];
    for (let node = el; node && node !== document.body; node = node.parentElement) {
      if (node.id) { parts.unshift(`#${CSS.escape(node.id)}`); break; }
      const same = [...node.parentElement.children].filter((c) => c.tagName === node.tagName);
      parts.unshift(node.tagName.toLowerCase() + (same.length > 1 ? `:nth-of-type(${same.indexOf(node) + 1})` : ""));
    }
    return parts.join(" > ");
  };
  const numbered = (target, el, matches) => {
    if (matches.length > 1) target.nth = matches.indexOf(el);
    return target;
  };
  const targetOf = (el) => {
    const testId = el.getAttribute("data-testid");
    if (testId) return { test_id: testId };
    const role = roleOf(el), name = role ? nameOf(el) : "";
    if (role && name && name.length <= 80) {
      const all = [...document.querySelectorAll("*")].filter((n) => roleOf(n) === role && nameOf(n) === name
        && n.getClientRects().length);
      return numbered({ role, name }, el, all);
    }
    if (el.matches("input, select, textarea")) {
      const label = labelOf(el);
      if (label) return numbered({ label }, el,
        [...document.querySelectorAll("input, select, textarea")].filter((n) => labelOf(n) === label));
    }
    const text = el.children.length === 0 ? clean(el.textContent) : "";
    if (text && text.length <= 80 && [...document.querySelectorAll("body *")]
        .filter((n) => n.children.length === 0 && clean(n.textContent) === text).length === 1) return { text };
    return { css: cssOf(el) };
  };
  // Tekrar eden veya rakamlı yazıda yalnız görünürlük değere bakmaz: yer (css) + değer yazılır.
  const checkOf = (el) => {
    const text = el.matches("input, select, textarea, body, html") ? "" : clean(el.textContent);
    const once = () => [...document.querySelectorAll("body *")]
      .filter((n) => n.children.length === 0 && clean(n.textContent) === text).length === 1;
    return text && text.length <= 80 && (/\d/.test(text) || !once())
      ? { action: "assert_text", target: { css: cssOf(el) }, value: text }
      : { action: "assert_visible", target: targetOf(el) };
  };
  const send = (step) => window.tapRecord(step);
  const isText = (el) => el.matches("textarea, select, input") &&
    !["submit", "button", "reset", "checkbox", "radio"].includes(el.type);
  let dirty = null;  // yazıldı ama "change" henüz gelmedi
  const flush = (except) => { if (dirty && dirty !== except) fill(dirty); };
  document.addEventListener("input", (e) => {
    if (e.target.matches && e.target.matches("input, textarea") && isText(e.target) && e.target.type !== "file") {
      flush(e.target);
      dirty = e.target;
    }
  }, true);
  const fill = (el) => {
    if (dirty === el) dirty = null;
    if (el.tagName === "SELECT") {
      flush();
      return send({ action: "select", target: targetOf(el), value: clean(el.selectedOptions[0]?.text) });
    }
    if (el.__tapValue === el.value) return;
    el.__tapValue = el.value;
    const hint = `${el.type} ${el.name} ${el.id} ${el.autocomplete} ${labelOf(el)}`;
    const secret = el.type === "password" || SENSITIVE.test(hint);
    // Gizli alanın değeri sayfadan dışarı hiç çıkmaz.
    send({ action: "fill", target: targetOf(el), value: secret ? null : el.value,
           secret: secret ? (el.name || el.id || "parola") : null });
  };
  let entered = false;
  document.addEventListener("change", (e) => {
    const el = e.target;
    if (el.matches && isText(el) && el.type !== "file") fill(el);
  }, true);
  document.addEventListener("keydown", (e) => {
    const el = e.target;
    if (e.key !== "Enter" || !el.matches || !el.matches("input") || !isText(el)) return;
    fill(el);
    send({ action: "press", target: targetOf(el), value: "Enter" });
    entered = true;
    setTimeout(() => (entered = false), 0);
  }, true);
  document.addEventListener("click", (e) => {
    const origin = e.target;
    if (e.altKey) {  // doğrulama ekle; sayfa tepki vermesin
      flush();
      e.preventDefault();
      e.stopPropagation();
      return send(checkOf(origin));
    }
    if (entered && e.detail === 0) return;  // Enter'ın tetiklediği düğme tıklaması
    const el = origin.closest("button, a, [role], input, select, textarea, label, summary") || origin;
    if (el.tagName === "LABEL" && el.control) return;  // asıl alanın tıklaması ayrıca gelir
    if (isText(el) || el === document.body || el === document.documentElement) return;
    flush();
    send({ action: "click", target: targetOf(el) });
  }, true);
})();
"""


def _secret_name(raw: str) -> str:
    name = "".join(c if c.isascii() and c.isalnum() else "_" for c in raw.lower()).strip("_")
    return name or "parola"


def _clean_step(data: dict) -> dict:
    """Sayfadaki betikler de bu kanalı çağırabilir: yalnız kayda ait eylemler ve düz değer kabul edilir."""
    if data.get("action") not in ("click", "fill", "select", "press", "assert_visible", "assert_text"):
        raise ValueError("kayıtta beklenmeyen eylem")
    step = {"action": data["action"], "target": data["target"]}
    if "{{" in str(data.get("value") or ""):
        raise ValueError("kayıtta {{ }} içeren değer alınamaz")
    if data.get("secret"):
        step["value"] = f"{{{{secret:{_secret_name(data['secret'])}}}}}"
    elif data.get("value") is not None:
        step["value"] = data["value"]
    return step


def record(config: Config, url: str, name: str, work_dir: Path,
           drive: Callable[[Page], None] | None = None) -> str:
    """Senaryoyu YAML metni olarak döner. drive verilirse (test) tarayıcı görünmez koşar."""
    if not config.policy.allows(url):
        raise PermissionError("adres izin listesinde değil (config/tap.yaml)")
    steps: list[dict] = [{"action": "goto", "url": url}]
    last_url = url
    with WebRunner(config, work_dir, headless=drive is not None) as runner:
        context = runner.page.context
        context.expose_binding("tapRecord", lambda source, data: steps.append(_clean_step(data)))
        context.add_init_script(SCRIPT)
        runner.page.goto(url)
        if drive:
            drive(runner.page)
            runner.page.wait_for_timeout(300)
            last_url = runner.page.url
        else:
            deadline = time.monotonic() + MAX_SECONDS
            try:  # kullanıcı pencereyi kapatana kadar
                while context.pages and time.monotonic() < deadline:
                    last_url = context.pages[-1].url
                    context.pages[-1].wait_for_timeout(200)
            except Error:
                pass
    if not any(step["action"].startswith("assert") for step in steps):
        tail = last_url.split("?")[0].rstrip("/").rsplit("/", 1)[-1]
        steps.append({"action": "assert_url", "value": tail})
    case = {"name": name, "steps": steps}
    TestCase.model_validate(case)
    return to_yaml(case)


def to_yaml(case: dict) -> str:
    return yaml.safe_dump(case, allow_unicode=True, sort_keys=False)
