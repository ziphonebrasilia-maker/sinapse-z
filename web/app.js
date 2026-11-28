"use strict";
// Sinapse Z — UI da demo. Dois jeitos de rodar, MESMO código Python (sinapse/api.py):
//  • servidor local (python3 server.py, só 127.0.0.1): a página chama a API por HTTP;
//  • página publicada: o Python roda DENTRO deste navegador (Pyodide) e a página chama
//    a API direto — sem servidor, nada do que se digita sai do computador de quem usa.

const H = {"Content-Type": "application/json", "X-Sinapse-Lab": "local-demo"};
const PYODIDE_URL = "https://cdn.jsdelivr.net/pyodide/v0.26.4/full/pyodide.js";
const CHAVE_ESTADO = "sinapse-demo-estado-v1";   // espelho no localStorage (e onde a versão antiga guardava)
const CHAVE_MODO = "sinapse-demo-modo-simples";  // marca: houve gravação SÓ no localStorage (o banco ficou para trás)
let ESTADO_SALVO = null;   // o estado (texto JSON) que o Python DESTA aba carregou por último
let BANCO = null;          // IndexedDB: a memória deste navegador, compartilhada pelas abas
// onde esta aba guarda: "banco" (IndexedDB, várias abas) · "simples" (só o armazenamento
// simples da página: funciona numa aba só) · "nenhuma" (o navegador não deixa salvar nada)
let PERSISTENCIA = "banco";
const NO_NAVEGADOR = (() => {
  const q = new URLSearchParams(location.search).get("modo");
  if (q === "navegador") return true;
  if (q === "servidor") return false;
  return !["127.0.0.1", "localhost"].includes(location.hostname);
})();

// A barra de status SEMPRE carrega o aviso de onde a memória fica, quando não é o banco:
// nenhuma outra mensagem ("Pronto", "outra aba mudou"…) o apaga.
let AVISO_ATUAL = ["", ""];
function aviso(texto, tipo) {
  AVISO_ATUAL = [texto, tipo || ""];
  const s = document.getElementById("status");
  if (!s) return;
  const extra = avisoPersistencia();
  s.textContent = extra ? (texto ? texto + " " : "") + extra : texto;
  s.className = "status" + (extra ? " erro" : (tipo ? " " + tipo : ""));
}
function carregarScript(src) {
  return new Promise((ok, falha) => {
    const s = document.createElement("script");
    s.src = src; s.onload = ok; s.onerror = () => falha(new Error("não consegui baixar o Python"));
    document.head.append(s);
  });
}
function avisoPersistencia() {
  return PERSISTENCIA === "simples"
    ? "⚠ Este navegador não abriu o banco local (IndexedDB). A memória fica no armazenamento simples " +
      "desta página: continua depois de recarregar, mas use uma aba só — duas abas abertas podem " +
      "gravar uma por cima da outra."
    : PERSISTENCIA === "nenhuma"
    ? "⚠ Este navegador não deixou salvar nada (modo privado ou dados de sites bloqueados): o que você " +
      "guardar e aprovar vale SÓ NESTA SESSÃO — some ao recarregar ou fechar a página."
    : "";
}
function mostrarPersistencia() {
  aviso(AVISO_ATUAL[0], AVISO_ATUAL[1]);         // redesenha a barra com o aviso
  document.querySelectorAll(".so-sessao").forEach(x => x.classList.toggle("hidden", PERSISTENCIA !== "nenhuma"));
}
// na HORA de guardar e de aprovar (não só no topo da página): este navegador não salva
function avisoSessao() {
  return el("div", "held so-sessao" + (PERSISTENCIA === "nenhuma" ? "" : " hidden"),
    "⚠ Este navegador não deixou salvar: isto vale só nesta sessão e some ao recarregar a página.");
}
function ressalvaSalvar() {
  return PERSISTENCIA === "nenhuma" ? " · ⚠ só nesta sessão: este navegador não deixou salvar — some ao recarregar" : "";
}
async function iniciarPython() {
  aviso("⏳ Carregando o Sinapse dentro do seu navegador (Python) — alguns segundos na primeira vez…");
  await carregarScript(PYODIDE_URL);
  const py = await loadPyodide();
  const lista = await (await fetch("manifesto.json", {cache: "no-cache"})).json();   // arquivos do repositório
  for (const rel of lista) {
    const r = await fetch("../" + rel, {cache: "no-cache"});   // sempre a versão publicada atual
    if (!r.ok) throw new Error("arquivo ausente: " + rel);
    const destino = "/app/" + rel;
    py.FS.mkdirTree(destino.slice(0, destino.lastIndexOf("/")));
    py.FS.writeFile(destino, await r.text());
  }
  py.FS.mkdirTree("/estado");
  const salvo = await lerMemoriaInicial();         // o que você aprovou antes, neste navegador
  if (salvo !== null) { py.FS.writeFile("/estado/estado.json", salvo); ESTADO_SALVO = salvo; }
  py.runPython([
    "import sys",
    "sys.path.insert(0, '/app')",
    "from sinapse.api import Api",
    "from sinapse.capture import Store",
    "API = Api(Store('/estado/estado.json'), '/app')",
  ].join("\n"));
  aviso("✓ Pronto. Tudo roda no seu navegador: nada do que você digita é enviado a um servidor.", "ok");
  mostrarPersistencia();
  return {py, API: py.globals.get("API")};
}
const PRONTO = NO_NAVEGADOR ? iniciarPython() : null;
if (PRONTO) PRONTO.catch(e => aviso("✗ Não foi possível iniciar a demo: " + e.message + ". Recarregue a página.", "erro"));

