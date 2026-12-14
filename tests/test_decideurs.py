"""Tests de CLIO et MÉTIS (outils/decideurs.py), avec une IA simulée."""
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
import agent  # noqa: E402
import decideurs as d  # noqa: E402
import igph  # noqa: E402

STATS = {"date": "2026-12-12T10:00:00+00:00", "semaine": "2026-S50",
         "contenu": {"total": 120, "par_fichier": {"poisson": 65, "plantes": 20, "terrarium": 35}, "beta": 14,
                     "ecrites_par_le_conseil": 0, "plus_de_6_mois": 2,
                     "a_mettre_a_jour": [{"fiche": "data/especes/poisson/Danio rerio.json", "derniere_modification": "2026-03-01"},
                                         {"fiche": "data/especes/plantes/Anubias barteri.json", "derniere_modification": "2026-04-02"}]},
         "signalements": {"ouvertes": 3, "ouvertes_par_etiquette": {"signalement": 2, "idée": 1}, "recues_cette_semaine": {"signalement": 1}},
         "visites_du_depot": "indisponible", "visites_du_site": "indisponible : aucune mesure d'audience installée"}

BON_CONSTAT = {"constat": [
    {"indicateur": "contenu.total", "valeur": 120, "phrase": "Le site compte 120 fiches publiées."},
    {"indicateur": "contenu.beta", "valeur": 14, "phrase": "14 fiches portent encore le badge bêta."},
    {"indicateur": "contenu.plus_de_6_mois", "valeur": 2, "phrase": "2 fiches n'ont pas bougé depuis plus de 6 mois."},
    {"indicateur": "signalements.ouvertes", "valeur": 3, "phrase": "3 signalements attendent une réponse."}],
    "pages_faibles": [{"fiche": "data/especes/poisson/Danio rerio.json", "raison": "pas modifiée depuis plus de 6 mois"}],
    "indisponible": ["visites_du_site"],
    "resume": "Le contenu progresse ; trois signalements restent ouverts et deux fiches sont anciennes."}

RESULTATS = [{"id": "ideateur-contenu-1", "titre": "Section quiz", "retenue": True, "score": 31.5},
             {"id": "ideateur-formats-1", "titre": "Comparateur d'espèces", "retenue": True, "score": 28},
             {"id": "ideateur-tendances-2", "titre": "Espèce du mois", "retenue": False, "score": 18}]
IDEES = [{"id": "ideateur-contenu-1", "type": "section"}, {"id": "ideateur-formats-1", "type": "fonction"},
         {"id": "ideateur-tendances-2", "type": "format"}]


def action(titre, type_, appuis, idee=None, pourquoi="Répond à ce que montre le constat de la semaine."):
    a = {"titre": titre, "type": type_, "pourquoi": pourquoi, "appuis": appuis, "mesure": "On le verra dans les stats de samedi prochain."}
    if idee:
        a["idee"] = idee
    return a


BONNES_ACTIONS = {"actions": [
    action("Lancer la section quiz", "idee", ["ideateur-contenu-1"], "ideateur-contenu-1"),
    action("Mettre à jour les fiches anciennes", "mise-a-jour", ["contenu.plus_de_6_mois"],
           pourquoi="2 fiches n'ont pas été modifiées depuis plus de 6 mois."),
    action("Répondre aux signalements ouverts", "correction", ["signalements.ouvertes"])],
    "resume": "Une section, des mises à jour et les signalements."}


def faux(reponses, vus=None):
    """IA simulée : renvoie les réponses dans l'ordre, par fonction (analyste, stratege)."""
    files = {f: iter(r) for f, r in reponses.items()}

    def demander(messages, **k):
        fonction = re.search(r"\(([a-z-]+)\)\.", messages[0]["content"]).group(1)
        if vus is not None:
            vus.append((fonction, messages[0]["content"], messages[1]["content"]))
        return {"texte": json.dumps(next(files[fonction])), "moteur": "faux", "famille": "meta", "jetons": 1}
    return demander


class TestConsignes(unittest.TestCase):
    def test_consignes_du_conseil(self):
        for fonction, nom in (("analyste", "CLIO"), ("stratege", "MÉTIS"), ("avocat", "MOMOS"), ("com", "HERMÈS")):
            a = agent.Agent(fonction, nom, {})
            self.assertIn(nom, a.consigne())
            self.assertLess(len(a._consigne_role()), 1600, fonction)  # même longueur que les autres consignes
            # compétences communes (intégrité du juge, 2026-12-14) : courtes, pour les quotas
            self.assertLess(len(agent.competences(fonction)), 1000, fonction)


