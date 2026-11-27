# -*- coding: utf-8 -*-
"""Testes da demo Sinapse Z (stdlib unittest). Rode:  python3 -m unittest -v"""
import os
import sys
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
