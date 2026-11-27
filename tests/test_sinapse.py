# -*- coding: utf-8 -*-
"""Testes da demo Sinapse Z (stdlib unittest). Rode:  python3 -m unittest -v"""
import os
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
    """Revisão do júri, ponto 1: nome FORA do elenco, por sinal forte."""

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
    """Revisão do júri, ponto 2: valor de política ≠ pagamento."""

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
    """Revisão do júri, pontos 3 e 4: fora do roteiro e base pequena."""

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
        res = recall.consultar("vou aprovar uma compra de R$ 800, pode?", self.notes + st.notes())
        self.assertTrue(res["hits"])
        self.assertIn("R$ 500", res["hits"][0]["corpo"])     # valor preservado chega na recuperação


class TestAbrirNota(unittest.TestCase):
    """Revisão do júri, ponto 4: abrir a decisão e a fonte (sem LLM)."""

    @classmethod
    def setUpClass(cls):
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        cls.notes = vault.carregar(os.path.join(base, "vault_demo"))

    def test_hit_traz_corpo_e_fonte(self):
        r = recall.consultar("qual a chave do lead?", self.notes)
        self.assertTrue(r["hits"])
        h = r["hits"][0]
        self.assertTrue(h.get("corpo"))                        # dá pra abrir a nota
        self.assertTrue(h.get("fonte"))

    def test_bloco_do_agente_nao_traz_corpo(self):
        r = recall.consultar("como funciona a privacidade e o homógrafo?", self.notes)
        self.assertNotIn("fail-closed", recall.bloco(r))       # agente só vê metadados

    def test_ui_oferece_abrir_nota(self):
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(base, "web/app.js"), encoding="utf-8") as fh:
            self.assertIn("abrir decisão", fh.read())


class TestPersistencia(unittest.TestCase):
    """Revisão do júri, ponto 5: memória sobrevive ao reinício."""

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
    """Revisão do júri, ponto 6: rótulos honestos."""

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


class TestAstra(unittest.TestCase):
    """Rodada independente do Astra — bugs reproduzíveis."""

    def test_j02_cidade_nao_vira_pessoa_em_aposicao(self):
        # "Em Vitória, a gerente Cássia" — a aposição é da Cássia, não da cidade
        out, info = S.scrub("Em Vitória, a gerente Cássia revisa. A Vitória aprova o envio.")
        self.assertEqual(out.count("Vitória"), 1)             # a cidade (1ª) permanece
        self.assertGreaterEqual(info["nomes"], 2)             # Cássia + a pessoa "Vitória"

    def test_j02_controle_cidade_isolada(self):
        out, info = S.scrub("A oficina fica em Vitória desde março.")
        self.assertIn("Vitória", out)
        self.assertEqual(info["nomes"], 0)

    def test_j04_nome_apresentado_por_construcao(self):
        out, info = S.scrub("A cliente se chama Dalva. O contato é dalva@example.invalid.")
        self.assertNotIn("Dalva", out)                        # "se chama X" → nome
        self.assertIn("[EMAIL#1]", out)

    def test_c02_valor_nao_vaza_entre_frases(self):
        # "Limite" não pode preservar o pagamento da frase SEGUINTE
        out, _ = S.scrub("Limite: R$ 760. Paguei R$ 83.")
        self.assertIn("R$ 760", out)                          # constante da regra fica
        self.assertNotIn("R$ 83", out)                        # pagamento avulso redige
        self.assertIn("[VALOR#1]", out)

    def test_j03_duas_frases_separa_limite_de_pagamento(self):
        out, _ = S.scrub("Regra: acima de R$ 760,00 confira o lacre. Ontem paguei R$ 83,40 pelo frete.")
        self.assertIn("R$ 760,00", out)
        self.assertNotIn("83,40", out)

    def test_c03_regra_persiste_ao_continuar_conversa(self):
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

    def test_c03_sem_dupla_contagem_apos_reaprovar(self):
        st = Store()
        regra = "Regra: usar lacre violeta."
        r1 = st.capture({"source_id": "s", "title": "t", "messages": [{"role": "user", "text": regra}]})
        st.review(r1["source_id"], r1["version"], r1["items"][0]["id"], "usar lacre violeta")
        r2 = st.capture({"source_id": "s", "title": "t",
                         "messages": [{"role": "user", "text": regra}, {"role": "user", "text": "Valeu."}]})
        st.review(r2["source_id"], r2["version"], r2["items"][0]["id"], "usar lacre violeta")
        self.assertEqual(len(st.notes()), 1)                  # dedupe: mesma regra, uma nota


def _count_tests():
    loader = unittest.TestLoader()
    base = os.path.dirname(os.path.abspath(__file__))
    suite = loader.discover(base, pattern="test_*.py")
    return suite.countTestCases()


if __name__ == "__main__":
    unittest.main(verbosity=2)
