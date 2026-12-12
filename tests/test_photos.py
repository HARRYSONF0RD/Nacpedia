"""Tests de la partie script des photos (outils/photos.py), sans réseau."""
import io
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
import photos  # noqa: E402


def image(decalage=0, taille=(64, 48)):
    from PIL import Image
    img = Image.new("L", taille)
    img.putdata([((x * 7 + y * 3 + decalage) % 256) if x < 40 else 30 for y in range(taille[1]) for x in range(taille[0])])
    b = io.BytesIO()
    img.convert("RGB").save(b, "JPEG", quality=90)
    return b.getvalue()


class TestPhotos(unittest.TestCase):
    def test_filtre(self):
        c = [{"licence": "CC BY-SA 4.0", "auteur": "A", "largeur": 2000},
             {"licence": "CC BY-NC 4.0", "auteur": "A", "largeur": 2000},
             {"licence": "CC BY-ND 2.0", "auteur": "A", "largeur": 2000},
             {"licence": "CC0", "auteur": "", "largeur": 2000},
             {"licence": "CC BY 4.0", "auteur": "B", "largeur": 800},
             {"licence": "GFDL", "auteur": "C", "largeur": 3000},
             {"licence": "CC BY 4.0", "auteur": "D", "largeur": None}]
        gardees, ecartees = photos.filtrer(c)
        self.assertEqual([g["auteur"] for g in gardees], ["A", "D"])
        self.assertEqual(len(ecartees), 5)

    def test_dhash_doublons(self):
        try:
            import PIL  # noqa: F401
        except ImportError:
            self.skipTest("Pillow absent")
        a, a_recompresse, autre = image(), image(), image(decalage=90, taille=(48, 64))
        ha, hb, hc = photos.dhash(a), photos.dhash(a_recompresse), photos.dhash(autre)
        self.assertLessEqual(photos.distance(ha, hb), photos.DISTANCE_DOUBLON)
        gardees, ecartees = photos.sans_doublons([{"id": 1, "dhash": ha}, {"id": 2, "dhash": hb}, {"id": 3, "dhash": hc}])
        self.assertEqual([g["id"] for g in gardees], [1, 3] if photos.distance(ha, hc) > photos.DISTANCE_DOUBLON else [1])
        # Doublon d'une photo déjà sur le site
        g2, _ = photos.sans_doublons([{"id": 1, "dhash": ha}], [hb])
        self.assertEqual(g2, [])


if __name__ == "__main__":
    unittest.main()
