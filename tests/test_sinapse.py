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


if __name__ == "__main__":
    unittest.main(verbosity=2)
