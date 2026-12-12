"""Tests d'IRIS (publication des brouillons du gouvernement en bêta), sans réseau ni envoi."""
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
import igph  # noqa: E402
import iris  # noqa: E402


def image():
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (2400, 1600), (40, 120, 90)).save(b, "JPEG")
    return b.getvalue()


PHOTOS = [{"role": r, "url": f"https://commons.wikimedia.org/{r}.jpg", "lien": f"https://commons.wikimedia.org/wiki/File:{r}.jpg",
           "auteur": "Auteur", "licence": "CC BY-SA 4.0", "legende": f"Photo {r}"} for r in ("principale", "gauche", "droite")]


def brouillon(d, fiche, etat="brouillon"):
    f = Path(d) / iris.BROUILLONS / "dario-dario.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"espece": "Dario dario", "fichier": "poisson", "etat": etat, "fiche": fiche, "photos": PHOTOS}), encoding="utf-8")
    return f


class TestIris(unittest.TestCase):
    def test_fiche_incomplete_refusee_et_photos_retirees(self):
        with tempfile.TemporaryDirectory() as d:
            f = brouillon(d, {"nom": "Dario", "nomScientifique": "Dario dario"})
            r = iris.publier(racine=d, envoyer=False, telecharger=lambda u: image())
            self.assertEqual(r[0]["etat"], "refusé")
            self.assertEqual(list((Path(d) / "site" / "images").glob("*.jpg")), [])
            self.assertEqual(json.loads(f.read_text(encoding="utf-8"))["publication"]["etat"], "refusé")
            # Un brouillon déjà traité n'est pas repris
            self.assertEqual(iris.publier(racine=d, envoyer=False, telecharger=lambda u: image()), [])

    def test_abandon_jamais_publie(self):
        with tempfile.TemporaryDirectory() as d:
            brouillon(d, {"nom": "Dario"}, etat="abandon")
            self.assertEqual(iris.publier(racine=d, envoyer=False, telecharger=lambda u: self.fail("rien à télécharger")), [])

    def test_completer_photos_et_beta(self):
        with tempfile.TemporaryDirectory() as d:
            fiche = {"nom": "Dario"}
            crees = iris.completer(fiche, PHOTOS, "dario-dario", lambda u: image(), d)
            self.assertEqual(fiche["acces"], "beta")
            self.assertEqual(fiche["redigePar"], "conseil-ia")
            self.assertEqual(fiche["image"], "images/dario-dario.jpg")
            self.assertEqual(fiche["sources"]["photo"]["alt"], "Photo principale")
            self.assertEqual(fiche["photosSecondaires"]["droite"]["image"], "images/dario-dario-3.jpg")
            from PIL import Image
            self.assertLessEqual(max(Image.open(crees[0]).size), iris.TAILLE_MAX)

    def test_stop(self):
        with tempfile.TemporaryDirectory() as d:
            igph.creer_stop("essai", racine=d)
            self.assertEqual(iris.publier(racine=d, envoyer=False)[0]["etat"], "refusé")


if __name__ == "__main__":
    unittest.main()
