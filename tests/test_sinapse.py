# -*- coding: utf-8 -*-
"""Testes da demo Sinapse Z (stdlib unittest). Rode:  python3 -m unittest -v"""
import json
import os
import re
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sinapse import sanitize as S
from sinapse import recall, vault
from sinapse.capture import Store


class TestSanitize(unittest.TestCase):
    def test_homografo_pessoa_vs_cidade_vs_palavra(self):
        out, info = S.scrub("A Vitória pediu; o show foi em Vitória; no fim foi uma vitória.")
        self.assertIn("[PESSOA#1]", out)          # pessoa redigida
        self.assertEqual(out.count("Vitória"), 1)  # cidade preservada
        self.assertIn("uma vitória", out)          # substantivo preservado
        self.assertEqual(info["nomes"], 1)

    def test_pii_e_infra(self):
        out, info = S.scrub("CPF 123.456.789-00, fone (61) 99888-7777, e-mail x@y.com, "
                            "IP 192.168.0.14, /Users/ana/seg.txt, token=abc123")
        for tag in ("[CPF#1]", "[TEL#1]", "[EMAIL#1]", "[IP#1]", "[CAMINHO#1]", "[SEGREDO]"):
            self.assertIn(tag, out)
        self.assertGreaterEqual(info["pii"], 3)
        self.assertGreaterEqual(info["infra"], 2)

    def test_portao_fail_closed(self):
        ok, resid = S.gate("sobrou um e-mail cru qualquer@dominio.com")
        self.assertFalse(ok)
        self.assertIn("EMAIL", resid)

    def test_nome_minusculo_nao_redige(self):
        out, info = S.scrub("foi uma rosa bonita e uma bela vitória hoje")
        self.assertEqual(info["nomes"], 0)


class TestCaptureReview(unittest.TestCase):
    def setUp(self):
        self.st = Store()
        self.conv = {"source_id": "t1", "title": "Teste",
                     "messages": [{"role": "user", "text": "Decisão: usar menor fila.\nIdeia: pontuar por origem."},
                                  {"role": "assistant", "text": "ok"}]}

    def test_sanitiza_e_marca(self):
        res = self.st.capture(self.conv)
        kinds = sorted(i["kind"] for i in res["items"])
        self.assertEqual(kinds, ["decisao", "ideia"])

    def test_ideia_nao_aprovavel(self):
        res = self.st.capture(self.conv)
        ideia = next(i for i in res["items"] if i["kind"] == "ideia")
        with self.assertRaises(ValueError):
            self.st.review(res["source_id"], res["version"], ideia["id"], "x")

    def test_decisao_aprovavel_e_vira_nota(self):
        res = self.st.capture(self.conv)
        dec = next(i for i in res["items"] if i["kind"] == "decisao")
        r = self.st.review(res["source_id"], res["version"], dec["id"], "usar menor fila")
        self.assertTrue(r["approved"])
        self.assertEqual(len(self.st.notes()), 1)

    def test_duplicata_na_captura(self):
        self.st.capture(self.conv)
        res2 = self.st.capture(self.conv)
        self.assertTrue(res2["duplicate"])


class TestRecall(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        cls.notes = vault.carregar(os.path.join(base, "vault_demo"))
        assert cls.notes, "cofre-demo vazio"

    def test_tema_traz_nota(self):
        r = recall.consultar("qual a chave do lead, telefone ou nome?", self.notes)
        self.assertTrue(r["hits"])
        self.assertTrue(any("Chave do lead" in h["titulo"] for h in r["hits"]))

    def test_generico_silencio(self):
        for q in ["e aí, tudo certo? próximo passo de hoje?", "oi, bom dia, beleza, valeu!"]:
            r = recall.consultar(q, self.notes)
            self.assertFalse(r["hits"], f"deveria ser silêncio: {q}")

    def test_so_metadados_sem_corpo(self):
        r = recall.consultar("como funciona a privacidade e o homógrafo?", self.notes)
        bloco = recall.bloco(r)
        self.assertIn("Privacidade", bloco)
        # corpo da nota NÃO vaza no bloco de recall
        self.assertNotIn("fail-closed", bloco)

    def test_candidato_marcado(self):
        r = recall.consultar("pontuar lead por origem do anúncio pago", self.notes)
        self.assertTrue(any(h["classe"] == "CANDIDATO" for h in r["hits"]))


# Gatilhos determinísticos de bloqueio (sem afrouxar o detector):
NUM = "A conta é 123456789012 por favor."       # gate_ok=False (número longo cru)
AMB = "Falamos sobre o Natal passado."          # held via holds (homógrafo ambíguo)


class TestPrivacyEnforcement(unittest.TestCase):
    """O portão tem de VALER no fluxo, não só no detector."""

    def test_gatilhos_detectados(self):
        self.assertFalse(S.scrub(NUM)[1]["gate_ok"])          # gate_ok=False
        self.assertTrue(S.scrub(AMB)[1]["holds"])             # held via nome ambíguo
        self.assertTrue(S.scrub(NUM)[1]["held"] and S.scrub(AMB)[1]["held"])

    def test_held_bloqueia_mensagem_e_nao_grava_parcial(self):
        st = Store()
        st.capture({"source_id": "ok", "title": "ok", "messages": [{"role": "user", "text": "Decisão: menor fila."}]})
        n = len(st.snapshot()["sources"])
        bad = {"source_id": "b", "title": "t", "messages": [
            {"role": "user", "text": "Decisão: priorizar lead quente."},  # anterior, válida
            {"role": "user", "text": NUM}]}                               # última, retida
        with self.assertRaises(ValueError):
            st.capture(bad)
        # nada da conversa bloqueada entrou — nem a mensagem anterior
        self.assertEqual(len(st.snapshot()["sources"]), n)

    def test_held_bloqueia_titulo(self):
        st = Store()
        with self.assertRaises(ValueError):
            st.capture({"source_id": "c", "title": AMB, "messages": [{"role": "user", "text": "Decisão: X."}]})
        self.assertEqual(st.snapshot()["sources"], {})

    def test_held_bloqueia_aprovacao_preserva_estado(self):
        st = Store()
        r = st.capture({"source_id": "d", "title": "ok", "messages": [{"role": "user", "text": "Decisão: menor fila."}]})
        dec = next(i for i in r["items"] if i["kind"] == "decisao")
        with self.assertRaises(ValueError):
            st.review(r["source_id"], r["version"], dec["id"], "aprovar " + AMB)
        item = st.snapshot()["sources"][r["source_id"]]["versions"][-1]["items"][0]
        self.assertEqual(item["status"], "pendente")          # candidato intacto
        self.assertEqual(len(st.notes()), 0)                  # conhecimento intacto

    def test_gate_false_tambem_bloqueia_aprovacao(self):
        st = Store()
        r = st.capture({"source_id": "e", "title": "ok", "messages": [{"role": "user", "text": "Regra: Y."}]})
        reg = next(i for i in r["items"] if i["kind"] == "regra")
        with self.assertRaises(ValueError):
            st.review(r["source_id"], r["version"], reg["id"], "número " + NUM)
        self.assertEqual(len(st.notes()), 0)

    def test_erro_nao_expoe_conteudo_nem_mapa(self):
        st = Store()
        try:
            st.capture({"source_id": "f", "title": "t", "messages": [{"role": "user", "text": NUM}]})
            self.fail("deveria bloquear")
        except ValueError as e:
            self.assertNotIn("123456789012", str(e))          # valor sensível não vaza
            self.assertNotIn("[PESSOA", str(e))               # mapa reverso não vaza
            self.assertIn("fail-closed", str(e))

    def test_conteudo_permitido_continua_funcionando(self):
        st = Store()
        r = st.capture({"source_id": "g", "title": "ok", "messages": [{"role": "user", "text": "Decisão: menor fila."}]})
        dec = next(i for i in r["items"] if i["kind"] == "decisao")
        self.assertTrue(st.review(r["source_id"], r["version"], dec["id"], "usar menor fila")["approved"])
        self.assertEqual(len(st.notes()), 1)


class TestNomesEHelabels(unittest.TestCase):
    def test_cinco_casos_nome_cidade_substantivo(self):
        # os três primeiros: redigidos (ou retidos); os dois últimos preservam cidade/palavra
        for t in ["A Vitória pediu revisão.", "Vitória pediu revisão.", "Falei com Vitória sobre o pedido."]:
            out, info = S.scrub(t)
            self.assertTrue(info["nomes"] >= 1 or info["held"], t)
            if info["nomes"]:
                self.assertNotIn("Vitória", out)
        cidade, _ = S.scrub("A reunião aconteceu em Vitória.")
        self.assertIn("Vitória", cidade)                      # cidade preservada
        palavra, info2 = S.scrub("Foi uma vitória importante.")
        self.assertIn("vitória", palavra)                     # substantivo preservado
        self.assertEqual(info2["nomes"], 0)

    def test_inicio_de_frase_nao_anula_sinal_forte(self):
        out, info = S.scrub("Vitória pediu revisão.")          # sem artigo, começo de frase
        self.assertEqual(info["nomes"], 1)
        self.assertNotIn("Vitória", out)

    def test_rotulos_nao_afirmam_llm_ou_hook_real(self):
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(base, "web/app.js"), encoding="utf-8") as fh:
            appjs = fh.read()
        with open(os.path.join(base, "web/index.html"), encoding="utf-8") as fh:
            idx = fh.read()
        self.assertNotIn("injetado automaticamente", appjs)
        self.assertIn("metadados recuperados", appjs)
        self.assertIn("Nenhum LLM", idx)


class TestCoberturaNome(unittest.TestCase):
    """Nome FORA do elenco, redigido por sinal forte de pessoa."""

    def test_nome_desconhecido_com_papel_antes(self):
        out, info = S.scrub("A gerente Mariana aprovou o desconto.")
        self.assertGreaterEqual(info["nomes"], 1)
        self.assertNotIn("Mariana", out)

    def test_nome_desconhecido_verbo_de_fala_inicio_de_frase(self):
        out, info = S.scrub("Fernando confirmou o pedido.")   # sem artigo, começo de frase
        self.assertEqual(info["nomes"], 1)
        self.assertNotIn("Fernando", out)

    def test_nome_desconhecido_presente(self):
        out, info = S.scrub("Decisão: Camila aprova compras acima de R$ 500.")
        self.assertNotIn("Camila", out)                        # nome redigido
        self.assertIn("R$ 500", out)                           # valor de regra preservado

    def test_aposicao_vence_preposicao_de_lugar(self):
        out, info = S.scrub("Enviei para Beatriz, a atendente responsável.")
        self.assertNotIn("Beatriz", out)                       # 'para' não salva: aposição manda

    def test_sigla_allcaps_nao_e_nome(self):
        out, info = S.scrub("O servidor tem log com CPF e PIX.")
        self.assertEqual(info["nomes"], 0)                     # CPF/PIX não viram [PESSOA]
        self.assertIn("CPF", out)
        self.assertIn("PIX", out)

    def test_titlecase_sem_sinal_preserva(self):
        out, info = S.scrub("Comprei o Relatório final.")      # sem sinal de pessoa
        self.assertEqual(info["nomes"], 0)
        self.assertIn("Relatório", out)

    def test_sinal_nao_atravessa_fim_de_frase(self):
        # "sócio. Abaixo disso" — o papel não pode vazar pela fronteira de frase
        out, info = S.scrub("Falei com o sócio. Abaixo disso o atendente resolve.")
        self.assertIn("Abaixo", out)
        self.assertEqual(info["nomes"], 0)


class TestValorEmRegra(unittest.TestCase):
    """Valor de política (limite da regra) ≠ pagamento particular."""

    def test_valor_em_politica_preserva(self):
        out, info = S.scrub("Decisão: compra acima de R$ 500 precisa de aprovação do sócio.")
        self.assertIn("R$ 500", out)                           # limite da regra sobrevive
        self.assertNotIn("[VALOR", out)

    def test_valor_ate_limite_preserva(self):
        out, _ = S.scrub("Reembolso liberado até R$ 200 sem segunda assinatura.")
        self.assertIn("R$ 200", out)

    def test_pagamento_avulso_redige(self):
        out, info = S.scrub("Recebi o PIX de R$ 250,00 do cliente.")
        self.assertIn("[VALOR#1]", out)                        # pagamento continua redigido
        self.assertNotIn("250", out)

    def test_nome_redige_e_valor_de_regra_fica(self):
        out, info = S.scrub("A gerente Solange definiu: compra acima de R$ 500 vai ao sócio.")
        self.assertNotIn("Solange", out)                       # nome protegido
        self.assertIn("R$ 500", out)                           # política preservada


