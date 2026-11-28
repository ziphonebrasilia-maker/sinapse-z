# -*- coding: utf-8 -*-
"""Avaliação reproduzível do Sinapse Z num domínio que a demo não usa (lavanderia fictícia).

    python3 avaliacao/avaliar.py               # conjunto de desenvolvimento (lavanderia)
    python3 avaliacao/avaliar.py reservados    # conjunto reservado (pet shop) — ver a ressalva no README
    python3 avaliacao/avaliar.py casuais       # conversa pessoal com palavras do trabalho (reservado)
    python3 avaliacao/avaliar.py independente  # casos de um autor alheio ao desenvolvimento
    python3 avaliacao/avaliar.py --json        # números em JSON

Passa pelo MESMO caminho da demo (sinapse/api.py): captura cada regra, aprova o
candidato sem editar, e então faz as perguntas. O conjunto (casos.json) foi escrito antes
de rodar e não é ajustado para passar. Stdlib, sem rede, sem modelo de linguagem.
"""
import json
import os
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

from sinapse.api import Api          # noqa: E402
from sinapse.capture import Store    # noqa: E402
from sinapse.sanitize import scrub   # noqa: E402


def _ids(api, pergunta):
    _, r = api.post("/api/recall", {"prompt": pergunta})
    return [h["id"] for h in r.get("hits", [])]


def _medir(api, lista, id_de):
    out = {"n": len(lista), "primeiro": 0, "entre_os_achados": 0, "silencio": 0, "errado": 0, "erros": []}
    for q in lista:
        achou = _ids(api, q["texto"])
        alvo = id_de[q["regra"]]
        if achou and achou[0] == alvo:
            out["primeiro"] += 1
        if alvo in achou:
            out["entre_os_achados"] += 1
        else:
            out["erros"].append({"pergunta": q["texto"], "esperado": q["regra"],
                                 "resultado": "silêncio" if not achou else "outra nota"})
            if achou:
                out["errado"] += 1
            else:
                out["silencio"] += 1
    return out


ARQUIVOS = {"desenvolvimento": "casos.json", "reservados": "casos_reservados.json"}


def avaliar(conjunto="desenvolvimento"):
    with open(os.path.join(RAIZ, "avaliacao", ARQUIVOS[conjunto]), encoding="utf-8") as fh:
        casos = json.load(fh)
    api = Api(Store(), RAIZ)

    # antes de aprovar: nada da lavanderia existe — o certo é não responder com ela
    antes = {}
    for q in casos["perguntas"]:
        antes[q["texto"]] = _ids(api, q["texto"])

    id_de = {}
    for r in casos["regras"]:
        _, cap = api.post("/api/capture", {"source_id": "aval-" + r["id"], "title": "Avaliação " + r["id"],
                                           "messages": [{"role": "user", "text": r["texto"]}]})
        it = cap["items"][0]
        st, ap = api.post("/api/approve", {"source_id": cap["source_id"], "version": cap["version"],
                                           "item_id": it["id"], "text": it["text"], "substitui": []})
        assert st == 200, ap
        id_de[r["id"]] = ap["id"]

    diretas = _medir(api, casos["perguntas"], id_de)
    parafr = _medir(api, casos["parafrases"], id_de)

    casual = {"n": len(casos["casuais"]), "silencio": 0, "erros": []}
    for msg in casos["casuais"]:
        if _ids(api, msg):
            casual["erros"].append(msg)
        else:
            casual["silencio"] += 1

    # "erro evitado": a mesma pergunta, antes da aprovação (sem memória) e depois.
    # Exige lista VAZIA antes (sugestão da auditoria de 28/11).
    evitado = {"n": 0, "antes_silencio_depois_regra": 0}
    for q in casos["perguntas"]:
        evitado["n"] += 1
        depois = _ids(api, q["texto"])
        # silêncio de verdade antes (nenhum resultado, nem nota-semente) e a regra certa depois
        if not antes[q["texto"]] and id_de[q["regra"]] in depois:
            evitado["antes_silencio_depois_regra"] += 1

    protecao = {}
    for c in casos["protecao"]:
        limpo, _ = scrub(c["texto"])
        ok = all(s not in limpo for s in c["esconder"]) and all(s in limpo for s in c["manter"])
        cat = protecao.setdefault(c["cat"], {"n": 0, "ok": 0, "erros": []})
        cat["n"] += 1
        if ok:
            cat["ok"] += 1
        else:
            cat["erros"].append({"entrada": c["texto"], "saida": limpo})

    # integridade: aprovar sem editar não pode estragar a regra (valor/termo some)
    regras_intactas = {"n": len(casos["regras"]), "ok": 0, "erros": []}
    notas = {n["id"]: n for n in api.acervo()}
    for r in casos["regras"]:
        corpo = notas[id_de[r["id"]]]["corpo"]
        esperado = r["texto"].split(":", 1)[1].strip()
        if corpo == esperado:
            regras_intactas["ok"] += 1
        else:
            regras_intactas["erros"].append({"regra": r["id"], "esperado": esperado, "gravado": corpo})

    return {"perguntas_diretas": diretas, "parafrases": parafr, "conversa_casual": casual,
            "antes_e_depois": evitado, "protecao": protecao, "regras_intactas": regras_intactas}


