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
- **Nome próprio:** por **sinais** — papel antes (*atendente Vitória*), verbo de fala
  depois (*Vitória pediu*), companhia (*com Vitória*) — com tratamento de **homógrafo**
  (pessoa × cidade × palavra). Início de frase **não** anula um sinal forte. Preposição de
  lugar preserva a cidade (*em Vitória*); artigo isolado (*a Vitória*) é ambíguo e, na
  dúvida, **retém** em vez de afirmar certeza.

## Limite honesto

A camada de nome é **heurística**: pode errar em construções ambíguas. Por isso (a) o
portão retém o homógrafo conhecido em posição ambígua e (b) a revisão humana é o backstop
final antes de qualquer nota. A demo mostra os três casos de *Vitória* exatamente para
deixar esse limite explícito.