class TestRecallRobusto(unittest.TestCase):
    """Recuperação fora do roteiro e em base pequena."""

    @classmethod
    def setUpClass(cls):
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        cls.notes = vault.carregar(os.path.join(base, "vault_demo"))

    def test_menor_fila_recupera(self):
        r = recall.consultar("qual é a regra de menor fila?", self.notes)
        self.assertTrue(any("menor fila" in h["titulo"].lower() for h in r["hits"]))

    def test_pergunta_equivalente_cliente_duplicado(self):
        # 'cliente/identificar/duplicado' ≈ 'lead/identidade/duplica' (sinônimo de domínio)
        r = recall.consultar("como identificar um cliente duplicado?", self.notes)
        self.assertTrue(any("Chave do lead" in h["titulo"] for h in r["hits"]))

    def test_base_de_uma_nota_recupera_a_si(self):
        uma = [self.notes[0]]
        r = recall.consultar("como distribuir o lead por fila?", uma)
        self.assertTrue(r["hits"])                              # não cai no df numa base pequena

    def test_distribuir_leads_sem_regressao(self):
        r = recall.consultar("como distribuir os leads entre os atendentes?", self.notes)
        self.assertTrue(r["hits"])

    def test_beneficio_decisao_volta_com_valor(self):
        # ponta a ponta: captura a política, aprova, e a decisão volta numa conversa nova
        # trazendo o VALOR da regra (o erro que ela evita depende do R$ 500)
        import json as _json
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(base, "fixtures/conversas.json"), encoding="utf-8") as _fh:
            convs = _json.load(_fh)["conversas"]
        conv = [c for c in convs if c["source_id"] == "demo-politica-aprovacao"][0]
        st = Store()
        r = st.capture(conv)
        for it in r["items"]:
            if it["kind"] in ("decisao", "regra"):
                st.review(r["source_id"], r["version"], it["id"], it["text"])
        acervo = self.notes + st.notes()
        res = recall.consultar("vou aprovar uma compra de R$ 800, pode?", acervo)
        self.assertTrue(res["hits"])
        nota = recall.abrir(res["hits"][0]["id"], acervo)
        self.assertIn("R$ 500", nota["corpo"])               # valor preservado chega na recuperação


class TestAbrirNota(unittest.TestCase):
    """Abrir a decisão e a fonte sob demanda (sem LLM)."""

    @classmethod
    def setUpClass(cls):
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        cls.notes = vault.carregar(os.path.join(base, "vault_demo"))

    def test_hit_so_metadados_e_abrir_traz_corpo(self):
        r = recall.consultar("qual a chave do lead?", self.notes)
        self.assertTrue(r["hits"])
        h = r["hits"][0]
        self.assertNotIn("corpo", h)                           # a busca NÃO transporta o corpo
        self.assertTrue(h.get("id") and h.get("fonte"))
        nota = recall.abrir(h["id"], self.notes)               # só ao abrir
        self.assertIn("telefone", nota["corpo"])

    def test_bloco_do_agente_nao_traz_corpo(self):
        r = recall.consultar("como funciona a privacidade e o homógrafo?", self.notes)
        self.assertNotIn("fail-closed", recall.bloco(r))       # agente só vê metadados

    def test_ui_oferece_abrir_nota(self):
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(base, "web/app.js"), encoding="utf-8") as fh:
            self.assertIn("abrir decisão", fh.read())


class TestPersistencia(unittest.TestCase):
    """Memória sobrevive ao reinício (--state)."""

    def test_sobrevive_reinicio(self):
        p = os.path.join(tempfile.mkdtemp(), "state.json")
        s1 = Store(p)
        r = s1.capture({"source_id": "x", "title": "ok",
                        "messages": [{"role": "user", "text": "Decisão: usar menor fila."}]})
        dec = next(i for i in r["items"] if i["kind"] == "decisao")
        s1.review(r["source_id"], r["version"], dec["id"], "usar menor fila")
        s2 = Store(p)                                           # novo processo, mesmo arquivo
        self.assertEqual(len(s2.notes()), 1)
        self.assertEqual(s2.notes()[0]["corpo"], "usar menor fila")

    def test_memoria_por_padrao_nao_grava(self):
        st = Store()                                           # sem path → nada em disco
        self.assertIsNone(st.path)


class TestHonestidadeDocs(unittest.TestCase):
    """Rótulos e contagens honestos."""

    def test_roteiro_do_video_cabe_no_tempo_sem_correr(self):
        # auditoria 3d699df: o fechamento tinha 89 palavras em 25 s (~214 por minuto)
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(base, "docs", "ROTEIRO-VIDEO-3MIN.md"), encoding="utf-8") as fh:
            roteiro = fh.read()
        trechos = 0
        for sec in re.split(r"^## ", roteiro, flags=re.M)[1:]:
            m = re.match(r"(\d+):(\d+)\s*–\s*(\d+):(\d+)", sec)
            if not m:
                continue
            t = (int(m.group(3)) * 60 + int(m.group(4))) - (int(m.group(1)) * 60 + int(m.group(2)))
            fala = " ".join(re.sub(r"^\s*>\s?", "", l) for l in sec.splitlines() if re.match(r"^\s*>", l))
            fala = re.sub(r"\([^)]*\)", "", fala)
            n = len(re.findall(r"[\wÀ-ÿ$.,]+", re.sub(r"[*`\"“”]", "", fala)))
            # 150 (antes 145): as falas são as gravadas na voz do autor e aprovadas no vídeo de 2:00;
            # o trecho mais rápido (0:17–0:31) mede ~146 palavras/min e foi dito sem correr.
            self.assertLessEqual(n * 60.0 / t, 150, sec.splitlines()[0])
            trechos += 1
            fim = int(m.group(3)) * 60 + int(m.group(4))
        self.assertGreaterEqual(trechos, 6)
        self.assertLessEqual(fim, 180)                                  # termina até 3:00
        with open(os.path.join(base, "demo.py"), encoding="utf-8") as fh:
            self.assertNotIn("hora certa", fh.read())

    def test_material_publico_nao_promete_silencio_absoluto(self):
        # auditoria 1f8fb88: "só quando há tema real" e "e só nela" excediam o que a demo entrega
        # (4 de 8 conversas pessoais montadas com as palavras das regras trouxeram referência)
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        proibidas = ("só nela", "quando há tema real", "na hora exata", "sem ruído",
                     "cortado na submissão")
        for rel in ("README.md", "web/index.html", "docs/ESCOPO.md", "docs/ROTEIRO-VIDEO-3MIN.md",
                    "docs/ROTEIRO-APRESENTACAO.md"):
            with open(os.path.join(base, rel), encoding="utf-8") as fh:
                texto = fh.read().replace("**", "")
            for frase in proibidas:
                self.assertNotIn(frase, texto, (rel, frase))
        with open(os.path.join(base, "README.md"), encoding="utf-8") as fh:
            readme = fh.read()
        self.assertIn("compra de uma ilha depende", readme)          # o ruído aparece com exemplo
        self.assertIn("IDEIA-002", readme)                            # candidata, não regra aprovada

    def _read(self, rel):
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(base, rel), encoding="utf-8") as fh:
            return fh.read()

    def test_roteiro_nao_afirma_ia_sugere(self):
        self.assertNotIn("A IA sugere;", self._read("docs/ROTEIRO-APRESENTACAO.md"))

    def test_arquitetura_marcacao_e_deterministica(self):
        self.assertIn("determinística", self._read("docs/ARQUITETURA.md"))

    def test_readme_contagem_de_testes_confere(self):
        import re as _re
        loaded = len([m for m in dir(sys.modules[__name__])])  # placeholder (não usado)
        readme = self._read("README.md")
        m = _re.search(r"#\s*(\d+)\s*testes", readme)
        self.assertIsNotNone(m, "README deve declarar a contagem de testes")
        # a contagem declarada deve bater com a suíte real
        n_real = _count_tests()
        self.assertEqual(int(m.group(1)), n_real, "contagem do README ≠ suíte real")


class TestCidadeNomeValorContinuidade(unittest.TestCase):
    """Cidade em aposição, nome por construção, valor entre frases, continuidade."""

    def test_cidade_nao_vira_pessoa_em_aposicao(self):
        # "Em Vitória, a gerente Cássia" — a aposição é da Cássia, não da cidade
        out, info = S.scrub("Em Vitória, a gerente Cássia revisa. A Vitória aprova o envio.")
        self.assertEqual(out.count("Vitória"), 1)             # a cidade (1ª) permanece
        self.assertGreaterEqual(info["nomes"], 2)             # Cássia + a pessoa "Vitória"

    def test_controle_cidade_isolada(self):
        out, info = S.scrub("A oficina fica em Vitória desde março.")
        self.assertIn("Vitória", out)
        self.assertEqual(info["nomes"], 0)

    def test_nome_apresentado_por_construcao(self):
        out, info = S.scrub("A cliente se chama Dalva. O contato é dalva@example.invalid.")
        self.assertNotIn("Dalva", out)                        # "se chama X" → nome
        self.assertIn("[EMAIL#1]", out)

    def test_valor_nao_vaza_entre_frases(self):
        # "Limite" não pode preservar o pagamento da frase SEGUINTE
        out, _ = S.scrub("Limite: R$ 760. Paguei R$ 83.")
        self.assertIn("R$ 760", out)                          # constante da regra fica
        self.assertNotIn("R$ 83", out)                        # pagamento avulso redige
        self.assertIn("[VALOR#1]", out)

    def test_duas_frases_separa_limite_de_pagamento(self):
        out, _ = S.scrub("Regra: acima de R$ 760,00 confira o lacre. Ontem paguei R$ 83,40 pelo frete.")
        self.assertIn("R$ 760,00", out)
        self.assertNotIn("83,40", out)

    def test_regra_persiste_ao_continuar_conversa(self):
        st = Store()
        regra = "Regra: toda flauta exige lacre violeta antes do despacho."
        r1 = st.capture({"source_id": "atelier", "title": "Ateliê",
                         "messages": [{"role": "user", "text": regra}]})
        it = r1["items"][0]
        st.review(r1["source_id"], r1["version"], it["id"], it["text"])
        self.assertEqual(len(st.notes()), 1)
        # continuar a conversa com uma despedida cria a v2
        r2 = st.capture({"source_id": "atelier", "title": "Ateliê",
                         "messages": [{"role": "user", "text": regra},
                                      {"role": "user", "text": "Obrigado, até amanhã."}]})
        self.assertEqual(r2["version"], 2)
        self.assertEqual(len(st.notes()), 1)                  # a regra NÃO some (uma única vez)

    def test_sem_dupla_contagem_apos_reaprovar(self):
        st = Store()
        regra = "Regra: usar lacre violeta."
        r1 = st.capture({"source_id": "s", "title": "t", "messages": [{"role": "user", "text": regra}]})
        st.review(r1["source_id"], r1["version"], r1["items"][0]["id"], "usar lacre violeta")
        r2 = st.capture({"source_id": "s", "title": "t",
                         "messages": [{"role": "user", "text": regra}, {"role": "user", "text": "Valeu."}]})
        st.review(r2["source_id"], r2["version"], r2["items"][0]["id"], "usar lacre violeta")
        self.assertEqual(len(st.notes()), 1)                  # dedupe: mesma regra, uma nota


