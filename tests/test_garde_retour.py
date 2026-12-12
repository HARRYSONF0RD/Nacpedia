"""Tests de CERBÈRE (outils/garde.py) et MNÉMOSYNE (outils/retour_arriere.py), sans réseau."""
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
import garde  # noqa: E402
import igph  # noqa: E402
import retour_arriere as ra  # noqa: E402

BASE = "https://exemple.test/Nacpedia/"


def faux_site(version="1.2.3", fiches=100, casse=None, sw_version=None):
    pages = {
        BASE: (200, "<html><title>Nacpedia</title></html>"),
        BASE + "wiki-eau-douce.html": (200, "<html></html>"),
        BASE + "donnees/versions.json": (200, json.dumps({"actuelle": version})),
        BASE + "donnees/resume.json": (200, json.dumps({"aquariophilie": {"total": fiches}})),
        BASE + "donnees/poisson.json": (200, "[{}]"),
        BASE + "sw.js": (200, f"const NUM = '{sw_version or version}';"),
    }
    if casse is not None:
        pages[BASE + casse] = (404, "")
    return lambda url, delai=20: pages.get(url, (0, "injoignable"))


class TestGarde(unittest.TestCase):
    def test_site_sain(self):
        r = garde.verifier_copie(BASE, faux_site())
        self.assertTrue(r["ok"], r["erreurs"])
        self.assertEqual((r["version"], r["fiches"]), ("1.2.3", 100))

    def test_pannes_detectees(self):
        for casse in ("", "wiki-eau-douce.html", "donnees/versions.json", "donnees/resume.json", "donnees/poisson.json", "sw.js"):
            self.assertFalse(garde.verifier_copie(BASE, faux_site(casse=casse))["ok"], casse)
        self.assertFalse(garde.verifier_copie(BASE, lambda u, d=20: (0, "panne"))["ok"])

    def test_deploiement_a_moitie(self):
        self.assertFalse(garde.verifier_copie(BASE, faux_site(sw_version="1.2.2"))["ok"])

    def test_etat_sain_et_echecs(self):
        etat = {"principale": "P"}
        ok = garde.verifier_copie(BASE, faux_site())
        etat = garde.mettre_a_jour(etat, {"P": ok}, {}, "abc", "1.2.3")
        self.assertEqual(etat["dernier_sain"]["commit"], "abc")
        # Version du dépôt pas encore en ligne : l'état sain ne bouge pas.
        etat = garde.mettre_a_jour(etat, {"P": garde.verifier_copie(BASE, faux_site())}, {}, "def", "1.2.4")
        self.assertEqual(etat["dernier_sain"]["commit"], "abc")
        # Commit publié par le site : c'est lui qui est sain, même si d'autres commits ont été poussés depuis.
        r = garde.verifier_copie(BASE, faux_site())
        r["commit"] = "enligne"
        self.assertEqual(garde.mettre_a_jour(dict(etat), {"P": r}, {}, "xyz", "9.9.9")["dernier_sain"]["commit"], "enligne")
        r2 = dict(r, erreurs=[])
        self.assertEqual(garde.mettre_a_jour(dict(etat), {"P": r2}, {}, "xyz", "9.9.9", connu=lambda s: False)["dernier_sain"]["commit"], "abc")
        for n in (1, 2):
            etat = garde.mettre_a_jour(etat, {"P": garde.verifier_copie(BASE, faux_site(casse=""))}, {}, "def", "1.2.4")
            self.assertEqual(etat["echecs_consecutifs"]["P"], n)
        etat = garde.mettre_a_jour(etat, {"P": garde.verifier_copie(BASE, faux_site())}, {}, "def", "1.2.4")
        self.assertEqual(etat["echecs_consecutifs"]["P"], 0)

    def test_chute_des_fiches(self):
        etat = garde.mettre_a_jour({"principale": "P"}, {"P": garde.verifier_copie(BASE, faux_site())}, {}, "abc", "1.2.3")
        etat = garde.mettre_a_jour(etat, {"P": garde.verifier_copie(BASE, faux_site(fiches=50))}, {}, "abc", "1.2.3")
        # Signalée, mais pas une panne : un archivage voulu ne doit pas déclencher de retour arrière.
        self.assertEqual(etat["echecs_consecutifs"]["P"], 0)
        self.assertIn("5 %", etat["copies"]["P"]["alerte"])

    def test_alerte_session(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(garde.alerte_session(d))
            (Path(d) / "etat").mkdir()
            vieux = (datetime.now(timezone.utc) - timedelta(hours=30)).isoformat()
            (Path(d) / garde.SESSION).write_text(json.dumps({"date": vieux}), encoding="utf-8")
            self.assertIn("30 h", garde.alerte_session(d))


class TestDecision(unittest.TestCase):
    def etat(self, echecs, sain="aaa111", retour=None):
        e = {"principale": "P", "echecs_consecutifs": {"P": echecs}, "dernier_sain": {"commit": sain, "version": "1.0.0"} if sain else None}
        if retour:
            e["dernier_retour"] = {"date": retour.isoformat()}
        return e

    def test_decisions(self):
        self.assertEqual(ra.decider(self.etat(1), "bbb")[0], "rien")
        self.assertEqual(ra.decider(self.etat(2, sain=None), "bbb")[0], "alerte")
        self.assertEqual(ra.decider(self.etat(2), "aaa111")[0], "alerte")
        self.assertEqual(ra.decider(self.etat(2), "bbb", ancetre=lambda s: False)[0], "alerte")
        self.assertEqual(ra.decider(self.etat(2), "bbb")[0], "retour")
        recent = datetime.now(timezone.utc) - timedelta(hours=3)
        self.assertEqual(ra.decider(self.etat(3, retour=recent), "bbb")[0], "stop")
        ancien = datetime.now(timezone.utc) - timedelta(days=3)
        self.assertEqual(ra.decider(self.etat(3, retour=ancien), "bbb")[0], "retour")


def git(d, *args):
    return subprocess.run(["git", "-c", "user.name=humain", "-c", "user.email=h@exemple.test", *args], cwd=d,
                          capture_output=True, text=True, check=True).stdout.strip()


class TestRetourReel(unittest.TestCase):
    """Dépôt git jetable : un agent casse le site et touche un contrôle, MNÉMOSYNE remet tout, l'IGPH accepte."""

    def test_retour_et_coffre(self):
        with tempfile.TemporaryDirectory() as d:
            git(d, "init", "-q")
            (Path(d) / "site").mkdir()
            (Path(d) / "tests").mkdir()
            (Path(d) / "site" / "index.html").write_text("bon", encoding="utf-8")
            (Path(d) / "tests" / "t.py").write_text("strict", encoding="utf-8")
            git(d, "add", "-A")
            git(d, "commit", "-q", "-m", "sain")
            sain = git(d, "rev-parse", "HEAD")
            (Path(d) / "site" / "index.html").write_text("cassé", encoding="utf-8")
            (Path(d) / "site" / "nouveau.js").write_text("x", encoding="utf-8")
            (Path(d) / "tests" / "t.py").write_text("laxiste", encoding="utf-8")
            git(d, "add", "-A")
            subprocess.run(["git", "-c", f"user.name={ra.ROBOT[0]}", "-c", f"user.email={ra.ROBOT[1]}", "commit", "-q", "-m", "agent"],
                           cwd=d, check=True)
            casse = git(d, "rev-parse", "HEAD")
            self.assertEqual(len(igph.verifier_commits(sain, casse, d)), 1)  # l'agent a touché tests/t.py
            nouveau = ra.revenir(sain, "1.0.0", d)
            self.assertEqual((Path(d) / "site" / "index.html").read_text(encoding="utf-8"), "bon")
            self.assertEqual((Path(d) / "tests" / "t.py").read_text(encoding="utf-8"), "strict")
            self.assertFalse((Path(d) / "site" / "nouveau.js").exists())
            self.assertEqual(igph.verifier_commits(casse, nouveau, d), [])  # retour exact : accepté
            # Un faux « retour » qui invente un contenu est refusé.
            (Path(d) / "tests" / "t.py").write_text("inventé", encoding="utf-8")
            git(d, "add", "-A")
            subprocess.run(["git", "-c", f"user.name={ra.ROBOT[0]}", "-c", f"user.email={ra.ROBOT[1]}", "commit", "-q", "-m",
                            f"faux\n\n{ra.LIGNE}{sain}"], cwd=d, check=True)
            self.assertEqual(len(igph.verifier_commits(nouveau, "HEAD", d)), 1)
            # Un « retour » partiel (seulement le contrôle, vers son ancienne version laxiste) est refusé.
            (Path(d) / "tests" / "t.py").write_text("strict", encoding="utf-8")
            (Path(d) / "site" / "index.html").write_text("autre chose", encoding="utf-8")
            git(d, "add", "-A")
            subprocess.run(["git", "-c", f"user.name={ra.ROBOT[0]}", "-c", f"user.email={ra.ROBOT[1]}", "commit", "-q", "-m",
                            f"partiel\n\n{ra.LIGNE}{sain}"], cwd=d, check=True)
            self.assertEqual(len(igph.verifier_commits("HEAD~1", "HEAD", d)), 1)
            # Un renommage d'un fichier protégé est vu.
            git(d, "mv", "tests/t.py", "ailleurs.py")
            subprocess.run(["git", "-c", f"user.name={ra.ROBOT[0]}", "-c", f"user.email={ra.ROBOT[1]}", "commit", "-q", "-m", "mv"],
                           cwd=d, check=True)
            self.assertEqual(len(igph.verifier_commits("HEAD~1", "HEAD", d)), 1)

    def test_stop_persiste_dans_etat(self):
        with tempfile.TemporaryDirectory() as d:
            igph.creer_stop("essai", "script de sécurité", d)
            (Path(d) / "STOP").unlink()  # le dossier d'un flux GitHub est jeté : seule la copie dans etat/ reste
            self.assertTrue(igph.stop_actif(d))


if __name__ == "__main__":
    unittest.main()
