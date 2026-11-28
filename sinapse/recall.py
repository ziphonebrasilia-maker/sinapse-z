# -*- coding: utf-8 -*-
"""Sinapse Z — recall ativo (memória por mensagem), com separador TEMA × CONVERSA.

O problema: a cada mensagem o sistema pergunta "há conhecimento no cofre sobre
isto?". Se ele responder a qualquer frase, vira ruído. A chave é separar
palavra DE TEMA (substantivo de domínio: repasse, lead, homógrafo, aceite...)
de palavra DE CONVERSA (verbo/pronome/genérico: fazer, próximo, passo, hoje...).

Dois mecanismos combinados:
  1. STOPWORD LIST PT — função + verbos comuns + palavras de conversa + genéricos
     de conteúdo. Substantivos de domínio NÃO entram, então sobrevivem.
  2. BACKSTOP POR FREQUÊNCIA (df) — termo presente em > df_frac_max das notas é
     comum demais para discriminar e é descartado.
Exige >= min_termos termos de CONTEÚDO sobreviventes casando a nota; senão SILÊNCIO.

Descoberta real do projeto: df sozinho NÃO separa (dois termos podem ter a mesma
frequência) — a stopword list é o discriminador; o df é só rede de segurança.

Saída: só METADADOS (classe/título/data/termos). O conteúdo da nota nunca é
injetado — quem decide abrir a nota é o leitor. Recall é read-only, custo zero.
"""
import re
import unicodedata

DEFAULT_CFG = {"min_termos": 2, "teto": 4, "min_len_prompt": 12,
               "max_termos": 8, "df_frac_max": 0.85, "df_min_n": 12, "stop_extra": []}
# O backstop por frequência (df) é a rede que só morde EM ESCALA: só liga quando há
# pelo menos `df_min_n` notas. Numa base pequena (poucas notas) ele ficaria quente
# demais — um termo legítimo presente em todas as notas seria descartado, e um cofre
# recém-começado (1 nota) não recuperaria a própria nota. Abaixo do limiar, o
# discriminador é a STOPWORD LIST + o piso de 2 termos (como projetado).

# Stopword PT: função + pronomes + formas verbais comuns + conversa + genéricos
# de conteúdo (trabalho/passo/próximo/hoje...). Substantivos de domínio ficam de
# fora de propósito — é isso que separa tema de conversa.
_STOP_SRC = (
    "de da do das dos a o as os e em no na nos nas um uma uns umas que para por com se ao aos "
    "the of and to is são é ser sendo sido sou somos foi fomos foram era eram seja sejam "
    "esta estar estou está estamos estão estava estavam estive esteve estiveram "
    "ter tem tenho temos têm tinha tinham teve tiveram tendo tido haver há havia houve "
    "fazer faz faço fazemos fazem fiz fez fizemos feito fazendo ir vou vai vamos vão indo "
    "vir vem venho veio dar dá dou damos dão deu dando dado ver vejo vê vemos viu vendo "
    "dizer diz digo dizem disse falar fala falo falam falou querer quero quer querem queria "
    "poder pode posso podem podia pôde dever deve devo devem ficar fica fico ficam ficou "
    "passar passa passo passam passou pegar pega colocar coloca deixar deixa deixe "
    "achar acho acha saber sei sabe precisar preciso precisa usar usa uso começar começa "
    "comecar comeca comecou continuar continua mandar manda mande pensar pensa penso "
    "meu minha meus minhas seu sua seus suas teu tua nosso nossa dele dela deles delas "
    "eu tu ele ela nos nós vos você vocês eles elas me te lhe se lhes mim ti si "
    "isso isto aquilo esse essa este esta aquele aquela esses essas estes estas "
    "aqui ali la lá ca cá onde quando como qual quais quanto quantos porque pois "
    "não nao sim talvez mais menos muito pouco bem mal já ja ainda só so também tambem "
    "mas ou nem porém então entao assim portanto logo depois antes agora hoje ontem "
    "amanha amanhã cedo tarde noite dia manha manhã semana mês mes ano enfim afinal "
    "oi olá ola bom boa obrigado obrigada valeu beleza show legal ótimo otimo certo pronto "
    "favor rápido rapido tipo coisa coisas gente cara mano pessoal galera okay ok "
    "proximo próximo proxima próxima passo passos ponto pontos parte partes forma formas "
    "modo maneira questão questao assunto ideia ideias conversa pergunta resposta "
    "novo nova geral trabalho trabalhar outro outra outros outras "
    "nessa nesse dessa desse disso num numa cada todo toda todos todas algum alguma "
    "entre sem sobre até ate contra desde após apos sob entendi entende quero fazer "
    "tudo nada algo alguem alguém ninguem ninguém todo mundo isso tudo certo errado "
    "resolver resolve resolvi resolvo resolvendo lembrar lembra lembro lembre lembrei "
    "garantir garante garanto mudar muda mudei mude mudar trocar troca envolver envolve "
    "conseguir consegue precisamos resolvermos tentar tenta tento ajudar ajuda "
    "mesmo mesma mesmos mesmas quanta quantas quem cade "
    "pela pelo pelas pelos dum duma duns dumas numa nuns numas neste nesta nestes nestas nisto "
    "deste desta destes destas daquele daquela daquilo naquele naquela naquilo aquilo "
    # intensidade e quantidade vaga ("cantou demais", "os demais", "bastante gente")
    "demais bastante tanto tanta tantos tantas tão tao muita muitos muitas pouca poucos poucas "
    "super meio incrível incrivel"
)


