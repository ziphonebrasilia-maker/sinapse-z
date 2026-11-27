# Roteiro do vídeo de submissão — Sinapse Z (≤ 3 min)

> **Para o Z gravar.** O regulamento do Hack Brasil pede vídeo de **até 3 minutos**. Este
> roteiro é enxuto e gira em torno de **um** benefício concreto: *uma decisão volta na hora
> certa e evita um erro*. O roteiro longo (`ROTEIRO-APRESENTACAO.md`) fica para ensaio/palco.
>
> Antes de gravar: `python3 server.py --state /tmp/sinapse-demo.json` e abra
> `http://127.0.0.1:8770`. (O `--state` deixa a decisão aprovada **sobreviver** — útil se a
> gravação for em cortes.) Dados fictícios (TecnoFácil). **Não há LLM no laço.**

---

## 0:00 – 0:20 · O problema (fala por cima da tela inicial)

> "Eu decido coisas o dia inteiro conversando com IA sobre a minha loja. Semana passada
> decidi uma regra de compra — e na semana seguinte **esqueci** e quase aprovei sozinho uma
> compra que precisava do sócio. O **Sinapse Z** guarda essas decisões **sem vazar dado** e
> **me lembra na hora exata**. Tudo aqui é local e fictício."

## 0:20 – 1:00 · Guardar sem vazar (Passo 1 + 2)

1. **Sanitizar** — escolha o exemplo com *"A gerente Marcela… compra acima de R$ 500…"*.
   > "Repare em duas coisas. **Marcela** é nome de pessoa — some, virou `[PESSOA]`. Mas o
   > **R$ 500** **fica**: é o limite da regra, não um pagamento. Se eu apagasse o valor, a
   > memória não serviria pra nada. Isso é decidir por **contexto**, não apagar tudo."
2. **Capturar** a conversa *"política de aprovação de compras"* e **Aprovar** a Decisão.
   > "O sistema marcou a decisão por **regra fixa** — não é IA escolhendo. **Eu** aprovo.
   > Só agora virou memória."

## 1:00 – 2:20 · Lembrar na hora certa e evitar o erro (Passo 3)

Abra o campo do **Recall** e digite, como numa conversa nova:
> `vou aprovar uma compra de R$ 800, pode?`

- A memória **dispara sozinha** e aparece a referência: *"compra acima de R$ 500 precisa de
  aprovação do sócio"*.
  > "Eu **não** cliquei em buscar. A cada mensagem ele consulta o cofre sozinho."
- Clique **▸ abrir decisão · ver fonte**.
  > "E aqui está a decisão **inteira**, com a **fonte**. R$ 800 é acima de R$ 500 — então
  > **não** aprovo sozinho, chamo o sócio. **Esse é o erro que a memória evitou.**"
- Digite algo genérico: `bom dia, tudo certo?` → **🤫 silêncio**.
  > "E o mais difícil: quando não há tema, ele **cala**. Memória que responde a tudo é spam."

## 2:20 – 3:00 · Fechamento honesto

> "Resumo: **guardei** a decisão sem vazar nome, **só com a minha aprovação**, e ela
> **voltou sozinha** na hora de errar — e eu **abri a nota e a fonte** ali mesmo. É Python
> stdlib, **100% local**, **sem modelo de linguagem no laço**: esta demo mostra a **memória**
> e a **recuperação**; no meu dia a dia um assistente recebe esse contexto, mas aqui nada
> vai pra um LLM. Código aberto, dados fictícios. *Penso, guardo, depois existo.*"

---

## Observações de gravação

- **Seja preciso sobre o LLM:** nunca diga que a IA "responde" na demo — ela **para na
  recuperação** (metadados + abrir a nota). Dizer o contrário é o que o parecer do júri
  apontou.
- Se cortar a gravação, o `--state` preserva a decisão aprovada entre os trechos.
- Tenha o **plano B** pronto: `python3 demo.py` roda o arco no terminal, caso o navegador falhe.
- Mantenha abaixo de **3:00** — o excesso é cortado na submissão.
