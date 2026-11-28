# Roteiro do vídeo de submissão — Sinapse Z (≤ 3 min)

> **Para o Z gravar.** O regulamento do Hack Brasil pede vídeo de **até 3 minutos**. Este
> roteiro é enxuto e gira em torno de **um** benefício concreto: *uma decisão volta na hora
> certa e evita um erro*. O roteiro longo (`ROTEIRO-APRESENTACAO.md`) fica para ensaio/palco.
>
> **Grave a demo ONLINE** (o mesmo link que vai no painel): abra
> `https://ziphonebrasilia-maker.github.io/sinapse-z/` e espere a barra verde "Pronto". Antes
> de começar, clique **Apagar os dados desta demo** (rodapé) para partir do zero. Se a
> gravação for em cortes, a decisão aprovada sobrevive a recarregar a página. Dados
> fictícios (TecnoFácil). **Não há LLM no laço.**

---

## 0:00 – 0:20 · O problema (fala por cima da tela inicial)

> "Eu decido coisas o dia inteiro conversando com IA sobre a minha loja. Semana passada
> decidi uma regra de compra — e na semana seguinte **esqueci** e quase aprovei sozinho uma
> compra que precisava do sócio. O **Sinapse Z** guarda essas decisões **protegendo o que é sensível** e
> **me lembra na hora exata**. Tudo aqui é local e fictício."

## 0:20 – 1:00 · Guardar protegendo o sensível (Passo 1 + 2)

1. **Sanitizar** — no campo de texto do Passo 1, apague o exemplo, cole
   *"A gerente Marcela pediu: compra acima de R$ 500 precisa do sócio. Ontem paguei R$ 47 do frete."*
   e clique **Sanitizar**.
   > "Repare em três coisas. **Marcela** é nome de pessoa — virou `[PESSOA]`. O **R$ 47**
   > que eu paguei é um gasto particular — virou `[VALOR]`. Mas o **R$ 500** **fica**: é o
   > limite da regra. Se eu apagasse esse valor, a memória não serviria pra nada. É decidir
   > por **contexto**. E é heurística: o que ela não reconhecer, eu vejo na prévia antes de
   > guardar."
2. No Passo 3, digite `vou aprovar uma compra de R$ 800, pode?` → **🤫 silêncio**.
   > "Antes de eu aprovar, o sistema não sabe nada disso."
3. No Passo 2, escolha *"política de aprovação de compras"* e clique **Capturar** → aparece a
   **prévia**. Clique **Guardar na memória** e depois **Aprovar** na Decisão.
   > "Antes de guardar, eu confiro o título e as falas já protegidos — é exatamente isso que
   > vai ser gravado. Clico em Guardar: a conversa fica salva neste navegador. O sistema
   > marcou a decisão por **regra fixa**, não é IA escolhendo. Quando **eu** aprovo, ela
   > passa a valer na busca."

## 1:00 – 2:20 · Lembrar na hora certa e evitar o erro (Passo 3)

Abra o campo do **Recall** e digite, como numa conversa nova:
> `vou aprovar uma compra de R$ 800, pode?`

- A memória **dispara sozinha** e aparece a **referência** à decisão: o cartão
  *"TecnoFácil — política de aprovação de compras"*, com os termos *aprovar, compra*.
  > "Eu **não** cliquei em buscar. A cada mensagem ele consulta o cofre sozinho — e me
  > avisa **que existe** uma decisão sobre isso, sem despejar o conteúdo."
- Clique **▸ abrir decisão · ver fonte**.
  > "E aqui está a decisão **inteira**, com a **fonte**. R$ 800 é acima de R$ 500 — então
  > **não** aprovo sozinho, chamo o sócio. **Esse é o erro que a memória evitou.**"
- Digite algo genérico: `bom dia, tudo certo?` → **🤫 silêncio**.
  > "E o mais difícil: quando não há tema, ele **cala**. Memória que responde a tudo é spam."

## 2:20 – 3:00 · Fechamento honesto

> "Resumo: **guardei** a decisão protegendo nome e pagamento, **só com a minha aprovação**, e ela
> **voltou sozinha** na hora de errar — e eu **abri a nota e a fonte** ali mesmo. Medi isso
> em dois negócios fictícios que a demo não usa: nas **perguntas diretas** dos testes, com as
> palavras da regra, a regra certa veio primeiro em **27 de 30** e em **16 de 16**; a conversa
> casual ficou em **silêncio em todas**. Com outras palavras, ela pode não aparecer — esse
> limite também está medido no repositório. É Python stdlib, **roda no seu navegador**,
> **sem modelo de linguagem no laço**: esta demo mostra a **memória**
> e a **recuperação**; no meu dia a dia um assistente recebe esse contexto, mas aqui nada
> vai pra um LLM. Código aberto, dados fictícios. *Penso, guardo, depois existo.*"

---

## Observações de gravação

- **Seja preciso sobre o LLM:** nunca diga que a IA "responde" na demo — ela **para na
  recuperação** (metadados + abrir a nota). Prometer mais do que a demo mostra tira credibilidade.
- Se cortar a gravação, a decisão aprovada continua salva no navegador entre os trechos.
- Diga no vídeo, uma vez: *"tudo isso roda no seu navegador — o que você digita não sai do computador"*.
- Tenha o **plano B** pronto: `python3 demo.py` roda o arco no terminal, caso o navegador falhe.
- Mantenha abaixo de **3:00** — o excesso é cortado na submissão.
