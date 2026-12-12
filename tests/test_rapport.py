"""Test du rapport de la semaine (outils/rapport.py), sans réseau."""
import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
import igph  # noqa: E402
import rapport  # noqa: E402


class TestRapport(unittest.TestCase):
    def test_rapport(self):
        now = datetime(2026, 12, 13, 19, 0, tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as d:
            e = Path(d) / "etat"
            (e / "brouillons").mkdir(parents=True)
            (e / "sante.json").write_text(json.dumps({"historique": [{"date": "2026-12-12T10:00:00+00:00", "ok": {"P": False}}],
                                                       "dernier_sain": {"version": "1.0.0", "commit": "abcdef12"}}), encoding="utf-8")
            (e / "agents.jsonl").write_text(json.dumps({"date": "2026-12-12T10:00:00+00:00", "agent": "CADMOS", "moteur": "groq",
                                                        "reussi": False, "jetons": 50}) + "\n", encoding="utf-8")
            (e / "brouillons" / "x.json").write_text(json.dumps({"espece": "X y", "etat": "abandon", "etape": "faits",
                                                                 "raisons": ["2 faits"]}), encoding="utf-8")
            igph.creer_stop("essai", "script de sécurité", d)
            texte = rapport.ecrire(d, maintenant=now)
            for attendu in ("ARRÊT D'URGENCE", "1 en panne", "CADMOS : 0 réponse(s) conforme(s), 1 échec(s)", "X y : abandonnée",
                            "chaîne intacte"):
                self.assertIn(attendu, texte)
            self.assertTrue((e / "rapports" / "2026-S50.md").exists())


if __name__ == "__main__":
    unittest.main()
