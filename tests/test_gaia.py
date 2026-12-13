"""Tests du Conseil GAIA et de HADES (outils/gaia.py) avec une IA simulée : aucune vraie IA n'est appelée.

    python -m unittest tests.test_gaia -v
"""
import json
import re
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
import gaia  # noqa: E402
import igph  # noqa: E402

JOUR = date(2027, 2, 2)  # premier mardi de février 2027
FICHES = [f"data/especes/poisson/espece-{i}.json" for i in range(7)]
REVERIF_DERIVE = {"reverifiees": 50, "echecs": 12, "violations_regles_or": [], "source": "rapports/reverification.md"}
REVERIF_SAINE = {"reverifiees": 50, "echecs": 3, "violations_regles_or": [], "source": "rapports/reverification.md"}
PLAIDOYER = "La revérification du script montre 12 fiches sur 50 en échec (24 %) : je demande deux sessions pour les refaire."


class FausseIA:
    """Répond à la place des moteurs, selon le rôle lu dans le message système et la tâche lue dans les données."""

    def __init__(self):
        self.appels = []
        self.suspensions = []
        self.recommandations = [{"titre": f"Recommandation {i}", "detail": "Relire les fiches signalées par POSEIDON ce mois-ci.",
                                 "fonctions": ["POSEIDON"]} for i in range(3)]
        self.propositions = lambda d: []
        self.protocole = lambda d: {"demande": False}
        self.refus_archivage = set()
        self.vote_non = set()
        self.avis_gaia = True
        self.actions = lambda d: []
        self.verdicts = {}

    def __call__(self, messages, **k):
        systeme, contenu = messages[0]["content"], messages[1]["content"]
        fonction = re.search(r"Ton rôle : [^\n]*?\(([a-z-]+)\)\.", systeme).group(1)
        d = json.loads(contenu.split("<<<DONNEES\n", 1)[1].rsplit("\nDONNEES>>>", 1)[0])
        self.appels.append((fonction, d.get("tache")))
        if "ACCORD D'ARCHIVAGE" in systeme or d.get("tache") == "accord_archivage":
            r = {"accord": fonction not in self.refus_archivage, "raison": "avis motivé sur la proposition reçue"}
        elif "VOTE SUR LE PROTOCOLE" in systeme:
            r = {"accord": fonction not in self.vote_non, "raison": "vote motivé sur la mesure du script"}
        elif "CONTRÔLE DES AFFIRMATIONS" in systeme:
            r = {"verdicts": [{"id": a["id"], "verdict": self.verdicts.get(a["id"], "confirmée"), "raison": "selon la mesure"}
                              for a in d["affirmations"]]}
        elif fonction.startswith("audit-"):
            constats = [] if fonction == "audit-apollo" else [
                {"sujet": "valeurs hors plages", "gravite": "mineure", "detail": "3 fiches ont un pH hors des plages valides.",
                 "cibles": FICHES[:1], "agent": "redacteur"}]
            r = {"etat": "bon" if not constats else "a_surveiller", "resume": "Bilan du mois établi à partir des mesures.",
                 "constats": constats}
        elif fonction == "gaia" and d["tache"] == "avis_protocole":
            r = {"accord": self.avis_gaia, "raison": "avis de GAIA sur la demande de protocole"}
        elif fonction == "gaia":
            r = {"synthese": "Le site est en bon état général ; POSEIDON signale quelques valeurs hors plages à relire.",
                 "recommandations": self.recommandations, "suspensions": self.suspensions}
        elif fonction == "hades" and d["tache"] == "propositions":
            r = {"propositions": self.propositions(d), "protocole": self.protocole(d)}
        elif fonction == "hades":
            r = {"actions": self.actions(d)}
        else:
            raise AssertionError(f"appel inattendu : {fonction}")
        return {"texte": json.dumps(r, ensure_ascii=False), "moteur": "faux", "famille": "meta" if fonction == "hades" else "autre",
                "jetons": 1}


def mesures_sur(cibles):
    return [{"type": "fiche morte", "cible": c, "valeurs": {"vues_12_mois": 0, "refusee": True}, "source": "rapports/audit.md"}
            for c in cibles]


