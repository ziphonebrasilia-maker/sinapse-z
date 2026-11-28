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
_ROLES = {"sr", "sra", "srta", "dr", "dra", "prof", "profa", "cliente", "clienta",
          "atendente", "vendedor", "vendedora", "funcionaria", "funcionario", "gerente",
          "socio", "socia", "dona", "dono", "colega", "chefe", "amiga", "amigo", "parceiro",
          "parceira",
          # profissões e papéis comuns em pequenos negócios (masc./fem.)
          "supervisor", "supervisora", "coordenador", "coordenadora", "diretor", "diretora",
          "assistente", "auxiliar", "estagiario", "estagiaria", "recepcionista", "entregador",
          "entregadora", "motorista", "motoboy", "tecnico", "tecnica", "mecanico", "mecanica",
          "operador", "operadora", "analista", "consultor", "consultora", "representante",
          "encarregado", "encarregada", "responsavel", "tutor", "tutora", "veterinario",
          "veterinaria", "tosador", "tosadora", "medico", "medica", "doutor", "doutora",
          "enfermeiro", "enfermeira", "dentista", "professor", "professora", "advogado",
          "advogada", "contador", "contadora", "corretor", "corretora", "engenheiro",
          "engenheira", "arquiteto", "arquiteta", "instrutor", "instrutora", "cozinheiro",
          "cozinheira", "garcom", "garconete", "porteiro", "porteira", "zelador", "zeladora",
          "diarista", "cuidador", "cuidadora", "gestor", "gestora", "lider", "comprador",
          "compradora", "paciente", "aluno", "aluna", "hospede", "inquilino", "inquilina",
          "proprietario", "proprietaria", "morador", "moradora", "costureira", "costureiro",
          "lavadeira", "passadeira", "vizinho", "vizinha", "marido", "esposa", "filho", "filha",
          "mae", "pai", "irmao", "irma", "tio", "tia", "primo", "prima", "avo"}
# Tratamento antes do nome, com ou sem ponto ("Sr. Pedro", "Dra Fernanda", "Seu Zé").
_HONORIFICO = {"sr", "sra", "srta", "dr", "dra", "prof", "profa", "dona", "seu", "d"}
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
    # (sem verbos que aceitam sujeito inanimado: "Entrega atrasou", "Energia faltou")
    "aplicou", "aplica", "aplicaram", "examinou", "vacinou", "consertou", "costurou",
    "instalou", "agradeceu", "elogiou", "ajudou", "contratou", "quer", "querem",
    "queria", "devia", "deviam", "visitou",
    # pronomes clíticos
    "me", "te", "nos", "lhe"}
# Advérbios que podem ficar entre o nome e o verbo ("A Joana não aprovou").
_ADV = {"nao", "tambem", "ja", "ainda", "so", "nunca", "sempre", "logo", "hoje", "ontem",
        "agora", "depois", "mesmo", "entao", "quase"}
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
    "obrigada", "oi", "ola", "bom", "boa", "sim", "nao", "ja", "combinado",
    # pronomes e palavras que abrem frase ("Ele pediu", "Quem atendeu") — não são nome
    "ele", "ela", "eles", "elas", "voce", "voces", "eu", "nos", "a gente", "alguem",
    "ninguem", "todos", "todas", "cada", "esse", "essa", "este", "esta", "isso", "isto",
    "aquele", "aquela", "nosso", "nossa", "meu", "minha", "sua", "seus", "suas", "tudo",
    "nada", "sempre", "nunca", "tambem", "so", "ai", "la", "aqui", "muito", "pouco",
    "mais", "menos", "quem", "qual", "quais", "quanto", "quantos", "quanta", "quantas",
    "que", "porque", "cade", "primeiro", "segundo", "terceiro", "ultimo", "proximo",
    # setores e coletivos ("Financeiro aprova", "Estoque confere") — não são pessoa
    "financeiro", "diretoria", "estoque", "sistema", "comercial", "compras", "vendas",
    "gerencia", "suporte", "atendimento", "logistica", "expedicao", "rh", "juridico",
    "marketing", "loja", "equipe", "setor", "time", "recepcao", "almoxarifado",
    "contabilidade", "fiscal", "cobranca", "producao", "qualidade", "ti", "administracao",
    "secretaria", "portaria", "empresa", "filial", "matriz", "fornecedor", "transportadora",
    "banco", "app", "aplicativo", "site", "plataforma", "governo", "prefeitura"})
