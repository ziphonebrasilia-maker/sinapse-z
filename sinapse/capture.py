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
import threading
import unicodedata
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


def _suggestions(messages):
    """Seleção determinística — só turnos do humano, nunca da IA."""
    found = []
    for turn, msg in enumerate(messages, 1):
        if msg["role"] != "user":
            continue
        for line in msg["text"].splitlines():
            m = _MARK.match(line)
            if not m:
                continue
            kind = _KIND[_norm(m.group(1))]
            found.append({"id": f"item-{len(found) + 1}", "kind": kind,
                          "text": m.group(2).strip(), "quote": line.strip(),
                          "turn": turn, "status": "pendente"})
    return found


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
        if path and os.path.exists(path):
            try:
                with open(path, encoding="utf-8") as fh:
                    d = json.load(fh)
                if isinstance(d, dict) and isinstance(d.get("sources"), dict) and isinstance(d.get("events"), list):
                    self.data = d
            except (ValueError, OSError):
                pass  # estado corrompido → começa limpo, sem derrubar o servidor

    def _persist(self, data):
        if not self.path:
            return
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False)
        os.replace(tmp, self.path)  # troca atômica: nunca deixa arquivo parcial

    # -- captura --------------------------------------------------------- #
    def capture(self, payload):
        if not isinstance(payload, dict):
            raise ValueError("Conversa inválida.")
        source_id = payload.get("source_id")
        if not isinstance(source_id, str) or not 1 <= len(source_id) <= 500:
            raise ValueError("Informe um identificador de conversa.")
        raw = payload.get("messages")
        if not isinstance(raw, list) or not raw or len(raw) > 500:
            raise ValueError("Informe de 1 a 500 mensagens.")
        messages, sanit = [], {"infra": 0, "pii": 0, "nomes": 0}
        bloqueios = []
        for idx, msg in enumerate(raw, 1):
            if (not isinstance(msg, dict) or msg.get("role") not in ("user", "assistant")
                    or not isinstance(msg.get("text"), str)):
                raise ValueError("Cada mensagem exige role user/assistant e text.")
            if len(msg["text"]) > 20000:
                raise ValueError("Mensagem acima do limite da demonstração.")
            clean, info = scrub(msg["text"])
            for k in sanit:
                sanit[k] += info[k]
            if info["held"]:
                bloqueios.append(("mensagem", info))
            messages.append({"role": msg["role"], "text": clean})
        title, tinfo = scrub(str(payload.get("title", "Conversa sem título"))[:180])
        if tinfo["held"]:
            bloqueios.append(("título", tinfo))
        # PORTÃO FAIL-CLOSED: qualquer trecho retido aborta a captura ANTES de tocar o
        # estado — nada de fonte, versão, item ou evento parcial. A mensagem de erro só
        # cita categoria e local; nunca o conteúdo nem o mapa reverso.
        if bloqueios:
            raise ValueError(_motivo_bloqueio(bloqueios) + " Nada foi capturado.")
        public = {"title": title, "messages": messages}
        vhash = _digest(repr(public))
        sid = "fonte-" + _digest(source_id)[:12]
        with self.lock:
            data = copy.deepcopy(self.data)
            source = data["sources"].setdefault(sid, {"id": sid, "versions": []})
            if source["versions"] and source["versions"][-1]["hash"] == vhash:
                v = source["versions"][-1]
                return {"source_id": sid, "version": v["number"], "duplicate": True,
                        "sanit": sanit, "items": v["items"]}
            number = len(source["versions"]) + 1
            version = {**public, "hash": vhash, "number": number,
                       "captured_at": _now(), "items": _suggestions(messages)}
            source["versions"].append(version)
            data["events"].append({"action": "captura", "source_id": sid, "version": number, "at": _now()})
            self._persist(data)
            self.data = data
            return {"source_id": sid, "version": number, "duplicate": False,
                    "sanit": sanit, "items": version["items"]}

    # -- revisão (portão humano) ----------------------------------------- #
    def review(self, sid, version, item_id, text, actor="Revisor local (sem autenticação)"):
        if not isinstance(text, str) or not text.strip() or len(text) > 2000:
            raise ValueError("Informe uma nota entre 1 e 2000 caracteres.")
        approved, ainfo = scrub(text.strip())
        # PORTÃO: texto de aprovação retido não vira conhecimento; estado preservado.
        if ainfo["held"]:
            raise ValueError(_motivo_bloqueio([("texto de aprovação", ainfo)]) + " Nada foi aprovado.")
        with self.lock:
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
                    return {"approved": True, "duplicate": True}
                raise ValueError("Aprovação preservada. Reabra a versão atual.")
            item.update(status="aprovado", approved_text=approved,
                        reviewer=actor, approved_at=_now())
            data["events"].append({"action": "aprovacao", "source_id": sid, "version": version,
                                   "item_id": item_id, "at": item["approved_at"],
                                   "approved_hash": _digest(approved)})
            self._persist(data)
            self.data = data
            return {"approved": True, "duplicate": False}

    # -- leitura --------------------------------------------------------- #
    def snapshot(self):
        with self.lock:
            return copy.deepcopy(self.data)

    def notes(self):
        """Conhecimento aprovado como notas para o recall.

        Varre TODAS as versões, não só a última: continuar a conversa (ex.: uma
        despedida) cria uma v2 com os itens de novo pendentes, mas a aprovação da v1
        não é revogada — ela precisa continuar consultável (bug C03). Dedupe por
        (fonte, texto aprovado) garante que a mesma regra apareça uma única vez; uma
        regra de fato editada e reaprovada aparece como outra nota, com sua origem."""
        out, seen = [], set()
        for sid, source in self.snapshot()["sources"].items():
            for version in source["versions"]:
                for item in version["items"]:
                    if item.get("status") != "aprovado":
                        continue
                    key = (sid, item["approved_text"])
                    if key in seen:
                        continue
                    seen.add(key)
                    out.append({"id": item["id"], "titulo": version["title"],
                                "estado": "consolidado", "classe": "CONSOLIDADO",
                                "fonte": f"{sid} · v{version['number']} · turno {item['turn']}",
                                "data": item["approved_at"][:10], "corpo": item["approved_text"]})
        return out