def deacc(s):
    return "".join(c for c in unicodedata.normalize("NFD", s or "")
                   if unicodedata.category(c) != "Mn").lower()


_STOP = {deacc(w) for w in _STOP_SRC.split()}

# Tabela de SINÔNIMOS do domínio (pequena, explícita, auditável — NÃO é um modelo).
# Resolve a dependência de formulação: "cliente/identificar/duplicado" na pergunta
# casam "lead/identidade/duplica" na nota. Aplicada dos dois lados, após o stem.
_ALIAS = {
    "cliente": "lead", "clientes": "lead", "comprador": "lead", "consumidor": "lead",
    "identificar": "identidade", "identificacao": "identidade", "identifica": "identidade",
    "duplicado": "duplicata", "duplicada": "duplicata", "duplicados": "duplicata",
    "duplica": "duplicata", "duplicidade": "duplicata",
    "aprovar": "aprovacao", "aprova": "aprovacao", "aprovacao": "aprovacao",
    "aprovou": "aprovacao", "aprovam": "aprovacao", "aprovado": "aprovacao",
    "aprovada": "aprovacao", "alcada": "aprovacao",
}

# SINÔNIMOS DO DIA A DIA para o vocabulário de OPERAÇÃO de um pequeno negócio: papéis, ações,
# dinheiro, tempo, lugar, documentos e comunicação (e alguns bichos e partes do corpo comuns).
# Princípios, definidos antes de ajustar: (1) só sinônimos que um atendente usaria como a mesma
# coisa; (2) nada de nomes de produtos de um ramo ("coxinha → salgado" fica de fora); (3) palavra
# ambígua fica de fora ("caixa" é embalagem e é dinheiro; "buscar" é pegar e é procurar; "pago" é
# pagamento e é tipo de anúncio — "pagar" ficou de fora por isso). Ajustada
# só com o conjunto de desenvolvimento de um autor independente; o conjunto reservado dele mede.
# O primeiro de cada grupo é o termo canônico; verbos (…ar/…er/…ir) ganham as formas comuns.
_SINONIMOS = [
    # papéis
    ("gerente", "chefe", "chefa", "encarregado", "encarregada", "supervisor", "supervisora"),
    ("socio", "socia", "dono", "dona", "proprietario", "proprietaria", "patrao", "patroa"),
    ("lead", "fregues", "freguesa", "clientela"),
    ("atendente", "balconista", "vendedor", "vendedora", "funcionario", "funcionaria"),
    ("entregador", "entregadora", "motoboy", "motoqueiro"),
    ("fornecedor", "fornecedora", "distribuidor", "distribuidora", "atacadista"),
    # ações
    ("aprovacao", "autorizar", "autorizacao", "liberar", "liberacao", "permitir", "permissao"),
    ("entrega", "entregar", "entregue", "levar", "enviar", "envio", "despachar", "despacho"),
    ("reembolso", "reembolsar", "estornar", "estorno", "ressarcir", "ressarcimento"),
    ("aviso", "avisar", "alerta", "alertar", "notificar", "notificacao"),
    ("publicar", "publicacao", "postar", "postagem", "divulgar", "divulgacao", "compartilhar"),
    ("compra", "comprar", "adquirir", "aquisicao"),
    ("cancelar", "cancelamento", "desistir", "desistencia"),
    ("atraso", "atrasar", "demora", "demorar"),
    ("dano", "danificar", "estragar", "quebrar", "avaria", "avariar"),
    ("lavar", "lavagem", "limpar", "limpeza", "higienizar", "higienizacao"),
    ("retirar", "retirada", "coletar", "coleta"),
    ("sobra", "sobrar", "restar", "excedente", "encalhar", "encalhado", "encalhada"),
    ("revender", "revenda"),
    ("agenda", "agendar", "agendamento", "reservar", "reserva", "marcar"),
    # dinheiro e documentos
    ("desconto", "abatimento"),
    ("preco", "valor"),
    ("sinal", "adiantamento", "adiantado", "adiantada", "antecipado", "antecipada"),
    ("dinheiro", "grana"),
    ("recibo", "comprovante", "cupom"),
    ("foto", "imagem", "fotografia", "retrato"),
    ("etiqueta", "rotulo", "adesivo"),
    ("embalagem", "pacote", "embrulho"),
    ("personalizado", "personalizada", "tematico", "tematica", "customizado", "customizada"),
    # tempo e lugar
    ("antecedencia", "prazo"),
    ("distancia", "longe", "distante", "raio"),
    ("umido", "umida", "molhado", "molhada"),
    # bichos e corpo
    ("cao", "cachorro", "cachorra", "canino", "canina"),
    ("gato", "gata", "felino", "felina"),
    ("unha", "garra"),
]


