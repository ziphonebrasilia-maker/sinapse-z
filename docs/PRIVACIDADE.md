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
   o cartão aprovado mostra o texto **como foi gravado**. Uma fala ou título editado dentro da
   prévia aparece, **antes** do clique, já protegido ("será gravado assim").
3. **Mapa reverso nunca sai.** O mapa `[PESSOA#1] → nome original` existe só em memória,
   para o antes/depois, e é descartado ao fim do pedido. **Nunca** é gravado nem enviado
   (`sinapse/api.py` remove o campo antes de responder a `/api/sanitize`). Numa captura, um mapa
   só é compartilhado entre as mensagens da **mesma conversa** — a mesma pessoa mantém o
   mesmo marcador em todos os turnos, pessoas diferentes recebem marcadores diferentes — e
   é descartado ao fim da captura. Um nome reconhecido como pessoa em qualquer turno é
   protegido em **todos** os turnos e no título (também só o primeiro nome, depois de
   *Joana Prado*).
4. **Portão fail-closed, obedecido no fluxo.** Se, após sanitizar, sobrar resíduo (e-mail,
   IP, CPF, URL ou número longo cru) **ou** houver nome ambíguo retido, o resultado é
   **bloqueado**. `capture()` e `review()` **respeitam** esse bloqueio de ponta a ponta:
   mensagem, título e texto de aprovação retidos **não** geram conteúdo liberado nem
   conhecimento aprovado, **nenhum** estado é alterado parcialmente (fonte/versão/evento), e
   o erro cita só a **categoria** e o **local** (o turno) — nunca o conteúdo ou o mapa
   reverso. Na **prévia**, o trecho retido não impede a conferência: a tela aponta o turno
   para a pessoa corrigir, e só depois disso algo pode ser guardado.
5. **Metadados crus descartados.** `cwd`, arquivo, host e usuário da conversa não entram
   no acervo.
6. **Recall só metadados.** O bloco 🧠 e a resposta de `/api/recall` trazem classe, título,
   data, fonte, termos e um `id` — **não** o conteúdo. O conteúdo só sai de `/api/note`
   quando o leitor abre a nota.

## O que a sanitização cobre

- **Infra:** URL (também sem `https://`: *www.site.com*, *dominio.com.br/caminho*), IPv4
  (não confunde *versão 1.2.3.4*), caminho de arquivo (Unix/Windows/`~`), MAC, segredo
  rotulado (*senha: X*, *senha do cofre: 4321*, *token: …*) ou falado (*a senha é Tecno2026*,
  *a senha nova é abc123*, *o PIN 4321* — o valor precisa ter dígito).
- **PII:** endereço (logradouro + nome + número + complemento: *Rua das Argilas, 47, sala
  9*; e o formato de Brasília: *SQN 312 Bloco C apto 204*), CEP (com ou sem hífen, se
  rotulado), CPF (com pontos, espaços ou barra), RG (também *Identidade 2345678*), CNPJ,
  número de processo (CNJ), telefone (com DDD, com o 9 separado ou celular sem DDD; com
  rótulo — *celular*, *fone*, *whats*, *contato* — em qualquer formato: *99888 7777*,
  *61.99888.7777*), e-mail, cartão (16 díg., com ou sem espaços), IMEI,
  valor (*R$ 47*, *47 reais* — com contexto, ver abaixo), recibo, ID de recurso longo.
  *Rua*, *praça* ou *largo* sem nome próprio depois (*na mesma rua até 3 km*) não são
  endereço.