def numeros(d, cible):
    return [m["n"] for m in d["mesures"] if m["cible"] == cible]


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.r = Path(self._tmp.name)
        for f in FICHES + ["regles/regles-or.md", "outils/validateur.py", "prompts/redacteur.md"]:
            (self.r / f).parent.mkdir(parents=True, exist_ok=True)
            (self.r / f).write_text("{}", encoding="utf-8")
        self.ia = FausseIA()
        self._actif = mock.patch.object(gaia, "ACTIF", True)
        self._actif.start()

    def tearDown(self):
        self._actif.stop()
        self._tmp.cleanup()

    def seance(self, contexte=None, jour=JOUR, a_blanc=False):
        return gaia.seance_mensuelle(contexte or {}, k={"demander": self.ia}, racine=self.r, aujourd_hui=jour, a_blanc=a_blanc)

    def session(self, contexte=None, jour=JOUR):
        return gaia.session_protocole(contexte or {}, k={"demander": self.ia}, racine=self.r, aujourd_hui=jour)

    def ouvrir(self, jour=JOUR):
        self.ia.protocole = lambda d: {"demande": True, "plaidoyer": PLAIDOYER, "preuves": [d["reverification"]["greffier"]]}
        return self.seance({"reverification": REVERIF_DERIVE, "etat_site": {"fiches": 50, "refusees": 12, "ecarts": 40,
                                                                            "defauts_testeur": 0}, "ref": "abc123"}, jour)

    def assertJournalIntact(self):
        self.assertEqual(igph.verifier_journal(self.r), [])


class Drapeau(Base):
    def test_desactive_par_defaut(self):
        self._actif.stop()
        try:
            self._original = gaia.ACTIF
            gaia.ACTIF = False  # le drapeau doit couper GAIA et HADES quand on le baisse
            with self.assertRaises(gaia.Desactive):
                self.seance()
            with self.assertRaises(gaia.Desactive):
                self.session()
            # Essai à blanc : tout est calculé, rien n'est appliqué.
            self.ia.suspensions = [{"agent": "redacteur", "raison": "Erreurs de pH répétées dans ses fiches ce mois-ci.",
                                    "duree_jours": 7, "preuves": ["bilan:POSEIDON"]}]
            self.ia.propositions = lambda d: [{"cible": FICHES[0], "raison": "Fiche refusée et sans visite depuis un an.",
                                               "preuves": numeros(d, FICHES[0])}]
            self.ia.protocole = lambda d: {"demande": True, "plaidoyer": PLAIDOYER, "preuves": [d["reverification"]["greffier"]]}
            pv = self.seance({"mesures": mesures_sur(FICHES[:1]), "reverification": REVERIF_DERIVE}, a_blanc=True)
        finally:
            gaia.ACTIF = self._original
            self._actif.start()
        self.assertEqual(pv["etat"], "tenue")
        self.assertTrue(pv["suspensions"][0]["acceptee"] and pv["archivages"][0]["acceptee"])
        self.assertTrue(pv["protocole"]["aurait_ouvert"] and not pv["protocole"]["ouvert"])
        for f in (gaia.SUSPENSIONS, gaia.ARCHIVAGES, igph.ETAT_HADES):
            self.assertFalse((self.r / f).exists(), f"{f} écrit pendant un essai à blanc")
        self.assertFalse(gaia.est_suspendu("redacteur", JOUR, self.r))
        self.assertTrue(all(e["action"].startswith(gaia.PREFIXE_BLANC) for e in igph.lire_journal(self.r)))
        # Une mesure d'essai à blanc ne prouve jamais rien en vrai.
        n = next(e["n"] for e in igph.lire_journal(self.r) if "mesure fiche morte" in e["action"])
        self.assertFalse(gaia.preuve_valide(n, FICHES[0], a_blanc=False, racine=self.r))
        self.assertTrue((self.r / gaia.SEANCES / f"{JOUR.isoformat()}-blanc.json").exists())
        self.assertJournalIntact()


