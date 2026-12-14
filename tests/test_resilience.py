"""Résilience (décision du fondateur, 2026-12-14) : une famille de moteurs tombée est remplacée par une famille de
secours dans les votes et au Sénat, jamais par une famille déjà assise ; test hebdomadaire des moteurs en alerte.
Faux Aiguilleur : aucun appel en ligne."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
import agent  # noqa: E402
import moteur  # noqa: E402
import senat  # noqa: E402

TOUTES = set(agent.FAMILLES_VOTE) | set(agent.FAMILLES_SECOURS) | {"zhipu"}


def faux(tombees, reponse):
    """Aiguilleur factice : choisit la première famille permise (ordre fixe) qui n'est pas tombée."""
    ordre = ["google", "openai", "meta", "zhipu", "qwen", "mistral"]
    familles = []

    def demander(messages, exclure_familles=(), **k):
        permises = [f for f in ordre if f not in exclure_familles and f not in tombees]
        if not permises:
            raise moteur.AucunMoteur("aucun moteur disponible : famille tombée")
        familles.append(permises[0])
        return {"texte": json.dumps(reponse(messages)), "moteur": "faux", "modele": "m",
                "famille": permises[0], "jetons": 1}
    demander.familles = familles
    return demander


SCHEMA = {"type": "object", "required": ["ok"], "properties": {"ok": {"type": "boolean"}}}


class TestLancerEnFamille(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.p = mock.patch.object(agent, "_toutes_familles", return_value=TOUTES)
        self.p.start()

    def tearDown(self):
        self.p.stop()
        self.d.cleanup()

    def lancer(self, famille, tombees):
        dem = faux(tombees, lambda m: {"ok": True})
        a = agent.Agent("verificateur", "TEST", SCHEMA, consigne="Réponds.")
        return agent.lancer_en_famille(a, {"x": 1}, famille, demander=dem, racine=self.d.name), dem

    def test_famille_disponible(self):
        r, dem = self.lancer("openai", set())
        self.assertEqual((dem.familles[-1], r["repli"], r.get("substitut")), ("openai", False, None))

    def test_famille_tombee_remplacee_par_secours(self):
        r, dem = self.lancer("openai", {"openai"})
        self.assertEqual((dem.familles[-1], r["repli"], r["substitut"]), ("qwen", False, "qwen"))

    def test_secours_tombes_repli_banal(self):
        r, dem = self.lancer("openai", {"openai", "qwen", "mistral"})
        self.assertTrue(r["repli"])


class TestSenatSubstitution(unittest.TestCase):
    PAGE = "Badis badis often refuses dried foods and should be offered live foods."
    FAITS = [{"id": "F1", "url": "https://exemple.org/badis", "rang": "B", "valeur": "refuse les aliments secs",
              "extrait": "often refuses dried foods"}]

    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.p = mock.patch.object(agent, "_toutes_familles", return_value=TOUTES)
        self.p.start()

    def tearDown(self):
        self.p.stop()
        self.d.cleanup()

    @staticmethod
    def reponse(messages):
        if "(senateur)" in messages[0]["content"]:
            return {"votes": [{"champ": "accroche", "vote": "oui", "fiabilite": 2,
                               "raison": "La page de ce site le dit exactement.", "citation": "often refuses dried foods"}]}
        return {"arguments": [{"champ": "accroche", "argument": "La page le dit clairement, site spécialisé.",
                               "citation": "refuses dried foods"}]}

    def voter(self, tombees):
        dem = faux(tombees, self.reponse)
        r = senat.voter("accroche", "Le Badis badis refuse souvent les nourritures sèches.", self.FAITS,
                        [{"url": self.FAITS[0]["url"], "texte": self.PAGE}], "google", demander=dem, racine=self.d.name)
        assis = [v["famille"] for v in r["votes"] if v["valide"]]
        return r, assis

    def test_trois_familles_differentes_sans_panne(self):
        r, assis = self.voter(set())
        self.assertEqual(r["issue"], "oui")
        self.assertEqual(assis, ["openai", "meta", "zhipu"])

    def test_famille_tombee_remplacee_sans_doublon(self):
        r, assis = self.voter({"openai"})
        self.assertEqual(r["issue"], "oui")
        self.assertEqual(assis, ["meta", "zhipu", "qwen"])
        self.assertEqual(len(set(assis)), 3)
        self.assertTrue(any(v["famille"] == "openai" and not v["valide"] for v in r["votes"]))

    def test_trop_de_familles_tombees_attente(self):
        r, assis = self.voter({"openai", "meta", "zhipu", "qwen"})
        self.assertEqual(r["issue"], "attente")
        self.assertEqual(assis, ["mistral"])


class TestAlerteMoteurs(unittest.TestCase):
    def test_alerte_si_un_moteur_tombe(self):
        cfg = {"marges": {}, "moteurs": [
            {"nom": "a", "famille": "google", "modele": "m", "cle_env": None},
            {"nom": "b", "famille": "openai", "modele": "m", "cle_env": None},
            {"nom": "pc", "famille": "qwen", "modele": "m", "cle_env": None, "dernier_recours": True}]}

        def appeler(m, *a, **k):
            if m["nom"] != "a":
                raise moteur.ErreurMoteur("HTTP 401", 401)
            return '{"ok": true}', 1, {}
        with mock.patch.object(moteur, "charger_config", return_value=cfg), \
                mock.patch.object(moteur, "appeler", side_effect=appeler), mock.patch("builtins.print"):
            self.assertEqual(moteur.tester(), 0)
            self.assertEqual(moteur.tester(alerte=True), 1)
            cfg["moteurs"][1]["actif"] = False
            self.assertEqual(moteur.tester(alerte=True), 0)  # seul « pc » (dernier recours) échoue : pas d'alerte

    def test_rate_passager_reessaye(self):
        cfg = {"marges": {}, "moteurs": [{"nom": "a", "famille": "google", "modele": "m", "cle_env": None}]}
        essais = []

        def appeler(m, *a, **k):
            essais.append(1)
            if len(essais) == 1:
                raise moteur.ErreurMoteur("HTTP 503", 503)
            return '{"ok": true}', 1, {}
        with mock.patch.object(moteur, "charger_config", return_value=cfg), mock.patch.object(moteur, "ATTENTE_RETEST_S", 0), \
                mock.patch.object(moteur, "appeler", side_effect=appeler), mock.patch("builtins.print"):
            self.assertEqual(moteur.tester(alerte=True), 0)
        self.assertEqual(len(essais), 2)


if __name__ == "__main__":
    unittest.main()
