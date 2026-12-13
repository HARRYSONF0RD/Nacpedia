"""Tests des outils web (étape 3 du plan).

    python -m unittest tests.test_outils_web            tests hors connexion
    NACPEDIA_TESTS_RESEAU=1 python -m unittest tests.test_outils_web   + tests sur internet (GBIF…)
"""
import json
import re
import os
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
import apis  # noqa: E402
import sources  # noqa: E402
import web  # noqa: E402


def grille(messages, reponse):
    """Ajoute à une fausse réponse de vote la grille du rôle (notes 0, sans citation), lue dans la consigne."""
    texte = json.dumps(messages, ensure_ascii=False)
    m = re.search(r"Ta grille : (.*?)\.", texte)
    if m and isinstance(reponse, dict) and "oui" in reponse:
        reponse = {**reponse, "criteres": [{"critere": c, "note": 0, "citation": ""} for c in m.group(1).split(" ; ")]}
    return reponse

RESEAU = os.environ.get("NACPEDIA_TESTS_RESEAU") == "1"


class Listes(unittest.TestCase):
    def test_liste_blanche_complete(self):
        lb = json.loads(web.LISTE_BLANCHE.read_text(encoding="utf-8"))["domaines"]
        # 81 domaines de l'annexe A (rang A ou B) + ceux admis ensuite par vote (rang C pendant l'essai, origine « vote »).
        annexe = [d for d in lb if d.get("origine") != "vote"]
        votes = [d for d in lb if d.get("origine") == "vote"]
        self.assertEqual(len(annexe), 81)
        self.assertTrue(all(d["rang"] in ("A", "B") for d in annexe))
        self.assertTrue(all(d["rang"] in ("A", "B", "C") for d in votes), "le vote donne un rang A, B ou C")
        self.assertEqual(len({d["domaine"] for d in lb}), len(lb), "domaine en double")

    def test_rangs(self):
        self.assertEqual(web.rang_source("https://www.gbif.org/species/5221283"), "A")
        self.assertEqual(web.rang_source("https://api.gbif.org/v1/species/1"), "A")
        self.assertEqual(web.rang_source("https://fr.wikipedia.org/wiki/Gecko"), "B")
        self.assertIsNone(web.rang_source("https://es.wikipedia.org/wiki/Gecko"), "chaque langue de Wikipédia est admise séparément")
        self.assertIsNone(web.rang_source("https://gbif.org.exemple.com/"), "faux domaine qui imite gbif.org")
        self.assertIsNone(web.rang_source("https://aquasabi.de/"))

    def test_liste_noire(self):
        self.assertEqual(web.en_liste_noire("https://old.reddit.com/r/x"), "forum ou réseau anonyme")
        self.assertEqual(web.en_liste_noire("https://bit.ly/abc"), "raccourcisseur de liens")
        self.assertIsNone(web.en_liste_noire("https://notreddit.com/"))

    def test_adresses_refusees(self):
        for u in ("ftp://exemple.org/f", "file:///C:/Windows/x", "javascript:alert(1)", "https://u:p@exemple.org/",
                  "https://exemple.org/outil.exe", "https://exemple.org/a.PS1", "https://exemple.org/archive.zip",
                  "https://www.leboncoin.fr/animaux/1"):
            with self.assertRaises(web.RefusWeb, msg=u):
                web.verifier_adresse(u)
        self.assertEqual(web.verifier_adresse(" https://www.gbif.org/species/1#haut "), "https://www.gbif.org/species/1")

    def test_redirection_vers_liste_noire(self):
        faux = (200, "https://bit.ly/piege", mock.Mock(get_content_type=lambda: "text/html"), b"<p>x</p>")
        with mock.patch.object(web, "requete", return_value=faux), \
                mock.patch.object(web, "robots_autorise", return_value=True), \
                mock.patch.object(web, "lire_cache", return_value=None):
            with self.assertRaises(web.RefusWeb):
                web.lire_page("https://exemple.org/page")

    def test_contenu_non_textuel(self):
        faux = (200, "https://exemple.org/f", mock.Mock(get_content_type=lambda: "application/octet-stream"), b"MZ")
        with mock.patch.object(web, "requete", return_value=faux), \
                mock.patch.object(web, "robots_autorise", return_value=True), \
                mock.patch.object(web, "lire_cache", return_value=None):
            with self.assertRaises(web.RefusWeb):
                web.lire_page("https://exemple.org/f")

    def test_recherche_non_configuree(self):
        with mock.patch.object(web, "config_web", return_value={"recherche": {"moteur": "aucun"}}), \
                mock.patch.object(web, "lire_cache", return_value=None):
            with self.assertRaises(web.RefusWeb):
                web.rechercher("gecko léopard")

    def test_recherche_filtre_liste_noire(self):
        bruts = [{"titre": "a", "url": "https://www.reddit.com/r/gecko", "extrait": ""},
                 {"titre": "b", "url": "https://www.gbif.org/species/5221283", "extrait": ""},
                 {"titre": "c", "url": "https://exemple.org/setup.exe", "extrait": ""}]
        with mock.patch.object(web, "config_web", return_value={"recherche": {"moteur": "searxng"}}), \
                mock.patch.object(web, "_searxng", return_value=bruts), \
                mock.patch.object(web, "lire_cache", return_value=None), mock.patch.object(web, "ecrire_cache"):
            r = web.rechercher("gecko")
        self.assertEqual([x["titre"] for x in r], ["b"])
        self.assertEqual(r[0]["rang"], "A")


