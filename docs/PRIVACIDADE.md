# Privacidade — Sinapse Z (demo)

## Princípios

1. **Dados fictícios.** A demo usa a empresa inventada *TecnoFácil* e nomes/documentos
   inventados. Nenhum dado pessoal real aparece (regra 6.9 do Hack Brasil).
2. **Sanitização antes de guardar.** Toda mensagem passa por `sanitize.scrub` antes de
   qualquer armazenamento: infra → PII → nome por homógrafo → portão fail-closed.
3. **Mapa reverso nunca sai.** O mapa `[PESSOA#1] → nome original` existe só em memória,
   para o antes/depois, e é descartado ao fim do pedido. **Nunca** é gravado nem enviado
   (`server.py` remove o campo antes de responder a `/api/sanitize`).
4. **Portão fail-closed.** Se, após sanitizar, sobrar resíduo (e-mail, IP, CPF, URL crus),
   o item é **retido** para revisão em vez de entrar no conhecimento.
5. **Metadados crus descartados.** `cwd`, arquivo, host e usuário da conversa não entram
   no acervo.
6. **Recall só metadados.** O bloco 🧠 mostra classe/título/data/termos — **nunca** o
   conteúdo da nota.

## O que a sanitização cobre

- **Infra:** URL, IPv4, caminho de arquivo (Unix/Windows/`~`), MAC, segredo rotulado.
- **PII:** CPF, CNPJ, número de processo (CNJ), telefone, e-mail, cartão (16 díg.), IMEI,
  valor em reais, recibo, ID de recurso longo.
- **Nome próprio:** por **sinais** (artigo+nome, papel, verbo de fala/clítico), com
  tratamento de **homógrafo** (pessoa × cidade × palavra) e preservação de lugar
  (preposição de lugar → cidade fica).

## Limite honesto

A camada de nome é **heurística**: pode errar em construções ambíguas. Por isso (a) o
portão retém o homógrafo conhecido em posição ambígua e (b) a revisão humana é o backstop
final antes de qualquer nota. A demo mostra os três casos de *Vitória* exatamente para
deixar esse limite explícito.
