# -*- coding: utf-8 -*-
"""Sinapse Z — sanitização em camadas (demo Hack Brasil).

Três camadas + um portão fail-closed, aplicadas nesta ordem obrigatória:

    1. INFRA   — URL, IP, caminho de arquivo, MAC, segredo rotulado.
    2. PII      — CPF, CNPJ, processo (CNJ), telefone, e-mail, cartão, IMEI,
                  valor em reais, recibo, ID de recurso longo.
    3. NOME    — nome próprio de pessoa, decidido por SINAIS (não por dicionário
                  cego), tratando HOMÓGRAFOS (Vitória pessoa × cidade × a palavra
                  "vitória"): só redige quando há sinal de pessoa.
    4. PORTÃO  — relê o texto já limpo; se sobrar resíduo de infra/PII, o item é
                  RETIDO (fail-closed) em vez de seguir para o conhecimento.

Tudo roda em memória. O mapa de pseudônimos ([PESSOA#1] → nome original) é
REVERSÍVEL e nunca sai desta função — na demo ele existe só para mostrar o
antes/depois e é descartado ao fim do pedido.

DADOS FICTÍCIOS: as listas de nomes abaixo são inventadas para a demonstração
(elenco TecnoFácil). Nenhum nome, documento ou identificador real aparece aqui.
"""
import re
import unicodedata

# --------------------------------------------------------------------------- #
# Listas de nomes — FICTÍCIAS (elenco da demo TecnoFácil).                     #
# --------------------------------------------------------------------------- #
# SAFE: nomes próprios comuns, redigidos quando capitalizados fora de início de
#       frase. HOMO: homógrafos (também cidade/palavra) — só com sinal de pessoa.
#       DENY: pessoas "conhecidas", redigidas em qualquer caixa.
_SAFE = "valeria rangel marcela tiago bruno lucia heitor priscila anselmo".split()
_HOMO = "vitoria rosa natal serra".split()          # pessoa × lugar × substantivo
_DENY = "juscelino".split()                          # pessoa conhecida da base

# Sinais em volta do token:
_PLACE_PREP = {"em", "para", "ate", "no", "na", "de", "desde", "rumo"}   # lugar
_PERSON_PREP = {"com"}        # "com Vitória" -> companhia -> sinal FORTE de pessoa
_ARTICLE = {"a", "o"}         # "a Vitória" -> pessoa POSSÍVEL, mas ambíguo -> reter
_ROLES = {"sr", "sra", "dr", "dra", "cliente", "clienta", "atendente", "vendedor",
          "vendedora", "funcionaria", "funcionario", "gerente", "socio", "socia",
          "dona", "dono", "colega", "chefe", "amiga", "amigo", "parceiro", "parceira"}
_SPEECH = {"disse", "falou", "mandou", "pediu", "enviou", "respondeu", "avisou",
           "ligou", "escreveu", "comentou", "perguntou", "reclamou", "confirmou",
           "assinou", "aprovou", "vendeu", "atendeu", "me", "te", "nos", "lhe"}

# --------------------------------------------------------------------------- #
# Camada 1 — INFRA.                                                            #
# --------------------------------------------------------------------------- #
_INFRA = [
    ("URL", re.compile(r'(?i)\bhttps?://[^\s"\'<>`]+')),
    ("CAMINHO", re.compile(r'(?i)(?:[a-z]:[\\/]|~/|/(?:Users|home|private|tmp|var|opt|etc|mnt|srv)/)[^\s"\'<>`]+')),
    ("IP", re.compile(r'\b(?:\d{1,3}\.){3}\d{1,3}\b')),
    ("MAC", re.compile(r'\b(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}\b')),
]
_SECRET = re.compile(r'(?i)\b(senha|password|secret|api[_-]?key|token)\s*[:=]\s*[^\s,;]+')

# --------------------------------------------------------------------------- #
# Camada 2 — PII estruturada.                                                  #
# --------------------------------------------------------------------------- #
_PII = [
    ("CPF", re.compile(r'\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b')),
    ("CNPJ", re.compile(r'\b\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}\b')),
    ("PROCESSO", re.compile(r'\b\d{7}-\d{2}\.\d{4}\.\d\.\d{2}\.\d{4}\b')),
    ("CARTAO", re.compile(r'\b(?:\d[ -]?){16}\b')),
    ("IMEI", re.compile(r'(?<!\d)\d{15}(?!\d)')),
    ("RECIBO", re.compile(r'\bZ-\d{4}-\d{3,6}\b')),
    ("EMAIL", re.compile(r'\b[\w.+-]+@[\w-]+\.[\w.-]+\b')),
    ("TEL", re.compile(r'(?<!\d)(?:\+?55\s?)?\(?\d{2}\)?\s?9?\d{4}[-\s]?\d{4}(?!\d)')),
    ("VALOR", re.compile(r'R\$\s?\d[\d.,]*')),
    ("ID", re.compile(r'\b[A-Za-z0-9_-]{25,}\b')),
]

# --------------------------------------------------------------------------- #
# Camada 3 — NOME próprio por sinais (homógrafo-ciente).                        #
# --------------------------------------------------------------------------- #
_TOKEN = re.compile(r"[A-Za-zÀ-ÿ]+(?:['’\-][A-Za-zÀ-ÿ]+)*")


def deacc(s):
    return "".join(c for c in unicodedata.normalize("NFD", s or "")
                   if unicodedata.category(c) != "Mn").lower()


