"""Faits oubliés par CADMOS dans son tri (outils/agents.py, 2026-12-29) : quelques oublis redemandés, jamais ignorés."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
import agents  # noqa: E402
from agent import ErreurAgent  # noqa: E402

FAITS = [{"id": f"F{i}", "champ": "alimentation", "valeur": f"mange des larves n{i}", "extrait": f"it eats larvae n{i} daily", "url": f"https://www.seriouslyfish.com/{i % 3}",
          "rang": "B"} for i in range(1, 21)]


class TestOublis(unittest.TestCase):
    def ia(self, suite):
        def demander(messages, **k):
            self.n += 1
            tri = lambda ids: [{"fait": i, "champ": "alimentation", "avis": "appuie"} for i in ids]
            r = suite if "TRI DE FAITS OUBLIÉS" in messages[0]["content"] else {
                "tri": tri(f"F{i}" for i in range(1, 19)), "fiche": {"nomScientifique": "Dario dario", "alimentation": "Larves.",
                                                    "filtres": [g[0] for g in agents.vocabulaire("Animaux")["filtres_par_groupe"].values()]},
                "appuis": [{"champ": "alimentation", "faits": ["F1"]}]}
            if callable(r):
                r = r(tri)
            return {"texte": json.dumps(r), "moteur": "gemini", "modele": "m", "famille": "google", "jetons": 1}
        self.n = 0
        return demander

    def test_oublis_redemandes(self):
        r = agents.rediger("Dario dario", FAITS, {"regne": "Animaux"}, demander=self.ia(lambda t: {"tri": t(["F19", "F20"])}))
        self.assertEqual({t["fait"] for t in r["sortie"]["tri"]}, {f["id"] for f in FAITS})

    def test_toujours_oublies(self):
        with self.assertRaisesRegex(ErreurAgent, "faits non classés"):
            agents.rediger("Dario dario", FAITS, {"regne": "Animaux"}, demander=self.ia(lambda t: {"tri": t(["F19"])}))

    def test_beaucoup_d_oublis_refuses(self):
        e = {"dossiers": {"alimentation": FAITS}}
        self.assertTrue(agents.verifier_tri({"tri": [{"fait": f"F{i}"} for i in range(1, 11)]}, e))
        self.assertEqual(agents.verifier_tri({"tri": [{"fait": f"F{i}"} for i in range(1, 19)]}, e), [])


if __name__ == "__main__":
    unittest.main()
