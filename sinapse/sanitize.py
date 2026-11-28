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
# Verbo de FALA/AÇÃO interpessoal depois do token → sujeito é pessoa. Inclui
# presente, pretérito e plural (3ª pessoa). Só verbos que implicam um humano
# agindo — NÃO entram genéricos de movimento/estado (vai, vem, fica, tem, é),
# pra não redigir "Empate vai…" ou "Sistema fica…".
_SPEECH = {
    # pretérito (sing.)
    "disse", "falou", "mandou", "pediu", "enviou", "respondeu", "avisou", "ligou",
    "escreveu", "comentou", "perguntou", "reclamou", "confirmou", "assinou",
    "aprovou", "vendeu", "atendeu", "pagou", "recebeu", "autorizou", "solicitou",
    # pretérito (plural)
    "disseram", "falaram", "mandaram", "pediram", "enviaram", "responderam",
    "avisaram", "ligaram", "escreveram", "comentaram", "perguntaram", "reclamaram",
    "confirmaram", "assinaram", "aprovaram", "venderam", "atenderam", "pagaram",
    "receberam", "autorizaram", "solicitaram",
    # presente (sing.)
    "diz", "fala", "manda", "pede", "envia", "responde", "avisa", "liga",
    "escreve", "comenta", "pergunta", "reclama", "confirma", "assina", "aprova",
    "vende", "atende", "paga", "recebe", "autoriza", "solicita",
    # presente (plural)
    "dizem", "falam", "mandam", "pedem", "enviam", "respondem", "avisam", "ligam",
    "escrevem", "comentam", "perguntam", "reclamam", "confirmam", "assinam",
    "aprovam", "vendem", "atendem", "pagam", "recebem", "autorizam", "solicitam",
    # ações de trabalho que pedem um agente humano (passado / presente / plural)
    "revisou", "revisa", "revisam", "revisaram", "conferiu", "confere", "conferem",
    "conferiram", "separou", "separa", "separaram", "verificou", "verifica", "checou",
    "avaliou", "avalia", "entregou", "levou", "trouxe", "buscou", "decidiu", "decide",
    "combinou", "sugeriu", "sugere", "explicou", "informou", "informa", "cancelou",
    "agendou", "marcou", "preparou", "embalou", "despachou", "registrou", "anotou",
    "atualizou", "organizou", "montou", "coordena", "coordenou", "supervisiona",
    # pronomes clíticos
    "me", "te", "nos", "lhe"}
# Construção de NOME antes do token: "se chama X", "chamada X", "sou (a) X",
# "o nome (completo da cliente) é X", "Nome: X" → X é nome próprio.
_NAMING_DIRECT = {"chama", "chamo", "chamava", "chamam", "chamada", "chamado",
                  "chamados", "chamadas"}
_NAMING_NOUN = {"nome", "apelido", "sobrenome"}
# VOCATIVO: nome logo depois de agradecimento/saudação ("Obrigado, João", "Valeu
# Ana", "Bom dia, Rita") — quem é chamado assim é pessoa.
_VOCATIVO = {"obrigado", "obrigada", "valeu", "oi", "ola", "tchau", "parabens"}
_VOCATIVO_VIRGULA = {"dia", "tarde", "noite"}      # "Bom dia, Rita" (exige a vírgula)
# Partículas que ligam partes de um nome completo ("Maria da Silva").
_PARTICLES = {"da", "de", "do", "das", "dos"}
# Palavras que NUNCA são nome, mesmo capitalizadas (início de frase, marcadores,
# papéis, preposições): não iniciam nem estendem uma cadeia de nome.
_NOT_NAME = (_ROLES | _PLACE_PREP | _ARTICLE | _PERSON_PREP | {
    "os", "as", "um", "uma", "nos", "nas", "pra", "por", "se", "mas", "e", "ou",
    "hoje", "ontem", "amanha", "agora", "depois", "antes", "quando", "onde", "como",
    "entao", "decisao", "regra", "pendencia", "ideia", "limite", "obrigado",
    "obrigada", "oi", "ola", "bom", "boa", "sim", "nao", "ja", "combinado"})
# Verbo de pagamento no PASSADO = episódio financeiro (não política): o valor
# junto dele é redigido mesmo que haja palavra de limite por perto.
_PAY = {"paguei", "pagou", "pagaram", "gastei", "gastou", "gastamos", "gastaram",
        "custou", "custaram", "recebi", "recebeu", "recebemos", "comprei", "comprou",
        "compramos", "transferi", "transferiu", "depositei", "depositou", "cobrou",
        "cobrei", "cobramos", "reembolsei", "reembolsou", "vendi", "vendeu",
        "desembolsei", "desembolsou"}
