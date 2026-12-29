"""Tests du chef d'orchestre des nuits (outils/session.py), IA simulée."""
import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
import igph  # noqa: E402
import session  # noqa: E402

LUNDI = datetime(2026, 12, 14, 2, 17, tzinfo=timezone.utc)


def preparer(d, **cfg):
    (Path(d) / "config").mkdir(parents=True, exist_ok=True)
    (Path(d) / session.CONFIG).write_text(json.dumps({**session.DEFAUT, **cfg}), encoding="utf-8")


class TestSession(unittest.TestCase):
    def test_budget_bloque_les_requetes(self):
        appels = []
        c = session.Compteur(2, lambda m, **k: appels.append(1) or {"texte": "{}", "jetons": 3})
        c([]), c([])
        with self.assertRaises(session.BudgetEpuise):
            c([])
        self.assertEqual(len(appels), 2)
        self.assertEqual(c.jetons, 6)

    def test_nuit_sans_stats_ne_consomme_rien(self):
        appels = []
        with tempfile.TemporaryDirectory() as d:
            preparer(d)
            r = session.nuit(demander=lambda m, **k: appels.append(1), racine=d, maintenant=LUNDI)
            self.assertEqual(r["jour"], "lundi")
            constat = [t for t in r["taches"] if t["tache"] == "Constat de CLIO"][0]
            self.assertIn("pas encore de statistiques", constat["resultat"])
            self.assertTrue((Path(d) / session.SESSION).exists())
        # Le lundi, seules les idées des agents consomment (au plus pheme.IDEES_PAR_NUIT requêtes) ; le constat, rien.
        self.assertLessEqual(len(appels), __import__("pheme").IDEES_PAR_NUIT)

    def test_stop(self):
        with tempfile.TemporaryDirectory() as d:
            preparer(d)
            igph.creer_stop("essai", racine=d)
            r = session.nuit(demander=lambda m, **k: None, racine=d, maintenant=LUNDI)
            self.assertIn("STOP", r["etat"])

    def test_gaia_et_code_desactives_par_defaut(self):
        with tempfile.TemporaryDirectory() as d:
            preparer(d)
            r = session.nuit(jour="vendredi", demander=lambda m, **k: None, racine=d, maintenant=LUNDI)
            self.assertIn("désactivé", next(t["resultat"] for t in r["taches"] if t["tache"] == "Chaîne du code"))
            mardi = datetime(2026, 12, 1, 2, 17, tzinfo=timezone.utc)  # 1er mardi du mois
            r = session.nuit(demander=lambda m, **k: None, racine=d, maintenant=mardi)
            self.assertEqual(r["taches"][2]["tache"], "Conseil GAIA")
            self.assertIn("désactivé", r["taches"][2]["resultat"])

    def test_budget_epuise_arrete_la_tache_sans_planter(self):
        with tempfile.TemporaryDirectory() as d:
            preparer(d, budget_requetes=0)
            (Path(d) / "etat" / "stats").mkdir(parents=True)
            (Path(d) / "etat" / "stats" / "derniere.json").write_text('{"contenu": {"total": 352}}', encoding="utf-8")
            r = session.nuit(demander=lambda m, **k: self.fail("aucune requête ne doit partir"), racine=d, maintenant=LUNDI)
            self.assertEqual(r["requetes"], 0)
            self.assertTrue(any("budget" in t["resultat"] for t in r["taches"]))

    def test_plafond_de_fiches_par_semaine(self):
        with tempfile.TemporaryDirectory() as d:
            preparer(d, fiches_par_semaine=1, fiches_a_ecrire=[{"nom": "Dario dario", "fichier": "poisson"}])
            semaine = list(LUNDI.date().isocalendar()[:2])
            (Path(d) / session.DOSSIER).mkdir(parents=True)
            (Path(d) / session.DOSSIER / "fiches.json").write_text(json.dumps([{"semaine": semaine, "nom": "x", "etat": "abandon"}]),
                                                                   encoding="utf-8")
            r = session.nuit(jour="mercredi", demander=lambda m, **k: self.fail("plafond"), racine=d, maintenant=LUNDI)
            self.assertIn("plafond de rodage", next(t["resultat"] for t in r["taches"] if t["tache"] == "Chaîne d'une fiche"))

    def test_config_reelle_prudente(self):
        cfg = session.config()
        self.assertIn(cfg["mode"], ("a_blanc", "reel"))
        # 160 au plus : le fondateur, 2026-12-29 (« tant que sa réussi pas tu fixe le quota qui t'arrange ») ; à revoir quand la chaîne réussit.
        # Avant, 80 au plus : accord du fondateur du 2026-12-14 (phase de débogage, découpe en paquets) ; avant : 60.
        self.assertLessEqual(cfg["budget_requetes"], 160)
        self.assertLessEqual(cfg["fiches_par_semaine"], 4)
        for semaine, exc in (cfg.get("exceptions_semaine") or {}).items():  # exception du fondateur : 2 de plus au maximum, avec raison
            # au-delà de 2 : une décision écrite du fondateur par essai supplémentaire, 5 au plus (2026-12-13)
            decisions = [d for d in exc.get("decisions_supplementaires") or [] if str(d).strip()]
            maxi = 2 + len(decisions) if str(exc.get("phase_deboguage") or "").strip() else min(2 + len(decisions), 5)
            self.assertLessEqual(exc["en_plus"], maxi, semaine)
            self.assertTrue(exc.get("raison"), semaine)


if __name__ == "__main__":
    unittest.main()
