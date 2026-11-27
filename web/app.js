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

/* ---------- 3. Recall ativo — dispara por mensagem ---------- */
const rcIn = document.getElementById("rc-in");
const rcLog = document.getElementById("rc-log");
const rcPlay = document.getElementById("rc-play");
// Conversa de exemplo: alterna papo (silêncio) e tema (🧠), pra mostrar que
// dispara sozinho E sabe calar.
const CONVERSA = [
  "Bom dia! Tudo certo por aí?",
  "Preciso resolver a distribuição dos leads entre os atendentes hoje.",
  "beleza, e qual o próximo passo?",
  "lembra qual é a chave do lead, telefone ou nome?",
  "valeu, mais tarde a gente continua",
  "ah, e como fica a privacidade e o homógrafo no acervo?"
];
const sleep = ms => new Promise(r => setTimeout(r, ms));

function scrollLog() { rcLog.scrollTop = rcLog.scrollHeight; }
function addUser(msg) { rcLog.append(el("div", "msg user", esc(msg))); scrollLog(); }
function addMem(hits) {
  const lis = hits.map(h => {
    const flag = h.classe === "CANDIDATO" ? ` <span class="flag">⚠ pendente</span>` : "";
    // "abrir decisão" é o HUMANO lendo a nota — <details> nativo, sem JS, sem LLM.
    const open = h.corpo
      ? `<details class="note-open"><summary>abrir decisão · ver fonte</summary>` +
        `<div class="note-body">${esc(h.corpo)}</div>` +
        `<div class="note-src">fonte: ${esc(h.fonte || "?")}</div></details>`
      : "";
    return `<li>[${h.classe}]${flag} <b>${esc(h.titulo)}</b> <span class="meta">(${esc(h.data)})</span> — ${esc(h.termos.join(", "))}${open}</li>`;
  }).join("");
  rcLog.append(el("div", "mem", `<div class="memh">🧠 metadados recuperados automaticamente nesta demo (referências do cofre — nenhum LLM recebe isto; clique para abrir a nota e a fonte)</div><ul>${lis}</ul>`));
  scrollLog();
}
function addSil(motivo) {
  const m = {"curto": "mensagem curta", "sem-termos-de-conteudo": "só palavras de conversa",
             "so-termos-genericos": "termos comuns demais", "sem-nota-forte": "nada forte no cofre"}[motivo] || motivo;
  rcLog.append(el("div", "sil", `🤫 silêncio — ${esc(m)} · nada injetado`));
  scrollLog();
}
// mostra a DECISÃO do separador: o que virou tema (mantido) × conversa (descartado)
function chips(arr, cls) {
  return (arr && arr.length) ? arr.map(t => `<span class="tg ${cls}">${esc(t)}</span>`).join(" ")
                             : `<span class="tg none">—</span>`;
}
function addSep(res) {
  let comuns = "";
  if (res.comuns && res.comuns.length)
    comuns = `<div class="sline"><span class="slbl">comuns↓df</span> ${chips(res.comuns, "comum")}</div>`;
  rcLog.append(el("div", "sep",
    `<div class="sline"><span class="slbl">tema</span> ${chips(res.tema, "tema")}</div>` +
    `<div class="sline"><span class="slbl">conversa</span> ${chips(res.conversa, "conv")}</div>` + comuns));
  scrollLog();
}
async function onMessage(msg) {
  if (!msg.trim()) return;
  addUser(msg);
  try {
    const res = await api("/api/recall", {prompt: msg});   // dispara sozinho a cada mensagem
    addSep(res);                                           // expõe o separador tema × conversa
    if (res.hits && res.hits.length) addMem(res.hits); else addSil(res.motivo);
  } catch (e) { addSil(e.message); }
}
rcPlay.addEventListener("click", async () => {
  rcPlay.disabled = true; rcLog.innerHTML = "";
  for (const m of CONVERSA) { await onMessage(m); await sleep(1100); }
  rcPlay.disabled = false;
});
document.getElementById("rc-clear").addEventListener("click", () => { rcLog.innerHTML = ""; });
rcIn.addEventListener("keydown", e => {
  if (e.key === "Enter") { onMessage(rcIn.value); rcIn.value = ""; }
});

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
