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



class TestPhotographe(unittest.TestCase):
    def test_choix(self):
        try:
            import PIL  # noqa: F401
        except ImportError:
            self.skipTest("Pillow absent")
        import json
        import tempfile
        import agent
        import photographe as ph
        imgs = {f"https://x.test/{i}.jpg": image(decalage=i * 61, taille=(64 + i * 9, 48)) for i in range(4)}
        cands = [{"banque": "Commons", "url": u, "lien": u, "auteur": "A", "licence": "CC BY 4.0"} for u in imgs]
        lecteur = lambda u: (imgs[u], "image/jpeg")
        bon = {"notes": [{"id": f"p{i}", "note": 4, "vue": "entier", "texte_incruste": False} for i in range(1, 5)],
               "choix": {"principale": "p1", "gauche": "p2", "droite": "p3"},
               "legendes": {"p1": "Mâle", "p2": "Paracheirodon innesi", "p3": "Groupe"}}
        appels = []

        def dem(messages, **k):
            appels.append(k)
            return {"texte": json.dumps(reponse), "moteur": "gemini", "famille": "google", "jetons": 1}
        with tempfile.TemporaryDirectory() as d:
            reponse = bon
            pretes, _ = ph.preparer(cands, lecteur=lecteur)
            if len(pretes) < 4:
                self.skipTest("images de test trop proches pour le dHash")
            r = ph.choisir("Paracheirodon innesi", cands, lecteur=lecteur, demander=dem, racine=d)
            self.assertEqual([p["role"] for p in r["photos"]], ["principale", "gauche", "droite"])
            self.assertTrue(appels[0]["vision"])
            reponse = {**bon, "legendes": {**bon["legendes"], "p2": "Gros plan de la tête"}}
            with self.assertRaises(agent.ErreurAgent):
                ph.choisir("Paracheirodon innesi", cands, lecteur=lecteur, demander=dem, racine=d)
            marquee = [{**n, "texte_incruste": n["id"] == "p2"} for n in bon["notes"]]
            self.assertEqual(ph.verifier_choix({**bon, "notes": marquee}, {"p1", "p2", "p3", "p4"}),
                             ["photo p2 : texte ou marque incrusté dans l'image"])
            reponse = {**bon, "choix": {"principale": "p1", "gauche": "p1", "droite": "p3"}}
            with self.assertRaises(agent.ErreurAgent):
                ph.choisir("Paracheirodon innesi", cands, lecteur=lecteur, demander=dem, racine=d)

    def test_inaturalist_nom_exact(self):
        """« Badis badis » (2026-12-29) : la recherche large ne rend que des noms voisins, l'autocomplétion a le bon."""
        from unittest import mock
        import apis
        rep = lambda url, params: {"results": [{"id": 95027, "name": "Badis badis"}] if "autocomplete" in url else [{"id": 1, "name": "Badister"}]}
        with mock.patch.object(apis, "_json", side_effect=rep):
            self.assertEqual(apis.inaturalist("Badis badis")["id_inaturalist"], 95027)
            with self.assertRaises(apis.Introuvable):
                apis.inaturalist("Badis inconnu")

    def test_aiguilleur_vision(self):
        import moteur
        s = {"pause_jusqu_a": 0, "requetes": 0, "semaine": {}}
        self.assertEqual(moteur.disponible({"nom": "g"}, moteur.charger_config()["marges"], s, None, False, (), True), "ne voit pas les images")
        self.assertIsNone(moteur.disponible({"nom": "g", "vision": True}, moteur.charger_config()["marges"], s, None, False, (), True))


if __name__ == "__main__":
    unittest.main()
