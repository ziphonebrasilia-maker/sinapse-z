# Roteiro de apresentação — Sinapse Z (Hack Brasil)

> Para o Z apresentar. ~5 a 7 minutos. Tudo roda local, dados fictícios.
> Antes de começar: abra a demo online (`https://ziphonebrasilia-maker.github.io/sinapse-z/`) e
> espere "Pronto" — ou, sem internet, `python3 server.py` e `http://127.0.0.1:8770`.
> Plano B, se o navegador falhar: `python3 demo.py` mostra o mesmo arco no terminal.

---

## O gancho (20s)

> "Eu converso o dia inteiro com assistentes de IA sobre o meu negócio. Toda decisão
> boa se perde no fim da conversa. O **Sinapse Z** é um segundo cérebro: ele **guarda**
> o que importa, **protegendo** o que é sensível, e me **lembra** disso na próxima conversa.
> Lema: *penso, guardo, depois existo*. Tudo que vocês vão ver é local e com dado fictício."

---

## Passo 1 — Sanitização (o diferencial de privacidade) (90s)

Mostre a caixa já preenchida e clique **Sanitizar**.

- Texto: *"A Vitória pediu a segunda via; o show foi em Vitória e no fim foi uma vitória.
  Cliente Tiago, CPF…, fone…, servidor 192.168.0.14."*
- **O que falar:** "Repare no nome **Vitória**. Ele aparece três vezes: a **pessoa**, a
  **cidade** e a **palavra** 'vitória'. Um filtro burro redige as três ou nenhuma. O meu
  decide por **sinais de contexto**: *a Vitória pediu* é pessoa → redige; *em Vitória* é
  lugar → preserva; *uma vitória* é substantivo → preserva."
- Aponte os contadores: **infra / PII / nomes / portão**. "CPF, telefone e IP saem; o resíduo ou a ambiguidade que o portão **reconhece** é **retido** em vez de entrar.
  O que ele não reconhece, eu vejo na prévia antes de guardar."
- **Frase de efeito:** "Privacidade não é apagar tudo — é entender o que é pessoa."

## Passo 2 — Captura e revisão humana (60s)

Escolha **"TecnoFácil — política de aprovação de compras"** e clique **Capturar**.

- Aparece a **prévia**: "Nada foi guardado ainda. Este é o título e o texto já protegidos,
  exatamente como vão ser gravados — repare que a gerente virou `[PESSOA#1]`. Se algo
  escapou, eu corrijo aqui." Clique **Guardar na memória**.
- "O sistema leu a conversa e marcou candidatos sozinho: uma **Decisão** e uma **Regra**.
  Mas **nada vira conhecimento automático**."
- Clique **Aprovar** na Decisão. "A conversa ficou salva neste navegador. Agora que eu
  aprovei, esta decisão passa a valer na busca." (a nota fica verde e cai no **Cofre**,
  passo 4).
- Opcional (15s): escolha *"Atendimento TecnoFácil — segunda via"* → Capturar → Guardar.
  "Ideia e pendência **não** têm botão de aprovar: não viram regra."
- Opcional (15s), **vigência**: escolha *"Brainstorm TecnoFácil — distribuição de leads"*
  → Capturar → Guardar. O cartão avisa **"Já existe regra vigente sobre o mesmo assunto"**:
  "Essa decisão já está no cofre (DEC-001 saiu desta conversa). Ele não deixa duas regras
  sobre o mesmo assunto passarem caladas — eu decido se a nova **substitui** a antiga. Só
  vem pré-marcado quando o texto diz o que está trocando." **Não aprove** aqui (senão a
  busca do passo 3 mostra o aviso de conflito).
- **Seja preciso:** quem marca os candidatos é uma **regra fixa** que varre linhas
  `Decisão:/Regra:` — **não** há IA escolhendo. A IA é só o interlocutor da conversa.
- **Frase de efeito:** "O sistema marca candidatos por regra; quem decide o que vira
  verdade sou eu."

## Passo 3 — Recall ativo: dispara sozinho (o diferencial de utilidade) (90s)

Clique **▶ Rodar conversa de exemplo** e deixe correr — **não toque em nada**.

- "Repare: **eu não cliquei em buscar**. A cada mensagem que entra, o Sinapse consulta o
  cofre **sozinho** — no sistema real é o gancho `UserPromptSubmit`, que roda em toda
  mensagem."
