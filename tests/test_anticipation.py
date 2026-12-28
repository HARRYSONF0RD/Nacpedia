"""Programme d'anticipation : classement des erreurs passées et simulation de la réparation (2026-12-13)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
import anticipation as a  # noqa: E402
import chaine_fiche as ch  # noqa: E402

FICHE = {"nom": "Badis badis", "nomScientifique": "Badis badis", "famille": "Badidae", "niveauDifficulte": "Expert",
         "accroche": "Surnommé caméléon. Deux. Trois.", "alimentation": ch.controleurs.NON_PRECISE, "preuves": {"accroche": ["src-1"]}}


class TestAnticipation(unittest.TestCase):
    def test_types(self):
        self.assertEqual(a.type_de("LYNCÉE (Validateur) : I03 preuves.accroche : appui insuffisant"), "preuve insuffisante (I03)")
        self.assertEqual(a.type_de("ALÉTHEIA : amenagement démentie — x"), "démenti par ALÉTHEIA")
        self.assertEqual(a.type_de("3 page(s) lisible(s), il en faut 3"), "sources illisibles")

    def test_non_reparable(self):
        b = {"fiche": FICHE, "fichier": "poisson", "raisons": ["LYNCÉE : filtres (ton) trop vendeur"]}
        self.assertTrue(a.simuler(b)[0].startswith("NON RÉPARABLE"))

    def test_alerte_sur_un_champ_reparable(self):
        fiche = {**FICHE, "amenagement": "10 gallons ou 50 litres"}
        self.assertEqual(a.champs_refuses(["LYNCÉE : amenagement (contradiction) deux volumes"], fiche), (["amenagement"], None))
        self.assertIsNone(a.champs_refuses(["ASCLÉPIOS : legalite (danger) x"], fiche)[0])

    def test_alimentation_reparee_par_fishbase(self):
        fait = {"id": "FB1", "champ": "alimentation", "rang": "A", "par_script": True, "valeur": "",
                "extrait": "Feeds on worms, crustaceans and insects", "url": "https://www.fishbase.se/summary/Badis-badis.html"}
        b = {"fiche": json.loads(json.dumps(FICHE)), "fichier": "poisson", "etapes": {"faits": [fait]},
             "raisons": ["LYNCÉE (Validateur) : I04 preuves : aucune entrée pour « alimentation »",
                         "ALÉTHEIA : accroche démentie — x"]}
        restes = a.simuler(b)
        self.assertFalse([r for r in restes if "alimentation" in r or "NON RÉPARABLE" in r], restes)

    def test_rapport_et_code(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "x.json").write_text(json.dumps({"espece": "X", "etat": "abandon", "etape": "sources",
                                                        "raisons": ["2 page(s) lisible(s), il en faut 3"]}), encoding="utf-8")
            texte, bloque = a.rapport(d, racine=d)
        self.assertTrue(bloque)
        self.assertIn("sources illisibles", texte)
