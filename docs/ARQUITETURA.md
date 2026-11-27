# Arquitetura — Sinapse Z (demo)

Fluxo: **captura → sanitização → sugestão → revisão humana → conhecimento → recall**.
Tudo síncrono, em memória, stdlib pura.

```
conversa fictícia ──► capture.Store.capture()
                         │  sanitize.scrub() em cada mensagem
                         │     1. infra  (URL, IP, caminho, MAC, segredo)
                         │     2. PII     (CPF, CNPJ, processo, tel, e-mail, cartão,
                         │                 IMEI, valor, recibo, ID longo)
                         │     3. nome    (próprio por sinais; homógrafo-ciente)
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
- **Humano no portão.** A IA só sugere; aprovação é explícita. Ideia/pendência não viram
  conhecimento.
- **Separador tema×conversa.** A stopword list é o discriminador (verbos/conversa ficam de
  fora; substantivo de domínio sobrevive); o `df` é rede de escala; o piso de 2 termos
  garante especificidade. Achado do projeto: `df` sozinho **não** separa.
- **Fail-closed.** Em qualquer dúvida de privacidade, retém — não vaza.
