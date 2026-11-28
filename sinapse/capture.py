# -*- coding: utf-8 -*-
"""Sinapse Z — captura → sugestão → revisão humana → conhecimento (demo).

Fluxo, sem LLM e sem acesso implícito ao disco:

    capture()  recebe uma conversa, SANITIZA cada mensagem (sanitize.scrub),
               e marca de forma determinística os trechos candidatos
               (linhas "Decisão:/Regra:/Pendência:/Ideia:").
    review()   um humano APROVA um candidato. Portão: só Decisão/Regra viram
               conhecimento; Ideia/Pendência não; só a versão atual é aprovável.
    notes()    devolve o conhecimento aprovado como notas (estado/fonte/data),
               que alimentam o recall.

Estado em memória, protegido por lock. Metadados crus da conversa (cwd, arquivo,
host, usuário) são descartados na captura — nunca entram no acervo.
"""
import copy
import hashlib
import json
import os
import re
import sys
import threading
import unicodedata
import uuid
from datetime import datetime, timezone

from .sanitize import scrub

_MARK = re.compile(r'^\s*(Decis[aã]o|Regra|Pend[eê]ncia|Ideia)\s*:\s*(.+)', re.I)
_KIND = {"decisao": "decisao", "regra": "regra", "pendencia": "pendencia", "ideia": "ideia"}


def _norm(v):
    return ''.join(c for c in unicodedata.normalize('NFD', v.lower())
                   if unicodedata.category(c) != 'Mn')


def _digest(v):
    return hashlib.sha256(v.encode()).hexdigest()


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# Decisão/regra dita em LINGUAGEM NATURAL (sem o rótulo "Decisão:"). Vira só uma
# PROPOSTA pendente — nunca conhecimento sem aprovação humana. Regras primeiro.
_NATURAL = [
    (re.compile(r'\b(a regra e|nova regra|mudou a regra|a regra mudou|regra agora)\b'), "regra"),
    (re.compile(r'\b(decidimos|decidi|decidiram|ficou decidido|fica decidido|esta decidido|'
                r'ficou combinado|fica combinado|combinamos|ta combinado|'
                r'daqui em diante|de agora em diante|a partir de agora|a partir de hoje)\b'
                r'|^combinado\b'), "decisao"),
]
# Hesitação ou decisão em aberto: não é decisão tomada.
_OPEN = re.compile(r'\b(talvez|sera que|precisamos decidir|vamos decidir|ainda nao|'
                   r'nao decidimos|nao ficou|a decidir|decidir amanha)\b')


def _natural_kind(frase):
    """Tipo da proposta se a frase expressa uma decisão/regra tomada; senão None."""
    f = _norm(frase).strip()
    if "?" in f or _OPEN.search(f):
        return None
    for rx, kind in _NATURAL:
        if rx.search(f):
            return kind
    return None


def _suggestions(messages):
    """Seleção determinística — só turnos do humano, nunca da IA.

    1) Linha com rótulo explícito (Decisão:/Regra:/Pendência:/Ideia:).
    2) Frase em linguagem natural que expressa decisão/regra tomada ("ficou
       combinado que…", "a regra é…", "decidimos…") — entra como proposta."""
    found = []
    for turn, msg in enumerate(messages, 1):
        if msg["role"] != "user":
            continue
        for line in msg["text"].splitlines():
            m = _MARK.match(line)
            if m:
                found.append({"id": f"item-{len(found) + 1}", "kind": _KIND[_norm(m.group(1))],
                              "text": m.group(2).strip(), "quote": line.strip(),
                              "turn": turn, "status": "pendente", "origem": "rotulo"})
                continue
            for frase in re.split(r'(?<=[.!])\s+', line.strip()):
                kind = _natural_kind(frase) if frase else None
                if kind:
                    found.append({"id": f"item-{len(found) + 1}", "kind": kind,
                                  "text": frase.strip(), "quote": frase.strip(),
                                  "turn": turn, "status": "pendente", "origem": "fala"})
    return found


