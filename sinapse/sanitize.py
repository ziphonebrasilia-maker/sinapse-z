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
          "mae", "pai", "irmao", "irma", "tio", "tia", "primo", "prima", "avo",
          # mais papéis de pequeno negócio e de casa
          "fornecedor", "fornecedora", "prestador", "prestadora", "terceirizado", "terceirizada",
          "faxineira", "faxineiro", "manicure", "cabeleireiro", "cabeleireira", "barbeiro",
          "baba", "nutricionista", "fisioterapeuta", "psicologo", "psicologa", "farmaceutico",
          "farmaceutica", "padeiro", "padeira", "pedreiro", "eletricista", "encanador", "pintor",
          "pintora", "jardineiro", "jardineira", "frentista", "balconista", "repositor",
          "repositora", "estoquista", "montador", "montadora", "instalador", "instaladora",
          "fotografo", "fotografa", "designer", "programador", "programadora", "desenvolvedor",
          "desenvolvedora", "secretario", "secretaria", "sindico", "sindica", "locatario",
          "locataria", "locador", "locadora", "fiador", "fiadora", "credor", "credora", "devedor",
          "devedora", "candidato", "candidata", "noivo", "noiva", "namorado", "namorada", "sogro",
          "sogra", "cunhado", "cunhada", "sobrinho", "sobrinha", "neto", "neta", "padrinho",
          "madrinha", "freelancer", "autonomo", "autonoma", "influenciadora", "influenciador"}
# Atributo pessoal antes de "da/do/de X": "o salário da Joana", "o telefone do Marcos" — o
# dono do salário/telefone é pessoa (empresa vira [PESSOA] também: o lado seguro).
_POSSE = {"salario", "telefone", "celular", "whatsapp", "zap", "contato", "email", "cpf", "rg",
          "endereco", "aniversario", "filho", "filha", "marido", "esposa", "folga", "ferias",
          "comissao", "cadastro", "ficha", "assinatura", "pedido", "encomenda", "demissao",
          "contratacao", "atestado", "holerite", "contracheque", "pix"}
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
    # verbos que abrem frase ("Foi paga a caução", "Ficou combinado") — não são nome
    "foi", "foram", "era", "eram", "sera", "seria", "serao", "vai", "vao", "tem", "tinha",
    "teve", "tiveram", "fica", "ficou", "ficaram", "deu", "deram", "pode", "podem",
    "estava", "estavam", "esta", "estao", "houve", "ha", "sao", "faz", "fez", "precisa",
    "precisam", "deve", "devem", "chegou", "chegaram", "veio", "vieram", "falta", "faltou",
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
        "emprestou", "pagamos", "transferimos", "depositamos",
        "quitei", "quitou", "quitamos", "quitaram", "devolvi", "devolveu", "devolveram",
        "estornei", "estornou", "estornaram"}
# Lugares que nunca são pessoa ("Brasília recebe a feira", "São Paulo pediu reforço"):
# capitais, estados e cidades do DF/entorno mais citadas. Nomes que também são de pessoa
# (Salvador, Vitória, Natal…) ficam de fora — esses passam pelo tratamento de homógrafo.
_LUGARES = {
    "brasilia", "sao paulo", "rio de janeiro", "belo horizonte", "porto alegre", "goiania",
    "curitiba", "recife", "fortaleza", "manaus", "belem", "cuiaba", "teresina", "maceio",
    "aracaju", "florianopolis", "macapa", "boa vista", "rio branco", "porto velho",
    "sao luis", "joao pessoa", "campo grande", "palmas", "campinas", "santos", "niteroi",
    "guarulhos", "osasco", "sorocaba", "londrina", "joinville", "uberlandia", "anapolis",
    "taguatinga", "ceilandia", "sobradinho", "aguas claras", "samambaia", "planaltina",
    "guara", "gama", "brazlandia", "valparaiso", "luziania", "formosa",
    "goias", "bahia", "minas gerais", "parana", "pernambuco", "ceara", "amazonas",
    "maranhao", "piaui", "sergipe", "alagoas", "tocantins", "rondonia", "roraima", "amapa",
    "acre", "mato grosso", "mato grosso do sul", "espirito santo", "santa catarina",
    "rio grande do sul", "rio grande do norte", "distrito federal", "paraiba"}


