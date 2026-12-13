"""Identité des votants : mémoire limitée, citations vérifiées (décision du fondateur du 2026-12-13)."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
import votants  # noqa: E402


class Votants(unittest.TestCase):
    def test_memoire_limitee(self):
        with tempfile.TemporaryDirectory() as d:
            for i in range(40):
                votants.se_souvenir("gardien", f"source s{i}.org", "oui", "x" * 300, racine=d)
            m = votants.memoire("gardien", racine=d)
            self.assertLessEqual(len(m), votants.MEMOIRE_ENVOYEE)
            self.assertLessEqual(sum(len(str(e)) for e in m), votants.MEMOIRE_CARACTERES + 200)
            self.assertEqual(m[-1]["sujet"], "source s39.org", "les plus récents d'abord gardés")

    def test_issue_apprise(self):
        with tempfile.TemporaryDirectory() as d:
            votants.se_souvenir("evaluateur", "source x.org", "oui, rang A", "sérieux", racine=d)
            votants.issue("source x.org", "source suspendue : valeur fausse", racine=d)
            self.assertIn("suspendue", votants.memoire("evaluateur", racine=d)[0]["devenu"])

    def test_citations(self):
        dossier = '{"passages": ["Le pH idéal est de 6,5 à 7."]}'
        self.assertTrue(votants.citations_valides([{"citation": "pH idéal est de 6,5"}, {"citation": ""}], dossier)[0])
        self.assertFalse(votants.citations_valides([{"citation": "livraison gratuite"}], dossier)[0])


if __name__ == "__main__":
    unittest.main()