// MEMÓRIA DO NAVEGADOR (IndexedDB) — várias abas, uma memória.
// Cada aba tem o seu Python. Toda operação vira UMA transação de escrita no banco do
// navegador: ler a memória atual → aplicar no Python desta aba → gravar. O navegador roda
// essas transações uma de cada vez, mesmo entre abas, e cada uma enxerga tudo o que as
// anteriores gravaram — duas aprovações quase simultâneas viram duas aprovações em
// sequência, e nenhuma aba grava uma cópia velha por cima da outra. (O localStorage fica só
// como espelho: avisa as outras abas e deixa o estado legível para quem audita.)
function abrirBanco() {
  if (!BANCO) {
    BANCO = new Promise((ok, falha) => {
      let req;
      try { req = indexedDB.open("sinapse-z-demo", 1); } catch (e) { falha(e); return; }
      req.onupgradeneeded = () => req.result.createObjectStore("estado");
      req.onsuccess = () => {
        const db = req.result;
        db.onversionchange = () => { db.close(); BANCO = null; };   // outra versão da página precisa do banco
        ok(db);
      };
      req.onerror = () => falha(req.error || new Error("sem banco no navegador"));
    });
  }
  return BANCO;
}
function carregarNoPython(py, texto) {
  try {
    if (texto === null) py.FS.unlink("/estado/estado.json");
    else py.FS.writeFile("/estado/estado.json", texto);
  } catch (e) { /* já não havia arquivo */ }
}
function lerDoPython(py) {
  try { return py.FS.readFile("/estado/estado.json", {encoding: "utf8"}); } catch (e) { return null; }
}
function espelhar(texto) {
  try {
    if (texto === null) localStorage.removeItem(CHAVE_ESTADO);
    else localStorage.setItem(CHAVE_ESTADO, texto);
  } catch (e) { /* espelho é opcional */ }
}
function lerEspelho() {
  try { return localStorage.getItem(CHAVE_ESTADO); } catch (e) { return null; }
}
function semPersistencia() {
  if (PERSISTENCIA === "banco") {
    PERSISTENCIA = "simples";
    // a marca diz à próxima abertura que o localStorage, e não o banco, tem a memória mais nova
    try { localStorage.setItem(CHAVE_MODO, "1"); }
    catch (e) { PERSISTENCIA = "nenhuma"; }
  }
  mostrarPersistencia();
}
// Sem banco: a memória fica no localStorage (uma aba só). Mesma regra: ler o que está
// guardado → aplicar no Python → gravar; se falhar, o Python volta ao que foi lido.
function naMemoriaSimples(py, fn) {
  const atual = PERSISTENCIA === "simples" ? lerEspelho() : ESTADO_SALVO;
  if (atual !== ESTADO_SALVO) { carregarNoPython(py, atual); ESTADO_SALVO = atual; }
  let resultado;
  try { resultado = fn(); }
  catch (e) { carregarNoPython(py, atual); throw e; }
  const depois = lerDoPython(py);
  if (depois !== atual && PERSISTENCIA === "simples") {
    try { if (depois === null) localStorage.removeItem(CHAVE_ESTADO); else localStorage.setItem(CHAVE_ESTADO, depois); }
    catch (e) { PERSISTENCIA = "nenhuma"; mostrarPersistencia(); }
  }
  ESTADO_SALVO = depois;
  return resultado;
}
async function lerMemoriaInicial() {
  let legado = null, simples = false;
  try { legado = localStorage.getItem(CHAVE_ESTADO); simples = localStorage.getItem(CHAVE_MODO) === "1"; }
  catch (e) { /* sem localStorage */ }
  try {
    const db = await abrirBanco();
    return await new Promise((ok, falha) => {
      const tx = db.transaction("estado", "readwrite");
      const loja = tx.objectStore("estado");
      let valor = null;
      const req = loja.get("estado");
      req.onsuccess = () => {
        valor = req.result === undefined ? null : req.result;
        if (simples) {
          // na última sessão o banco falhou e a memória ficou só no localStorage: ela é a
          // mais nova (inclusive se foi apagada) — volta para o banco
          if (legado === null) loja.delete("estado"); else loja.put(legado, "estado");
          valor = legado;
        }
        const marca = loja.get("migrado");
        marca.onsuccess = () => {
          // a versão antiga guardava no localStorage: importa UMA vez, na primeira abertura.
          // Depois disso, banco vazio = "apagado" — o espelho (que pode estar atrasado) nunca
          // ressuscita o que alguém apagou.
          if (!marca.result) {
            if (valor === null && legado !== null) { loja.put(legado, "estado"); valor = legado; }
            loja.put(true, "migrado");
          }
        };
      };
      tx.oncomplete = () => {
        // o espelho pode ter ficado adiantado (página recarregada no meio de uma gravação
        // que não chegou a acontecer): o banco é a verdade, o espelho volta a ser cópia dele
        if (legado !== valor) espelhar(valor);
        if (simples) { try { localStorage.removeItem(CHAVE_MODO); } catch (e) { /* tanto faz */ } }
        ok(valor);
      };
      tx.onabort = tx.onerror = () => falha(tx.error);
    });
  } catch (e) { semPersistencia(); return PERSISTENCIA === "simples" ? legado : null; }
}
async function naMemoria(py, fn) {
  let db;
  if (PERSISTENCIA !== "banco") return naMemoriaSimples(py, fn);
  try { db = await abrirBanco(); } catch (e) { semPersistencia(); return naMemoriaSimples(py, fn); }
  return new Promise((ok, falha) => {
    let tx;
    try { tx = db.transaction("estado", "readwrite"); }
    catch (e) { semPersistencia(); try { ok(naMemoriaSimples(py, fn)); } catch (e2) { falha(e2); } return; }
    const loja = tx.objectStore("estado");
    let resultado, erro = null, atual = null, depois = null, mudouFora = false;
    const req = loja.get("estado");
    req.onsuccess = () => {
      try {
        atual = req.result === undefined ? null : req.result;
        if (atual !== ESTADO_SALVO) { carregarNoPython(py, atual); ESTADO_SALVO = atual; mudouFora = true; }
        resultado = fn();                              // o Python desta aba, sobre a memória atual
        depois = lerDoPython(py);
        if (depois !== atual) {
          if (depois === null) loja.delete("estado"); else loja.put(depois, "estado");
        }
      } catch (e) { erro = e; try { tx.abort(); } catch (e2) { /* já encerrada */ } }
    };
    tx.oncomplete = () => {
      ESTADO_SALVO = depois;
      if (!erro && depois !== atual) espelhar(depois);  // o espelho só muda DEPOIS de gravado no banco
      if (mudouFora) setTimeout(() => outraAbaMudou(atual === null), 0);
      if (erro) falha(erro); else ok(resultado);
    };
    tx.onabort = tx.onerror = ev => {
      if (ev && ev.preventDefault) ev.preventDefault();
      // nada foi gravado: o Python desta aba volta para a memória como estava
      carregarNoPython(py, atual); ESTADO_SALVO = atual;
      falha(erro || new Error("Não consegui guardar neste navegador. Nada foi guardado — tente de novo."));
    };
  });
}
function outraAbaMudou(apagou) {
  aviso(apagou ? "↻ Outra aba deste navegador APAGOU os dados desta demo; esta aba foi atualizada: nada do que estava guardado continua."
               : "↻ Outra aba deste navegador mudou a memória; esta aba foi atualizada com ela.", "ok");
  if (typeof window.__previaDesatualizada === "function") window.__previaDesatualizada();
  const itens = document.getElementById("cap-items");
  if (itens && itens.querySelector(".item")) {
    let a = itens.querySelector(".aviso-abas");
    if (!a) { a = document.createElement("div"); a.className = "state no aviso-abas"; itens.prepend(a); }
    a.textContent = apagou
      ? "↻ Outra aba apagou os dados desta demo: os cartões abaixo (inclusive os aprovados) NÃO estão mais " +
        "guardados. Capture a conversa de novo para recomeçar."
      : "↻ Outra aba mudou a memória: algum cartão abaixo pode já ter sido decidido lá. " +
        "Se um clique for recusado, capture a conversa de novo para ver o estado atual.";
  }
  setTimeout(() => loadVault(), 0);
}
// o espelho mudou em outra aba: confere no BANCO (a verdade) antes de avisar — um espelho
// velho, ou a própria gravação desta aba, não é "outra aba mudou a memória"
function lerBanco() {
  return abrirBanco().then(db => new Promise((ok, falha) => {
    const tx = db.transaction("estado", "readonly");
    const req = tx.objectStore("estado").get("estado");
    tx.oncomplete = () => ok(req.result === undefined ? null : req.result);
    tx.onabort = tx.onerror = () => falha(tx.error);
  }));
}
async function conferirOutraAba(ev) {
  await PRONTO;
  let valor;
  if (PERSISTENCIA === "banco") { try { valor = await lerBanco(); } catch (e) { return; } }
  else if (PERSISTENCIA === "simples") valor = ev.newValue;
  else return;
  if (valor !== ESTADO_SALVO) outraAbaMudou(valor === null);
}
if (NO_NAVEGADOR) {
  window.addEventListener("storage", ev => {
    if (ev.key !== CHAVE_ESTADO && ev.key !== null) return;
    conferirOutraAba(ev).catch(() => {});
  });
}

