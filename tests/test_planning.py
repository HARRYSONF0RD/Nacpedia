"""Tests de CHRONOS (outils/planning.py)."""
import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
import planning as p  # noqa: E402


def semaine(debut, *etapes):
    return {"debut": debut, "etapes": [dict(e) for e in etapes]}


F = lambda i: {"id": f"fiche{i}", "type": "fiche", "minutes": 60}


class TestPlanning(unittest.TestCase):
    def test_capacite(self):
        self.assertEqual(p.capacite([], rodage=True), p.RODAGE)
        self.assertEqual(p.capacite([{"fiches": 10, "chantiers": 1}] * 4), {"fiches": 7, "chantiers": 1})

    def test_bon_planning(self):
        plan = {"semaines": [semaine("2027-01-04", F(1), F(2), {"id": "s1", "type": "section", "chantier": "quiz", "minutes": 80}),
                             semaine("2027-01-11", F(3), {"id": "s2", "type": "code", "chantier": "quiz", "minutes": 60, "apres": ["s1"]})]}
        self.assertEqual(p.verifier(plan, {"fiches": 3, "chantiers": 1}), [])

    def test_refus(self):
        cap = {"fiches": 2, "chantiers": 1}
        trop = {"semaines": [semaine("2027-01-04", F(1), F(2), F(3))]}
        self.assertTrue(any("capacité" in r for r in p.verifier(trop, cap)))
        vide = {"semaines": [semaine("2027-01-04", {"id": "c", "type": "code", "chantier": "x", "minutes": 30})]}
        self.assertTrue(any("aucun contenu" in r for r in p.verifier(vide, cap)))
        deux = {"semaines": [semaine("2027-01-04", F(1), {"id": "a", "type": "code", "chantier": "x", "minutes": 30},
                                     {"id": "b", "type": "code", "chantier": "y", "minutes": 30})]}
        self.assertTrue(any("plusieurs chantiers" in r for r in p.verifier(deux, {"fiches": 2, "chantiers": 2})))
        long = {"semaines": [semaine("2027-01-04", {"id": "f", "type": "fiche", "minutes": 200})]}
        self.assertTrue(any("plus d'une nuit" in r for r in p.verifier(long, cap)))
        ordre = {"semaines": [semaine("2027-01-04", F(1), {"id": "b", "type": "code", "chantier": "x", "minutes": 30, "apres": ["a"]})]}
        self.assertTrue(any("dépend" in r for r in p.verifier(ordre, cap)))
        sections = {"semaines": [semaine("2027-01-04", F(1), {"id": "a", "type": "section", "chantier": "x", "minutes": 30}),
                                 semaine("2027-01-11", F(2), {"id": "b", "type": "section", "chantier": "y", "minutes": 30})]}
        self.assertTrue(any("plus d'une nouvelle section" in r for r in p.verifier(sections, cap)))
        rodage = {"semaines": [semaine("2027-01-04", F(1), {"id": "a", "type": "code", "chantier": "x", "minutes": 30})]}
        self.assertTrue(any("capacité (0)" in r for r in p.verifier(rodage, p.RODAGE)))

    def test_bloquees(self):
        idees = [{"id": "a", "statut": "retenue", "avance_le": "2026-11-01"}, {"id": "b", "statut": "retenue", "avance_le": "2026-12-10"}]
        self.assertEqual(p.bloquees(idees, date(2026, 12, 12)), ["a"])

    def test_planifier_avec_correction(self):
        mauvais = {"semaines": [semaine("2027-01-04", F(1), F(2), F(3))]}
        bon = {"semaines": [semaine("2027-01-04", F(1), F(2))]}
        reponses = iter([mauvais, bon])
        vus = []

        def dem(messages, **k):
            vus.append(messages[1]["content"])
            return {"texte": json.dumps(next(reponses)), "moteur": "faux", "famille": "meta", "jetons": 1}
        with tempfile.TemporaryDirectory() as d:
            plan, refus = p.planifier({"idees": []}, [], rodage=True, demander=dem, racine=d)
        self.assertEqual((plan, refus), (bon, []))
        self.assertIn("capacité", vus[1])  # les refus du script sont renvoyés à CHRONOS


if __name__ == "__main__":
    unittest.main()
