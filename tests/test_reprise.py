"""Tests de outils/reprise.py (résumé de reprise, 0 token) : filtre des tâches ouvertes et archivage de l'historique."""
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
import reprise  # noqa: E402


class TestReprise(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.ancien = reprise.NOTES
        reprise.NOTES = Path(self.d.name)

    def tearDown(self):
        reprise.NOTES = self.ancien
        self.d.cleanup()

    def test_taches_ouvertes(self):
        (reprise.NOTES / "a-faire-demain.md").write_text(
            "# À faire\n\nLire au démarrage.\n## 1. Fini\n1. ~~fait~~\n- truc FAIT le 2026-12-14\n"
            "## 2. Ouvert\n- reste à faire\n2. aussi\nTexte libre\n", encoding="utf-8")
        t = reprise.taches_ouvertes()
        self.assertEqual(t, ["# À faire", "## 2. Ouvert", "  - reste à faire", "  2. aussi"])

    def test_archiver(self):
        vieux = (date.today() - timedelta(days=30)).isoformat()
        neuf = date.today().isoformat()
        (reprise.NOTES / "historique.md").write_text(
            f"# Historique\n\nIntro.\n\n- {vieux} : ancienne\n- **{vieux}** : ancienne 2\n- {neuf} : récente\n", encoding="utf-8")
        reprise.archiver()
        garde = (reprise.NOTES / "historique.md").read_text(encoding="utf-8")
        arch = (reprise.NOTES / "archive" / "historique-complet.md").read_text(encoding="utf-8")
        self.assertIn("Intro.", garde)
        self.assertIn("récente", garde)
        self.assertNotIn("ancienne", garde)
        self.assertIn("ancienne 2", arch)
        self.assertEqual(reprise.archiver(), ["Rien à archiver."])

    def test_anciens_brouillons_separes(self):
        """2026-12-14 : des brouillons du 12 et du 13 étaient lus comme des résultats de l'essai n°10."""
        b = [("a", {"espece": "Badis badis", "_date": "2026-12-14T13:48:32+01:00"}),
             ("b", {"espece": "Dario dario", "_date": "2026-12-12T21:40:11Z"})]
        recents, anciens = reprise.trier_brouillons(b, {"createdAt": "2026-12-14T12:26:00Z"})
        self.assertEqual(([d["espece"] for _, d in recents], [d["espece"] for _, d in anciens]),
                         (["Badis badis"], ["Dario dario"]))
        self.assertIn("Dario dario (2026-12-12)", reprise.lignes_anciens(anciens)[0])
        self.assertEqual(reprise.trier_brouillons(b, None), (b, []))  # pas de run connu : tout est montré


if __name__ == "__main__":
    unittest.main()