def _formas(p):
    """A palavra e as formas comuns: plural, gênero e, para verbos, as conjugações usuais."""
    fs = {p, p + "s"}
    if p.endswith(("ao",)):
        fs |= {p[:-2] + "oes", p[:-2] + "aes"}
    if p.endswith(("r", "z", "l")) and not p.endswith(("ar", "er", "ir")):
        fs.add(p + "es")
    if p[-1] in "oa" and not p.endswith("ao"):
        fs |= {p[:-1] + "a", p[:-1] + "o", p[:-1] + "as", p[:-1] + "os"}
    if p.endswith(("ar", "er", "ir")):
        r, v = p[:-2], p[-2]
        tem = {"a": ["a", "am", "o", "ou", "ei", "amos", "ado", "ada", "ados", "adas", "ando", "e", "em"],
               "e": ["e", "em", "o", "eu", "i", "emos", "ido", "ida", "idos", "idas", "endo", "a", "am"],
               "i": ["e", "em", "o", "iu", "i", "imos", "ido", "ida", "idos", "idas", "indo", "a", "am"]}[v]
        fs |= {r + t for t in tem}
    return fs


for _grupo in _SINONIMOS:
    _alvo = _grupo[0]
    for _p in _grupo:
        for _f in _formas(_p):
            _ALIAS.setdefault(_f, _alvo)


def _canon(w, s):
    """Mapeia a palavra (crua ou stemizada) para o termo canônico do domínio."""
    return _ALIAS.get(w) or _ALIAS.get(s) or s


