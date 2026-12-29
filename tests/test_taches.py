"""Tests du chef d'orchestre (outils/taches.py) : la liste ne peut que s'allonger, une tâche n'est faite qu'avec sa preuve."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "outils"))
import effectif  # noqa: E402
import entretien  # noqa: E402
import moteur  # noqa: E402
import taches  # noqa: E402

BON = lambda c: {"ok": True, "resume": "fait", "preuve": {"n": 1}, "alertes": []}


def ecrire(r, chemin, v):
    f = Path(r) / chemin
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(v, ensure_ascii=False), encoding="utf-8")


class Taches(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.r = Path(self._t.name)
        ecrire(self.r, taches.LISTE, {"obligatoires": [
            {"id": "a", "titre": "A", "frequence": "nuit", "responsable": "X"}, {"id": "b", "titre": "B", "frequence": "mois", "responsable": "X"}],
            "reactions": [{"si": "fiche", "fichiers": ["data/especes/*"], "refaire": ["b"]}]})
        ecrire(self.r, taches.PLANCHER, {"obligatoires": {"a": "nuit", "b": "semaine", "c": "mois"}, "reactions": {"fiche": ["c"]}})

    def tearDown(self):
        self._t.cleanup()

    def nuit(self, jour="2027-01-04", actions=None, demander=None):
        ctx = {"racine": self.r, "date": jour, "demander": demander or (lambda m, **k: self.fail("aucune IA")), "config": {"mode": "reel"}, "envoyer": False}
        return taches.nuit(ctx, actions=actions if actions is not None else {"a": BON, "b": BON, "c": BON})

    def suivi(self):
        return json.loads((self.r / taches.ETAT).read_text(encoding="utf-8"))["suivi"]

    def test_le_plancher_retablit(self):
        t = {x["id"]: x["frequence"] for x in taches.liste(self.r)}
        self.assertEqual(t, {"a": "nuit", "b": "semaine", "c": "mois"}, "tâche effacée rétablie, tâche espacée ramenée au plancher")

    def test_un_ajout_vote_ne_peut_qu_accelerer(self):
        ecrire(self.r, effectif.ETAT, {"taches": [{"id": "e1", "accelere": "c", "frequence": "semaine"}, {"id": "e2", "accelere": "a", "frequence": "mois"}]})
        t = {x["id"]: x["frequence"] for x in taches.liste(self.r)}
        self.assertEqual((t["c"], t["a"]), ("semaine", "nuit"))

    def test_ok_sans_preuve_ne_compte_pas(self):
        self.nuit(actions={"a": lambda c: {"ok": True, "resume": "promis", "preuve": {}, "alertes": []}, "b": BON, "c": BON})
        s = self.suivi()
        self.assertEqual(s["a"]["echecs"], 1)
        self.assertNotIn("fait_le", s["a"])
        self.assertEqual(s["b"]["fait_le"], "2027-01-04")

    def test_une_panne_n_arrete_pas_les_autres_et_passe_en_tete(self):
        def casse(c):
            raise ValueError("x")
        self.nuit(actions={"a": BON, "b": BON, "c": casse})
        ordre = [t["id"] for t in taches.a_faire(taches.liste(self.r), self.suivi(), "2027-01-05", {})]
        self.assertEqual(ordre, ["c", "a"])

    def test_frequence_respectee(self):
        self.nuit()
        self.assertEqual([t["id"] for t in taches.a_faire(taches.liste(self.r), self.suivi(), "2027-01-04", {})], [])
        self.assertEqual([t["id"] for t in taches.a_faire(taches.liste(self.r), self.suivi(), "2027-01-11", {})], ["a", "b"])

    def test_reaction_a_un_fichier_change(self):
        r = taches.reactions(self.r, ["data/especes/poisson/x.json"])
        self.assertEqual(set(r), {"b", "c"}, "le plancher garde aussi les réactions")
        self.assertEqual(taches.reactions(self.r, ["README.md"]), {})

    def test_plafond_de_requetes(self):
        b = taches.SousBudget(lambda m, **k: 1, 2)
        b([]), b([])
        with self.assertRaises(moteur.AucunMoteur):
            b([])

    def test_vraie_liste(self):
        """La liste du dépôt respecte son plancher, et chaque tâche a une vraie action."""
        self.assertEqual(taches.ecarts_au_plancher(*(json.loads((RACINE / f).read_text(encoding="utf-8")) for f in (taches.LISTE, taches.PLANCHER))), [])
        ids = [t["id"] for t in json.loads((RACINE / taches.LISTE).read_text(encoding="utf-8"))["obligatoires"]]
        self.assertEqual([i for i in ids if i not in entretien.ACTIONS], [])


if __name__ == "__main__":
    unittest.main()