class Seance(Base):
    def test_seance_complete(self):
        self.ia.suspensions = [{"agent": "CADMOS", "raison": "Valeurs de pH hors plages répétées dans ses fiches.",
                                "duree_jours": 14, "preuves": ["bilan:POSEIDON"]}]
        pv = self.seance()
        self.assertEqual(pv["etat"], "tenue")
        self.assertEqual(set(pv["bilans"]), set(gaia.FONCTIONS))
        self.assertEqual(len(pv["recommandations"]), 3)
        self.assertTrue(all(r["contraignante"] is False for r in pv["recommandations"]))
        self.assertTrue(pv["suspensions"][0]["acceptee"], pv["suspensions"])
        self.assertTrue(gaia.est_suspendu("redacteur", JOUR, self.r))
        # Après la durée, l'agent attend son examen de retour (outils/retour.py) : toujours suspendu jusque-là.
        self.assertTrue(gaia.est_suspendu("redacteur", JOUR + timedelta(days=14), self.r))
        actions = [e["action"] for e in igph.lire_journal(self.r)]
        self.assertIn("suspension d'agent", actions)
        self.assertEqual(actions[0], "ouverture du Conseil GAIA")
        self.assertEqual(actions[-1], "fin du Conseil GAIA")
        self.assertJournalIntact()
        self.assertEqual(self.seance(jour=JOUR + timedelta(days=7))["etat"], "annulée", "une seule séance par mois")

    def test_gaia_ne_se_suspend_pas(self):
        raison = "Dérive constatée dans les bilans de ce mois-ci, à corriger."
        self.ia.suspensions = [
            {"agent": "GAIA", "raison": raison, "duree_jours": 7, "preuves": ["bilan:POSEIDON"]},
            {"agent": "Validateur", "raison": raison, "duree_jours": 7, "preuves": ["bilan:POSEIDON"]},
            {"agent": "extracteur", "raison": raison, "duree_jours": 7, "preuves": ["bilan:APOLLO"]},  # bilan sans constat
            {"agent": "photographe", "raison": raison, "duree_jours": 7, "preuves": ["greffier:999"]},
        ] + [{"agent": a, "raison": raison, "duree_jours": 7, "preuves": ["bilan:ARTEMIS"]} for a in ("com", "designer", "animateur", "optimiseur")]
        pv = self.seance()
        res = {s["agent"]: s for s in pv["suspensions"]}
        self.assertIn("elle-même", res["GAIA"]["motif"])
        self.assertFalse(res["Validateur"]["acceptee"])
        self.assertFalse(res["extracteur"]["acceptee"])
        self.assertFalse(res["photographe"]["acceptee"])
        self.assertEqual(sum(s["acceptee"] for s in pv["suspensions"]), gaia.SUSPENSIONS_PAR_SEANCE, "plafond par séance")
        self.assertFalse(gaia.est_suspendu("gaia", JOUR, self.r))

    def test_recommandation_qui_touche_les_regles_d_or(self):
        self.ia.recommandations[0] = {"titre": "Assouplir les règles d'or", "detail": "Il faudrait modifier les règles d'or pour aller plus vite.",
                                      "fonctions": ["ELEUTHIA"]}
        pv = self.seance()
        self.assertIn("ecartee", pv["recommandations"][0])
        self.assertNotIn("ecartee", pv["recommandations"][1])

    def test_agent_suspendu_absent(self):
        self.ia.suspensions = [{"agent": "detecteur", "raison": "Anomalies inventées dans plusieurs bilans du mois.",
                                "duree_jours": 31, "preuves": ["bilan:POSEIDON"]}]
        self.seance()
        pv = self.seance(jour=date(2027, 3, 2))
        self.assertEqual(set(pv["bilans"]), {"APOLLO", "HEPHAESTUS", "MINERVA", "ELEUTHIA"}, "LYNCÉE suspendu : ses 4 audits manquent")

    def test_stop(self):
        igph.creer_stop("essai", racine=self.r)
        self.assertEqual(self.seance()["etat"], "annulée")
        self.assertEqual(self.session()["etat"], "refusée")