_SUFIXOS = ("acoes", "icoes", "coes", "cao", "mentos", "mento", "agens", "agem",
            "adas", "ados", "idas", "idos", "ada", "ado", "ida", "ido",
            "ando", "endo", "indo", "ar", "er", "ir")


def _stem(w):
    """Stemming leve PT, aplicado dos dois lados: plural, nominalização (-ção, -mento,
    -agem), particípio (-ado/-ido), gerúndio e infinitivo, e a vogal final. Casa
    'distribuição'≈'distribui', 'lavar'≈'lava'≈'lavagem', 'secar'≈'seco'≈'secagem',
    'entregar'≈'entregue' — sem dicionário nem modelo."""
    if w.isdigit():
        return w
    if w.endswith("s") and len(w) > 4 and not w.endswith(("ss", "us", "is")):
        w = w[:-1]
    for suf in _SUFIXOS:
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            return w[:-len(suf)]
    if len(w) >= 4 and w[-1] in "aeo":
        return w[:-1]
    return w


_MARCADOR = re.compile(r'\[[A-Z]+(?:#\d+)?\]')     # [PESSOA#1], [VALOR#2], [SEGREDO]…


def termos(texto, cfg=None, limit=None):
    """Extrai termos de CONTEÚDO (>=4 letras, fora da stopword, com stem). Marcadores
    de privacidade ([PESSOA#1]…) não são assunto: saem antes."""
    cfg = cfg or DEFAULT_CFG
    stop = _STOP | {deacc(x) for x in cfg.get("stop_extra", [])}
    seen = []
    for w in re.findall(r"[a-zà-ÿ0-9]{4,}", deacc(_MARCADOR.sub(" ", texto or ""))):
        if w in stop:
            continue
        s = _canon(w, _stem(w))
        if s in seen:
            continue
        seen.append(s)
    seen.sort(key=lambda w: -len(w))
    return seen[:(limit or cfg.get("max_termos", 8))]


def index(notes, cfg=None):
    """Pré-computa termos de cada nota e a frequência (df) de cada termo."""
    cfg = cfg or DEFAULT_CFG
    df = {}
    enriched = []
    for n in notes:
        # nota aprovada a partir de uma conversa: o título é o NOME DA CONVERSA, não o
        # assunto da regra — indexá-lo faria regras vizinhas da mesma conversa casarem
        # por engano. Nesses casos só o corpo conta.
        titulo = "" if n.get("titulo_conversa") else n.get("titulo", "")
        tset = set(termos((titulo + " " + n.get("corpo", "")), cfg, limit=40))
        for t in tset:
            df[t] = df.get(t, 0) + 1
        enriched.append({**n, "termos": tset})
    return enriched, df, len(notes)


def separar(ps, cfg=None):
    """Separa as palavras da mensagem em CONVERSA (stopword → descartada) e
    TEMA (substantivo de domínio → mantido, com stem). Esta é a decisão central
    do recall, exposta para a demonstração."""
    cfg = cfg or DEFAULT_CFG
    stop = _STOP | {deacc(x) for x in cfg.get("stop_extra", [])}
    conversa, tema = [], []
    for w in re.findall(r"[a-zà-ÿ0-9]{4,}", deacc(_MARCADOR.sub(" ", ps or ""))):
        if w in stop:
            if w not in conversa:
                conversa.append(w)
        else:
            s = _canon(w, _stem(w))
            if s not in tema:
                tema.append(s)
    tema.sort(key=lambda w: -len(w))
    return conversa, tema[:cfg.get("max_termos", 8)]


_CUMPRIMENTO = re.compile(r'\b(oi|ola|bom dia|boa tarde|boa noite|tudo bem|tudo certo|e ai|'
                          r'valeu|obrigad[oa]|ate amanha|ate logo|tchau)\b')