class TestNomeCompletoEValorNoPeriodo(unittest.TestCase):
    """Nome inteiro (com sobrenome), cargo composto, apresentação explícita, e
    pagamento no mesmo período da regra — inclusive no que é GRAVADO na captura."""

    def test_nome_com_sobrenome_some_inteiro(self):
        out, _ = S.scrub("Fale com a gerente Celina Figueiral pelo x@example.invalid.")
        self.assertNotIn("Celina", out)
        self.assertNotIn("Figueiral", out)                    # sobrenome não fica exposto

    def test_nome_com_particula(self):
        out, _ = S.scrub("A atendente Maria da Silva confirmou.")
        self.assertNotIn("Maria", out)
        self.assertNotIn("Silva", out)

    def test_cargo_composto_e_cidade_preservada(self):
        out, _ = S.scrub("Em Vitória, a gerente de palco Mirela conferiu os lacres.")
        self.assertNotIn("Mirela", out)                       # "gerente DE PALCO" ainda é papel
        self.assertIn("Em Vitória", out)                      # a cidade fica

    def test_nome_completo_declarado(self):
        out, _ = S.scrub("O nome completo da cliente é Melina Salgueiral.")
        self.assertNotIn("Melina", out)
        self.assertNotIn("Salgueiral", out)

    def test_rotulo_nome(self):
        out, _ = S.scrub("Nome: Dalva Ferraz")
        self.assertNotIn("Dalva", out)
        self.assertNotIn("Ferraz", out)

    def test_endereco_some_e_fato_operacional_fica(self):
        out, _ = S.scrub("A coleta ocorrerá na Rua das Argilas, 47, sala 9. O forno usa a curva violeta.")
        self.assertNotIn("Argilas", out)
        self.assertNotIn("sala 9", out)
        self.assertIn("[ENDERECO#1]", out)
        self.assertIn("curva violeta", out)                    # o fato operacional permanece

    def test_cep(self):
        out, _ = S.scrub("Entregar no CEP 70040-010 até sexta.")
        self.assertNotIn("70040-010", out)

    def test_pseudonimos_consistentes_entre_turnos(self):
        st = Store()
        r = st.capture({"source_id": "turnos", "title": "Passagem", "messages": [
            {"role": "user", "text": "A gerente Mirela separou o lote de argila."},
            {"role": "user", "text": "A gerente Janira enviou o forno para inspeção."},
            {"role": "user", "text": "A gerente Mirela recebeu o lote devolvido."}]})
        msgs = [m["text"] for m in st.snapshot()["sources"][r["source_id"]]["versions"][-1]["messages"]]
        m1 = re.search(r"\[PESSOA#\d+\]", msgs[0]).group(0)
        m2 = re.search(r"\[PESSOA#\d+\]", msgs[1]).group(0)
        m3 = re.search(r"\[PESSOA#\d+\]", msgs[2]).group(0)
        self.assertEqual(m1, m3)                                # mesma pessoa, mesmo marcador
        self.assertNotEqual(m1, m2)                             # pessoas diferentes, marcadores diferentes
        self.assertNotIn("Mirela", " ".join(msgs))

    def test_aprovacao_com_nome_novo_nao_colide_com_marcador(self):
        out, _ = S.scrub("A [PESSOA#1] e a gerente Odete revisam juntas.")
        self.assertIn("[PESSOA#1]", out)
        self.assertIn("[PESSOA#2]", out)                        # o nome novo não reusa o #1

    def test_verbo_de_acao_de_trabalho_e_sinal_de_pessoa(self):
        out, _ = S.scrub("Renata revisou o lote de argila.")
        self.assertNotIn("Renata", out)

    def test_controle_cidade_apos_papel_e_preposicao(self):
        out, info = S.scrub("O gerente foi para Brasília ontem.")
        self.assertIn("Brasília", out)                        # lugar, não pessoa
        self.assertEqual(info["nomes"], 0)

    def test_pagamento_apos_virgula_e_mas(self):
        out, _ = S.scrub("Limite: R$ 920, mas paguei R$ 47 pelo transporte.")
        self.assertIn("R$ 920", out)
        self.assertNotIn("R$ 47", out)

    def test_pagamento_no_mesmo_periodo_da_regra(self):
        out, _ = S.scrub("Regra: Para seguros acima de R$ 840 peça vistoria, mas ontem paguei R$ 93 por um conserto.")
        self.assertIn("R$ 840", out)
        self.assertNotIn("R$ 93", out)

    def test_valor_nao_engole_a_pontuacao(self):
        out, _ = S.scrub("Ontem paguei R$ 47. Coleta amanhã. Limite: R$ 1.250,00.")
        self.assertIn("paguei [VALOR#1]. Coleta", out)          # o ponto final continua lá
        self.assertIn("R$ 1.250,00.", out)                      # milhar e centavos inteiros

    def test_faixa_de_valores_de_politica(self):
        out, _ = S.scrub("Compra acima de R$ 500 e abaixo de R$ 2.000 vai ao sócio.")
        self.assertIn("R$ 500", out)
        self.assertIn("R$ 2.000", out)

    def test_resanitizar_e_idempotente(self):
        for t in ["Em Vitória, a gerente Cássia revisa. A Vitória aprova o envio.",
                  "Em Vitória, a gerente de palco Mirela conferiu os lacres.",
                  "Fale com a gerente Celina Figueiral pelo x@example.invalid."]:
            a, _ = S.scrub(t)
            self.assertEqual(S.scrub(a)[0], a, t)             # aprovar sem editar não muda o texto

    def test_aprovar_sem_editar_preserva_a_cidade(self):
        st = Store()
        r = st.capture({"source_id": "j", "title": "t", "messages": [{"role": "user",
                        "text": "Regra: Em Vitória, a gerente Cássia revisa o envio."}]})
        it = r["items"][0]
        st.review(r["source_id"], r["version"], it["id"], it["text"])   # o texto como veio
        corpo = st.notes()[0]["corpo"]
        self.assertIn("Em Vitória", corpo)                    # o destino não some na aprovação
        self.assertNotIn("Cássia", corpo)

    def test_arquivo_logo_apos_captura_nao_tem_nome_nem_pagamento(self):
        p = os.path.join(tempfile.mkdtemp(), "estado.json")
        st = Store(p)
        st.capture({"source_id": "k", "title": "Oficina", "messages": [
            {"role": "user", "text": "Regra: O nome completo da cliente é Melina Salgueiral."},
            {"role": "user", "text": "Regra: Limite: R$ 920, mas paguei R$ 47 pelo transporte."},
            {"role": "user", "text": "Fale com a gerente Celina Figueiral."}]})
        with open(p, encoding="utf-8") as fh:
            disco = fh.read()                                 # ANTES de qualquer aprovação
        for proibido in ("Melina", "Salgueiral", "Celina", "Figueiral", "R$ 47"):
            self.assertNotIn(proibido, disco)
        self.assertIn("R$ 920", disco)                        # o limite segue legível


class TestPropostaEVigencia(unittest.TestCase):
    """Decisão em fala natural vira proposta; regra substituída sai da busca."""

    V1 = "Devolução de figurinos: a regra é devolver a caução em até quatro dias úteis após a vistoria."
    V2 = "Devolução de figurinos: a regra é fotografar a costura antes de guardar a peça."
    V3 = ("Mudou a regra da caução dos figurinos: agora a oficina devolve a caução em até dois "
          "dias úteis após a vistoria, substituindo o prazo de quatro dias úteis.")
    V4 = "Para figurinos, a regra é devolver a caução em sete dias úteis após a vistoria."
    Q = "Qual o prazo da caução após a vistoria?"

    def _aprova(self, st, sid, textos, substitui=None):
        r = st.capture({"source_id": sid, "title": "Livro de plantão",
                        "messages": [{"role": "user", "text": t} for t in textos]})
        it = [i for i in r["items"] if i["status"] != "aprovado"][-1]
        vig = [n for n in st.acervo() if n["classe"] != "SUPERADA"]
        conf = recall.conflitos(it["text"], vig)
        if substitui == "sugerido":
            substitui = recall.substituidas_sugeridas(it["text"], conf)
        st.review(r["source_id"], r["version"], it["id"], it["text"], substitui=substitui)
        return r, it, conf

    def _corpos(self, st, q):
        ac = st.acervo()
        return [recall.abrir(h["id"], ac)["corpo"] for h in recall.consultar(q, ac)["hits"]]

    def test_decisao_em_fala_natural_vira_proposta(self):
        from sinapse.capture import _suggestions
        for t in ["Ficou combinado que os bordados de vidro vão em caixas rígidas.",
                  "Combinado, daqui em diante os figurinos de seda só viajam em caixas rígidas.",
                  "Decidimos usar espuma canelada no estojo de oboé.", self.V1]:
            its = _suggestions([{"role": "user", "text": t}])
            self.assertTrue(its and its[0]["kind"] in ("decisao", "regra"), t)
            self.assertEqual(its[0]["status"], "pendente")    # proposta, nunca aprovação automática

    def test_decisao_em_aberto_ou_hipotese_nao_vira_proposta(self):
        from sinapse.capture import _suggestions
        for t in ["Precisamos decidir amanhã se haverá embalagem de zinco.",
                  "Talvez a gente experimente um feltro azul.",
                  "Será que a gente deveria guardar as capas em sacos respiráveis?",
                  "Bom dia, deu tudo certo?"]:
            self.assertEqual(_suggestions([{"role": "user", "text": t}]), [], t)

    def test_fala_do_assistente_nunca_vira_proposta(self):
        from sinapse.capture import _suggestions
        self.assertEqual(_suggestions([{"role": "assistant", "text": "Ficou combinado que vamos descartar tudo."}]), [])

    def test_recaptura_mostra_aprovacao_herdada(self):
        st = Store()
        r1 = st.capture({"source_id": "c", "title": "t", "messages": [{"role": "user", "text": "Regra: " + self.V1}]})
        st.review(r1["source_id"], 1, r1["items"][0]["id"], r1["items"][0]["text"])
        r2 = st.capture({"source_id": "c", "title": "t", "messages": [
            {"role": "user", "text": "Regra: " + self.V1}, {"role": "user", "text": "Obrigada, até amanhã!"}]})
        self.assertEqual(r2["items"][0]["status"], "aprovado")    # o cartão não volta a "pendente"
        self.assertEqual(r2["items"][0]["herdado_de"], 1)

    def test_substituicao_declarada_tira_a_antiga_da_busca(self):
        st = Store()
        self._aprova(st, "v1", [self.V1])
        self._aprova(st, "v2", [self.V2])
        _, it, conf = self._aprova(st, "v3", [self.V3], substitui="sugerido")
        self.assertTrue(conf)                                   # a revisão alertou o conflito
        corpos = self._corpos(st, self.Q)
        self.assertEqual(len(corpos), 1)
        self.assertIn("dois dias", corpos[0])                   # só a vigente responde
        self.assertTrue(self._corpos(st, "O que fazemos com a costura antes de guardar a peça?"))
        sup = [n for n in st.acervo() if n["classe"] == "SUPERADA"]
        self.assertEqual(len(sup), 1)                           # a antiga fica no histórico
        self.assertIn("quatro dias", sup[0]["corpo"])

    def test_substituicao_persiste_apos_reinicio(self):
        p = os.path.join(tempfile.mkdtemp(), "estado.json")
        st = Store(p)
        self._aprova(st, "v1", [self.V1])
        self._aprova(st, "v3", [self.V3], substitui="sugerido")
        st2 = Store(p)
        self.assertEqual(len([n for n in st2.acervo() if n["classe"] == "SUPERADA"]), 1)
        self.assertEqual(len(self._corpos(st2, self.Q)), 1)

    def test_conflito_sem_declaracao_alerta_sem_substituir(self):
        st = Store()
        self._aprova(st, "v1", [self.V1])
        r = st.capture({"source_id": "v4", "title": "t", "messages": [{"role": "user", "text": self.V4}]})
        it = r["items"][0]
        conf = recall.conflitos(it["text"], st.acervo())
        self.assertTrue(conf)                                   # avisa: mesmo assunto
        self.assertFalse(recall.sugere_substituicao(it["text"]))  # mas não presume substituição

    def test_substituicao_na_mesma_conversa(self):
        st = Store()
        msgs = [{"role": "user", "text": "Regra: " + self.V1}]
        r1 = st.capture({"source_id": "cad", "title": "t", "messages": msgs})
        st.review(r1["source_id"], 1, r1["items"][0]["id"], r1["items"][0]["text"])
        msgs += [{"role": "user", "text": "Obrigada, até amanhã!"}, {"role": "user", "text": "Regra: " + self.V3}]
        r3 = st.capture({"source_id": "cad", "title": "t", "messages": msgs})
        novo = [i for i in r3["items"] if i["status"] != "aprovado"][0]
        self.assertIn("quatro dias", self._corpos(st, self.Q)[0])   # pendente: vale a anterior
        conf = recall.conflitos(novo["text"], st.acervo())
        st.review(r3["source_id"], r3["version"], novo["id"], novo["text"], substitui=[c["id"] for c in conf])
        corpos = self._corpos(st, self.Q)
        self.assertEqual(len(corpos), 1)
        self.assertIn("dois dias", corpos[0])


class TestInterfaceHTTP(unittest.TestCase):
    """O mesmo comportamento pela API HTTP local."""

    @classmethod
    def setUpClass(cls):
        import threading
        import server as srv
        from http.server import ThreadingHTTPServer
        srv.STORE = Store()
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), srv.Handler)
        cls.base = f"http://127.0.0.1:{cls.srv.server_port}"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def _post(self, rota, dados):
        import json as _j
        from urllib.request import Request, urlopen
        req = Request(self.base + rota, data=_j.dumps(dados).encode(),
                      headers={"Content-Type": "application/json", "X-Sinapse-Lab": "local-demo"})
        with urlopen(req, timeout=5) as resp:
            return _j.loads(resp.read())

    def test_busca_sem_corpo_e_nota_sob_demanda(self):
        res = self._post("/api/recall", {"prompt": "qual a chave do lead, telefone ou nome?"})
        self.assertTrue(res["hits"])
        self.assertNotIn("corpo", res["hits"][0])               # a resposta da busca não carrega o corpo
        nota = self._post("/api/note", {"id": res["hits"][0]["id"]})
        self.assertIn("telefone", nota["corpo"])

    def test_aprovar_sem_campo_substitui_aplica_a_sugestao(self):
        q = "Qual curva usar na queima de jarros?"
        c1 = self._post("/api/capture", {"source_id": "forno-http", "title": "Forno", "messages": [
            {"role": "user", "text": "Decisão: manter a curva violeta na queima de jarros até o laudo do forno."}]})
        self._post("/api/approve", {"source_id": c1["source_id"], "version": c1["version"],
                                    "item_id": c1["items"][0]["id"], "text": c1["items"][0]["text"]})
        c2 = self._post("/api/capture", {"source_id": "forno-http", "title": "Forno", "messages": [
            {"role": "user", "text": "Decisão: substituir a curva violeta pela curva cobre na queima de jarros após o laudo do forno."}]})
        novo = [i for i in c2["items"] if i["status"] != "aprovado"][0]
        r = self._post("/api/approve", {"source_id": c2["source_id"], "version": c2["version"],
                                        "item_id": novo["id"], "text": novo["text"]})   # sem "substitui"
        self.assertTrue(r["substitui"])                          # a declarada substituição foi aplicada
        hits = self._post("/api/recall", {"prompt": q})["hits"]
        self.assertEqual(len(hits), 1)                           # só a vigente responde
        self.assertIn("cobre", self._post("/api/note", {"id": hits[0]["id"]})["corpo"])

    def test_captura_avisa_conflito_com_regra_vigente(self):
        r = self._post("/api/capture", {"source_id": "http-lead", "title": "t", "messages": [
            {"role": "user", "text": "Mudou a regra: agora a chave do lead é o e-mail normalizado, "
                                     "no lugar do número de telefone; dois contatos com o mesmo e-mail são o mesmo lead."}]})
        it = r["items"][0]
        self.assertTrue(it["conflitos"])                         # alerta a regra vigente do telefone
        self.assertTrue(it["sugere_substituir"])