# Fronteira de oração para sinais de adjacência.
_BOUND = re.compile(r'[.!?:;\n]')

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
    # endereço: tipo de logradouro + nome + número (+ complemento "sala 9", "apto 12"…)
    ("ENDERECO", re.compile(
        r'\b(?:Rua|R\.|Avenida|Av\.?|Travessa|Tv\.|Alameda|Al\.|Pra[cç]a|Rodovia|Rod\.|'
        r'Estrada|Largo|Beco|Quadra|Qd\.)\s+[^\n,;.]{1,60}?,?\s*(?:n[º°o.]?\s*)?\d{1,5}'
        r'(?:\s*[,-]\s*(?:sala|apto|apartamento|ap\.?|bloco|bl\.?|casa|lote|loja|andar|'
        r'conjunto|conj\.?|cj\.?)\s*\w{1,6})*', re.I)),
    ("CEP", re.compile(r'\b\d{5}-\d{3}\b')),
    ("CPF", re.compile(r'\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b')),
    ("CNPJ", re.compile(r'\b\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}\b')),
    ("PROCESSO", re.compile(r'\b\d{7}-\d{2}\.\d{4}\.\d\.\d{2}\.\d{4}\b')),
    ("CARTAO", re.compile(r'\b(?:\d[ -]?){16}\b')),
    ("IMEI", re.compile(r'(?<!\d)\d{15}(?!\d)')),
    ("RECIBO", re.compile(r'\bZ-\d{4}-\d{3,6}\b')),
    ("EMAIL", re.compile(r'\b[\w.+-]+@[\w-]+\.[\w.-]+\b')),
    ("TEL", re.compile(r'(?<!\d)(?:\+?55\s?)?\(?\d{2}\)?\s?9?\d{4}[-\s]?\d{4}(?!\d)')),
    ("ID", re.compile(r'\b[A-Za-z0-9_-]{25,}\b')),
]

# --------------------------------------------------------------------------- #
# Camada 2b — VALOR com contexto.                                              #
# Decisão de produto: um valor em R$ dentro de uma POLÍTICA operacional        #
# (acima de / até / limite / alçada …) é uma CONSTANTE de regra, não dado      #
# pessoal — é PRESERVADO, senão a memória fica inútil ("precisa de aprovação   #
# acima de [VALOR]" não decide nada). Valor avulso (pagamento) continua         #
# redigido. Isso resolve a tensão "limite necessário × pagamento particular".  #
# --------------------------------------------------------------------------- #
_VALOR = re.compile(r'R\$\s?\d+(?:[.,]\d+)*')
_THRESH = {"acima", "abaixo", "ate", "limite", "limites", "minimo", "maximo",
           "partir", "maior", "menor", "teto", "superior", "inferior", "excede",
           "exceder", "ultrapassa", "ultrapassar", "faixa", "alcada"}

# --------------------------------------------------------------------------- #
# Camada 3 — NOME próprio por sinais (homógrafo-ciente).                        #
# --------------------------------------------------------------------------- #
_TOKEN = re.compile(r"[A-Za-zÀ-ÿ]+(?:['’\-][A-Za-zÀ-ÿ]+)*")


def deacc(s):
    return "".join(c for c in unicodedata.normalize("NFD", s or "")
                   if unicodedata.category(c) != "Mn").lower()


def _cap(w):
    return bool(re.match(r"[A-ZÀ-Ý]", w))


def _titlecase(w):
    """Primeira maiúscula E ao menos uma minúscula: nome próprio típico
    (Camila, João). Exclui sigla ALL-CAPS (CPF, PIX, IP) e token de 1 letra."""
    return bool(re.match(r"[A-ZÀ-Ý][a-zà-ÿ]", w))


def _is_placeholder(text, m):
    """Token que é o miolo de um marcador já inserido ([PESSOA#1], [VALOR#2]…)."""
    return m.start() > 0 and text[m.start() - 1] == '[' and m.end() < len(text) and text[m.end()] == '#'


