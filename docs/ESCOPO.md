# Escopo da demo — Sinapse Z

## O que a demo É

- Uma demonstração **funcional** e **fiel** do arco do Sinapse Z: guardar conhecimento de
  conversas **protegendo o que é sensível** (o que o detector reconhece; o resto aparece na prévia para a pessoa corrigir antes de guardar) e devolvê-lo **quando o assunto volta** (busca por palavras: uma conversa pessoal com as
  mesmas palavras de uma regra também pode trazê-la; o ruído está medido no README).
- **Stdlib pura** (Python 3.9+), **dados fictícios** (TecnoFácil). Roda **no navegador** de
  quem acessa (Pyodide, página estática) ou **local** (`python3 server.py`, só 127.0.0.1) — o
  mesmo código Python nos dois.
- **Medida**: `avaliacao/avaliar.py` mede acerto, silêncio e proteção em dois domínios
  fictícios que a demo não usa (números no README).
- Implementações **reais** (não simuladas) das duas ideias centrais:
  - **sanitização de nome por homógrafo** (diferencial de privacidade);
  - **recall por mensagem com separador tema×conversa** (diferencial de utilidade).

## O que a demo NÃO é / não faz

- Não usa modelo de linguagem no laço (só regra + léxico determinístico).
- O recall **para na recuperação**: devolve metadados e referências do cofre. **Não há LLM
  conectado** recebendo esse contexto nem gerando resposta nova nesta demo. O autoplay do
  painel 3 é uma **sequência fictícia** de demonstração, não prova de hook instalado nas
  ferramentas reais.
- O motor e o servidor local não abrem conexão externa, não instalam hook e não gravam fora
  da própria pasta. A página, na primeira carga, baixa só o Python do navegador (Pyodide) do
  CDN; o que você digita não vai em nenhum pedido.
- Não contém nenhum dado pessoal real, nenhuma credencial, nenhum mapa de pseudônimo real.
- Não é o sistema de produção do autor — é a versão aberta e fictícia do mesmo motor.

## Fora de escopo (consciente)

- Autenticação/multiusuário (a aprovação é local, sem login — declarado na UI).
- Persistência em banco. Na demo online, as aprovações ficam no banco do próprio navegador, IndexedDB (sobrevivem a recarregar a página; várias abas compartilham a mesma memória sem uma apagar a outra; botão para apagar). Localmente, sem `--state` o estado é só de memória e o reinício zera o que foi aprovado; com `python3 server.py --state arquivo.json`, as aprovações sobrevivem ao reinício (arquivo JSON local, gravação atômica).
- Stemming pesado/NLP e sinônimos amplos (usa stopword list + radical leve + uma tabela
  pequena de sinônimos; paráfrase com vocabulário distante fica sem resposta — medido e
  declarado).

Esses cortes mantêm a demo pequena, auditável e 100% reproduzível em um comando.
