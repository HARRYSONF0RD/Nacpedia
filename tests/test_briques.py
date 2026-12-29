"""Examen des recettes (outils/briques.py) : réponses connues, lues à la main sur les vraies pages le 2026-12-29, et
pièges. Une recette modifiée ou ajoutée doit passer ici avant d'être utilisée."""
import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
import briques as b  # noqa: E402

FP = "https://www.fishipedia.fr/fr/poissons/x"
SF = "https://www.seriouslyfish.com/species/x/"
# Lignes utiles des pages de Nannostomus eques : le pH naturel (1re fois) et celui de l'aquarium (2e fois) diffèrent.
PAGE_FP = ("Taille moyenne4 cm\nTaille maximale5 cm\nLongévité5 ans\nTempérature23 - 28 °C\npH (acidité)4.5 - 6.5\ngh (dureté)5 - 12\n"
           "Volume min80 litres\nTempérature23 - 28 °C\npH (acidité)6 - 6.8\nDifficulté d'élevagemodéré\nDifficulté de maintenancedifficile\n")
PAGE_SF = "- Temperament\n  peaceful\n- Social\n  needs to be in a group\n"


def lire(url, texte):
    return {f["cible"]: f["valeur"] for f in b.faits([{"url": url, "texte": texte}])}


class TestExamen(unittest.TestCase):
    def test_recettes_valides(self):
        r = b.charger()
        self.assertEqual({x["id"]: b.verifier_recette(x) for x in r if b.verifier_recette(x)}, {})
        self.assertEqual(len({x["id"] for x in r}), len(r))

    def test_reponses_connues(self):
        self.assertEqual(lire(FP, PAGE_FP), {
            "parametresEau.temperature": "température en aquarium : 23 - 28 °C", "parametresEau.pH": "pH en aquarium : 6 - 6,8",
            "parametresEau.gh": "dureté (GH) : 5 - 12", "parametresEau.volumeMinimum": "volume minimum : 80 litres",
            "caracteristiques.tailleAdulte": "taille maximale : 5 cm", "caracteristiques.esperanceDeVie": "espérance de vie : 5 ans",
            "niveauDifficulte": "difficulté d'élevage : Intermédiaire"})
        self.assertEqual(lire(SF, PAGE_SF), {"comportement.sociabilite": "vie sociale : à maintenir en groupe",
                                             "comportement.cohabitation": "tempérament : paisible"})

    def test_pieges(self):
        """Page abîmée ou changée : rien, jamais une valeur fausse."""
        for url, texte in ((FP, ""), (FP, "Volume min\nTaille maximale\n"), (FP, "Volume min80 gallons\n"), (FP, "Taille maximale5 mètres\n"),
                           (FP, "Difficulté d'élevagefacile à difficile\n"), (FP, "gh (dureté)12 - 5\n"),
                           (FP, "gh (dureté)60 - 80\n"), (SF, "- Social\n  unknown\n"), ("https://faux-fishipedia.fr/x", PAGE_FP),
                           # une seule température : naturelle, donc pas celle de l'aquarium
                           (FP, "Température23 - 28 °C\n")):
            self.assertEqual(lire(url, texte), {}, texte)

    def test_extrait_exact(self):
        for url, t in ((FP, PAGE_FP), (SF, PAGE_SF)):
            for f in b.faits([{"url": url, "texte": t}]):
                self.assertIn(f["extrait"], t)

    def test_conversions(self):
        r = {"id": "x", "hote": "x.org", "champ": "parametresEau", "cible": "parametresEau.temperature", "blocs": [
            {"bloc": "apres", "etiquette": "Temp:"}, {"bloc": "exiger", "texte": "F"}, {"bloc": "intervalle"}, {"bloc": "convertir", "vers": "F_vers_C"},
            {"bloc": "bornes", "min": 0, "max": 40}, {"bloc": "phrase", "modele": "{min} - {max} °C"}]}
        self.assertEqual(b.executer(r, "Temp: 72 - 79 °F")["valeur"], "22,2 - 26,1 °C")

    def test_recettes_refusees(self):
        bonne = b.charger()[0]
        for abimer in (lambda r: r.update(code="import os"), lambda r: r["blocs"].insert(0, {"bloc": "executer_python"}),
                       lambda r: r["blocs"].pop(), lambda r: r["blocs"][0].update(regex=".*"), lambda r: r.update(cible="legalite"),
                       lambda r: r.update(blocs=[x for x in r["blocs"] if x["bloc"] != "bornes"]), lambda r: r["blocs"][0].update(rang=0)):
            r = copy.deepcopy(bonne)
            abimer(r)
            self.assertTrue(b.verifier_recette(r))
            with self.assertRaises(b.RecetteInvalide):
                b.executer(r, "x")


if __name__ == "__main__":
    unittest.main()