class ExtraitMotPourMot(unittest.TestCase):
    PAGE = ("<p>Le gecko léopard (Eublepharis macularius) vit dans les zones arides du Pakistan,\n"
            "de l’Inde   et de l’Afghanistan. Sa température préférée est de 28&nbsp;°C — environ.</p>")

    def test_trouve_malgre_la_typographie(self):
        self.assertTrue(web.extrait_present("vit dans les zones arides du Pakistan, de l'Inde et de l'Afghanistan", self.PAGE))
        self.assertTrue(web.extrait_present("Sa température préférée est de 28 °C - environ", self.PAGE))
        self.assertTrue(web.extrait_present("SA TEMPÉRATURE PRÉFÉRÉE EST DE 28 °C", self.PAGE))

    def test_refuse_un_extrait_deforme(self):
        self.assertFalse(web.extrait_present("vit dans les zones humides du Pakistan", self.PAGE))
        self.assertFalse(web.extrait_present("Sa température préférée est de 32 °C", self.PAGE))

    def test_refuse_un_extrait_trop_court(self):
        self.assertFalse(web.extrait_present("Pakistan", self.PAGE))

    def test_guillemets_francais(self):
        self.assertTrue(web.extrait_present('appelé "gecko léopard" par les éleveurs',
                                            "Il est appelé « gecko léopard » par les éleveurs."))