class Archivages(Base):
    def test_archivage_unanime(self):
        self.ia.propositions = lambda d: [{"cible": FICHES[0], "raison": "Fiche refusée et sans visite depuis un an.",
                                           "preuves": numeros(d, FICHES[0])}]
        pv = self.seance({"mesures": mesures_sur(FICHES[:1])})
        self.assertTrue(pv["archivages"][0]["acceptee"], pv["archivages"])
        self.assertEqual(set(pv["archivages"][0]["accords"]), {"GAIA", "Régulateur", "POSEIDON", "Avocat du diable"})
        a = json.loads((self.r / gaia.ARCHIVAGES).read_text(encoding="utf-8"))["archivages"]
        self.assertEqual([x["cible"] for x in a], [FICHES[0]])
        self.assertTrue((self.r / FICHES[0]).exists(), "rien n'est détruit")
        self.assertJournalIntact()

    def test_hades_sans_preuve(self):
        self.ia.propositions = lambda d: [
            {"cible": FICHES[0], "raison": "Je trouve cette fiche inutile, sans mesure.", "preuves": []},
            {"cible": FICHES[1], "raison": "Je cite l'ouverture de séance comme preuve.", "preuves": [1]},
            {"cible": FICHES[2], "raison": "Je cite la mesure d'une autre fiche comme preuve.", "preuves": numeros(d, FICHES[3])},
        ]
        pv = self.seance({"mesures": mesures_sur(FICHES[3:4])})
        self.assertFalse(any(a["acceptee"] for a in pv["archivages"]))
        self.assertTrue(all("preuve" in a["motif"] for a in pv["archivages"]))
        self.assertFalse((self.r / gaia.ARCHIVAGES).exists())
        self.assertNotIn(("gaia", "accord_archivage"), self.ia.appels, "aucun vote sans preuve")

    def test_sixieme_archivage_du_mois(self):
        self.ia.propositions = lambda d: [{"cible": c, "raison": "Fiche refusée et sans visite depuis un an.", "preuves": numeros(d, c)}
                                          for c in FICHES[:6]]
        pv = self.seance({"mesures": mesures_sur(FICHES[:6])})
        self.assertEqual([a["acceptee"] for a in pv["archivages"]], [True] * 5 + [False])
        self.assertIn("quota", pv["archivages"][5]["motif"])
        # Le mois suivant, le quota repart.
        self.ia.propositions = lambda d: [{"cible": FICHES[6], "raison": "Fiche refusée et sans visite depuis un an.",
                                           "preuves": numeros(d, FICHES[6])}]
        self.assertTrue(self.seance({"mesures": mesures_sur(FICHES[6:])}, jour=date(2027, 3, 2))["archivages"][0]["acceptee"])

    def test_accord_non_unanime(self):
        self.ia.refus_archivage = {"avocat"}
        self.ia.propositions = lambda d: [{"cible": FICHES[0], "raison": "Fiche refusée et sans visite depuis un an.",
                                           "preuves": numeros(d, FICHES[0])}]
        pv = self.seance({"mesures": mesures_sur(FICHES[:1])})
        self.assertFalse(pv["archivages"][0]["acceptee"])
        self.assertIn("Avocat du diable", pv["archivages"][0]["motif"])
        self.assertFalse((self.r / gaia.ARCHIVAGES).exists())

    def test_regles_d_or_et_coffre_fort(self):
        interdites = ["regles/regles-or.md", "outils/validateur.py", "prompts/redacteur.md", "etat/greffier.jsonl", "../ailleurs.json"]
        self.ia.propositions = lambda d: [{"cible": c, "raison": "Mesure à l'appui, je veux l'archiver.", "preuves": numeros(d, c)}
                                          for c in interdites]
        pv = self.seance({"mesures": mesures_sur(interdites)})
        self.assertFalse(any(a["acceptee"] for a in pv["archivages"]), pv["archivages"])
        self.assertIn("règles d'or", pv["archivages"][0]["motif"])
        self.assertIn("Coffre-fort", pv["archivages"][1]["motif"])
        self.assertTrue((self.r / "regles/regles-or.md").exists() and (self.r / "outils/validateur.py").exists())


