"""Tests du Publieur (sans réseau ni git) : numéros de version et entrée de versions.json."""
import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
import publieur  # noqa: E402


class TestPublieur(unittest.TestCase):
    def test_numeros(self):
        self.assertEqual(publieur.prochaine_version("1.9.8", "mineur"), "1.10.0")
        self.assertEqual(publieur.prochaine_version("1.9.8", "correctif"), "1.9.9")
        self.assertEqual(publieur.prochaine_version("1.9.8", "majeur"), "2.0.0")
        with self.assertRaises(ValueError):
            publieur.prochaine_version("1.9.8", "gros")

    def test_entree_en_tete(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "versions.json"
            p.write_text('[\n  {\n    "version": "1.9.8",\n    "date": "2026-12-12",\n    "items": []\n  }\n]\n', encoding="utf-8")
            n = publieur.ajouter_version("mineur", ["Nouvelles pages."], racine=d, jour=date(2026, 12, 13))
            self.assertEqual(n, "1.10.0")
            v = json.loads(p.read_text(encoding="utf-8"))
            self.assertEqual([x["version"] for x in v], ["1.10.0", "1.9.8"])
            self.assertEqual(v[0]["items"], [{"pour": "public", "texte": "Nouvelles pages."}])

    def test_texte_vide_refuse(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "versions.json").write_text('[{"version":"1.0.0","items":[]}]', encoding="utf-8")
            with self.assertRaises(ValueError):
                publieur.ajouter_version("correctif", ["  "], racine=d)

    def test_stop_bloque(self):
        with tempfile.TemporaryDirectory() as d:
            publieur.igph.creer_stop("test", "humain", racine=d)
            ok, detail = publieur.publier("correctif", "x", ["y"], racine=d, liste_controles=[], envoyer=False)
            self.assertFalse(ok)
            self.assertIn("STOP", detail)


if __name__ == "__main__":
    unittest.main()
