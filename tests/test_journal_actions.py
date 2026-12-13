"""« Qui a fait quoi » (outils/journal_nuits.actions_par_agent) : cartes par agent, votes et refus, sans IA."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
import journal_nuits as j  # noqa: E402


class TestActionsParAgent(unittest.TestCase):
    def test_cartes(self):
        with tempfile.TemporaryDirectory() as d:
            r = Path(d)
            (r / "etat" / "brouillons").mkdir(parents=True)
            (r / "data").mkdir()
            (r / "etat" / "agents.jsonl").write_text("\n".join(json.dumps(x) for x in [
                {"date": "2026-12-12T22:00:00+00:00", "agent": "LYNCÉE", "fonction": "detecteur", "moteur": "groq", "reussi": True},
                {"date": "2026-12-12T22:01:00+00:00", "agent": "LYNCÉE", "fonction": "detecteur", "moteur": "gemini", "reussi": False},
            ]), encoding="utf-8")
            (r / "etat" / "greffier.jsonl").write_text(json.dumps(
                {"acteur": "chaîne des fiches", "action": "abandon : Badis badis", "date": "2026-12-12T22:02:00+00:00"}), encoding="utf-8")
            (r / "etat" / "brouillons" / "badis-badis.json").write_text(json.dumps(
                {"espece": "Badis badis", "raisons": ["LYNCÉE (Validateur) : B05 x", "LYNCÉE : y", "ALÉTHEIA : z"]}), encoding="utf-8")
            (r / "data" / "sources-candidates.json").write_text(json.dumps({"demandes": [
                {"domaine": "en.wikipedia.org", "objet": "admission", "statut": "admise",
                 "votes": {"HADES": {"oui": True, "veto": False, "raison": "Encyclopédie sérieuse.", "le": "2026-12-13"}}}]}),
                encoding="utf-8")
            a = {c["nom"]: c for c in j.actions_par_agent(r)["agents"]}
        self.assertEqual((a["LYNCÉE"]["taches"], a["LYNCÉE"]["reussies"], a["LYNCÉE"]["groupe"]), (2, 1, "Contrôler"))
        self.assertIn("Badis badis", a["LYNCÉE"]["actions"][0]["texte"])
        self.assertIn("2 point(s)", a["LYNCÉE"]["actions"][0]["texte"])
        self.assertEqual(a["LYNCÉE"]["actions"][0]["date"], "2026-12-12")
        self.assertIn("Vote OUI", a["HADES"]["actions"][0]["texte"])
        self.assertIn("Encyclopédie sérieuse.", a["HADES"]["actions"][0]["texte"])


if __name__ == "__main__":
    unittest.main()
