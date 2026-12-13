"""Session de cohérence des propos (décision du fondateur du 2026-12-13)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
import coherence  # noqa: E402

FICHES = [
    ("poisson", Path("a.json"), {"nomScientifique": "Genre a", "genre": "Genre", "niveauDifficulte": "Débutant",
                                 "accroche": "Poisson calme.", "parametresEau": {"temperature": "18-20 °C", "pH": "6-7"}}),
    ("poisson", Path("b.json"), {"nomScientifique": "Genre b", "genre": "Genre", "niveauDifficulte": "Expert",
                                 "accroche": "Idéal pour débutant.", "parametresEau": {"temperature": "26-30 °C", "pH": "6,5-7,5"}}),
]


def faux(sortie):
    return lambda messages, **k: {"texte": json.dumps(sortie), "moteur": "faux", "famille": "meta", "jetons": 1}


class Coherence(unittest.TestCase):
    def test_candidats(self):
        with tempfile.TemporaryDirectory() as d:
            c = coherence.candidats(d, fiches=FICHES)
        types = sorted((x["type"], tuple(x["fiches"])) for x in c)
        self.assertIn(("dans une fiche", ("Genre b",)), types)
        self.assertIn(("entre fiches du même genre", ("Genre a", "Genre b")), types)  # température disjointe
        self.assertEqual(sum(1 for t, _ in types if t == "entre fiches du même genre"), 1, "pH qui se recouvrent : rien")

    def test_citation_verifiee_et_pas_de_double_examen(self):
        with tempfile.TemporaryDirectory() as d:
            cas = coherence.candidats(d, fiches=FICHES)
            b = coherence.examiner(cas, faux({"contradiction": True, "raison": "Texte et niveau incompatibles.",
                                               "citations": ["Idéal pour débutant"], "a_revoir": "Genre b"}), racine=d)
            self.assertEqual(len(b["confirmes"]), 1, "seule la citation retrouvée compte")
            self.assertEqual(b["ecartes"], 1)
            self.assertEqual(coherence.examiner(cas, faux({}), racine=d)["examines"], 0, "déjà examinés")
            self.assertEqual(coherence.deposer_idee(b, racine=d), "reçue")


if __name__ == "__main__":
    unittest.main()