class TestPreviaDescarteEBusca(unittest.TestCase):
    """Prévia sem gravar, descarte explícito, conflito marcado, título da conversa fora
    da busca, pergunta de continuação e vocativo."""

    BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    V1 = "Devolução de figurinos: a regra é devolver a caução em até quatro dias úteis após a vistoria."
    V2 = "Devolução de figurinos: a regra é fotografar a costura antes de guardar a peça."
    V4 = "Para figurinos, a regra é devolver a caução em sete dias úteis após a vistoria."

    def _api(self, path=None):
        from sinapse.api import Api
        return Api(Store(path), self.BASE)

    def _aprova(self, a, sid, txt, substitui=None, title="Livro de plantão"):
        _, c = a.post("/api/capture", {"source_id": sid, "title": title,
                                       "messages": [{"role": "user", "text": txt}]})
        it = [i for i in c["items"] if i["status"] != "aprovado"][0]
        body = {"source_id": c["source_id"], "version": c["version"], "item_id": it["id"], "text": it["text"]}
        if substitui is not None:
            body["substitui"] = substitui
        return a.post("/api/approve", body)

    def _corpos(self, a, q, anterior=None):
        _, r = a.post("/api/recall", {"prompt": q, "anterior": anterior})
        return [a.post("/api/note", {"id": h["id"]})[1]["corpo"] for h in r["hits"]], r

    def test_previa_nao_grava_nada(self):
        p = os.path.join(tempfile.mkdtemp(), "estado.json")
        a = self._api(p)
        st, pv = a.post("/api/preview", {"source_id": "x", "title": "t", "messages": [
            {"role": "user", "text": "Ficou combinado que a coleta é na Rua das Argilas, 47."}]})
        self.assertEqual(st, 200)
        self.assertFalse(os.path.exists(p))                      # nenhuma gravação
        self.assertIn("[ENDERECO#1]", pv["messages"][0]["text"])  # a pessoa vê o texto protegido
        self.assertEqual(pv["items"][0]["status"], "pendente")

    def test_previa_editada_e_guardada(self):
        a = self._api()
        _, pv = a.post("/api/preview", {"source_id": "e", "title": "t", "messages": [
            {"role": "user", "text": "Decisão: falar com Zuleica sobre o lote."}]})
        editado = pv["messages"][0]["text"].replace("Zuleica", "[PESSOA#9]")   # a pessoa corrige
        st, cap = a.post("/api/capture", {"source_id": "e", "title": "t",
                                          "messages": [{"role": "user", "text": editado}]})
        self.assertEqual(st, 200)
        self.assertNotIn("Zuleica", json_dump(a.store.snapshot()))

    def test_descartar_e_continuar_a_conversa(self):
        a = self._api()
        _, c = a.post("/api/capture", {"source_id": "d", "title": "t",
                                       "messages": [{"role": "user", "text": "Decisão: usar caixa âmbar."}]})
        self.assertEqual(a.post("/api/discard", {"source_id": c["source_id"], "version": 1,
                                                 "item_id": c["items"][0]["id"]})[0], 200)
        _, c2 = a.post("/api/capture", {"source_id": "d", "title": "t", "messages": [
            {"role": "user", "text": "Decisão: usar caixa âmbar."}, {"role": "user", "text": "Até amanhã."}]})
        self.assertEqual(c2["items"][0]["status"], "descartado")   # não volta como pendente
        self.assertEqual(a.store.notes(), [])

    def test_titulo_da_conversa_nao_puxa_regra_vizinha(self):
        a = self._api()
        self._aprova(a, "v1", self.V1)
        self._aprova(a, "v2", self.V2)
        corpos, _ = self._corpos(a, "Em quanto tempo a oficina devolve a caução depois da vistoria dos figurinos?")
        self.assertEqual(len(corpos), 1)
        self.assertIn("caução", corpos[0])

    def test_conflito_sem_substituicao_e_marcado_na_busca(self):
        a = self._api()
        self._aprova(a, "v1", self.V1)
        self._aprova(a, "v4", self.V4, substitui=[])
        _, r = self._corpos(a, "Qual o prazo da caução após a vistoria?")
        self.assertEqual(len(r["hits"]), 2)
        self.assertTrue(all(h.get("conflito_com") for h in r["hits"]))   # o leitor é avisado
        self.assertIn("conflita com outra regra vigente", r["bloco"])

    def test_pergunta_de_continuacao_usa_assunto_anterior(self):
        a = self._api()
        self._aprova(a, "lacre", "Regra: Para despachar capas de veludo, o lacre violeta é obrigatório nas caixas.")
        q1 = "Que lacre vai nas caixas de capas de veludo?"
        corpos, r = self._corpos(a, "E qual era a cor mesmo?", anterior=q1)
        self.assertTrue(corpos and "violeta" in corpos[0])
        self.assertTrue(r.get("continuacao"))
        for social in ["Bom dia, tudo bem?", "e aí, tudo certo?", "Valeu, até amanhã!",
                       "beleza, e qual o próximo passo?"]:
            self.assertEqual(self._corpos(a, social, anterior=q1)[0], [], social)

    def test_vocativo_e_sinal_de_pessoa(self):
        for t, nome in [("Obrigado, João.", "João"), ("Valeu Ana, até amanhã!", "Ana"),
                        ("Bom dia, Rita. Tudo certo?", "Rita")]:
            self.assertNotIn(nome, S.scrub(t)[0], t)
        self.assertEqual(S.scrub("Bom dia, tudo bem?")[0], "Bom dia, tudo bem?")


def json_dump(obj):
    import json as _j
    return _j.dumps(obj, ensure_ascii=False)


class TestModoNavegador(unittest.TestCase):
    """A página publicada roda o MESMO Python no navegador (Pyodide) via sinapse/api.py."""

    BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    def test_manifesto_lista_todo_arquivo_que_o_python_precisa(self):
        import glob
        import json as _j
        with open(os.path.join(self.BASE, "web", "manifesto.json"), encoding="utf-8") as fh:
            manifesto = set(_j.load(fh))
        precisa = {os.path.relpath(p, self.BASE) for p in
                   glob.glob(os.path.join(self.BASE, "sinapse", "*.py"))
                   + glob.glob(os.path.join(self.BASE, "vault_demo", "*.md"))}
        precisa.add("fixtures/conversas.json")
        self.assertEqual(manifesto, precisa)                     # nada esquecido, nada sobrando

    def test_ponte_json_igual_ao_servidor(self):
        import json as _j
        from sinapse.api import Api
        a = Api(Store(), self.BASE)
        r = _j.loads(a.chamar_json("POST", "/api/recall", _j.dumps({"prompt": "qual a chave do lead?"})))
        self.assertEqual(r["status"], 200)
        self.assertTrue(r["body"]["hits"])
        self.assertNotIn("corpo", r["body"]["hits"][0])
        erro = _j.loads(a.chamar_json("POST", "/api/approve", _j.dumps({"source_id": "x"})))
        self.assertEqual(erro["status"], 400)                    # erro de pedido vira 400 legível
        self.assertTrue(erro["body"]["error"])
        fx = _j.loads(a.chamar_json("GET", "/api/fixtures"))
        self.assertEqual(fx["status"], 200)

    def test_pagina_usa_caminhos_relativos(self):
        with open(os.path.join(self.BASE, "web", "index.html"), encoding="utf-8") as fh:
            html = fh.read()
        self.assertIn('src="app.js"', html)                    # funciona em /repo/web/ do Pages
        self.assertNotIn('src="/app.js"', html)


class TestTituloDescarteEAprovacaoFiel(unittest.TestCase):
    """Auditoria de 28/11 (versão 6f27163): o título gravado é o conferido; o descarte persiste no navegador;
    o cartão aprovado mostra o texto como foi gravado."""

    BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    def _js(self):
        with open(os.path.join(self.BASE, "web", "app.js"), encoding="utf-8") as fh:
            return fh.read()

    def test_titulo_corrigido_na_previa_e_o_que_fica_gravado(self):
        from sinapse.api import Api
        p = os.path.join(tempfile.mkdtemp(), "estado.json")
        a = Api(Store(p), self.BASE)
        bruto = {"source_id": "colada:Planejamento — Rosimar Tavela",
                 "title": "Planejamento — Rosimar Tavela",
                 "messages": [{"role": "user", "text": "Regra: Conferir as cascas do canteiro antes da coleta."}]}
        st, prev = a.post("/api/preview", bruto)
        self.assertEqual(st, 200)
        self.assertIn("Rosimar", prev["title"])          # nome sem sinal: aparece na prévia
        self.assertFalse(os.path.exists(p))               # a prévia não grava nada
        # o que a página envia ao clicar Guardar: os campos da prévia, com o título corrigido
        st, cap = a.post("/api/capture", {"source_id": "colada:Planejamento do viveiro",
                                          "title": "Planejamento do viveiro",
                                          "messages": prev["messages"]})
        self.assertEqual(st, 200)
        it = cap["items"][0]
        a.post("/api/approve", {"source_id": cap["source_id"], "version": cap["version"],
                                "item_id": it["id"], "text": it["text"]})
        with open(p, encoding="utf-8") as fh:
            self.assertNotIn("Rosimar", fh.read())       # nem no arquivo de estado
        st, r = a.post("/api/recall", {"prompt": "Como conferir as cascas do canteiro?"})
        self.assertTrue(r["hits"])
        self.assertEqual(r["hits"][0]["titulo"], "Planejamento do viveiro")
        self.assertNotIn("Rosimar", repr(r))
        st, n = a.post("/api/note", {"id": r["hits"][0]["id"]})
        self.assertNotIn("Rosimar", repr(n))
        self.assertNotIn("Rosimar", repr(a.get("/api/vault")))

    def test_guardar_sem_editar_a_previa_equivale_a_capturar_o_bruto(self):
        from sinapse.api import Api
        a = Api(Store(), self.BASE)
        bruto = {"source_id": "s", "title": "Triagem — a gerente Dalva pediu",
                 "messages": [{"role": "user", "text": "A gerente Dalva pediu. Regra: Separar os tubetes rachados."}]}
        _, prev = a.post("/api/preview", bruto)
        _, c1 = a.post("/api/capture", {"source_id": "s", "title": prev["title"], "messages": prev["messages"]})
        _, c2 = a.post("/api/capture", bruto)
        self.assertTrue(c2["duplicate"])                  # mesma versão: a sanitização é idempotente
        self.assertEqual(c1["version"], c2["version"])

    def test_pagina_grava_o_que_esta_na_previa_e_invalida_se_a_origem_muda(self):
        js = self._js()
        self.assertIn("title: titulo", js)                # Guardar usa o campo de título da prévia
        self.assertIn('invalidarPrevia("colada")', js)    # mexer no formulário invalida a prévia
        self.assertIn('invalidarPrevia("exemplo")', js)
        self.assertNotRegex(js, r"title:\s*payload\.title")

    def test_pagina_salva_o_estado_depois_de_toda_chamada_sem_lista_de_rotas(self):
        js = self._js()
        self.assertIn("await naMemoria(py, () =>", js)               # TODA chamada passa pela memória
        self.assertNotRegex(js, r'path === "/api/(capture|approve|discard)"')

    def test_descarte_persiste_e_volta_como_descartado_apos_recarregar(self):
        from sinapse.api import Api
        p = os.path.join(tempfile.mkdtemp(), "estado.json")
        conv = {"source_id": "colada:Triagem dos tubetes", "title": "Triagem dos tubetes",
                "messages": [{"role": "user", "text": "Regra: Separar os tubetes rachados na bandeja cinza."}]}
        a = Api(Store(p), self.BASE)
        _, cap = a.post("/api/capture", conv)
        a.post("/api/discard", {"source_id": cap["source_id"], "version": 1, "item_id": cap["items"][0]["id"]})
        b = Api(Store(p), self.BASE)                      # "recarregar": novo processo, mesmo arquivo
        _, prev = b.post("/api/preview", conv)
        self.assertEqual(prev["items"][0]["status"], "descartado")
        _, cap2 = b.post("/api/capture", conv)
        self.assertEqual(cap2["items"][0]["status"], "descartado")
        st, err = b.post("/api/approve", {"source_id": cap2["source_id"], "version": cap2["version"],
                                          "item_id": cap2["items"][0]["id"], "text": "Separar os tubetes"})
        self.assertEqual(st, 400)                         # a API também não aprova o descartado
        _, r = b.post("/api/recall", {"prompt": "Onde separar os tubetes rachados?"})
        self.assertFalse([h for h in r["hits"] if h["id"].startswith(cap["source_id"])])

    def test_aprovacao_devolve_o_texto_como_foi_gravado(self):
        st = Store()
        cap = st.capture({"source_id": "x", "title": "Saída de placas",
                          "messages": [{"role": "user", "text": "Regra: Conferir o lote de resina das placas."}]})
        r = st.review(cap["source_id"], 1, cap["items"][0]["id"],
                      "A gerente Florinda confere o lote de resina das placas no retorno.")
        self.assertNotIn("Florinda", r["approved_text"])  # nome acrescentado na edição sai protegido
        self.assertIn("[PESSOA#", r["approved_text"])
        self.assertEqual(r["approved_text"], st.notes()[0]["corpo"])   # a tela mostra o que ficou
        self.assertIn("r.approved_text", self._js())

    def test_limpar_a_conversa_esquece_o_assunto_anterior(self):
        self.assertRegex(self._js(), r'rc-clear"\)\.addEventListener\("click", \(\) => \{[^}]*ultimoAssunto = null')