def casuais_reservadas(arquivo="casuais_reservadas.json"):
    """Silêncio em conversa PESSOAL que usa palavras do trabalho (compra, telefone, fila,
    aprovação…), com TODAS as regras das conversas de exemplo aprovadas — o cenário mais
    propenso a ruído. Conjuntos congelados no git antes do ajuste que medem:
    avaliacao/casuais_reservadas.json (vida pessoal) e casuais_lazer_reservadas.json (lazer)."""
    with open(os.path.join(RAIZ, "fixtures", "conversas.json"), encoding="utf-8") as fh:
        conversas = json.load(fh)["conversas"]
    api = Api(Store(), RAIZ)
    for c in conversas:
        _, cap = api.post("/api/capture", c)
        for it in cap["items"]:
            if it["kind"] in ("decisao", "regra"):
                api.post("/api/approve", {"source_id": cap["source_id"], "version": cap["version"],
                                          "item_id": it["id"], "text": it["text"], "substitui": []})
    with open(os.path.join(RAIZ, "avaliacao", arquivo), encoding="utf-8") as fh:
        frases = json.load(fh)["frases"]
    ruido = [f for f in frases if api.post("/api/recall", {"prompt": f})[1]["hits"]]
    return {"n": len(frases), "silencio": len(frases) - len(ruido), "ruido": ruido}


def independente(caminho):
    """Casos escritos por um autor ALHEIO ao desenvolvimento (avaliacao/independente/): aprova as 8
    regras do negócio dele e mede, pelo mesmo caminho da página, a regra certa em 1º, as perguntas
    úteis que ficaram sem resposta, os acionamentos em conversa pessoal e casual."""
    with open(caminho, encoding="utf-8") as fh:
        casos = json.load(fh)
    api = Api(Store(), RAIZ)
    id_de = {}
    for r in casos["regras"]:
        _, cap = api.post("/api/capture", {"source_id": "ind-" + r["id"], "title": "Independente " + r["id"],
                                           "messages": [{"role": "user", "text": r["texto"]}]})
        it = cap["items"][0]
        st, ap = api.post("/api/approve", {"source_id": cap["source_id"], "version": cap["version"],
                                           "item_id": it["id"], "text": it["text"], "substitui": []})
        assert st == 200, ap
        id_de[r["id"]] = ap["id"]
    res = {"perguntas": _medir(api, casos["perguntas"], id_de),
           "parafrases": _medir(api, casos["parafrases"], id_de)}
    for chave in ("pessoais", "casuais"):
        acionou = [m for m in casos[chave] if _ids(api, m)]
        res[chave] = {"n": len(casos[chave]), "acionou": len(acionou), "frases": acionou}
    if len(casos["pessoais"]) == 20:      # faixas definidas pelo autor: 0-7, 8-15, 16-19
        res["pessoais_por_faixa"] = {
            faixa: sum(1 for m in casos["pessoais"][a:b] if _ids(api, m))
            for faixa, (a, b) in {"uma palavra (8)": (0, 8), "duas ou tres (8)": (8, 16),
                                  "repete a regra (4)": (16, 20)}.items()}
    return res


