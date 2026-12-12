"""Test d'une séance du conseil avec de faux agents (outils/seance.py)."""
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
import conseil  # noqa: E402
import igph  # noqa: E402
import seance  # noqa: E402

SITES = ["https://a.test", "https://b.test", "https://c.test"]


def idees(prefixe, n=4):
    return {"idees": [{"titre": f"{prefixe} idée {i}", "type": "section" if i == 0 else "fiches", "but": "aider les débutants",
                       "public": "débutants en aquariophilie", "effort": "moyen", "risque": "peu de sources fiables",
                       "inedite": i == 0, "sites_visites": SITES if prefixe != "T" else []} for i in range(n)]}


def faux_demander(appels):
    def demander(messages, **k):
        systeme, donnees = messages[0]["content"], messages[1]["content"]
        fonction = re.search(r"\(([a-z-]+)\)\.", systeme).group(1)
        appels.append(fonction)
        ids = re.findall(r'"id": "([a-z-]+-\d+)"', donnees)
        if fonction.startswith("ideateur") and "Pré-vote" not in systeme:
            r = idees({"ideateur-contenu": "C", "ideateur-formats": "F", "ideateur-tendances": "T"}[fonction])
        elif "Pré-vote" in systeme:
            r = {"notes": [{"idee": i, "note": 8 if i.endswith("-1") else 5} for i in ids]}
        elif "Avocat du diable. Pour chaque" in systeme:
            r = {"objections": [{"idee": i, "objection": "coût en quotas sous-estimé"} for i in ids]}
        elif fonction == "president":
            r = {"compte_rendu": "Le conseil a retenu les idées les mieux notées ; les autres sont gardées pour plus tard. " * 2,
                 "ordre_ex_aequo": []}
        else:
            note = 5 if fonction != "avocat" else 3
            r = {"votes": [{"idee": i, "regles_or": True,
                            "notes": {c: {"note": note if i.endswith("-1") else 2, "raison": "justification du vote"} for c in conseil.POIDS}}
                           for i in ids]}
        return {"texte": json.dumps(r), "moteur": "faux", "famille": "meta", "jetons": 1}
    return demander


class TestSeance(unittest.TestCase):
    def test_seance_complete(self):
        appels = []
        with tempfile.TemporaryDirectory() as d:
            pv = seance.seance({"stats": {}, "pages": []}, k={"demander": faux_demander(appels)}, racine=d)
            self.assertEqual(pv["etat"], "tenue", pv)
            self.assertEqual(len(pv["idees"]), 12)
            # Une idée « inédite » sans 3 sites visités n'est pas crue
            self.assertFalse(next(i for i in pv["idees"] if i["id"] == "ideateur-tendances-1")["inedite"])
            self.assertLessEqual(len(pv["resultats"]), 10)
            retenues = [r["id"] for r in pv["resultats"] if r["retenue"]]
            self.assertTrue(retenues and all(r.endswith("-1") for r in retenues))
            self.assertIn("president", appels)
            donnees = json.loads((Path(d) / conseil.IDEES).read_text(encoding="utf-8"))
            self.assertEqual(len(donnees["idees"]), len(pv["resultats"]))
            self.assertEqual(igph.verifier_journal(d), [])

    def test_stop(self):
        with tempfile.TemporaryDirectory() as d:
            igph.creer_stop("essai", "script de sécurité", d)
            self.assertEqual(seance.seance({}, racine=d)["etat"], "annulée")


if __name__ == "__main__":
    unittest.main()