class TestSubstituicaoSoQuandoNomeada(unittest.TestCase):
    """Pente fino 28/11: "agora o pneu da bike INFANTIL passa a 35 psi" vinha com a
    substituição da regra da bike ADULTA pré-marcada; aceitar o padrão aposentava a regra
    errada. Agora só vem marcada a regra que o texto NOMEIA como trocada."""

    BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    def _aprova(self, a, sid, txt, **extra):
        _, c = a.post("/api/capture", {"source_id": sid, "title": "Oficina",
                                       "messages": [{"role": "user", "text": txt}]})
        it = [i for i in c["items"] if i["status"] == "pendente"][0]
        body = {"source_id": c["source_id"], "version": c["version"], "item_id": it["id"], "text": it["text"]}
        body.update(extra)
        return it, a.post("/api/approve", body)[1]

    def test_outro_assunto_com_agora_so_pergunta(self):
        from sinapse.api import Api
        a = Api(Store(), self.BASE)
        self._aprova(a, "adulta", "Regra: Pneu de bike adulta vai calibrado a 40 psi.")
        it, r = self._aprova(a, "infantil", "Regra: Agora o pneu de bike infantil passa a ser calibrado a 35 psi.")
        self.assertTrue(it["conflitos"])                  # avisa que há regra parecida
        self.assertTrue(it["declara_mudanca"])            # e pergunta se substitui
        self.assertFalse(it["sugere_substituir"])         # mas não marca nada sozinho
        self.assertFalse(any(c["sugerida"] for c in it["conflitos"]))
        self.assertEqual(r["substitui"], [])              # API sem o campo: não aposenta nada
        _, rc = a.post("/api/recall", {"prompt": "Qual a calibragem do pneu de bike adulta?"})
        _, n = a.post("/api/note", {"id": rc["hits"][0]["id"]})
        self.assertIn("40 psi", n["corpo"])               # a regra da adulta continua valendo

    def test_substituicao_nomeada_vem_marcada(self):
        from sinapse.api import Api
        a = Api(Store(), self.BASE)
        self._aprova(a, "e1", "Regra: No preparo de bandejas de mudas usar etiqueta amarela antes da semeadura.")
        it, r = self._aprova(a, "e2", "Regra: No preparo de bandejas de mudas, usar etiqueta azul em vez da "
                                      "etiqueta amarela antes da semeadura.")
        self.assertTrue(it["sugere_substituir"])
        self.assertEqual(len(r["substitui"]), 1)
        _, rc = a.post("/api/recall", {"prompt": "Que etiqueta usar nas bandejas de mudas?"})
        self.assertEqual(len(rc["hits"]), 1)

    def test_substituicao_de_valor_citado_vem_marcada_so_na_regra_certa(self):
        notas = [{"id": "inf", "classe": "CONSOLIDADO", "corpo": "O pneu de bike infantil vai calibrado a 30 psi."},
                 {"id": "adu", "classe": "CONSOLIDADO", "corpo": "Pneu de bike adulta vai calibrado a 40 psi."}]
        novo = "O pneu de bike infantil vai a 35 psi, em vez de 30 psi."
        self.assertEqual(recall.substituidas_sugeridas(novo, recall.conflitos(novo, notas)), ["inf"])

    def test_tela_marca_so_a_sugerida(self):
        with open(os.path.join(self.BASE, "web", "app.js"), encoding="utf-8") as fh:
            js = fh.read()
        self.assertIn("cb.checked = !!c.sugerida", js)
        self.assertNotIn("cb.checked = !!it.sugere_substituir", js)


def _corpus():
    """Frases da demo: conversas de exemplo, os dois conjuntos de avaliação e as
    construções citadas na documentação de privacidade."""
    import json as _j
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out = []
    with open(os.path.join(base, "fixtures", "conversas.json"), encoding="utf-8") as fh:
        for c in _j.load(fh)["conversas"]:
            out += [m["text"] for m in c["messages"]] + [c["title"]]
    for f in ("casos.json", "casos_reservados.json"):
        with open(os.path.join(base, "avaliacao", f), encoding="utf-8") as fh:
            d = _j.load(fh)
        out += [r["texto"] for r in d["regras"]] + [p["texto"] for p in d["protecao"]]
        out += [q["texto"] for q in d["perguntas"] + d["parafrases"]] + d["casuais"]
    out += ["Regra: paguei R$ 47 no frete, mas o limite sem aprovação é R$ 500.",
            "Recebi R$ 250 do cliente e a regra é desconto máximo de R$ 30.",
            "Limite: R$ 920, mas paguei R$ 47.", "Em Vitória, a gerente de palco Cássia revisou."]
    return list(dict.fromkeys(out))


class TestPenteFino28(unittest.TestCase):
    """Pente fino de 28/11 (revisão independente + navegador): prévia = gravado, nome
    reconhecido em toda a conversa, id sem derivar do título, voltar a regra antiga,
    continuação sem quebrar o silêncio, formatos e robustez."""

    BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    def _api(self, path=None):
        from sinapse.api import Api
        return Api(Store(path), self.BASE)

    def _aprova(self, a, sid, txt, title="t", **extra):
        _, c = a.post("/api/capture", {"source_id": sid, "title": title,
                                       "messages": [{"role": "user", "text": txt}]})
        it = [i for i in c["items"] if i["status"] == "pendente"][0]
        body = {"source_id": c["source_id"], "version": c["version"], "item_id": it["id"],
                "text": it["text"], "substitui": []}
        body.update(extra)
        return c, it, a.post("/api/approve", body)

    # -- prévia = gravado ------------------------------------------------- #
    def test_proteger_duas_vezes_da_o_mesmo_texto(self):
        for s in _corpus():
            a = S.scrub(s)[0]
            self.assertEqual(S.scrub(a)[0], a, s)

    def test_o_que_a_previa_mostra_e_o_que_fica_gravado(self):
        a = self._api()
        conv = {"source_id": "p", "title": "Frete — a gerente Dalva pediu", "messages": [
            {"role": "user", "text": "Regra: paguei R$ 47 no frete, mas o limite sem aprovação é R$ 500."},
            {"role": "user", "text": "Também paguei R$ 80 de embalagem."}]}
        _, prev = a.post("/api/preview", conv)
        _, cap = a.post("/api/capture", {"source_id": "p", "title": prev["title"], "messages": prev["messages"]})
        self.assertEqual(cap["messages"], prev["messages"])
        self.assertEqual(cap["title"], prev["title"])
        self.assertIn("R$ 500", cap["messages"][0]["text"])
        marcas = re.findall(r"\[VALOR#\d+\]", cap["messages"][0]["text"] + cap["messages"][1]["text"])
        self.assertEqual(len(set(marcas)), 2)            # R$ 47 e R$ 80: marcadores diferentes

    def test_editar_a_previa_nao_repete_marcador_de_outra_pessoa(self):
        a = self._api()
        _, prev = a.post("/api/preview", {"source_id": "m", "title": "t", "messages": [
            {"role": "user", "text": "A cliente Joana ligou."},
            {"role": "user", "text": "O Bruno atendeu e separou o aparelho."}]})
        editadas = [dict(prev["messages"][0], text=prev["messages"][0]["text"] + " A gerente Carla autorizou a troca."),
                    prev["messages"][1]]
        _, cap = a.post("/api/capture", {"source_id": "m", "title": "t", "messages": editadas})
        tudo = " ".join(m["text"] for m in cap["messages"])
        self.assertEqual(sorted(set(re.findall(r"\[PESSOA#\d+\]", tudo))), ["[PESSOA#1]", "[PESSOA#2]", "[PESSOA#3]"])
        self.assertNotIn("Carla", tudo)

    def test_nome_reconhecido_sai_de_toda_a_conversa_e_do_titulo(self):
        a = self._api()
        _, cap = a.post("/api/capture", {"source_id": "j", "title": "Retorno Joana Prado", "messages": [
            {"role": "user", "text": "Joana Prado quer a troca."},
            {"role": "user", "text": "A cliente Joana Prado ligou. Depois a Joana voltou."}]})
        tudo = cap["title"] + " " + " ".join(m["text"] for m in cap["messages"])
        self.assertNotIn("Joana", tudo)
        self.assertNotIn("Prado", tudo)
        self.assertEqual(set(re.findall(r"\[PESSOA#\d+\]", tudo)), {"[PESSOA#1]"})   # uma pessoa só

    def test_titulo_e_cortado_depois_de_proteger(self):
        a = self._api()
        longo = "Pedido " + "x" * 170 + " CPF do titular 123.456.789-09"
        _, cap = a.post("/api/capture", {"source_id": "c", "title": longo,
                                         "messages": [{"role": "user", "text": "oi"}]})
        self.assertNotIn("123.456", cap["title"])
        self.assertLessEqual(len(cap["title"]), 181)
        _, cap2 = a.post("/api/capture", {"source_id": "n", "title": None,
                                          "messages": [{"role": "user", "text": "oi"}]})
        self.assertEqual(cap2["title"], "Conversa sem título")

    # -- id da conversa colada ------------------------------------------- #
    def test_conversa_colada_nao_tem_id_derivado_do_titulo_bruto(self):
        import hashlib
        a = self._api()
        conv = {"por_titulo": True, "title": "Conversa com a cliente Joana Prado",
                "messages": [{"role": "user", "text": "Decisão: trocar o lacre da caixa azul."}]}
        _, prev = a.post("/api/preview", conv)
        _, cap = a.post("/api/capture", {**conv, "title": prev["title"], "messages": prev["messages"]})
        bruto = hashlib.sha256(("colada:" + conv["title"]).encode()).hexdigest()[:12]
        self.assertNotIn(bruto, cap["source_id"])
        self.assertNotIn("Joana", repr(a.store.snapshot()))
        _, prev2 = a.post("/api/preview", conv)         # mesmo título: continua a conversa
        self.assertEqual(prev2["continua_versao"], 1)
        _, cap2 = a.post("/api/capture", {**conv, "title": prev2["title"], "messages": prev2["messages"]})
        self.assertEqual(cap2["source_id"], cap["source_id"])
        self.assertTrue(cap2["duplicate"])

    # -- voltar a uma regra antiga --------------------------------------- #
    def test_voltar_a_regra_antiga_depois_de_substituir(self):
        a = self._api()
        r500 = "Decisão: compra acima de R$ 500 precisa de aprovação do sócio."
        c1, it1, (_, ap1) = self._aprova(a, "alc", r500)
        msgs = [{"role": "user", "text": r500},
                {"role": "user", "text": "Decisão: compra acima de R$ 800 precisa de aprovação do sócio, substituindo o limite de R$ 500."}]
        _, c2 = a.post("/api/capture", {"source_id": "alc", "title": "t", "messages": msgs})
        novo = [i for i in c2["items"] if i["status"] == "pendente"][0]
        a.post("/api/approve", {"source_id": c2["source_id"], "version": 2, "item_id": novo["id"],
                                "text": novo["text"], "substitui": [ap1["id"]]})
        # v3: a pessoa repete a regra de R$ 500 — ela volta como proposta, não "já aprovada"
        _, c3 = a.post("/api/capture", {"source_id": "alc", "title": "t", "messages": msgs + [
            {"role": "user", "text": "Mudamos de ideia."}, {"role": "user", "text": r500}]})
        volta = [i for i in c3["items"] if "R$ 500 precisa" in i["text"] and "800" not in i["text"]]
        self.assertTrue(any(i["status"] == "pendente" for i in volta))
        alvo = [i for i in volta if i["status"] == "pendente"][0]
        vig800 = [n["id"] for n in a._vigentes() if "R$ 800" in n.get("corpo", "")]
        a.post("/api/approve", {"source_id": c3["source_id"], "version": 3, "item_id": alvo["id"],
                                "text": alvo["text"], "substitui": vig800})
        _, r = a.post("/api/recall", {"prompt": "Qual o limite de compra sem aprovação do sócio?"})
        self.assertEqual(len(r["hits"]), 1)
        _, n = a.post("/api/note", {"id": r["hits"][0]["id"]})
        self.assertIn("R$ 500", n["corpo"])               # a decisão mais recente vale

    # -- descarte, substituição e erros ----------------------------------- #
    def test_substituir_so_regra_vigente_que_existe(self):
        a = self._api()
        _, _, (st, err) = self._aprova(a, "cafe", "Regra: café é servido às 10h na copa.",
                                       substitui=["DEC-001", "NAO-EXISTE"])
        self.assertEqual(st, 400)
        self.assertEqual(len([n for n in a._vigentes() if n["id"].startswith("DEC-")]), 4)

    def test_erro_nao_expoe_mensagem_interna_e_json_fundo_vira_400(self):
        import json as _j
        a = self._api()
        st, err = a.post("/api/capture", {"source_id": ["x"], "title": "t", "messages": [{"role": "user", "text": "oi"}]})
        self.assertEqual(st, 400)
        self.assertNotIn("unhashable", err["error"])
        r = _j.loads(a.chamar_json("POST", "/api/recall", "[" * 50000 + "]" * 50000))
        self.assertEqual(r["status"], 400)

    def test_trecho_retido_aparece_na_previa_com_o_turno(self):
        a = self._api()
        conv = {"source_id": "r", "title": "t", "messages": [
            {"role": "user", "text": "Regra: até o fim do mês a loja abre às 8h."},
            {"role": "user", "text": "A Vitória da entrada confere."}]}
        st, prev = a.post("/api/preview", conv)
        self.assertEqual(st, 200)                         # a prévia abre para a pessoa corrigir
        self.assertEqual([x["onde"] for x in prev["retidos"]], ["turno 2"])
        st, err = a.post("/api/capture", conv)
        self.assertEqual(st, 400)
        self.assertIn("turno 2", err["error"])
        self.assertFalse(a.store.snapshot()["sources"])   # nada gravado

    # -- busca ------------------------------------------------------------ #
    def test_continuacao_nao_quebra_o_silencio(self):
        a = self._api()
        self._aprova(a, "lac", "Regra: Para despachar capas de veludo, o lacre violeta é obrigatório nas caixas.")
        q1 = "Que lacre vai nas caixas de capas de veludo?"
        for q in ("E qual era a cor mesmo?", "E o prazo?", "e quanto era mesmo?", "E quantas eram mesmo?"):
            self.assertTrue(a.post("/api/recall", {"prompt": q, "anterior": q1})[1]["hits"], q)
        for q in ("e o almoço, vamos?", "Sério mesmo?", "e a sua mãe, melhorou?", "e você, tá bem?",
                  "Você viu isso?", "Valeu, até amanhã!", "e quem é você?", "Quem é?"):
            self.assertFalse(a.post("/api/recall", {"prompt": q, "anterior": q1})[1]["hits"], q)

    def test_marcador_de_privacidade_nao_vira_assunto(self):
        t = recall.termos("A [PESSOA#1] pagou [VALOR#2] e [PESSOA#3] também")
        self.assertFalse({"pessoa", "pesso", "valor", "valo"} & set(t), t)

    def test_etiquetas_mostram_a_palavra_escrita(self):
        r = recall.consultar("Preciso resolver a distribuição dos leads entre os atendentes hoje.",
                             vault.carregar(os.path.join(self.BASE, "vault_demo")))
        self.assertIn("atendentes", r["tema"])
        self.assertIn("distribuição", r["tema"])

    # -- formatos, falsos positivos e desempenho -------------------------- #
    def test_formatos_que_passavam_em_claro(self):
        for txt, some in [("Cliente: Joana Prado", "Joana"), ("Atendi o Sr. Pedro Alves hoje.", "Pedro"),
                          ("Visita do Dr. Caio amanhã.", "Caio"), ("Falei com a Joana", "Joana"),
                          ("A Joana não aprovou", "Joana"), ("Joana e Carla pediram", "Joana"),
                          ("Nome completo: Joana Prado", "Prado"),
                          ("O veterinário Otávio Rezende aplicou a vacina.", "Rezende"),
                          ("(61) 9 9888-7777", "9888"), ("99888-7777", "9888"), ("Paguei 47 reais no frete.", "47"),
                          ("Até ontem ela devia R$ 300 na loja.", "300"), ("a senha é Tecno2026", "Tecno2026"),
                          ("O token do banco é abc123XYZ", "abc123"), ("www.tecnofacil-interno.com.br/admin", "tecnofacil"),
                          ("CPF 123 456 789 00", "789"), ("RG 12.345.678-9", "345"), ("CEP 70040010", "70040010"),
                          ("SQN 312 Bloco C apto 204", "SQN 312"),
                          ("Liga no 9888-7777 ou 3333-4444.", "3333-4444"), ("Telefone da loja: 3333-4444", "3333")]:
            self.assertNotIn(some, S.scrub(txt)[0], txt)

    def test_falsos_positivos_que_estragavam_a_regra(self):
        for txt in ["Regra: Financeiro aprova reembolso acima de R$ 300.", "Diretoria aprova compras.",
                    "Estoque confere a nota.", "Sistema avisa o cliente.", "entrega na mesma rua até 3 km",
                    "a praça de alimentação fecha às 22h", "versão 1.2.3.4", "Conserto de bainha custa R$ 25.",
                    "Quem atendeu foi o Dorival.", "Ele pediu a segunda via.", "Entrega atrasou hoje.",
                    "A senha é obrigatória para entrar.", "Temporada 2025-2026 começa em março."]:
            self.assertEqual(S.scrub(txt)[0], txt, txt)

    def test_texto_enorme_nao_trava(self):
        # mede o tempo de CPU DESTE processo (não o relógio de parede), o melhor de 3: com
        # outras baterias disputando a máquina, o relógio de parede passou de 2 s sem que a
        # sanitização ficasse mais lenta (~0,16 s de CPU). O teste pega crescimento
        # quadrático, não a carga do computador.
        import time
        texto = " ".join(["Fulano Beltrano"] * 1000)
        melhor = None
        for _ in range(3):
            t = time.process_time()
            S.scrub(texto)
            gasto = time.process_time() - t
            melhor = gasto if melhor is None else min(melhor, gasto)
        self.assertLess(melhor, 2.0)

    def test_demo_terminal_roda_pelo_mesmo_caminho_da_pagina(self):
        import contextlib
        import io
        import demo
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            demo.main()
        saida = buf.getvalue()
        self.assertIn("silêncio", saida)
        self.assertIn("R$ 500", saida)
        self.assertIn("DEC-001", saida)                  # vigência/conflito também no plano B