# Verbo de pagamento no PASSADO (ou dívida) = episódio financeiro (não política): o
# valor junto dele é redigido mesmo que haja palavra de limite por perto.
_PAY = {"paguei", "pagou", "pagaram", "gastei", "gastou", "gastamos", "gastaram",
        "custou", "custaram", "recebi", "recebeu", "recebemos", "comprei", "comprou",
        "compramos", "transferi", "transferiu", "depositei", "depositou", "cobrou",
        "cobrei", "cobramos", "reembolsei", "reembolsou", "vendi", "vendeu",
        "desembolsei", "desembolsou", "devia", "deviam", "devendo", "divida", "emprestei",
        "emprestou", "pagamos", "transferimos", "depositamos"}
# Fronteira de oração para sinais de adjacência.
_BOUND = re.compile(r'[.!?:;\n]')

# --------------------------------------------------------------------------- #
# Camada 1 — INFRA.                                                            #
# --------------------------------------------------------------------------- #
_INFRA = [
    ("URL", re.compile(r'(?i)\bhttps?://[^\s"\'<>`]+')),
    # sem esquema: "www.site.com/x" ou "dominio.com.br/caminho"
    ("URL", re.compile(r'(?i)\b(?:www\.[^\s"\'<>`]+|[\w-]+(?:\.[\w-]+)*\.(?:com|net|org|io|app|dev|br)(?:\.br)?/[^\s"\'<>`]*)')),
    ("CAMINHO", re.compile(r'(?i)(?:[a-z]:[\\/]|~/|/(?:Users|home|private|tmp|var|opt|etc|mnt|srv)/)[^\s"\'<>`]+')),
    ("IP", re.compile(r'(?<!vers[aã]o )(?<!\bv)\b(?:\d{1,3}\.){3}\d{1,3}\b')),
    ("MAC", re.compile(r'\b(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}\b')),
]
# segredo rotulado: "senha: X", "token=X" e também "a senha é Tecno2026", "o token do
# banco é abc123" (o valor precisa ter dígito — "a senha é obrigatória" não é segredo)
_SECRET = re.compile(r'(?i)\b(senha|password|secret|api[_-]?key|token|pin)\s*[:=]\s*[^\s,;]+')
_SECRET_FALADO = re.compile(r'(?i)\b(senha|password|token|pin|chave)(?:\s+d[aeo]s?\s+[\wÀ-ÿ]+)?\s+(?:é|eh|era|e)\s+(?=[^\s,;.]*\d)([^\s,;.]+)')