- **Nome próprio:** por **sinais**, **não** por dicionário cego. Um nome Titlecase é
  redigido quando há sinal forte de pessoa, **mesmo fora das listas do elenco**: papel ou
  profissão antes (*atendente Vitória*, *o veterinário Otávio*, *Cliente: Joana*),
  tratamento (*Sr. Pedro*, *Dra. Fernanda*), verbo de fala/ação depois, mesmo com até dois
  advérbios no meio (*Vitória pediu*, *a Joana também não aprovou*), companhia (*com Vitória*,
  *com a Joana*), atributo pessoal (*o salário da Joana*, *o telefone do Marcos*), aposição
  (*Vitória, a atendente*; *Celina, nossa atendente*; *Heloísa, atendente da tarde*),
  **construção de nome** (*a cliente se chama Dalva*,
  *o nome completo da cliente é X*, *Nome completo: X*), **vocativo** (*Obrigado, João*;
  *Bom dia, Rita*) e **coordenação** com outro nome (*Joana e Carla pediram*, *Joana, Carla e
  Bia pediram* — o nome inteiro, não só o sobrenome). O papel pode ser **composto** (*gerente
  de palco Mirela*); a lista de papéis cobre profissões comuns de pequeno negócio e de casa
  (*fornecedora*, *diarista*, *nutricionista*, *síndico*…). Sobrenome com apóstrofo (*D'Ávila*)
  e nome com hífen (*Ana-Lúcia*) entram no mesmo marcador. Um nome reconhecido em qualquer
  turno também sai quando aparece **em minúsculas** em outro (*a joana prado volta amanhã*).
  Capitais, estados e cidades muito citadas (*Brasília recebe a feira*) nunca viram pessoa;
  *para a Serra* é lugar. Setores e pronomes no começo da frase
  (*Financeiro aprova*, *Estoque confere*, *Ele pediu*, *Quem atendeu*) **não** viram
  pessoa. O nome é redigido
  **por inteiro** — nome, partículas e sobrenome (*Celina Figueiral*, *Maria da Silva*)
  viram um só marcador; o sobrenome não fica exposto. Trata **homógrafo**
  (pessoa × cidade × palavra): preposição de lugar preserva a cidade (*em Vitória*); artigo
  isolado (*a Vitória*) é ambíguo e, na dúvida, **retém**. Os sinais **não atravessam
  fronteira de frase**, e a **aposição não conta** quando o papel é seguido de outro nome
  (*Em Vitória, a gerente Cássia* → a cidade fica; a Cássia é que é redigida). A
  sanitização é **idempotente**: sanitizar de novo um texto já sanitizado dá o mesmo texto
  (testado sobre todas as frases da demo e dos conjuntos de avaliação), então o que a
  prévia mostra é o que fica gravado.
- **Valor com contexto (decisão de produto):** um valor em R$ dentro de uma **política
  operacional** (*acima de / até / limite / alçada…*), um **preço de tabela** (*a bainha
  custa R$ 25*) ou uma **garantia ou penalidade** fixada pela regra (*exige caução de R$ 180*,
  *multa de R$ 20 por atraso*) é uma **constante de regra** e é
  **preservado** — senão a memória fica inútil (*"aprovação acima de [VALOR]"* não decide
  nada). Um valor **avulso** (pagamento) continua **redigido**. A dica de limite só vale
  no trecho **entre o valor anterior (ou o início da frase) e este valor** (até 12 palavras),
  e perde para um **verbo de pagamento no passado ou de dívida** (*paguei, gastei, recebi,
  devia…*): em *"Limite: R$ 920, mas paguei R$ 47"* o limite fica e o pagamento é redigido.
  Depois do valor, só a construção **explícita** conta (*R$ 500 é o limite*, *de R$ 300 para
  cima*, *R$ 200 ou mais*) — *"Fiz um pix de R$ 47 até as 18h"* e *"Eu pago R$ 1.200 de
  aluguel até o dia 10"* continuam pagamento. Na dúvida, esconde: em *"como paguei a diarista,
  o teto fica em R$ 300"* o verbo de pagamento na mesma frase vence e o 300 é redigido (a
  prévia mostra; a pessoa pode reescrever a regra sem o pagamento). O pagamento **já feito**
  também vence quando vem **depois** do valor ou na **voz passiva**, na mesma oração: *"a
  caução de R$ 57 foi paga ontem por mim"*, *"já está paga"*, *"a multa de R$ 20 eu paguei"*,
  *"a caução de R$ 57, paga ontem"*, *"fizemos o pagamento da caução de R$ 57"*, e uma lista
  de itens pagos (*"a caução de R$ 57 e a multa de R$ 20 foram pagas"*). A regra com
  particípio fica: *"é paga na retirada"*, *"deve ser paga"*, *"será cobrada de quem
  atrasar"* (presente, futuro ou dever, sem *foi*). Um pagamento em **outra oração** não
  desfaz a regra: em *"Limite de R$ 150 por peça, mas ontem gastei R$ 62"* o 150 fica.
  Responde a *"como diferenciar pagamento particular de limite da regra?"*.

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
