"use strict";
// İyileştirme önerileri: eski -> yeni hedef; insan onaylamadan hiçbir şey değişmez.
const PROPOSAL_STATE = { pending: ["Bekliyor", "queued"], approved: ["Onaylandı", "passed"], rejected: ["Reddedildi", "failed"] };

async function proposalsPage() {
  const list = await api("/proposals");
  const notice = h("p", { class: "notice", role: "alert" });
  const decide = (id, verb) => action(notice, async () => {
    await api(`/proposals/${id}/${verb}`, "POST");
    render();
  });
  return [
    head("Öneriler"),
    h("p", { class: "muted" }, "Bulunamayan öğeler için yapay zekânın önerdiği yeni hedefler. Onaylarsanız senaryoya yeni bir sürüm eklenir; eski koşumun sonucu değişmez."),
    notice,
    panel(null, table(["Test", "Eski hedef", "Yeni hedef", "Güven", "Gerekçe", "Durum", ""],
      list.map((p) => [h("a", { href: `#/runs/${p.run_id}` }, p.test), h("code", {}, p.old), h("code", {}, p.new),
        `%${p.confidence}`, p.reason,
        h("span", { class: `badge ${PROPOSAL_STATE[p.status][1]}` }, PROPOSAL_STATE[p.status][0]),
        p.status === "pending" && can("designer")
          ? h("div", { class: "actions" }, h("button", { class: "primary", onclick: decide(p.id, "approve") }, "Onayla"),
            h("button", { onclick: decide(p.id, "reject") }, "Reddet"))
          : p.decided_by || ""]),
      "Henüz öneri yok. Öğe bulunamayan bir koşumda 'Yeni hedef öner' düğmesini kullanın.")),
  ];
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