def _eh_lugar(toks, i, end_i):
    """A cadeia (ou ela com 1–2 palavras antes, como 'São Paulo') é um lugar conhecido?"""
    for ini in (i, i - 1, i - 2):
        if ini < 0:
            continue
        nome = " ".join(deacc(t.group(0)) for t in toks[ini:end_i + 1])
        if nome in _LUGARES:
            return True
    return False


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
_SECRET = re.compile(r'(?i)\b(senha|password|secret|api[_-]?key|token|pin)(?:\s+d[aeo]s?\s+[\wÀ-ÿ]+)?\s*[:=]\s*[^\s,;]+')
# "a senha é Tecno2026", "a senha nova é abc123", "o token do banco é abc123", "Senha 4321"
_SECRET_FALADO = re.compile(r'(?i)\b(senha|password|token|pin|chave)(?:\s+d[aeo]s?\s+[\wÀ-ÿ]+|\s+(?:nova|atual|antiga|nov[ao]s?|provis[oó]ria|tempor[aá]ria))?\s+(?:(?:é|eh|era|e|ficou|virou|agora\s+é)\s+)?(?=[^\s,;.]*\d)([^\s,;.]+)')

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
    ("RG", re.compile(r'(?i)\b(?:RG|identidade|carteira de identidade)\b\s*(?:n[º°o.]?\s*)?:?\s*[\d.\-]{5,14}[\dxX]?|\b\d{1,2}\.\d{3}\.\d{3}-[\dxX]\b')),
    ("CNPJ", re.compile(r'\b\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}\b')),
    ("PROCESSO", re.compile(r'\b\d{7}-\d{2}\.\d{4}\.\d\.\d{2}\.\d{4}\b')),
    ("CARTAO", re.compile(r'\b\d(?:[ -]?\d){15}\b')),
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
    # com palavra de telefone por perto, qualquer formato: "Celular: 998887777",
    # "Whats 99888 7777", "Fone 61.99888.7777"
    ("TEL", re.compile(r'(?i)\b(?:tel|telefone|fone|cel|celular|zap|whats|whatsapp|contato)\b[^\d\n\[]{0,15}?'
                       r'(?<!\d)((?:\+?55[\s.-]?)?(?:\(?\d{2}\)?[\s.-]?)?(?:9[\s.-]?)?\d{4}[\s.-]?\d{4})(?!\d)')),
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
           "custa", "custam", "preco", "precos", "tarifa", "taxa", "mensalidade", "diaria",
           # garantia ou penalidade fixada pela regra ("exige caução de R$ 180", "multa de R$ 20
           # por atraso"); pagar a caução continua sendo pagamento (o verbo vence)
           "caucao", "fianca", "multa", "franquia"}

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
    return bool(re.match(r"(?:[Dd]['’])?[A-ZÀ-Ý][a-zà-ÿ]", w))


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
    ma = re.match(r"\s*,\s*(?:(?:a|o|as|os|um|uma|nossa|nosso|nossas|nossos|minha|meu|sua|seu)\s+)?([A-Za-zÀ-ÿ]+)", seg)
    if not ma or deacc(ma.group(1)) not in _ROLES:
        return False
    resto = re.split(r'[,.;!?\n]', seg[ma.end():])[0]
    return not re.search(r'\[|\b[A-ZÀ-Ý][a-zà-ÿ]', resto)


# o valor é o PRÓPRIO limite, dito depois dele: "R$ 500 é o limite para compras sem o sócio",
# "de R$ 300 para cima", "R$ 200 ou mais". Só a construção explícita, colada ao valor.
_LIMITE_DEPOIS = re.compile(r'\s*(?:(?:e|eh|fica|ficou|sera|vira|passa a ser|passou a ser)\s+)?'
                            r'(?:(?:o|a|nosso|nossa)\s+)?(?:(?:novo|nova)\s+)?'
                            r'(?:limite|teto|minimo|maximo|alcada|piso)\b'
                            r'|\s*(?:para|pra)\s+cima\b|\s*ou\s+(?:mais|menos)\b|\s*no\s+maximo\b')
# pagamento no presente ou por meio ("eu pago", "mandei um Pix de", "fiz um pix de", "transferência
# de"): o valor é avulso, nunca vira constante só por uma palavra de limite DEPOIS dele
_PAGAMENTO = {"pago", "pagamos", "pagar", "pagando", "mandei", "mandou", "fiz", "fez", "pix",
              "transferencia", "deposito", "boleto", "parcela", "aluguel", "salario"}