def tabela_independente(r):
    d, p = r["perguntas"], r["parafrases"]
    linhas = ["| Medida | Resultado |", "|---|---|",
              "| Pergunta com palavras próximas: regra certa em 1º | %s |" % _pct(d["primeiro"], d["n"]),
              "| … sem resposta (silêncio) | %s |" % _pct(d["silencio"], d["n"]),
              "| … só outra regra | %s |" % _pct(d["errado"], d["n"]),
              "| Pergunta com outras palavras: regra certa em 1º | %s |" % _pct(p["primeiro"], p["n"]),
              "| … regra certa entre os achados | %s |" % _pct(p["entre_os_achados"], p["n"]),
              "| … sem resposta (silêncio) | %s |" % _pct(p["silencio"], p["n"]),
              "| … só outra regra | %s |" % _pct(p["errado"], p["n"]),
              "| Conversa pessoal com palavras do trabalho: acionou | %s |" % _pct(r["pessoais"]["acionou"], r["pessoais"]["n"]),
              "| Conversa casual: acionou | %s |" % _pct(r["casuais"]["acionou"], r["casuais"]["n"])]
    for faixa, n in r.get("pessoais_por_faixa", {}).items():
        linhas.append("| … pessoal, %s | %d |" % (faixa, n))
    return "\n".join(linhas)


def _pct(a, b):
    return "%d/%d (%d%%)" % (a, b, round(100.0 * a / b)) if b else "0/0"


def tabela(r):
    d, p, c, e, ri = (r["perguntas_diretas"], r["parafrases"], r["conversa_casual"],
                      r["antes_e_depois"], r["regras_intactas"])
    linhas = [
        "| Medida | Resultado |",
        "|---|---|",
        "| Pergunta sobre uma regra aprovada: a regra certa vem em 1º | %s |" % _pct(d["primeiro"], d["n"]),
        "| … a regra certa vem entre os achados | %s |" % _pct(d["entre_os_achados"], d["n"]),
        "| Conversa casual fica em silêncio | %s |" % _pct(c["silencio"], c["n"]),
        "| Mesma pergunta: silêncio antes de aprovar, regra depois | %s |" % _pct(e["antes_silencio_depois_regra"], e["n"]),
        "| Regra aprovada sem editar fica igual ao texto proposto | %s |" % _pct(ri["ok"], ri["n"]),
        "| Paráfrase com vocabulário distante (limite declarado) | %s |" % _pct(p["entre_os_achados"], p["n"]),
    ]
    for cat, v in r["protecao"].items():
        linhas.append("| Proteção · %s | %s |" % (cat, _pct(v["ok"], v["n"])))
    return "\n".join(linhas)


if __name__ == "__main__":
    if "independente" in sys.argv:
        # python3 avaliacao/avaliar.py independente [arquivo.json]   (padrão: o de desenvolvimento)
        extra = [a for a in sys.argv[1:] if a.endswith(".json")]
        alvo = extra[0] if extra else os.path.join(RAIZ, "avaliacao", "independente", "desenvolvimento.json")
        r = independente(alvo)
        if "--json" in sys.argv:
            print(json.dumps(r, ensure_ascii=False, indent=1))
        else:
            print(tabela_independente(r))
            for k in ("perguntas", "parafrases"):
                for x in r[k]["erros"]:
                    print("  [%s] %s → esperado %s, veio %s" % (k, x["pergunta"], x["esperado"], x["resultado"]))
            for m in r["pessoais"]["frases"] + r["casuais"]["frases"]:
                print("  [acionou]", m)
        sys.exit(0)
    if "casuais" in sys.argv:
        for arq, rotulo in (("casuais_reservadas.json", "vida pessoal"),
                            ("casuais_lazer_reservadas.json", "lazer e entretenimento")):
            if not os.path.exists(os.path.join(RAIZ, "avaliacao", arq)):
                continue
            r = casuais_reservadas(arq)
            print("| Conversa pessoal com palavras do trabalho fica em silêncio · %s (reservado) | %s |"
                  % (rotulo, _pct(r["silencio"], r["n"])))
            for f in r["ruido"]:
                print("  [disparou]", f)
        sys.exit(0)
    res = avaliar("reservados" if "reservados" in sys.argv else "desenvolvimento")
    if "--json" in sys.argv:
        print(json.dumps(res, ensure_ascii=False, indent=1))
        sys.exit(0)
    print(tabela(res))
    print("\nErros, um por um:")
    for k in ("perguntas_diretas", "parafrases"):
        for x in res[k]["erros"]:
            print("  [%s] %s → esperado %s, veio %s" % (k, x["pergunta"], x["esperado"], x["resultado"]))
    for m in res["conversa_casual"]["erros"]:
        print("  [casual que disparou] %s" % m)
    for x in res["regras_intactas"]["erros"]:
        print("  [regra alterada] %s: %r → %r" % (x["regra"], x["esperado"], x["gravado"]))
    for cat, v in res["protecao"].items():
        for x in v["erros"]:
            print("  [proteção · %s] %r → %r" % (cat, x["entrada"], x["saida"]))
