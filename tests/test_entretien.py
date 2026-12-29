"""Tests des tâches d'entretien (outils/entretien.py) : ne jamais conclure d'une panne, ne jamais changer le texte d'une fiche."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "outils"))
import entretien as en  # noqa: E402

ANCIENNE = next(p for p in sorted((RACINE / "data/especes/poisson").glob("*.json")) if not p.name.startswith("_")
                and not json.loads(p.read_text(encoding="utf-8")).get("preuves"))


class Entretien(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.r = Path(self._t.name)
        self.f = self.r / "data/especes/poisson" / ANCIENNE.name
        self.f.parent.mkdir(parents=True)
        self.f.write_bytes(ANCIENNE.read_bytes())
        self.ctx = {"racine": self.r, "date": "2027-01-04", "config": {}, "demander": None}

    def tearDown(self):
        self._t.cleanup()

    def test_lien_mort_apres_3_constats(self):
        for i, jour in enumerate(("2027-01-04", "2027-01-05", "2027-01-06")):
            r = en.liens({**self.ctx, "date": jour, "etat_lien": lambda u: "mort"})
            self.assertEqual(bool(r["alertes"]), i == 2, jour)

    def test_site_en_panne_n_est_pas_un_lien_mort(self):
        for jour in ("2027-01-04", "2027-01-05", "2027-01-06", "2027-01-07"):
            r = en.liens({**self.ctx, "date": jour, "etat_lien": lambda u: "muet"})
            self.assertEqual(r["alertes"], [])

    def test_preuves_sans_toucher_au_texte(self):
        p, f = next(iter(en.fiches(self.r)))
        avant = json.loads(self.f.read_text(encoding="utf-8"))
        ids = list(en._identifiants(f).values())
        self.assertTrue(en._poser_preuves(self.ctx, p, f, {"parametresEau.temperature": ids[:1]}))
        apres = json.loads(self.f.read_text(encoding="utf-8"))
        self.assertEqual(apres.pop("preuves"), {"parametresEau.temperature": ids[:1]})
        for s in apres["sources"]["informations"] + avant["sources"]["informations"]:
            s.pop("id", None)
        self.assertEqual(apres, avant)

    def test_fiches_deja_vues_gardees_et_poissons_d_abord(self):
        autre = self.r / "data/especes/oiseaux/aaa.json"
        autre.parent.mkdir(parents=True)
        autre.write_bytes(ANCIENNE.read_bytes())
        self.assertEqual(en._a_prouver(self.ctx, "x", 1)[0][0][0], ANCIENNE.stem)
        en._ecrire(self.ctx, "etat/entretien/x.json", {ANCIENNE.stem: {"vu_le": "2027-01-03"}})
        lot, reg, _ = en._a_prouver(self.ctx, "x", 5)
        self.assertEqual(([s for s, _, _ in lot], list(reg)), (["aaa"], [ANCIENNE.stem]))

    def test_preuves_ia_coupee_puis_reprise(self):
        import taches
        texte = "Temperature: 20 to 24 °C in the aquarium, a peaceful fish living in groups."
        n = []

        def ia(messages, **k):
            n.append(1)
            return {"texte": "illisible", "moteur": "m", "modele": "x", "famille": "f", "jetons": 1}
        c = {**self.ctx, "lire_page": lambda u: {"texte": texte}, "demander": taches.SousBudget(ia, 2)}
        r = en.preuves_ia(c)
        self.assertTrue(r["ok"] and "suite la nuit suivante" in r["resume"], r)
        self.assertEqual(self.f.read_bytes(), ANCIENNE.read_bytes(), "rien n'est écrit sur une lecture incomplète")
        en.preuves_ia({**c, "demander": taches.SousBudget(ia, 1)})
        self.assertEqual(len(n), 3, "les 2 réponses déjà reçues ne sont pas redemandées")

    def test_preuves_refusees_si_le_texte_change(self):
        p, f = next(iter(en.fiches(self.r)))
        f["accroche"] = "Texte réécrit en douce."
        self.assertFalse(en._poser_preuves(self.ctx, p, f, {"origine": ["src-1"]}))
        self.assertEqual(self.f.read_bytes(), ANCIENNE.read_bytes())

    def test_changement_d_annexe_signale(self):
        lire = lambda annexe: lambda n: {"annexe_cites": annexe, "annexe_ue": "B"}
        en.cites({**self.ctx, "speciesplus": lire("II")})
        with mock.patch.object(en, "_tour", side_effect=lambda c, nom, cles, n: (cles, en._lire(c, f"etat/entretien/{nom}.json", {}))):
            r = en.cites({**self.ctx, "speciesplus": lire("I")})
        self.assertTrue(any(a["sujet"] == "annexe CITES ou UE changée" and a["gravite"] == "bloquante" for a in r["alertes"]))

    def test_cle_refusee_sans_jamais_l_ecrire(self):
        with mock.patch.dict("os.environ", {k: "valeur-tres-secrete" for k in en.CLES}):
            r = en.cles({**self.ctx, "lire_cle": lambda n, u: (401, "", "", b"valeur-tres-secrete")})
        self.assertEqual(len(r["alertes"]), len(en.CLES))
        self.assertNotIn("secrete", json.dumps(r, ensure_ascii=False))

    def test_fiche_trop_jeune_ou_sans_preuve_reste_en_beta(self):
        self.assertEqual(en.candidates_public(self.ctx), [])
        f = json.loads(self.f.read_text(encoding="utf-8"))
        f.update(acces="beta", preuves={f"c{i}": ["src-1"] for i in range(9)})
        self.f.write_text(json.dumps(f, ensure_ascii=False), encoding="utf-8")
        self.assertEqual(en.candidates_public(self.ctx), [], "date inconnue ou preuves non relues : pas de passage")

    def test_pas_de_passage_en_public_sans_audit(self):
        with mock.patch.object(en, "candidates_public", return_value=[(self.f, {}, {})]):
            r = en.passages_publics({**self.ctx, "demander": lambda m, **k: self.fail("aucun vote sans audit")})
        self.assertIn("audit de GAIA attendu", r["resume"])


if __name__ == "__main__":
    unittest.main()