# --------------------------------------------------------------------------- #
# Camada 2 — PII estruturada.                                                  #
# --------------------------------------------------------------------------- #
_PII = [
    # endereço: tipo de logradouro + NOME (começa com maiúscula ou número, depois de
    # partícula opcional) + número (+ complemento). "mesma rua até 3 km" e "praça de
    # alimentação" não são endereço.
    ("ENDERECO", re.compile(
        r'\b(?:[Rr]ua|R\.|[Aa]venida|[Aa]v\.?|[Tt]ravessa|Tv\.|[Aa]lameda|Al\.|[Pp]ra[cç]a|'
        r'[Rr]odovia|Rod\.|[Ee]strada|[Ll]argo|[Bb]eco|[Qq]uadra|Qd\.)\s+'
        r'(?:(?:d[aeo]s?|dos|das)\s+)?[A-ZÀ-Ý0-9][^\n,;.]{0,60}?,?\s*(?:n[º°o.]?\s*)?\d{1,5}'
        r'(?:\s*[,-]?\s*(?:sala|apto|apartamento|ap\.?|bloco|bl\.?|casa|lote|loja|andar|'
        r'conjunto|conj\.?|cj\.?)\s*\w{1,6})*')),
    # endereço de Brasília: SQN 312 Bloco C apto 204, QI 5 Conjunto 3 Casa 10…
    ("ENDERECO", re.compile(
        r'\b(?:SQN|SQS|SQNW|SQSW|SHIN|SHIS|SHCES|SHLN|SHLS|CLN|CLS|CRN|CRS|QI|QL|QNL|QND|QNM|'
        r'QNN|QS|QR|QE|QSB|QSC|QSD|CSB|CNB|EQS|EQN|SGAN|SGAS|SCLN|SCLS|SMPW|SMDB|SMLN)\s*'
        r'\d{1,4}(?:\s*(?:[Bb]loco|[Bb]l\.?|[Cc]onjunto|[Cc]onj\.?|[Cc]asa|[Ll]ote|[Aa]pto|'
        r'[Aa]p\.?|[Aa]partamento)\s*\w{1,5})*')),
    ("CEP", re.compile(r'(?i)\b\d{5}-\d{3}\b|\bCEP\s*:?\s*\d{8}\b')),
    ("CPF", re.compile(r'\b\d{3}[.\s]?\d{3}[.\s]?\d{3}[-/\s]?\d{2}\b')),
    ("RG", re.compile(r'(?i)\bRG\b\s*:?\s*[\d.\-]{6,14}[\dxX]?|\b\d{1,2}\.\d{3}\.\d{3}-[\dxX]\b')),
    ("CNPJ", re.compile(r'\b\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}\b')),
    ("PROCESSO", re.compile(r'\b\d{7}-\d{2}\.\d{4}\.\d\.\d{2}\.\d{4}\b')),
    ("CARTAO", re.compile(r'\b(?:\d[ -]?){16}\b')),
    ("IMEI", re.compile(r'(?<!\d)\d{15}(?!\d)')),
    ("RECIBO", re.compile(r'\bZ-\d{4}-\d{3,6}\b')),
    ("EMAIL", re.compile(r'\b[\w.+-]+@[\w-]+\.[\w.-]+\b')),
    # telefone: com DDD (61) 9 9888-7777 / 61 99888-7777, ou celular sem DDD 99888-7777
    ("TEL", re.compile(r'(?<!\d)(?:(?:\+?55\s?)?\(?\d{2}\)?\s?(?:9\s?)?\d{4}[-\s]?\d{4}'
                       r'|9\s?\d{4}-\d{4})(?!\d)')),
    # fixo sem DDD (8 dígitos) só com palavra de telefone por perto — "2025-2026" não é
    # telefone. O grupo 1 é o número: só ele vira marcador, a palavra fica.
    ("TEL", re.compile(r'(?i)\b(?:tel|telefone|fone|cel|celular|zap|whats|whatsapp|liga|ligue|'
                       r'ligar|contato|ramal)\b[^\d\n]{0,15}?(?<!\d)(\d{4}-\d{4})'
                       r'(?:\s*(?:ou|e|,|/)\s*(?:\[TEL#\d+\]|(\d{4}-\d{4}))){0,1}'
                       r'(?:\s*(?:ou|e|,|/)\s*(?:\[TEL#\d+\]|(\d{4}-\d{4}))){0,1}(?!\d)')),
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
_VALOR = re.compile(r'R\$\s?\d+(?:[.,]\d+)*|\b\d+(?:[.,]\d+)*\s?reais\b|\[VALOR#\d+\]', re.I)
_THRESH = {"acima", "abaixo", "ate", "limite", "limites", "minimo", "maximo",
           "partir", "maior", "menor", "teto", "superior", "inferior", "excede",
           "exceder", "ultrapassa", "ultrapassar", "faixa", "alcada",
           # preço de tabela também é constante de regra ("a bainha custa R$ 25")
           "custa", "custam", "preco", "precos", "tarifa", "taxa", "mensalidade", "diaria"}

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
    Um marcador [VALOR#n] já existente conta como valor anterior (fronteira): assim
    sanitizar de novo um texto já sanitizado dá o MESMO resultado (idempotência).
    Devolve (texto, nº redigidos)."""
    out, last, n = [], 0, 0
    for m in _VALOR.finditer(text):
        if m.group(0).startswith("["):
            out.append(text[last:m.end()])               # marcador antigo: fica como está
            last = m.end()
            continue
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


_MAX_PARTES = 6     # nome completo raramente passa disso; limita o custo (sem O(n²))


def _extend(text, toks, i):
    """Estende o nome a partir de i: partes Titlecase seguidas (com partículas
    'da/de/do…') formam um NOME COMPLETO — o sobrenome não pode ficar exposto."""
    end_i, j = i, i + 1
    while j < len(toks) and j - i < _MAX_PARTES:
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


def _pessoas_conhecidas(mp):
    """Nomes que esta conversa JÁ reconheceu como pessoa (chaves do mapa)."""
    return {k: v for k, v in mp.items() if v.startswith("[PESSOA#") and not k.startswith("[")}


def _redact_names(text, mp, counts):
    """Redige nome de pessoa por SINAIS. Devolve (texto, nº, holds).

    Sinais FORTES de pessoa: papel antes (atendente X, gerente de palco X, Cliente: X),
    tratamento (Sr. X, Dra. X), verbo de fala/ação depois (X pediu, X não aprovou),
    companhia (com X, com a X), aposição (X, a atendente), construção de nome (se chama
    X, Nome completo: X), vocativo (Obrigado, X) e coordenação com outro nome já
    decidido (X e Y pediram). Um nome que a conversa JÁ reconheceu como pessoa é
    redigido em TODA ocorrência, mesmo sem sinal ("Joana Prado quer a troca"; só
    "Joana" depois de "Joana Prado"). Com sinal forte, o nome é redigido mesmo fora das
    listas do elenco, e por INTEIRO (nome + sobrenome). Siglas ALL-CAPS e tokens sem
    sinal são preservados — a prévia + o portão são o backstop.
    holds = homógrafo conhecido em posição só-artigo (ambíguo) → sinaliza para o
    portão RETER o item."""
    toks = list(_TOKEN.finditer(text))
    conhecidas = _pessoas_conhecidas(mp)
    cadeias, holds, consumed = [], [], set()      # cadeia = [i, end_i, decidido, homo, lugar]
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
        nxt2 = ""
        if nxt in _ADV and end_i + 2 < len(toks) and not _BOUND.search(
                text[toks[end_i + 1].end():toks[end_i + 2].start()]):
            nxt2 = deacc(toks[end_i + 2].group(0))
        tok_ant = deacc(toks[i - 1].group(0)) if i > 0 else ""
        gap_ant = text[toks[i - 1].end():m.start()] if i > 0 else ""
        role_before = _role_near(text, toks, back)
        honorifico = tok_ant in _HONORIFICO and re.fullmatch(r'\.?\s+', gap_ant) is not None
        rotulo = (tok_ant in _ROLES or tok_ant in _NAMING_NOUN) and re.fullmatch(r'\s*:\s*', gap_ant) is not None
        rotulo_completo = (tok_ant == "completo" and i > 1 and deacc(toks[i - 2].group(0)) in _NAMING_NOUN
                           and re.fullmatch(r'\s*:\s*', gap_ant) is not None)
        speech_after = nxt in _SPEECH or nxt2 in _SPEECH
        person_prep = prev in _PERSON_PREP or (prev in _ARTICLE and prev2 in _PERSON_PREP)
        appos = _apposition(text, last.end())
        prev_raw = toks[i - 1].group(0) if back else ""
        naming = (prev in _NAMING_DIRECT
                  or prev == "sou" or (prev in _ARTICLE and prev2 == "sou")
                  or (prev_raw in ("é", "É") and any(pw in _NAMING_NOUN for _, pw in back))
                  or rotulo or rotulo_completo)
        gap_prev = text[toks[i - 1].end():m.start()] if back else ""
        vocativo = prev in _VOCATIVO or (prev in _VOCATIVO_VIRGULA and "," in gap_prev)
        strong = (role_before or honorifico or speech_after or person_prep or appos
                  or naming or vocativo)
        place = prev in _PLACE_PREP                      # sinal de lugar (cidade)
        weak = prev in _ARTICLE                          # só artigo -> pessoa possível, ambíguo
        alone = end_i == i
        trecho = text[m.start():last.end()]
        ja_conhecida = (trecho in conhecidas or (alone and w in conhecidas)) and not (is_homo and place)

        decide = False
        if ja_conhecida:
            decide = True                                # a conversa já sabe que é pessoa
        elif wl in _DENY and not is_homo:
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
        cadeias.append([i, end_i, decide, is_homo, place])
        if decide:
            consumed.update(range(i + 1, end_i + 1))
    # coordenação: "Joana e Carla pediram" — o nome ligado por "e" a um nome decidido
    # também é pessoa (exceto homógrafo em posição de lugar: "em Natal e Carla pediu").
    mudou = True
    while mudou:
        mudou = False
        for a, b in zip(cadeias, cadeias[1:]):
            if a[2] == b[2]:
                continue
            liga = text[toks[a[1]].end():toks[b[0]].start()]
            if not re.fullmatch(r'\s+e\s+', liga):
                continue
            alvo = b if a[2] else a
            if alvo[3] and alvo[4]:
                continue
            if _titlecase(toks[alvo[0]].group(0)):
                alvo[2] = True
                mudou = True
    decididas, fim = [], -1
    for c in sorted((c for c in cadeias if c[2]), key=lambda c: c[0]):
        s, e = toks[c[0]].start(), toks[c[1]].end()
        if s >= fim:                                     # nunca dois trechos sobrepostos
            decididas.append((s, e))
            fim = e
    # numera na ORDEM em que aparecem; nome já visto reaproveita o marcador
    for s, e in decididas:
        orig = text[s:e]
        if orig not in mp:
            primeiro = orig.split()[0]
            if " " not in orig and primeiro in conhecidas:
                mp[orig] = conhecidas[primeiro]
            else:
                counts["PESSOA"] += 1
                mp[orig] = f"[PESSOA#{counts['PESSOA']}]"
                if " " in orig and primeiro not in mp and deacc(primeiro) not in _HOMO:
                    mp[primeiro] = mp[orig]              # "Joana" depois de "Joana Prado"
                conhecidas = _pessoas_conhecidas(mp)
    partes, pos = [], 0
    for s, e in decididas:
        partes.append(text[pos:s])
        partes.append(mp[text[s:e]])
        pos = e
    partes.append(text[pos:])
    return "".join(partes), len(decididas), holds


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
    out = _SECRET_FALADO.sub(lambda m: m.group(0)[:m.start(2) - m.start(0)] + "[SEGREDO]", out)

    # 2. PII
    for label, rx in _PII:
        def _marca(key, label):
            if key not in mp:
                counts[label] = counts.get(label, 0) + 1
                mp[key] = f"[{label}#{counts[label]}]"
            return mp[key]

        def _sub(m, label=label):
            nonlocal pii_n
            grupos = [g for g in range(1, (m.re.groups or 0) + 1) if m.group(g)]
            if not grupos:                               # o trecho inteiro é o dado
                pii_n += 1
                return _marca(m.group(0), label)
            partes, pos = [], m.start()                  # só os grupos viram marcador
            for g in grupos:
                partes.append(m.string[pos:m.start(g)])
                partes.append(_marca(m.group(g), label))
                pos = m.end(g)
                pii_n += 1
            partes.append(m.string[pos:m.end()])
            return "".join(partes)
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
