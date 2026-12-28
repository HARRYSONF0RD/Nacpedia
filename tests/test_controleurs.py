"""Tests des contrôleurs (étape 6) : un brouillon piégé est bloqué, même si les agents IA disent « tout va bien »."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
import controleurs as c  # noqa: E402


def faux_demander(par_role):
    """Répond selon l'agent (repéré dans le message système) ; garde les familles exclues."""
    appels = []

    def demander(messages, **k):
        sys_msg = messages[0]["content"]
        role = next(r for r in par_role if f"({r})" in sys_msg)
        appels.append((role, k.get("exclure_familles")))
        rep = par_role[role]
        if isinstance(rep, list):  # réponses successives (contre-expertise)
            rep = rep.pop(0) if len(rep) > 1 else rep[0]
        return {"texte": json.dumps(rep), "moteur": "faux", "modele": "m", "famille": "google", "jetons": 1}
    demander.appels = appels
    return demander


TOUT_VA_BIEN = {"verificateur": {"verdicts": [{"champ": "parametresEau.temperature", "verdict": "confirmée", "raison": "conforme aux extraits"}]},
                "detecteur": {"anomalies": []}, "gardien": {"alertes": []}}
FAITS = [{"id": "F1", "valeur": "20-26 °C", "extrait": "une eau de 20 à 26 °C", "url": "https://fr.wikipedia.org/wiki/N"}]
APPUIS = [{"champ": "parametresEau.temperature", "faits": ["F1"]}]