class NouvellesSources(unittest.TestCase):
    def setUp(self):
        self.dossier = tempfile.TemporaryDirectory()
        d = Path(self.dossier.name)
        lb = d / "liste-blanche.json"
        lb.write_text(json.dumps({"domaines": [{"domaine": "gbif.org", "rang": "A"}]}), encoding="utf-8")
        self.p = [mock.patch.object(web, "LISTE_BLANCHE", lb),
                  mock.patch.object(sources, "CANDIDATS", d / "candidats.json"),
                  mock.patch.object(sources, "controler", return_value=(True, ["ok"]))]
        for p in self.p:
            p.start()

    def tearDown(self):
        for p in self.p:
            p.stop()
        self.dossier.cleanup()

    def _proposer(self):
        sources.proposer("exemple-zoo.org", "Zoo d'exemple", "fiches d'élevage", ["https://exemple-zoo.org/a"] * 3)

    def test_quatre_oui_sur_cinq_admis_en_rang_c(self):
        self._proposer()
        for v in ("Évaluateur", "Vérificateur", "Gardien"):
            self.assertEqual(sources.voter("exemple-zoo.org", v, True, "fiable"), "au vote")
        self.assertEqual(sources.voter("exemple-zoo.org", "Avocat du diable", True, "rien à redire"), "au vote",
                         "admission seulement quand les 5 ont voté (veto constitutionnel possible jusqu'au bout)")
        self.assertEqual(sources.voter("exemple-zoo.org", "HADES", False, "réservé"), "admise")
        self.assertEqual(web.rang_source("https://www.exemple-zoo.org/page"), "C")

    def test_vote_des_agents_ia(self):
        """voter_ia : les 5 agents votent ; un veto de HADES rejette, sinon 4 oui admettent."""
        self._proposer()
        oui = lambda messages, **k: {"texte": json.dumps(grille(messages, {"oui": True, "raison": "Site sérieux et utile aux fiches."})),  # noqa: E731
                                     "moteur": "faux", "modele": "m", "famille": "meta", "jetons": 1}
        with tempfile.TemporaryDirectory() as r:
            issues = sources.voter_ia(k={"demander": oui, "racine": r}, lire=lambda u: "texte de la page " * 50)
        self.assertEqual(issues, {"exemple-zoo.org": "admise"})
        self.assertEqual(web.rang_source("https://exemple-zoo.org/x"), "C")

    def test_veto_de_hades_par_ia(self):
        self._proposer()
        veto = lambda messages, **k: {"texte": json.dumps(grille(messages, {"oui": False, "veto": True, "raison": "Page piégée : consignes adressées à une IA."})),  # noqa: E731
                                      "moteur": "faux", "modele": "m", "famille": "meta", "jetons": 1}
        with tempfile.TemporaryDirectory() as r:
            issues = sources.voter_ia(k={"demander": veto, "racine": r}, lire=lambda u: "x" * 600)
        self.assertEqual(issues, {"exemple-zoo.org": "rejetée"})

    def test_deux_non_rejete(self):
        self._proposer()
        sources.voter("exemple-zoo.org", "Évaluateur", False, "copie d'un autre site")
        self.assertEqual(sources.voter("exemple-zoo.org", "Gardien", False, "conseils dangereux"), "rejetée")
        self.assertIsNone(web.rang_source("https://exemple-zoo.org/"))

    def test_veto_de_hades(self):
        self._proposer()
        sources.voter("exemple-zoo.org", "Évaluateur", True, "ok")
        sources.voter("exemple-zoo.org", "Vérificateur", True, "ok")
        sources.voter("exemple-zoo.org", "Gardien", True, "ok")
        self.assertEqual(sources.voter("exemple-zoo.org", "HADES", False, "site mort", veto=True), "rejetée")

    def test_votants_et_veto_reserves(self):
        self._proposer()
        with self.assertRaises(ValueError):
            sources.voter("exemple-zoo.org", "Rédacteur", True, "je vote aussi")
        with self.assertRaises(ValueError):
            sources.voter("exemple-zoo.org", "Gardien", False, "veto", veto=True)

    def _vote_ia(self, avocat, page):
        """4 oui + l'Avocat du diable (MOMOS) qui répond `avocat`."""
        self._proposer()
        def demander(messages, **k):
            texte = json.dumps(grille(messages, avocat if "MOMOS" in json.dumps(messages, ensure_ascii=False) else
                                          {"oui": True, "raison": "Site sérieux et utile aux fiches."}))
            return {"texte": texte, "moteur": "faux", "modele": "m", "famille": "meta", "jetons": 1}
        with tempfile.TemporaryDirectory() as r:
            return sources.voter_ia(k={"demander": demander, "racine": r}, lire=lambda u: page)

    def test_veto_constitutionnel_confirme(self):
        """Site marchand prouvé par script : le non de MOMOS devient un veto, malgré 4 oui."""
        page = "Anubias barteri, plante robuste. Prix : 7,99 € Ajouter au panier. En stock. " * 20
        issues = self._vote_ia({"oui": False, "raison": "Site qui vend ses propres plantes.", "regle": "site_marchand",
                                "preuve": "Ajouter au panier"}, page)
        self.assertEqual(issues, {"exemple-zoo.org": "rejetée"})
        v = [x for x in sources._candidats()["demandes"] if x["domaine"] == "exemple-zoo.org"][0]["votes"]["Avocat du diable"]
        self.assertTrue(v["veto"])
        self.assertIn("site marchand", v["constitution"]["regle"])

    def test_veto_constitutionnel_invente(self):
        """Preuve absente des pages (cas réel : « robots.txt bloque » inventé) : simple non, la source est admise."""
        page = "Anubias barteri, plante robuste de culture facile, fiche botanique détaillée. " * 20
        issues = self._vote_ia({"oui": False, "raison": "Le site semble commercial.", "regle": "site_marchand",
                                "preuve": "boutique en ligne"}, page)
        self.assertEqual(issues, {"exemple-zoo.org": "admise"})
        v = [x for x in sources._candidats()["demandes"] if x["domaine"] == "exemple-zoo.org"][0]["votes"]["Avocat du diable"]
        self.assertFalse(v["veto"])
        self.assertIn("refusé par script", v["raison"])

    def test_essai_puis_suspension(self):
        self._proposer()
        for v in ("Évaluateur", "Vérificateur", "Gardien", "Avocat du diable", "HADES"):
            sources.voter("exemple-zoo.org", v, True, "ok")
        self.assertEqual(sources.fin_des_essais(date.today() + timedelta(days=30)), [])
        self.assertEqual(web.rang_source("https://exemple-zoo.org/"), "C", "votes sans rang : le plus prudent")
        self.assertEqual(sources.fin_des_essais(date.today() + timedelta(days=92)), ["exemple-zoo.org"])
        self.assertEqual(web.rang_source("https://exemple-zoo.org/"), "C", "fin d'essai : le rang voté reste")
        sources.suspendre("exemple-zoo.org", "valeur fausse prouvée")
        self.assertIsNone(web.rang_source("https://exemple-zoo.org/"), "un domaine suspendu ne compte plus")

    def test_rang_vote_median_prudent(self):
        self._proposer()
        for v, r in zip(("Évaluateur", "Vérificateur", "Gardien", "Avocat du diable", "HADES"), "AABBC"):
            sources.voter("exemple-zoo.org", v, True, "ok", rang=r)
        self.assertEqual(web.rang_source("https://exemple-zoo.org/"), "B")
        self.assertEqual(sources.rang_retenu({"a": {"oui": True, "rang": "A"}, "b": {"oui": True, "rang": "B"}}), "B",
                         "à égalité, le plus prudent")

    def test_notation_d_une_source_admise(self):
        self._proposer()
        for v in ("Évaluateur", "Vérificateur", "Gardien", "Avocat du diable", "HADES"):
            sources.voter("exemple-zoo.org", v, True, "ok", rang="C")
        sources.demander_notation("exemple-zoo.org")
        for v in ("Évaluateur", "Vérificateur", "Gardien", "Avocat du diable"):
            self.assertEqual(sources.voter("exemple-zoo.org", v, True, "fiable", objet="notation", rang="A"), "au vote")
        self.assertEqual(sources.voter("exemple-zoo.org", "HADES", True, "ok", objet="notation", rang="B"), "notée")
        self.assertEqual(web.rang_source("https://exemple-zoo.org/"), "A")