def _nota_de_origem(versions, sid, vnum, it):
    """Id da nota ORIGINAL de uma aprovação (uma cópia herdada aponta para ela)."""
    if it.get("nota"):
        return it["nota"]
    origem = it.get("herdado_de")
    if origem and 0 < origem <= len(versions):           # estado antigo, sem o campo "nota"
        for o in versions[origem - 1]["items"]:
            if o["kind"] == it["kind"] and o["text"] == it["text"] and o.get("status") == "aprovado":
                return _nota_de_origem(versions, sid, origem, o) if o.get("herdado_de") else note_id(sid, origem, o["id"])
    return note_id(sid, vnum, it["id"])


def _herdar(items, versions, sid=None, superseded=None):
    """Uma decisão humana não é revogada por continuar a conversa: se o mesmo candidato
    (tipo + texto) já foi aprovado ou descartado numa versão anterior, a nova versão já
    nasce com esse status — o cartão reaberto não volta a 'pendente'.

    Exceção: se a aprovação anterior foi SUBSTITUÍDA por outra regra, o mesmo texto
    volta como proposta pendente — é assim que se volta a uma regra antiga."""
    sup = superseded or {}
    decididos = {}
    for v in versions:
        for it in v["items"]:
            if it.get("status") in ("aprovado", "descartado"):
                decididos[(it["kind"], it["text"])] = (v["number"], it)   # vale a decisão mais recente
    for it in items:
        hit = decididos.get((it["kind"], it["text"]))
        if not hit:
            continue
        vnum, old = hit
        origem_v = old.get("herdado_de") or vnum
        if old["status"] == "aprovado":
            nota = _nota_de_origem(versions, sid, vnum, old)
            if nota in sup:
                continue                                 # regra substituída: pode ser re-aprovada
            it.update(status="aprovado", approved_text=old["approved_text"],
                      reviewer=old.get("reviewer"), approved_at=old["approved_at"],
                      herdado_de=origem_v, nota=nota)
        else:
            it.update(status="descartado", reviewer=old.get("reviewer"),
                      discarded_at=old.get("discarded_at"), herdado_de=origem_v)
    return items


_PH = re.compile(r'\[[A-Z]+#\d+\]')


def _cortar(texto, n):
    """Corta o texto JÁ protegido em n caracteres sem partir um marcador ao meio."""
    if len(texto) <= n:
        return texto
    corte = texto[:n]
    if corte.rfind("[") > corte.rfind("]"):
        corte = corte[:corte.rfind("[")]
    return corte.rstrip() + "…"


def note_id(sid, vnum, item_id):
    return f"{sid}/v{vnum}/{item_id}"


def _data_local(iso):
    """Data exibida no fuso da máquina (o registro fica em UTC). Evita mostrar
    'amanhã' para quem aprova à noite no Brasil."""
    try:
        return datetime.fromisoformat(iso).astimezone().date().isoformat()
    except (ValueError, TypeError):
        return (iso or "")[:10]


def _motivo_bloqueio(bloqueios):
    """Mensagem de bloqueio segura: só categoria e local, nunca conteúdo ou mapa."""
    cats = set()
    for _onde, info in bloqueios:
        cats.update(info.get("residuos") or [])
        if info.get("holds"):
            cats.add("nome-ambiguo")
    onde = ", ".join(sorted({o for o, _ in bloqueios}))
    motivo = ", ".join(sorted(cats)) or "resíduo"
    return f"Retido pelo portão de privacidade (fail-closed) em: {onde} · motivo: {motivo}."


