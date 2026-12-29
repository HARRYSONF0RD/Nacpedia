"""Statut UICN des fiches (scripts/statut_uicn.py), sans réseau."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import statut_uicn as u  # noqa: E402


class TestStatutUICN(unittest.TestCase):
    def test_affiche_seulement_si_sur(self):
        s = lambda g, w: u.affichable({"gbif": g, "wikidata": w, "verifie_le": "2026-12-29", "lien": "https://x"})
        self.assertEqual(s("VU", "VU")["libelle"], "Vulnérable")
        self.assertEqual(s("VU", None)["code"], "VU")
        for g, w in ((None, "LC"), ("LC", "VU"), ("NE", "NE"), (None, None)):
            self.assertIsNone(s(g, w))

    def test_maj_et_panne(self):
        with tempfile.TemporaryDirectory() as d:
            e = Path(d) / "data" / "especes" / "poisson"
            e.mkdir(parents=True)
            for n in ("Aa aa", "Bb bb"):
                (e / (u.slug(n) + ".json")).write_text(json.dumps({"nomScientifique": n}), encoding="utf-8")
            bon = lambda nom, jour: {"nom": nom, "gbif": "LC", "wikidata": None, "verifie_le": jour, "lien": "https://x"}
            self.assertEqual(u.maj(1, d, bon, "2026-01-01")["releves"], 1)
            self.assertEqual(u.maj(1, d, bon, "2026-01-02")["affiches"], 2)  # la fiche sans statut passe d'abord

            def panne(nom, jour):
                raise OSError("réseau")
            self.assertEqual(u.maj(9, d, panne, "2026-01-03"), {"releves": 0, "erreurs": 2, "affiches": 2, "contredits": []})
            fiches = [{"nomScientifique": "Aa aa"}, {"nomScientifique": "Cc cc"}]
            self.assertEqual(u.completer(fiches, u.charger(d)), 1)
            self.assertEqual(fiches[0]["statutUICN"]["libelle"], "Préoccupation mineure")


if __name__ == "__main__":
    unittest.main()
