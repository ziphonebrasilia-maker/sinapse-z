# Escopo da demo — Sinapse Z

## O que a demo É

- Uma demonstração **funcional** e **fiel** do arco do Sinapse Z: guardar conhecimento de
  conversas **protegendo o que é sensível** (o que o detector reconhece; o resto passa pela revisão humana) e devolvê-lo **sem ruído**.
- **Stdlib pura** (Python 3.9+), **local** (127.0.0.1), **dados fictícios** (TecnoFácil).
- Implementações **reais** (não simuladas) das duas ideias centrais:
  - **sanitização de nome por homógrafo** (diferencial de privacidade);
  - **recall por mensagem com separador tema×conversa** (diferencial de utilidade).

## O que a demo NÃO é / não faz

- Não usa modelo de linguagem no laço (só regra + léxico determinístico).
- O recall **para na recuperação**: devolve metadados e referências do cofre. **Não há LLM
  conectado** recebendo esse contexto nem gerando resposta nova nesta demo. O autoplay do
  painel 3 é uma **sequência fictícia** de demonstração, não prova de hook instalado nas
  ferramentas reais.
- Não abre conexão externa, não instala hook, não grava fora da própria pasta.
- Não contém nenhum dado pessoal real, nenhuma credencial, nenhum mapa de pseudônimo real.
- Não é o sistema de produção do autor — é a versão aberta e fictícia do mesmo motor.

## Fora de escopo (consciente)

- Autenticação/multiusuário (a aprovação é local, sem login — declarado na UI).
- Persistência em banco. Na demo online, as aprovações ficam no armazenamento do próprio navegador (sobrevivem a recarregar a página; botão para apagar). Localmente, sem `--state` o estado é só de memória e o reinício zera o que foi aprovado; com `python3 server.py --state arquivo.json`, as aprovações sobrevivem ao reinício (arquivo JSON local, gravação atômica).
- Stemming pesado/NLP (usa stopword list + stem leve, suficiente para a narrativa).

Esses cortes mantêm a demo pequena, auditável e 100% reproduzível em um comando.