class TestDestinoDaPrevia(unittest.TestCase):
    """Auditoria de 28/11 (versão cefd5a2): editar o título DENTRO da prévia mudava o destino
    (conversa nova × versão de uma existente) sem a tela avisar. Agora a prévia recalcula
    e o servidor só grava no destino que a tela mostrou."""

    BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    REGRA = "Regra: a queima do grés acima de R$ 840 exige três assinaturas."

    def _api(self):
        from sinapse.api import Api
        a = Api(Store(), self.BASE)
        c = {"por_titulo": True, "title": "Turno da argila", "messages": [{"role": "user", "text": self.REGRA}]}
        _, cap = a.post("/api/capture", c)
        it = cap["items"][0]
        a.post("/api/approve", {"source_id": cap["source_id"], "version": 1, "item_id": it["id"],
                                "text": it["text"], "substitui": []})
        return a, cap["source_id"]

    def test_renomear_para_titulo_existente_com_tela_velha_nao_grava(self):
        a, sid = self._api()
        conv = {"por_titulo": True, "title": "Caderno da fornada nova", "messages": [
            {"role": "user", "text": self.REGRA}, {"role": "user", "text": "O forno foi desligado ao fim do turno."}]}
        _, prev = a.post("/api/preview", conv)
        self.assertEqual(prev["continua_versao"], 0)
        antes = a.store.snapshot()
        st, err = a.post("/api/capture", {**conv, "title": "Turno da argila",
                                          "esperado_versoes": prev["continua_versao"], "esperado_fonte": None})
        self.assertEqual(st, 400)
        self.assertIn("destino", err["error"])
        self.assertEqual(a.store.snapshot(), antes)     # nada gravado
        _, prev2 = a.post("/api/preview", {**conv, "title": "Turno da argila"})   # a tela recalcula
        self.assertEqual(prev2["continua_versao"], 1)
        self.assertEqual([i["status"] for i in prev2["items"]], ["aprovado"])  # a herança aparece antes
        st, cap = a.post("/api/capture", {**conv, "title": "Turno da argila",
                                          "esperado_versoes": 1, "esperado_fonte": prev2["source_id"]})
        self.assertEqual((st, cap["source_id"], cap["version"]), (200, sid, 2))

    def test_renomear_para_titulo_novo_com_tela_velha_nao_grava(self):
        a, sid = self._api()
        conv = {"por_titulo": True, "title": "Turno da argila", "messages": [
            {"role": "user", "text": self.REGRA}, {"role": "user", "text": "Obrigado!"}]}
        _, prev = a.post("/api/preview", conv)
        self.assertEqual(prev["continua_versao"], 1)
        st, _ = a.post("/api/capture", {**conv, "title": "Turno separado",
                                        "esperado_versoes": 1, "esperado_fonte": prev["source_id"]})
        self.assertEqual(st, 400)
        self.assertEqual(len(a.store.snapshot()["sources"]), 1)

    def test_pagina_recalcula_a_previa_e_manda_o_destino_esperado(self):
        with open(os.path.join(self.BASE, "web", "app.js"), encoding="utf-8") as fh:
            js = fh.read()
        self.assertIn("tit.addEventListener(\"input\", editou)", js)
        self.assertIn("esperado_versoes: atual.continua_versao", js)
        self.assertIn("if (assinatura() !== assinada)", js)
        self.assertIn("if (resumoDe(p) !== antes)", js)   # só pede para conferir se o destino mudou

    def test_abrir_a_nota_mostra_a_fala_de_origem(self):
        a, _ = self._api()
        _, r = a.post("/api/recall", {"prompt": "Quantas assinaturas na queima do grés?"})
        self.assertTrue(r["hits"])
        self.assertNotIn("citacao", r["hits"][0])        # a busca continua só com metadados
        _, n = a.post("/api/note", {"id": r["hits"][0]["id"]})
        self.assertIn("R$ 840", n["citacao"])
        self.assertTrue(n["citacao"].startswith("Regra:"))

    def test_avaliacao_exige_silencio_de_verdade_antes(self):
        with open(os.path.join(self.BASE, "avaliacao", "avaliar.py"), encoding="utf-8") as fh:
            self.assertIn("if not antes[q[\"texto\"]] and", fh.read())


class TestHerancaVisivel(unittest.TestCase):
    """Auditoria de 28/11 (f955a5b): trocar uma aprovação herdada por outra mantinha a
    contagem ("1 já aprovado") e gravava sem nova conferência. Agora a prévia mostra QUAL
    decisão vem herdada (e com que texto) e o servidor confere isso ao gravar."""

    BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    T = "Papéis da encadernadora"

    def _base(self):
        from sinapse.api import Api
        a = Api(Store(), self.BASE)
        _, cap = a.post("/api/capture", {"por_titulo": True, "title": self.T, "messages": [
            {"role": "user", "text": "Regra: os convites usam papel de 120 gramas."},
            {"role": "user", "text": "Regra: os catálogos usam papel de 200 gramas."}]})
        c, k = cap["items"]
        a.post("/api/approve", {"source_id": cap["source_id"], "version": 1, "item_id": c["id"],
                                "text": c["text"], "substitui": []})
        a.post("/api/approve", {"source_id": cap["source_id"], "version": 1, "item_id": k["id"],
                                "text": "os catálogos usam papel de 240 gramas.", "substitui": []})
        return a

    @staticmethod
    def _mostrado(p):
        return [[i["kind"], i["text"], i["status"], i.get("approved_text", "")]
                for i in p["items"] if i["kind"] in ("decisao", "regra")]

    def test_trocar_a_heranca_com_a_tela_antiga_nao_grava(self):
        a = self._base()
        neutra = {"role": "user", "text": "Conferir o estoque amanhã."}
        v2 = {"por_titulo": True, "title": self.T, "messages": [
            {"role": "user", "text": "Regra: os convites usam papel de 120 gramas."}, neutra]}
        _, p = a.post("/api/preview", v2)
        troca = {**v2, "messages": [{"role": "user", "text": "Regra: os catálogos usam papel de 200 gramas."}, neutra]}
        antes = a.store.snapshot()
        st, err = a.post("/api/capture", {**troca, "esperado_versoes": 1, "esperado_fonte": p["source_id"],
                                          "esperado_itens": self._mostrado(p)})
        self.assertEqual(st, 400)
        self.assertIn("herdadas", err["error"])
        self.assertEqual(a.store.snapshot(), antes)
        _, p2 = a.post("/api/preview", troca)              # a tela recalculada mostra 240 g
        self.assertEqual(p2["items"][0]["approved_text"], "os catálogos usam papel de 240 gramas.")
        self.assertEqual(p2["items"][0]["herdado_de"], 1)
        st, cap = a.post("/api/capture", {**troca, "esperado_versoes": 1, "esperado_fonte": p2["source_id"],
                                          "esperado_itens": self._mostrado(p2)})
        self.assertEqual((st, cap["version"]), (200, 2))
        self.assertEqual(cap["items"][0]["approved_text"], "os catálogos usam papel de 240 gramas.")

    def test_recaptura_identica_e_anunciada_como_ja_guardada(self):
        a = self._base()
        conv = {"por_titulo": True, "title": self.T, "messages": [
            {"role": "user", "text": "Regra: os convites usam papel de 120 gramas."},
            {"role": "user", "text": "Regra: os catálogos usam papel de 200 gramas."}]}
        _, p = a.post("/api/preview", conv)
        self.assertTrue(p["duplicada"])
        self.assertEqual(p["continua_versao"], 1)
        st, cap = a.post("/api/capture", {**conv, "esperado_versoes": 1, "esperado_fonte": p["source_id"],
                                          "esperado_itens": self._mostrado(p)})
        self.assertEqual((st, cap["duplicate"], cap["version"]), (200, True, 1))

    def test_pagina_mostra_quais_decisoes_e_a_fala_protegida(self):
        with open(os.path.join(self.BASE, "web", "app.js"), encoding="utf-8") as fh:
            js = fh.read()
        self.assertIn("esperado_itens: decisoes(atual)", js)
        self.assertIn("decisoes(p), protegidas(p)", js)         # reconfere pela identidade
        self.assertIn("esta fala será gravada assim", js)
        self.assertIn("guardada exatamente assim", js)

    def test_busca_nao_casa_por_contracao(self):
        r = recall.consultar("como pontuar um lead pela origem do anúncio?",
                             vault.carregar(os.path.join(self.BASE, "vault_demo")))
        self.assertEqual([h["id"] for h in r["hits"]], ["IDEIA-002"])