_ANAFORA = re.compile(r'\b(mesmo|dela|dele|delas|deles|disso|desse|dessa|nisso|isso|'
                      r'aquela|aquele|qual era)\b')


_PESSOAL = re.compile(r'\b(voce|voces|vc|vcs|tu|eu|mim|comigo|contigo|ce)\b')
_INTERROGA = re.compile(r'\b(qual|quais|quanto|quantos|quanta|quantas|quando|onde|quem|como|'
                        r'o que|que horas|por que|pra quem|para quem)\b')
# Atributos que uma pergunta de continuação costuma retomar ("e o prazo?").
_PROPRIEDADES = ("cor valor preco prazo limite quantidade tamanho horario hora data numero "
                 "regra tipo dias minimo maximo taxa codigo modelo marca custo custa "
                 "endereco local lugar setor responsavel").split()


def continuacao(prompt):
    """A pergunta é continuação da anterior ('E qual era a cor mesmo?', 'E quanto era?',
    'E o prazo?')? Precisa ser PERGUNTA que retoma um ATRIBUTO, sem assunto próprio:
    'e o almoço, vamos?', 'Sério mesmo?', 'e você, tá bem?' e 'Você viu isso?' NÃO
    herdam o assunto anterior — conversa casual continua em silêncio."""
    f = deacc(prompt or "").strip()
    if "?" not in f or _CUMPRIMENTO.search(f) or _PESSOAL.search(f):
        return False                                     # "e quem é você?" é conversa, não assunto
    _, proprios = separar(f)
    props = {_canon(p, _stem(p)) for p in _PROPRIEDADES}
    if any(t not in props for t in proprios):
        return False                                     # tem assunto próprio: não é continuação
    if _INTERROGA.search(f) and (f.startswith("e ") or _ANAFORA.search(f)):
        return True                                      # "E qual era…?", "Quanto era mesmo?"
    return f.startswith("e ") and bool(proprios)         # "E o prazo?", "E a cor?"


def consultar(prompt, notes, cfg=None, anterior=None):
    """Recall por mensagem. Devolve {'hits':[...], 'tema':[...], 'conversa':[...],
    'comuns':[...], 'motivo':...}. 'tema'/'conversa' expõem o separador; 'comuns'
    são termos de tema derrubados pela rede de frequência (df).

    `anterior` = mensagem anterior da conversa. Se a atual não acha nada sozinha E é
    uma pergunta de CONTINUAÇÃO, a busca usa o assunto da anterior junto (marca
    `continuacao: True`). Cumprimento e despedida nunca herdam assunto."""
    r = _consultar(prompt, notes, cfg)
    if not r["hits"] and anterior and continuacao(prompt):
        r2 = _consultar(str(anterior) + " " + str(prompt), notes, cfg)
        if r2["hits"]:
            r2["continuacao"] = True
            return r2
    elif not r["hits"] and anterior:
        novas = _continuacao_com_palavra(prompt)
        if novas:
            # "Qual o limite da mixagem?" → "E quantas escutas mesmo?": a palavra nova só
            # vale como continuação se estiver NA MESMA regra que o assunto anterior acha
            junto = str(anterior) + " " + str(prompt)
            r2 = _consultar_radicais(junto, notes, cfg)
            r2["hits"] = [h for h in r2["hits"] if all(t in h["termos"] for t in novas)
                          and len(h["termos"]) > len(novas)]
            if r2["hits"]:
                for k in ("tema", "comuns", "conversa"):
                    r2[k] = _vitrine(junto, r2[k])
                for h in r2["hits"]:
                    h["termos"] = _vitrine(junto, h["termos"])
                r2["continuacao"] = True
                r2["motivo"] = "ok"
                return r2
    return r


