"""Atelier et répétition générale (2026-12-29). Aucun appel en ligne."""
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "outils"))
import atelier  # noqa: E402
import repetition  # noqa: E402


def image(graine):
    from PIL import Image
    im = Image.new("L", (640, 480))
    im.putdata([(x * graine + y * (7 - graine) * 3) % 256 for y in range(480) for x in range(640)])
    b = io.BytesIO()
    im.convert("RGB").save(b, "JPEG")
    return b.getvalue()


class TestVerifier(unittest.TestCase):
    def lancer(self, rates=(), retard="0"):
        vus, dits = [], []

        def executer(c):
            vus.append(" ".join(map(str, c)))
            if "rev-list" in c:
                return 0, retard
            return (1 if any(r in vus[-1] for r in rates) else 0), "détail de la panne"
        with mock.patch.dict(os.environ, {"GITHUB_ACTIONS": ""}):
            return atelier.verifier(executer=executer, dire=dits.append), vus, dits

    def test_tout_vert(self):
        ok, vus, _ = self.lancer()
        self.assertTrue(ok)
        self.assertTrue(any("testeur.mjs" in v for v in vus))

    def test_arret_a_la_premiere_panne(self):
        ok, vus, dits = self.lancer(rates=("unittest",))
        self.assertFalse(ok)
        self.assertFalse(any("construire" in v for v in vus))
        self.assertTrue(any("détail de la panne" in d for d in dits))

    def test_en_retard_sur_github(self):
        ok, vus, _ = self.lancer(retard="2")
        self.assertFalse(ok)
        self.assertFalse(any("sceller" in v for v in vus))

    def test_jamais_dans_une_session_automatique(self):
        with mock.patch.dict(os.environ, {"GITHUB_ACTIONS": "true"}), self.assertRaises(SystemExit):
            atelier.verifier(executer=lambda c: (0, ""), dire=lambda *_: None)


class TestBilan(unittest.TestCase):
    def test_attente_hors_du_taux(self):
        nuit = lambda j, r: json.dumps({"date": f"2026-12-{j}T03:00:00+00:00", "requetes": 10, "taches": [{"tache": "Chaîne d'une fiche", "resultat": r}]})
        f = {"etat/sessions.jsonl": "\n".join([nuit(20, "Vieux vieux : abandon (senat)"), nuit(28, "A a : brouillon (fin)"),
                                                nuit(29, "B b : abandon (controleurs)"), nuit(30, "C c : attente (senat)"), "ligne abîmée"])}
        b = atelier.bilan(7, lire=lambda c: f.get(c, ""), aujourd_hui=date(2026, 12, 30))
        self.assertEqual((b["nuits"], b["reussies"], b["refusees"], b["en_attente"], b["taux"]), (3, 1, 1, 1, 50))
        atelier.afficher_bilan(b, dire=lambda *_: None)

    def test_rien_encore(self):
        b = atelier.bilan(7, lire=lambda c: "", aujourd_hui=date(2026, 12, 30))
        self.assertIsNone(b["taux"])


class TestPhoto(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        r = self.r = Path(self.d.name)
        (r / "data/especes/poisson").mkdir(parents=True)
        (r / "site/images").mkdir(parents=True)
        self.p = r / "data/especes/poisson/badis-badis.json"
        shutil.copy(RACINE / "data/especes/poisson/badis-badis.json", self.p)
        for i, s in enumerate(("", "-2", "-3"), 1):
            (r / f"site/images/badis-badis{s}.jpg").write_bytes(image(i))
        self.liste = [{"lien": "https://commons.wikimedia.org/wiki/File:X.jpg", "url": "u", "auteur": "Quelqu'un", "licence": "CC BY 4.0"}]

    def tearDown(self):
        self.d.cleanup()

    def changer(self, octets, choix="1", **k):
        with mock.patch.object(atelier.validateur, "valider", k.pop("valider", lambda *a, **q: [])):
            return atelier.changer_photo("badis-badis", "droite", choix, self.r, lambda n: (self.liste, []), lambda u: octets, **k)

    def test_essai_ne_change_rien(self):
        avant = self.p.read_bytes()
        self.assertTrue(self.changer(image(5))[0])
        self.assertEqual(self.p.read_bytes(), avant)

    def test_pose_et_credit(self):
        self.assertTrue(self.changer(image(5), appliquer=True)[0])
        d = json.loads(self.p.read_text(encoding="utf-8"))["photosSecondaires"]["droite"]
        self.assertEqual((d["auteur"], d["licence"], d["image"]), ("Quelqu'un", "CC BY 4.0", "images/badis-badis-3.jpg"))

    def test_doublon_et_photo_hors_liste_refuses(self):
        self.assertFalse(self.changer(image(1), appliquer=True)[0])
        self.assertFalse(self.changer(image(5), choix="https://exemple.fr/x.jpg", appliquer=True)[0])

    def test_erreur_du_validateur_remet_tout(self):
        avant, img = self.p.read_bytes(), (self.r / "site/images/badis-badis-3.jpg").read_bytes()
        E = type("E", (), {"code": "B14", "message": "crédit", "gravite": "erreur"})
        appels = []
        ok, _ = self.changer(image(5), appliquer=True, valider=lambda *a, **k: appels.append(1) or ([E] if len(appels) > 1 else []))
        self.assertFalse(ok)
        self.assertEqual((self.p.read_bytes(), (self.r / "site/images/badis-badis-3.jpg").read_bytes()), (avant, img))


class TestRepetition(unittest.TestCase):
    def test_rien_a_repeter(self):
        self.assertEqual(repetition.repeter("Testus testus", etat=({}, {}))["etat"], "impossible")

    def test_ancienne_lecture_de_la_meme_page(self):
        rep = {"a": [{"texte": '{"faits": [{"extrait": "x", "source": "p2"}]}'}], "b": [{"texte": '{"faits": [{"extrait": "y", "source": "p3"}]}'}]}
        dem = repetition.repondeur(rep, lambda *_: None)
        demande = [{"role": "user", "content": '"id": "p2",\n "url": "https://x.fr"'}]
        self.assertIn('"p2"', dem(demande)["texte"])
        with self.assertRaises(repetition.moteur.AucunMoteur):  # une réponse ne sert qu'une fois
            dem(demande)


if __name__ == "__main__":
    unittest.main()