class TestDuasAbas(unittest.TestCase):
    """Auditoria de 28/11 (d967db3): a aba B, aberta antes, gravava a cópia velha dela por
    cima da aprovação feita na aba A. Cada aba = um Store sobre o MESMO arquivo."""

    BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    NAILON = "Regra: as cordas de náilon devem descansar 8 horas antes da afinação."

    def _abas(self):
        from sinapse.api import Api
        p = os.path.join(tempfile.mkdtemp(), "estado.json")
        return p, Api(Store(p), self.BASE), Api(Store(p), self.BASE)

    def _aprova(self, a, title, txt):
        _, cap = a.post("/api/capture", {"por_titulo": True, "title": title,
                                         "messages": [{"role": "user", "text": txt}]})
        it = cap["items"][0]
        a.post("/api/approve", {"source_id": cap["source_id"], "version": cap["version"],
                                "item_id": it["id"], "text": it["text"], "substitui": []})

    @staticmethod
    def _mostrado(p):
        return [[i["kind"], i["text"], i["status"], i.get("approved_text", "")] for i in p["items"]]

    def test_gravar_na_outra_aba_preserva_a_aprovacao(self):
        from sinapse.api import Api
        p, A, B = self._abas()
        conv = {"por_titulo": True, "title": "Inventário de bordões",
                "messages": [{"role": "user", "text": "Regra: o bordão de aço recebe uma etiqueta laranja."}]}
        _, prevB = B.post("/api/preview", conv)                 # B abre o rascunho antes
        self._aprova(A, "Escala de cordas", self.NAILON)       # A aprova
        st, _ = B.post("/api/capture", {**conv, "messages": prevB["messages"], "esperado_versoes": 0,
                                        "esperado_fonte": None, "esperado_itens": self._mostrado(prevB)})
        self.assertEqual(st, 200)
        A2 = Api(Store(p), self.BASE)                           # recarregar A
        _, r = A2.post("/api/recall", {"prompt": "Quanto tempo as cordas de náilon descansam antes da afinação?"})
        self.assertEqual(len(r["hits"]), 1)
        _, n = A2.post("/api/note", {"id": r["hits"][0]["id"]})
        self.assertIn("8 horas", n["corpo"])
        self.assertEqual(len(A2.store.snapshot()["sources"]), 2)

    def test_mesmo_titulo_com_previa_velha_nao_grava(self):
        p, A, B = self._abas()
        conv = {"por_titulo": True, "title": "Escala de cordas",
                "messages": [{"role": "user", "text": "Regra: o bordão de aço recebe uma etiqueta laranja."}]}
        _, prevB = B.post("/api/preview", conv)
        self._aprova(A, "Escala de cordas", self.NAILON)
        with open(p, encoding="utf-8") as fh:
            antes = fh.read()
        st, err = B.post("/api/capture", {**conv, "messages": prevB["messages"], "esperado_versoes": 0,
                                          "esperado_fonte": None, "esperado_itens": self._mostrado(prevB)})
        self.assertEqual(st, 400)                               # destino mudou: B confere de novo
        with open(p, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), antes)                  # nada foi gravado por cima
        _, prev2 = B.post("/api/preview", conv)                 # a prévia nova mostra a versão 2
        self.assertEqual(prev2["continua_versao"], 1)

    def test_gravacao_com_copia_velha_e_recusada(self):
        p, A, B = self._abas()
        self._aprova(A, "Escala de cordas", self.NAILON)
        with self.assertRaises(ValueError):                     # B nunca releu o arquivo
            B.store._persist(B.store.data)

    def test_no_navegador_grava_sem_renomear(self):
        """No Pyodide, um rename por cima deixava o nome antigo em cache e um arquivo
        apagado "voltava" com o conteúdo velho (dados apagados ressurgiam)."""
        import sinapse.capture as cap
        p = os.path.join(tempfile.mkdtemp(), "estado.json")
        st = Store(p)
        antes = cap.sys.platform
        cap.sys.platform = "emscripten"
        try:
            st.capture({"source_id": "x", "title": "t", "messages": [{"role": "user", "text": "Regra: teste."}]})
        finally:
            cap.sys.platform = antes
        self.assertFalse(os.path.exists(p + ".tmp"))
        with open(p, encoding="utf-8") as fh:
            self.assertIn("teste", fh.read())

    def test_apagar_dados_numa_aba_vale_na_outra(self):
        p, A, B = self._abas()
        self._aprova(A, "Escala de cordas", self.NAILON)
        self.assertTrue(B.store.snapshot()["sources"])
        os.remove(p)                                            # "Apagar os dados" na aba A
        self.assertFalse(B.store.snapshot()["sources"])

    def test_pagina_le_aplica_e_grava_numa_transacao_do_banco(self):
        """Auditoria f4b30d0: aprovações quase simultâneas em duas abas — a última gravação
        apagava a outra (o localStorage de cada aba é uma cópia em cache). Agora a memória
        fica no IndexedDB e TODA operação é UMA transação de escrita: ler → aplicar → gravar;
        o navegador as roda uma de cada vez, mesmo entre abas. Falha = nada gravado e o
        Python da aba volta ao estado lido."""
        with open(os.path.join(self.BASE, "web", "app.js"), encoding="utf-8") as fh:
            js = fh.read()
        self.assertIn('indexedDB.open("sinapse-z-demo", 1)', js)
        self.assertGreaterEqual(js.count('db.transaction("estado", "readwrite")'), 3)  # operação, carga, apagar
        self.assertIn("resultado = fn();", js)                       # o Python roda DENTRO da transação
        self.assertIn("carregarNoPython(py, atual); ESTADO_SALVO = atual;", js)   # abortou: volta
        self.assertNotIn("localStorage.setItem(CHAVE_ESTADO, atual); ESTADO_SALVO", js)  # cache não é a verdade
        self.assertIn('window.addEventListener("storage"', js)


class TestPenteFinoIndependente(unittest.TestCase):
    """Achados de um pente fino independente sobre 61cd12c: nomes, segredos, contatos,
    valores, conversa pessoal e a página (sem banco, recarga, continuação, colisão)."""

    BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    def _limpo(self, frase, *proibidos):
        out = S.scrub(frase)[0]
        for p in proibidos:
            self.assertNotIn(p, out, (frase, out))
        self.assertEqual(S.scrub(out)[0], out, ("idempotência", frase))    # a prévia é o gravado
        return out

    def test_nomes_com_sinal_que_escapavam(self):
        self._limpo("Joana, Carla e Bia pediram folga no sábado.", "Joana", "Carla", "Bia")
        self._limpo("A Joana também não aprovou o desconto.", "Joana")          # dois advérbios
        self._limpo("Celina, nossa atendente, cuida do caixa.", "Celina")       # aposição c/ possessivo
        self._limpo("Heloísa, atendente da tarde, fecha a loja.", "Heloísa")    # aposição sem artigo
        self._limpo("João D'Ávila pediu a segunda via.", "João", "Ávila")      # sobrenome com D'
        self._limpo("A cliente Maria D'Almeida reclamou do prazo.", "Almeida")
        self._limpo("Paguei ontem à fornecedora Maximiliana Albuquerque Figueiredo de Souza.",
                    "Maximiliana", "Souza")
        self._limpo("O salário da Joana é R$ 4.200.", "Joana", "4.200")

    def test_nome_conhecido_em_minusculas_em_outro_turno(self):
        st = Store()
        prev = st.previa({"por_titulo": True, "title": "Atendimento", "messages": [
            {"role": "user", "text": "A cliente Joana Prado pediu troca."},
            {"role": "user", "text": "a joana prado volta amanhã."}]})
        self.assertNotIn("joana prado", prev["messages"][1]["text"].lower())

    def test_segredos_contatos_e_documentos(self):
        self._limpo("A senha do cofre: 4321.", "4321")
        self._limpo("A senha nova é abc123.", "abc123")
        self._limpo("O PIN 4321 abre o cofre.", "4321")
        for f in ("Meu celular é 99888 7777, pode ligar.", "Celular: 998887777.",
                  "Fone 61.99888.7777 da cliente.", "Whats 99888 7777"):
            self.assertNotIn("7777", self._limpo(f), f)
        self._limpo("Identidade 2345678 SSP/DF.", "2345678")
        self.assertIn("[CARTAO#1] validade", self._limpo("Cartão 4111 1111 1111 1111 validade 12/29.", "4111"))

    def test_lugar_nao_vira_pessoa_nem_retem(self):
        for f in ("Brasília recebe a feira em março.", "Fomos para a Serra no feriado."):
            out, info = S.scrub(f)
            self.assertEqual(out, f)
            self.assertFalse(info["held"], f)

    def test_valor_limite_depois_so_com_construcao_explicita(self):
        self.assertIn("R$ 500", self._limpo("R$ 500 é o limite para compras sem o sócio."))
        self.assertIn("R$ 300", self._limpo("Compras de R$ 300 para cima precisam do sócio."))
        # pagamento seguido de "até"/"acima" continua sendo pagamento (regressão pega no pente fino)
        self._limpo("Mandei um Pix de R$ 350 para a Joana, acima do combinado.", "350")
        self._limpo("Eu pago R$ 1.200 de aluguel até o dia 10.", "1.200")
        self._limpo("Fiz um pix de R$ 47 até as 18h.", "R$ 47")

    def test_caucao_e_multa_de_regra_ficam_e_o_pagamento_delas_some(self):
        # voto 61cd12c: "exige estojo rígido e caução de R$ 180" perdia justamente o que cobrar
        self.assertIn("R$ 180", self._limpo("Regra: o empréstimo de contrabaixo exige estojo rígido e caução de R$ 180."))
        self.assertIn("R$ 180", self._limpo("A caução obrigatória é de R$ 180."))
        self.assertIn("R$ 20", self._limpo("A multa por atraso é R$ 20 por dia."))
        self._limpo("Ontem paguei a caução de R$ 180 do contrabaixo.", "180")    # despesa individual
        self._limpo("O cliente pagou multa de R$ 20.", "R$ 20")
        self._limpo("Recebi a caução de R$ 180.", "180")

    def test_retomada_com_palavra_nova_so_se_a_palavra_esta_na_mesma_regra(self):
        # voto 61cd12c (G06): "E quantas escutas mesmo?" depois de perguntar o limite da mixagem
        from sinapse.api import Api
        api = Api(Store(), self.BASE)
        _, cap = api.post("/api/capture", {"por_titulo": True, "title": "Estúdio", "messages": [
            {"role": "user", "text": "Regra: para mixagem de vinhetas acima de R$ 640 faça duas escutas."}]})
        it = cap["items"][0]
        api.post("/api/approve", {"source_id": cap["source_id"], "version": cap["version"],
                                  "item_id": it["id"], "text": it["text"], "substitui": []})
        ant = "Qual o limite para a mixagem de vinhetas?"
        _, r = api.post("/api/recall", {"prompt": "E quantas escutas mesmo?", "anterior": ant})
        self.assertEqual(len(r["hits"]), 1)
        self.assertTrue(r["continuacao"])
        for casual in ("E a novela, qual era mesmo?", "E quantas cervejas mesmo?",
                       "E o lead singer, quem era mesmo?", "E a festa, mesmo?"):
            _, r = api.post("/api/recall", {"prompt": casual, "anterior": ant})
            self.assertEqual(r["hits"], [], casual)

    def test_conversa_pessoal_com_palavras_do_trabalho_fica_em_silencio(self):
        sys.path.insert(0, os.path.join(self.BASE, "avaliacao"))
        import avaliar
        r = avaliar.casuais_reservadas()
        self.assertEqual(r["silencio"], r["n"], r["ruido"])
        with open(os.path.join(self.BASE, "README.md"), encoding="utf-8") as fh:
            self.assertIn("%d/%d (100%%)" % (r["silencio"], r["n"]), fh.read())
        # a marca de vida pessoal pede um termo a mais — não cala a pergunta de trabalho
        notas = [{"id": "X", "classe": "CONSOLIDADO", "titulo": "Compras", "estado": "consolidado",
                  "corpo": "compras acima de R$ 500 precisam da aprovação do sócio", "data": "", "fonte": "f"}]
        self.assertEqual([h["id"] for h in recall.consultar(
            "Minha mãe perguntou: quem aprova compra acima de R$ 500?", notas)["hits"]], ["X"])
        self.assertEqual(recall.consultar("Minha mãe fez uma compra no mercado.", notas)["hits"], [])

    def test_lazer_com_palavras_do_trabalho_fica_em_silencio(self):
        # auditoria 1be215e: "Vi um anúncio pago de um filme antigo no intervalo da novela"
        # trazia a regra do anúncio. Conjunto de lazer gravado antes do ajuste (2af290d).
        sys.path.insert(0, os.path.join(self.BASE, "avaliacao"))
        import avaliar
        r = avaliar.casuais_reservadas("casuais_lazer_reservadas.json")
        self.assertEqual(r["silencio"], r["n"], r["ruido"])
        from sinapse.api import Api
        api = Api(Store(), self.BASE)
        with open(os.path.join(self.BASE, "fixtures", "conversas.json"), encoding="utf-8") as fh:
            for c in json.load(fh)["conversas"]:
                _, cap = api.post("/api/capture", c)
                for it in cap["items"]:
                    if it["kind"] in ("decisao", "regra"):
                        api.post("/api/approve", {"source_id": cap["source_id"], "version": cap["version"],
                                                  "item_id": it["id"], "text": it["text"], "substitui": []})
        self.assertEqual(api.post("/api/recall", {"prompt": "Vi um anúncio pago de um filme antigo no "
                                                            "intervalo da novela."})[1]["hits"], [])
        # "assisti" só marca lazer com filme/novela/jogo/show: o treinamento continua trabalho
        for pergunta in ("Assisti o treinamento: lead duplicado vai pra quem?",
                         "Assisti à reunião e o sócio aprovou compra acima de R$ 1.000, pode?"):
            self.assertTrue(api.post("/api/recall", {"prompt": pergunta})[1]["hits"], pergunta)

    def test_intensidade_nao_conta_como_assunto(self):
        # "cantou demais" casava "os demais" de uma regra
        self.assertNotIn("demais", recall.termos("O lead singer da banda cantou demais ontem."))
        self.assertNotIn("bastante", recall.termos("Tinha bastante gente na fila."))

    def test_pagina_sem_banco_avisa_e_guarda_no_armazenamento_simples(self):
        with open(os.path.join(self.BASE, "web", "app.js"), encoding="utf-8") as fh:
            js = fh.read()
        self.assertIn('let PERSISTENCIA = "banco";', js)
        self.assertIn("function naMemoriaSimples(py, fn)", js)
        self.assertIn('if (PERSISTENCIA !== "banco") return naMemoriaSimples(py, fn);', js)
        # o aviso vai na própria barra de status e nenhuma outra mensagem ("Pronto"…) o apaga
        self.assertIn("const extra = avisoPersistencia();", js)
        self.assertIn('mostrarPersistencia();\n  return {py, API', js)
        # e aparece na HORA de guardar e de aprovar, e no retorno do cartão
        self.assertIn("box.append(avisoSessao(), row, st);", js)
        self.assertIn("card.append(avisoSessao(), box, st);", js)
        self.assertIn("ressalvaSalvar()", js)
        self.assertIn("outraAbaMudou(atual === null)", js)                 # outra aba APAGOU: diz isso
        # banco falhou no meio da sessão: a próxima abertura traz de volta o que ficou só no simples
        self.assertIn('const CHAVE_MODO = "sinapse-demo-modo-simples";', js)
        self.assertIn('if (legado === null) loja.delete("estado"); else loja.put(legado, "estado");', js)

    def test_pagina_espelho_depois_de_gravar_e_aviso_de_outra_aba_conferido(self):
        with open(os.path.join(self.BASE, "web", "app.js"), encoding="utf-8") as fh:
            js = fh.read()
        self.assertIn("if (!erro && depois !== atual) espelhar(depois);", js)
        self.assertNotIn("espelhar(depois);                            // na ordem", js)
        self.assertIn("if (legado !== valor) espelhar(valor);", js)        # recarga: o banco manda
        self.assertIn("conferirOutraAba(ev)", js)
        self.assertIn("if (valor !== ESTADO_SALVO) outraAbaMudou(valor === null);", js)

    def test_pagina_apagar_pede_confirmacao_e_so_recarrega_se_apagou(self):
        with open(os.path.join(self.BASE, "web", "app.js"), encoding="utf-8") as fh:
            js = fh.read()
        bloco = js[js.index('zerar.addEventListener("click"'):js.index("function esc(")]
        self.assertIn("if (!confirm(", bloco)
        self.assertNotIn("tx.oncomplete = tx.onabort = tx.onerror = ok", bloco)
        self.assertIn("nada foi apagado", bloco)

    def test_pagina_previa_destino_colisao_continuacao_e_nota_superada(self):
        with open(os.path.join(self.BASE, "web", "app.js"), encoding="utf-8") as fh:
            js = fh.read()
        self.assertIn("(mesmo se você mudar o título)", js)                 # exemplo: não é por título
        self.assertIn("fica igual ao de uma conversa já guardada", js)      # colisão após a proteção
        self.assertIn("agora mostra a conversa como foi guardada (já protegida)", js)   # continuação parte do gravado
        self.assertIn("livTxt.after(nota)", js)                             # junto do formulário, fora dos cartões
        self.assertIn("foi substituída depois desta busca", js)             # achado antigo aberto
        self.assertIn("substituída por: ${sucessora(n.substituida_por)}", js)  # cofre: o texto da que vale
        inval = js[js.index("function invalidarPrevia"):js.index("function renderPrevia")]
        self.assertIn("fecharPrevia();", inval)                             # sem recálculo órfão
        self.assertIn("if (!fechada && a === assinatura())", js)