def _continuacao_com_palavra(prompt):
    """'E quantas escutas mesmo?' — pergunta que RETOMA ('e …', 'mesmo', 'qual era') com uma
    ou duas palavras de assunto próprias. Devolve essas palavras (radicais) ou []. Conversa
    pessoal, cumprimento e pergunta sobre a pessoa nunca retomam."""
    f = deacc(prompt or "").strip()
    if "?" not in f or _CUMPRIMENTO.search(f) or _PESSOAL.search(f) or _VIDA_PESSOAL.search(f):
        return []
    if not (_INTERROGA.search(f) and (f.startswith("e ") or _ANAFORA.search(f))):
        return []
    _, proprios = separar(f)
    props = {_canon(p, _stem(p)) for p in _PROPRIEDADES}
    novas = [t for t in proprios if t not in props]
    return novas if 1 <= len(novas) <= 2 else []


def _vitrine(ps, stems):
    """Para MOSTRAR: cada termo (radical interno) volta a ser a palavra que a pessoa
    escreveu ('atendent' → 'atendentes'). O casamento continua pelo radical."""
    palavra = {}
    for orig in re.findall(r"[^\W\d_]{4,}|\d{4,}", _MARCADOR.sub(" ", ps or "").lower()):
        w = deacc(orig)
        palavra.setdefault(_canon(w, _stem(w)), orig)
        palavra.setdefault(w, orig)                      # palavra de conversa, como escrita
    return [palavra.get(s, s) for s in stems]


def _consultar(prompt, notes, cfg=None):
    r = _consultar_radicais(prompt, notes, cfg)
    ps = (prompt or "").strip()
    for k in ("tema", "comuns", "conversa"):
        r[k] = _vitrine(ps, r[k])
    for h in r["hits"]:
        h["termos"] = _vitrine(ps, h["termos"])
    return r


# Vida pessoal: "minha mãe trocou de telefone", "fila da padaria", "meu sócio no futebol".
# Por palavras, isso tem a forma de uma pergunta de trabalho; quando a mensagem traz
# esses sinais, a busca exige UM termo de assunto a mais em comum com a regra.
_VIDA_PESSOAL = re.compile(
    r'\b(minha|meu|minhas|meus)\s+(mae|pai|irma|irmao|sogra|sogro|filha|filho|filhos|filhas|'
    r'esposa|marido|namorada|namorado|amiga|amigo|amigas|amigos|avo|tia|tio|prima|primo|sobrinha|'
    r'sobrinho|vizinha|vizinho|cachorro|cachorra|gato|gata|casa|apartamento|carro|time|clube|'
    r'academia|ferias|aniversario|familia|crianca|criancas|bebe)\b'
    r'|\b(no|na|do|da|pro|pra|ao)\s+(mercado|padaria|restaurante|academia|clube|bairro|igreja|'
    r'escola|faculdade|shopping|praia|cinema|churrasco|festa|parque|condominio|futebol|show)\b'
    r'|\b(fim de semana|black friday|churrasco|ferias)\b'
    # lazer que não é ramo de negócio ("vi um anúncio pago no intervalo da novela", "assisti a um
    # filme"); banda, música, show e filme ficam de fora: podem ser o próprio trabalho
    r'|\b(novela|novelas|seriado|seriados|videogame|karaoke|netflix|torcida)\b'
    r'|\bassist\w*\s+(?:(?:a|ao|o|os|um|uma|as|aos)\s+){0,2}(?:filme|filmes|novela|serie|series|seriado|'
    r'jogo|jogos|show|partida|luta|desenho)\b')


