# Arquitetura — Sinapse Z (demo)

Fluxo: **captura → sanitização → sugestão → revisão humana → conhecimento → recall**.
Tudo síncrono, em memória, stdlib pura.

```
conversa fictícia ──► capture.Store.capture()
                         │  sanitize.scrub() em cada mensagem
                         │     1. infra  (URL, IP, caminho, MAC, segredo)
                         │     2. PII     (CPF, CNPJ, processo, tel, e-mail, cartão,
                         │                 IMEI, recibo, ID longo)
                         │     2b. valor   (avulso → redige; em política → preserva)
                         │     3. nome    (próprio por sinais; fora do elenco; homógrafo-ciente)
                         │     4. portão  (fail-closed: resíduo → retém)
                         ▼
                   sugestões determinísticas (linhas Decisão/Regra/Pendência/Ideia,
                   só de turnos do humano — resposta da IA nunca vira decisão)
                         ▼
                   review()  ── portão humano: só Decisão/Regra, só versão atual
                         ▼
                   notes()  ── conhecimento com estado/fonte/data
                         ▼
   nova mensagem ──► recall.consultar(prompt, cofre)
                         │  termos de conteúdo (stopword list + stem leve)
                         │  backstop por frequência (df) + piso de 2 termos
                         ▼
                   bloco 🧠 (só metadados) ou silêncio
```

## Componentes

| Arquivo | Papel | Nota |
|---|---|---|
| `sinapse/sanitize.py` | 3 camadas + portão | mapa reverso só em memória |
| `sinapse/capture.py` | Store: captura, sugestão, revisão, notas | estado com lock, atômico |
| `sinapse/recall.py` | recall por mensagem, separador tema×conversa | stopword + df + piso 2 |
| `sinapse/vault.py` | carregador do cofre-demo | frontmatter simples |
| `sinapse/api.py` | todas as rotas da demo | o MESMO código atende o servidor local e o navegador |
| `server.py` | HTTP local que repassa para `api.py` | só 127.0.0.1, CSP, sem log de conteúdo |
| `web/` | interface (+ `manifesto.json`) | sem script inline; no modo publicado carrega o Python no navegador |

## Dois jeitos de rodar, um só código

- **Local:** `python3 server.py` (só 127.0.0.1) serve a página e as rotas por HTTP.
- **Publicado (GitHub Pages):** a página carrega o Python no próprio navegador (Pyodide),
  lê os módulos de `sinapse/` e o cofre-demo listados em `web/manifesto.json` e chama
  `Api.chamar_json` direto — **sem servidor**. Cada visitante tem a sua sessão; o estado
  aprovado fica no banco do próprio navegador (IndexedDB, com espelho no `localStorage`;
  botão para apagar). O que a pessoa digita não sai do navegador; a página só baixa arquivos
  estáticos e o Python da CDN.

## Decisões de projeto

- **Sem LLM no laço.** Sanitização e recall são determinísticos → auditáveis, sem custo,
  reproduzíveis. O modelo de linguagem é o interlocutor externo, fora da demo.
- **Humano no portão.** A marcação de candidatos é **determinística** (regex das linhas
  `Decisão:/Regra:/Pendência:/Ideia:` nos turnos do humano) — **não** há LLM sugerindo. A
  aprovação é explícita e humana; ideia/pendência não viram conhecimento.
- **Separador tema×conversa.** A stopword list é o discriminador (verbos/conversa ficam de
  fora; substantivo de domínio sobrevive); o `df` é rede que **só morde em escala**
  (`N ≥ df_min_n`) — numa base pequena ficaria quente demais e derrubaria termo legítimo ou
  uma base de 1 nota; o piso de 2 termos garante especificidade. Uma **tabela de sinônimos**
  explícita cruza perguntas equivalentes: a do domínio da demo (*cliente≈lead*) e uma do
  **dia a dia da operação** (papéis, ações, dinheiro, tempo, lugar, documentos), escrita com
  princípios fixados antes do ajuste — sem nomes de produtos de um ramo e sem palavras
  ambíguas (*caixa*, *buscar*, *pago*). Um **relato** (frase com 5+ palavras de assunto e sem
  "?") pede um termo a mais em comum e que ao menos metade das palavras de assunto esteja na
  regra: quem conta algo não está pedindo a regra; busca curta por palavras-chave não é
  relato. As duas mudanças foram ajustadas só com o conjunto de desenvolvimento de um autor
  alheio ao código e medidas no reservado dele, selado antes. Achado do projeto: `df`
  sozinho **não** separa.
- **Valor com contexto.** Valor em R$ (ou *47 reais*) dentro de política (*acima de/até/
  limite*) ou preço de tabela (*a bainha custa R$ 25*) é constante de regra e é
  **preservado**; valor avulso (pagamento, dívida) é redigido.
