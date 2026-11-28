# Privacidade — Sinapse Z (demo)

## Princípios

1. **Dados fictícios.** A demo usa a empresa inventada *TecnoFácil* e nomes/documentos
   inventados. Nenhum dado pessoal real aparece (regra 6.9 do Hack Brasil).
2. **Sanitização antes de guardar, e prévia antes da primeira gravação.** Toda mensagem
   passa por `sanitize.scrub` antes de qualquer armazenamento. Na interface, capturar mostra
   primeiro uma **prévia** do **título** e de **cada fala** já protegidos (`/api/preview`,
   que não grava nada); a pessoa confere, pode editar o que escapou, e só então clica em
   *Guardar na memória*. É gravado **exatamente** o que está nos campos da prévia (de novo
   sanitizado); mudar a conversa de origem depois de abrir a prévia a **invalida** e pede
   nova conferência. Assim, o que a heurística não reconhecer é visto por um humano
   **antes** de chegar ao armazenamento. O texto de aprovação também passa pela proteção, e
   o cartão aprovado mostra o texto **como foi gravado**.
3. **Mapa reverso nunca sai.** O mapa `[PESSOA#1] → nome original` existe só em memória,
   para o antes/depois, e é descartado ao fim do pedido. **Nunca** é gravado nem enviado
   (`server.py` remove o campo antes de responder a `/api/sanitize`). Numa captura, um mapa
   só é compartilhado entre as mensagens da **mesma conversa** — a mesma pessoa mantém o
   mesmo marcador em todos os turnos, pessoas diferentes recebem marcadores diferentes — e
   é descartado ao fim da captura.
4. **Portão fail-closed, obedecido no fluxo.** Se, após sanitizar, sobrar resíduo (e-mail,
   IP, CPF, URL ou número longo cru) **ou** houver nome ambíguo retido, o resultado é
   **bloqueado**. `capture()` e `review()` **respeitam** esse bloqueio de ponta a ponta:
   mensagem, título e texto de aprovação retidos **não** geram conteúdo liberado nem
   conhecimento aprovado, **nenhum** estado é alterado parcialmente (fonte/versão/evento), e
   o erro cita só a **categoria** e o **local** — nunca o conteúdo ou o mapa reverso.
5. **Metadados crus descartados.** `cwd`, arquivo, host e usuário da conversa não entram
   no acervo.
6. **Recall só metadados.** O bloco 🧠 e a resposta de `/api/recall` trazem classe, título,
   data, fonte, termos e um `id` — **não** o conteúdo. O conteúdo só sai de `/api/note`
   quando o leitor abre a nota.

## O que a sanitização cobre

- **Infra:** URL, IPv4, caminho de arquivo (Unix/Windows/`~`), MAC, segredo rotulado.
- **PII:** endereço (logradouro + número + complemento: *Rua das Argilas, 47, sala 9*),
  CEP, CPF, CNPJ, número de processo (CNJ), telefone, e-mail, cartão (16 díg.), IMEI, valor
  em reais (com contexto — ver abaixo), recibo, ID de recurso longo.
- **Nome próprio:** por **sinais**, **não** por dicionário cego. Um nome Titlecase é
  redigido quando há sinal forte de pessoa, **mesmo fora das listas do elenco**: papel antes
  (*atendente Vitória*, *gerente Mariana*), verbo de fala/ação depois (*Vitória pediu*,
  *Camila aprova*), companhia (*com Vitória*), aposição (*Vitória, a atendente*) ou
  **construção de nome** (*a cliente se chama Dalva*, *o nome completo da cliente é X*,
  *Nome: X*) e **vocativo** (*Obrigado, João*; *Bom dia, Rita*). O papel pode ser **composto** (*gerente de palco Mirela*). O nome é redigido
  **por inteiro** — nome, partículas e sobrenome (*Celina Figueiral*, *Maria da Silva*)
  viram um só marcador; o sobrenome não fica exposto. Trata **homógrafo**
  (pessoa × cidade × palavra): preposição de lugar preserva a cidade (*em Vitória*); artigo
  isolado (*a Vitória*) é ambíguo e, na dúvida, **retém**. Os sinais **não atravessam
  fronteira de frase**, e a **aposição não conta** quando o papel é seguido de outro nome
  (*Em Vitória, a gerente Cássia* → a cidade fica; a Cássia é que é redigida). A
  sanitização é **idempotente**: aprovar o texto proposto sem editar não muda nada.
- **Valor com contexto (decisão de produto):** um valor em R$ dentro de uma **política
  operacional** (*acima de / até / limite / alçada…*) é uma **constante de regra** e é
  **preservado** — senão a memória fica inútil (*"aprovação acima de [VALOR]"* não decide
  nada). Um valor **avulso** (pagamento) continua **redigido**. A dica de limite só vale
  no trecho **entre o valor anterior (ou o início da frase) e este valor**, e perde para um
  **verbo de pagamento no passado** (*paguei, gastei, recebi…*): em *"Limite: R$ 920, mas
  paguei R$ 47"* o limite fica e o pagamento é redigido. Responde a *"como diferenciar
  pagamento particular de limite da regra?"*.

## Limite honesto

A camada de nome é **heurística**, e erra **para o lado de reter** (fail-closed):
- **Over-redaction aceita:** um nome Titlecase com sinal forte é tratado como pessoa mesmo
  quando é uma **empresa** (*Google avisou* → `[PESSOA]`) — a demo colapsa pessoa/empresa
  num só rótulo; é o lado seguro.
- **Sigla ALL-CAPS** (CPF, PIX, IP) **não** é tratada como nome, e um nome Titlecase **sem
  sinal** (p. ex. *Fechar o caixa. Rosimar Tavela.*, ou num título como *Planejamento —
  Rosimar Tavela*) **pode passar** — por isso a **prévia** (título e falas) é o backstop
  humano antes da primeira gravação, e o **portão** retém o homógrafo ambíguo.
- **O que é gravado na captura é o texto JÁ sanitizado**, não o bruto — há teste que lê o
  arquivo de estado logo após a captura, antes de qualquer aprovação. Mas a cobertura é só
  tão boa quanto a heurística: um nome Titlecase **sem nenhum sinal** (ex.: *Rosimar
  Tavela* sozinho no fim de uma fala) ou um valor sem verbo de pagamento perto de uma
  palavra de limite pode escapar; se a pessoa **não** corrigir na prévia, ele é gravado
  sanitizado-porém-incompleto no *estado* (e no arquivo, se `--state`). O portão barra o que
  deixa resíduo estruturado ou homógrafo ambíguo; o resto depende da **revisão humana na
  prévia**. Por isso "guardar sem vazar" é uma propriedade **do que o detector cobre mais o
  que a pessoa confere**, não uma garantia universal — e as construções cobertas estão
  listadas acima.
- Não há **NER** nem dependência externa: é regra + léxico, auditável e sem custo.
