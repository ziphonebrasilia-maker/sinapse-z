"use strict";
// Sinapse Z — UI da demo. Sem estado sensível no cliente; tudo vem do servidor local.

const H = {"Content-Type": "application/json", "X-Sinapse-Lab": "local-demo"};

async function api(path, body) {
  const opt = body === undefined
    ? {headers: {"X-Sinapse-Lab": "local-demo"}}
    : {method: "POST", headers: H, body: JSON.stringify(body)};
  const r = await fetch(path, opt);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || ("Erro " + r.status));
  return data;
}

function esc(s) {
  return String(s).replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
}
// destaca rótulos redigidos [LABEL#n] / [SEGREDO] / [CAMINHO]
function mark(text) {
  return esc(text).replace(/\[[A-Z]+(?:#\d+)?\]/g, m => `<span class="tag">${m}</span>`);
}
function el(tag, cls, html) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (html !== undefined) e.innerHTML = html;
  return e;
}

/* ---------- 1. Sanitização ---------- */
const sanOut = document.getElementById("san-out");
const sanCounts = document.getElementById("san-counts");
document.getElementById("san-go").addEventListener("click", async () => {
  try {
    const {clean, info} = await api("/api/sanitize", {text: document.getElementById("san-in").value});
    sanCounts.innerHTML =
      `<span class="pill">infra <b>${info.infra}</b></span>` +
      `<span class="pill">PII <b>${info.pii}</b></span>` +
      `<span class="pill">nomes <b>${info.nomes}</b></span>` +
      `<span class="pill">portão <b>${info.gate_ok ? "ok" : "reteve"}</b></span>`;
    sanOut.innerHTML = `<div class="mono">${mark(clean)}</div>` +
      (info.held ? `<div class="held">⚠ retido para revisão: ${info.residuos.join(", ") || "homógrafo ambíguo"}</div>` : "");
    sanOut.classList.remove("hidden");
  } catch (e) { sanOut.innerHTML = `<span class="held">${esc(e.message)}</span>`; sanOut.classList.remove("hidden"); }
});

/* ---------- 2. Captura e revisão ---------- */
let FIX = [];
const capSel = document.getElementById("cap-sel");
const capItems = document.getElementById("cap-items");
const capSanit = document.getElementById("cap-sanit");

async function loadFixtures() {
  const d = await api("/api/fixtures");
  FIX = d.conversas || [];
  capSel.innerHTML = FIX.map((c, i) => `<option value="${i}">${esc(c.title)}</option>`).join("");
}

function renderItems(res) {
  capSanit.innerHTML =
    `<span class="pill">infra <b>${res.sanit.infra}</b></span>` +
    `<span class="pill">PII <b>${res.sanit.pii}</b></span>` +
    `<span class="pill">nomes <b>${res.sanit.nomes}</b></span>`;
  capItems.innerHTML = "";
  res.items.forEach(it => {
    const aprovavel = it.kind === "decisao" || it.kind === "regra";
    const card = el("div", "item");
    card.innerHTML =
      `<span class="kind ${it.kind}">${it.kind}</span>` +
      `<div class="txt">${esc(it.text)}</div>` +
      `<div class="quote">turno ${it.turn} · “${esc(it.quote)}”</div>`;
    if (aprovavel) {
      const box = el("div", "appbox");
      const inp = el("input"); inp.type = "text"; inp.value = it.text;
      const btn = el("button", "primary", "Aprovar");
      const st = el("div", "state no", "pendente");
      btn.addEventListener("click", async () => {
        try {
          await api("/api/approve", {source_id: res.source_id, version: res.version, item_id: it.id, text: inp.value});
          card.classList.add("approved"); st.className = "state"; st.textContent = "✓ aprovado — virou conhecimento";
          btn.disabled = true; inp.disabled = true;
          loadVault();
        } catch (e) { st.className = "state no"; st.textContent = e.message; }
      });
      box.append(inp, btn); card.append(box, st);
    } else {
      card.append(el("div", "state no", "ideia/pendência não vira conhecimento aprovado"));
    }
    capItems.append(card);
  });
}

document.getElementById("cap-go").addEventListener("click", async () => {
  try {
    const conv = FIX[parseInt(capSel.value, 10)];
    const res = await api("/api/capture", conv);
    renderItems(res);
  } catch (e) { capItems.innerHTML = `<span class="held">${esc(e.message)}</span>`; }
});

/* ---------- 3. Recall ativo ---------- */
const rcIn = document.getElementById("rc-in");
const rcOut = document.getElementById("rc-out");
const EXEMPLOS = [
  "como a gente distribui os leads?",
  "qual a chave do lead, telefone ou nome?",
  "como funciona a privacidade e o homógrafo?",
  "e aí, tudo certo? próximo passo de hoje?"
];
const rcEx = document.getElementById("rc-ex");
EXEMPLOS.forEach(q => {
  const c = el("span", "chip", esc(q));
  c.addEventListener("click", () => { rcIn.value = q; runRecall(); });
  rcEx.append(c);
});

async function runRecall() {
  try {
    const res = await api("/api/recall", {prompt: rcIn.value});
    if (res.hits && res.hits.length) {
      const lis = res.hits.map(h => {
        const flag = h.classe === "CANDIDATO" ? ` <span class="flag">⚠ pendente</span>` : "";
        return `<li>[${h.classe}]${flag} <b>${esc(h.titulo)}</b> <span class="meta">(${esc(h.data)})</span> — termos: ${esc(h.termos.join(", "))}</li>`;
      }).join("");
      rcOut.innerHTML = `<div class="brain"><h3>🧠 Memória do Sinapse Z sobre este tema</h3><ul>${lis}</ul>` +
        `<div class="foot">Só metadados — abra a nota no cofre se precisar do conteúdo. Read-only, custo zero.</div></div>`;
    } else {
      const motivo = {"curto": "mensagem curta", "sem-termos-de-conteudo": "só palavras de conversa",
                      "so-termos-genericos": "termos comuns demais", "sem-nota-forte": "nada forte no cofre"}[res.motivo] || res.motivo;
      rcOut.innerHTML = `<div class="silence">🤫 silêncio — ${esc(motivo)}. (nenhum metadado injetado)</div>`;
    }
    rcOut.classList.remove("hidden");
  } catch (e) { rcOut.innerHTML = `<span class="held">${esc(e.message)}</span>`; rcOut.classList.remove("hidden"); }
}
document.getElementById("rc-go").addEventListener("click", runRecall);
rcIn.addEventListener("keydown", e => { if (e.key === "Enter") runRecall(); });

/* ---------- 4. Cofre ---------- */
const vaultList = document.getElementById("vault-list");
async function loadVault() {
  try {
    const d = await api("/api/vault");
    vaultList.innerHTML = (d.notas || []).map(n => {
      const cand = n.classe === "CANDIDATO";
      return `<div class="note"><div class="h"><span class="id">${esc(n.id)}</span>` +
        `<span class="st ${cand ? "cand" : ""}">${esc(n.estado)}</span></div>` +
        `<div class="meta">${esc(n.titulo)}</div>` +
        `<div class="body">${esc(n.corpo)}</div>` +
        `<div class="meta">fonte: ${esc(n.fonte)} · ${esc(n.data)}</div></div>`;
    }).join("");
  } catch (e) { vaultList.innerHTML = `<span class="held">${esc(e.message)}</span>`; }
}
document.getElementById("vault-go").addEventListener("click", loadVault);

/* init */
loadFixtures().catch(() => {});
loadVault().catch(() => {});
