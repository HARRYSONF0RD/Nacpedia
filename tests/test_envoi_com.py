"""Envoi des brouillons de HERMÈS (outils/envoi_com.py) : revérification par script avant tout envoi."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
import envoi_com as e  # noqa: E402

BLOC = ("<!-- nacpedia:debut (bloc écrit par outils/com.py) -->\n**Nacpedia compte 352 fiches**\n\nDu nouveau sur le site.\n\n"
        "[Voir le site](https://harrysonf0rd.github.io/Nacpedia/)\n<!-- nacpedia:fin -->")


class TestEnvoi(unittest.TestCase):
    def preparer(self, d, brouillons):
        r = Path(d)
        (r / "etat" / "com").mkdir(parents=True)
        (r / "versions.json").write_text(json.dumps([{"version": "1.12.0"}]), encoding="utf-8")
        (r / "README.md").write_text("# Nacpedia\n\nTexte du fondateur.\n", encoding="utf-8")
        for i, b in enumerate(brouillons):
            (r / "etat" / "com" / f"2026-S50-{b['type']}-{i}.json").write_text(json.dumps(b), encoding="utf-8")
        return r

    def test_readme_envoye_une_fois_par_week_end(self):
        b = {"etat": "brouillon — non envoyé", "type": "readme", "week_end": "2026-S50", "bloc_readme": BLOC}
        with tempfile.TemporaryDirectory() as d:
            r = self.preparer(d, [b, dict(b)])
            a = e.envoyer(r)
            readme = (r / "README.md").read_text(encoding="utf-8")
        self.assertEqual([x["etat"] for x in a], ["envoyé", "refusé"])
        self.assertIn("Texte du fondateur.", readme)
        self.assertEqual(readme.count("nacpedia:debut"), 1)

    def test_bloc_remplace(self):
        ancien = "# N\n\n<!-- nacpedia:debut x -->\nvieux\n<!-- nacpedia:fin -->\n\nfin"
        self.assertEqual(e.remplacer_bloc(ancien, "NOUVEAU"), "# N\n\nNOUVEAU\n\nfin")

    def test_refus(self):
        with tempfile.TemporaryDirectory() as d:
            r = self.preparer(d, [
                {"etat": "brouillon", "type": "readme", "week_end": "2026-S50", "bloc_readme": BLOC + "\nMerci @quelquun"},
                {"etat": "brouillon", "type": "release", "week_end": "2026-S50", "tag": "v9.9.9", "corps": "Notes."}])
            a = e.envoyer(r, gh=lambda t: False)
        self.assertTrue(all(x["etat"] == "refusé" for x in a), a)
        self.assertIn("@compte", a[0]["motif"])
        self.assertIn("v9.9.9", a[1]["motif"])


if __name__ == "__main__":
    unittest.main()
