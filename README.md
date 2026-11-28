# Sinapse Z — demo

> **Penso, guardo, depois existo.**
> Um segundo cérebro pessoal: captura conversas de trabalho, **sanitiza** o que é
> sensível, deixa um humano **aprovar** o que vira conhecimento, e **devolve** essa
> memória durante novas conversas — sem ruído.

Demonstração para o **Hack Brasil**. Código original, **stdlib pura** (Python 3.9+),
**100% local**, **dados fictícios** (empresa fictícia *TecnoFácil*), **sem modelo de
linguagem no laço** e **sem nenhum dado pessoal real**.

---

## Demo online

**[Abrir a demo](https://ziphonebrasilia-maker.github.io/sinapse-z/)** — roda o mesmo código
Python **dentro do seu navegador** (Pyodide): nada do que você digita é enviado a um servidor.
As aprovações ficam só neste navegador (há um botão para apagar). Leva alguns segundos na
primeira vez.

## Rodar no seu computador

```bash
python3 server.py          # abre http://127.0.0.1:8770  (interface web, só memória)
python3 server.py --state estado.json   # idem, com as aprovações sobrevivendo ao reinício
python3 demo.py            # roda o arco completo no terminal (sem navegador)
python3 -m unittest discover -s tests -v    # 99 testes
```

Nada é instalado, nenhum hook é registrado, nenhuma conexão externa é aberta.
O servidor só escuta em `127.0.0.1` e não grava nada fora desta pasta.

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
   protegidos, editáveis, exatamente como serão gravados: nada é gravado sem você conferir
   (mudar a conversa depois de abrir a prévia a invalida).
   Se o candidato trata do mesmo assunto de uma regra **vigente**, a revisão avisa; aprovar
   como substituição manda a antiga para o **histórico** (fora da busca). Continuar a
   conversa não desfaz uma aprovação.
3. **Recall ativo (memória por mensagem)** — a cada frase o sistema pergunta "há algo no
   cofre sobre isto?". Tema de domínio traz a memória certa (**só metadados**); conversa
   genérica cai em **silêncio**. O separador tema×conversa é uma **stopword list** + uma
   rede por frequência + piso de 2 termos. A busca é **léxica e por mensagem** (paráfrase
   com vocabulário novo pode não achar). No cartão da busca, o corpo da nota só é carregado
   quando você a abre (o painel Cofre, que é o próprio acervo, mostra as notas inteiras).
4. **Cofre de conhecimento** — notas curadas com **estado** (consolidado, candidato ou
   superada) e **fonte** (conversa, versão, turno).

---

## Limites conhecidos (ditos de propósito)

- **Proteção de nomes é heurística, sem IA.** Reconhece nome com algum sinal de pessoa (cargo,
  verbo, "se chama", vocativo, aposição); um nome **sem nenhum sinal** pode passar. Por isso a
  captura mostra uma **prévia** do título e das falas protegidos antes de gravar qualquer
  coisa — se você não corrigir ali, o nome é gravado.
- **Busca por palavras, mensagem a mensagem.** Uma paráfrase com vocabulário bem diferente da
  regra pode não achar; perguntas de continuação (*"e qual era a cor mesmo?"*) usam o assunto
  da pergunta anterior.
- **Propostas por regra fixa.** Viram candidatas as linhas com *Decisão:/Regra:* e frases como
  *"ficou combinado que…"*, *"a regra é…"*, *"decidimos…"*. Outras formas pedem o rótulo.
- **Demo:** dados fictícios, aprovação sem login, um usuário por navegador.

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
