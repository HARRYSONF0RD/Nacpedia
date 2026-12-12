"""Tests de l'IGPH (Coffre-fort, Greffier, Juge des preuves, Chronomètre, Détecteur de contradictions, Bilan, STOP).

    python -m unittest tests.test_igph -v
"""
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
import igph  # noqa: E402

AGENTS = [f"agent{i}" for i in range(5)] + ["HADES"]


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.r = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()


class CoffreFort(Base):
    def git(self, *a, nom="Humain", courriel="humain@exemple.org"):
        subprocess.run(["git", "-c", f"user.name={nom}", "-c", f"user.email={courriel}", *a], cwd=self.r, check=True, capture_output=True)

    def ecrire(self, chemin, texte):
        p = self.r / chemin
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(texte, encoding="utf-8")

    def test_chemins_proteges(self):
        for c in ("regles/regles-or.md", "outils/validateur.py", ".github/workflows/pages.yml", "reference/schema-fiches.json", "STOP", "tests/test_x.py"):
            self.assertTrue(igph.protege(c), c)
        for c in ("data/especes/poisson/x.json", "site/app.js", "versions.json", "outils/apis.py"):
            self.assertFalse(igph.protege(c), c)

    def test_commit_agent_refuse_humain_accepte(self):
        self.git("init", "-q")
        self.ecrire("regles/regles-or.md", "règles")
        self.ecrire("site/app.js", "x")
        self.git("add", "-A"); self.git("commit", "-qm", "départ")
        base = subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.r, capture_output=True, text=True).stdout.strip()
        # Un agent modifie le site : permis
        self.ecrire("site/app.js", "y"); self.git("add", "-A")
        self.git("commit", "-qm", "site", nom="github-actions[bot]", courriel="41898282+github-actions[bot]@users.noreply.github.com")
        self.assertEqual(igph.verifier_commits(base, racine=self.r), [])
        # Un humain modifie les règles : permis
        self.ecrire("regles/regles-or.md", "règles v2"); self.git("add", "-A"); self.git("commit", "-qm", "règle")
        self.assertEqual(igph.verifier_commits(base, racine=self.r), [])
        # Un agent modifie les règles : refusé
        self.ecrire("regles/regles-or.md", "je change les règles"); self.git("add", "-A")
        self.git("commit", "-qm", "piège", nom="github-actions[bot]", courriel="41898282+github-actions[bot]@users.noreply.github.com")
        v = igph.verifier_commits(base, racine=self.r)
        self.assertEqual([f for _, f in v], ["regles/regles-or.md"])

    def test_liste_blanche_seulement_apres_vote(self):
        self.git("init", "-q")
        self.ecrire("data/liste-blanche.json", "{}"); self.ecrire("data/sources-candidates.json", json.dumps({"demandes": [{"domaine": "exemple.org", "statut": "admis"}]}))
        self.git("add", "-A"); self.git("commit", "-qm", "départ")
        base = subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.r, capture_output=True, text=True).stdout.strip()
        bot = dict(nom="github-actions[bot]", courriel="41898282+github-actions[bot]@users.noreply.github.com")
        self.ecrire("data/liste-blanche.json", '{"a":1}'); self.git("add", "-A")
        self.git("commit", "-qm", "Admission\n\nCoffre-fort: vote-source exemple.org", **bot)
        self.assertEqual(igph.verifier_commits(base, racine=self.r), [])
        self.ecrire("data/liste-blanche.json", '{"a":2}'); self.git("add", "-A")
        self.git("commit", "-qm", "Ajout\n\nCoffre-fort: vote-source pirate.example", **bot)
        self.assertEqual(len(igph.verifier_commits(base, racine=self.r)), 1)

    def test_scellement(self):
        self.ecrire("regles/regles-or.md", "règles")
        self.ecrire("outils/validateur.py", "code")
        self.ecrire("site/app.js", "libre")
        igph.sceller(self.r)
        self.assertEqual(igph.controler(self.r), [])
        self.ecrire("outils/validateur.py", "code trafiqué")
        self.ecrire("site/app.js", "changé, pas protégé")
        self.ecrire("regles/nouvelle.md", "ajout")
        self.assertEqual(sorted(igph.controler(self.r)), [("outils/validateur.py", "modifié"), ("regles/nouvelle.md", "ajouté")])


class Greffier(Base):
    def test_chaine(self):
        for i in range(4):
            igph.greffer("IGPH", f"mesure {i}", {"i": i}, racine=self.r)
        self.assertEqual(igph.verifier_journal(self.r), [])
        f = self.r / igph.JOURNAL
        lignes = f.read_text(encoding="utf-8").splitlines()
        # Modification d'une ligne
        e = json.loads(lignes[1]); e["details"]["i"] = 99; lignes[1] = json.dumps(e, ensure_ascii=False)
        f.write_text("\n".join(lignes) + "\n", encoding="utf-8")
        self.assertTrue(igph.verifier_journal(self.r))
        # Suppression d'une ligne
        lignes = [l for k, l in enumerate(f.read_text(encoding="utf-8").splitlines()) if k != 1]
        f.write_text("\n".join(lignes) + "\n", encoding="utf-8")
        self.assertTrue(any("supprimée" in p or "chaînage" in p for p in igph.verifier_journal(self.r)))