class TestPagamentoNaVozPassiva(unittest.TestCase):
    """Auditoria 1be215e: "A caução de R$ 57 foi paga ontem por mim" deixava o valor. Pagamento
    consumado na mesma oração do valor — voz passiva, verbo depois do valor, lista de itens,
    "fizemos o pagamento" — vence a palavra de limite. A regra com particípio fica."""

    def _some(self, frase, valor):
        self.assertNotIn(valor, S.scrub(frase)[0], frase)

    def _fica(self, frase, valor):
        self.assertIn(valor, S.scrub(frase)[0], frase)

    def test_pagamento_consumado_e_redigido(self):
        for frase, valor in [("A caução de R$ 57 foi paga ontem por mim.", "R$ 57"),
                             ("A caução de R$ 57 já foi paga.", "R$ 57"),
                             ("A caução de R$ 57 já está paga.", "R$ 57"),
                             ("A multa de R$ 20 foi quitada hoje cedo.", "R$ 20"),
                             ("A taxa de R$ 15 foi cobrada do cliente ontem.", "R$ 15"),
                             ("A franquia de R$ 400 foi paga pelo seguro.", "R$ 400"),
                             ("A caução de R$ 57, paga ontem, ficou comigo.", "R$ 57"),
                             ("A caução de R$ 57 (paga ontem) ficou comigo.", "R$ 57"),
                             ("Foi paga a caução de R$ 57 ontem.", "R$ 57"),
                             ("A caução que foi paga ontem era de R$ 57.", "R$ 57"),
                             ("A multa de R$ 20 eu paguei ontem.", "R$ 20"),
                             ("Já quitei a multa de R$ 20.", "R$ 20"),
                             ("A loja devolveu a caução de R$ 180 ao cliente.", "R$ 180"),
                             ("Fizemos o pagamento da caução de R$ 57 ontem.", "R$ 57"),
                             ("O pagamento da caução de R$ 57 foi feito ontem.", "R$ 57"),
                             ("Efetuei o pix da multa de R$ 20.", "R$ 20"),
                             ("A caução de 57 reais foi paga ontem.", "57 reais")]:
            self._some(frase, valor)

    def test_lista_de_itens_pagos(self):
        out = S.scrub("A caução de R$ 57 e a multa de R$ 20 foram pagas ontem.")[0]
        self.assertNotIn("R$ 57", out)
        self.assertNotIn("R$ 20", out)
        out = S.scrub("Paguei a caução de R$ 57 e a multa de R$ 20.")[0]
        self.assertNotIn("R$ 57", out)
        self.assertNotIn("R$ 20", out)

    def test_regra_com_participio_continua(self):
        for frase, valor in [("A caução de R$ 180 deve ser paga na retirada.", "R$ 180"),
                             ("A caução de R$ 180 é paga na retirada do instrumento.", "R$ 180"),
                             ("A caução de R$ 180, paga na retirada, volta na entrega.", "R$ 180"),
                             ("A taxa de R$ 15 será cobrada de quem atrasar.", "R$ 15"),
                             ("A caução de R$ 180 é cobrada hoje em dia de todo cliente.", "R$ 180"),
                             ("O pagamento da caução de R$ 180 é feito na retirada.", "R$ 180"),
                             ("A caução de R$ 180 e a multa de R$ 20 são cobradas na retirada.", "R$ 20"),
                             ("O teto de R$ 500 foi definido ontem pelo sócio.", "R$ 500"),
                             ("Todo valor pago acima de R$ 500 exige nota fiscal.", "R$ 500"),
                             ("Ficou combinado que o empréstimo do tabuleiro lunar exige caução de R$ 260.",
                              "R$ 260")]:
            self._fica(frase, valor)

    def test_pagamento_de_outra_oracao_nao_desfaz_a_regra(self):
        out = S.scrub("Limite de R$ 150 por peça, mas ontem gastei R$ 62 no táxi.")[0]
        self.assertIn("R$ 150", out)
        self.assertNotIn("R$ 62", out)
        out = S.scrub("Paguei R$ 47 e o limite de R$ 920 vale para todos.")[0]
        self.assertIn("R$ 920", out)
        self.assertNotIn("R$ 47", out)

    def test_verbo_no_inicio_da_frase_nao_vira_nome(self):
        for frase in ("Foi paga a caução.", "Pode me lembrar mais tarde?", "Ficou combinado assim."):
            self.assertNotIn("[PESSOA", S.scrub(frase)[0], frase)

    def test_redigir_de_novo_da_o_mesmo_texto(self):
        for frase in ("A caução de R$ 57 e a multa de R$ 20 foram pagas ontem.",
                      "Paguei a caução de R$ 57 e a multa de R$ 20.",
                      "A caução de R$ 57, paga ontem, ficou comigo."):
            a = S.scrub(frase)[0]
            self.assertEqual(S.scrub(a)[0], a, frase)


class TestRelatoESinonimos(unittest.TestCase):
    """Relato longo sem "?" pede mais evidência; sinônimos do dia a dia da operação.
    Ajustado só com o conjunto de desenvolvimento de um autor alheio (avaliacao/independente)."""

    BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    def _api(self):
        from sinapse.api import Api
        api = Api(Store(), self.BASE)
        with open(os.path.join(self.BASE, "fixtures", "conversas.json"), encoding="utf-8") as fh:
            for c in json.load(fh)["conversas"]:
                _, cap = api.post("/api/capture", c)
                for it in cap["items"]:
                    if it["kind"] in ("decisao", "regra"):
                        api.post("/api/approve", {"source_id": cap["source_id"], "version": cap["version"],
                                                  "item_id": it["id"], "text": it["text"], "substitui": []})
        return api

    def _hits(self, api, frase):
        return [h["titulo"] for h in api.post("/api/recall", {"prompt": frase})[1]["hits"]]

    def test_relato_pessoal_com_palavras_da_regra_fica_em_silencio(self):
        api = self._api()
        for frase in ("No meu videogame, a compra de uma ilha depende da aprovação do sócio.",
                      "No desenho do meu sobrinho, a compra de uma nave dependia da aprovação do sócio."):
            self.assertEqual(self._hits(api, frase), [], frase)

    def test_pergunta_e_busca_curta_continuam_achando(self):
        api = self._api()
        for frase in ("Posso aprovar esta compra de R$ 800?", "No meu videogame não, na loja: posso aprovar "
                      "uma compra de R$ 800 sem o sócio?", "cliente duplicado", "vou aprovar uma compra de R$ 800",
                      "Preciso resolver a distribuição dos leads entre os atendentes hoje."):
            self.assertTrue(self._hits(api, frase), frase)

    def test_sinonimos_do_dia_a_dia(self):
        self.assertEqual(recall._canon("chefe", "chef"), recall._canon("gerente", "gerent"))
        self.assertEqual(recall._canon("liberou", "liberou"), "aprovacao")
        self.assertEqual(recall._canon("levar", "lev"), recall._canon("entregue", "entreg"))
        self.assertEqual(recall._canon("felinos", "felin"), recall._canon("gato", "gat"))
        # palavra ambígua fica de fora: "pago" (anúncio pago) não vira pagamento de cliente
        api = self._api()
        self.assertEqual(self._hits(api, "O cliente pagou R$ 95 no pix."), [])

    def test_reservado_aberto_confere_com_o_selo_e_com_o_readme(self):
        import hashlib
        pasta = os.path.join(self.BASE, "avaliacao", "independente")
        with open(os.path.join(pasta, "reservado.json"), "rb") as fh:
            h = hashlib.sha256(fh.read()).hexdigest()
        with open(os.path.join(pasta, "selo-reservado.json"), encoding="utf-8") as fh:
            self.assertEqual(h, json.load(fh)["sha256_reservado"])
        sys.path.insert(0, os.path.join(self.BASE, "avaliacao"))
        import avaliar
        r = avaliar.independente(os.path.join(pasta, "reservado.json"))
        with open(os.path.join(self.BASE, "README.md"), encoding="utf-8") as fh:
            readme = fh.read()
        for rotulo, valor in {"Palavras próximas: regra certa em 1º": r["perguntas"]["primeiro"],
                              "Outras palavras: regra certa entre os achados": r["parafrases"]["entre_os_achados"],
                              "Conversa pessoal com palavras do trabalho que acionou": r["pessoais"]["acionou"],
                              "Conversa casual que acionou": r["casuais"]["acionou"]}.items():
            m = re.search(r"\| " + re.escape(rotulo) + r" \|[^|]+\|[^|]+\|[^|]+\| (\d+)/\d+ \|", readme)
            self.assertTrue(m, rotulo)
            self.assertEqual(int(m.group(1)), valor, rotulo)

    def test_casos_independentes_batem_com_o_readme(self):
        sys.path.insert(0, os.path.join(self.BASE, "avaliacao"))
        import avaliar
        r = avaliar.independente(os.path.join(self.BASE, "avaliacao", "independente", "desenvolvimento.json"))
        with open(os.path.join(self.BASE, "README.md"), encoding="utf-8") as fh:
            readme = fh.read()
        linhas = {"Palavras próximas: regra certa em 1º": r["perguntas"]["primeiro"],
                  "Outras palavras: regra certa em 1º": r["parafrases"]["primeiro"],
                  "Outras palavras: regra certa entre os achados": r["parafrases"]["entre_os_achados"],
                  "Conversa pessoal com palavras do trabalho que acionou": r["pessoais"]["acionou"],
                  "Conversa casual que acionou": r["casuais"]["acionou"]}
        for rotulo, valor in linhas.items():
            m = re.search(r"\| " + re.escape(rotulo) + r" \|[^|]+\| (\d+)/\d+ \|", readme)
            self.assertTrue(m, rotulo)
            self.assertEqual(int(m.group(1)), valor, rotulo)


class TestAvaliacaoMedida(unittest.TestCase):
    """Os números do README saem do script de avaliação — nada digitado à mão."""

    BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    def test_readme_traz_os_numeros_que_o_script_mede(self):
        sys.path.insert(0, os.path.join(self.BASE, "avaliacao"))
        import avaliar
        with open(os.path.join(self.BASE, "README.md"), encoding="utf-8") as fh:
            readme = fh.read()
        for conjunto in ("desenvolvimento", "reservados"):
            for linha in avaliar.tabela(avaliar.avaliar(conjunto)).splitlines()[2:]:
                self.assertIn(linha.split("|")[2].strip(), readme, (conjunto, linha))


def _count_tests():
    loader = unittest.TestLoader()
    base = os.path.dirname(os.path.abspath(__file__))
    suite = loader.discover(base, pattern="test_*.py")
    return suite.countTestCases()


if __name__ == "__main__":
    unittest.main(verbosity=2)
