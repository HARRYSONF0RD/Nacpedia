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
            rep = {"votes": [{"champ": "accroche", "vote": v, "fiabilite": 2,
                              "raison": "La page de ce site spécialisé dit exactement ce point.", "citation": c}]}
        else:
            rep = {"arguments": [{"champ": "accroche", "argument": "La page le dit clairement et ce site est spécialisé.",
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

    def test_citation_inventee_pas_comptee_remplacee(self):
        """Un vote dont la citation n'est pas dans la page n'est pas compté ; il est redemandé à un sénateur d'une
        autre famille (essai n°13, 2026-12-14) : quorum atteint."""
        cit = "often refuses dried foods"
        dem = faux([("oui", cit), ("oui", "cette phrase n'existe pas dans la page"), ("oui", cit), ("non", cit)])
        r = self.voter(dem)
        self.assertEqual((r["issue"], r["valides"], r["oui"]), ("oui", 3, 2))
        self.assertEqual(dem.appels.count("senateur"), 4)

    def test_citations_inventees_sans_remplacant_attente(self):
        """Plus aucune famille pour remplacer les votes invalides : quorum manqué = attente (jamais de repli silencieux)."""
        faux_vote = ("oui", "cette phrase n'existe pas dans la page")
        r = self.voter(faux([("oui", "often refuses dried foods")] + [faux_vote] * 10))
        self.assertEqual((r["issue"], r["valides"]), ("attente", 1))

    def test_plaidoirie_inventee_ecartee(self):
        cit = "often refuses dried foods"
        r = self.voter(faux([("oui", cit)] * 3, plaidoirie_ok=False))
        self.assertEqual((r["pour"], r["contre"]), ([], []))

    def test_sans_quota_attente(self):
        r = self.voter(faux([], panne="(avocat)"))
        self.assertEqual(r["issue"], "attente")
        self.assertIn("contre", r["raison"])

    def test_lot_de_champs(self):
        """Plusieurs champs en doute votés dans la même séance (5 requêtes), issue champ par champ."""
        appels = []
        cit = "often refuses dried foods"

        def dem(messages, **k):
            s = messages[0]["content"]
            appels.append(s)
            if "(senateur)" in s:
                rep = {"votes": [{"champ": "alimentation", "vote": "oui", "fiabilite": 2, "raison": "La page le dit en toutes lettres ici.", "citation": cit},
                                 {"champ": "comportement", "vote": "non", "fiabilite": 1, "raison": "Rien dans la page ne parle de ce point.", "citation": "Males are territorial"}]}
            else:
                rep = {"arguments": [{"champ": "alimentation", "argument": "La page le dit clairement ici.", "citation": cit}]}
            return {"texte": json.dumps(rep), "moteur": "faux", "modele": "m", "famille": "meta", "jetons": 1}
        items = [{"champ": "alimentation", "valeur": "refuse le sec", "faits": FAITS},
                 {"champ": "comportement", "valeur": "territorial", "faits": FAITS}]
        r = senat.voter_lot(items, PAGES, "google", demander=dem, racine=self.d.name)
        self.assertEqual((r["alimentation"]["issue"], r["comportement"]["issue"]), ("oui", "non"))
        self.assertEqual(len(appels), 5)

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


class TestSenatRenforce(unittest.TestCase):
    """Alimentation sans source de rang A (validé par le fondateur le 2026-12-14) : 5 familles, 2 experts, unanimité."""
    CIT = "often refuses dried foods"

    def voter(self, votes):
        self.dem = faux(votes)
        with tempfile.TemporaryDirectory() as d:
            return senat.voter_lot([{"champ": "accroche", "valeur": ACCROCHE, "faits": FAITS, "renforce": True}], PAGES, "google",
                                   demander=self.dem, racine=d)["accroche"]

    def test_unanimite(self):
        r = self.voter([("oui", self.CIT)] * 5)
        self.assertEqual((r["issue"], r["oui"], r["valides"], r["renforce"]), ("oui", 5, 5, True))
        self.assertEqual(self.dem.appels.count("senateur"), 5)

    def test_un_seul_non_suffit(self):
        self.assertEqual(self.voter([("oui", self.CIT)] * 4 + [("non", self.CIT)])["issue"], "non")

    def test_vote_invalide_attente(self):
        self.assertEqual(self.voter([("oui", self.CIT)] * 4 + [("oui", "phrase inventée de toutes pièces")] * 4)["issue"], "attente")

    def test_validateur_exige_cinq_sur_cinq_et_jamais_la_legalite(self):
        d = {"champ": "alimentation", "issue": "fiable", "votes": "5/5", "date": "2026-12-29", "renforce": True}
        self.assertTrue(validateur.senat_renforce([d], "alimentation"))
        for faux_ in ({**d, "votes": "4/5"}, {**d, "votes": "3/3"}, {k: v for k, v in d.items() if k != "renforce"}):
            self.assertFalse(validateur.senat_renforce([faux_], "alimentation"))
        self.assertFalse(validateur.senat_renforce([{**d, "champ": "legalite"}], "legalite"))


class TestCitations(unittest.TestCase):
    def test_coupure_et_espaces(self):
        page = "Males are territorial. It often refuses dried foods and needs live food."
        self.assertTrue(senat.cite("It often refuses dried foods … needs live food", [page]))
        self.assertTrue(senat.cite("refuses  dried\nfoods", [page]))
        self.assertFalse(senat.cite("It often refuses dried foods … eats pellets happily", [page]))
        self.assertFalse(senat.cite("court", [page]))


class TestSecondeChance(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.d.cleanup()

    def test_citation_fausse_puis_juste(self):
        """Le sénateur dont la citation est introuvable revote une fois : son vote compte s'il cite juste."""
        cit = "often refuses dried foods"
        dem = faux([("oui", cit), ("oui", "phrase inventée de toutes pièces ici"), ("oui", cit), ("oui", cit)])
        r = senat.voter("accroche", ACCROCHE, FAITS, PAGES, "google", demander=dem, racine=self.d.name)
        self.assertEqual((r["issue"], r["valides"]), ("oui", 3))
        self.assertEqual(dem.appels.count("senateur"), 4)  # 3 sénateurs + 1 seconde chance, pas de 4e famille
        self.assertEqual(sorted(v["senateur"] for v in r["votes"]), [1, 2, 3])


if __name__ == "__main__":
    unittest.main()
