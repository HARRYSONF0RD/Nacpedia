"""Tri avant écriture (outils/tri.py), sans réseau."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
import tri  # noqa: E402


class TestTri(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        e = Path(self.d.name) / "data" / "especes" / "poisson"
        e.mkdir(parents=True)
        (e / "petitella-bleheri.json").write_text("{}", encoding="utf-8")

    def trier(self, nom, syn=(), photos=5, pages=4):
        def p(n):
            if isinstance(photos, Exception):
                raise photos
            return photos
        return tri.trier(nom, "poisson", self.d.name, {"synonymes": lambda n: list(syn), "photos": p, "pages": lambda n, f: pages})

    def test_decisions(self):
        self.assertEqual(self.trier("Elassoma evergladei")["etat"], "ok")
        self.assertIn("déjà", self.trier("Petitella bleheri")["raisons"][0])
        self.assertIn("sous le nom Petitella bleheri", self.trier("Hemigrammus bleheri", ["Petitella bleheri"])["raisons"][0])
        self.assertIn("liste européenne", self.trier("Lepomis gibbosus")["raisons"][0])
        self.assertIn("photo", self.trier("Dario dario", photos=1)["raisons"][0])
        self.assertIn("page", self.trier("Dario dario", pages=2)["raisons"][0])
        self.assertEqual(self.trier("Dario dario", photos=OSError("réseau"))["etat"], "indecis")

    def test_choisir(self):
        etats = {"Aa aa": "refus", "Bb bb": "indecis", "Cc cc": "ok"}
        vus = []

        def faux(nom, fichier, racine):
            vus.append(nom)
            return {"etat": etats[nom], "raisons": ["raison"]}
        c = [{"nom": n, "fichier": "poisson"} for n in etats]
        choix, notes = tri.choisir(c, "2026-12-29", self.d.name, faux)
        self.assertEqual((choix["nom"], len(notes)), ("Cc cc", 2))
        tri.choisir(c, "2026-12-30", self.d.name, faux)
        self.assertEqual(vus, ["Aa aa", "Bb bb", "Cc cc", "Bb bb", "Cc cc"])  # refusée : pas revue ; indécise : revue
        tri.choisir(c, "2027-04-30", self.d.name, faux)
        self.assertEqual(vus.count("Aa aa"), 2)


if __name__ == "__main__":
    unittest.main()