# Pagamento JÁ FEITO dito na voz passiva ou com o verbo DEPOIS do valor: "a caução de R$ 57
# foi paga ontem por mim", "a multa de R$ 20 eu paguei", "a caução de R$ 57, paga ontem".
# É episódio, não regra — vence a palavra de limite. A regra fica: "é paga na retirada",
# "deve ser paga", "será cobrada de quem atrasar" (presente/futuro/modal, sem "foi").
_PART_PAGO = (r'(?:pag[oa]s?|quitad[oa]s?|transferid[oa]s?|depositad[oa]s?|devolvid[oa]s?|'
              r'reembolsad[oa]s?|estornad[oa]s?|cobrad[oa]s?|debitad[oa]s?|descontad[oa]s?|'
              r'recebid[oa]s?|gast[oa]s?)')
_PASSIVA_PAGO = re.compile(r'\b(?:foi|foram|tinha sido|tinham sido|acabou de ser|acabaram de ser|'
                           r'esta|estao|estava|estavam|ficou|ficaram)\s+'
                           r'(?:[a-z]+\s+){0,2}?' + _PART_PAGO + r'\b')
_PAGO_QUANDO = re.compile(r'\b' + _PART_PAGO + r'\s+(?:[a-z]+\s+){0,2}?'
                          r'(?:ontem|anteontem|hoje(?!\s+em\s+dia)|passad[oa])\b')
# o ATO de pagar por um meio: "fizemos o pagamento da caução", "efetuei o pix da multa",
# "o pagamento ... foi feito ontem" — só quando o meio (pagamento, pix…) está na oração
_MEIO = {"pagamento", "pix", "transferencia", "deposito", "quitacao", "ted", "doc"}
_ATO_PAGO = re.compile(r'\b(?:fiz|fez|fizemos|fizeram|efetuei|efetuou|efetuamos|efetuaram|realizei|'
                       r'realizou|realizamos|realizaram|mandei|mandou|mandamos|enviei|enviou|enviamos)\s+'
                       r'(?:[a-z]+\s+){0,2}?(?:pagamento|pix|transferencia|deposito|quitacao|ted|doc)\b')
_PASSIVA_ATO = re.compile(r'\b(?:foi|foram|ja foi|ja foram)\s+(?:[a-z]+\s+){0,2}?'
                          r'(?:feit[oa]s?|efetuad[oa]s?|realizad[oa]s?|enviad[oa]s?|mandad[oa]s?)\b')
_PAGUEI_DEPOIS = {"paguei", "pagamos", "quitei", "quitamos", "transferi", "transferimos",
                  "depositei", "depositamos", "devolvi", "devolvemos", "reembolsei",
                  "reembolsamos", "estornei", "recebi", "recebemos", "gastei", "gastamos",
                  "pagou", "pagaram", "quitou", "quitaram", "devolveu", "devolveram", "estornou"}
# limiar de FAIXA ("pago acima de R$ 1.000"): entre a passiva e o valor, faz da frase uma regra
_FAIXA = {"acima", "abaixo", "ate", "partir", "maior", "menor", "superior", "inferior",
          "excede", "exceder", "ultrapassa", "ultrapassar", "maximo", "minimo", "teto",
          "limite", "faixa", "alcada"}
# lista de itens pagos: "a caução de R$ 57 e a multa de R$ 20 foram pagas", "paguei a caução de
# R$ 57 e a multa de R$ 20" — o verbo de um lado vale para os itens da lista
_LISTA = re.compile(r'^\s*(?:,\s*|e\s+|mais\s+)(?:(?:a|o|as|os|da|do|das|dos)\s+)?'
                    r'(?:caucao|fianca|multa|franquia|taxa|tarifa|mensalidade|diaria|parcela|'
                    r'entrada|sinal)\s+(?:de\s+)?$')


# fronteira de ORAÇÃO: o pagamento só desfaz a regra se estiver na mesma oração do valor
# ("Limite de R$ 150 por peça, mas ontem gastei R$ 62" — o gasto é de outra oração). O "e"
# conjunção corta; o "é" verbo (com acento) não.
_ORACAO = re.compile(r'[,;:]|\be\b|\b(?:mas|por[eé]m|s[oó] que|entretanto|contudo|enquanto|embora)\b',
                     re.I)


def _oracao_antes(seg):
    return re.findall(r"[a-z]+", deacc(_ORACAO.split(seg)[-1]))[-12:]


