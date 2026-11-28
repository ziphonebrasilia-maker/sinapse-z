#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Sinapse Z — servidor local da demo (Hack Brasil).

Serve a UI e a API sobre um Store em memória + o cofre-demo fictício. Só escuta
em 127.0.0.1; não abre conexão externa, não instala hook, não toca disco fora
desta pasta. Não registra conteúdo, identificador nem termo de busca.

Uso:  python3 server.py            (abre em http://127.0.0.1:8770)
      python3 server.py --port N
"""
import argparse
import copy
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from sinapse.capture import Store
from sinapse import recall, vault
from sinapse.sanitize import scrub

ROOT = Path(__file__).resolve().parent
VAULT_DIR = ROOT / "vault_demo"
STORE = Store()

_ASSETS = {
    "/": ("web/index.html", "text/html; charset=utf-8"),
    "/app.js": ("web/app.js", "text/javascript; charset=utf-8"),
    "/style.css": ("web/style.css", "text/css; charset=utf-8"),
}
_CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; "
        "img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")


def acervo():
    """Semente + aprovado, com vigência aplicada (substituídas = SUPERADA)."""
    return STORE.acervo(vault.carregar(str(VAULT_DIR)))


def _sugestao_substituicao(texto):
    """ids das regras vigentes que o texto declara substituir (ou [])."""
    if not recall.sugere_substituicao(texto):
        return []
    vigentes = [n for n in acervo() if n.get("classe") != "SUPERADA"]
    return [c["id"] for c in recall.conflitos(texto, vigentes)]


def _anotar_revisao(res):
    """Para cada candidato ainda pendente, avisa se ele trata do mesmo assunto de
    uma regra já VIGENTE (possível conflito/substituição). Cópia: não toca o estado."""
    res = copy.deepcopy(res)
    vigentes = [n for n in acervo() if n.get("classe") != "SUPERADA"]
    for it in res.get("items", []):
        if it.get("kind") in ("decisao", "regra") and it.get("status") != "aprovado":
            c = recall.conflitos(it["text"], vigentes)
            it["conflitos"] = c
            it["sugere_substituir"] = bool(c) and recall.sugere_substituicao(it["text"])
    return res


class Handler(BaseHTTPRequestHandler):
    server_version = "SinapseZDemo/1.0"

    def log_message(self, *_a):
        pass  # não registra conteúdo nem termos

    def _send(self, status, body, mime="application/json; charset=utf-8"):
        if not isinstance(body, (str, bytes)):
            body = json.dumps(body, ensure_ascii=False)
        if isinstance(body, str):
            body = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", _CSP)
        self.end_headers()
        self.wfile.write(body)

    def _ok_host(self, mutation=False):
        allowed = {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}
        if self.headers.get("Host") not in allowed:
            self._send(403, {"error": "Host não permitido (somente local)."})
            return False
        if mutation and self.headers.get("X-Sinapse-Lab") != "local-demo":
            self._send(403, {"error": "Requisição sem identificação de laboratório."})
            return False
        return True

    # -------------------------------------------------------------- GET -- #
    def do_GET(self):
        if not self._ok_host():
            return
        path = urlparse(self.path).path
        if path in _ASSETS:
            name, mime = _ASSETS[path]
            self._send(200, (ROOT / name).read_bytes(), mime)
        elif path == "/healthz":
            self._send(200, {"status": "ok", "mode": "fictional-demo"})
        elif path == "/api/fixtures":
            self._send(200, json.loads((ROOT / "fixtures/conversas.json").read_text()))
        elif path == "/api/vault":
            self._send(200, {"notas": acervo()})
        else:
            self._send(404, {"error": "Rota não encontrada."})

    # ------------------------------------------------------------- POST -- #
    def do_POST(self):
        if not self._ok_host(mutation=True):
            return
        path = urlparse(self.path).path
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 200000 or self.headers.get("Content-Type", "").split(";")[0] != "application/json":
                raise ValueError("Envie JSON de até 200 KB.")
            payload = json.loads(self.rfile.read(length))
            if not isinstance(payload, dict):
                raise ValueError("Objeto JSON obrigatório.")
            if path == "/api/sanitize":
                clean, info = scrub(str(payload.get("text", ""))[:20000])
                info.pop("mapa", None)  # o mapa reverso nunca sai do servidor
                self._send(200, {"clean": clean, "info": info})
            elif path == "/api/capture":
                res = STORE.capture(payload)
                self._send(200, _anotar_revisao(res))
            elif path == "/api/approve":
                substitui = payload.get("substitui")
                if substitui is None:
                    # campo omitido = a mesma sugestão que a tela pré-marca: substitui só
                    # se o texto APROVADO declara mudança E conflita com regra vigente.
                    # Lista vazia explícita = não substituir nada.
                    substitui = _sugestao_substituicao(str(payload.get("text", "")))
                res = STORE.review(payload.get("source_id"), payload.get("version"),
                                   payload.get("item_id"), payload.get("text", ""),
                                   substitui=substitui)
                self._send(200, res)
            elif path == "/api/recall":
                res = recall.consultar(str(payload.get("prompt", "")), acervo())
                res["bloco"] = recall.bloco(res)
                self._send(200, res)                       # só metadados (sem corpo)
            elif path == "/api/note":
                nota = recall.abrir(str(payload.get("id", ""))[:300], acervo())
                if nota is None:
                    self._send(404, {"error": "Nota não encontrada."})
                else:
                    self._send(200, nota)                  # corpo só quando o leitor abre
            else:
                self._send(404, {"error": "Rota não encontrada."})
        except (ValueError, TypeError, KeyError, json.JSONDecodeError) as e:
            self._send(400, {"error": str(e) or "Pedido inválido."})
        except Exception:
            self._send(500, {"error": "Falha interna. Nenhum detalhe privado é exibido."})


def main():
    global STORE
    ap = argparse.ArgumentParser(description="Sinapse Z — demo local (dados fictícios)")
    ap.add_argument("--port", type=int, default=8770)
    ap.add_argument("--state", default=None,
                    help="arquivo de estado (liga persistência: o conhecimento aprovado "
                         "sobrevive ao reinício). Sem ele, roda só em memória.")
    args = ap.parse_args()
    if args.state:
        STORE = Store(args.state)
    srv = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"Sinapse Z • demo • dados fictícios • http://127.0.0.1:{srv.server_port}", flush=True)
    print("Somente local (127.0.0.1). Ctrl+C encerra. Sem hook, sem rede externa.", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