def _cap(w):
    return bool(re.match(r"[A-ZÀ-Ý]", w))


def _sentence_initial(text, start):
    return start == 0 or bool(re.search(r'[.!?:\n]\s*$', text[max(0, start - 3):start]))


def _redact_names(text, mp, counts):
    """Redige nome de pessoa. Devolve (texto, tiers, holds).

    holds = homógrafo conhecido em posição ambígua -> não vaza, mas sinaliza
    para o portão RETER o item (uma olhada humana decide)."""
    toks = list(_TOKEN.finditer(text))
    decided, holds = [], []
    for i, m in enumerate(toks):
        w = m.group(0)
        wl = deacc(re.sub(r"['’]s$", "", w))        # tira possessivo (Ana's) antes de casar
        # não reprocessar um rótulo [PESSOA#1] já inserido
        if m.start() > 0 and text[m.start() - 1] == '[' and m.end() < len(text) and text[m.end()] == '#':
            continue
        prev = deacc(toks[i - 1].group(0)) if i > 0 else ""
        nxt = deacc(toks[i + 1].group(0)) if i + 1 < len(toks) else ""
        si = _sentence_initial(text, m.start())
        strong = (prev in _ROLES) or (nxt in _SPEECH) or (prev in _PERSON_PREP)  # sinal FORTE de pessoa
        place = (prev in _PLACE_PREP)                    # sinal de lugar (cidade)
        weak = (prev in _ARTICLE)                        # artigo -> pessoa possível, ambíguo
        is_homo = wl in _HOMO

        if wl in _DENY and not is_homo:
            decided.append((m.start(), m.end(), w))      # conhecido: redige em qualquer caixa
            continue
        if not _cap(w):
            continue                                     # minúscula nunca é nome próprio
        if wl in _SAFE and not is_homo:
            decided.append((m.start(), m.end(), w))      # nome seguro (início de frase NÃO anula)
        elif is_homo:
            if place:
                pass                                     # "em Vitória" -> cidade: preserva
            elif strong:
                decided.append((m.start(), m.end(), w))  # "Vitória pediu" / "com Vitória" -> pessoa: redige
            elif weak or wl in _DENY:
                holds.append(w)                          # "a Vitória" / conhecido ambíguo -> RETÉM (não vaza certeza)
            # senão: capitalizado sem sinal (ex.: "Vitória é a capital") -> preserva
    for s, e, orig in sorted(decided, key=lambda x: -x[0]):
        if orig not in mp:
            counts["PESSOA"] += 1
            mp[orig] = f"[PESSOA#{counts['PESSOA']}]"
        text = text[:s] + mp[orig] + text[e:]
    return text, len(decided), holds


# --------------------------------------------------------------------------- #
# Camada 4 — portão fail-closed.                                               #
# --------------------------------------------------------------------------- #
_RESIDUAL = [
    ("IP", re.compile(r'\b(?:\d{1,3}\.){3}\d{1,3}\b')),
    ("EMAIL", re.compile(r'\b[\w.+-]+@[\w-]+\.[\w.-]+\b')),
    ("CPF", re.compile(r'\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b')),
    ("URL", re.compile(r'(?i)\bhttps?://')),
    ("NUM", re.compile(r'(?<!\d)\d{11,}(?!\d)')),   # número longo cru não classificado
]


def gate(text):
    """Relê o texto já sanitizado. Devolve (ok, residuos)."""
    residuos = [name for name, rx in _RESIDUAL if rx.search(text)]
    return (not residuos), residuos


# --------------------------------------------------------------------------- #
# API pública.                                                                 #
# --------------------------------------------------------------------------- #
def scrub(text, mp=None):
    """Sanitiza `text`. Devolve (texto_limpo, info).

    info = {infra, pii, nomes, holds, gate_ok, held, mapa}
    `held=True` quando o portão barra (resíduo) ou há homógrafo ambíguo retido:
    nesse caso o item NÃO deve virar conhecimento sem revisão humana."""
    mp = mp if mp is not None else {}
    counts = {}
    infra_n = pii_n = 0
    out = str(text)

    # 1. infra
    for label, rx in _INFRA:
        def _sub(m, label=label):
            nonlocal infra_n
            infra_n += 1
            key = m.group(0)
            if key not in mp:
                counts[label] = counts.get(label, 0) + 1
                mp[key] = f"[{label}#{counts[label]}]"
            return mp[key]
        out = rx.sub(_sub, out)
    out = _SECRET.sub(lambda m: f"{m.group(1)}=[SEGREDO]", out)

    # 2. PII
    for label, rx in _PII:
        def _sub(m, label=label):
            nonlocal pii_n
            pii_n += 1
            key = m.group(0)
            if key not in mp:
                counts[label] = counts.get(label, 0) + 1
                mp[key] = f"[{label}#{counts[label]}]"
            return mp[key]
        out = rx.sub(_sub, out)

    # 3. nome
    counts["PESSOA"] = 0
    out, nomes_n, holds = _redact_names(out, mp, counts)

    # controle: remove caracteres de controle residuais
    out = ''.join(c for c in out if c in '\n\t' or ord(c) >= 32)

    # 4. portão
    gate_ok, residuos = gate(out)
    held = (not gate_ok) or bool(holds)
    info = {"infra": infra_n, "pii": pii_n, "nomes": nomes_n, "holds": holds,
            "gate_ok": gate_ok, "residuos": residuos, "held": held, "mapa": dict(mp)}
    return out, info
