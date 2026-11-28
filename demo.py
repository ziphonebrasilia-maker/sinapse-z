#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Sinapse Z — demo headless (sem navegador). Roda o arco completo no terminal.

    python3 demo.py

Passa pelo MESMO caminho da página (sinapse/api.py): proteção, prévia, captura,
revisão humana, vigência/conflito e recall (tema × silêncio). Útil como plano B e para o
júri validar em um comando, sem subir servidor nem abrir navegador."""
import os

from sinapse.api import Api
from sinapse.capture import Store

BASE = os.path.dirname(os.path.abspath(__file__))


def linha(t):
    print("\n" + "=" * 68 + f"\n{t}\n" + "=" * 68)


def recall(api, q, anterior=None):
    _, r = api.post("/api/recall", {"prompt": q, "anterior": anterior})
    print(f"\n» {q}")
    if not r["hits"]:
        print("  🤫 silêncio (%s)" % r["motivo"])
        return r
    print(("  ↪ continuação da pergunta anterior\n" if r.get("continuacao") else "") + r["bloco"])
    return r


def main():
    api = Api(Store(), BASE)
    fx = {c["source_id"]: c for c in api.get("/api/fixtures")[1]["conversas"]}

    linha("1) PROTEÇÃO — nome por sinais (homógrafo), valor com contexto, documentos")
    for amostra in ("A Vitória pediu a 2ª via; o show foi em Vitória e no fim foi uma "
                    "vitória. Cliente Tiago, CPF 123.456.789-00, IP 192.168.0.14.",
                    "A gerente Marcela pediu: compra acima de R$ 500 precisa do sócio. "
                    "Ontem paguei R$ 47 do frete."):
        _, s = api.post("/api/sanitize", {"text": amostra})
        print("entrada :", amostra)
        print("saída   :", s["clean"])
        print("camadas : infra=%d pii=%d nomes=%d portão=%s\n" % (
            s["info"]["infra"], s["info"]["pii"], s["info"]["nomes"],
            "ok" if s["info"]["gate_ok"] else "reteve"))

    linha("2) ANTES DE APROVAR — a memória não sabe de nada")
    q = "vou aprovar uma compra de R$ 800, pode?"
    recall(api, q)

    linha("3) PRÉVIA → GUARDAR → APROVAR (só Decisão/Regra viram conhecimento)")
    conv = fx["demo-politica-aprovacao"]
    _, prev = api.post("/api/preview", conv)
    print(f"prévia de “{prev['title']}” — nada gravado ainda; texto já protegido:")
    for m in prev["messages"]:
        print("   ", m["text"])
    _, cap = api.post("/api/capture", conv)
    for it in cap["items"]:
        if it["kind"] in ("decisao", "regra"):
            _, r = api.post("/api/approve", {"source_id": cap["source_id"], "version": cap["version"],
                                             "item_id": it["id"], "text": it["text"], "substitui": []})
            print(f"  ✓ aprovado ({it['kind']}): {r['approved_text']}")
    _, seg = api.post("/api/capture", fx["demo-atendimento-rosa"])
    for it in seg["items"]:
        print(f"  · {it['kind']} — sem botão de aprovar (ideia/pendência não viram regra)")

    linha("4) RECALL ATIVO — a decisão volta quando o assunto volta; estas frases casuais calam\n   (busca por palavras: uma frase pessoal com as palavras da regra também pode trazê-la)")
    r = recall(api, q)
    if r["hits"]:
        _, n = api.post("/api/note", {"id": r["hits"][0]["id"]})
        print(f"  abrir a nota → “{n['corpo']}” (fonte: {n['fonte']})")
    recall(api, "E qual era o limite mesmo?", anterior=q)
    recall(api, "bom dia, tudo certo?")
    recall(api, "valeu, até amanhã!")

    linha("5) VIGÊNCIA — guardar de novo uma regra que já existe gera alerta")
    _, p = api.post("/api/preview", fx["demo-brainstorm-leads"])
    for it in p["items"]:
        for c in it.get("conflitos", []):
            print(f"  ⚠ “{it['text'][:60]}…” trata do mesmo assunto da regra vigente {c['id']}")

    print("\nOK — arco completo. Dados fictícios, stdlib, local, sem modelo de linguagem.\n")


if __name__ == "__main__":
    main()