class TestClio(unittest.TestCase):
    def test_bon_constat(self):
        with tempfile.TemporaryDirectory() as r:
            c, refus = d.constat(STATS, demander=faux({"analyste": [BON_CONSTAT]}), racine=r)
            self.assertEqual(refus, [])
            self.assertEqual(c["constat"][0]["valeur"], 120)
            self.assertEqual(igph.verifier_journal(r), [])

    def test_chiffre_invente_puis_corrige(self):
        faux_constat = json.loads(json.dumps(BON_CONSTAT))
        faux_constat["constat"][0]["phrase"] = "Le site compte 150 fiches, soit 12 % de plus."
        vus = []
        with tempfile.TemporaryDirectory() as r:
            c, refus = d.constat(STATS, demander=faux({"analyste": [faux_constat, BON_CONSTAT]}, vus), racine=r)
        self.assertEqual((c, refus), (BON_CONSTAT, []))
        self.assertIn("150", vus[1][2])  # le refus du script est renvoyé à CLIO

    def test_refus_definitif(self):
        mauvais = json.loads(json.dumps(BON_CONSTAT))
        mauvais["constat"][0]["valeur"] = 125                       # valeur non recopiée
        mauvais["constat"][1]["indicateur"] = "visites.pages_vues"  # indicateur inventé
        mauvais["pages_faibles"] = [{"fiche": "data/especes/poisson/Inventus.json", "raison": "fiche jamais vue dans les stats"}]
        mauvais["resume"] = "Le site a reçu 4000 visites cette semaine, beaucoup plus que prévu."
        with tempfile.TemporaryDirectory() as r:
            c, refus = d.constat(STATS, demander=faux({"analyste": [mauvais, mauvais]}), racine=r)
        self.assertIsNone(c)
        texte = " | ".join(refus)
        for attendu in ("125", "visites.pages_vues", "Inventus", "4000"):
            self.assertIn(attendu, texte)

    def test_groupe_refuse(self):
        c = json.loads(json.dumps(BON_CONSTAT))
        c["constat"][0] = {"indicateur": "contenu.par_fichier", "valeur": "65", "phrase": "Les poissons dominent le site."}
        self.assertTrue(any("groupe" in x for x in d.verifier_constat(c, STATS)))

    def test_nombres(self):
        self.assertEqual(d.nombres("1 200 fiches, 3,50 € et 07"), {"1200", "3.5", "7"})
        self.assertIn("6", d.nombres_de({"plus_de_6_mois": 2}))


class TestMetis(unittest.TestCase):
    def verif(self, sortie):
        return d.verifier_actions(sortie, BON_CONSTAT, RESULTATS, IDEES)

    def test_bonnes_actions(self):
        self.assertEqual(self.verif(BONNES_ACTIONS), [])

    def test_idee_ecartee(self):
        s = json.loads(json.dumps(BONNES_ACTIONS))
        s["actions"].append(action("Espèce du mois", "idee", ["ideateur-tendances-2"], "ideateur-tendances-2"))
        self.assertTrue(any("écartée" in x for x in self.verif(s)))

    def test_gagnante_manquante(self):
        s = json.loads(json.dumps(BONNES_ACTIONS))
        s["actions"][0] = action("Comparateur", "idee", ["ideateur-formats-1"], "ideateur-formats-1")
        self.assertTrue(any("mieux classée" in x for x in self.verif(s)))

    def test_deux_chantiers(self):
        s = json.loads(json.dumps(BONNES_ACTIONS))
        s["actions"].append(action("Comparateur", "idee", ["ideateur-formats-1"], "ideateur-formats-1"))
        self.assertTrue(any("un seul à la fois" in x for x in self.verif(s)))

    def test_appui_et_chiffre_inventes(self):
        s = json.loads(json.dumps(BONNES_ACTIONS))
        s["actions"][2] = action("Attirer du monde", "fiches", ["visites.site"], pourquoi="Viser 500 visiteurs de plus par jour.")
        s["actions"].append(action("Idée fantôme", "idee", ["ideateur-x-9"], "ideateur-x-9"))
        texte = " | ".join(self.verif(s))
        for attendu in ("visites.site", "500", "ideateur-x-9"):
            self.assertIn(attendu, texte)

    def test_trop_peu_d_actions(self):
        deux = {"actions": BONNES_ACTIONS["actions"][:2], "resume": "Seulement deux actions cette fois."}
        with tempfile.TemporaryDirectory() as r:
            with self.assertRaises(agent.ErreurAgent):  # le schéma exige 3 à 5 actions (3 essais)
                d.actions(BON_CONSTAT, RESULTATS, IDEES, demander=faux({"stratege": [deux] * 3}), racine=r)

    def test_decider_bout_en_bout(self):
        mauvais = json.loads(json.dumps(BONNES_ACTIONS))
        mauvais["actions"][0]["idee"] = "ideateur-tendances-2"
        vus = []
        with tempfile.TemporaryDirectory() as r:
            res = d.decider(STATS, RESULTATS, IDEES, demander=faux({"analyste": [BON_CONSTAT],
                                                                     "stratege": [mauvais, BONNES_ACTIONS]}, vus), racine=r)
            self.assertEqual(igph.verifier_journal(r), [])
        self.assertEqual((res["constat"], res["actions"], res["refus"]), (BON_CONSTAT, BONNES_ACTIONS, []))
        self.assertEqual([v[0] for v in vus], ["analyste", "stratege", "stratege"])
        self.assertIn("écartée", vus[2][2])

    def test_decider_sans_constat(self):
        mauvais = json.loads(json.dumps(BON_CONSTAT))
        mauvais["resume"] = "Le site a gagné 900 lecteurs, une hausse énorme."
        vus = []
        with tempfile.TemporaryDirectory() as r:
            res = d.decider(STATS, RESULTATS, IDEES, demander=faux({"analyste": [mauvais, mauvais]}, vus), racine=r)
        self.assertIsNone(res["actions"])
        self.assertTrue(res["refus"][0].startswith("CLIO"))
        self.assertNotIn("stratege", [v[0] for v in vus])  # MÉTIS n'est pas appelé sans constat valide


if __name__ == "__main__":
    unittest.main()
