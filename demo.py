#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Sinapse Z — demo headless (sem navegador). Roda o arco completo no terminal.

    python3 demo.py

Mostra: sanitização (com homógrafo), captura+revisão, e recall (tema × silêncio).
Útil para o júri validar em um comando, sem subir servidor."""
import json
import os

from sinapse import recall, vault
from sinapse.capture import Store
from sinapse.sanitize import scrub

BASE = os.path.dirname(os.path.abspath(__file__))


def linha(t):
    print("\n" + "=" * 68 + f"\n{t}\n" + "=" * 68)


def main():
    linha("1) SANITIZAÇÃO — infra · PII · nome por homógrafo · portão")
    amostra = ("A Vitória pediu a 2ª via; o show foi em Vitória e no fim foi uma "
               "vitória. Cliente Tiago, CPF 123.456.789-00, IP 192.168.0.14.")
    out, info = scrub(amostra)
    print("entrada :", amostra)
    print("saída   :", out)
    print("camadas : infra=%d pii=%d nomes=%d portão=%s" %
          (info["infra"], info["pii"], info["nomes"], "ok" if info["gate_ok"] else "reteve"))

    linha("2) CAPTURA → REVISÃO (só Decisão/Regra viram conhecimento)")
    st = Store()
    convs = json.load(open(os.path.join(BASE, "fixtures/conversas.json")))["conversas"]
    for conv in convs:
        res = st.capture(conv)
        aprov = 0
        for it in res["items"]:
            if it["kind"] in ("decisao", "regra"):
                st.review(res["source_id"], res["version"], it["id"], it["text"])
                aprov += 1
        print(f"- {conv['title']}: {len(res['items'])} candidatos, {aprov} aprovados "
              f"(sanit: pii={res['sanit']['pii']} nomes={res['sanit']['nomes']})")

    notas = vault.carregar(os.path.join(BASE, "vault_demo")) + st.notes()
    print(f"cofre: {len(notas)} notas (semente + aprovadas)")

    linha("3) RECALL ATIVO — tema traz memória, conversa cai em silêncio")
    for q in ["como a gente distribui os leads entre os atendentes?",
              "qual a chave do lead?",
              "como funciona a privacidade e o homógrafo no acervo?",
              "e aí, tudo certo? qual o próximo passo de hoje?"]:
        r = recall.consultar(q, notas)
        print(f"\n» {q}")
        print(recall.bloco(r) if r["hits"] else "  🤫 silêncio (%s)" % r["motivo"])

    print("\nOK — arco completo. Dados fictícios, stdlib, local.\n")


if __name__ == "__main__":
    main()