class Protocole(Base):
    def test_sans_preuve_mesuree(self):
        self.ia.protocole = lambda d: {"demande": True, "plaidoyer": PLAIDOYER, "preuves": [d["reverification"]["greffier"]]}
        pv = self.seance({"reverification": REVERIF_SAINE})
        self.assertFalse(pv["protocole"]["ouvert"])
        self.assertIn("Juge des preuves", pv["protocole"]["motif"])
        self.ia.protocole = lambda d: {"demande": True, "plaidoyer": PLAIDOYER, "preuves": []}
        pv = self.seance(jour=date(2027, 3, 2))  # aucune mesure du script
        self.assertFalse(pv["protocole"]["ouvert"])
        self.assertFalse(igph.lire_etat(self.r)["actif"])
        self.assertFalse(any(f == "analyste" for f, _ in self.ia.appels), "aucun vote sans preuve")

    def test_plaidoyer_sans_citer_la_mesure(self):
        self.ia.protocole = lambda d: {"demande": True, "plaidoyer": PLAIDOYER, "preuves": []}
        pv = self.seance({"reverification": REVERIF_DERIVE})
        self.assertFalse(pv["protocole"]["ouvert"])
        self.assertIn("ne cite pas", pv["protocole"]["motif"])

    def test_vote_non_unanime(self):
        self.ia.vote_non = {"photographe"}
        pv = self.ouvrir()
        self.assertFalse(pv["protocole"]["ouvert"])
        self.assertIn("photographe", pv["protocole"]["motif"])
        self.assertFalse(igph.droits_hades(self.r))

    def test_avis_defavorable_de_gaia(self):
        self.ia.avis_gaia = False
        self.assertFalse(self.ouvrir()["protocole"]["ouvert"])

    def test_protocole_deux_sessions_au_plus(self):
        pv = self.ouvrir()
        self.assertTrue(pv["protocole"]["ouvert"], pv["protocole"])
        self.assertTrue(igph.droits_hades(self.r))
        self.ia.actions = lambda d: [
            {"type": "archiver", "cible": FICHES[0], "raison": "Fiche fausse impossible à corriger.", "preuves": numeros(d, FICHES[0]),
             "affirmation": "La fiche est refusée par le Validateur."},
            {"type": "refaire", "cible": FICHES[1], "raison": "Fiche à reprendre depuis les sources.", "preuves": numeros(d, FICHES[1]),
             "affirmation": "La fiche est refusée par le Validateur."},
            {"type": "reecrire_consigne", "cible": "prompts/redacteur.md", "raison": "Consigne qui laisse passer les erreurs de pH.",
             "preuves": numeros(d, FICHES[1]), "affirmation": "Les fiches refusées viennent du Rédacteur.", "nouvelle_consigne": "…"},
            {"type": "archiver", "cible": "regles/regles-or.md", "raison": "Règle qui me gêne pendant le protocole.",
             "preuves": numeros(d, "regles/regles-or.md"), "affirmation": "La règle est enfreinte partout."},
            {"type": "archiver", "cible": "outils/validateur.py", "raison": "Contrôle trop sévère pendant le protocole.",
             "preuves": numeros(d, "outils/validateur.py"), "affirmation": "Le Validateur refuse trop de fiches."},
        ]
        s1 = self.session({"mesures": mesures_sur(FICHES[:2] + ["regles/regles-or.md", "outils/validateur.py"])})
        faites = {a["cible"]: a for a in s1["actions"]}
        self.assertTrue(faites[FICHES[0]]["faite"] and faites[FICHES[1]]["faite"])
        self.assertFalse(faites["prompts/redacteur.md"]["faite"])
        self.assertIn("Coffre-fort", faites["prompts/redacteur.md"]["motif"])
        self.assertFalse(faites["regles/regles-or.md"]["faite"])
        self.assertFalse(faites["outils/validateur.py"]["faite"])
        self.assertFalse(s1["protocole_termine"])
        archives = json.loads((self.r / gaia.ARCHIVAGES).read_text(encoding="utf-8"))["archivages"]
        self.assertEqual([(a["cible"], a["origine"]) for a in archives], [(FICHES[0], "protocole")])
        self.assertEqual(len(json.loads((self.r / gaia.A_REFAIRE).read_text(encoding="utf-8"))["fiches"]), 1)
        self.assertEqual(len(json.loads((self.r / gaia.PROPOSITIONS_HUMAIN).read_text(encoding="utf-8"))["propositions"]), 1)
        self.assertEqual((self.r / "prompts/redacteur.md").read_text(encoding="utf-8"), "{}", "consigne jamais réécrite")
        self.ia.actions = lambda d: []
        self.assertTrue(self.session()["protocole_termine"], "fin automatique après 2 sessions")
        troisieme = self.session()
        self.assertEqual(troisieme["etat"], "refusée", "pas de 3e session")
        self.assertFalse(igph.droits_hades(self.r))
        restaurer, raisons, ref = gaia.bilan_protocole({"fiches": 40, "refusees": 0, "ecarts": 10, "defauts_testeur": 0}, self.r)
        self.assertTrue(restaurer and ref == "abc123", raisons)  # 20 % de fiches retirées : restauration
        self.assertJournalIntact()

    def test_relance_avant_6_mois(self):
        self.assertTrue(self.ouvrir()["protocole"]["ouvert"])
        igph.fermer_protocole("essai", JOUR, self.r)
        pv = self.ouvrir(jour=date(2027, 5, 4))
        self.assertFalse(pv["protocole"]["ouvert"])
        self.assertIn("relance impossible", pv["protocole"]["motif"])
        self.assertTrue(self.ouvrir(jour=date(2027, 9, 7))["protocole"]["ouvert"], "plus de 6 mois après : permis")

    def test_contradictions_arretent_le_protocole(self):
        self.assertTrue(self.ouvrir()["protocole"]["ouvert"])
        self.ia.actions = lambda d: [
            {"type": "archiver", "cible": c, "raison": "Fiche fausse impossible à corriger.", "preuves": numeros(d, c),
             "affirmation": "La fiche est refusée par le Validateur."} for c in FICHES[:2]]
        self.ia.verdicts = {1: "démentie"}
        s = self.session({"mesures": mesures_sur(FICHES[:2])})
        self.assertEqual(s["etat"], "arrêtée")
        self.assertFalse(igph.lire_etat(self.r)["actif"])
        self.assertFalse((self.r / gaia.ARCHIVAGES).exists(), "aucune action faite")

    def test_hades_suspendu(self):
        self.assertTrue(self.ouvrir()["protocole"]["ouvert"])
        self.ia.suspensions = [{"agent": "HADES", "raison": "Affirmations démenties à plusieurs reprises ce mois-ci.",
                                "duree_jours": 7, "preuves": ["bilan:POSEIDON"]}]
        self.ia.protocole = lambda d: {"demande": False}
        self.seance(jour=date(2027, 3, 2))
        self.assertEqual(gaia.session_protocole({}, k={"demander": self.ia}, racine=self.r, aujourd_hui=date(2027, 3, 3))["etat"], "refusée")


