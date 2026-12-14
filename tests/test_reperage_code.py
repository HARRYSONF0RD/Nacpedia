"""Tests de outils/reperage_code.py : repérage du code mort et des doublons du site (script, sans IA)."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
import reperage_code as r  # noqa: E402


class TestReperage(unittest.TestCase):
    def test_reperage(self):
        with tempfile.TemporaryDirectory() as d:
            site, donnees = Path(d) / "site", Path(d) / "data"
            (site / "images").mkdir(parents=True)
            donnees.mkdir()
            (site / "index.html").write_text('<div class="utile"></div><img src="images/vue.jpg"><script src="a.js"></script>', encoding="utf-8")
            (site / "a.js").write_text("function appelee() {}\nfunction morte() {}\nconst fleche = () => 1;\nappelee();\n"
                                       "el.className = `badge-${niveau}`;\n", encoding="utf-8")
            bloc = "".join(f".regle-{i} {{ color: red; margin: {i}px; }}\n" for i in range(8))
            (site / "a.css").write_text(".utile { color: red; }\n.inutile { color: blue; }\n.badge-Expert { color: x; }\n" + bloc, encoding="utf-8")
            (site / "b.css").write_text(bloc, encoding="utf-8")
            (site / "images" / "vue.jpg").write_bytes(b"x")
            (site / "images" / "orpheline.jpg").write_bytes(b"x")
            f = r.fichiers(site)
            self.assertEqual(sorted(x["fonction"] for x in r.fonctions_mortes(f)), ["fleche", "morte"])
            morts, dyn = r.selecteurs_inutilises(f)
            noms = {x["selecteur"] for x in morts}
            self.assertIn(".inutile", noms)
            self.assertNotIn(".utile", noms)
            self.assertEqual([x["selecteur"] for x in dyn], [".badge-Expert"])
            self.assertEqual(r.images_orphelines(site, donnees), ["site/images/orpheline.jpg"])
            dbl = r.doublons(f)
            self.assertEqual(len(dbl), 1)  # une suite en double = un seul signalement
            self.assertEqual(dbl[0]["lignes"], 8)


if __name__ == "__main__":
    unittest.main()
