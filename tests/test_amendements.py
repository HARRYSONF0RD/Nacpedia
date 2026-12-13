"""Amendements (décision du fondateur du 2026-12-13) : bornes par script, unanimité législative, essai et retour."""
import json
import shutil
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "outils"))
import amendements as am  # noqa: E402


class Amendements(unittest.TestCase):
    def setUp(self):
        self.r = Path(tempfile.mkdtemp())
        (self.r / "config").mkdir()
        shutil.copy(RACINE / am.CONSTITUTION, self.r / am.CONSTITUTION)
        (self.r / "config" / "session.json").write_text(json.dumps({"budget_requetes": 40, "minutes_max": 90,
                                                                      "fiches_par_semaine": 4, "mode": "reel"}), encoding="utf-8")
        self.const = am.constitution(self.r)

    def tous_oui(self, id_dem, sauf=()):
        statut = None
        for n in list(self.const["votants"]) + list(self.const["veto"]):
            if n in sauf:
                continue
            statut = am.voter(id_dem, n, True, "ok", racine=self.r)
        return statut

    def test_bornes(self):
        v = lambda reg, a, n: am.verifier(reg, a, n, self.const)
        self.assertEqual(v("budget_requetes", 40, 44), [], "souple +10 % : permis")
        self.assertTrue(v("budget_requetes", 40, 45), "souple +12,5 % en une fois : refusé")
        self.assertEqual(v("budget_requetes", 44, 48), [], "deuxième pas : total +20 %")
        self.assertTrue(v("budget_requetes", 48, 50), "grignotage : au-delà de +20 % de l'origine du fondateur")
        self.assertEqual(v("budget_requetes", 40, 20), [], "sens strict : libre, sans pourcentage")
        self.assertTrue(v("budget_requetes", 40, 10), "sens strict : pas sous la borne du fondateur")
        self.assertTrue(v("fiches_par_semaine", 4, 5), "+25 % : trop pour un seul amendement")
        self.assertTrue(v("regles_or", 1, 2), "seuls les réglages listés sont amendables")
        self.assertTrue(v("minutes_max", 90, 95.5), "entier attendu")

    def test_unanimite_et_application(self):
        r = am.proposer("budget_requetes", 44, "Analyste", "Plus de requêtes pour finir les fiches.", racine=self.r)
        self.assertEqual(r["etat"], "au vote")
        with self.assertRaises(ValueError):
            am.voter(r["id"], "CLIO", True, "je vote pour moi", racine=self.r)  # l'auteur (Analyste = CLIO) ne vote pas
        self.assertEqual(self.tous_oui(r["id"], sauf=("CLIO",)), "adopté")
        self.assertEqual(am.valeur_actuelle("budget_requetes", self.r), 44)

    def test_un_seul_non_rejette(self):
        r = am.proposer("minutes_max", 99, "Designer", "Sessions plus longues.", racine=self.r)
        am.voter(r["id"], "ZEUS", True, "ok", racine=self.r)
        self.assertEqual(am.voter(r["id"], "MOMOS", False, "non", racine=self.r), "rejeté")
        self.assertEqual(am.valeur_actuelle("minutes_max", self.r), 90)

    def test_veto_hades(self):
        r = am.proposer("minutes_max", 99, "Designer", "Sessions plus longues.", racine=self.r)
        self.assertEqual(am.voter(r["id"], "HADES", False, "danger", veto=True, racine=self.r), "rejeté")

    def test_essai_puis_retour_automatique(self):
        r = am.proposer("budget_requetes", 44, "Designer", "Plus de requêtes.", racine=self.r)
        vraie = am.mesure_erreurs
        am.mesure_erreurs = lambda racine=None: 3
        try:
            self.tous_oui(r["id"])
        finally:
            am.mesure_erreurs = vraie
        self.assertEqual(am.fin_essais(date.today() + timedelta(days=5), racine=self.r, mesure=lambda x: 9), {})
        self.assertEqual(am.fin_essais(date.today() + timedelta(days=15), racine=self.r, mesure=lambda x: 4),
                         {r["id"]: "retour"})
        self.assertEqual(am.valeur_actuelle("budget_requetes", self.r), 40)

    def test_controle_du_coffre(self):
        dem = {"demandes": [{"id": "amd-1", "reglage": "budget_requetes", "avant": 40, "valeur": 44, "statut": "adopté"}]}
        avant = {"budget_requetes": 40, "mode": "reel"}
        self.assertTrue(am.amendement_valide("amd-1", avant, {"budget_requetes": 44, "mode": "reel"}, dem, self.const))
        self.assertFalse(am.amendement_valide("amd-1", avant, {"budget_requetes": 44, "mode": "a_blanc"}, dem, self.const),
                         "un autre réglage modifié en douce")
        self.assertFalse(am.amendement_valide("amd-1", avant, {"budget_requetes": 48, "mode": "reel"}, dem, self.const),
                         "valeur différente de celle votée")


if __name__ == "__main__":
    unittest.main()
