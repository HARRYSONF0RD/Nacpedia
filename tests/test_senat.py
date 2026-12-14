"""Tests du Sénat (outils/senat.py) avec un faux Aiguilleur : aucun appel en ligne."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
import moteur  # noqa: E402
import senat  # noqa: E402
import validateur  # noqa: E402

PAGE = ("Badis badis is a micropredator. In the aquarium it often refuses dried foods and should be offered live or "
        "frozen foods such as bloodworm. Males are territorial, especially when spawning.")
FAITS = [{"id": "F1", "url": "https://www.seriouslyfish.com/species/badis-badis/", "rang": "B",
          "valeur": "refuse les aliments secs", "extrait": "it often refuses dried foods"}]
PAGES = [{"url": FAITS[0]["url"], "texte": PAGE}]
ACCROCHE = "Le Badis badis refuse souvent les nourritures sèches."


def faux(votes, plaidoirie_ok=True, panne=None):
    """Répond selon le rôle (repéré dans le message système). votes = liste de (vote, citation) des sénateurs."""
    appels = []

    def demander(messages, **k):
        sys_msg = messages[0]["content"]
        appels.append("senateur" if "(senateur)" in sys_msg else "autre")
        if panne and panne in sys_msg:
            raise moteur.AucunMoteur("aucun moteur disponible : quota")
        if "(senateur)" in sys_msg:
            v, c = votes[appels.count("senateur") - 1]
            rep = {"vote": v, "fiabilite": 2, "raison": "La page de ce site spécialisé dit exactement ce point.", "citation": c}
        else:
            rep = {"arguments": [{"argument": "La page le dit clairement et ce site est spécialisé.",
                                  "citation": "refuses dried foods" if plaidoirie_ok else "texte inventé de toutes pièces"}]}
        return {"texte": json.dumps(rep), "moteur": "faux", "modele": "m", "famille": "meta", "jetons": 1}
    demander.appels = appels
    return demander


class TestSenat(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.d.cleanup()

    def voter(self, dem):
        return senat.voter("accroche", ACCROCHE, FAITS, PAGES, "google", demander=dem, racine=self.d.name)

    def test_majorite_oui(self):
        cit = "often refuses dried foods"
        r = self.voter(faux([("oui", cit), ("non", cit), ("oui", cit)]))
        self.assertEqual((r["issue"], r["oui"], r["valides"]), ("oui", 2, 3))
        self.assertEqual(len(r["pour"]), 1)

    def test_majorite_non(self):
        cit = "Males are territorial"
        self.assertEqual(self.voter(faux([("non", cit), ("non", cit), ("oui", cit)]))["issue"], "non")

    def test_citation_inventee_pas_comptee(self):
        """Un vote dont la citation n'est pas dans la page n'est pas compté : quorum manqué = attente."""
        cit = "often refuses dried foods"
        r = self.voter(faux([("oui", cit), ("oui", "cette phrase n'existe pas dans la page"), ("oui", cit)]))
        self.assertEqual((r["issue"], r["valides"]), ("attente", 2))

    def test_plaidoirie_inventee_ecartee(self):
        cit = "often refuses dried foods"
        r = self.voter(faux([("oui", cit)] * 3, plaidoirie_ok=False))
        self.assertEqual((r["pour"], r["contre"]), ([], []))

    def test_sans_quota_attente(self):
        r = self.voter(faux([], panne="(avocat)"))
        self.assertEqual(r["issue"], "attente")
        self.assertIn("contre", r["raison"])

    def test_passage_autour_de_l_extrait(self):
        p = senat.passages(FAITS, PAGES)[0]["passage"]
        self.assertIn("bloodworm", p)  # le sénateur lit la page autour du fait, pas seulement l'extrait

    def test_validateur_et_marquage(self):
        fiche = {"sources": {"informations": [{"id": "src-1"}, {"id": "src-2"}]}}
        senat.marquer_sources(fiche, "accroche", ["src-1"], {"oui": 2, "valides": 3}, jour="2026-12-14")
        s1, s2 = fiche["sources"]["informations"]
        self.assertTrue(validateur.senat_fiable(s1["senat"], "accroche"))
        self.assertNotIn("senat", s2)
        self.assertFalse(validateur.senat_fiable([{"champ": "accroche", "issue": "fiable", "votes": "1/3", "date": "x"}], "accroche"))
        self.assertFalse(validateur.senat_fiable([{"champ": "accroche", "issue": "fiable", "votes": "2/3"}], "accroche"))
        self.assertFalse(validateur.senat_fiable("n'importe quoi", "accroche"))


if __name__ == "__main__":
    unittest.main()
