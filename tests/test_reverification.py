"""Tests de outils/reverification.py avec un faux vérificateur : aucun appel en ligne."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
import reverification as rv  # noqa: E402


def monter(racine, n=15):
    d = Path(racine) / "data" / "especes" / "poisson"
    d.mkdir(parents=True)
    for i in range(n):
        fiche = {"nomScientifique": f"Espece {i}", "caracteristiques": {"tailleAdulte": f"{i + 1} cm", "esperanceDeVie": "Non précisé par les sources."},
                 "origine": {"region": "Asie"}, "sources": {"informations": [{"id": "src-1", "lien": f"https://exemple.org/{i}"}]},
                 "preuves": {"caracteristiques.tailleAdulte": ["src-1"], "caracteristiques.esperanceDeVie": ["src-1"],
                             "origine.region": ["src-9", "__fb__"]}}
        (d / f"espece-{i}.json").write_text(json.dumps(fiche), encoding="utf-8")
    (d / "_ordre.json").write_text("[]", encoding="utf-8")


def faux(verdicts):
    it = iter(verdicts)
    return lambda fait: {"verdict": next(it), "citation": "x"}


class Tests(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.r = Path(self.t.name)
        monter(self.r)

    def tearDown(self):
        self.t.cleanup()

    def test_seuls_les_faits_sources_sont_eligibles(self):
        faits = rv.faits_publies(self.r)
        self.assertEqual(len(faits), 15)  # ni « Non précisé », ni source inconnue ou __fb__
        self.assertTrue(all(f["champ"] == "caracteristiques.tailleAdulte" and f["url"].startswith("http") for f in faits))

    def test_tirage_reproductible(self):
        faits = rv.faits_publies(self.r)
        a, b, c = rv.tirer(faits, "2026-S51"), rv.tirer(faits, "2026-S51"), rv.tirer(faits, "2026-S52")
        self.assertEqual(a, b)
        self.assertEqual(len(a), 10)
        self.assertNotEqual(a, c)

    def test_peu_de_faits(self):
        self.assertEqual(len(rv.tirer(rv.faits_publies(self.r)[:3], "2026-S51")), 3)

    def test_juge_sur_toutes_les_sources(self):
        """Badis badis : « 23 - 29 °C (dans la nature : 14 - 30 °C) » vient de deux sources, aucune ne porte tout."""
        def demander(verdict_ensemble):
            def d(messages, **k):
                v = verdict_ensemble if "TOUTES les sources" in messages[0]["content"] else "non"
                return {"texte": json.dumps({"verdict": v, "citation": "c"}), "moteur": "m", "famille": "f", "jetons": 1}
            return d
        fait = {"champ": "t", "valeur": "v", "url": "https://a.org", "autres": ["https://b.org"]}
        for v in ("oui", "non"):
            r = rv.verificateur_par_defaut((), self.r, lire_page=lambda u: {"texte": "texte"}, demander=demander(v))(fait)
            self.assertEqual((r["verdict"], r["source_seule"]), (v, "non"))
        seul = rv.verificateur_par_defaut((), self.r, lire_page=lambda u: {"texte": "texte"}, demander=demander("oui"))({**fait, "autres": []})
        self.assertEqual(seul["verdict"], "non", "une seule source : pas de second avis")

    def test_publications_arretees_jusqu_a_une_bonne_mesure(self):
        self.assertIsNone(rv.publications_arretees(self.r))
        rv.lancer(faux(["non"] * 3 + ["oui"] * 7), "2026-S51", self.r)
        self.assertIn("30%", rv.publications_arretees(self.r).replace(" ", ""))
        rv.lancer(faux(["oui"] * 10), "2026-S52", self.r)
        self.assertIsNone(rv.publications_arretees(self.r))

    def test_taux_sous_le_seuil(self):
        res = rv.lancer(faux(["oui"] * 10), "2026-S51", self.r)
        self.assertEqual((res["non"], res["taux_erreur"], res["arret_demande"]), (0, 0.0, False))

    def test_seuil_exact_pas_d_arret_au_dela_oui(self):
        res = rv.lancer(faux(["non"] + ["oui"] * 9), "2026-S51", self.r)  # 10 % pile : pas > 10 %
        self.assertEqual(res["taux_erreur"], 0.1)
        self.assertFalse(res["arret_demande"])
        res = rv.lancer(faux(["non"] * 2 + ["oui"] * 8), "2026-S52", self.r)
        self.assertTrue(res["arret_demande"])

    def test_illisible_hors_taux(self):
        res = rv.lancer(faux(["illisible"] * 8 + ["oui", "non"]), "2026-S51", self.r)
        self.assertEqual((res["illisibles"], res["taux_erreur"]), (8, 0.5))
        res = rv.lancer(faux(["illisible"] * 10), "2026-S52", self.r)
        self.assertIsNone(res["taux_erreur"])
        self.assertFalse(res["arret_demande"])

    def test_journal_une_ligne_par_semaine(self):
        rv.lancer(faux(["oui"] * 10), "2026-S51", self.r)
        self.assertTrue(rv.lancer(faux(["non"] * 10), "2026-S51", self.r)["deja_fait"])
        rv.lancer(faux(["non"] * 10), "2026-S51", self.r, force=True)
        lignes = (self.r / rv.JOURNAL).read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lignes), 1)
        self.assertEqual(json.loads(lignes[0])["non"], 10)

    def test_sec_n_ecrit_rien(self):
        res = rv.lancer(semaine="2026-S51", racine=self.r, sec=True)
        self.assertEqual(len(res["tires"]), 10)
        self.assertFalse((self.r / rv.JOURNAL).exists())

    def test_stop_seulement_si_demande(self):
        rv.lancer(faux(["non"] * 10), "2026-S51", self.r)
        self.assertFalse((self.r / "STOP").exists())
        res = rv.lancer(faux(["non"] * 10), "2026-S52", self.r, arreter=True)
        self.assertTrue(res["stop_pose"])
        self.assertTrue((self.r / "STOP").exists())

    def test_verificateur_agent_famille_exclue(self):
        vus = []

        def demander(messages, **k):
            vus.append(k)
            return {"texte": json.dumps({"verdict": "oui", "citation": "3 cm"}), "moteur": "faux", "modele": "m", "famille": "meta", "jetons": 5}
        v = rv.verificateur_par_defaut(["google"], self.r, lire_page=lambda u: {"texte": "3 cm"}, demander=demander)
        r = v({"champ": "c", "valeur": "3 cm", "url": "https://exemple.org/1"})
        self.assertEqual(r["verdict"], "oui")
        v2 = rv.verificateur_par_defaut([], self.r, lire_page=lambda u: (_ for _ in ()).throw(OSError("hors ligne")))
        self.assertEqual(v2({"champ": "c", "valeur": "v", "url": "https://x.org"})["verdict"], "illisible")


if __name__ == "__main__":
    unittest.main()
