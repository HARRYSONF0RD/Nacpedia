"""Tests du calcul des votes du conseil (outils/conseil.py)."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
import conseil as c  # noqa: E402


def vote(votant, n=4, regles=True, raison_non=""):
    return {"votant": votant, "regles_or": regles, "regles_or_raison": raison_non,
            "notes": {k: {"note": n, "raison": "justification assez longue"} for k in c.POIDS}}


class TestConseil(unittest.TestCase):
    def test_score_et_seuil(self):
        self.assertEqual(c.score(vote("Analyste", 5)), 40)
        self.assertTrue(c.resultat([vote(v, 4) for v in c.VOTANTS])["retenue"])     # 32/40
        self.assertFalse(c.resultat([vote(v, 3) for v in c.VOTANTS])["retenue"])    # 24/40 < 25

    def test_regles_or_eliminatoires(self):
        votes = [vote(v, 5) for v in c.VOTANTS[1:]] + [vote(c.VOTANTS[0], 5, False, "contraire à la règle d'or 3 : piège à clics")]
        r = c.resultat(votes)
        self.assertFalse(r["retenue"])
        self.assertEqual(r["elimine_par"], ["Analyste"])
        with self.assertRaises(c.VoteInvalide):
            c.resultat([vote("Analyste", 5, False, "non")])  # « non » sans argument

    def test_justification_obligatoire_et_intrus(self):
        v = vote("Analyste")
        v["notes"]["audience"]["raison"] = ""
        with self.assertRaises(c.VoteInvalide):
            c.resultat([v])
        r = c.resultat([vote(x, 4) for x in c.VOTANTS] + [vote("Développeur", 1)])
        self.assertEqual(r["score"], 32)  # un agent qui n'est pas votant ne compte pas

    def test_departage_par_le_president(self):
        idees = [{"id": "a"}, {"id": "b"}]
        votes = {"a": [vote(x, 4) for x in c.VOTANTS], "b": [vote(x, 4) for x in c.VOTANTS]}
        r = c.classement(idees, votes, departage=lambda ids: ["b", "a"], places=1)
        self.assertEqual([x["id"] for x in r], ["b", "a"])
        self.assertTrue(r[0]["retenue"])
        self.assertTrue(r[1].get("hors_places"))

    def test_preconseil(self):
        idees = [{"id": f"i{n}", "auteur": c.IDEATEURS[n % 3], "type": "fiches"} for n in range(12)]
        idees += [{"id": "s1", "auteur": c.IDEATEURS[0], "type": "section"}, {"id": "s2", "auteur": c.IDEATEURS[1], "type": "fonction"}]
        prevotes = [{"votant": v, "idee": i["id"], "note": 9 if i["type"] == "fiches" else 2} for i in idees for v in c.IDEATEURS]
        prevotes.append({"votant": c.IDEATEURS[0], "idee": "s1", "note": 10})  # sa propre idée : ignorée
        choisies = c.preconseil(idees, prevotes)
        self.assertEqual(len(choisies), 10)
        self.assertIn("s1", choisies)
        self.assertIn("s2", choisies)

    def test_archivage(self):
        with tempfile.TemporaryDirectory() as d:
            for _ in range(3):
                donnees = c.mettre_a_jour_idees([{"id": "x", "titre": "Quiz", "retenue": False, "score": 20}], d)
            self.assertEqual(donnees["idees"][0]["statut"], "archivée")
            self.assertEqual(len(donnees["idees"]), 1)

    def test_passage_public(self):
        bons = {"semaines_sans_signalement": 5, "sensible": False, "erreurs_validateur": 0, "audit_gaia": True}
        oui = [{"votant": v, "oui": True} for v in c.VOTANTS]
        self.assertTrue(c.passage_public(bons, oui)[0])
        self.assertFalse(c.passage_public({**bons, "sensible": True}, oui)[0])     # 8 semaines pour la santé
        veto = oui + [{"votant": "Gardien bien-être", "veto": True, "raison": "dose dangereuse dans la section santé"}]
        self.assertFalse(c.passage_public(bons, veto)[0])
        sans_raison = oui + [{"votant": "Vérificateur", "veto": True, "raison": ""}]
        self.assertTrue(c.passage_public(bons, sans_raison)[0])
        self.assertFalse(c.passage_public(bons, oui[:2])[0])                        # pas de majorité


if __name__ == "__main__":
    unittest.main()
