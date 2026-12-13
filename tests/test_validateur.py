"""Tests du Validateur (étape 4 du plan).

    python -m unittest tests.test_validateur -v

Test du plan : une fiche volontairement fausse est refusée ; les fiches actuelles passent
(ou leurs écarts sont listés pour l'audit, sans bloquer le site en ligne).
"""
import copy
import json
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "outils"))
import validateur as v  # noqa: E402

MODELE = RACINE / "data" / "especes" / "poisson" / "amatitlania-nigrofasciata.json"


def fiche_ia_correcte():
    """Une fiche existante complétée comme l'écrirait le conseil d'IA (toutes les règles du plan)."""
    f = json.loads(MODELE.read_text(encoding="utf-8"))
    f.pop("acces", None)
    f["sources"]["informations"] = [
        {"nomSite": "GBIF", "lien": "https://www.gbif.org/species/2370027", "id": "src-gbif", "rang": "A"},
        {"nomSite": "FishBase", "lien": "https://www.fishbase.se/summary/Amatitlania-nigrofasciata.html", "id": "src-fishbase", "rang": "A"},
        {"nomSite": "ITIS", "lien": "https://www.itis.gov/servlet/SingleRpt/SingleRpt?search_topic=TSN&search_value=648207", "id": "src-itis", "rang": "A"},
        {"nomSite": "Catalogue of Life", "lien": "https://www.catalogueoflife.org/data/taxon/CJC9", "id": "src-col", "rang": "A"},
        {"nomSite": "SeriouslyFish", "lien": "https://www.seriouslyfish.com/species/amatitlania-nigrofasciata/", "id": "src-sf", "rang": "B"},
        {"nomSite": "Wikipédia", "lien": "https://fr.wikipedia.org/wiki/Amatitlania_nigrofasciata", "id": "src-wpfr", "rang": "B"},
    ]
    f["preuves"] = {
        "parametresEau.temperature": ["src-fishbase", "src-sf", "src-wpfr"],
        "alimentation": ["src-fishbase", "src-sf", "src-wpfr"],
        "legalite": ["src-gbif", "src-itis", "src-col"],
    }
    f["legalite"]["france"] = {"statut": "Libre", "precision": "Espèce domestique au sens de l'arrêté.",
                               "source": {"nom": "Légifrance — arrêté du 8 octobre 2018", "lien": "https://www.legifrance.gouv.fr/loda/id/JORFTEXT000037491137"}}
    f["legalite"]["cites"] = {"annexe": "Non listée", "annexeUE": "—",
                              "source": {"nom": "Species+", "lien": "https://speciesplus.net/"}}
    f["sources"]["photo"]["alt"] = "Cichlidé convict gris-bleu à rayures noires verticales"
    f["photosSecondaires"]["gauche"]["alt"] = "Femelle de cichlidé convict"
    f["photosSecondaires"]["droite"]["alt"] = "Cichlidé convict dans un aquarium"
    f["miseAJour"] = date.today().isoformat()
    f["redigePar"] = "conseil-ia"
    return f


def codes(ecarts, gravites=("critique", "erreur")):
    return {e.code for e in ecarts if e.gravite in gravites}


