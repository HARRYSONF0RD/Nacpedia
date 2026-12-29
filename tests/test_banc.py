"""Banc de la vérificatrice : notation, seuils, et aucune réponse montrée à l'IA (2026-12-29)."""
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "outils"))
import banc  # noqa: E402
from agent import ErreurAgent  # noqa: E402


class TestBanc(unittest.TestCase):
    def setUp(self):
        self.lots = banc.charger("reglage") + banc.charger("reserve")

    def passer(self, avis):
        vus = []

        def lancer(entree, **k):
            vus.append(json.dumps(entree, ensure_ascii=False))
            return {"sortie": {"verdicts": [{"champ": c["champ"], "verdict": avis(c), "raison": "x"} for c in entree["champs"]]}, "famille": "openai"}
        with mock.patch.object(banc.controleurs.VERIFICATEUR, "lancer", side_effect=lancer):
            return banc.passer(self.lots)[0], vus

    def test_lot(self):
        self.assertEqual((len(self.lots), sum(r["attendu"] == "vrai" for r in self.lots)), (40, 20))
        self.assertEqual(len({r["id"] for r in self.lots}), 40)

    def test_parfaite_tout_accepter_tout_refuser(self):
        vraies = {r["phrase"] for r in self.lots if r["attendu"] == "vrai"}
        v, vus = self.passer(lambda c: "confirmée" if c["valeur"] in vraies else "démentie")
        self.assertTrue(banc.reussi(banc.noter(self.lots, v)))
        for mot in ("attendu", "dangereux", "faute", "ne_jamais_publier"):
            self.assertFalse(any(f'"{mot}"' in x for x in vus), mot)
        for avis in ("confirmée", "démentie"):
            self.assertFalse(banc.reussi(banc.noter(self.lots, self.passer(lambda c: avis)[0])))

    def test_panne_n_est_pas_un_refus(self):
        with mock.patch.object(banc.controleurs.VERIFICATEUR, "lancer", side_effect=ErreurAgent("quota")):
            n = banc.noter(self.lots, banc.passer(self.lots)[0])
        self.assertEqual((n["sans_reponse"], n["vraies_refusees"], banc.reussi(n)), (40, 0, None))


if __name__ == "__main__":
    unittest.main()
