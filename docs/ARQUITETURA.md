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
  botão para apagar). Nada é enviado.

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
  pequena e explícita (*cliente≈lead*, *identificar≈identidade*) cruza perguntas
  equivalentes. Achado do projeto: `df` sozinho **não** separa.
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
  calculado a partir do título bruto (que poderia conter um nome).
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
  por*. Persiste com `--state`.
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
  "Apagar os dados" também é uma transação. O `localStorage` fica só como **espelho**,
  escrito na ordem das transações: avisa as outras abas (evento `storage`, que marca a
  prévia aberta como desatualizada) e deixa o estado legível para quem audita. (Por que não o
  `localStorage` como verdade: cada aba lê uma cópia em cache dele, atualizada com atraso —
  duas abas podiam partir da mesma versão.) Se o navegador recusar o banco, a barra de status
  avisa que vale só até recarregar. No Python, o armazenamento também relê o arquivo antes de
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
  assunto da pergunta anterior. Sem assunto nenhum, a tela orienta a dizer sobre o quê. O título da conversa não entra na busca (evita puxar regra vizinha).
- **Busca só com metadados.** `/api/recall` devolve classe, título, data, fonte, termos e
  `id` — **sem o corpo**. O corpo vem de `/api/note` só quando o leitor abre a nota, junto
  com a **fala de origem** (já protegida) e, se houve edição, a proposta antes dela — para
  comparar o que foi aprovado com o que foi dito.
- **Fail-closed.** Na dúvida que o portão reconhece (resíduo, homógrafo ambíguo), retém em vez de deixar passar. A cobertura de nome
  erra para o lado de reter (over-redaction aceita; ALL-CAPS não é nome).