def _apposition(text, end):
    """Token seguido de ', [artigo] <papel>' → 'Vitória, a atendente' = pessoa.

    MAS se, na mesma oração, o papel é seguido de um nome — ou de um marcador já
    redigido como [PESSOA#2] — a aposição descreve ESSE nome, não o token. Isso
    mantém a cidade em 'Em Vitória, a gerente (de palco) Cássia' e torna a
    re-sanitização do texto aprovado idempotente."""
    seg = text[end:end + 80]
    ma = re.match(r"\s*,\s*(?:a|o|as|os|um|uma)\s+([A-Za-zÀ-ÿ]+)", seg)
    if not ma or deacc(ma.group(1)) not in _ROLES:
        return False
    resto = re.split(r'[,.;!?\n]', seg[ma.end():])[0]
    return not re.search(r'\[|\b[A-ZÀ-Ý][a-zà-ÿ]', resto)


def _redact_valor(text, mp, counts):
    """Camada 2b: redige valor avulso; PRESERVA valor em política operacional.

    A dica de limite só vale no trecho ENTRE o valor anterior (ou o início da
    frase) e este valor, e perde para um verbo de pagamento no passado:
    'Limite: R$ 920, mas paguei R$ 47' preserva o 920 e redige o 47.
    Devolve (texto, nº redigidos)."""
    out, last, n = [], 0, 0
    for m in _VALOR.finditer(text):
        ini = max(last, m.start() - 60)
        seg = re.split(r'[.!?;\n]', text[ini:m.start()])[-1]
        palavras = set(re.findall(r"[a-zà-ÿ]+", deacc(seg)))
        out.append(text[last:m.start()])
        if (palavras & _THRESH) and not (palavras & _PAY):
            out.append(m.group(0))                       # constante de regra: preserva
        else:
            key = m.group(0)
            if key not in mp:
                counts["VALOR"] = counts.get("VALOR", 0) + 1
                mp[key] = f"[VALOR#{counts['VALOR']}]"
            out.append(mp[key])
            n += 1
        last = m.end()
    out.append(text[last:])
    return "".join(out), n


def _clause_back(text, toks, i, k):
    """Até k tokens antes de i na MESMA oração (sem cruzar . ! ? : ; \\n), do mais
    próximo ao mais distante, como (índice, palavra-sem-acento)."""
    out, j = [], i - 1
    while j >= 0 and len(out) < k:
        if _BOUND.search(text[toks[j].end():toks[j + 1].start()]):
            break
        out.append((j, deacc(toks[j].group(0))))
        j -= 1
    return out


def _extend(text, toks, i):
    """Estende o nome a partir de i: partes Titlecase seguidas (com partículas
    'da/de/do…') formam um NOME COMPLETO — o sobrenome não pode ficar exposto."""
    end_i, j = i, i + 1
    while j < len(toks):
        if not re.fullmatch(r'[ \t]+', text[toks[j - 1].end():toks[j].start()]):
            break
        wj = toks[j].group(0)
        if _titlecase(wj) and deacc(wj) not in _NOT_NAME:
            end_i, j = j, j + 1
            continue
        if (deacc(wj) in _PARTICLES and j + 1 < len(toks)
                and re.fullmatch(r'[ \t]+', text[toks[j].end():toks[j + 1].start()])
                and _titlecase(toks[j + 1].group(0))):
            end_i, j = j + 1, j + 2
            continue
        break
    return end_i


def _role_near(text, toks, back):
    """Papel até 3 tokens antes ('gerente Ana', 'gerente de palco Ana'). Entre o papel
    e o nome só podem vir palavras minúsculas que não sejam lugar nem fala —
    'o gerente foi para Brasília' não faz de Brasília uma pessoa."""
    for j, pw in back[:3]:
        if pw in _ROLES:
            return True
        if pw in _PARTICLES:
            continue                                     # "gerente DE palco" — partícula, não lugar
        if _cap(toks[j].group(0)) or pw in _PLACE_PREP or pw in _SPEECH:
            return False
    return False