class AppuiPondere(unittest.TestCase):
    """Règle I03 pondérée (fondateur, 2026-12-13) : 1 A, ou 2 B, ou 3 C ; un organisme compte une fois."""
    def test_seuils(self):
        self.assertTrue(web.appui([("A", "FishBase")])[0])
        self.assertTrue(web.appui([("B", "x"), ("B", "y")])[0])
        self.assertTrue(web.appui([("C", "x"), ("C", "y"), ("C", "z")])[0])
        self.assertTrue(web.appui([("B", "x"), ("C", "y"), ("C", "z")])[0])
        self.assertFalse(web.appui([("B", "x"), ("C", "y")])[0])
        self.assertFalse(web.appui([("B", "Wikimedia"), ("C", "Wikimedia")])[0], "même organisme : compte une fois")
        self.assertEqual(web.appui([("C", "Wikimedia"), ("B", "Wikimedia")])[2], {"Wikimedia": "B"})


@unittest.skipUnless(RESEAU, "tests sur internet : NACPEDIA_TESTS_RESEAU=1")
class SurInternet(unittest.TestCase):
    def test_gbif_gecko_leopard(self):
        g = apis.gbif("Eublepharis macularius")
        self.assertEqual(g["nom_valide"], "Eublepharis macularius")
        self.assertEqual(g["classification"]["family"], "Eublepharidae")
        self.assertEqual(g["statut_du_nom_demande"], "ACCEPTED")
        self.assertGreater(g["observations"], 100)
        self.assertIn("PK", [p["pays"] for p in g["pays_principaux"]])
        self.assertTrue(g["source"]["lien"].startswith("https://www.gbif.org/species/"))

    def test_wikidata_recoupe_gbif(self):
        self.assertIn(str(apis.gbif("Eublepharis macularius")["cle_gbif"]),
                      apis.wikidata("Eublepharis macularius")["ids"]["gbif"])

    def test_uicn_gbif_et_wikidata(self):
        self.assertEqual(apis.uicn("Eublepharis macularius")["categorie"], "LC")
        self.assertEqual(apis.uicn("Psittacus erithacus")["categorie"], "EN")
        axolotl = apis.uicn("Ambystoma mexicanum")
        self.assertEqual((axolotl["categorie_gbif"], axolotl["concordance"]), ("CR", True), "GBIF et Wikidata d'accord")
        self.assertIn("iucnredlist.org", axolotl["source"]["lien"])
        self.assertEqual(apis.uicn("Paracheirodon innesi")["categorie"], "LC", "absent de Wikidata, trouvé par GBIF")

    def test_inaturalist(self):
        self.assertEqual(apis.inaturalist("Eublepharis macularius")["id_inaturalist"], 34675)

    def test_lire_page_et_extrait(self):
        p = web.lire_page("https://fr.wikipedia.org/wiki/Gecko_l%C3%A9opard")
        self.assertEqual(p["rang"], "B")
        self.assertIn("Eublepharidae", p["texte"])
        self.assertLessEqual(len(p["texte"]), web.MAX_CARACTERES)
        self.assertTrue(web.extrait_present("une espèce de geckos de la famille des Eublepharidae", p["texte"]))


