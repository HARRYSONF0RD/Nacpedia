"""Tri de CADMOS (idée du fondateur, 2026-12-15) : les faits rangés par champ et par rang, chacun classé par CADMOS
(appuie / contredit / hors_sujet), un oubli = réponse redemandée, et tous les faits « appuie » rejoignent les appuis.
Cas réels : sociabilité de Badis badis (essai n°16) et difficulté refusée par le Sénat (essai n°17)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
import agents  # noqa: E402
import chaine_fiche as ch  # noqa: E402

FAITS = [
    {"id": "F9", "champ": "comportement", "valeur": "Paisible, les mâles se disputent les grottes",
     "extrait": "peaceful toward other species but males squabble over caves", "url": "https://www.aquaristatlas.com/oddballs/badis-badis/", "rang": "B"},
    {"id": "F14", "champ": "comportement", "valeur": "Vit de manière solitaire dans son milieu naturel",
     "extrait": "Occurs solitarily in rivers, ponds and ditches.", "url": "https://www.fishbase.se/summary/Badis-badis.html", "rang": "A"},
    {"id": "F27", "champ": "comportement", "valeur": "Vivant en petits groupes",
     "extrait": "Le Badis est un poisson vivant en petit groupes", "url": "https://www.fishipedia.fr/fr/poissons/badis-badis", "rang": "B"},
    {"id": "F19", "champ": "niveauDifficulte", "valeur": "7 sur 8", "extrait": "Difficulty7 of 8 measures",
     "url": "https://www.seriouslyfish.com/species/badis-badis/", "rang": "B"},
    {"id": "FP1", "champ": "niveauDifficulte", "valeur": "difficulté d'élevage : difficile (vocabulaire du site : Expert)",
     "extrait": "Difficulté d'élevagedifficile", "url": "https://www.fishipedia.fr/fr/poissons/badis-badis", "rang": "B", "par_script": True},
]
TRI = [{"fait": "F9", "champ": "comportement.cohabitation", "avis": "appuie"},
       {"fait": "F14", "champ": "comportement.sociabilite", "avis": "appuie"},
       {"fait": "F27", "champ": "comportement.sociabilite", "avis": "contredit"},
       {"fait": "F19", "champ": "niveauDifficulte", "avis": "appuie"},
       {"fait": "FP1", "champ": "niveauDifficulte", "avis": "appuie"}]
SORTIE = {"tri": TRI,
          "fiche": {"nomScientifique": "Badis badis", "niveauDifficulte": "Expert",
                    "comportement": {"sociabilite": "Solitaire", "cohabitation": "Paisible envers les autres espèces"}},
          "appuis": [{"champ": "comportement.sociabilite", "faits": ["F9"]},  # l'oubli de l'essai n°16
                     {"champ": "comportement.cohabitation", "faits": ["F9"]},
                     {"champ": "niveauDifficulte", "faits": ["FP1"]}]}  # l'oubli de l'essai n°17


def faux(*reponses):
    file = list(reponses)
    vus = []

    def dem(messages, **k):
        vus.append(messages)
        r = file.pop(0) if len(file) > 1 else file[0]
        return {"texte": json.dumps(r), "moteur": "faux", "famille": "google", "jetons": 1}
    dem.vus = vus
    return dem


class TestDossiers(unittest.TestCase):
    def test_ranges_par_champ_puis_rang(self):
        d = agents.dossiers(FAITS)
        self.assertEqual(list(d), ["comportement", "niveauDifficulte"])
        self.assertEqual([f["id"] for f in d["comportement"]], ["F14", "F27", "F9"])  # A d'abord, puis B

    def test_verifier_tri(self):
        entree = {"dossiers": agents.dossiers(FAITS)}
        self.assertEqual(agents.verifier_tri({"tri": TRI}, entree), [])
        err = agents.verifier_tri({"tri": TRI[:3]}, entree)
        self.assertIn("F19", err[0])
        self.assertIn("FP1", err[0])
        self.assertTrue(agents.verifier_tri({"tri": TRI + [{"fait": "F99", "champ": "x", "avis": "appuie"}]}, entree))


class TestRediger(unittest.TestCase):
    def test_oubli_redemande_puis_appuis_completes(self):
        incomplet = {**SORTIE, "tri": TRI[:2]}
        dem = faux(incomplet, SORTIE)
        with tempfile.TemporaryDirectory() as d:
            r = agents.rediger("Badis badis", FAITS, {"regne": "poisson"}, demander=dem, racine=d)
        self.assertEqual(r["essais"], 2)  # le tri incomplet a été renvoyé à CADMOS
        self.assertIn("non classé", dem.vus[1][-1]["content"])
        appuis = {a["champ"]: a["faits"] for a in r["sortie"]["appuis"]}
        self.assertEqual(appuis["comportement.sociabilite"], ["F9", "F14"])  # FishBase (A) n'est plus oublié
        self.assertEqual(appuis["niveauDifficulte"], ["FP1", "F19"])        # deux sites B indépendants
        self.assertEqual(r["contraires"], {"comportement.sociabilite": ["F27"]})
        f = r["sortie"]["fiche"]
        sites = {s["id"]: s["lien"] for s in f["sources"]["informations"]}
        self.assertIn("https://www.fishbase.se/summary/Badis-badis.html", [sites[i] for i in f["preuves"]["comportement.sociabilite"]])
        self.assertEqual(len(f["preuves"]["niveauDifficulte"]), 2)

    def test_champ_non_ecrit_ignore(self):
        s = {**SORTIE, "tri": TRI + [{"fait": "F14", "champ": "comportement.tailleGroupe", "avis": "appuie"}]}
        with tempfile.TemporaryDirectory() as d:
            r = agents.rediger("Badis badis", FAITS, {"regne": "poisson"}, demander=faux(s), racine=d)
        self.assertNotIn("comportement.tailleGroupe", {a["champ"] for a in r["sortie"]["appuis"]})


class TestDifficulteRefuseeParLeSenat(unittest.TestCase):
    def lancer(self, valeur):
        def dem(messages, **k):
            s = messages[0]["content"]
            if "(reecriture)" in s:
                return {"texte": json.dumps({"valeur": valeur, "faits": ["FP1", "F19"]}), "moteur": "f", "famille": "google", "jetons": 1}
            return {"texte": json.dumps({"verdicts": [{"champ": "niveauDifficulte", "verdict": "confirmée", "raison": "difficile",
                                                       "citation": "difficile"}]}), "moteur": "f", "famille": "meta", "jetons": 1}
        fiche = {"nomScientifique": "Badis badis", "niveauDifficulte": "Expert", "preuves": {}, "sources": {"informations": []}}
        appuis = []
        r = ch.reecrire_vitaux(fiche, "poisson", {"refus": ["niveauDifficulte"], "raisons": ["Sénat : 1 oui sur 3"]},
                               {"niveauDifficulte": "Expert"}, FAITS, appuis, "openai", forcer=("niveauDifficulte",), demander=dem)
        return fiche, appuis, r

    def test_reecrite_dans_le_vocabulaire(self):
        fiche, appuis, (notes, ok, att) = self.lancer("Expert")
        self.assertEqual((ok, att), (["niveauDifficulte"], None))
        self.assertEqual(appuis, [{"champ": "niveauDifficulte", "faits": ["FP1", "F19"]}])
        self.assertEqual(len(fiche["preuves"]["niveauDifficulte"]), 2)

    def test_hors_vocabulaire_refusee(self):
        fiche, _, (notes, ok, _) = self.lancer("Très difficile")
        self.assertEqual(ok, [])
        self.assertIn("hors vocabulaire", notes[0])
        self.assertEqual(fiche["niveauDifficulte"], "Expert")  # jamais « Non précisé » pour un champ à vocabulaire


if __name__ == "__main__":
    unittest.main()


class TestFicheCoquille(unittest.TestCase):
    """Essai n°19 (2026-12-16) : 65 faits classés, 16 champs appuyés, mais aucun texte dans la fiche."""
    COQUILLE = {**SORTIE, "fiche": {"nomScientifique": "Badis badis", "niveauDifficulte": "Expert",
                                    "comportement": {"sociabilite": "", "cohabitation": ["paisible"]}}}

    def test_coquille_refusee_puis_redemandee(self):
        dem = faux(self.COQUILLE, SORTIE)
        with tempfile.TemporaryDirectory() as d:
            r = agents.rediger("Badis badis", FAITS, {"regne": "poisson"}, demander=dem, racine=d)
        self.assertEqual(r["essais"], 2)
        self.assertIn("fiche incomplète", dem.vus[1][-1]["content"])
        self.assertEqual(r["sortie"]["fiche"]["comportement"]["sociabilite"], "Solitaire")

    def test_un_seul_oubli_tolere(self):
        s = {**SORTIE, "appuis": SORTIE["appuis"] + [{"champ": "reproduction", "faits": ["F9"]}]}
        self.assertEqual(agents.verifier_fiche(s, {}), [])

    def test_filtres_obligatoires(self):
        voc = {"groupes_obligatoires": ["zone", "regime"], "filtres_par_groupe": {"zone": ["fond"], "regime": ["carnivore"]}}
        err = agents.verifier_fiche(SORTIE, {"vocabulaire": voc})
        self.assertTrue(err and "zone, regime" in err[0])
        s = {**SORTIE, "fiche": {**SORTIE["fiche"], "filtres": ["fond", "carnivore"]}}
        self.assertEqual(agents.verifier_fiche(s, {"vocabulaire": voc}), [])

    def test_casse_des_chemins(self):
        f = {"parametresEau": {"pH": "6 à 8"}}
        self.assertEqual(agents._chemin_reel(f, "parametresEau.ph"), "parametresEau.pH")
        self.assertEqual(agents._chemin_reel(f, "parametresEau.gh"), "parametresEau.gh")


class TestEssai21(unittest.TestCase):
    """Essai n°21 (2026-12-16) : règne « Animalia » écrit par CADMOS, appuis posés sur des sections entières."""
    def test_regne_jamais_ecrit_par_cadmos(self):
        s = {**SORTIE, "fiche": {**SORTIE["fiche"], "regne": "Animalia", "type": "x", "milieu": "y"}}
        with tempfile.TemporaryDirectory() as d:
            r = agents.rediger("Badis badis", FAITS, {"regne": "poisson"}, demander=faux(s), racine=d)
        for c in ("regne", "type", "milieu"):
            self.assertNotIn(c, r["sortie"]["fiche"])

    def test_appui_de_section_deplie(self):
        fiche = {"comportement": {"sociabilite": "Solitaire", "cohabitation": "Paisible", "tailleGroupe": ""}}
        appuis = [{"champ": "comportement", "faits": ["F27"]}, {"champ": "comportement.sociabilite", "faits": ["F14"]}]
        self.assertEqual(agents.deplier_sections(fiche, appuis), ["comportement.cohabitation"])
        self.assertEqual({a["champ"]: a["faits"] for a in appuis},
                         {"comportement.sociabilite": ["F14"], "comportement.cohabitation": ["F27"]})