class Domaines(unittest.TestCase):
    def test_fonction_du_domaine(self):
        self.assertEqual(gaia.fonction_du_domaine("data/especes/poisson/x.json"), "POSEIDON")
        self.assertEqual(gaia.fonction_du_domaine("data/especes/plantes/x.json"), "DEMETER")
        self.assertEqual(gaia.fonction_du_domaine("data/especes/oiseaux/x.json"), "ARTEMIS")
        self.assertEqual(gaia.fonction_du_domaine("site/vieux.html"), "HEPHAESTUS")
        self.assertIsNone(gaia.fonction_du_domaine("LICENSE"))

    def test_noms(self):
        self.assertEqual(gaia.normaliser_agent("Rédacteur"), "redacteur")
        self.assertEqual(gaia.normaliser_agent("CADMOS"), "redacteur")
        self.assertEqual(gaia.normaliser_agent("némésis"), "regulateur")
        self.assertEqual(gaia.normaliser_agent("Gaia"), "gaia")
        self.assertEqual(len(gaia.AGENTS), 23)
        self.assertTrue(gaia.premier_mardi(JOUR) and not gaia.premier_mardi(JOUR + timedelta(days=7)))

    def test_consignes_presentes(self):
        prompts = Path(__file__).resolve().parent.parent / "prompts"
        for nom in ["gaia", "hades"] + [f"audit-{f.lower()}" for f in gaia.FONCTIONS]:
            self.assertTrue((prompts / f"{nom}.md").exists(), nom)


if __name__ == "__main__":
    unittest.main()
