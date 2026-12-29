"""Écriture par modèles et reprise des seuls champs refusés (outils/chaine_fiche.py, 2026-12-29), sans IA ni réseau."""
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
import chaine_fiche as ch  # noqa: E402

FB = "https://www.fishbase.se/summary/Nannostomus-eques.html"
FP = "https://www.fishipedia.fr/fr/poissons/nannostomus-eques"
PAGES = [{"id": "p1", "url": FB, "texte": "pH range: 5.0 - 6.0; dH range: 5 - 12. Tropical; 23°C - 28°C\nMax length : 5.0 cm TL male"},
         {"id": "p2", "url": FP, "texte": "Température23 - 28 °C\npH (acidité)4.5 - 6.5\ngh (dureté)5 - 12\nTempérature22 - 27 °C\npH (acidité)6 - 6.8\n"}]


def faits():
    f = ch.faits_fishbase(PAGES)
    return f + ch.faits_recettes(PAGES, f)


class TestEcritureParModeles(unittest.TestCase):
    def test_valeurs(self):
        fiche, appuis = {"parametresEau": {"pH": "neutre"}}, [{"champ": "parametresEau.pH", "faits": ["F1"]}]
        ch.ecrire_par_script(fiche, appuis, faits())
        self.assertEqual(fiche["parametresEau"], {"temperature": "22 - 27 °C (dans la nature : 23 - 28 °C)",
                                                  "pH": "6 - 6,8 (dans la nature : 5 - 6)", "gh": "5 - 12 °dGH"})
        self.assertEqual(fiche["caracteristiques"]["tailleAdulte"], "Jusqu'à 5 cm (longueur totale)")
        self.assertEqual(sum(a["champ"] == "parametresEau.pH" for a in appuis), 1)
        self.assertEqual(ch.verifier_nombres(fiche, appuis, faits()), [])  # chaque nombre écrit est dans un fait cité

    def test_nombres_comparables(self):
        self.assertEqual(ch._nombres("5.0 et 6,50"), {"5", "6.5"})
        self.assertFalse(ch._nombres("1") & ch._nombres("1,000 L"))
        self.assertFalse(ch._nombres("5") & ch._nombres("5.5"))

    def test_contradiction_laissee_aux_controleurs(self):
        f = [{**x, "min": 1.0, "max": 3.0} if x.get("cible") == "parametresEau.pH" else x for x in faits()]
        fiche = {"parametresEau": {"pH": "valeur de CADMOS"}}
        ch.ecrire_par_script(fiche, [], f)
        self.assertEqual(fiche["parametresEau"]["pH"], "valeur de CADMOS")


class TestMemoire(unittest.TestCase):
    """Une fiche coupée par le budget continue la nuit suivante sans reposer les mêmes questions."""

    def test_rejoue_puis_continue(self):
        import tempfile
        appels = []

        def moteur_(limite):
            def demander(messages, **k):
                if len(appels) >= limite:
                    raise RuntimeError("budget de la nuit atteint (2 requêtes)")
                appels.append(messages[0]["content"])
                return {"texte": f"r{len(appels)}", "moteur": "m", "modele": "x", "famille": "f", "jetons": 1}
            return demander
        q = lambda t: [{"role": "user", "content": t}]
        with tempfile.TemporaryDirectory() as d:
            m = ch.Memoire(moteur_(2), d, "Dario dario")
            self.assertEqual([m(q("a"))["texte"], m(q("a"))["texte"]], ["r1", "r2"])  # même question posée deux fois : deux réponses
            with self.assertRaises(RuntimeError):
                m(q("b"))
            self.assertTrue(m.coupee)
            m.garder()
            m = ch.Memoire(moteur_(9), d, "Dario dario")
            self.assertEqual([m(q("a"))["texte"], m(q("a"))["texte"], m(q("b"))["texte"]], ["r1", "r2", "r3"])
            self.assertEqual((appels, m.nouvelles, m.coupee), (["a", "a", "b"], 1, False))
            self.assertEqual(m(q("a"), exclure_familles=("f",))["texte"], "r4", "autre exclusion de famille : vraie question")
            m.vider()
            self.assertEqual(ch.Memoire(moteur_(9), d, "Dario dario").reponses, {}, "un nouvel essai repart de vraies questions")


class TestReprise(unittest.TestCase):
    def ancien(self, **k):
        return {"etat": "abandon", "etape": "controleurs", "fichier": "poisson", "essais": 1, "essaye_le": "2026-12-29",
                "valides": {"reproduction": {"valeur": "Ovipare.", "faits": ["F1"]}},
                "etapes": {"faits": [{"id": f"F{i}"} for i in range(1, 8)] + [{"id": "G1"}], "pages": {"ids": {"p1": FB}}}, **k}

    def test_quand_reprendre(self):
        jour = date(2026, 12, 30)
        r = ch.reprise_des_champs(self.ancien(), "poisson", jour)
        self.assertEqual((len(r["faits"]), list(r["valides"])), (7, ["reproduction"]))
        for k in ({"essais": 2}, {"etat": "attente"}, {"etape": "legalite"}, {"valides": {}}, {"essaye_le": "2026-11-01"}):
            self.assertIsNone(ch.reprise_des_champs(self.ancien(**k), "poisson", jour), k)
        self.assertTrue(ch.a_retenter(self.ancien(essais=2)))
        self.assertFalse(ch.a_retenter(self.ancien(essais=3)))
        self.assertFalse(ch.a_retenter(self.ancien(etape="sources")))

    def test_seuls_les_champs_confirmes(self):
        fiche = {"reproduction": "Ovipare.", "alimentation": "Fausse.", "comportement": {"sociabilite": "Groupe."}}
        appuis = [{"champ": c, "faits": ["F1"]} for c in ("reproduction", "alimentation", "comportement.sociabilite")]
        ctl = {"refus": ["comportement"], "verdicts": [{"champ": "reproduction", "verdict": "confirmée"},
               {"champ": "alimentation", "verdict": "démentie"}, {"champ": "comportement.sociabilite", "verdict": "confirmée"}]}
        v = ch.champs_valides(fiche, ctl, appuis)
        self.assertEqual(list(v), ["reproduction"])
        neuve, app = {"reproduction": "Autre."}, []
        self.assertEqual(ch.reposer_valides(neuve, app, v, [{"id": "F1"}]), ["reproduction"])
        self.assertEqual(neuve["reproduction"], "Ovipare.")
        self.assertEqual(ch.reposer_valides({}, [], v, [{"id": "F9"}]), [])  # preuve disparue : le champ n'est pas repris


if __name__ == "__main__":
    unittest.main()
