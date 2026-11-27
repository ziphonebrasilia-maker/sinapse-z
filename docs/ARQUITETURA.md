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
| `server.py` | HTTP local + API | só 127.0.0.1, CSP, sem log de conteúdo |
| `web/` | interface | CSP estrita, sem inline |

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
- **Valor com contexto.** Valor em R$ dentro de política (*acima de/até/limite*) é constante
  de regra e é **preservado**; valor avulso (pagamento) é redigido.
- **Persistência opcional.** `Store(path=…)` (ou `server.py --state`) faz o conhecimento
  aprovado **sobreviver ao reinício** (grava atômico a cada mutação). Sem `path`, roda só em
  memória (padrão da demo e dos testes).
- **Aprovação persiste entre versões.** `notes()` varre **todas** as versões de uma fonte,
  não só a última: continuar a conversa (uma despedida) cria uma v2 com os itens de novo
  pendentes, mas a aprovação da v1 **não é revogada** — segue consultável. Dedupe por (fonte,
  texto) mantém uma regra única; uma regra de fato editada e reaprovada aparece como outra
  nota, com sua origem (versão/turno), para o leitor distinguir vigente × proposta.
- **Fail-closed.** Em qualquer dúvida de privacidade, retém — não vaza. A cobertura de nome
  erra para o lado de reter (over-redaction aceita; ALL-CAPS não é nome).
