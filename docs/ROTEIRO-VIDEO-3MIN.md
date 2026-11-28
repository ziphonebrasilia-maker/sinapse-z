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

## 0:00 – 0:15 · O problema (fala por cima da tela inicial)

> "Eu decido regras da minha loja conversando com IA — e depois **esqueço**. O **Sinapse Z**
> guarda essas decisões **protegendo o que é sensível** e **me lembra quando eu volto ao
> assunto**. Tudo aqui é fictício."

## 0:15 – 0:50 · Guardar protegendo o sensível (Passo 1)

1. **Sanitizar** — no campo de texto do Passo 1, apague o exemplo, cole
   *"A gerente Marcela pediu: compra acima de R$ 500 precisa do sócio. Ontem paguei R$ 47 do frete."*
   e clique **Sanitizar**. Deixe a tela parada 3 segundos no resultado.
   > "**Marcela** é nome de pessoa — virou `[PESSOA]`. O **R$ 47** que eu paguei é gasto
   > particular — virou `[VALOR]`. Mas o **R$ 500** **fica**: é o limite da regra. É decidir
   > por **contexto** — e o que a heurística não reconhecer, eu vejo na prévia antes de guardar."
2. No Passo 3, digite `vou aprovar uma compra de R$ 800, pode?` → **🤫 silêncio**.
   > "Antes de eu aprovar, o sistema não sabe nada disso."

## 0:50 – 1:15 · Conferir, guardar, aprovar (Passo 2)

No Passo 2, escolha *"política de aprovação de compras"* e clique **Capturar** → **prévia**.
Clique **Guardar na memória** e depois **Aprovar** na Decisão.
> "Eu confiro o título e as falas já protegidos — é exatamente isso que vai ser gravado. A
> decisão foi marcada por **regra fixa**, não é IA escolhendo. Só quando **eu** aprovo ela
> passa a valer."

## 1:15 – 1:50 · Lembrar quando o assunto volta e evitar o erro (Passo 3)

Digite de novo: `vou aprovar uma compra de R$ 800, pode?`
- A memória **dispara sozinha**: aparece a referência *"TecnoFácil — política de aprovação de
  compras"*. Clique **▸ abrir decisão · ver fonte** e deixe a nota legível na tela.
  > "Eu **não** cliquei em buscar. Aqui está a decisão inteira e a **fonte** — a conversa e a
  > fala de onde ela saiu. R$ 800 é acima de R$ 500: **não** aprovo sozinho, chamo o sócio.
  > **Esse é o erro que a memória evitou.**"
- Digite `bom dia, tudo certo?` → **🤫 silêncio**.
  > "E numa conversa que não fala de nenhuma regra, ele **fica quieto**."

## 1:50 – 2:35 · A regra muda — e a memória acompanha

Abra **"cole uma conversa sua"**, título `Compras — novo limite`, cole
*"Decisão: compra acima de R$ 1.000 precisa de aprovação do sócio, substituindo o limite de
R$ 500."* → **Capturar texto colado** → **Guardar na memória**.
- O cartão mostra o **aviso de conflito** com a regra de R$ 500, já marcada como substituída
  (o texto diz o que troca). Mostre a caixa marcada e clique **Aprovar**.
  > "Mudou a regra. O sistema percebe que a nova **troca** a antiga — mas quem confirma sou eu."
- Digite de novo `vou aprovar uma compra de R$ 800, pode?` → vem **só** a regra nova; abra.
  > "Agora a mesma pergunta traz a regra **nova**: o sócio só entra acima de mil, e R$ 800
  > fica abaixo desse limite. A antiga não some — vai para o histórico, ligada à nova." (Role até o **Passo 4**: a de R$ 500 aparece
  > *superada · fora da busca*, com *substituída por*.)

## 2:35 – 3:00 · Fechamento

**Texto na tela** (cartão fixo durante a fala, para ler sem pressa):
*Perguntas com as palavras da regra: a certa veio em 1º em 27/30 e 16/16 · Com outras
palavras: pode não achar · Conversa pessoal com as palavras da regra: pode trazê-la · Medido
no repositório.*

> "Guardei protegendo nome e pagamento, só com a minha aprovação. A regra voltou quando o
> assunto voltou, com a fonte, e acompanhou a mudança. É busca **por palavras**: às vezes não
> acha, às vezes traz fora de hora — está medido no repositório. Roda **no seu navegador**,
> **sem modelo de linguagem**. *Penso, guardo, depois existo.*"

---

## Observações de gravação

- **Seja preciso sobre o LLM:** nunca diga que a IA "responde" na demo — ela **para na
  recuperação** (metadados + abrir a nota). Prometer mais do que a demo mostra tira credibilidade.
- Se cortar a gravação, a decisão aprovada continua salva no navegador entre os trechos.
- Diga no vídeo, uma vez: *"tudo isso roda no seu navegador — o que você digita não sai do computador"*.
- Tenha o **plano B** pronto: `python3 demo.py` roda o arco no terminal, caso o navegador falhe.
- **Ritmo:** cada trecho foi escrito para no máximo ~140 palavras por minuto; se a fala
  apertar, corte palavras, não acelere — o espectador precisa ler o valor, a fonte e a troca.
- O regulamento exige vídeo de **no máximo 3:00**: confira a duração do arquivo final antes de
  enviar (nada garante corte automático) e deixe o link acessível **sem login**.