async function api(path, body) {
  if (NO_NAVEGADOR) {
    const {py, API} = await PRONTO;
    const metodo = body === undefined ? "GET" : "POST";
    const {status, body: data} = await naMemoria(py, () =>
      JSON.parse(API.chamar_json(metodo, path, body === undefined ? "" : JSON.stringify(body))));
    if (status >= 400) throw new Error(data.error || ("Erro " + status));
    return data;
  }
  const opt = body === undefined
    ? {headers: {"X-Sinapse-Lab": "local-demo"}}
    : {method: "POST", headers: H, body: JSON.stringify(body)};
  const r = await fetch(path, opt);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || ("Erro " + r.status));
  return data;
}

// No modo navegador: selo correto e botão para apagar os dados desta demo.
if (NO_NAVEGADOR) {
  const badge = document.querySelector(".badge");
  if (badge) badge.textContent = "dados fictícios · roda no seu navegador · sem IA no laço";
  const zerar = document.getElementById("zerar");
  if (zerar) {
    zerar.classList.remove("hidden");
    zerar.addEventListener("click", async () => {
      if (!confirm("Apagar tudo o que esta demo guardou neste navegador (conversas, aprovações e " +
                   "decisões)? Isto não pode ser desfeito.")) return;
      // apagar também é uma transação do banco: nenhuma aba grava "por cima" do que foi apagado
      if (PERSISTENCIA === "banco") {
        let db = null;
        try { db = await abrirBanco(); } catch (e) { semPersistencia(); }
        if (db) {
          try {
            await new Promise((ok, falha) => {
              const tx = db.transaction("estado", "readwrite");
              tx.objectStore("estado").delete("estado");
              tx.oncomplete = ok;
              tx.onabort = tx.onerror = () => falha(tx.error);
            });
          } catch (e) {
            aviso("✗ Não consegui apagar neste navegador — nada foi apagado. Tente de novo.", "erro");
            return;
          }
        }
      }
      espelhar(null);
      location.reload();
    });
  }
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

// PRÉVIA: o título e o texto já protegidos e os candidatos, ANTES de qualquer gravação.
// A pessoa confere e pode editar; só "Guardar na memória" grava — e grava EXATAMENTE o
// que está nos campos da prévia. Mudar o formulário de origem depois de abrir a prévia
// a invalida (é preciso conferir de novo).
let previaAberta = null;   // origem da prévia aberta: "exemplo" | "colada" | null
let fecharPrevia = () => {};   // para o recálculo pendente da prévia aberta e solta os ganchos

function invalidarPrevia(origem) {
  if (previaAberta !== origem) return;
  fecharPrevia();
  previaAberta = null;
  capSanit.innerHTML = "";
  capItems.innerHTML = "";
  capItems.append(el("div", "state no",
    "✎ Você mudou a conversa depois de abrir a prévia. Nada foi guardado. Clique em " +
    "Capturar de novo para conferir a versão nova."));
}

function renderPrevia(prev, payload, origem) {
  fecharPrevia();
  capItems.innerHTML = "";
  previaAberta = origem;
  const box = el("div", "previa");
  box.append(el("div", "previa-h",
    "👁 Prévia — <b>nada foi guardado ainda</b>. Este é o título e o texto já protegidos, " +
    "exatamente como serão gravados. Se algo sensível escapou, edite aqui antes de guardar."));
  const avisoRetido = el("div", "held hidden", "");
  box.append(avisoRetido);
  box.append(el("div", "previa-lbl", "título da conversa (é este que será gravado)"));
  const tit = el("input", "previa-tit"); tit.type = "text"; tit.value = prev.title; tit.spellcheck = false;
  box.append(tit);
  const tituloGravado = el("div", "meta hidden", "");
  const destino = el("div", "meta destino", "");
  const colisao = el("div", "held hidden", "");    // títulos diferentes que ficam iguais depois da proteção
  box.append(tituloGravado, destino, colisao);
  const rotulos = [];
  const campos = prev.messages.map((m, i) => {
    const lbl = el("div", "previa-lbl", "");
    rotulos.push([lbl, `turno ${i + 1} · ${m.role === "user" ? "você" : "assistente"}`]);
    const ta = el("textarea"); ta.rows = 2; ta.value = m.text; ta.spellcheck = false;
    const gravado = el("div", "meta gravado hidden", "");   // a fala editada, já protegida
    box.append(lbl, ta, gravado);
    return {role: m.role, ta, gravado};
  });
  const contagem = el("div", "previa-lbl contagem", "");
  const herdadas = el("ul", "herdadas", "");               // QUAIS decisões: revisão × herdadas
  box.append(contagem, herdadas);

  // O DESTINO (conversa nova × versão N de uma já guardada) e as decisões herdadas
  // dependem do título e das falas FINAIS. Toda edição aqui recalcula a prévia; o
  // clique só grava se a tela mostra o cálculo do texto atual (senão, recalcula e pede
  // para conferir de novo). O servidor confere o mesmo destino ao gravar.
  const tituloFinal = () => tit.value.trim() || "Conversa sem título";
  const corpo = () => {
    const msgs = campos.map(c => ({role: c.role, text: c.ta.value}));
    return origem === "colada" ? {por_titulo: true, title: tituloFinal(), messages: msgs}
                               : {source_id: payload.source_id, title: tituloFinal(), messages: msgs};
  };
  const assinatura = () => JSON.stringify([tituloFinal(), campos.map(c => c.ta.value)]);
  // o que a tela AFIRMA sobre o destino: conversa nova × versão N, título gravado e
  // decisões herdadas. Se um recálculo muda isto, a pessoa precisa ver antes de gravar.
  const contar = p => {
    const props = p.items.filter(it => it.kind === "decisao" || it.kind === "regra");
    return [props.filter(it => it.status !== "aprovado" && it.status !== "descartado").length,
            props.filter(it => it.status === "aprovado").length,
            props.filter(it => it.status === "descartado").length, props.length];
  };
  const decisoes = p => p.items.filter(it => it.kind === "decisao" || it.kind === "regra")
    .map(it => [it.kind, it.text, it.status, it.approved_text || ""]);
  const protegidas = p => p.messages.map((m, i) => (campos[i] && m.text !== campos[i].ta.value) ? m.text : "");
  const resumoDe = p => JSON.stringify([p.continua_versao, p.continua_versao ? p.source_id : null,
                                        !!p.duplicada, p.title !== tituloFinal() ? p.title : "",
                                        decisoes(p), protegidas(p)]);
  let atual = prev, assinada = assinatura(), pendente = null, relogio = null, mostrado = "";

  function mostrar(p) {
    capSanit.innerHTML =
      `<span class="pill">infra <b>${p.sanit.infra}</b></span>` +
      `<span class="pill">PII <b>${p.sanit.pii}</b></span>` +
      `<span class="pill">nomes <b>${p.sanit.nomes}</b></span>`;
    const retidos = new Set((p.retidos || []).map(r => r.onde));
    avisoRetido.classList.toggle("hidden", !retidos.size);
    avisoRetido.textContent = retidos.size
      ? `⚠ O portão de privacidade reteve: ${[...retidos].join(", ")}. Corrija o trecho marcado ` +
        "(por exemplo, um nome que também é cidade ou palavra) — enquanto ele estiver assim, nada é guardado."
      : "";
    tit.classList.toggle("retido", retidos.has("título"));
    rotulos.forEach(([lbl, txt], i) => {
      const marcado = retidos.has(`turno ${i + 1}`);
      lbl.textContent = txt + (marcado ? " · ⚠ retido: corrija este turno" : "");
      campos[i].ta.classList.toggle("retido", marcado);
    });
    const vaiGravar = p.title !== tituloFinal();
    tituloGravado.classList.toggle("hidden", !vaiGravar);
    tituloGravado.innerHTML = vaiGravar ? `🛡 o título será gravado assim: ${mark(p.title)}` : "";
    protegidas(p).forEach((txt, i) => {             // fala editada: como ela fica gravada
      campos[i].gravado.classList.toggle("hidden", !txt);
      campos[i].gravado.innerHTML = txt ? `🛡 esta fala será gravada assim: ${mark(txt)}` : "";
    });
    destino.classList.remove("velho");
    mostrado = resumoDe(p);
    // a conversa de exemplo é identificada por ELA MESMA (não pelo título); a colada, pelo
    // título já protegido — por isso só nela "mude o título" começa outra conversa
    destino.textContent = p.duplicada
      ? `↪ Destino: esta conversa já está guardada exatamente assim (versão ${p.continua_versao}) — ` +
        "guardar não cria versão nova."
      : p.continua_versao && origem === "exemplo"
      ? `↪ Destino: esta conversa de exemplo, já guardada — guardar cria a versão ${p.continua_versao + 1} ` +
        "dela (mesmo se você mudar o título), e o que você já aprovou ou descartou nela continua valendo."
      : p.continua_versao
      ? `↪ Destino: a conversa já guardada com este título — guardar cria a versão ${p.continua_versao + 1} ` +
        `dela, e o que você já aprovou ou descartou nela continua valendo. Para começar outra conversa, mude o título.`
      : origem === "exemplo"
      ? "↪ Destino: conversa nova (esta conversa de exemplo ainda não foi guardada)."
      : "↪ Destino: conversa nova (nenhuma conversa guardada tem este título).";
    // "Visita da cliente Joana" e "Visita da cliente Carla" viram o MESMO título protegido:
    // sem aviso, a segunda viraria versão nova da primeira
    // (o campo da prévia já vem protegido: compara com o título que a pessoa DIGITOU)
    const digitado = String((payload && payload.title) || "").trim();
    const colide = origem === "colada" && !!p.continua_versao && !p.duplicada &&
                   (p.title !== digitado || p.title !== tituloFinal());
    colisao.classList.toggle("hidden", !colide);
    colisao.textContent = colide
      ? `⚠ Depois da proteção, este título fica igual ao de uma conversa já guardada (“${p.title}”). ` +
        "Se esta é OUTRA conversa, mude o título (por exemplo, acrescente a data ou o assunto) — " +
        "senão ela entra como versão nova daquela."
      : "";
    const [pend, aprov, desc, total] = contar(p);
    const ja = [aprov ? `${aprov} já aprovado(s)` : "", desc ? `${desc} já descartado(s)` : ""].filter(Boolean);
    contagem.textContent = total
      ? `Candidatos para sua revisão: ${pend}` + (ja.length ? ` · ${ja.join(" · ")} nesse destino` : "")
      : "Nenhuma decisão ou regra detectada — nada vai virar conhecimento.";
    // uma linha por decisão: o que vai para a revisão e o que vem herdado (e QUAL texto vale)
    herdadas.innerHTML = p.items.filter(it => it.kind === "decisao" || it.kind === "regra").map(it => {
      const rot = ({decisao: "decisão", regra: "regra"})[it.kind];
      const vale = it.status === "aprovado"
        ? `✓ já aprovada na v${it.herdado_de || p.continua_versao} — vale: “${mark(it.approved_text || it.text)}”`
        : it.status === "descartado" ? `✗ já descartada na v${it.herdado_de || p.continua_versao}` : "→ vai para a sua revisão";
      return `<li><span class="meta">${rot}:</span> “${mark(it.text)}” <span class="meta">${vale}</span></li>`;
    }).join("");
  }

  let fechada = false;
  async function recalcular() {
    clearTimeout(relogio);
    const a = assinatura();
    const p = await api("/api/preview", corpo());
    if (!fechada && a === assinatura()) { atual = p; assinada = a; mostrar(p); }
    return p;
  }
  function editou() {
    if (fechada) return;
    destino.classList.add("velho");                // continua mostrando o último destino calculado
    clearTimeout(relogio);
    relogio = setTimeout(() => { pendente = recalcular().catch(() => {}).finally(() => { pendente = null; }); }, 350);
  }
  tit.addEventListener("input", editou);
  campos.forEach(c => c.ta.addEventListener("input", editou));
  // outra aba mudou a memória: o destino e as heranças desta prévia podem ter mudado
  window.__previaDesatualizada = () => { assinada = ""; editou(); };
  fecharPrevia = () => {
    fechada = true; clearTimeout(relogio);
    if (previaAberta === origem) previaAberta = null;
    window.__previaDesatualizada = null;
    fecharPrevia = () => {};
  };
  mostrar(prev);

  const row = el("div", "row");
  const ok = el("button", "primary", "Guardar na memória");
  const cancelar = el("button", "", "Cancelar");
  const st = el("div", "state no", "");
  ok.addEventListener("click", async () => {
    try {
      st.textContent = "";
      if (pendente) await pendente;
      if (assinatura() !== assinada) {                 // o cálculo na tela é de um texto anterior
        const antes = mostrado;
        clearTimeout(relogio);
        const p = await api("/api/preview", corpo());
        atual = p; assinada = assinatura(); mostrar(p);
        if (resumoDe(p) !== antes) {                   // o destino/herança mudou: conferir antes
          st.textContent = "↻ A prévia mudou com o que você editou (destino, título, fala protegida " +
                           "ou decisão herdada). Confira acima e clique de novo.";
          return;
        }
      }
      const titulo = tituloFinal();
      const enviadas = campos.map(c => ({role: c.role, text: c.ta.value}));
      // o servidor só grava no destino que esta tela mostrou
      const res = await api("/api/capture", {...corpo(), esperado_versoes: atual.continua_versao,
                                              esperado_fonte: atual.continua_versao ? atual.source_id : null,
                                              esperado_itens: decisoes(atual)});
      fecharPrevia();
      renderItems(res);
      // conversa colada: o formulário passa a mostrar a conversa COMO FOI GUARDADA (título e
      // falas já protegidos, com as suas correções da prévia) — continuar a conversa parte
      // dela, e nenhuma correção se perde na versão seguinte
      if (origem === "colada") {
        const livTit = document.getElementById("liv-tit"), livTxt = document.getElementById("liv-txt");
        const gravadas = (res.messages || []).map(m => m.text.replace(/\s*\n\s*/g, " ")).join("\n");
        const antes = [livTit.value, livTxt.value];
        livTit.value = res.title !== undefined ? res.title : titulo;
        if (gravadas) livTxt.value = gravadas;
        // a nota fica JUNTO do formulário (não entre os cartões de revisão)
        let nota = document.getElementById("liv-nota");
        if (!nota) { nota = el("div", "meta"); nota.id = "liv-nota"; livTxt.after(nota); }
        nota.textContent = (antes[0] !== livTit.value || antes[1] !== livTxt.value)
          ? "↪ Este formulário agora mostra a conversa como foi guardada (já protegida). Para " +
            "continuar a conversa, acrescente linhas a ela." : "";
      }
      // o que você editou também passou pela proteção: se algo mudou ao gravar, mostra
      const mudou = [];
      if (res.title !== undefined && res.title !== titulo) mudou.push(["título", res.title]);
      (res.messages || []).forEach((m, i) => {
        if (enviadas[i] && m.text !== enviadas[i].text) mudou.push([`turno ${i + 1}`, m.text]);
      });
      if (mudou.length) {
        const aviso = el("div", "conflito");
        aviso.append(el("div", "conflito-h", "🛡 Ao guardar, a proteção também agiu no que você editou. Ficou gravado assim:"));
        mudou.forEach(([onde, txt]) => aviso.append(el("div", "meta", `${esc(onde)}: ${mark(txt)}`)));
        capItems.prepend(aviso);
      }
    } catch (e) {
      st.textContent = e.message;
      if (/destino|herdad|outra aba/i.test(e.message)) { assinada = ""; recalcular().catch(() => {}); }   // mostra o cálculo de agora
    }
  });
  cancelar.addEventListener("click", () => { fecharPrevia(); capItems.innerHTML = ""; capSanit.innerHTML = ""; });
  row.append(ok, cancelar);
  box.append(avisoSessao(), row, st);
  capItems.append(box);
}

async function previaDe(payload, origem) {
  try { renderPrevia(await api("/api/preview", payload), payload, origem); }
  catch (e) { fecharPrevia(); previaAberta = null; capItems.innerHTML = `<span class="held">${esc(e.message)}</span>`; }
}

function renderItems(res) {
  capSanit.innerHTML =
    `<span class="pill">infra <b>${res.sanit.infra}</b></span>` +
    `<span class="pill">PII <b>${res.sanit.pii}</b></span>` +
    `<span class="pill">nomes <b>${res.sanit.nomes}</b></span>`;
  capItems.innerHTML = "";
  if (!res.items.length) {
    capItems.append(el("div", "state no",
      "nenhum candidato — nada vira conhecimento. Para propor, escreva “Decisão: …”, " +
      "“Regra: …”, “ficou combinado que …” ou “a regra é …”."));
  }
  res.items.forEach(it => {
    const aprovavel = it.kind === "decisao" || it.kind === "regra";
    const card = el("div", "item");
    const origem = it.origem === "fala" ? " · detectada na fala" : "";
    // aprovado: o destaque é o texto que VALE (o aprovado, já protegido), não a proposta
    const vale = it.status === "aprovado" && it.approved_text ? it.approved_text : it.text;
    card.innerHTML =
      `<span class="kind ${it.kind}">${({decisao: "decisão", pendencia: "pendência"})[it.kind] || it.kind}</span>` +
      `<div class="txt">${esc(vale)}</div>` +
      (vale !== it.text ? `<div class="meta">proposta original: “${esc(it.text)}”</div>` : "") +
      `<div class="quote">turno ${it.turn}${origem} · “${esc(it.quote)}”</div>`;
    if (!aprovavel) {
      card.append(el("div", "state no", "ideia/pendência não vira conhecimento aprovado"));
    } else if (it.status === "descartado") {
      card.classList.add("descartado");
      const herd = it.herdado_de ? ` (decisão mantida da v${it.herdado_de})` : "";
      card.append(el("div", "state no", `✗ descartado${esc(herd)} — não vira conhecimento`));
    } else if (it.status === "aprovado") {
      // status REAL vindo do servidor (inclusive ao recapturar/continuar a conversa)
      card.classList.add("approved");
      const box = el("div", "appbox");
      const inp = el("input"); inp.type = "text"; inp.value = it.approved_text; inp.disabled = true;
      box.append(inp);
      const herd = it.herdado_de ? ` (aprovação mantida da v${it.herdado_de})` : "";
      card.append(box, el("div", "state", `✓ já aprovado${esc(herd)} — nada a fazer`));
    } else {
      const box = el("div", "appbox");
      const inp = el("input"); inp.type = "text"; inp.value = it.text;
      const btn = el("button", "primary", "Aprovar");
      const desc = el("button", "", "Descartar");
      const st = el("div", "state no", "pendente — aguarda sua decisão");
      desc.addEventListener("click", async () => {
        try {
          await api("/api/discard", {source_id: res.source_id, version: res.version, item_id: it.id});
          card.classList.add("descartado"); st.className = "state no";
          st.textContent = "✗ descartado — não vira conhecimento";
          btn.remove(); desc.remove(); inp.disabled = true; marcas.forEach(x => { x.disabled = true; });
        } catch (e) { st.textContent = e.message; }
      });
      // alerta de conflito: regra vigente sobre o mesmo assunto
      const marcas = [];
      if (it.conflitos && it.conflitos.length) {
        const warn = el("div", "conflito");
        warn.append(el("div", "conflito-h", it.declara_mudanca
          ? "⚠ Este texto declara uma mudança. Ele substitui alguma regra vigente abaixo? Marque só a que ele troca:"
          : "⚠ Já existe regra vigente sobre o mesmo assunto. Revise antes de aprovar; marque se esta a substitui:"));
        it.conflitos.forEach(c => {
          const lab = el("label", "conflito-op");
          const cb = el("input"); cb.type = "checkbox"; cb.checked = !!c.sugerida; cb.value = c.id;
          const porque = c.sugerida ? ` <span class="meta">· pré-marcada: o texto cita o que está trocando — confira</span>` : "";
          lab.append(cb, el("span", "", ` substitui → “${esc(c.corpo)}” <span class="meta">(${esc(c.fonte)})</span>${porque}`));
          marcas.push(cb); warn.append(lab);
        });
        card.append(warn);
      }
      btn.addEventListener("click", async () => {
        try {
          const substitui = marcas.filter(x => x.checked).map(x => x.value);
          const digitado = inp.value;
          const r = await api("/api/approve", {source_id: res.source_id, version: res.version,
                                               item_id: it.id, text: digitado, substitui});
          // mostra o que de fato foi gravado (a aprovação também passa pela proteção)
          if (r.approved_text) {
            inp.value = r.approved_text;
            card.querySelector(".txt").textContent = r.approved_text;
          }
          card.classList.add("approved"); st.className = "state";
          st.textContent = "✓ aprovado — virou conhecimento" +
            (r.approved_text && r.approved_text !== digitado.trim() ? " · gravado já protegido, como mostrado acima" : "") +
            (r.substitui && r.substitui.length ? ` · ${r.substitui.length} regra(s) antiga(s) foi(ram) para o histórico` : "") +
            ressalvaSalvar();
          btn.remove(); desc.remove(); inp.disabled = true; marcas.forEach(x => { x.disabled = true; });
          loadVault();
        } catch (e) { st.className = "state no"; st.textContent = e.message; }
      });
      box.append(inp, btn, desc); card.append(avisoSessao(), box, st);
    }
    capItems.append(card);
  });
}

document.getElementById("cap-go").addEventListener("click", async () => {
  try {
    await previaDe(FIX[parseInt(capSel.value, 10)], "exemplo");
  } catch (e) { capItems.innerHTML = `<span class="held">${esc(e.message)}</span>`; }
});
// mexeu na origem depois de abrir a prévia → a prévia deixa de valer
capSel.addEventListener("change", () => invalidarPrevia("exemplo"));
["liv-tit", "liv-txt"].forEach(id =>
  document.getElementById(id).addEventListener("input", () => invalidarPrevia("colada")));
// conversa colada pelo próprio usuário: cada linha = uma fala dele; o mesmo título
// continua a mesma conversa (gera nova versão, preservando aprovações).
document.getElementById("liv-go").addEventListener("click", async () => {
  try {
    const title = (document.getElementById("liv-tit").value || "Minha conversa").trim();
    const linhas = document.getElementById("liv-txt").value.split("\n").map(s => s.trim()).filter(Boolean);
    if (!linhas.length) throw new Error("Cole ao menos uma fala.");
    await previaDe({por_titulo: true, title,
                    messages: linhas.map(text => ({role: "user", text}))}, "colada");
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
function addMem(hits, continuacao) {
  const lis = hits.map(h => {
    let flag = h.classe === "CANDIDATO" ? ` <span class="flag">⚠ pendente</span>` : "";
    if (h.conflito_com && h.conflito_com.length)
      flag += ` <span class="flag">⚠ conflita com outra regra vigente — confira qual vale</span>`;
    // A resposta da busca traz SÓ metadados. O corpo é pedido ao servidor apenas
    // quando o leitor abre a nota (o HUMANO lendo — nenhum LLM recebe isto).
    const open = `<details class="note-open" data-id="${esc(h.id)}"><summary>abrir decisão · ver fonte</summary>` +
                 `<div class="note-sup held"></div><div class="note-body">carregando…</div><div class="note-orig meta"></div><div class="note-src"></div></details>`;
    return `<li>[${h.classe}]${flag} <b>${esc(h.titulo)}</b> <span class="meta">(${esc(h.data)})</span> — ${esc(h.termos.join(", "))}${open}</li>`;
  }).join("");
  const cont = continuacao ? `<div class="meta">↪ continuação: usei o assunto da sua pergunta anterior</div>` : "";
  const box = el("div", "mem", `<div class="memh">🧠 metadados recuperados automaticamente nesta demo (referências do cofre — nenhum LLM recebe isto; clique para abrir a nota e a fonte)</div>${cont}<ul>${lis}</ul>`);
  box.querySelectorAll("details.note-open").forEach(d => {
    d.addEventListener("toggle", async () => {
      if (!d.open) return;                       // busca de novo a cada abertura: a vigência pode ter mudado
      try {
        const n = await api("/api/note", {id: d.dataset.id});
        d.querySelector(".note-body").textContent = n.corpo;
        d.querySelector(".note-sup").innerHTML = "";
        if (n.classe === "SUPERADA") {
          // o achado é de uma busca anterior; a regra foi trocada depois: diga qual vale AGORA
          let vale = n, passos = 0;
          while (vale && vale.classe === "SUPERADA" && vale.substituida_por && passos++ < 10)
            vale = await api("/api/note", {id: vale.substituida_por}).catch(() => null);
          d.querySelector(".note-sup").innerHTML = "⚠ Esta regra foi substituída depois desta busca — não vale mais." +
            (vale && vale.classe !== "SUPERADA" ? ` Vale agora: “${esc(vale.corpo)}” <span class="meta">(${esc(vale.fonte)})</span>` : "");
        }
        // o texto aprovado ao lado da fala (já protegida) que lhe deu origem
        const orig = [];
        if (n.citacao) orig.push(`fala de origem (protegida): “${esc(n.citacao)}”`);
        if (n.proposta && n.proposta !== n.corpo) orig.push(`proposta antes da sua edição: “${esc(n.proposta)}”`);
        d.querySelector(".note-orig").innerHTML = orig.join("<br>");
        d.querySelector(".note-src").textContent = `fonte: ${n.fonte} · ${n.data || ""}`;
      } catch (e) { d.querySelector(".note-body").textContent = e.message; }
    });
  });
  rcLog.append(box);
  scrollLog();
}
function addSil(motivo, msg) {
  const m = {"curto": "mensagem curta", "sem-termos-de-conteudo": "só palavras de conversa",
             "so-termos-genericos": "termos comuns demais", "sem-nota-forte": "nada forte no cofre"}[motivo] || motivo;
  let dica = motivo === "sem-nota-forte"
    ? " · se for outra forma de dizer, cite o assunto com as palavras da regra" : "";
  if ((motivo === "sem-termos-de-conteudo" || motivo === "curto") && /\?\s*$/.test(msg || ""))
    dica = " · se a pergunta continua o assunto anterior, diga sobre o quê (ex.: “quantos dias de prazo da caução?”)";
  rcLog.append(el("div", "sil", `🤫 silêncio — ${esc(m)} · nada injetado${esc(dica)}`));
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
let ultimoAssunto = null;   // última mensagem que tinha assunto (para perguntas de continuação)
async function onMessage(msg) {
  if (!msg.trim()) return;
  addUser(msg);
  try {
    const res = await api("/api/recall", {prompt: msg, anterior: ultimoAssunto});  // dispara sozinho
    addSep(res);                                           // expõe o separador tema × conversa
    if (res.hits && res.hits.length) addMem(res.hits, res.continuacao); else addSil(res.motivo, msg);
    if (!res.continuacao && res.tema && res.tema.length >= 2) ultimoAssunto = msg;
  } catch (e) { addSil(e.message); }
}
rcPlay.addEventListener("click", async () => {
  rcPlay.disabled = true; rcLog.innerHTML = "";
  for (const m of CONVERSA) { await onMessage(m); await sleep(1100); }
  rcPlay.disabled = false;
});
// Limpar = conversa nova: apaga a tela E esquece o assunto da pergunta anterior.
document.getElementById("rc-clear").addEventListener("click", () => { rcLog.innerHTML = ""; ultimoAssunto = null; });
rcIn.addEventListener("keydown", e => {
  if (e.key === "Enter") { onMessage(rcIn.value); rcIn.value = ""; }
});

/* ---------- 4. Cofre ---------- */
const vaultList = document.getElementById("vault-list");
async function loadVault() {
  try {
    const d = await api("/api/vault");
    const porId = new Map((d.notas || []).map(n => [n.id, n]));
    // "substituída por": o TEXTO da regra que vale agora (o id técnico fica entre parênteses)
    const sucessora = id => {
      const n = porId.get(id);
      return n ? `“${esc(n.corpo)}” <span class="meta">(${esc(n.fonte)})</span>` : esc(id);
    };
    vaultList.innerHTML = (d.notas || []).map(n => {
      const cand = n.classe === "CANDIDATO";
      const sup = n.classe === "SUPERADA";
      const st = sup ? "superada · fora da busca" : n.estado;
      return `<div class="note${sup ? " superada" : ""}"><div class="h"><span class="id">${esc(n.id)}</span>` +
        `<span class="st ${cand || sup ? "cand" : ""}">${esc(st)}</span></div>` +
        `<div class="meta">${esc(n.titulo)}</div>` +
        `<div class="body">${esc(n.corpo)}</div>` +
        (sup ? `<div class="meta">substituída por: ${sucessora(n.substituida_por)}</div>` : "") +
        `<div class="meta">fonte: ${esc(n.fonte)} · ${esc(n.data)}</div></div>`;
    }).join("");
  } catch (e) { vaultList.innerHTML = `<span class="held">${esc(e.message)}</span>`; }
}
document.getElementById("vault-go").addEventListener("click", loadVault);

/* init */
loadFixtures().catch(() => {});
loadVault().catch(() => {});
