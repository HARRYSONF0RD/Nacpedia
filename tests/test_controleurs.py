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

    def test_champ_oublie_par_le_verificateur(self):
        rep = dict(TOUT_VA_BIEN)
        rep["verificateur"] = {"verdicts": []}
        r, _ = self.lancer({"nomScientifique": "X y", "accroche": "a", "parametresEau": {"temperature": "20-26 °C"}}, rep)
        self.assertTrue(any("non vérifié" in x for x in r["raisons"]))


if __name__ == "__main__":
    unittest.main()