- Aponte a alternância: *"Bom dia, tudo certo?"* → **🤫 silêncio**; *"distribuição dos
  leads…"* → **🧠 metadados recuperados automaticamente** (referências do cofre). "Ele
  aparece quando a mensagem usa as palavras de uma regra, e me diz *que existe* memória — não
  despeja o conteúdo. É busca por palavras: uma conversa pessoal com as mesmas palavras de uma
  regra também pode trazer a referência; aí eu ignoro, porque o conteúdo só abre se eu clicar."
- **Seja preciso (importante):** "Cada mensagem que eu envio aqui aciona a consulta, e o
  retorno são **metadados e referências**. **Não há um modelo de linguagem conectado**
  recebendo isso nem gerando resposta nesta demo — ela mostra a **recuperação**. O autoplay
  é uma **sequência fictícia** de demonstração, não prova de hook rodando nas ferramentas reais."
- **Mostre as etiquetas embaixo de cada mensagem:** `TEMA` (em destaque, mantido) × `CONVERSA`
  (riscado, descartado). "Dá pra ver ele **separando palavra por palavra**: *tudo, certo,
  próximo, passo* viram conversa e caem; *distribuição, leads, atendentes* são tema e ficam."
- "O mais difícil é **calar**: conversa genérica não vira ruído. O separador é a lista de
  palavras de conversa — descobrimos que frequência sozinha não resolve."
- Opcional: digite uma mensagem no campo e tecle Enter — o recall dispara sozinho nela também.
- **Frase de efeito:** "Memória que fala o tempo todo é spam. A minha sabe calar a boca."

## Passo 4 — Cofre (20s)

Clique **Atualizar cofre**. "Aqui está o conhecimento, com **estado** (consolidado,
candidato ou superada) e **fonte**. Inclui a decisão que acabei de aprovar na frente de vocês."

---

## Fechamento (20s)

> "Resumo: **guardar protegendo o sensível**, **só com a minha aprovação**, e **lembrar sem virar
> ruído**. É stdlib pura, local, e cada peça tem teste. O mesmo motor roda no meu dia a dia
> real; aqui está a versão fictícia, aberta, pra vocês rodarem."

---

## Perguntas prováveis do júri (e respostas curtas)

- **"Usa IA/LLM?"** — "Não no laço da demo. A sanitização e o recall são determinísticos
  (regra + léxico), auditáveis e sem custo. O LLM é o interlocutor da conversa, fora daqui."
- **"E se escapar um nome?"** — "Pode escapar: um nome **sem nenhum sinal** de pessoa o
  detector não reconhece. Por isso existe a **prévia**: eu vejo o título e cada fala já
  protegidos e corrijo antes de guardar. O portão retém o que ele **reconhece** como
  resíduo ou ambíguo. E o mapa reverso nunca é gravado."
- **"Dá pra enganar o homógrafo?"** — "Dá, é heurística — por isso o portão retém o
  ambíguo conhecido e o humano é o backstop final. A demo mostra os três casos de Vitória."
- **"Por que silêncio importa?"** — "Porque uma memória que responde a tudo ninguém usa.
  Ela fica quieta na conversa casual dos conjuntos medidos (30 de 30, duas vezes); numa
  conversa pessoal que repete as palavras de uma regra ela pode aparecer — em 16 frases
  montadas assim por dois revisores, 3 ainda trazem uma referência. O cartão mostra só a
  referência, então o custo do erro é uma linha a mais na tela."
- **"É dado real?"** — "Zero. Empresa fictícia (TecnoFácil), nomes e documentos inventados."
- **"Isso vai pro modelo?"** — "Nesta demo, não. Ela para na **recuperação dos metadados**;
  não há LLM conectado gerando resposta. No sistema real é o hook que entrega esse contexto
  ao assistente — aqui a gente mostra só a parte da memória."

---

## Checklist antes de subir ao palco

- [ ] `python3 -m unittest discover -s tests -v` → 162 OK.
- [ ] A demo online abre e mostra "Pronto" (e, de reserva, `python3 server.py` sobe local).
- [ ] Testei os 4 passos no navegador.
- [ ] `python3 demo.py` funciona (plano B).
- [ ] Repositório público, dados fictícios, licença MIT (ver `docs/ORIGEM.md`).