def _pago_depois(depois_seg, seg=""):
    """Pagamento consumado logo DEPOIS do valor, na mesma oração (até 8 palavras). Uma
    aposição colada ao valor conta: "a caução de R$ 57, paga ontem, ficou comigo"."""
    oracao = _ORACAO.split(depois_seg.lstrip(" ,("), 1)[0]
    pal = re.findall(r"[a-z]+", deacc(oracao))[:8]
    trecho = " ".join(pal)
    if _PASSIVA_PAGO.search(trecho) or _PAGO_QUANDO.search(trecho) or _ATO_PAGO.search(trecho):
        return True
    if _PASSIVA_ATO.search(trecho) and (set(pal) | set(_oracao_antes(seg))) & _MEIO:
        return True
    for i, w in enumerate(pal):
        if w in _PAGUEI_DEPOIS and not (i and pal[i - 1] in ("quem", "se")):
            return True
    return False


def _pago_antes(seg):
    """Pagamento consumado ANTES do valor, na mesma oração ("Foi paga a caução de R$ 57",
    "já está paga a caução", "fizemos o pagamento da caução de"), desde que não haja limiar
    de faixa entre ele e o valor ("pedido que já foi pago acima de R$ 1.000" é regra)."""
    trecho = " ".join(_oracao_antes(seg))
    m = None
    for rx in (_PASSIVA_PAGO, _ATO_PAGO):
        for x in rx.finditer(trecho):
            if m is None or x.end() > m.end():
                m = x
    if not m:
        return False
    return not (set(trecho[m.end():].split()) & _FAIXA)