class TestControleurs(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.d.cleanup()

    def lancer(self, fiche, reponses=TOUT_VA_BIEN, appuis=APPUIS, ecarts=()):
        dem = faux_demander(reponses)
        with mock.patch.object(c.validateur, "valider", return_value=list(ecarts)):
            r = c.controler(fiche, "poisson", FAITS, appuis, "openai", demander=dem, racine=self.d.name)
        return r, dem

    def test_fiche_propre_passe(self):
        r, dem = self.lancer({"nomScientifique": "X y", "accroche": "a", "parametresEau": {"temperature": "20-26 °C"}})
        self.assertFalse(r["bloque"], r["raisons"])
        self.assertEqual({f for _, f in dem.appels}, {("openai",)})  # contrôle croisé sur les 3 agents
        self.assertEqual(len(dem.appels), 3)

    def test_phrase_sans_source(self):
        fiche = {"nomScientifique": "X y", "accroche": "a", "parametresEau": {"temperature": "20-26 °C"},
                 "comportement": "Très sociable avec tout le monde."}
        r, _ = self.lancer(fiche)
        self.assertTrue(r["bloque"])
        self.assertEqual(r["orphelins"], ["comportement"])

    def test_temperature_absurde_par_le_validateur(self):
        piege = c.validateur.Ecart("I09", "erreur", "ia", "parametresEau.temperature = 45 hors de la plage valide -2 – 33")
        r, _ = self.lancer({"nomScientifique": "X y", "accroche": "a", "parametresEau": {"temperature": "45 °C"}}, ecarts=[piege])
        self.assertTrue(r["bloque"])
        self.assertTrue(any("I09" in x for x in r["raisons"]))

    def test_temperature_absurde_reelle(self):
        # Sans simulation : le vrai Validateur et les vraies plages refusent 45 °C pour un poisson.
        fiche = {"nomScientifique": "X y", "redigePar": "conseil-ia", "parametresEau": {"temperature": "40-45 °C"}}
        ecarts = c.validateur.valider(fiche, "poisson", strict=True)
        self.assertTrue(any(e.code == "I09" for e in ecarts))

    def test_dose_bloquee_par_script(self):
        fiche = {"nomScientifique": "X y", "accroche": "a", "parametresEau": {"temperature": "20-26 °C"},
                 "sante": "En cas de point blanc, 2 mg/l de vert de malachite pendant 5 jours."}
        r, _ = self.lancer(fiche, appuis=APPUIS + [{"champ": "sante", "faits": ["F1"]}])
        self.assertTrue(any("ASCLÉPIOS (script)" in x for x in r["raisons"]))

    def test_veto_des_agents(self):
        rep = dict(TOUT_VA_BIEN)
        rep["verificateur"] = {"verdicts": [{"champ": "parametresEau.temperature", "verdict": "démentie", "raison": "l'extrait dit 20 à 26"}]}
        r, _ = self.lancer({"nomScientifique": "X y", "accroche": "a", "parametresEau": {"temperature": "18-30 °C"}}, rep)
        self.assertTrue(r["bloque"])
        rep = dict(TOUT_VA_BIEN)
        rep["gardien"] = {"alertes": [{"champ": "accroche", "type": "danger", "gravite": "bloquante", "detail": "cohabitation risquée",
                                       "citation": "avec des cichlidés"}]}
        r, _ = self.lancer({"nomScientifique": "X y", "accroche": "Vit bien avec des cichlidés.", "parametresEau": {"temperature": "20-26 °C"}}, rep)
        self.assertTrue(r["bloque"])  # citation retrouvée dans la fiche : bloque
        rep["gardien"] = {"alertes": [{"champ": "accroche", "type": "danger", "gravite": "bloquante", "detail": "inventée",
                                       "citation": "texte absent de la fiche"}]}
        r, _ = self.lancer({"nomScientifique": "X y", "accroche": "Vit bien avec des cichlidés.", "parametresEau": {"temperature": "20-26 °C"}}, rep)
        self.assertFalse(r["bloque"])  # citation introuvable : notée, ne bloque pas
        self.assertTrue(r["sans_preuve"])
        rep = dict(TOUT_VA_BIEN)
        rep["detecteur"] = {"anomalies": [{"champ": "accroche", "type": "ton", "gravite": "mineure", "detail": "un peu enthousiaste"}]}
        r, _ = self.lancer({"nomScientifique": "X y", "accroche": "a", "parametresEau": {"temperature": "20-26 °C"}}, rep)
        self.assertFalse(r["bloque"])  # mineure : notée, pas bloquante

    def test_contre_expertise(self):
        conteste = {"verdicts": [{"champ": "parametresEau.temperature", "verdict": "démentie", "raison": "plage réunie à tort"}]}
        rep = dict(TOUT_VA_BIEN, verificateur=[conteste, TOUT_VA_BIEN["verificateur"]])
        r, dem = self.lancer({"nomScientifique": "X y", "accroche": "a", "parametresEau": {"temperature": "20-26 °C"}}, rep)
        self.assertFalse(r["bloque"], r["raisons"])  # le second avis (autre famille) confirme : pas de refus
        second = [f for role, f in dem.appels if role == "verificateur"][1]
        self.assertIn("google", second)  # la famille du premier vérificateur est exclue
        rep = dict(TOUT_VA_BIEN, verificateur=[conteste, conteste])
        r, _ = self.lancer({"nomScientifique": "X y", "accroche": "a", "parametresEau": {"temperature": "20-26 °C"}}, rep)
        self.assertTrue(r["bloque"])  # les deux avis concordent : refus

    def test_tag_conteste_reparable(self):
        """Badis badis (essai n°10) : « Solitaire » contesté par LYNCÉE avec citation = refus réparable « filtres:Solitaire »."""
        rep = dict(TOUT_VA_BIEN)
        rep["detecteur"] = {"anomalies": [{"champ": "filtres", "type": "contradiction", "gravite": "bloquante",
                                           "detail": "Le tag 'Solitaire' contredit le texte (un mâle avec plusieurs femelles).",
                                           "citation": "Solitaire"}]}
        fiche = {"nomScientifique": "X y", "accroche": "a", "parametresEau": {"temperature": "20-26 °C"},
                 "filtres": ["Solitaire", "Territorial", "Fond"]}
        r, _ = self.lancer(fiche, rep)
        self.assertTrue(r["bloque"])
        self.assertEqual(r["refus"], ["filtres:Solitaire"])
        self.assertEqual(len(r["refus"]), len(r["raisons"]))  # seule raison, donc réparable
        self.assertEqual(c.tags_contestes(["Fond", "Pleine eau"], "« pleine eau » non justifié"), ["Pleine eau"])
        self.assertEqual(c.tags_contestes(["Fond"], "Le fondateur"), [])  # mot entier seulement

    def test_alerte_prouvee_localisee(self):
        """Essai n°22 : l'alerte de LYNCÉE désigne un champ réparable ; sans champ trouvé, la fiche reste bloquée."""
        fiche = {"nomScientifique": "X y", "accroche": "a", "parametresEau": {"temperature": "20-26 °C"}}
        rep = dict(TOUT_VA_BIEN)
        alerte = {"champ": "parametresEau", "type": "contradiction", "gravite": "bloquante", "detail": "incohérent", "citation": "20-26 °C"}
        rep["detecteur"] = {"anomalies": [alerte]}
        r, _ = self.lancer(fiche, rep)
        self.assertEqual((r["refus"], len(r["raisons"])), (["parametresEau.temperature"], 1))
        rep["detecteur"] = {"anomalies": [{**alerte, "champ": "nomScientifique", "citation": "X y\""}, {**alerte, "champ": "famille", "citation": "nomScientifique"}]}
        r, _ = self.lancer(fiche, rep)
        self.assertTrue(r["bloque"])
        self.assertEqual(r["refus"], [])

    def test_localiser(self):
        f = {"nom": "N", "legalite": {"capture": "texte légal"}, "amenagement": "sable fin", "comportement": {"sociabilite": "sable fin et calme"}}
        self.assertEqual(c.localiser(f, "Amenagement"), "amenagement")
        self.assertIsNone(c.localiser(f, "fiche", "sable fin"))        # deux champs possibles : ambigu
        self.assertEqual(c.localiser(f, "comportement", "sable fin"), "comportement.sociabilite")
        self.assertIsNone(c.localiser(f, "legalite.capture", "texte légal"))  # posé par script : jamais retiré

    def test_verifier_champ_seul(self):
        """Accroche réécrite par ÉCHO après réparation : revérifiée seule par ALÉTHEIA (2026-12-14)."""
        fiche = {"accroche": "Un poisson qui aime une eau de 20 à 26 °C."}
        ap = [{"champ": "accroche", "faits": ["F1"]}]
        ok = {"verificateur": {"verdicts": [{"champ": "accroche", "verdict": "confirmée", "raison": "conforme"}]}}
        self.assertEqual(c.verifier_champ(fiche, "accroche", FAITS, ap, "openai", demander=faux_demander(ok), racine=self.d.name)[0], True)
        non = {"verificateur": {"verdicts": [{"champ": "accroche", "verdict": "démentie", "raison": "inventé"}]}}
        self.assertEqual(c.verifier_champ(fiche, "accroche", FAITS, ap, "openai", demander=faux_demander(non), racine=self.d.name)[0], False)
        muet = {"verificateur": {"verdicts": []}}
        self.assertIsNone(c.verifier_champ(fiche, "accroche", FAITS, ap, "openai", demander=faux_demander(muet), racine=self.d.name)[0])

    def test_champ_oublie_par_le_verificateur(self):
        rep = dict(TOUT_VA_BIEN)
        rep["verificateur"] = {"verdicts": []}
        r, _ = self.lancer({"nomScientifique": "X y", "accroche": "a", "parametresEau": {"temperature": "20-26 °C"}}, rep)
        self.assertTrue(any("non vérifié" in x for x in r["raisons"]))


class TestPaquetsControleurs(unittest.TestCase):
    """2026-12-14 (essai n°9) : contrôleurs en paquets décidés par l'Aiguilleur ; un paquet sans réponse bloque ses champs."""
    def test_paquet_sans_reponse(self):
        champs = [{"champ": f"c{i}", "valeur": "x" * 200, "faits": [{"valeur": "v", "extrait": "y" * 300}] * 3} for i in range(12)]
        def demander(messages, **k):
            if '"c0"' in messages[-1]["content"]:
                raise c.ErreurAgent("panne")
            noms = [x["champ"] for x in json.loads(messages[-1]["content"].split("\n", 1)[1].rsplit("\n", 1)[0])["champs"]]
            return {"texte": json.dumps({"verdicts": [{"champ": n, "verdict": "confirmée", "raison": "conforme"} for n in noms]}),
                    "moteur": "faux", "famille": "openai", "jetons": 1}
        with tempfile.TemporaryDirectory() as d:
            r = c.VERIFICATEUR.lancer({"champs": champs}, exclure_familles=["google"], demander=demander, racine=d,
                                      budget=3400, partiel=True)
        self.assertGreater(len(r["lots"]), 1)
        raisons = c._indisponible("ALÉTHEIA", r, lambda els: ", ".join(x["champ"] for x in els))
        self.assertEqual(len(raisons), 1)
        self.assertIn("indisponible pour c0", raisons[0])
        self.assertEqual(len(r["sortie"]["verdicts"]) + len(r["lots"][0]["elements"]), 12)


if __name__ == "__main__":
    unittest.main()
