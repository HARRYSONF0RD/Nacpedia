"""Tests du Collecteur de stats (outils/stats.py), sans réseau."""
import json
import sys
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
import stats  # noqa: E402


class TestStats(unittest.TestCase):
    def test_contenu(self):
        with tempfile.TemporaryDirectory() as d:
            dossier = Path(d) / "data" / "especes" / "poisson"
            dossier.mkdir(parents=True)
            (dossier / "_ordre.json").write_text("[]", encoding="utf-8")
            (dossier / "a.json").write_text(json.dumps({"acces": "beta", "miseAJour": "2026-01-01"}), encoding="utf-8")
            (dossier / "b.json").write_text(json.dumps({"redigePar": "conseil-ia", "miseAJour": "2026-12-01"}), encoding="utf-8")
            c = stats.contenu(d, date(2026, 12, 12))
            self.assertEqual((c["total"], c["beta"], c["ecrites_par_le_conseil"], c["plus_de_6_mois"]), (2, 1, 1, 1))
            self.assertEqual(c["a_mettre_a_jour"][0]["fiche"], "data/especes/poisson/a.json")

    def test_issues(self):
        depuis = datetime(2026, 12, 5, tzinfo=timezone.utc)
        issues = [
            {"state": "open", "created_at": "2026-12-10T10:00:00Z", "labels": [{"name": "signalement"}]},
            {"state": "closed", "created_at": "2026-12-11T10:00:00Z", "labels": [{"name": "rejeté"}]},
            {"state": "open", "created_at": "2026-11-01T10:00:00Z", "labels": []},
            {"state": "open", "created_at": "2026-12-10T10:00:00Z", "labels": [], "pull_request": {}},
        ]
        r = stats.resumer_issues(issues, depuis)
        self.assertEqual(r["ouvertes"], 2)
        self.assertEqual(r["ouvertes_par_etiquette"], {"signalement": 1, "sans étiquette": 1})
        self.assertEqual(r["recues_cette_semaine"], {"signalement": 1, "rejeté": 1})


if __name__ == "__main__":
    unittest.main()
