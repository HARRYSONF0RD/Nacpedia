"""Carte de l'architecture (outils/carte.py, 2026-12-14) : lue dans le code, liens inverses, impact d'une modification,
descriptions de DÉDALE « à revoir » quand le fichier change. Aucun appel en ligne."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
import carte  # noqa: E402


class TestCarte(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        r = Path(self.d.name)
        for dossier in ("site", "outils", "tests", "scripts", ".github/workflows"):
            (r / dossier).mkdir(parents=True)
        (r / "site/index.html").write_text('<title>Accueil</title><script src="app.js"></script><a href="autre.html">x</a>', encoding="utf-8")
        (r / "site/autre.html").write_text('<title>Autre</title><link rel="stylesheet" href="style.css">', encoding="utf-8")
        (r / "site/app.js").write_text("// Script commun du wiki.\nfetch('donnees/poisson.json')", encoding="utf-8")
        (r / "site/style.css").write_text("/* Styles. */ body{}", encoding="utf-8")
        (r / "outils/moteur.py").write_text('"""Aiguilleur des moteurs."""\n', encoding="utf-8")
        (r / "outils/agent.py").write_text('"""Agents."""\nimport moteur\nX = Agent("verificateur", "ALÉTHEIA", {})\n', encoding="utf-8")
        (r / "tests/test_agent.py").write_text("import agent\n", encoding="utf-8")
        (r / ".github/workflows/nuit.yml").write_text('name: Nuit\non:\n  schedule:\n    - cron: "17 2 * * *"\njobs:\n  a:\n    steps:\n      - run: python outils/agent.py\n', encoding="utf-8")
        self.r = r

    def tearDown(self):
        self.d.cleanup()

    def test_liens_lus_dans_le_code(self):
        c = carte.generer(self.r)
        n = c["noeuds"]
        self.assertEqual(n["site/index.html"]["depend_de"], ["site/app.js", "site/autre.html"])
        self.assertEqual(n["site/app.js"]["utilise_par"], ["site/index.html"])
        self.assertEqual(n["site/app.js"]["lit"], ["donnees/poisson.json"])
        self.assertEqual(n["outils/agent.py"]["depend_de"], ["outils/moteur.py"])
        self.assertEqual(n["outils/agent.py"]["agents"], ["ALÉTHEIA"])
        self.assertEqual(n["outils/agent.py"]["tests"], ["tests/test_agent.py"])
        self.assertIn("17 2 * * *", n[".github/workflows/nuit.yml"]["role"])
        self.assertEqual(n[".github/workflows/nuit.yml"]["depend_de"], ["outils/agent.py"])
        self.assertEqual(n["site/app.js"]["role"], "Script commun du wiki.")

    def test_impact_de_proche_en_proche(self):
        c = carte.generer(self.r)
        self.assertEqual(carte.impact(c, ["outils/moteur.py"]),
                         [".github/workflows/nuit.yml", "outils/agent.py", "outils/moteur.py"])
        self.assertEqual(carte.impact(c, ["site/style.css"]), ["site/autre.html", "site/index.html", "site/style.css"])

    def test_description_a_revoir_apres_modification(self):
        self.assertEqual(carte.noter_descriptions(self.r, {"site/app.js": "Moteur commun des pages wiki.",
                                                           "outils/agent.py": "hors du site : refusé",
                                                           "site/absent.js": "fichier inexistant"}, "DÉDALE"),
                         ["site/app.js"])
        c = carte.generer(self.r)
        self.assertEqual(c["noeuds"]["site/app.js"]["description"], "Moteur commun des pages wiki.")
        self.assertFalse(c["noeuds"]["site/app.js"]["a_revoir"])
        (self.r / "site/app.js").write_text("// Changé.\n", encoding="utf-8")
        self.assertEqual(carte.generer(self.r)["a_revoir"], ["site/app.js"])

    def test_vraie_carte_du_depot(self):
        c = carte.generer()
        self.assertIn("site/index.html", c["noeuds"])
        self.assertIn("outils/agent.py", c["noeuds"]["outils/moteur.py"]["utilise_par"])
        json.dumps(c, ensure_ascii=False)


if __name__ == "__main__":
    unittest.main()