- **Persistência opcional.** `Store(path=…)` (ou `server.py --state`) faz o conhecimento
  aprovado **sobreviver ao reinício** (grava atômico a cada mutação). Sem `path`, roda só em
  memória (padrão da demo e dos testes).
- **Aprovação persiste entre versões.** Continuar a conversa (uma despedida) cria uma v2
  em que cada candidato já decidido **herda** a decisão (aprovado ou descartado, com
  *mantida da vN*) — o cartão não volta a "pendente" e a nota continua sendo a da aprovação
  **original** (`notes()` não recria nota para a cópia herdada). Exceção: se aquela regra
  foi **substituída**, o mesmo texto volta como proposta pendente — é assim que se volta a
  uma regra antiga (a decisão mais recente vale).
- **Conversa colada sem id derivado do texto.** A conversa que a pessoa cola é identificada
  pelo **título já protegido**: o mesmo título continua a mesma conversa (a prévia avisa
  *"guardar cria a versão N dela"*); título novo ganha um id **aleatório**. Nenhum id é
  calculado a partir do título bruto (que poderia conter um nome). Por isso dois títulos
  diferentes podem ficar **iguais depois da proteção** (*Visita da cliente Joana* e *… Carla*
  viram *Visita da cliente [PESSOA#1]*): a prévia avisa, antes de guardar, que o título
  colide com uma conversa já guardada e que, se for outra conversa, é preciso mudá-lo. Depois
  de guardar, o formulário passa a mostrar a conversa **como foi gravada** (título e falas já
  protegidos, com as correções feitas na prévia): continuar a conversa parte dela, e a
  versão seguinte não perde nenhuma correção. A conversa **de exemplo** é identificada por
  ela mesma (não pelo título): a prévia diz que mudar o título não cria outra conversa.
- **O destino que a tela mostra é o destino gravado.** Editar o título ou uma fala dentro
  da prévia **recalcula** a prévia: destino (conversa nova × versão N de uma já guardada,
  ou *já guardada exatamente assim*), título e falas como serão gravados (já protegidos),
  **quais** decisões vão para a revisão e quais vêm herdadas — com o texto aprovado que vale
  e a versão de origem — e trechos retidos. Se a pessoa clica antes de a
  tela refletir o texto atual, a página recalcula: se o destino, o título gravado ou as
  decisões herdadas (identidade e texto, não só a contagem) ou as falas protegidas mudaram,
  mostra e pede para conferir de novo; se nada do que a tela afirmava mudou, grava. E o
  servidor
  confere: a captura leva o destino e as decisões que a tela mostrou (`esperado_versoes`,
  `esperado_fonte`, `esperado_itens`) e, se o real for outro, **nada é gravado**.
- **Prévia = gravado.** Sanitizar de novo um texto já sanitizado dá o **mesmo** texto
  (idempotência, testada sobre todas as frases da demo e da avaliação); marcadores que já vêm
  da prévia são reservados (ninguém herda o número de outra pessoa); e a 1ª passada
  reconhece as pessoas da conversa inteira antes da 2ª aplicar — um nome reconhecido sai de
  **todos** os turnos e do título. Se algo editado na prévia for protegido ao gravar, a tela
  mostra como ficou.
- **Proposta por regra fixa, em dois formatos.** Linha com rótulo (`Decisão:`, `Regra:`…)
  ou frase que declara decisão tomada (*ficou combinado que…*, *a regra é…*, *decidimos…*).
  Hesitação e decisão em aberto (*talvez*, *precisamos decidir*, perguntas) ficam fora. Só
  turnos do humano. Em qualquer formato é só **proposta**: nada vira conhecimento sem aprovação.
- **Vigência.** Ao revisar, o servidor compara o candidato com as regras **vigentes**
  (`recall.conflitos`: termos de assunto em comum) e **alerta** o humano. A caixa de
  substituição só vem **pré-marcada** quando o texto **nomeia** o que está trocando
  (*substituindo o prazo de quatro dias*, *em vez da etiqueta amarela*, *no lugar do
  telefone*) e isso está na regra antiga (`recall.substituidas_sugeridas`). *Agora…* ou
  *passa a…* sozinhos só **perguntam**: por palavras, "bike infantil → adulta" (outro
  assunto) e "etiqueta amarela → azul" (outro valor) têm a mesma forma, então quem marca é a
  pessoa — o sistema nunca aposenta uma regra por palpite. Aprovar com `substitui=[id]` marca
  a antiga como **SUPERADA**: sai da busca, fica no cofre como histórico com *substituída
  por*. Persiste com `--state`. Um achado de uma busca **anterior**, aberto depois da troca,
  avisa que a regra foi substituída e mostra a que vale agora.
- **Prévia antes de gravar.** `/api/preview` devolve o título e o texto já sanitizados e os
  candidatos sem tocar no estado; a interface só chama `/api/capture` depois que a pessoa
  confere (e, se quiser, edita) o título e cada fala, e envia exatamente o que está nos
  campos da prévia. Mudar a conversa de origem depois de abrir a prévia a invalida.
- **Estado no navegador = uma transação por operação.** No modo publicado, a memória fica
  no **IndexedDB** do navegador. **Toda** chamada à API vira **uma** transação de escrita:
  ler a memória atual → aplicar no Python desta aba → gravar (sem lista de rotas para
  esquecer). O navegador roda essas transações **uma de cada vez, mesmo entre abas**, e cada
  uma enxerga tudo o que as anteriores gravaram — duas aprovações quase simultâneas em duas
  abas viram duas aprovações em sequência, e nenhuma aba grava uma cópia velha por cima da
  outra. Se a transação falhar, nada é gravado e o Python da aba volta à memória lida. O
  "Apagar os dados" também é uma transação (pede confirmação; se falhar, nada é apagado e a
  página não recarrega). O `localStorage` fica só como **espelho**, escrito **depois** que a
  transação grava: avisa as outras abas (evento `storage`) e deixa o estado legível para
  quem audita. Ao abrir, o espelho é refeito a partir do banco (uma recarga no meio de uma
  gravação que não aconteceu não deixa espelho adiantado), e o evento `storage` só vira o
  aviso *"outra aba mudou a memória"* (que marca a prévia aberta como desatualizada) se o
  **banco** de fato mudou. (Por que não o `localStorage` como verdade: cada aba lê uma cópia
  em cache dele, atualizada com atraso — duas abas podiam partir da mesma versão.) Se o
  navegador recusar o banco, a memória cai para o armazenamento simples da página (continua
  depois de recarregar; a barra de status passa a carregar um aviso **fixo**, que nenhuma
  outra mensagem apaga, pedindo para usar uma aba só — e, se o banco voltar na próxima
  abertura, o que ficou no armazenamento simples volta para ele). Se nem esse existir (modo
  privado, dados de sites bloqueados), a barra diz que tudo vale **só nesta sessão**, o mesmo
  aviso aparece **junto** do *Guardar na memória* e de cada *Aprovar*, e o cartão aprovado
  termina com *"só nesta sessão — some ao recarregar"*. Se outra aba **apaga** os dados, esta
  aba diz que foram apagados (e que os cartões abertos não estão mais guardados). No Python, o armazenamento também relê o arquivo antes de
  ler ou mudar e **recusa gravar** se ele mudou desde a última leitura — vale para dois
  processos com `--state`. No navegador, o Python grava o arquivo direto, sem renomear: no
  sistema de arquivos em memória do Pyodide, um *rename* por cima deixa o nome antigo em
  cache, e um arquivo apagado depois "voltava" com o conteúdo velho.
- **Descartar é uma decisão.** `/api/discard` registra que o candidato não vira conhecimento;
  continuar a conversa não o traz de volta como pendente, e a API recusa aprová-lo.
- **Conflito visível na busca.** Se duas regras vigentes encontradas tratam do mesmo
  assunto (aprovadas sem declarar substituição), ambas vêm marcadas *conflita com outra
  regra vigente* — o leitor não recebe duas normas como se as duas valessem.
- **Pergunta de continuação.** *"E qual era a cor mesmo?"* ou *"E quantas eram mesmo?"*
  sozinhas não têm assunto; se a mensagem é uma pergunta que retoma um atributo (e não
  cumprimento, despedida ou pergunta sobre a pessoa, como *"e quem é você?"*), a busca usa o
  assunto da pergunta anterior. Uma retomada com **uma ou duas palavras novas** (*"Qual o
  limite da mixagem?"* → *"E quantas escutas mesmo?"*) também usa o assunto anterior, mas só
  vale se as palavras novas estão **na mesma regra** que o assunto anterior encontra — *"E a
  novela, qual era mesmo?"* continua em silêncio. Sem assunto nenhum, a tela orienta a dizer
  sobre o quê. O título da conversa não entra na busca (evita puxar regra vizinha).
- **Busca só com metadados.** `/api/recall` devolve classe, título, data, fonte, termos e
  `id` — **sem o corpo**. O corpo vem de `/api/note` só quando o leitor abre a nota, junto
  com a **fala de origem** (já protegida) e, se houve edição, a proposta antes dela — para
  comparar o que foi aprovado com o que foi dito.
- **Fail-closed.** Na dúvida que o portão reconhece (resíduo, homógrafo ambíguo), retém em vez de deixar passar. A cobertura de nome
  erra para o lado de reter (over-redaction aceita; ALL-CAPS não é nome).
