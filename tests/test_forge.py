"""Tests de la forge (outils/forge.py) : un outil n'entre en service qu'après l'examen, la relecture et les votes."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
import briques  # noqa: E402
import forge  # noqa: E402

T = {"hote": "www.seriouslyfish.com", "cible": "parametresEau.temperature", "raison": "essai"}
ESPECES = ["dario-dario", "danio-rerio", "betta-splendens", "badis-badis", "channa-gachua"]


def blocs(etiquette="Temperature:", b=(0, 40)):
    return [{"bloc": "apres", "etiquette": etiquette}, {"bloc": "intervalle"}, {"bloc": "exiger", "texte": "°C"},
            {"bloc": "bornes", "min": b[0], "max": b[1]}, {"bloc": "phrase", "modele": "{min} - {max} °C"}]


class Forge(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.r = Path(self._t.name)
        d = self.r / "data/especes/poisson"
        d.mkdir(parents=True)
        for i, e in enumerate(ESPECES * 2):
            nom = e if i < 5 else e + "-b"
            (d / f"{nom}.json").write_text(json.dumps({"nom": nom, "sources": {"informations": [{"lien": f"https://www.seriouslyfish.com/{nom}"}]}}), encoding="utf-8")
        self.appels = []

    def tearDown(self):
        self._t.cleanup()

    def page(self, u):
        n = sum(map(ord, u)) % 6
        return {"texte": f"Fiche de {u}\nTemperature: {18 + n} - {24 + n} °C\nDivers"}

    def ia(self, recette=None, juste=True, oui=True):
        def demander(messages, **k):
            s = messages[0]["content"]
            if "FABRIQUE UN OUTIL" in s:
                r = {"blocs": recette or blocs()}
                qui = "codeur"
            elif "CONTRÔLE D'UN OUTIL" in s:
                d = json.loads(messages[1]["content"].split("<<<DONNEES\n", 1)[1].rsplit("\nDONNEES>>>", 1)[0])
                r, qui = {"avis": [{"page": x["page"], "juste": juste, "raison": "selon le passage"} for x in d["lectures"]]}, "relecteur"
            else:
                r, qui = {"oui": oui, "raison": "avis motivé sur l'outil proposé"}, "votant"
            self.appels.append((qui, tuple(k.get("exclure_familles") or ())))
            return {"texte": json.dumps(r), "moteur": "faux", "famille": "a" if qui == "codeur" else "b", "jetons": 1}
        return demander

    def nuit(self, **k):
        return forge.nuit({"racine": self.r, "date": "2027-01-04", "demander": self.ia(**k)}, lire_page=self.page)

    def test_outil_adopte_et_utilise(self):
        self.assertIn("adopté", self.nuit())
        self.assertTrue(any(r["hote"] == T["hote"] for r in briques.charger(self.r)))
        self.assertTrue(all("a" in ex for qui, ex in self.appels if qui != "codeur"), "relu et voté par une autre famille d'IA")

    def test_refus_de_la_relecture_ou_du_vote(self):
        self.assertIn("ALÉTHEIA", self.nuit(juste=False))
        self.assertEqual(forge.lire(self.r)["recettes"], [])

    def test_vote_non(self):
        self.assertIn("NÉMÉSIS", self.nuit(oui=False))
        self.assertEqual(forge.lire(self.r)["recettes"], [])

    def test_examen(self):
        pages = [{"id": f"p{i}", "espece": e, "texte": self.page(e)["texte"]} for i, e in enumerate(ESPECES)]
        r = {"id": "f", "hote": T["hote"], "champ": "parametresEau", "cible": T["cible"], "blocs": blocs()}
        self.assertEqual(forge.examen(r, pages)[1], [])
        self.assertTrue(forge.examen({**r, "blocs": blocs(b=(0, 400))}, pages)[1], "bornes trop larges")
        fixe = [{**p, "texte": "Temperature: 20 - 25 °C"} for p in pages]
        self.assertTrue(any("même valeur" in x for x in forge.examen(r, fixe)[1]))
        self.assertTrue(forge.examen({**r, "blocs": blocs("betta temperature")}, pages)[1], "nom d'espèce dans l'étiquette")

    def test_page_hors_sujet_ecartee_sans_ia(self):
        r = forge.nuit({"racine": self.r, "date": "2027-01-04", "demander": lambda m, **k: self.fail("aucune requête")},
                       lire_page=lambda u: {"texte": "Taxonomie seulement."})
        self.assertIn("rien à faire", r)

    def test_retour_a_l_ancien(self):
        neuf = {"id": "forge-2", "hote": "x.org", "cible": T["cible"], "blocs": blocs()}
        forge._ecrire({"recettes": [neuf], "anciennes": [{**neuf, "id": "forge-1", "retiree_le": "2027-01-01", "remplacee_par": "forge-2"}], "essais": []}, self.r)
        self.assertEqual(forge.retour_ancienne(self.r, {"forge-2"}), ["forge-1"])
        self.assertEqual([x["id"] for x in forge.lire(self.r)["recettes"]], ["forge-1"])


if __name__ == "__main__":
    unittest.main()
