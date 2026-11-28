# Origem e conformidade — Sinapse Z (demo)

> Minha leitura do regulamento oficial do Hack Brasil (conferido em 28/11/2026, versão
> "última atualização: 27 de novembro de 2026") e como
> esta demo se encaixa. A publicação e a submissão ao júri são passo do autor/organização,
> após autorização — este repositório está **pronto para publicar**, não publicado por
> conta própria.

## Autoria

- **Todo o código deste repositório é original e escrito durante o evento** (build de
  27 a 30/11/2026), em **stdlib pura**. Não há histórico importado nem fork.
- As duas funcionalidades centrais foram **construídas no período do evento**:
  - **sanitização de nome por homógrafo** (camada de nome por sinais);
  - **recall por mensagem com separador tema×conversa** (stopword list + df + piso de 2).
- O sistema real do autor serviu apenas de **referência de lógica**; nenhum arquivo privado
  foi copiado. A implementação aqui é **reescrita, fictícia e autossuficiente**.

## Conformidade com o regulamento (itens que li)

| Item | Regra | Como esta demo atende |
|---|---|---|
| 6.1 | Repositório **público e novo** (criado após 4/11, 21h), todos os commits a partir daí, sem histórico importado | Repo novo; commits do evento; sem import/fork |
| 6.2 | Não copiar código **privado** anterior ao evento | Código reescrito do zero, fictício; nada copiado |
| 6.6 | Licença que deixe o júri ler/rodar/testar | **MIT** |
| 6.7 | Público até pelo menos 15/12 | Manter público após a submissão |
| 6.9 | **Sem dado pessoal real** | Tudo fictício (TecnoFácil) |
| 6.4 | Uso de IA permitido | Desenvolvido com assistente de IA; a demo em si não usa modelo de linguagem |
| 7.1 | Júri avalia o **último commit até 30/11 23h59** | Build pronto antes do prazo |
| 7.2 | Submissão com link da **demo funcionando** e vídeo de até 3 min, sem login | Demo estática no GitHub Pages (o Python roda no navegador); o vídeo será gravado sobre a versão final, depois da última revisão |
| 7.3 | Demo no ar durante a avaliação | Página estática, sem servidor para cair; `python3 server.py` e `demo.py` como reserva |
| 8.4 | Congelar commits entre 30/11 e a final (12/12) | Não comitar após o prazo |

## Passo que falta (do autor, após autorização)

1. Criar o repositório **público** (depois de 4/11 21h) e subir este conteúdo com commits
   do evento. **Nenhuma data foi forjada.** Antes da publicação, o histórico local foi
   reescrito só para (a) trocar o e-mail do autor pelo endereço privado do GitHub e
   (b) retirar material interno de revisão que não faz parte do produto — datas, autoria,
   mensagens e o conteúdo do produto ficaram iguais.
2. Confirmar público e acessível até ≥15/12; não comitar após 30/11 23h59.
3. Submeter ao júri.

## O que **nunca** entra aqui

Cofre pessoal, capturas reais, mapas de pseudônimo, listas de nomes reais, credenciais,
a instalação real do autor e os hooks reais. Nada disso existe neste repositório (ver
`.gitignore`).
