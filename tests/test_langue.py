"""Correcteur de français par script (LanguageTool), sans réseau."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
import langue  # noqa: E402

REPONSE = {"matches": [{"message": "Le déterminant s'accorde avec le nom", "offset": 0, "length": 11,
                        "replacements": [{"value": "Les poissons"}], "rule": {"id": "AGREEMENT"}},
                       {"message": "espace", "offset": 3, "length": 1, "replacements": [], "rule": {"id": "WHITESPACE_RULE"}}]}


class TestLangue(unittest.TestCase):
    def test_fautes_et_regles_ignorees(self):
        f = langue.verifier("Les poisson est paisibles.", envoyer=lambda p: REPONSE)
        self.assertEqual([x["regle"] for x in f], ["AGREEMENT"])
        self.assertEqual(f[0]["propositions"], ["Les poissons"])

    def test_textes_fiche(self):
        fiche = {"nomScientifique": "Badis badis", "accroche": "Un petit poisson paisible.", "sources": {"x": "Texte long ignoré ici"},
                 "caracteristiques": {"dimorphismeSexuel": "Les mâles sont plus colorés."}}
        self.assertEqual([c for c, _ in langue.textes_fiche(fiche)], ["accroche", "caracteristiques.dimorphismeSexuel"])
        self.assertEqual(langue.verifier_fiche(fiche, envoyer=lambda p: {"matches": []}, pause=0), {})