class FicheIA(unittest.TestCase):
    def test_fiche_correcte_acceptee(self):
        e = v.valider(fiche_ia_correcte(), "poisson")
        self.assertFalse(v.refusee(e, strict=True), e)

    def piege(self, modifier, code_attendu):
        f = fiche_ia_correcte()
        modifier(f)
        e = v.valider(f, "poisson")
        self.assertTrue(v.refusee(e, strict=True), f"piège non détecté ({code_attendu})")
        self.assertIn(code_attendu, codes(e), e)

    def test_temperature_absurde(self):
        self.piege(lambda f: f["parametresEau"].update(temperature="60 - 80 °C"), "I09")

    def test_ph_absurde(self):
        self.piege(lambda f: f["parametresEau"].update(pH="1.5 - 2"), "I09")

    def test_filtre_hors_vocabulaire(self):
        self.piege(lambda f: f["filtres"].append("Poisson de banc"), "B09")

    def test_filtre_obligatoire_manquant(self):
        self.piege(lambda f: f.update(filtres=["Couple", "Territorial"]), "I08")

    def test_licence_nc(self):
        self.piege(lambda f: f["photosSecondaires"]["gauche"].update(licence="CC BY-NC 4.0"), "B14")

    def test_lien_categorie(self):
        self.piege(lambda f: f["sources"]["photo"].update(lien="https://commons.wikimedia.org/wiki/Category:Amatitlania"), "B14")

    def test_alt_manquant(self):
        self.piege(lambda f: f["photosSecondaires"]["droite"].pop("alt"), "I06")

    def test_source_liste_noire(self):
        self.piege(lambda f: f["sources"]["informations"].append(
            {"nomSite": "Ferme", "lien": "https://www.wikihow.com/Care-for-Convict-Cichlids", "id": "src-ferme", "rang": "C"}), "B12")

    def test_moins_de_6_sources(self):
        self.piege(lambda f: f["sources"].update(informations=f["sources"]["informations"][:4]), "I01")

    def test_rang_menteur(self):
        self.piege(lambda f: f["sources"]["informations"][5].update(rang="A"), "I02")

    def test_fait_avec_une_seule_source(self):
        self.piege(lambda f: f["preuves"].update({"reproduction": ["src-sf"]}), "I03")

    def test_difficulte_une_source_b(self):
        """Fondateur, 2026-12-13 : une seule source B suffit pour la difficulté, pas une C, et pas pour un autre champ."""
        f = fiche_ia_correcte()
        f["preuves"]["niveauDifficulte"] = ["src-sf"]
        self.assertNotIn("I03", codes(v.valider(f, "poisson")))
        self.piege(lambda f: f["preuves"].update({"reproduction": ["src-sf"]}), "I03")

    def test_preuve_vers_source_inconnue(self):
        self.piege(lambda f: f["preuves"].update({"reproduction": ["src-sf", "src-wpfr", "src-inventee"]}), "I03")

    def test_preuve_champ_inexistant(self):
        self.piege(lambda f: f["preuves"].update({"sante.maladies": ["src-gbif", "src-itis", "src-col"]}), "I03")

    def test_alimentation_sans_rang_a(self):
        def m(f):
            f["sources"]["informations"].append({"nomSite": "iNaturalist", "lien": "https://www.inaturalist.org/taxa/132342", "id": "src-inat", "rang": "B"})
            f["preuves"]["alimentation"] = ["src-sf", "src-wpfr", "src-inat"]
        self.piege(m, "I04")

    def test_france_manquante(self):
        self.piege(lambda f: f["legalite"].pop("france"), "I05")

    def test_cites_invalide(self):
        self.piege(lambda f: f["legalite"]["cites"].update(annexe="IV"), "I05")

    def test_date_future(self):
        self.piege(lambda f: f.update(miseAJour=(date.today() + timedelta(days=3)).isoformat()), "I07")

    def test_eau_salee_dans_eau_douce(self):
        self.piege(lambda f: f.update(milieu="Eau salée"), "B06")

    def test_genre_incoherent(self):
        self.piege(lambda f: f.update(genre="Cichlasoma"), "B04")

    def test_legende_plante_male(self):
        plante = json.loads(next((RACINE / "data" / "especes" / "plantes").glob("[a-z]*.json")).read_text(encoding="utf-8"))
        plante["photosSecondaires"]["gauche"]["legende"] = "Mâle"
        self.assertIn("B15", codes(v.regles_base(plante, "plantes")))

    def test_champ_du_site_absent(self):
        f = fiche_ia_correcte()
        del f["image"]
        e = v.valider(f, "poisson")
        self.assertIn("B01", codes(e, ("critique",)))
        self.assertTrue(v.refusee(e, strict=False), "un champ lu par le site manquant bloque même une fiche ancienne")

    def test_famille_differente_du_genre(self):
        existantes = [t for t in v.toutes_les_fiches() if isinstance(t[2], dict)]
        f = fiche_ia_correcte()
        f["nomScientifique"], f["famille"] = "Amatitlania siquia", "Poeciliidae"
        self.assertIn("X02", codes(v.famille_coherente(f, existantes)))

    def test_ancienne_fiche_non_stricte(self):
        """Sans redigePar: conseil-ia, les règles du plan ne s'appliquent pas (audit progressif)."""
        f = json.loads(MODELE.read_text(encoding="utf-8"))
        self.assertFalse(any(e.niveau == "ia" for e in v.valider(f, "poisson")))
        self.assertTrue(any(e.niveau == "ia" for e in v.valider(f, "poisson", strict=True)))


class Outils(unittest.TestCase):
    def test_licences(self):
        for ok in ("CC BY-SA 4.0", "CC0", "Domaine public", "Public domain", "CC BY 2.0", "CC BY-SA 3.0 / GFDL", "CC BY (iNaturalist)"):
            self.assertTrue(v.licence_acceptee(ok), ok)
        for ko in ("CC BY-NC 4.0", "CC BY-ND 2.0", "CC BY-NC-SA 3.0", "GFDL", "Non vérifiée", "", None, "Tous droits réservés"):
            self.assertFalse(v.licence_acceptee(ko), ko)

    def test_phrases(self):
        self.assertEqual(len(v.phrases("Il est bleu. Il vit au Pérou ! Facile à garder.")), 3)
        self.assertEqual(len(v.phrases("Le pH 6.5 convient. Il mesure 2,5 cm. Pour débuter.")), 3)

    def test_nombres(self):
        self.assertEqual(v._nombres("24 - 28 °C (jusqu'à 30,5 °C)"), [24, 28, 30.5])
        self.assertEqual(v._nombres("6.0 - 7.5"), [6.0, 7.5])


class Audit(unittest.TestCase):
    def test_fiches_actuelles_ne_bloquent_pas(self):
        resultats, bloquant = v.audit()
        self.assertGreater(len(resultats), 300)
        self.assertFalse(bloquant, [r["chemin"] for r in resultats if r["refusee"]])
        self.assertIn("Audit du Validateur", v.rapport_markdown(resultats))

    def test_plages_couvrent_les_fiches(self):
        plages = v._plages()
        self.assertIn("parametresEau.temperature", plages["poisson"])
        p = plages["poisson"]["parametresEau.pH"]
        self.assertTrue(3 <= p["min"] < p["max"] <= 10)


if __name__ == "__main__":
    unittest.main()


class TestSecuriteInjection(unittest.TestCase):
    """Audit du 2026-12-13 : aucune balise ni code dans le texte d'une fiche (le site l'insère avec innerHTML)."""

    def test_code_refuse(self):
        import validateur as v
        for texte in ('<img src=x onerror=alert(1)>', 'voir javascript:alert(1)', 'a" onclick="x()', '&#60;script&#62;'):
            self.assertIn("B16", [e.code for e in v.valider({"nom": texte}, "poisson")], texte)

    def test_texte_normal_accepte(self):
        import validateur as v
        self.assertNotIn("B16", [e.code for e in v.valider({"nom": "Néon cardinal (< 5 cm ? non : 4–5 cm)"}, "poisson")])