def _consultar_radicais(prompt, notes, cfg=None):
    cfg = {**DEFAULT_CFG, **(cfg or {})}
    if _VIDA_PESSOAL.search(deacc(prompt or "")):
        cfg = {**cfg, "min_termos": cfg["min_termos"] + 1}
    notes = [n for n in notes if n.get("classe") != "SUPERADA"]   # só o que está vigente
    ps = (prompt or "").strip()
    conversa, ts = separar(ps, cfg)
    # RELATO (frase longa sem "?") pede mais evidência que PERGUNTA: quem conta algo ("a foto do
    # meu casamento foi pro Instagram", "no RPG ficou combinado que…") não está pedindo a regra.
    # Exige um termo a mais em comum E que ao menos metade das palavras de assunto da mensagem
    # esteja na regra. Busca curta por palavras-chave ("cliente duplicado") não é relato.
    # Medido no conjunto de desenvolvimento de um autor independente.
    afirmacao = "?" not in ps and len(ts) >= 5
    if afirmacao:
        cfg = {**cfg, "min_termos": cfg["min_termos"] + 1}
    base = {"conversa": conversa, "tema": ts, "comuns": []}
    if len(ps) < cfg["min_len_prompt"]:
        return {"hits": [], "motivo": "curto", **base}
    if len(ts) < cfg["min_termos"]:
        return {"hits": [], "motivo": "sem-termos-de-conteudo", **base}

    enriched, df, N = index(notes, cfg)
    # backstop de frequência: só EM ESCALA (N >= df_min_n) descarta termo comum demais.
    # Numa base pequena ele ficaria quente demais (ver DEFAULT_CFG) — então não morde.
    if N >= cfg["df_min_n"]:
        frac = cfg["df_frac_max"]
        sobrev = [t for t in ts if df.get(t, 0) <= frac * N]
    else:
        sobrev = ts
    comuns = [t for t in ts if t not in sobrev]
    base = {"conversa": conversa, "tema": sobrev, "comuns": comuns}
    if len(sobrev) < cfg["min_termos"]:
        return {"hits": [], "motivo": "so-termos-genericos", **base}
    sobrev_set = set(sobrev)

    fortes = []
    for n in enriched:
        espec = [t for t in sorted(sobrev_set) if t in n["termos"]]
        if len(espec) >= cfg["min_termos"] and (not afirmacao or 2 * len(espec) >= len(sobrev_set)):
            tit = "" if n.get("titulo_conversa") else deacc(n.get("titulo", ""))
            score = sum(3 if t in tit else 1 for t in espec)
            # só METADADOS na resposta: o corpo é buscado à parte (abrir()) quando o
            # leitor pede para abrir a nota.
            fortes.append((score, {"id": n.get("id", "?"), "classe": n.get("classe", "CONSOLIDADO"),
                                   "titulo": n.get("titulo", "?"), "data": n.get("data", "?"),
                                   "fonte": n.get("fonte", "?"), "termos": espec}))
    fortes.sort(key=lambda x: -x[0])
    # nota muito mais fraca que a primeira (2+ termos a menos) é coincidência, não assunto
    if fortes:
        topo = max(len(h["termos"]) for _, h in fortes)
        fortes = [(s, h) for s, h in fortes if len(h["termos"]) >= topo - 1]
    hits = [h for _, h in fortes[:cfg["teto"]]]
    return {"hits": hits, "motivo": "ok" if hits else "sem-nota-forte", **base}


def abrir(note_id, notes):
    """O leitor pediu para ABRIR uma nota: devolve corpo, fonte e vigência."""
    for n in notes:
        if n.get("id") == note_id:
            return {k: n.get(k) for k in ("id", "titulo", "classe", "estado", "fonte", "data",
                                           "corpo", "substituida_por", "citacao", "proposta") if k in n}
    return None


# Palavras estruturais que não contam para dizer que duas regras tratam do mesmo assunto.
_GENERICO = {"regra", "decisao", "combinado", "combinamos", "decidimos", "mudou", "agora",
             "substituindo", "substitui", "substituir", "prazo", "nova"}
_SUBST = re.compile(r'\b(substitu\w*|mudou|mudamos|agora|em vez de|no lugar de|nao mais|'
                    r'passa a|passou a|deixa de|deixou de|revoga\w*)\b')


_GENERICO_STEM = {_canon(w, _stem(w)) for w in _GENERICO}


def _termos_corpo(texto, cfg):
    return {t for t in termos(texto, cfg, limit=40) if t not in _GENERICO and t not in _GENERICO_STEM}


