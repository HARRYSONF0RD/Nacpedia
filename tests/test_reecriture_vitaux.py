"""Champ vital démenti → réécrit par CADMOS puis revérifié par ALÉTHEIA, au lieu d'être vidé (essai n°16, 2026-12-15).
Cas réel : « solitaire » de Badis badis, juste selon FishBase (F14) mais appuyé sur F9, F22, F27 qui ne le disaient pas."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
import chaine_fiche as ch  # noqa: E402
import controleurs  # noqa: E402
from agent import ErreurAgent  # noqa: E402

NP = controleurs.NON_PRECISE
C = "comportement.sociabilite"
FAITS = [
    {"id": "F9", "champ": "comportement", "valeur": "Paisible envers les autres espèces, les mâles se disputent les grottes",
     "extrait": "It is peaceful toward other species but males squabble over caves", "url": "https://www.aquaristatlas.com/oddballs/badis-badis/", "rang": "B"},
    {"id": "F14", "champ": "comportement", "valeur": "Vit de manière solitaire dans son milieu naturel",
     "extrait": "Occurs solitarily in rivers, ponds and ditches.", "url": "https://www.fishbase.se/summary/Badis-badis.html", "rang": "A"},
    {"id": "F27", "champ": "comportement", "valeur": "Vivant en petits groupes, territorial",
     "extrait": "Le Badis est un poisson vivant en petit groupes", "url": "https://www.fishipedia.fr/fr/poissons/badis-badis", "rang": "B"},
    {"id": "F30", "champ": "amenagement", "valeur": "aquarium planté", "extrait": "planted aquarium", "url": "https://www.seriouslyfish.com/species/badis-badis/", "rang": "B"},
]
MOTIF = "ALÉTHEIA : comportement.sociabilite invérifiable — Le terme « solitaire » n'apparaît dans aucun des extraits fournis"
BONNE = {"valeur": "Vit seul dans la nature (FishBase) ; peut vivre en petits groupes", "faits": ["F14", "F27"]}


def fiche_reparee():
    return {"nomScientifique": "Badis badis", "famille": "Badidae", "amenagement": NP,
            "comportement": {"sociabilite": NP, "tailleGroupe": "Un couple ou petit groupe", "cohabitation": "Paisible"},
            "preuves": {}, "sources": {"informations": []}}


class TestReecritureVitaux(unittest.TestCase):
    def lancer(self, reecriture, verdict="confirmée", fiche=None):
        appels = []

        def dem(messages, **k):
            s = messages[0]["content"]
            role = "reecriture" if "(reecriture)" in s else "verificateur" if "(verificateur)" in s else "?"
            appels.append((role, tuple(k.get("exclure_familles", ()))))
            if role == "reecriture":
                if isinstance(reecriture, Exception):
                    raise reecriture
                return {"texte": json.dumps(reecriture), "moteur": "faux-google", "famille": "google", "jetons": 1}
            if isinstance(verdict, Exception):
                raise verdict
            return {"texte": json.dumps({"verdicts": [{"champ": C, "verdict": verdict, "raison": "extraits F14 et F27",
                                                       "citation": "Occurs solitarily"}]}),
                    "moteur": "faux-meta", "famille": "meta", "jetons": 1}
        fiche = fiche or fiche_reparee()
        ctl = {"refus": [C, "amenagement"], "raisons": [MOTIF, "ALÉTHEIA : amenagement invérifiable"]}
        appuis = [{"champ": "comportement.tailleGroupe", "faits": ["F27"]}]
        notes, reecrits, attente = ch.reecrire_vitaux(fiche, "poisson", ctl, {C: "Solitaire", "amenagement": "Grottes"},
                                                      FAITS, appuis, "openai", demander=dem)
        return fiche, appuis, notes, reecrits, attente, appels

    def test_reecrit_et_confirme(self):
        fiche, appuis, notes, reecrits, attente, appels = self.lancer(BONNE)
        self.assertEqual(reecrits, [C])
        self.assertIsNone(attente)
        self.assertEqual(fiche["comportement"]["sociabilite"], BONNE["valeur"])
        self.assertIn({"champ": C, "faits": ["F14", "F27"]}, appuis)
        self.assertEqual(len(fiche["preuves"][C]), 2)  # FishBase (A) + Fishipedia
        self.assertEqual(fiche["amenagement"], NP)  # pas vital : reste vidé
        # ALÉTHEIA n'est ni de la famille du rédacteur (openai) ni de celle du réécrivain (google)
        verif = [x for x in appels if x[0] == "verificateur"]
        self.assertEqual(len(verif), 1)
        self.assertTrue({"openai", "google"} <= set(verif[0][1]))
        self.assertNotIn(C, " ".join(ch.verifier_seuil(fiche, "poisson")))

    def test_dementi_par_aletheia(self):
        fiche, appuis, notes, reecrits, attente, _ = self.lancer(BONNE, verdict="démentie")
        self.assertEqual(reecrits, [])
        self.assertIsNone(attente)
        self.assertEqual(fiche["comportement"]["sociabilite"], NP)
        self.assertNotIn(C, fiche["preuves"])
        self.assertFalse([a for a in appuis if a["champ"] == C])
        self.assertIn("refusée", " ".join(notes))

    def test_nombre_invente(self):
        fiche, _, notes, reecrits, _, appels = self.lancer({"valeur": "Vit seul, groupes de 6", "faits": ["F14"]})
        self.assertEqual(reecrits, [])
        self.assertEqual(fiche["comportement"]["sociabilite"], NP)
        self.assertFalse([x for x in appels if x[0] == "verificateur"])  # refus par script : ALÉTHEIA pas sollicitée

    def test_fait_inconnu_ou_hors_champ(self):
        for faits in (["F14", "F99"], ["F30"]):  # F30 = aménagement, pas un fait de comportement
            fiche, _, _, reecrits, _, _ = self.lancer({"valeur": "Vit seul", "faits": faits})
            self.assertEqual(reecrits, [])
            self.assertEqual(fiche["comportement"]["sociabilite"], NP)

    def test_sans_quota_attente(self):
        fiche, _, _, reecrits, attente, _ = self.lancer(ErreurAgent("aucun moteur"))
        self.assertIn("indisponible", attente)
        self.assertEqual(fiche["comportement"]["sociabilite"], NP)

    def test_aletheia_sans_quota_attente(self):
        fiche, appuis, _, reecrits, attente, _ = self.lancer(BONNE, verdict=ErreurAgent("aucun moteur"))
        self.assertTrue(attente)
        self.assertEqual(reecrits, [])
        self.assertEqual(fiche["comportement"]["sociabilite"], NP)  # rien de non vérifié ne reste dans la fiche

    def test_champ_deja_repris_par_script(self):
        f = fiche_reparee()
        f["comportement"]["sociabilite"] = "déjà rempli"
        _, _, _, reecrits, _, appels = self.lancer(BONNE, fiche=f)
        self.assertEqual((reecrits, appels), ([], []))


if __name__ == "__main__":
    unittest.main()
