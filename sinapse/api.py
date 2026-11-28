# -*- coding: utf-8 -*-
"""Sinapse Z — rotas da demo, num só lugar.

O MESMO código atende os dois jeitos de rodar a demo:
  • servidor local (`server.py`, só 127.0.0.1) — chama `Api.get/post` por HTTP;
  • navegador (página publicada) — o Python roda DENTRO do navegador de quem
    acessa (Pyodide) e a página chama `Api.post_json` direto, sem servidor: nada
    do que a pessoa digita sai do computador dela.

Rotas: GET  /healthz, /api/fixtures, /api/vault
       POST /api/sanitize, /api/capture, /api/approve, /api/recall, /api/note
"""
import copy
import json
import os

from . import recall, vault
from .sanitize import scrub


class Api:
    def __init__(self, store, raiz):
        self.store = store
        self.raiz = str(raiz)

    # -- acervo ----------------------------------------------------------- #
    def acervo(self):
        """Semente + aprovado, com vigência aplicada (substituídas = SUPERADA)."""
        return self.store.acervo(vault.carregar(os.path.join(self.raiz, "vault_demo")))

    def _vigentes(self):
        return [n for n in self.acervo() if n.get("classe") != "SUPERADA"]

    def _sugestao_substituicao(self, texto):
        """ids das regras vigentes que o texto NOMEIA como substituídas (ou [])."""
        return recall.substituidas_sugeridas(texto, recall.conflitos(texto, self._vigentes()))

    def _anotar_revisao(self, res):
        """Para cada candidato ainda pendente, avisa se ele trata do mesmo assunto de
        uma regra já VIGENTE (possível conflito/substituição). Cópia: não toca o estado."""
        res = copy.deepcopy(res)
        vigentes = self._vigentes()
        for it in res.get("items", []):
            if it.get("kind") in ("decisao", "regra") and it.get("status") not in ("aprovado", "descartado"):
                c = recall.conflitos(it["text"], vigentes)
                sugeridas = set(recall.substituidas_sugeridas(it["text"], c))
                for x in c:
                    x["sugerida"] = x["id"] in sugeridas       # só esta vem pré-marcada
                it["conflitos"] = c
                it["declara_mudanca"] = bool(c) and recall.sugere_substituicao(it["text"])
                it["sugere_substituir"] = bool(sugeridas)
        return res

    def _marcar_conflitos(self, res, acervo):
        """Se duas regras VIGENTES encontradas tratam do mesmo assunto (aprovadas sem
        declarar substituição), avisa o leitor em vez de apresentá-las como se ambas
        valessem sem ressalva."""
        por_id = {n.get("id"): n for n in acervo}
        hits = res.get("hits", [])
        for h in hits:
            outras = [por_id[o["id"]] for o in hits if o is not h and o["id"] in por_id]
            nota = por_id.get(h["id"])
            if nota and outras:
                c = recall.conflitos(nota.get("corpo", ""), outras)
                if c:
                    h["conflito_com"] = [x["id"] for x in c]

    # -- rotas ------------------------------------------------------------ #
    def get(self, path):
        if path == "/healthz":
            return 200, {"status": "ok", "mode": "fictional-demo"}
        if path == "/api/fixtures":
            with open(os.path.join(self.raiz, "fixtures", "conversas.json"), encoding="utf-8") as fh:
                return 200, json.load(fh)
        if path == "/api/vault":
            return 200, {"notas": self.acervo()}
        return 404, {"error": "Rota não encontrada."}

    def _post(self, path, payload):
        if not isinstance(payload, dict):
            raise ValueError("Objeto JSON obrigatório.")
        if path == "/api/sanitize":
            clean, info = scrub(str(payload.get("text", ""))[:20000])
            info.pop("mapa", None)                     # o mapa reverso nunca sai daqui
            return 200, {"clean": clean, "info": info}
        if path == "/api/preview":
            return 200, self._anotar_revisao(self.store.previa(payload))   # nada é gravado
        if path == "/api/capture":
            return 200, self._anotar_revisao(self.store.capture(payload))
        if path == "/api/discard":
            return 200, self.store.discard(payload.get("source_id"), payload.get("version"),
                                           payload.get("item_id"))
        if path == "/api/approve":
            substitui = payload.get("substitui")
            if isinstance(substitui, list):
                vigentes = {n["id"] for n in self._vigentes()}
                if any(not isinstance(x, str) or x not in vigentes for x in substitui):
                    raise ValueError("Só dá para substituir uma regra vigente que existe no cofre.")
            if substitui is None:
                # campo omitido = a mesma sugestão que a tela pré-marca: substitui só a
                # regra vigente que o texto APROVADO nomeia como trocada ("substituindo X",
                # "em vez de X", "no lugar de X"). Lista vazia explícita = não substituir nada.
                substitui = self._sugestao_substituicao(str(payload.get("text", "")))
            return 200, self.store.review(payload.get("source_id"), payload.get("version"),
                                          payload.get("item_id"), payload.get("text", ""),
                                          substitui=substitui)
        if path == "/api/recall":
            acervo = self.acervo()
            anterior = payload.get("anterior")
            res = recall.consultar(str(payload.get("prompt", ""))[:2000], acervo,
                                   anterior=str(anterior)[:2000] if anterior else None)
            self._marcar_conflitos(res, acervo)
            res["bloco"] = recall.bloco(res)
            return 200, res                            # só metadados (sem corpo)
        if path == "/api/note":
            nota = recall.abrir(str(payload.get("id", ""))[:300], self.acervo())
            if nota is None:
                return 404, {"error": "Nota não encontrada."}
            return 200, nota                           # corpo só quando o leitor abre
        return 404, {"error": "Rota não encontrada."}

    def post(self, path, payload):
        """Executa a rota; erro de pedido vira 400 com mensagem segura."""
        try:
            return self._post(path, payload)
        except ValueError as e:                          # nossas mensagens: seguras e legíveis
            return 400, {"error": str(e) or "Pedido inválido."}
        except (TypeError, KeyError, AttributeError, RecursionError):
            return 400, {"error": "Pedido inválido: confira o formato dos campos."}
        except Exception:
            return 500, {"error": "Falha interna. Nenhum detalhe privado é exibido."}

    # -- ponte para o navegador (Pyodide) --------------------------------- #
    def chamar_json(self, metodo, path, texto=""):
        """Entrada/saída em texto JSON, para a página chamar o Python direto."""
        if metodo == "GET":
            status, body = self.get(path)
        else:
            try:
                payload = json.loads(texto or "{}")
            except (ValueError, RecursionError):
                status, body = 400, {"error": "JSON inválido."}
            else:
                status, body = self.post(path, payload)
        return json.dumps({"status": status, "body": body}, ensure_ascii=False)
