# Privacidade — Sinapse Z (demo)

## Princípios

1. **Dados fictícios.** A demo usa a empresa inventada *TecnoFácil* e nomes/documentos
   inventados. Nenhum dado pessoal real aparece (regra 6.9 do Hack Brasil).
2. **Sanitização antes de guardar.** Toda mensagem passa por `sanitize.scrub` antes de
   qualquer armazenamento: infra → PII → nome por homógrafo → portão fail-closed.
3. **Mapa reverso nunca sai.** O mapa `[PESSOA#1] → nome original` existe só em memória,
   para o antes/depois, e é descartado ao fim do pedido. **Nunca** é gravado nem enviado
   (`server.py` remove o campo antes de responder a `/api/sanitize`).
4. **Portão fail-closed, obedecido no fluxo.** Se, após sanitizar, sobrar resíduo (e-mail,
   IP, CPF, URL ou número longo cru) **ou** houver nome ambíguo retido, o resultado é
   **bloqueado**. `capture()` e `review()` **respeitam** esse bloqueio de ponta a ponta:
   mensagem, título e texto de aprovação retidos **não** geram conteúdo liberado nem
   conhecimento aprovado, **nenhum** estado é alterado parcialmente (fonte/versão/evento), e
   o erro cita só a **categoria** e o **local** — nunca o conteúdo ou o mapa reverso.
5. **Metadados crus descartados.** `cwd`, arquivo, host e usuário da conversa não entram
   no acervo.
6. **Recall só metadados.** O bloco 🧠 mostra classe/título/data/termos — **nunca** o
   conteúdo da nota.

## O que a sanitização cobre

- **Infra:** URL, IPv4, caminho de arquivo (Unix/Windows/`~`), MAC, segredo rotulado.
- **PII:** CPF, CNPJ, número de processo (CNJ), telefone, e-mail, cartão (16 díg.), IMEI,
  valor em reais, recibo, ID de recurso longo.
- **Nome próprio:** por **sinais**, **não** por dicionário cego. Um nome Titlecase é
  redigido quando há sinal forte de pessoa, **mesmo fora das listas do elenco**: papel antes
  (*atendente Vitória*, *gerente Mariana*), verbo de fala/ação depois (*Vitória pediu*,
  *Camila aprova*), companhia (*com Vitória*), aposição (*Vitória, a atendente*) ou
  **construção de nome** (*a cliente se chama Dalva*, *o nome é X*). Trata **homógrafo**
  (pessoa × cidade × palavra): preposição de lugar preserva a cidade (*em Vitória*); artigo
  isolado (*a Vitória*) é ambíguo e, na dúvida, **retém**. Os sinais **não atravessam
  fronteira de frase**, e a **aposição não conta** quando o papel é seguido de outro nome
  (*Em Vitória, a gerente Cássia* → a cidade fica; a Cássia é que é redigida).
- **Valor com contexto (decisão de produto):** um valor em R$ dentro de uma **política
  operacional** (*acima de / até / limite / alçada…*) é uma **constante de regra** e é
  **preservado** — senão a memória fica inútil (*"aprovação acima de [VALOR]"* não decide
  nada). Um valor **avulso** (pagamento) continua **redigido**. A dica de limite vale **só
  dentro da mesma frase**: em *"Limite: R$ 760. Paguei R$ 83."* o limite fica e o pagamento
  é redigido. Responde a *"como diferenciar pagamento particular de limite da regra?"*.

## Limite honesto

A camada de nome é **heurística**, e erra **para o lado de reter** (fail-closed):
- **Over-redaction aceita:** um nome Titlecase com sinal forte é tratado como pessoa mesmo
  quando é uma **empresa** (*Google avisou* → `[PESSOA]`) — a demo colapsa pessoa/empresa
  num só rótulo; é o lado seguro.
- **Sigla ALL-CAPS** (CPF, PIX, IP) **não** é tratada como nome, e um nome Titlecase **sem
  sinal** (p. ex. *Obrigado João*) **pode passar** — por isso a **revisão humana** é o
  backstop final antes de qualquer nota, e o **portão** retém o homógrafo ambíguo.
- **O que é gravado na captura é o texto JÁ sanitizado**, não o bruto. Mas a cobertura é só
  tão boa quanto a heurística: um nome Titlecase **sem nenhum sinal** que escape é gravado
  sanitizado-porém-incompleto no *estado* (e no arquivo, se `--state`). O portão barra o que
  deixa resíduo estruturado ou homógrafo ambíguo; o resto depende da **revisão humana antes
  do cofre**. Por isso "guardar sem vazar" é uma propriedade **do que o detector cobre**, não
  uma garantia universal — e as construções cobertas estão listadas acima.
- Não há **NER** nem dependência externa: é regra + léxico, auditável e sem custo.