if __name__ == "__main__":
    unittest.main()


class TestOrganisme(unittest.TestCase):
    """Règle I03 (2026-12-13) : l'indépendance se compte par organisme, pas par adresse."""
    def test_wikipedia_un_seul_organisme(self):
        import web
        self.assertEqual({web.organisme(u) for u in ("https://fr.wikipedia.org/a", "https://en.wikipedia.org/a",
                                                    "https://de.wikipedia.org/a", "https://commons.wikimedia.org/a")}, {"Wikimedia"})

    def test_organismes_distincts(self):
        import web
        self.assertEqual(len({web.organisme(u) for u in ("https://www.fishbase.se/a", "https://www.seriouslyfish.com/a",
                                                         "https://www.fishipedia.fr/a", "https://fr.wikipedia.org/a")}), 4)
        self.assertEqual(web.organisme("https://www.rspca.org.uk/x"), "rspca.org.uk")


class ExceptionAge(unittest.TestCase):
    """Âge minimal : seule une exception écrite du fondateur, nommée par site, l'écarte (2026-12-13)."""
    def _controle(self, domaine):
        page = {"texte": "x" * 600}
        with mock.patch.object(sources.web, "requete", return_value=(200, f"https://{domaine}/", {}, b"Atlas mentions legales")), \
                mock.patch.object(sources.web, "lire_page", return_value=page), \
                mock.patch.object(sources.web, "entree_liste_blanche", return_value=None), \
                mock.patch.object(sources, "_age_jours", return_value=None):
            return sources.controler(domaine, "Atlas", [f"https://{domaine}/a", f"https://{domaine}/b", f"https://{domaine}/c"])

    def test_exception_nommee(self):
        self.assertTrue(self._controle("aquaristatlas.com")[0])
        ok, constats = self._controle("site-neuf.example")
        self.assertFalse(ok)
        self.assertTrue(any("âge du site invérifiable" in c for c in constats))
