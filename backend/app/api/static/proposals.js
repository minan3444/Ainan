"use strict";
// İyileştirme önerileri: eski -> yeni hedef; insan onaylamadan hiçbir şey değişmez. Ekran: frontend/src/ProposalsPage.jsx
async function proposalsPage() {
  const proposals = await api("/proposals");
  return mountPage("proposals", { proposals,
    onDecide: async (id, verb) => { await api(`/proposals/${id}/${verb}`, "POST"); render(); } });
}

function suggestButton(run, step) {
  const notice = h("span", { class: "muted", role: "status" });
  return h("div", { class: "actions" }, h("button", { type: "button", onclick: action(notice, async () => {
    notice.textContent = "Yapay zekâ bakıyor…";
    const reply = await api(`/runs/${run}/steps/${step}/proposal`, "POST");
    if (reply.proposal) location.hash = "#/proposals";
    else notice.textContent = "Model uygun bir öğe bulamadı.";
  }) }, "Yeni hedef öner (yapay zekâ)"), notice);
}

// Açıklama kaydedilmez ve sonucu değiştirmez; yalnız istenince üretilir.
function explainButton(run) {
  const notice = h("span", { class: "muted", role: "status" });
  const output = h("div");
  const button = h("button", { type: "button" }, "Hatayı açıkla");
  button.addEventListener("click", action(notice, async () => {
    button.disabled = true;
    notice.textContent = "Üretiliyor…";
    try {
      const reply = await api(`/runs/${run}/explanation`, "POST");
      output.replaceChildren(h("p", {}, reply.explanation), h("p", {}, `Öneri: ${reply.suggestion}`),
        h("p", { class: "muted" }, "Yapay zekâ önerisidir; yanlış olabilir. Sonucu değiştirmez."));
      notice.textContent = "";
    } finally { button.disabled = false; }
  }));
  return h("div", {}, h("div", { class: "actions" }, button, notice), output);
}