def _redact_names(text, mp, counts):
    """Redige nome de pessoa por SINAIS. Devolve (texto, nº, holds).

    Sinais FORTES de pessoa: papel antes (atendente X, gerente de palco X), verbo
    de fala/ação depois (X pediu), companhia (com X), aposição (X, a atendente) e
    construção de nome (se chama X, o nome completo da cliente é X, Nome: X). Com
    sinal forte, o nome é redigido MESMO FORA das listas do elenco, e por INTEIRO
    (nome + sobrenome). Siglas ALL-CAPS e tokens sem sinal são preservados — o
    portão + a revisão humana são o backstop; errar aqui é pro lado de reter.
    holds = homógrafo conhecido em posição só-artigo (ambíguo) → não vaza certeza,
    mas sinaliza para o portão RETER o item."""
    toks = list(_TOKEN.finditer(text))
    decided, holds, consumed = [], [], set()
    for i, m in enumerate(toks):
        if i in consumed or _is_placeholder(text, m):
            continue
        w = m.group(0)
        wl = deacc(re.sub(r"['’]s$", "", w))        # tira possessivo (Ana's) antes de casar
        if wl in _NOT_NAME:
            continue                                     # papel/preposição/marcador nunca é nome
        is_homo = wl in _HOMO
        if not _cap(w) and not (wl in _DENY and not is_homo):
            continue                                     # minúscula só conta se for conhecido
        end_i = _extend(text, toks, i)                   # nome completo (com sobrenome)
        last = toks[end_i]
        back = _clause_back(text, toks, i, 6)
        prev = back[0][1] if back else ""
        prev2 = back[1][1] if len(back) > 1 else ""
        nxt_ok = end_i + 1 < len(toks) and not _BOUND.search(text[last.end():toks[end_i + 1].start()])
        nxt = deacc(toks[end_i + 1].group(0)) if nxt_ok else ""
        role_before = _role_near(text, toks, back)
        speech_after = nxt in _SPEECH
        person_prep = prev in _PERSON_PREP
        appos = _apposition(text, last.end())
        prev_raw = toks[i - 1].group(0) if back else ""
        naming = (prev in _NAMING_DIRECT
                  or prev == "sou" or (prev in _ARTICLE and prev2 == "sou")
                  or (prev_raw in ("é", "É") and any(pw in _NAMING_NOUN for _, pw in back))
                  or (i > 0 and deacc(toks[i - 1].group(0)) in _NAMING_NOUN
                      and re.fullmatch(r'\s*:\s*', text[toks[i - 1].end():m.start()]) is not None))
        gap_prev = text[toks[i - 1].end():m.start()] if back else ""
        vocativo = prev in _VOCATIVO or (prev in _VOCATIVO_VIRGULA and "," in gap_prev)
        strong = role_before or speech_after or person_prep or appos or naming or vocativo
        place = prev in _PLACE_PREP                      # sinal de lugar (cidade)
        weak = prev in _ARTICLE                          # só artigo -> pessoa possível, ambíguo
        alone = end_i == i

        decide = False
        if wl in _DENY and not is_homo:
            decide = True                                # conhecido: redige em qualquer caixa
        elif wl in _SAFE and not is_homo:
            decide = True                                # nome seguro (início de frase NÃO anula)
        elif is_homo and alone:
            if strong:
                decide = True                            # pessoa vence lugar (inclui aposição)
            elif place:
                pass                                     # "em Vitória" -> cidade: preserva
            elif weak:
                holds.append(w)                          # "a Vitória" -> ambíguo: RETÉM
        elif _titlecase(w) and strong:
            decide = True                                # nome FORA da lista, com sinal forte
        if decide:
            decided.append((m.start(), last.end(), text[m.start():last.end()]))
            consumed.update(range(i + 1, end_i + 1))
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
    nesse caso o item NÃO deve virar conhecimento sem revisão humana.

    `mp` pode ser compartilhado entre as mensagens de UMA conversa: a mesma pessoa
    mantém o mesmo marcador em todos os turnos e pessoas diferentes recebem
    marcadores diferentes. A numeração continua a partir dos marcadores já
    existentes (no mapa e no próprio texto). O mapa nunca é gravado."""
    mp = mp if mp is not None else {}
    out = str(text)
    counts = {}
    for v in list(mp.values()) + re.findall(r'\[[A-Z]+#\d+\]', out):
        mm = re.match(r'\[([A-Z]+)#(\d+)\]', v)
        if mm:
            counts[mm.group(1)] = max(counts.get(mm.group(1), 0), int(mm.group(2)))
    infra_n = pii_n = 0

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

    # 2b. VALOR com contexto (preserva constante de política; redige pagamento)
    out, valor_n = _redact_valor(out, mp, counts)
    pii_n += valor_n

    # 3. nome
    counts.setdefault("PESSOA", 0)
    out, nomes_n, holds = _redact_names(out, mp, counts)

    # controle: remove caracteres de controle residuais
    out = ''.join(c for c in out if c in '\n\t' or ord(c) >= 32)

    # 4. portão
    gate_ok, residuos = gate(out)
    held = (not gate_ok) or bool(holds)
    info = {"infra": infra_n, "pii": pii_n, "nomes": nomes_n, "holds": holds,
            "gate_ok": gate_ok, "residuos": residuos, "held": held, "mapa": dict(mp)}
    return out, info
