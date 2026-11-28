# Sinapse Z — demo

> **Penso, guardo, depois existo.**
> Um segundo cérebro pessoal: captura conversas de trabalho, **sanitiza** o que é
> sensível, deixa um humano **aprovar** o que vira conhecimento, e **devolve** essa
> memória durante novas conversas, quando a mensagem volta ao assunto de uma regra aprovada.

Demonstração para o **Hack Brasil**. Código original, **stdlib pura** (Python 3.9+), roda
**no seu navegador ou no seu computador** (nada do que você digita vai para servidor),
**dados fictícios** (empresa fictícia *TecnoFácil*), **sem modelo de linguagem no laço** e
**sem nenhum dado pessoal real**.

---

## Demo online

**[Abrir a demo](https://ziphonebrasilia-maker.github.io/sinapse-z/)** — roda o mesmo código
Python **dentro do seu navegador** (Pyodide): nada do que você digita é enviado a um servidor.
As aprovações ficam só neste navegador (há um botão para apagar). Leva alguns segundos na
primeira vez.

## Como fica

**1. Você aprova o que vira regra.** A decisão aprovada fica verde; a outra regra da mesma
conversa ainda espera a sua decisão. Antes disso, uma prévia mostrou o texto já protegido.

![Revisão humana: a decisão aprovada vira conhecimento; a regra ao lado aguarda aprovação](docs/img/tela-revisao.png)

**2. A regra volta sozinha quando você fala do assunto dela.** A mesma pergunta antes de
aprovar: silêncio. Depois: a referência da decisão, que se abre com a fonte (conversa,
versão, turno). Na despedida, silêncio de novo. A busca é **por palavras**: uma conversa
pessoal que repete as palavras de uma regra (*no meu videogame, a compra de uma ilha depende
da aprovação do sócio*) também traz a referência, com metadados (título, classe, data e as
palavras em comum); o conteúdo só abre se você clicar.

![Memória por mensagem: silêncio antes de aprovar, a decisão volta depois, silêncio na despedida](docs/img/tela-recall.png)

## Rodar no seu computador

```bash
python3 server.py          # abre http://127.0.0.1:8770  (interface web, só memória)
python3 server.py --state estado.json   # idem, com as aprovações sobrevivendo ao reinício
python3 demo.py            # roda o arco completo no terminal (sem navegador)
python3 -m unittest discover -s tests -v    # 158 testes
python3 avaliacao/avaliar.py               # números medidos (ver abaixo)
```

Rodando no computador, nada é instalado, nenhum hook é registrado, nenhuma conexão externa
é aberta. O servidor só escuta em `127.0.0.1` e não grava nada fora desta pasta. (A demo
online só baixa a própria página e o Python do navegador, do CDN do Pyodide.)

---

## O que a demo mostra (quatro passos)

1. **Sanitização em camadas** — `infra → PII → valor-com-contexto → nome por sinais → portão
   fail-closed`. O diferencial é a **camada de nome**: decide por **sinais**, não por
   dicionário cego — redige nome **mesmo fora do elenco** quando há sinal forte de pessoa
   (*gerente de palco Mariana*, *Camila aprova*, *a cliente se chama Dalva*), redige o nome
   **por inteiro** (com sobrenome), e trata **homógrafos**
   (*a Vitória* pessoa redige; *em Vitória* cidade e *uma vitória* palavra ficam). Um
   **valor em R$** de política (*acima de R$ 500*) é **preservado** (constante da regra);
   pagamento avulso (*paguei R$ 47*) é redigido. É heurística: o que ela não reconhece
   aparece na prévia para você corrigir antes de guardar (limites em `docs/PRIVACIDADE.md`).
2. **Captura → revisão humana** — use uma conversa de exemplo ou **cole a sua**. Candidatos
   são marcados por regra fixa (rótulo *Decisão:/Regra:* ou fala como *ficou combinado
   que…*); só **Decisão** e **Regra** viram conhecimento, e **só com aprovação humana** (ou
   você **descarta**). Antes de guardar, uma **prévia** mostra o **título** e cada **fala** já
   protegidos, editáveis, exatamente como serão gravados, o **destino** (conversa nova ou
   versão N de uma já guardada) e **quais** decisões vêm herdadas e com que texto. Editar
   dentro da prévia recalcula tudo isso — inclusive a fala editada já protegida — antes do
   clique; nada é gravado sem você conferir.
   Se o candidato trata do mesmo assunto de uma regra **vigente**, a revisão avisa; aprovar
   como substituição manda a antiga para o **histórico** (fora da busca). Continuar a
   conversa não desfaz uma aprovação.
3. **Recall ativo (memória por mensagem)** — a cada frase o sistema pergunta "há algo no
   cofre sobre isto?". Tema de domínio traz a memória certa (**só metadados**); conversa
   genérica cai em **silêncio**. O separador tema×conversa é uma **stopword list** + uma
   rede por frequência + piso de 2 termos. A busca é **léxica e por mensagem**: paráfrase
   com vocabulário novo pode não achar, e conversa pessoal com as mesmas palavras de uma
   regra pode trazê-la. No cartão da busca, o corpo da nota só é carregado
   quando você a abre (o painel Cofre, que é o próprio acervo, mostra as notas inteiras).
4. **Cofre de conhecimento** — notas curadas com **estado** (consolidado, candidato ou
   superada) e **fonte** (conversa, versão, turno).

---

## Números medidos (reprodutíveis)

```bash
python3 avaliacao/avaliar.py               # lavanderia fictícia (conjunto de desenvolvimento)
python3 avaliacao/avaliar.py reservados    # pet shop fictício (conjunto reservado)
python3 avaliacao/avaliar.py casuais       # conversa pessoal com palavras do trabalho (reservado)
```

Dois domínios que a demo **não** usa, com regras, perguntas, conversa casual e frases para
proteger, escritos **antes** das correções e congelados no commit `9aa5107`. O script passa
pelo mesmo caminho da página (captura → aprovação sem editar → busca). Os números saem
como saírem — inclusive os zeros dos limites declarados.

| Medida | Lavanderia (desenvolvimento) | Pet shop (reservado) |
|---|---|---|
| Pergunta sobre uma regra aprovada: a regra certa vem em 1º | 27/30 (90%) | 16/16 (100%) |
| … a regra certa vem entre os achados | 28/30 (93%) | 16/16 (100%) |
| Conversa casual fica em silêncio | 25/25 (100%) | 15/15 (100%) |
| Mesma pergunta: silêncio antes de aprovar, regra depois | 27/30 (90%) | 16/16 (100%) |
| Regra aprovada sem editar fica igual ao texto proposto | 10/10 (100%) | 8/8 (100%) |
| Paráfrase com vocabulário distante (limite declarado) | 0/10 (0%) | 0/4 (0%) |
| Proteção · nome com sinal | 12/12 (100%) | 6/6 (100%) |
| Proteção · nome sem sinal (limite declarado) | 0/4 (0%) | 0/2 (0%) |
| Proteção · lugar e palavra comum (não esconder) | 5/5 (100%) | 2/2 (100%) |
| Proteção · valor de regra (manter) | 4/4 (100%) | 2/2 (100%) |
| Proteção · pagamento (esconder) | 2/2 (100%) | 1/1 (100%) |
| Proteção · documento e contato | 8/8 (100%) | 4/4 (100%) |
| Proteção · infraestrutura | 2/2 (100%) | — |

**Conversa pessoal que usa palavras do trabalho** (*minha irmã comprou um telefone novo*, *a
fila da padaria*, *a reunião de condomínio aprovou a pintura*), com **todas** as regras das
conversas de exemplo aprovadas — o cenário mais propenso a ruído: a memória fica em silêncio
em **30/30 (100%)**. Esse conjunto foi escrito e congelado no commit `0e6de61` **antes** do
ajuste que ele mede (marcas de vida pessoal — *minha mãe*, *no mercado*, *fim de semana* —
pedem um termo a mais em comum para a busca disparar); antes do ajuste, dava 28/30. Um segundo
conjunto, de **lazer** (*novela*, *filme*, *jogo*, *show* com palavras do trabalho), foi
congelado no commit `2af290d` antes do ajuste seguinte (lazer que não é ramo de negócio —
*novela*, *videogame*, *assisti a um filme* — também pede um termo a mais; *demais* e
*bastante* deixaram de contar como assunto): dava 29/30 e agora dá **30/30 (100%)**. A frase
que disparava (*assisti a um filme… aprovação do sócio*) orientou parte do ajuste, então esse
30/30 não é cego. Os ajustes nasceram de listas de revisões independentes; nelas, *vi um
anúncio pago de curso de inglês* ainda traz a ideia candidata do anúncio (*IDEIA-002*, que
ninguém aprovou). E numa amostra inédita de um revisor, montada de propósito com as palavras
das regras (*no meu videogame, a compra de uma ilha depende da aprovação do sócio*, *a
etiqueta azul no álbum de slides da infância*), 4 de 8 frases pessoais trouxeram uma
referência. O silêncio em conversa pessoal é medido, não garantido: quanto mais a frase
repete as palavras de uma regra, mais provável é a referência aparecer.

Antes das correções de 28/11 (commit `32aadca`), o conjunto reservado dava 15/16 (94%)
nas perguntas, 5/6 nos nomes com sinal e 1/2 nos valores de regra. As correções seguintes
vieram da lavanderia e de uma revisão independente (radicais das palavras, preço de tabela,
uma lista maior de profissões) — mas eu vi a linha de base do reservado antes de fazê-las,
e a lista de profissões inclui *veterinário*, palavra de um caso dele. Então o reservado
**não é mais cego**: um conjunto inédito, escrito por outra pessoa, seria a medida
definitiva. Na lavanderia, duas perguntas ficam em silêncio — uma pede sinônimo (*úmido ×
seco*), a outra tem duas regras possíveis (*tênis × máquina*) — e em *roupa abandonada* a
regra certa aparece, mas não em 1º. Nenhuma pergunta traz só a regra errada. A proteção é
medida frase a frase (`scrub`); a busca, pelo mesmo caminho da página, sem cliques.

---

## Limites conhecidos (ditos de propósito)

- **Proteção de nomes é heurística, sem IA.** Reconhece nome com algum sinal de pessoa (cargo,
  verbo, "se chama", vocativo, aposição); um nome **sem nenhum sinal** pode passar. Por isso a
  captura mostra uma **prévia** do título e das falas protegidos antes de gravar qualquer
  coisa — se você não corrigir ali, o nome é gravado.
- **Busca por palavras, mensagem a mensagem.** Uma paráfrase com vocabulário bem diferente da
  regra pode não achar; perguntas de continuação (*"e qual era a cor mesmo?"*, *"e quantas
  escutas mesmo?"*) usam o assunto da pergunta anterior — a palavra nova precisa estar na mesma
  regra; ainda assim, uma retomada casual com palavra do trabalho pode trazer uma regra (*"E
  o anúncio da TV, qual era mesmo?"* logo depois de falar de leads traz a do anúncio). E o
  contrário também vale: uma conversa pessoal que repete as palavras de uma regra (*no meu
  videogame, a compra de uma ilha depende da aprovação do sócio*) traz a referência — a busca
  não entende que o assunto é um jogo. Marcas de vida pessoal e de lazer pedem um termo a mais
  em comum, o que reduz, mas não elimina, esse ruído.
- **Propostas por regra fixa.** Viram candidatas as linhas com *Decisão:/Regra:* e frases como
  *"ficou combinado que…"*, *"a regra é…"*, *"decidimos…"*. Outras formas pedem o rótulo.
- **Demo:** dados fictícios, aprovação sem login, um usuário por navegador (várias abas do mesmo
  navegador ficam sincronizadas; nenhuma grava por cima da outra).

## Estrutura

```
sinapse/
  sanitize.py   camadas infra/PII/nome-homógrafo + portão fail-closed
  capture.py    captura → sugestão determinística → revisão humana → notas
  recall.py     recall por mensagem com separador tema × conversa
  vault.py      carregador do cofre-demo (notas semente)
  api.py        rotas da demo (as mesmas no servidor local e no navegador)
server.py       servidor HTTP local (só 127.0.0.1)
web/            interface (index.html, style.css, app.js, manifesto.json)
fixtures/       conversas fictícias para capturar
vault_demo/     notas semente fictícias (estado/fonte/data)
tests/          testes (stdlib unittest)
avaliacao/      conjuntos fictícios congelados + avaliar.py (números do README)
demo.py         arco completo no terminal
docs/           arquitetura, privacidade, escopo, origem, roteiro
```

---

## Privacidade

Toda a sanitização roda **em memória**. O **mapa reverso de pseudônimo**
(`[PESSOA#1] → nome original`) nunca sai do processo e nunca é gravado. A demo usa
apenas dados inventados. Ver [`docs/PRIVACIDADE.md`](docs/PRIVACIDADE.md).

## Licença

MIT — ver [`LICENSE`](LICENSE). Código original, de autoria do período do evento; ver
[`docs/ORIGEM.md`](docs/ORIGEM.md).