class Store:
    def __init__(self, path=None):
        """path=None → só memória (padrão da demo e dos testes). Com `path`, o
        conhecimento aprovado SOBREVIVE a reinícios: carrega na abertura e grava
        (atômico) a cada mutação. É a prova de 'memória que não se perde ao fechar'."""
        self.lock = threading.RLock()
        self.path = path
        self.data = {"sources": {}, "events": []}
        self._texto_disco = None          # o arquivo como estava na última leitura/gravação
        self._sincronizar()

    def _ler_disco(self):
        try:
            with open(self.path, encoding="utf-8") as fh:
                return fh.read()
        except OSError:
            return None

    def _sincronizar(self):
        """Outra aba (ou outro processo) gravou o MESMO arquivo depois da nossa última
        leitura ou gravação? Então recarrega ANTES de ler ou mudar: ninguém grava por
        cima do que outro já confirmou. Arquivo apagado = dados apagados lá."""
        if not self.path:
            return
        texto = self._ler_disco()
        if texto == self._texto_disco:
            return
        self._texto_disco = texto
        if texto is None:
            self.data = {"sources": {}, "events": []}
            return
        try:
            d = json.loads(texto)
        except ValueError:
            return  # estado corrompido → mantém o que tem, sem derrubar o servidor
        if isinstance(d, dict) and isinstance(d.get("sources"), dict) and isinstance(d.get("events"), list):
            self.data = d

    def _persist(self, data):
        if not self.path:
            return
        if self._ler_disco() != self._texto_disco:
            # outro gravou entre a nossa leitura e esta gravação: não sobrescreve
            self._sincronizar()
            raise ValueError("A memória mudou em outra aba enquanto você revisava. Nada foi "
                             "guardado: confira de novo.")
        texto = json.dumps(data, ensure_ascii=False)
        if sys.platform == "emscripten":
            # navegador (Pyodide): grava direto, SEM renomear — no sistema de arquivos em
            # memória do navegador, um rename por cima deixa o nome antigo em cache e um
            # arquivo apagado depois "volta" com o conteúdo velho. Lá a atomicidade já vem da
            # transação do banco do navegador (uma operação por vez, mesmo entre abas).
            with open(self.path, "w", encoding="utf-8") as fh:
                fh.write(texto)
        else:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                fh.write(texto)
            os.replace(tmp, self.path)  # troca atômica: nunca deixa arquivo parcial
        self._texto_disco = texto

    # -- captura --------------------------------------------------------- #
    def _por_titulo(self, titulo):
        """Conversa já guardada cujo título (protegido) é este — ou None."""
        with self.lock:
            self._sincronizar()
            achadas = [(s["versions"][-1].get("captured_at", ""), sid)
                       for sid, s in self.data["sources"].items()
                       if s.get("versions") and s["versions"][-1].get("title") == titulo]
        return max(achadas)[1] if achadas else None

    def _preparar(self, payload, permitir_retido=False):
        """Valida e SANITIZA a conversa inteira, sem tocar no estado. Devolve
        (sid, public, sanit, vhash, retidos). Retido pelo portão → ValueError seguro
        (ou, na prévia, a lista do que foi retido, para a pessoa corrigir).

        Duas passadas com o MESMO mapa: a 1ª reconhece as pessoas da conversa inteira;
        a 2ª aplica esse conhecimento em todos os turnos e no título ("Joana Prado"
        reconhecida no turno 3 também sai do turno 1). Marcadores que já vêm no texto
        (da prévia) são reservados, para não repetir número de outra pessoa."""
        if not isinstance(payload, dict):
            raise ValueError("Conversa inválida.")
        por_titulo = payload.get("por_titulo") is True
        source_id = payload.get("source_id")
        if not por_titulo and (not isinstance(source_id, str) or not 1 <= len(source_id) <= 500):
            raise ValueError("Informe um identificador de conversa.")
        raw = payload.get("messages")
        if not isinstance(raw, list) or not raw or len(raw) > 500:
            raise ValueError("Informe de 1 a 500 mensagens.")
        for msg in raw:
            if (not isinstance(msg, dict) or msg.get("role") not in ("user", "assistant")
                    or not isinstance(msg.get("text"), str)):
                raise ValueError("Cada mensagem exige role user/assistant e text.")
            if len(msg["text"]) > 20000:
                raise ValueError("Mensagem acima do limite da demonstração.")
        titulo_bruto = payload.get("title")
        if not isinstance(titulo_bruto, str) or not titulo_bruto.strip():
            titulo_bruto = "Conversa sem título"
        titulo_bruto = titulo_bruto[:2000]
        mapa = {}   # pseudônimos consistentes na conversa inteira; só em memória, nunca gravado
        for t in [m["text"] for m in raw] + [titulo_bruto]:
            for ph in _PH.findall(t):
                mapa[ph] = ph                            # reserva o número já usado
        for msg in raw:                                  # 1ª passada: quem é pessoa aqui
            scrub(msg["text"], mapa)
        scrub(titulo_bruto, mapa)
        messages, sanit, bloqueios = [], {"infra": 0, "pii": 0, "nomes": 0}, []
        for n, msg in enumerate(raw, 1):                 # 2ª passada: aplica em tudo
            clean, info = scrub(msg["text"], mapa)
            for k in sanit:
                sanit[k] += info[k]
            if info["held"]:
                bloqueios.append((f"turno {n}", info))
            messages.append({"role": msg["role"], "text": clean})
        title, tinfo = scrub(titulo_bruto, mapa)
        title = _cortar(title, 180)                      # corta DEPOIS de proteger
        mapa.clear()
        if tinfo["held"]:
            bloqueios.append(("título", tinfo))
        # PORTÃO FAIL-CLOSED: qualquer trecho retido aborta ANTES de tocar o estado —
        # nada de fonte, versão, item ou evento parcial. A mensagem de erro só cita
        # categoria e local (o turno); nunca o conteúdo nem o mapa reverso.
        if bloqueios and not permitir_retido:
            raise ValueError(_motivo_bloqueio(bloqueios) + " Nada foi capturado.")
        retidos = [{"onde": onde, "motivo": _motivo_bloqueio([(onde, info)])} for onde, info in bloqueios]
        public = {"title": title, "messages": messages}
        if por_titulo:
            # conversa colada: o id NUNCA deriva do texto bruto. Mesmo título (já
            # protegido) continua a mesma conversa; título novo = id aleatório.
            sid = self._por_titulo(title) or ("fonte-" + uuid.uuid4().hex[:12])
        else:
            sid = "fonte-" + _digest(source_id)[:12]
        return sid, public, sanit, _digest(repr(public)), retidos

    def previa(self, payload):
        """PRÉVIA da captura: o texto JÁ sanitizado e os candidatos, sem gravar NADA.
        A pessoa confere (e pode editar) o que vai para a memória antes da primeira
        gravação — o que a heurística deixar escapar, ela vê aqui. Um trecho retido
        pelo portão NÃO impede a prévia: ela aponta o turno, para a pessoa corrigir."""
        sid, public, sanit, vhash, retidos = self._preparar(payload, permitir_retido=True)
        with self.lock:
            self._sincronizar()
            fonte = copy.deepcopy(self.data["sources"].get(sid, {}))
            sup = copy.deepcopy(self.data.get("superseded", {}))
        versoes = fonte.get("versions", [])
        duplicada = bool(versoes) and versoes[-1]["hash"] == vhash
        return {"source_id": sid, "previa": True, "sanit": sanit, "title": public["title"],
                "messages": public["messages"], "retidos": retidos,
                "continua_versao": len(versoes), "duplicada": duplicada,
                # recaptura idêntica: as decisões são as da versão já guardada
                "items": (copy.deepcopy(versoes[-1]["items"]) if duplicada
                          else _herdar(_suggestions(public["messages"]), versoes, sid, sup))}

    def capture(self, payload):
        sid, public, sanit, vhash, _ = self._preparar(payload)
        with self.lock:
            self._sincronizar()
            data = copy.deepcopy(self.data)
            # A tela diz para onde vai gravar (conversa nova ou versão N de uma existente).
            # Se o destino real for outro (título editado depois do cálculo, outra aba…),
            # nada é gravado: a pessoa confere a prévia de novo.
            existentes = len(data["sources"].get(sid, {}).get("versions", []))
            esperado = payload.get("esperado_versoes")
            fonte_esperada = payload.get("esperado_fonte")
            if ((isinstance(esperado, int) and not isinstance(esperado, bool) and esperado != existentes)
                    or (isinstance(fonte_esperada, str) and fonte_esperada != sid)):
                raise ValueError("O destino mudou desde a prévia (conversa nova × versão de uma já "
                                 "guardada). Nada foi guardado: confira a prévia de novo.")
            source = data["sources"].setdefault(sid, {"id": sid, "versions": []})
            duplicada = bool(source["versions"]) and source["versions"][-1]["hash"] == vhash
            items = (source["versions"][-1]["items"] if duplicada else
                     _herdar(_suggestions(public["messages"]), source["versions"], sid,
                             data.get("superseded", {})))
            # A tela também mostrou QUAIS decisões vão para a revisão e quais vêm herdadas
            # (e com que texto aprovado). Se forem outras, nada é gravado.
            itens_mostrados = payload.get("esperado_itens")
            if isinstance(itens_mostrados, list):
                reais = [[i["kind"], i["text"], i["status"], i.get("approved_text", "")]
                         for i in items if i["kind"] in ("decisao", "regra")]
                if itens_mostrados != reais:
                    raise ValueError("As decisões herdadas mudaram desde a prévia. Nada foi "
                                     "guardado: confira a prévia de novo.")
            if duplicada:
                v = source["versions"][-1]
                return {"source_id": sid, "version": v["number"], "duplicate": True,
                        "sanit": sanit, "items": v["items"], "title": v["title"],
                        "messages": v["messages"]}
            number = len(source["versions"]) + 1
            version = {**public, "hash": vhash, "number": number,
                       "captured_at": _now(), "items": items}
            source["versions"].append(version)
            data["events"].append({"action": "captura", "source_id": sid, "version": number, "at": _now()})
            self._persist(data)
            self.data = data
            return {"source_id": sid, "version": number, "duplicate": False,
                    "sanit": sanit, "items": version["items"], "title": public["title"],
                    "messages": public["messages"]}

    def discard(self, sid, version, item_id, actor="Revisor local (sem autenticação)"):
        """DESCARTAR um candidato: decisão humana explícita de que aquilo não vira
        conhecimento. Fica registrado e não volta como pendente ao continuar a conversa."""
        with self.lock:
            self._sincronizar()
            data = copy.deepcopy(self.data)
            source = data["sources"].get(sid)
            if not source or source["versions"][-1]["number"] != version:
                raise ValueError("A conversa mudou. Reabra a versão atual antes de revisar.")
            item = next((i for i in source["versions"][-1]["items"] if i["id"] == item_id), None)
            if not item:
                raise ValueError("Candidato não encontrado.")
            if item["status"] == "aprovado":
                raise ValueError("Item já aprovado; para mudar a regra, aprove uma nova que a substitua.")
            if item["status"] == "descartado":
                return {"discarded": True, "duplicate": True}
            item.update(status="descartado", reviewer=actor, discarded_at=_now())
            data["events"].append({"action": "descarte", "source_id": sid, "version": version,
                                   "item_id": item_id, "at": item["discarded_at"]})
            self._persist(data)
            self.data = data
            return {"discarded": True, "duplicate": False}

    # -- revisão (portão humano) ----------------------------------------- #
    def review(self, sid, version, item_id, text, actor="Revisor local (sem autenticação)",
               substitui=None):
        """Aprova um candidato. `substitui` = ids de notas que esta aprovação SUBSTITUI
        (decisão humana explícita): elas saem da busca e ficam no histórico como
        superadas, com a referência de quem as substituiu."""
        if not isinstance(text, str) or not text.strip() or len(text) > 2000:
            raise ValueError("Informe uma nota entre 1 e 2000 caracteres.")
        substitui = substitui or []
        if (not isinstance(substitui, list) or len(substitui) > 10
                or not all(isinstance(x, str) and 0 < len(x) <= 300 for x in substitui)):
            raise ValueError("Lista de notas substituídas inválida.")
        approved, ainfo = scrub(text.strip())
        # PORTÃO: texto de aprovação retido não vira conhecimento; estado preservado.
        if ainfo["held"]:
            raise ValueError(_motivo_bloqueio([("texto de aprovação", ainfo)]) + " Nada foi aprovado.")
        with self.lock:
            self._sincronizar()
            data = copy.deepcopy(self.data)
            source = data["sources"].get(sid)
            if not source or source["versions"][-1]["number"] != version:
                raise ValueError("A conversa mudou. Reabra a versão atual antes de revisar.")
            current = source["versions"][-1]
            item = next((i for i in current["items"] if i["id"] == item_id), None)
            if not item:
                raise ValueError("Candidato não encontrado.")
            if item["kind"] not in ("decisao", "regra"):
                raise ValueError("Ideias e pendências não viram conhecimento aprovado.")
            if item["status"] == "aprovado":
                if item.get("approved_text") == approved:
                    return {"approved": True, "duplicate": True, "approved_text": approved}
                raise ValueError("Aprovação preservada. Reabra a versão atual.")
            if item["status"] == "descartado":
                raise ValueError("Item descartado. O mesmo texto continua descartado; para "
                                 "aproveitar a ideia, escreva a regra de outro jeito na conversa.")
            item.update(status="aprovado", approved_text=approved,
                        reviewer=actor, approved_at=_now())
            novo = note_id(sid, version, item_id)
            data["events"].append({"action": "aprovacao", "source_id": sid, "version": version,
                                   "item_id": item_id, "at": item["approved_at"],
                                   "approved_hash": _digest(approved)})
            sup = data.setdefault("superseded", {})
            for antigo in substitui:
                if antigo == novo:
                    continue
                sup[antigo] = {"by": novo, "at": item["approved_at"]}
                data["events"].append({"action": "substituicao", "antiga": antigo,
                                       "nova": novo, "at": item["approved_at"]})
            self._persist(data)
            self.data = data
            return {"approved": True, "duplicate": False, "id": novo, "approved_text": approved,
                    "substitui": [x for x in substitui if x != novo]}

    # -- leitura --------------------------------------------------------- #
    def snapshot(self):
        with self.lock:
            self._sincronizar()
            return copy.deepcopy(self.data)

    def notes(self):
        """Conhecimento aprovado como notas (id estável: fonte/vN/item).

        Varre TODAS as versões: continuar a conversa não revoga uma aprovação
        anterior. Cópias herdadas (a mesma aprovação vista numa versão nova) não viram
        nota de novo — a nota é a da aprovação ORIGINAL. Uma re-aprovação depois de uma
        substituição é uma nota nova. A vigência é aplicada em `acervo()`."""
        out = []
        for sid, source in self.snapshot()["sources"].items():
            for version in source["versions"]:
                for item in version["items"]:
                    if item.get("status") != "aprovado" or item.get("herdado_de"):
                        continue
                    out.append({"id": note_id(sid, version["number"], item["id"]),
                                "titulo": version["title"], "titulo_conversa": True,
                                "estado": "consolidado", "classe": "CONSOLIDADO",
                                "fonte": f"{sid} · v{version['number']} · turno {item['turn']}",
                                "data": _data_local(item["approved_at"]), "corpo": item["approved_text"],
                                # para comparar o texto aprovado com a fala (já protegida) de origem
                                "citacao": item.get("quote", ""), "proposta": item.get("text", "")})
        return out

    def superseded(self):
        """{id_nota_antiga: {"by": id_nota_nova, "at": quando}}."""
        with self.lock:
            self._sincronizar()
            return copy.deepcopy(self.data.get("superseded", {}))

    def acervo(self, semente=()):
        """Semente + conhecimento aprovado, com VIGÊNCIA aplicada: nota substituída
        vira classe SUPERADA (fica no histórico, sai da busca) e aponta a nova."""
        sup = self.superseded()
        out, vistas = [], set()
        for n in list(semente) + self.notes():
            s = sup.get(n["id"])
            if s:
                n = {**n, "estado": "superada", "classe": "SUPERADA", "substituida_por": s["by"]}
            else:
                chave = (n["id"].split("/")[0], n.get("corpo"))
                if "/" in n["id"] and chave in vistas:
                    continue                             # mesma regra vigente duas vezes: uma só
                vistas.add(chave)
            out.append(n)
        return out
