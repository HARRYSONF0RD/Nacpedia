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


class TestEtatGouvernement(unittest.TestCase):
    """Ligne d'état en haut de « Le travail des IA » (2026-12-29)."""
    def nuit(self, jour, etat="terminée", **taches):
        noms = {"chaine": "Chaîne d'une fiche", "iris": "Publication en bêta (IRIS)"}
        return {"date": f"2026-12-{jour}T08:00:00+00:00", "etat": etat, "taches": [{"tache": noms[k], "resultat": v} for k, v in taches.items()]}

    def etat(self, nuits, especes=()):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "config").mkdir()
            (Path(d) / "config" / "session.json").write_text(json.dumps({"fiches_a_ecrire": [{"nom": n, "fichier": "poisson"} for n in especes]}), encoding="utf-8")
            return j.etat_gouvernement(nuits, Path(d))

    def test_reussite(self):
        e = self.etat([self.nuit(27, chaine="Badis badis : brouillon (fin)", iris="Badis badis : publié"),
                       self.nuit(28, chaine="rien à faire : aucune espèce", iris="aucun brouillon prêt à publier")], ["Dario dario"])
        self.assertEqual(e, {"derniere_nuit_reussie": "2026-12-28T08:00:00+00:00", "blocages": [],
                             "derniere_fiche": {"nom": "Badis badis", "date": "2026-12-27T08:00:00+00:00"}})

    def test_blocages(self):
        e = self.etat([self.nuit(26), self.nuit(27, chaine="erreur : TypeError"), self.nuit(28, etat="annulée : STOP actif")])
        self.assertEqual(e["derniere_nuit_reussie"], "2026-12-26T08:00:00+00:00")
        self.assertIsNone(e["derniere_fiche"])
        self.assertEqual(len(e["blocages"]), 3)
        self.assertIn("STOP actif", e["blocages"][0])


class TestFlux(unittest.TestCase):
    """Bilan de la nuit : séances dans l'ordre, tâches successives d'un agent réunies, issue finale de la fiche, votes."""
    def test_seances(self):
        with tempfile.TemporaryDirectory() as d:
            r = Path(d)
            (r / "etat").mkdir()
            (r / "data").mkdir()
            ag = [("2026-12-12T22:00:10+00:00", "ARGOS", "chercheur", True), ("2026-12-12T22:00:20+00:00", "ARIANE", "extracteur", True),
                  ("2026-12-12T22:00:30+00:00", "ARIANE", "extracteur", False), ("2026-12-12T22:00:40+00:00", "CADMOS", "redacteur", True)]
            (r / "etat" / "agents.jsonl").write_text("\n".join(json.dumps(
                {"date": a, "agent": b, "fonction": c, "reussi": e, "moteur": "groq"}) for a, b, c, e in ag), encoding="utf-8")
            gr = [("session", "début de la nuit (jeudi, reel)", "2026-12-12T22:00:00+00:00"),
                  ("chaîne des fiches", "départ : Badis badis", "2026-12-12T22:00:01+00:00"),
                  ("chaîne des fiches", "abandon : Badis badis", "2026-12-12T22:00:50+00:00"),
                  ("session", "fin de la nuit", "2026-12-12T22:01:00+00:00")]
            (r / "etat" / "greffier.jsonl").write_text("\n".join(json.dumps(
                {"acteur": a, "action": b, "date": c, "details": {"etape": "controleurs"} if "abandon" in b else {}}) for a, b, c in gr),
                encoding="utf-8")
            (r / "data" / "sources-candidates.json").write_text(json.dumps({"demandes": [
                {"domaine": "x.org", "statut": "admise", "le": "2026-12-13",
                 "votes": {"HADES": {"oui": True, "le": "2026-12-13"}, "Avocat du diable": {"oui": False, "le": "2026-12-13"}}}]}),
                encoding="utf-8")
            f = j.flux(r)["seances"]
        self.assertEqual([s["titre"] for s in f], ["Session de nuit", "Vote des sources"])
        nuit = f[0]
        self.assertEqual([(e["agent"], e["n"], e["reussies"]) for e in nuit["etapes"]], [("ARGOS", 1, 1), ("ARIANE", 2, 1), ("CADMOS", 1, 1)])
        self.assertEqual(nuit["fiches"], [{"espece": "Badis badis", "issue": "abandon (étape : controleurs)"}])
        self.assertEqual(nuit["etapes"][1]["transmet"], "les faits relevés")
        vote = {e["agent"]: e["fait"] for e in f[1]["etapes"]}
        self.assertIn("1 oui", vote["HADES"])
        self.assertIn("1 non", vote["MOMOS"])


if __name__ == "__main__":
    unittest.main()