def conflitos(texto, notes, cfg=None, min_comum=3, sobreposicao=0.5):
    """Notas VIGENTES que tratam do mesmo assunto que o candidato `texto` (muitos
    termos em comum) — possível conflito ou substituição. Serve para a revisão
    ALERTAR o humano; quem decide se a nova substitui a antiga é ele."""
    cfg = cfg or DEFAULT_CFG
    alvo = _termos_corpo(texto, cfg)
    norm = deacc(texto).strip()
    achados = []
    for n in notes:
        if n.get("classe") == "SUPERADA" or deacc(n.get("corpo", "")).strip() == norm:
            continue
        tn = _termos_corpo(n.get("corpo", ""), cfg)
        comum = alvo & tn
        if len(comum) >= min_comum and len(comum) / max(1, min(len(alvo), len(tn))) >= sobreposicao:
            achados.append((len(comum), {"id": n.get("id"), "titulo": n.get("titulo"),
                                         "corpo": n.get("corpo"), "fonte": n.get("fonte"),
                                         "termos": sorted(comum)}))
    achados.sort(key=lambda x: -x[0])
    return [a for _, a in achados[:3]]


def sugere_substituicao(texto):
    """O próprio texto declara uma mudança ('mudou', 'agora', 'substituindo'…)?"""
    return bool(_SUBST.search(deacc(texto)))


# Marcador FORTE: o texto NOMEIA o que está sendo trocado ("substituindo o prazo de
# quatro dias", "em vez da caixa amarela", "no lugar do telefone", "não mais X").
_SUBST_FORTE = re.compile(r'\b(substitu\w*|em vez d[aeo]s?|no lugar d[aeo]s?|nao mais|'
                          r'deixa de|deixou de|revoga\w*)\b')


def substituidas_sugeridas(texto, conflitos_encontrados, cfg=None):
    """Dentre as regras em conflito, quais o texto NOMEIA como substituídas — só essas
    vêm pré-marcadas. "Agora…"/"passa a…" sozinhos só PERGUNTAM: lexicalmente, "bike
    infantil → adulta" (outro assunto) e "etiqueta amarela → azul" (outro valor) têm a
    mesma forma, então quem marca é a pessoa. O sistema nunca aposenta uma regra por
    palpite: só quando o texto cita o que está trocando e isso está na regra antiga."""
    cfg = cfg or DEFAULT_CFG

    def _numeros(s):
        return {"#" + n for n in re.findall(r"\d+(?:[.,]\d+)?", s)}   # "em vez de 30 psi"

    t = deacc(texto)
    citado = set()
    for m in _SUBST_FORTE.finditer(t):
        trecho = re.split(r'[.;!?\n]', t[m.end():], maxsplit=1)[0]
        citado |= _termos_corpo(trecho, cfg) | _numeros(trecho)
    if not citado:
        return []
    out = []
    for c in conflitos_encontrados:
        antigo = c.get("corpo", "")
        comum = citado & (_termos_corpo(antigo, cfg) | _numeros(deacc(antigo)))
        if comum and 2 * len(comum) >= len(citado):
            out.append(c["id"])
    return out


def bloco(resultado):
    """Formata o bloco 🧠 que o agente receberia (só metadados)."""
    hits = resultado.get("hits", [])
    if not hits:
        return ""
    linhas = ["🧠 Metadados recuperados do cofre sobre este tema (referências; nenhum LLM recebe isto nesta demo):"]
    for h in hits:
        flag = " ⚠ pendente" if h["classe"] == "CANDIDATO" else ""
        if h.get("conflito_com"):
            flag += " ⚠ conflita com outra regra vigente"
        linhas.append(f"- [{h['classe']}{flag}] {h['titulo']} ({h['data']}) — termos: {', '.join(h['termos'])}")
    linhas.append("(Metadados só — abra a nota no cofre se precisar do conteúdo. Recall read-only, custo zero.)")
    return "\n".join(linhas)