def _redact_valor(text, mp, counts):
    """Camada 2b: redige valor avulso; PRESERVA valor em política operacional.

    A dica de limite só vale no trecho ENTRE o valor anterior (ou o início da
    frase) e este valor, e perde para um verbo de pagamento no passado:
    'Limite: R$ 920, mas paguei R$ 47' preserva o 920 e redige o 47.
    Um marcador [VALOR#n] já existente conta como valor anterior (fronteira): assim
    sanitizar de novo um texto já sanitizado dá o MESMO resultado (idempotência). A
    janela é contada em PALAVRAS (12 antes), e esta camada roda DEPOIS da de nomes —
    um nome longo trocado por [PESSOA#1] não muda o que cabe na janela.
    O limite também vale DEPOIS do valor, se antes não houver nada: "R$ 500 é o limite
    para compras sem o sócio". Pagamento consumado na mesma oração (voz passiva, verbo
    depois do valor, "fizemos o pagamento") vence a palavra de limite.
    Devolve (texto, nº redigidos)."""
    todos = list(_VALOR.finditer(text))
    info, last = [], 0
    for idx, m in enumerate(todos):
        if m.group(0).startswith("["):
            info.append(None)                            # marcador antigo: fica como está
            last = m.end()
            continue
        seg = re.split(r'[.!?;\n]', text[last:m.start()])[-1]
        antes = set(re.findall(r"[a-zà-ÿ]+", deacc(seg))[-12:])
        prox = todos[idx + 1].start() if idx + 1 < len(todos) else len(text)
        depois_seg = re.split(r'[.!?;\n]', text[m.end():prox])[0]
        politica = ((antes & _THRESH) and not (antes & _PAY)) or \
                   (not (antes & (_THRESH | _PAY | _PAGAMENTO)) and _LIMITE_DEPOIS.match(deacc(depois_seg))
                    and not set(re.findall(r"[a-z]+", deacc(depois_seg))) & _PAY)
        info.append({"politica": bool(politica), "seg": seg, "depois": depois_seg,
                     "pago": _pago_depois(depois_seg, seg) or _pago_antes(seg),
                     "pay_antes": bool(antes & _PAY)})
        last = m.end()
    # lista de itens: o pagamento dito DEPOIS do último vale para os anteriores…
    for i in range(len(info) - 2, -1, -1):
        if info[i] and info[i + 1] and info[i + 1]["pago"] and _LISTA.match(deacc(info[i]["depois"])):
            info[i]["pago"] = True
    # …e o dito ANTES do primeiro vale para os seguintes
    for i in range(1, len(info)):
        if info[i] and info[i - 1] and (info[i - 1]["pago"] or info[i - 1]["pay_antes"]) \
                and _LISTA.match(deacc(info[i]["seg"])):
            info[i]["pago"] = True
    out, last, n = [], 0, 0
    for m, inf in zip(todos, info):
        out.append(text[last:m.start()])
        if inf is None or (inf["politica"] and not inf["pago"]):
            out.append(m.group(0))                       # marcador antigo ou constante de regra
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
        if _eh_lugar(toks, i, end_i):
            consumed.update(range(i + 1, end_i + 1))
            continue                                     # cidade/estado conhecido: nunca é pessoa
        last = toks[end_i]
        back = _clause_back(text, toks, i, 6)
        prev = back[0][1] if back else ""
        prev2 = back[1][1] if len(back) > 1 else ""
        nxt_ok = end_i + 1 < len(toks) and not _BOUND.search(text[last.end():toks[end_i + 1].start()])
        nxt = deacc(toks[end_i + 1].group(0)) if nxt_ok else ""
        nxt2 = ""
        k = end_i + 1
        while nxt_ok and k < len(toks) and deacc(toks[k].group(0)) in _ADV and k - end_i <= 2:
            if k + 1 >= len(toks) or _BOUND.search(text[toks[k].end():toks[k + 1].start()]):
                break
            k += 1
            nxt2 = deacc(toks[k].group(0))
        tok_ant = deacc(toks[i - 1].group(0)) if i > 0 else ""
        gap_ant = text[toks[i - 1].end():m.start()] if i > 0 else ""
        role_before = _role_near(text, toks, back)
        honorifico = tok_ant in _HONORIFICO and re.fullmatch(r'\.?\s+', gap_ant) is not None
        rotulo = (tok_ant in _ROLES or tok_ant in _NAMING_NOUN) and re.fullmatch(r'\s*:\s*', gap_ant) is not None
        rotulo_completo = (tok_ant == "completo" and i > 1 and deacc(toks[i - 2].group(0)) in _NAMING_NOUN
                           and re.fullmatch(r'\s*:\s*', gap_ant) is not None)
        speech_after = nxt in _SPEECH or nxt2 in _SPEECH
        person_prep = (prev in _PERSON_PREP or (prev in _ARTICLE and prev2 in _PERSON_PREP)
                       or (prev in ("da", "do", "de") and prev2 in _POSSE))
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
        place = prev in _PLACE_PREP or (prev in _ARTICLE and prev2 in _PLACE_PREP)   # lugar: "em/para a Serra"
        weak = prev in _ARTICLE and not place            # só artigo -> pessoa possível, ambíguo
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
    # coordenação: "Joana e Carla pediram", "Joana, Carla e Bia pediram" — o nome ligado
    # por "e" ou vírgula a um nome decidido também é pessoa. Só entre cadeias MÁXIMAS (o
    # nome inteiro: "Joana Prado e Carla" protege "Joana Prado", não só "Prado") e nunca um
    # nome em posição de lugar ("em Natal e Carla pediu", "Em Brasília, Joana pediu").
    maximas, fim_max = [], -1
    for c in cadeias:
        if c[0] > fim_max:
            maximas.append(c)
            fim_max = c[1]

    def _pessoa(mx):                                     # a cadeia (ou um nome dentro dela) é pessoa
        return mx[2] or any(c[2] and mx[0] <= c[0] <= mx[1] for c in cadeias)
    mudou = True
    while mudou:
        mudou = False
        for a, b in zip(maximas, maximas[1:]):
            pa, pb = _pessoa(a), _pessoa(b)
            if pa == pb:
                continue
            liga = text[toks[a[1]].end():toks[b[0]].start()]
            if not re.fullmatch(r'\s+e\s+|\s*,\s*', liga):
                continue
            alvo = b if pa else a
            if alvo[4]:
                continue
            if _titlecase(toks[alvo[0]].group(0)):
                alvo[2] = True                           # o nome INTEIRO ligado a outro nome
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
    saida, extra = "".join(partes), 0
    for nome, marcador in sorted(_pessoas_conhecidas(mp).items(), key=lambda x: -len(x[0])):
        if " " not in nome:
            continue                                     # só nome completo (2+ partes) em minúsculas
        rx = re.compile(r'(?<![\w\[#])' + re.escape(nome) + r'(?![\w\]])', re.I)
        saida, k = rx.subn(marcador, saida)
        extra += k
    return saida, len(decididas) + extra, holds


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

    # 3. nome (antes dos valores: a janela do valor não depende do tamanho dos nomes)
    counts.setdefault("PESSOA", 0)
    out, nomes_n, holds = _redact_names(out, mp, counts)

    # 2b. VALOR com contexto (preserva constante de política; redige pagamento)
    out, valor_n = _redact_valor(out, mp, counts)
    pii_n += valor_n

    # controle: remove caracteres de controle residuais
    out = ''.join(c for c in out if c in '\n\t' or ord(c) >= 32)

    # 4. portão
    gate_ok, residuos = gate(out)
    held = (not gate_ok) or bool(holds)
    info = {"infra": infra_n, "pii": pii_n, "nomes": nomes_n, "holds": holds,
            "gate_ok": gate_ok, "residuos": residuos, "held": held, "mapa": dict(mp)}
    return out, info
