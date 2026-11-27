# Sinapse Z — demo

> **Penso, guardo, depois existo.**
> Um segundo cérebro pessoal: captura conversas de trabalho, **sanitiza** o que é
> sensível, deixa um humano **aprovar** o que vira conhecimento, e **devolve** essa
> memória durante novas conversas — sem ruído.

Demonstração para o **Hack Brasil**. Código original, **stdlib pura** (Python 3.9+),
**100% local**, **dados fictícios** (empresa fictícia *TecnoFácil*), **sem modelo de
linguagem no laço** e **sem nenhum dado pessoal real**.

---

## Rodar

```bash
python3 server.py          # abre http://127.0.0.1:8770  (interface web)
python3 demo.py            # roda o arco completo no terminal (sem navegador)
python3 -m unittest discover -s tests -v    # 53 testes
```

Nada é instalado, nenhum hook é registrado, nenhuma conexão externa é aberta.
O servidor só escuta em `127.0.0.1` e não grava nada fora desta pasta.

---

## O que a demo mostra (quatro passos)

1. **Sanitização em camadas** — `infra → PII → valor-com-contexto → nome por sinais → portão
   fail-closed`. O diferencial é a **camada de nome**: decide por **sinais**, não por
   dicionário cego — redige nome **mesmo fora do elenco** quando há sinal forte de pessoa
   (*gerente Mariana*, *Camila aprova*, *Vitória, a atendente*), e trata **homógrafos**
   (*a Vitória* pessoa redige; *em Vitória* cidade e *uma vitória* palavra ficam). Um
   **valor em R$** de política (*acima de R$ 500*) é **preservado** (constante da regra);
   pagamento avulso é redigido.
2. **Captura → revisão humana** — candidatos são marcados de forma determinística; só
   **Decisão** e **Regra** viram conhecimento, e **só com aprovação humana**.
3. **Recall ativo (memória por mensagem)** — a cada frase o sistema pergunta "há algo no
   cofre sobre isto?". Tema de domínio traz a memória certa (**só metadados**); conversa
   genérica cai em **silêncio**. O separador tema×conversa é uma **stopword list** + uma
   rede por frequência + piso de 2 termos.
4. **Cofre de conhecimento** — notas curadas com **estado** (consolidado/candidato) e
   **fonte**.

---

## Estrutura

```
sinapse/
  sanitize.py   camadas infra/PII/nome-homógrafo + portão fail-closed
  capture.py    captura → sugestão determinística → revisão humana → notas
  recall.py     recall por mensagem com separador tema × conversa
  vault.py      carregador do cofre-demo (notas semente)
server.py       servidor HTTP local + API (só 127.0.0.1)
web/            interface (index.html, style.css, app.js)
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
