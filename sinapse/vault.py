# -*- coding: utf-8 -*-
"""Sinapse Z — carregador do cofre-demo (notas semente, fictícias).

Lê `vault_demo/*.md` (frontmatter YAML simples: id, titulo, estado, fonte, data)
e devolve notas no mesmo formato de `capture.Store.notes()`, para que o recall
opere sobre semente + conhecimento recém-aprovado, indistintamente.

estado -> classe:  consolidado -> CONSOLIDADO ; candidato -> CANDIDATO (⚠ pendente)
"""
import os
import re

_FM = re.compile(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", re.S)


def _parse(text):
    m = _FM.match(text)
    fm, body = {}, text
    if m:
        for ln in m.group(1).splitlines():
            mm = re.match(r"^([\w_]+):\s*(.*)$", ln)
            if mm:
                fm[mm.group(1)] = mm.group(2).strip().strip('"')
        body = m.group(2).strip()
    return fm, body


def carregar(pasta):
    notes = []
    if not os.path.isdir(pasta):
        return notes
    for f in sorted(os.listdir(pasta)):
        if not f.endswith(".md"):
            continue
        with open(os.path.join(pasta, f), encoding="utf-8") as fh:
            fm, body = _parse(fh.read())
        estado = (fm.get("estado") or "consolidado").lower()
        notes.append({"id": fm.get("id", f[:-3]), "titulo": fm.get("titulo", f[:-3]),
                      "estado": estado,
                      "classe": "CANDIDATO" if estado == "candidato" else "CONSOLIDADO",
                      "fonte": fm.get("fonte", "cofre-demo"),
                      "data": fm.get("data", ""), "corpo": body})
    return notes