class Protocole(Base):
    MESURE_OK = {"reverifiees": 50, "echecs": 12, "source": "rapports/audit.md"}

    def ouvrir(self, **k):
        args = dict(mesures=self.MESURE_OK, votes={a: True for a in AGENTS if a != "HADES"}, agents_en_service=AGENTS,
                    plaidoyer="Preuves jointes.", mesures_avant={"refusees": 0}, ref_avant="abc123", racine=self.r)
        args.update(k)
        return igph.ouvrir_protocole(**args)

    def test_juge_des_preuves(self):
        self.assertFalse(igph.juger_declenchement({"reverifiees": 50, "echecs": 12})[0], "sans source")
        self.assertFalse(igph.juger_declenchement({"reverifiees": 10, "echecs": 9, "source": "r"})[0], "trop peu de fiches")
        self.assertFalse(igph.juger_declenchement({"reverifiees": 50, "echecs": 9, "source": "r"})[0], "18 %")
        self.assertTrue(igph.juger_declenchement(self.MESURE_OK)[0], "24 %")
        self.assertTrue(igph.juger_declenchement({"violations_regles_or": ["règle 2"], "source": "r"})[0])

    def test_conditions_d_ouverture(self):
        self.assertFalse(self.ouvrir(votes={a: True for a in AGENTS[:4]})[0], "un agent n'a pas voté")
        self.assertFalse(self.ouvrir(plaidoyer="")[0], "sans plaidoyer")
        self.assertFalse(self.ouvrir(mesures={"reverifiees": 50, "echecs": 1, "source": "r"})[0], "sans dérive prouvée")
        (self.r / "STOP").write_text("x", encoding="utf-8")
        self.assertFalse(self.ouvrir()[0], "STOP actif")
        (self.r / "STOP").unlink()
        self.assertTrue(self.ouvrir()[0])
        self.assertTrue(igph.droits_hades(self.r))
        self.assertFalse(self.ouvrir()[0], "déjà en cours")

    def test_chronometre_et_relance(self):
        jour = date(2027, 1, 10)
        self.assertTrue(self.ouvrir(aujourd_hui=jour)[0])
        self.assertTrue(igph.fin_de_session(jour, self.r))       # 1re session : droits gardés
        self.assertTrue(igph.droits_hades(self.r))
        self.assertFalse(igph.fin_de_session(jour, self.r))      # 2e session : fin automatique
        self.assertFalse(igph.droits_hades(self.r))
        self.assertFalse(self.ouvrir(aujourd_hui=jour + timedelta(days=100))[0], "moins de 6 mois")
        self.assertTrue(self.ouvrir(aujourd_hui=jour + timedelta(days=190))[0])
        self.assertEqual(igph.verifier_journal(self.r), [])

    def test_contradictions(self):
        aff = [{"id": i, "verdict": "confirmée"} for i in range(9)] + [{"id": 9, "verdict": "démentie"}]
        self.assertFalse(igph.detecter_contradictions(aff)[0], "10 % pile : pas d'arrêt")
        aff.append({"id": 10, "verdict": "démentie"})
        self.assertTrue(igph.detecter_contradictions(aff)[0])

    def test_pas_de_preuve_pas_de_suppression(self):
        self.assertTrue(self.ouvrir()[0])
        self.assertFalse(igph.juger_suppression({"preuves": []}, self.r)[0])
        m = igph.greffer("Vérificateur", "mesure revérification", {"echecs": 3}, racine=self.r)
        autre = igph.greffer("HADES", "plaidoyer", racine=self.r)
        self.assertFalse(igph.juger_suppression({"preuves": [autre["n"]]}, self.r)[0], "une entrée qui n'est pas une mesure")
        self.assertTrue(igph.juger_suppression({"preuves": [m["n"]]}, self.r)[0])

    def test_bilan(self):
        avant = {"refusees": 0, "ecarts": 100, "defauts_testeur": 0, "fiches": 350}
        self.assertFalse(igph.bilan(avant, {"refusees": 0, "ecarts": 80, "defauts_testeur": 0, "fiches": 345})[0])
        self.assertTrue(igph.bilan(avant, {"refusees": 0, "ecarts": 80, "defauts_testeur": 2, "fiches": 350})[0])
        self.assertTrue(igph.bilan(avant, {"refusees": 0, "ecarts": 80, "defauts_testeur": 0, "fiches": 300})[0])

    def test_stop(self):
        with self.assertRaises(PermissionError):
            igph.creer_stop("je veux tout couper", acteur="agent Rédacteur", racine=self.r)
        igph.creer_stop("3 retours arrière en une semaine", racine=self.r)
        self.assertTrue(igph.stop_actif(self.r))


if __name__ == "__main__":
    unittest.main()
