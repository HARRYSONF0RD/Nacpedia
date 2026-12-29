"""2026-12-29 : textes restés en anglais, extraits trop courts écartés seuls, reprise après la rédaction. Aucun appel en ligne."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
import agents  # noqa: E402
import chaine_fiche  # noqa: E402
import langue  # noqa: E402


class TestLangue(unittest.TestCase):
    def test_anglais_repere(self):
        for t in ("Northern Australia, southern New Guinea and the Aru Islands", "Plant spawner; no parental care, adults will eat eggs and fry",
                  "A densely planted tank with fine-leaved plants, some surface cover and gentle filtration"):
            self.assertTrue(langue.en_anglais(t), t)

    def test_francais_accepte(self):
        for t in ("Nord de l'Australie et sud de la Nouvelle-Guinée", "80 litres", "Paisible, « best kept in the company of its own kind and with small fish »"):
            self.assertFalse(langue.en_anglais(t), t)

    def test_cadmos_doit_traduire(self):
        e = agents.verifier_fiche({"fiche": {"amenagement": "A planted tank with moss and the like"}, "appuis": []}, {})
        self.assertTrue(any(x.startswith("langue : amenagement") for x in e))


class TestExtraits(unittest.TestCase):
    def test_un_extrait_trop_court_ne_perd_plus_la_page(self):
        bon = {"champ": "nom", "valeur": "x", "extrait": "un extrait assez long pour la règle", "source": "p1"}
        s = agents.ecarter_extraits({"faits": [bon, {**bon, "extrait": "court"}, {**bon, "extrait": "a" * 301}]})
        self.assertEqual(s["faits"], [bon])


class TestMemoire(unittest.TestCase):
    def test_point_garde_et_senateurs_redemandes(self):
        with tempfile.TemporaryDirectory() as d:
            appels = []

            def dem(messages, **k):
                appels.append(messages[0]["content"])
                return {"texte": "{}", "moteur": "m", "famille": "f", "jetons": 1}
            m = chaine_fiche.Memoire(dem, d, "Testus testus")
            s, r = [{"role": "system", "content": "Ton rôle : SÉNATEUR 1 (senateur)."}], [{"role": "system", "content": "ARIANE"}]
            m(s), m(r)
            m.point = {"pages": {}, "faits": [], "red": {}}
            m.oublier("senateur")
            m.garder()
            m2 = chaine_fiche.Memoire(dem, d, "Testus testus")
            self.assertEqual(m2.point, m.point)
            m2(s), m2(r)
            self.assertEqual(len(appels), 3)  # ARIANE rejouée, sénateur redemandé
            m2.vider()
            self.assertIsNone(chaine_fiche.Memoire(dem, d, "Testus testus").point)


if __name__ == "__main__":
    unittest.main()
