"""Seuil minimal de publication : champs vitaux par groupe et part de « Non précisé » (script, sans IA)."""
import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
import chaine_fiche as ch  # noqa: E402

NP = ch.controleurs.NON_PRECISE

FICHE = {
    "nom": "Néon", "nomScientifique": "Paracheirodon innesi", "famille": "Characidae", "genre": "Paracheirodon",
    "accroche": "Petit poisson de banc.",
    "origine": {"region": "Amérique du Sud", "biotope": "Eaux noires"},
    "caracteristiques": {"tailleAdulte": "4 cm", "esperanceDeVie": "5 ans", "zoneDeNage": "Milieu", "dimorphismeSexuel": "Discret"},
    "parametresEau": {"volumeMinimum": "54 L", "dimensionsBacMin": "60 cm", "temperature": "20-26 °C", "pH": "5-7", "gh": "1-10", "kh": "1-4"},
    "comportement": {"sociabilite": "Banc de 10", "tailleGroupe": "10", "cohabitation": "Paisible"},
    "alimentation": "Micro-granulés et proies vivantes.",
    "reproduction": "Difficile en aquarium.",
    "legalite": {"restrictions": "Aucune restriction en France.", "capture": "Libre"},
}


class TestSeuil(unittest.TestCase):
    def test_fiche_complete_passe(self):
        self.assertEqual(ch.verifier_seuil(FICHE, "poisson"), [])

    def test_champ_vital_manquant(self):
        f = copy.deepcopy(FICHE)
        del f["parametresEau"]["pH"]
        r = ch.verifier_seuil(f, "poisson")
        self.assertEqual(len(r), 1)
        self.assertIn("parametresEau.pH", r[0])

    def test_champ_vital_non_precise_et_vide(self):
        f = copy.deepcopy(FICHE)
        f["parametresEau"]["temperature"] = NP
        f["alimentation"] = "  "
        r = " ".join(ch.verifier_seuil(f, "poisson"))
        self.assertIn("parametresEau.temperature", r)
        self.assertIn("alimentation", r)

    def test_trop_de_non_precise(self):
        f = copy.deepcopy(FICHE)
        for c in ("region", "biotope"):
            f["origine"][c] = NP
        for c in ("esperanceDeVie", "zoneDeNage", "dimorphismeSexuel"):
            f["caracteristiques"][c] = NP
        f["reproduction"] = NP
        r = ch.verifier_seuil(f, "poisson")  # 6 « Non précisé » sur 16 champs texte = 38 %
        self.assertEqual(r, [])
        f["parametresEau"]["kh"] = NP
        f["parametresEau"]["dimensionsBacMin"] = NP
        r = ch.verifier_seuil(f, "poisson")  # 8 sur 16 = 50 %, aucun champ vital touché
        self.assertEqual(len(r), 1)
        self.assertIn("Non précisé", r[0])

    def test_groupe_inconnu_ou_plantes(self):
        self.assertEqual(ch.verifier_seuil({"nomScientifique": "X y", "famille": "Z"}, "plantes")[0].count("alimentation"), 0)
        self.assertIn("alimentation", ch.verifier_seuil({"nomScientifique": "X y", "famille": "Z"}, "oiseaux")[0])


if __name__ == "__main__":
    unittest.main()
