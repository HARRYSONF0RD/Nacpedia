"""Compétence visuelle ajoutée aux agents du graphisme (décision du fondateur du 2026-12-13)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
import agent  # noqa: E402


class Competences(unittest.TestCase):
    def test_agents_du_visuel(self):
        for f in ("designer", "animateur", "developpeur", "architecte", "regulateur", "optimiseur"):
            c = agent.Agent(f, "X", {}).consigne()
            self.assertIn("Rien ne se chevauche", c, f)
            self.assertIn("transition **localisée**", c, f)

    def test_meme_avec_consigne_donnee(self):
        self.assertIn("Symétrie", agent.Agent("designer", "X", {}, consigne="Tâche").consigne())

    def test_pas_pour_les_autres(self):
        self.assertNotIn("Rien ne se chevauche", agent.Agent("redacteur", "X", {}).consigne())


if __name__ == "__main__":
    unittest.main()
