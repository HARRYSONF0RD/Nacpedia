"""Remise à zéro des quotas à l'heure de chaque moteur (2026-12-15, page « Rate limits » de Google : minuit Pacifique)
et moteurs permis par agent (CADMOS jamais rédigé par un moteur de secours, essai n°18)."""
import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
import agents  # noqa: E402
import moteur  # noqa: E402

G = {"quota": {"remise": "pacifique"}}


class TestRemise(unittest.TestCase):
    def test_pacifique_hiver_et_ete(self):
        h = lambda *a: datetime(*a, tzinfo=timezone.utc)  # noqa: E731
        self.assertEqual(moteur.jour_du_moteur(G, h(2026, 12, 15, 7, 59)), "2026-12-14")  # 23 h 59 à Los Angeles (UTC-8)
        self.assertEqual(moteur.jour_du_moteur(G, h(2026, 12, 15, 8, 0)), "2026-12-15")   # 9 h à Paris : nouveau jour
        self.assertEqual(moteur.jour_du_moteur(G, h(2026, 7, 1, 6, 59)), "2026-06-30")    # été (UTC-7)
        self.assertEqual(moteur.jour_du_moteur(G, h(2026, 7, 1, 7, 0)), "2026-07-01")
        self.assertEqual(moteur.jour_du_moteur({}, h(2026, 12, 15, 0, 30)), "2026-12-15")  # autres moteurs : 0 h UTC

    def test_compteur_remis_au_jour_du_moteur(self):
        q = {"services": {"inconnu": {"jour_compteur": "2000-01-01", "requetes": 450, "jetons": 9}}}
        s = moteur.etat(q, "inconnu")
        self.assertEqual((s["requetes"], s["jetons"]), (0, 0))
        s["requetes"] = 3
        self.assertEqual(moteur.etat(q, "inconnu")["requetes"], 3)  # même jour : gardé


class TestMoteursPermis(unittest.TestCase):
    def test_cadmos_seulement_moteurs_de_redaction(self):
        vus = []

        def dem(messages, **k):
            vus.append(k.get("seulement"))
            return {"texte": json.dumps({"valeur": "Vit seul", "faits": ["F1"]}), "moteur": "gemini", "famille": "google", "jetons": 1}
        # Dossier temporaire du système, jamais dans tests/ (le coffre scelle tests/ : un fichier écrit ici faisait échouer
        # le contrôle du coffre sur GitHub et bloquait la publication, 2026-12-15).
        with tempfile.TemporaryDirectory() as tmp:
            agents.REECRITURE.lancer({"champ": "x", "faits": []}, demander=dem, racine=Path(tmp))
        self.assertEqual(vus, [agents.MOTEURS_REDACTION])
        self.assertNotIn("workers-ai", agents.MOTEURS_REDACTION)
        self.assertEqual(agents.REDACTEUR.moteurs, agents.MOTEURS_REDACTION)


if __name__ == "__main__":
    unittest.main()
