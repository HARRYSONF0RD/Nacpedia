"""Aiguilleur amélioré (2026-12-14, essai n°11 : ÉCHO a reçu 3 réponses vides du même moteur).
Réponse vide = moteur suivant ; raté passager = 1 nouvel essai ; santé des moteurs ; raisons des moteurs écartés ;
l'agent change de moteur après une réponse inutilisable. Aucun appel en ligne."""
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
import agent  # noqa: E402
import moteur  # noqa: E402

MARGES = {"par_minute": 0.5, "par_jour": 0.7, "inconnu_max_jour": 300, "inconnu_delai_s": 0,
          "attentes_429_s": [0, 0], "pause_apres_429_h": 24, "baisse_apres_429": 0.7}


def config(*noms):
    return {"marges": MARGES, "moteurs": [{"nom": n, "famille": f"f{i}", "modele": "m", "cle_env": None,
                                            "taille_b": 100, "quota": {"par_minute": 600, "par_jour": 10000}}
                                           for i, n in enumerate(noms)]}


class Base(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.patches = [mock.patch.object(moteur, "QUOTAS", Path(self.d.name) / "quotas.json"),
                        mock.patch.object(moteur, "ATTENTE_PASSAGERE_S", 0)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.d.cleanup()

    def avec(self, cfg, appeler):
        return mock.patch.object(moteur, "charger_config", return_value=cfg), mock.patch.object(moteur, "appeler", side_effect=appeler)


def cloudflare(nom, famille):
    return {"nom": nom, "famille": famille, "modele": "m", "cle_env": None, "taille_b": 100, "secours": True,
            "neurones": [100000, 100000], "quota": {"par_minute": 600, "par_jour": None, "neurones_par_jour": 10000}}


class TestEnveloppe(Base):
    """Nuit 52510437070 (2026-12-29) : la lecture avait vidé l'enveloppe Cloudflare, plus un seul sénateur."""

    def cfg(self):
        c = config("a")
        c["marges"] = {**MARGES, "attentes_429_s": [0, 0], "part_non_critique": 0.4}
        c["moteurs"] += [cloudflare("cf1", "x"), cloudflare("cf2", "y")]
        return c

    def demander(self, cfg, appeler, **k):
        a, b = self.avec(cfg, appeler)
        with a, b:
            return moteur.demander([{"role": "user", "content": "x"}], journal=lambda *_: None, **k)

    def test_enveloppe_vide_un_seul_appel_et_pas_de_plafond(self):
        appels = []

        def appeler(m, *a, **k):
            appels.append(m["nom"])
            raise moteur.ErreurMoteur("HTTP 429 : you have used up your daily free allocation of 10,000 neurons", code=429)
        with self.assertRaises(moteur.AucunMoteur):
            self.demander(self.cfg(), appeler, critique=True, exclure_familles=("f0",))
        self.assertEqual(appels, ["cf1"])
        s = moteur.charger_quotas()["services"]
        for n in ("cf1", "cf2"):
            self.assertLessEqual(s[n]["pause_jusqu_a"], time.time() + 86700)
            self.assertIsNone(s[n].get("plafond_appris"))

    def test_nouveau_jour_leve_la_pause(self):
        q = {"jour": "2000-01-01", "services": {n: {"pause_jusqu_a": time.time() + 9999, "plafond_appris": 3} for n in ("a", "cf1")}}
        with mock.patch.object(moteur, "charger_config", return_value=self.cfg()):
            moteur.sauver_quotas(q)
            s = moteur.charger_quotas()["services"]
        self.assertEqual((s["cf1"]["pause_jusqu_a"], s["cf1"]["plafond_appris"]), (0, None))
        self.assertGreater(s["a"]["pause_jusqu_a"], 0)

    def test_part_gardee_pour_les_controles(self):
        def appeler(m, *a, **k):
            return "ok", 41000, {"jetons-recus": 1000}
        self.assertEqual(self.demander(self.cfg(), appeler, exclure_familles=("f0",))["moteur"], "cf1")  # 4 100 neurones
        with self.assertRaises(moteur.AucunMoteur):
            self.demander(self.cfg(), appeler, exclure_familles=("f0",))
        self.assertEqual(self.demander(self.cfg(), appeler, critique=True, exclure_familles=("f0",))["moteur"], "cf1")

    def test_fautes_de_forme_restent_devant_les_secours(self):
        def appeler(m, *a, **k):
            return "ok", 5, {}
        with mock.patch.object(moteur, "charger_config", return_value=self.cfg()):
            for _ in range(5):
                moteur.signaler_echec("a", "extrait trop court")
        self.assertEqual(self.demander(self.cfg(), appeler)["moteur"], "a")
        q = moteur.charger_quotas()
        q["services"]["a"]["echecs"] = [[time.time(), "HTTP 503"]] * 2
        moteur.sauver_quotas(q)
        self.assertEqual(self.demander(self.cfg(), appeler)["moteur"], "cf1")


class TestAiguilleur(Base):
    def demander(self, cfg, appeler, **k):
        a, b = self.avec(cfg, appeler)
        with a, b:
            return moteur.demander([{"role": "user", "content": "x"}], journal=lambda *_: None, **k)

    def test_reponse_vide_passe_au_suivant(self):
        def appeler(m, *a, **k):
            if m["nom"] == "a":
                raise moteur.ErreurMoteur("réponse vide (fin : length)", code="vide")
            return '{"ok": true}', 5, {}
        r = self.demander(config("a", "b"), appeler)
        self.assertEqual(r["moteur"], "b")
        self.assertIn("vide", r["ecartes"]["a"])

    def test_rate_passager_un_seul_nouvel_essai(self):
        appels = []

        def appeler(m, *a, **k):
            appels.append(m["nom"])
            if m["nom"] == "a" and appels.count("a") == 1:
                raise moteur.ErreurMoteur("HTTP 503", 503)
            return "{}", 1, {}
        r = self.demander(config("a", "b"), appeler)
        self.assertEqual((r["moteur"], appels), ("a", ["a", "a"]))

    def test_panne_persistante_moteur_suivant(self):
        appels = []

        def appeler(m, *a, **k):
            appels.append(m["nom"])
            if m["nom"] == "a":
                raise moteur.ErreurMoteur("HTTP 503", 503)
            return "{}", 1, {}
        r = self.demander(config("a", "b"), appeler)
        self.assertEqual((r["moteur"], appels), ("b", ["a", "a", "b"]))

    def test_moteur_en_mauvaise_sante_passe_apres(self):
        cfg = config("a", "b")
        with mock.patch.object(moteur, "charger_config", return_value=cfg):
            moteur.signaler_echec("a", "JSON illisible")
            moteur.signaler_echec("a", "JSON illisible")
        r = self.demander(cfg, lambda m, *a, **k: ("{}", 1, {}))
        self.assertEqual(r["moteur"], "b")
        # une seule panne : il garde sa place
        q = moteur.charger_quotas()
        q["services"]["a"]["echecs"] = q["services"]["a"]["echecs"][:1]
        moteur.sauver_quotas(q)
        self.assertEqual(self.demander(cfg, lambda m, *a, **k: ("{}", 1, {}))["moteur"], "a")

    def test_pannes_anciennes_oubliees(self):
        s = {"echecs": [[time.time() - 7 * 3600, "x"], [time.time() - 7 * 3600, "y"]]}
        self.assertTrue(moteur.en_forme(s))

    def test_exclure_moteurs(self):
        r = self.demander(config("a", "b"), lambda m, *a, **k: ("{}", 1, {}), exclure_moteurs=("a",))
        self.assertEqual(r["moteur"], "b")
        self.assertIn("écarté par l'agent", r["ecartes"]["a"])

    def test_aucun_moteur_garde_les_raisons(self):
        def appeler(m, *a, **k):
            raise moteur.ErreurMoteur("réponse vide", code="vide")
        a, b = self.avec(config("a", "b"), appeler)
        with a, b, self.assertRaises(moteur.AucunMoteur) as e:
            moteur.demander([{"role": "user", "content": "x"}], journal=lambda *_: None)
        self.assertEqual(set(e.exception.raisons), {"a", "b"})

    def test_appeler_reponse_vide_est_une_panne(self):
        rep = {"choices": [{"message": {"content": ""}, "finish_reason": "length"}],
               "usage": {"total_tokens": 4100, "completion_tokens_details": {"reasoning_tokens": 4096}}}

        class R:
            headers = {}

            def read(self):
                return json.dumps(rep).encode()

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False
        with mock.patch("urllib.request.urlopen", return_value=R()):
            with self.assertRaises(moteur.ErreurMoteur) as e:
                moteur.appeler({"modele": "m", "url": "http://x"}, [], 10, 0)
        self.assertEqual(e.exception.code, "vide")
        self.assertIn("4096", str(e.exception))

    def test_budget_ignore_les_moteurs_malades(self):
        cfg = config("a", "b")
        cfg["moteurs"][0]["quota"]["jetons_par_minute"] = 20000
        cfg["moteurs"][1]["quota"]["jetons_par_minute"] = 8000
        with mock.patch.object(moteur, "charger_config", return_value=cfg):
            self.assertEqual(moteur.budget_jetons(), 10000 - moteur.MARGE_RENVOI)
            moteur.signaler_echec("a", "extrait trop court")  # fautes de forme : il répond, les paquets restent grands
            moteur.signaler_echec("a", "extrait trop court")
            self.assertEqual(moteur.budget_jetons(), 10000 - moteur.MARGE_RENVOI)
            q = moteur.charger_quotas()  # vraies pannes
            for _ in range(2):
                moteur.noter_echec(moteur.etat(q, "a"), "réponse vide")
            moteur.sauver_quotas(q)
            self.assertEqual(moteur.budget_jetons(), 4000 - moteur.MARGE_RENVOI)


SCHEMA = {"type": "object", "required": ["ok"], "properties": {"ok": {"type": "boolean"}}}


class TestAgentChangeDeMoteur(Base):
    def lancer(self, reponses):
        """reponses : {moteur: texte}. Faux Aiguilleur : premier moteur non écarté (ou imposé)."""
        vus = []

        def demander(messages, moteur_impose=None, exclure_moteurs=(), **k):
            for nom in ("a", "b", "c"):
                if (moteur_impose and nom != moteur_impose) or nom in exclure_moteurs:
                    continue
                vus.append(nom)
                return {"texte": reponses[nom], "moteur": nom, "famille": nom, "jetons": 1, "ecartes": {}}
            raise moteur.AucunMoteur("aucun")
        a = agent.Agent("verificateur", "TEST", SCHEMA, consigne="Réponds.")
        return a.lancer({"x": 1}, demander=demander, racine=self.d.name), vus

    def test_sans_json_change_de_moteur(self):
        r, vus = self.lancer({"a": "", "b": '{"ok": true}', "c": "{}"})
        self.assertEqual((r["moteur"], vus), ("b", ["a", "b"]))
        ligne = json.loads((Path(self.d.name) / agent.JOURNAL).read_text(encoding="utf-8").splitlines()[-1])
        self.assertIn("a", ligne["ecartes"])

    def test_hors_schema_une_correction_puis_changement(self):
        r, vus = self.lancer({"a": '{"ok": "oui"}', "b": '{"ok": true}', "c": "{}"})
        self.assertEqual((r["moteur"], vus), ("b", ["a", "a", "b"]))


class TestEssai12(Base):
    def test_compteur_de_session_garde_la_decoupe(self):
        """Le compteur de la session enveloppe le vrai Aiguilleur : l'agent doit quand même découper en paquets."""
        import session
        c = session.Compteur(40)
        self.assertTrue(agent.vrai_moteur(c))
        self.assertFalse(agent.vrai_moteur(session.Compteur(40, demander=lambda m, **k: {})))
        vus = []
        with mock.patch.object(moteur, "budget_jetons", return_value=2500), \
                mock.patch.object(moteur, "demander", side_effect=lambda m, **k: vus.append(1) or {
                    "texte": json.dumps({"verifs": []}), "moteur": "a", "famille": "x", "jetons": 1, "ecartes": {}}):
            c = session.Compteur(40)
            import agents
            faits = [{"id": f"F{i}", "champ": "c", "valeur": "v" * 200, "extrait": "e" * 300} for i in range(30)]
            agents.TRADUCTEUR.lancer({"faits": faits}, demander=c, racine=self.d.name, partiel=True)
        self.assertGreater(len(vus), 1)

    def test_cadmos_peut_citer_les_faits_ajoutes_par_script(self):
        import agents
        sortie = {"fiche": {"nomScientifique": "X y"}, "appuis": [{"champ": "alimentation", "faits": ["F1", "FB2", "FP3", "AA4", "G1"]}],
                  "tri": [{"fait": "FB2", "champ": "alimentation", "avis": "appuie"}]}
        self.assertEqual(agent.verifier_schema(sortie, agents.REDACTEUR.schema), [])
        sortie["appuis"][0]["faits"] = ["X1"]
        self.assertTrue(agent.verifier_schema(sortie, agents.REDACTEUR.schema))


if __name__ == "__main__":
    unittest.main()


class TestTailleInconnue(unittest.TestCase):
    """Essai n°20 (2026-12-16) : gemini-38-flash et 36-flash avaient « taille_b »: null → TypeError dans la chaîne."""
    def test_taille_null_ecartee_sans_plantage(self):
        import moteur as m
        r = m.disponible({"nom": "x", "taille_b": None}, {}, {}, None, True)
        self.assertEqual(r, "modèle trop petit pour un rôle critique")

    def test_tous_les_moteurs_ont_une_taille(self):
        import moteur as m
        cfg = json.loads(m.CONFIG.read_text(encoding="utf-8"))
        self.assertEqual([x["nom"] for x in cfg["moteurs"] if not isinstance(x.get("taille_b"), (int, float))], [])
