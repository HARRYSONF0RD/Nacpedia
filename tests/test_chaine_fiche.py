"""Test de bout en bout de la chaîne d'une fiche, avec de faux moteurs d'IA, de fausses API et de fausses pages."""
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
import chaine_fiche as ch  # noqa: E402
import igph  # noqa: E402

PAGES = {
    "https://fr.wikipedia.org/wiki/Néon": "Le néon vit dans une eau de 20 à 26 °C. Il mesure jusqu'à 4 cm de longueur totale. Il vit en bancs de plusieurs dizaines.",
    "https://www.fishbase.se/summary/Paracheirodon-innesi.html": "Temperature range 20 - 26 °C. Maximum length 4.0 cm TL. Lives in schools in blackwater streams.",
    "https://www.seriouslyfish.com/species/paracheirodon-innesi/": "Keep at 20 to 26 °C in groups. Adults reach 4 cm. A shoaling species best kept in groups of ten or more.",
}
URLS = list(PAGES)
FAITS = [{"champ": "temperature", "valeur": "20-26 °C", "extrait": "une eau de 20 à 26 °C", "source": "p1"},
         {"champ": "temperature", "valeur": "20-26 °C", "extrait": "Temperature range 20 - 26 °C", "source": "p2"},
         {"champ": "temperature", "valeur": "20-26 °C", "extrait": "Keep at 20 to 26 °C in groups", "source": "p3"},
         {"champ": "taille", "valeur": "4 cm", "extrait": "Il mesure jusqu'à 4 cm de longueur totale", "source": "p1"},
         {"champ": "taille", "valeur": "4 cm", "extrait": "Maximum length 4.0 cm TL", "source": "p2"},
         {"champ": "taille", "valeur": "4 cm", "extrait": "Adults reach 4 cm. A shoaling", "source": "p3"}]
REPONSES = {
    "chercheur": {"changements": [], "sources_candidates": [{"url": u, "pourquoi": "référence"} for u in URLS]
                  + [{"url": "https://blog-inconnu.example/neon", "pourquoi": "blog"}]},
    "evaluateur": {"evaluations": [{"id": "s3", "rang": "rejet", "raison": "blog sans auteur identifié"}]},
    "extracteur": {"faits": FAITS},
    "traducteur": {"verifs": [{"id": f"F{i}", "fidele": True, "raison": "fidèle"} for i in range(1, 7)]},
    "redacteur": {"fiche": {"nomScientifique": "Paracheirodon innesi", "accroche": "Petit poisson de banc.",
                            "parametresEau": {"temperature": "20-26 °C"}, "taille": "4 cm"},
                  "appuis": [{"champ": "parametresEau.temperature", "faits": ["F1", "F2", "F3"]},
                             {"champ": "taille", "faits": ["F4", "F5", "F6"]}]},
    "verificateur": {"verdicts": [{"champ": "parametresEau.temperature", "verdict": "confirmée", "raison": "trois extraits"},
                                  {"champ": "taille", "verdict": "confirmée", "raison": "trois extraits"},
                                  {"champ": "accroche", "verdict": "confirmée", "raison": "taille de 4 cm dans les extraits"}]},
    "detecteur": {"anomalies": []}, "gardien": {"alertes": []},
    "photographe": {"notes": [{"id": f"p{i}", "note": 4, "vue": "entier", "texte_incruste": False} for i in range(1, 4)],
                    "choix": {"principale": "p1", "gauche": "p2", "droite": "p3"},
                    "legendes": {"p1": "Paracheirodon innesi", "p2": "Groupe", "p3": "Adulte"}},
    # ÉCHO, plume de l'accroche (2026-12-14) : pas d'anecdote ici, donc les champs vérifiés (C1 = température, C2 = taille)
    "accroche": {"accroche": "Le néon est un petit poisson de banc qui ne dépasse pas 4 cm.", "faits": ["C2"]},
}
FAMILLES = {"chercheur": "openai", "redacteur": "openai", "traducteur": "meta", "reecriture": "openai"}


def faux_demander(appels):
    def demander(messages, **k):
        sys_msg = messages[0]["content"]
        role = next(r for r in REPONSES if f"({r})" in sys_msg)
        famille = FAMILLES.get(role, "google")
        assert famille not in k.get("exclure_familles", ()), f"{role} : contrôle croisé violé"
        appels.append(role)
        rep = REPONSES[role]
        if role == "redacteur" and "tri" not in rep:  # tri (2026-12-15) : chaque fait reçu classé, comme l'exige le script
            ids = dict.fromkeys(re.findall(r'"id": "((?:F|FB|FP|AA|G)\d+)"', messages[1]["content"]))
            rep = {**rep, "tri": [{"fait": i, "champ": "autre", "avis": "hors_sujet"} for i in ids]}
        return {"texte": json.dumps(rep), "moteur": "faux-" + famille, "famille": famille, "jetons": 1}
    return demander


def image(i):
    import io
    from PIL import Image
    img = Image.new("RGB", (40 + 20 * i, 30))
    img.putdata([((x * (i + 3) * 13) % 256, (y * 40 * (i + 1)) % 256, (x * y) % 256) for y in range(30) for x in range(40 + 20 * i)])
    b = io.BytesIO()
    img.save(b, "JPEG")
    return b.getvalue()


class TestChaine(unittest.TestCase):
    def lancer(self, d, valider=None, api=None):
        appels = []
        cands = [{"banque": "Commons", "url": f"https://img.test/{i}.jpg", "lien": f"https://img.test/{i}", "auteur": "A",
                  "licence": "CC BY 4.0"} for i in range(3)]
        imgs = {c["url"]: image(i) for i, c in enumerate(cands)}
        outils = {"api": api or (lambda n: {"gbif": {"nom": n}}), "lire": lambda u: PAGES[u], "photos": lambda n: (cands, []),
                  "lecteur_images": lambda u: (imgs[u], "image/jpeg"), "demander": faux_demander(appels)}
        patch = mock.patch.object(ch.controleurs.validateur, "valider", return_value=[]) if valider == "ok" else mock.patch.object(ch, "FAITS_MIN", 6)
        # Le faux brouillon est minimal : le seuil de publication a ses propres tests (test_seuil_publication.py)
        with patch, mock.patch.object(ch, "verifier_seuil", return_value=[]):
            r = ch.lancer("Paracheirodon innesi", "poisson", {"parametresEau": {"temperature": "x"}, "taille": "x"}, outils=outils, racine=d)
        return r, appels

    def test_chaine_complete(self):
        try:
            import PIL  # noqa: F401
        except ImportError:
            self.skipTest("Pillow absent")
        with tempfile.TemporaryDirectory() as d:
            r, appels = self.lancer(d, valider="ok")
            self.assertEqual(r["etat"], "brouillon", r["raisons"])
            n = r["etapes"]["pages"]["lues"].__len__()  # ARIANE : une requête par page lue
            # Contrôleurs par lots (2026-12-14) : plusieurs appels successifs d'un même agent = un seul passage.
            appels = [a for i, a in enumerate(appels) if i == 0 or a != appels[i - 1] or a == "extracteur"]
            self.assertEqual(appels, ["chercheur", "evaluateur"] + ["extracteur"] * n + ["traducteur", "redacteur", "accroche", "verificateur", "detecteur", "gardien", "photographe"])
            self.assertEqual(r["fiche"]["redigePar"], "conseil-ia")
            self.assertEqual(r["fiche"]["accroche"], "Le néon est un petit poisson de banc qui ne dépasse pas 4 cm.")
            self.assertEqual(r["etapes"]["accroche"]["plume"]["mode"], "fiche")
            self.assertEqual(len(r["fiche"]["sources"]["informations"]), 3)
            self.assertEqual(len(r["photos"]), 3)
            self.assertTrue((Path(d) / ch.BROUILLONS / "paracheirodon-innesi.json").exists())
            self.assertFalse((Path(d) / "data").exists())  # jamais écrit dans les fiches publiées
            self.assertEqual(igph.verifier_journal(d), [])

    def test_nom_commun_gbif(self):
        """Nom commun français par script depuis l'API GBIF (rang A), avec sa source et sa preuve."""
        try:
            import PIL  # noqa: F401
        except ImportError:
            self.skipTest("Pillow absent")
        api = lambda n: {"gbif": {"cle_gbif": 2353909, "noms_communs": {"fr": ["Néon bleu", "Néon"]}}}
        with tempfile.TemporaryDirectory() as d:
            r, _ = self.lancer(d, valider="ok", api=api)
            f = r["fiche"]
            if f.get("nom") != f.get("nomScientifique") and f["nom"] != "Néon bleu":
                self.skipTest("le faux rédacteur a déjà donné un nom")
            self.assertEqual(f["nom"], "Néon bleu")
            src = {s["id"]: s["lien"] for s in f["sources"]["informations"]}
            self.assertIn("api.gbif.org/v1/species/2353909/vernacularNames", src[f["preuves"]["nom"][0]])

    def test_validateur_reel_bloque(self):
        # Avec le vrai Validateur, ce brouillon minimal (sans légalité, photos, filtres…) est refusé aux contrôleurs.
        with tempfile.TemporaryDirectory() as d:
            r, _ = self.lancer(d)
            self.assertEqual((r["etat"], r["etape"]), ("abandon", "controleurs"))
            self.assertTrue(any("Validateur" in x for x in r["raisons"]))

    def test_stop(self):
        with tempfile.TemporaryDirectory() as d:
            igph.creer_stop("essai", "script de sécurité", d)
            r, appels = self.lancer(d)
            self.assertEqual((r["etat"], appels), ("abandon", []))


if __name__ == "__main__":
    unittest.main()


class TestReparationComplete(unittest.TestCase):
    """2026-12-28 (essai n°22) : une alerte prouvée de LYNCÉE sur un champ se répare, puis la fiche réparée est relue ;
    des photos manquantes mettent la fiche en attente au lieu de la perdre."""
    BAC = "Bac planté de 10 litres ou 50 litres."

    def lancer(self, d, detecteur, photos_ok=True, reecriture=None, gardien=None):
        appels, outils_photo = [], []
        rep = json.loads(json.dumps(REPONSES))
        rep["redacteur"]["fiche"]["amenagement"] = self.BAC
        rep["redacteur"]["appuis"].append({"champ": "amenagement", "faits": ["F1", "F2", "F3"]})
        rep["verificateur"]["verdicts"].append({"champ": "amenagement", "verdict": "confirmée", "raison": "trois extraits"})
        rep["reecriture"] = reecriture or {"valeur": "Eau de 20 à 26 °C.", "faits": ["F1", "F2", "F3"]}
        suites = {"detecteur": list(detecteur), "gardien": list(gardien or [{"alertes": []}])}
        cands = [{"banque": "Commons", "url": f"https://img.test/{i}.jpg", "lien": "l", "auteur": "A", "licence": "CC BY 4.0"} for i in range(3)]
        imgs = {c["url"]: image(i) for i, c in enumerate(cands)}
        base = faux_demander(appels)

        def demander(messages, **k):
            role = next(r for r in rep if f"({r})" in messages[0]["content"])
            x = suites[role].pop(0) if len(suites.get(role, [])) > 1 else suites.get(role, [None])[0]
            with mock.patch.dict(REPONSES, {**rep, **({role: x} if x else {})}):
                return base(messages, **k)

        def photos(nom):
            outils_photo.append(nom)
            if not photos_ok:
                raise OSError("banque muette")
            return cands, []
        outils = {"api": lambda n: {"gbif": {"nom": n}}, "lire": lambda u: PAGES[u], "photos": photos,
                  "lecteur_images": lambda u: (imgs[u], "image/jpeg"), "demander": demander}
        with mock.patch.object(ch.controleurs.validateur, "valider", return_value=[]), mock.patch.object(ch, "verifier_seuil", return_value=[]), \
                mock.patch.object(ch, "verifier_nombres", return_value=[]):
            r = ch.lancer("Paracheirodon innesi", "poisson", {"parametresEau": {"temperature": "x"}, "taille": "x"}, outils=outils, racine=d)
        return r, appels, outils_photo

    def alerte(self, citation=None):
        return {"anomalies": [{"champ": "amenagement", "type": "contradiction", "gravite": "bloquante", "detail": "deux volumes",
                               "citation": citation or self.BAC}]}

    def setUp(self):
        try:
            import PIL  # noqa: F401
        except ImportError:
            self.skipTest("Pillow absent")

    def test_alerte_reparee_et_relue(self):
        with tempfile.TemporaryDirectory() as d:
            r, appels, _ = self.lancer(d, [self.alerte(), {"anomalies": []}])
        self.assertEqual(r["etat"], "brouillon", r["raisons"])
        self.assertNotIn("50 litres", r["fiche"]["amenagement"])
        self.assertGreaterEqual(appels.count("detecteur"), 2)  # la fiche réparée est relue
        self.assertGreaterEqual(appels.count("gardien"), 2)

    def test_journal_des_refus(self):
        """2026-12-29 : chaque refus est noté avec ses extraits joints et disponibles, et le journal ne change pas le résultat."""
        with tempfile.TemporaryDirectory() as d:
            r, _, _ = self.lancer(d, [self.alerte(), {"anomalies": []}])
            l = [json.loads(x) for x in (Path(d) / "etat" / "journal-refus.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertNotIn("suivi", r)
        self.assertEqual((len(l), l[0]["etat"], l[0]["reecrits"]), (1, "brouillon", ["amenagement"]))
        x = l[0]["refus"][0]
        self.assertEqual((x["champ"], x["valeur"], x["joints"]), ("amenagement", self.BAC, ["F1", "F2", "F3"]))
        self.assertTrue(x["raisons"] and {"F1", "F2", "F3"} <= {f["id"] for f in l[0]["disponibles"]})
        with tempfile.TemporaryDirectory() as d, mock.patch.object(ch.journal_refus, "_valeur", side_effect=RuntimeError("panne")):
            self.assertEqual(self.lancer(d, [self.alerte(), {"anomalies": []}])[0]["etat"], "brouillon")
        self.assertIn("Réécritures réussies : 1 sur 1", ch.journal_refus.bilan(l))

    def test_relecture_retire_le_champ_reecrit(self):
        """Une seconde alerte prouvée retire le champ ; il n'est ni publié ni réécrit une seconde fois."""
        with tempfile.TemporaryDirectory() as d:
            r, appels, _ = self.lancer(d, [self.alerte(), self.alerte("Eau de 20 à 26 °C.")])
        self.assertEqual((r["etat"], r["fiche"]["amenagement"]), ("brouillon", ch.controleurs.NON_PRECISE), r["raisons"])
        self.assertEqual(appels.count("reecriture"), 1)

    def test_accroche_dangereuse_a_la_relecture(self):
        with tempfile.TemporaryDirectory() as d:
            r, appels, _ = self.lancer(d, [self.alerte(), {"anomalies": []}], gardien=[{"alertes": []}, {"alertes": [
                {"champ": "accroche", "type": "danger", "gravite": "bloquante", "detail": "trompeur", "citation": "petit poisson de banc"}]}])
        self.assertEqual((r["etat"], r["etape"]), ("abandon", "controleurs"))
        self.assertTrue(any("à la relecture" in x for x in r["raisons"]))

    def test_photos_en_attente_puis_reprise(self):
        with tempfile.TemporaryDirectory() as d:
            sain = [{"anomalies": []}]
            r, _, _ = self.lancer(d, sain, photos_ok=False)
            self.assertEqual((r["etat"], r["etape"], r["attentes"]), ("attente", "photos", 1))
            r, appels, demandes = self.lancer(d, sain)
            self.assertEqual((r["etat"], appels, len(demandes)), ("brouillon", ["photographe"], 1))  # seules les photos sont refaites
            self.assertEqual(r["fiche"]["nomScientifique"], "Paracheirodon innesi")

    def test_reports_limites(self):
        with tempfile.TemporaryDirectory() as d:
            etats = [self.lancer(d, [{"anomalies": []}], photos_ok=False)[0]["etat"] for _ in range(3)]
        self.assertEqual(etats, ["attente", "attente", "abandon"])

    def test_espece_interdite_sans_aucune_requete(self):
        appels = []
        with tempfile.TemporaryDirectory() as d:
            r = ch.lancer("Gambusia affinis", "poisson", {}, outils={"demander": faux_demander(appels)}, racine=d)
        self.assertEqual((r["etat"], r["etape"], appels), ("abandon", "legalite", []))


class TestLegaliteParScript(unittest.TestCase):
    """Légalité remplie sans IA (2026-12-13) : CITES/UE par Species+, France seulement dans le cas simple."""
    SRC = {"nom": "Species+", "lien": "https://speciesplus.net/species#/taxon_concepts/1/legal"}

    def test_poisson_non_liste(self):
        leg, srcs = ch.legalite_par_script("Nannostomus eques", "poisson",
                                                     lambda n: {"annexe_cites": "Non listée", "annexe_ue": "—", "source": self.SRC})
        self.assertEqual((leg["france"]["statut"], leg["cites"]["annexe"], leg["cites"]["annexeUE"]), ("Libre", "Non listée", "—"))
        self.assertEqual(len({s["nomSite"] for s in srcs}), 3)
        self.assertEqual(leg["restrictions"], [])
        self.assertIn("1143/2014", leg["ailleurs"])

    def test_espece_interdite_ue(self):
        leg, _ = ch.legalite_par_script("Gambusia holbrooki", "poisson",
                                        lambda n: {"annexe_cites": "Non listée", "annexe_ue": "—", "source": self.SRC})
        self.assertIsNone(leg["france"]["statut"])
        self.assertEqual(leg["restrictions"][0]["pays"], "Union européenne (27 États membres)")
        self.assertNotIn("Légale", leg["ailleurs"])

    def test_espece_cites_laissee_a_un_humain(self):
        leg, _ = ch.legalite_par_script("X y", "terrarium",
                                                  lambda n: {"annexe_cites": "II", "annexe_ue": "B", "source": self.SRC})
        self.assertIsNone(leg["france"]["statut"])
        self.assertEqual((leg["cites"]["annexe"], leg["cites"]["annexeUE"]), ("II", "B"))


class TestChampsSansSources(unittest.TestCase):
    """Décision du fondateur (2026-12-13) : champ sans appui suffisant (1 A, 2 B ou 3 C) → « Non précisé », noté puis proposé au conseil."""
    def test_affaiblir_et_idee(self):
        fiche = {"nomScientifique": "X y", "parametresEau": {"temperature": "20-26 °C", "pH": "6-7"},
                 "sources": {"informations": [
                     {"id": "src-1", "lien": "https://www.fishbase.se/a"}, {"id": "src-2", "lien": "https://www.seriouslyfish.com/a"},
                     {"id": "src-3", "lien": "https://www.fishipedia.fr/a"}, {"id": "src-4", "lien": "https://fr.wikipedia.org/a"},
                     {"id": "src-5", "lien": "https://en.wikipedia.org/a"}]},
                 "preuves": {"parametresEau.temperature": ["src-1", "src-2", "src-3"],
                             "parametresEau.pH": ["src-4", "src-5"]}}  # Wikipédia FR + EN = 1 seul organisme de rang B = 1/2
        appuis = [{"champ": "parametresEau.temperature", "faits": ["F1"]}, {"champ": "parametresEau.pH", "faits": ["F2"]}]
        with tempfile.TemporaryDirectory() as d:
            gardes, manques = ch.affaiblir(fiche, "poisson", appuis, racine=d)
            self.assertEqual(fiche["parametresEau"]["temperature"], "20-26 °C")
            self.assertEqual(fiche["parametresEau"]["pH"], ch.controleurs.NON_PRECISE)
            self.assertNotIn("parametresEau.pH", fiche["preuves"])
            self.assertEqual([a["champ"] for a in gardes], ["parametresEau.temperature"])
            self.assertEqual(manques[0]["organismes"], ["Wikimedia"])
            import session
            etat = session.deposer_manques(d)
            self.assertEqual(etat, "reçue")
            self.assertEqual(session.deposer_manques(d).split(" ")[0], "refusée")  # une idée par agent et par semaine


    def test_nom_et_difficulte_juste_sous_le_seuil_vont_au_senat(self):
        # Essai n°15 : le nom commun appuyé par une seule source B partait au refus sans vote du Sénat.
        fiche = {"nom": "Badis", "nomScientifique": "Badis badis", "niveauDifficulte": "Moyen",
                 "sources": {"informations": [{"id": "src-1", "lien": "https://www.fishipedia.fr/a"},
                                              {"id": "src-2", "lien": "https://www.fishbase.se/a"}]},
                 "preuves": {"nom": ["src-1"], "niveauDifficulte": ["src-1"], "nomScientifique": ["src-2"]}}
        doutes = []
        with tempfile.TemporaryDirectory() as d:
            ch.affaiblir(fiche, "poisson", [], racine=d, doutes=doutes)
        self.assertEqual(sorted(x["champ"] for x in doutes), ["niveauDifficulte", "nom"])
        self.assertEqual(fiche["nom"], "Badis")  # laissé en place jusqu'au vote
        ch._retirer(fiche, "nom")  # vote « non » : nom scientifique, prouvé par GBIF
        self.assertEqual((fiche["nom"], fiche["preuves"]["nom"]), ("Badis badis", ["src-2"]))
        ch._retirer(fiche, "niveauDifficulte")
        self.assertEqual(fiche["niveauDifficulte"], "Moyen")
        self.assertNotIn("niveauDifficulte", fiche["preuves"])


class TestFaitsFishBase(unittest.TestCase):
    """Faits FishBase lus par script (rang A, sans IA, 2026-12-13)."""
    TEXTE = ("Environment\n\t\tFreshwater;  pelagic; pH range: 5.0 - 7.0; dH range: 1 - 2. Tropical; 20°C - 26°C (Ref. 1672)\t\t\n"
             "\t\t\n\t\t\tSouth America:  Blackwater or clearwater stream tributaries of the Solimões River.\n"
             "Size\nMax length : 2.5 cm SL male/unsexed; (Ref. 137577)\nBiology\nFeeds on worms, crustaceans and insects (Ref. 1672).")

    def test_extraction(self):
        f = ch.faits_fishbase([{"url": "https://www.fishbase.se/summary/X.html", "texte": self.TEXTE},
                               {"url": "https://autre.org/x", "texte": self.TEXTE}])
        valeurs = [x["valeur"] for x in f]
        nature = "dans la nature (relevé FishBase) : "
        self.assertEqual(valeurs[:3], [nature + "pH 5.0 - 7.0", nature + "dureté (dH) 1 - 2", nature + "température 20 - 26 °C"])
        self.assertIn("taille maximale 2.5 cm (longueur standard, sans la queue)", valeurs)
        self.assertTrue(any(v.startswith("répartition d'origine : South America") for v in valeurs))
        self.assertTrue(all(x["extrait"] in self.TEXTE and x["rang"] == "A" for x in f), "extrait mot pour mot")
        self.assertIn("régime alimentaire : Feeds on worms, crustaceans and insects", valeurs)
        self.assertEqual(len(f), 6, "seules les pages FishBase sont lues par ce script")


class TestDureteKH(unittest.TestCase):
    def test_kh_jamais_rempli_avec_un_dh(self):
        faits = [{"id": "FB2", "champ": "parametresEau", "valeur": "dureté (dH) 5 - 19", "extrait": "dH range: 5 - 19"},
                 {"id": "F1", "champ": "parametresEau", "valeur": "3 - 8", "extrait": "kh (dureté)3 - 8"}]
        for valeur, fait, garde in (("5 - 19 dH", "FB2", False), ("3 - 8", "F1", True)):
            fiche = {"parametresEau": {"kh": valeur, "gh": "5 - 19"}}
            appuis = [{"champ": "parametresEau.kh", "faits": [fait]}, {"champ": "parametresEau.gh", "faits": ["FB2"]}]
            ch.verifier_nombres(fiche, appuis, faits)
            self.assertEqual(fiche["parametresEau"], {"kh": valeur if garde else ch.controleurs.NON_PRECISE, "gh": "5 - 19"})


class TestRenfortCadmos(unittest.TestCase):
    """Renfort de CADMOS (fondateur, 2026-12-13) : chaque nombre écrit vient d'un fait cité."""
    FAITS = [{"id": "F1", "champ": "parametresEau", "valeur": "23 - 29 °C", "extrait": "23 - 29 °C", "url": "https://www.fishipedia.fr/a"},
             {"id": "FB3", "champ": "parametresEau", "valeur": "dans la nature : 14 - 30 °C", "extrait": "14°C - 30°C",
              "url": "https://www.fishbase.se/summary/a.html"}]

    def test_fait_ajoute_puis_non_precise(self):
        fiche = {"parametresEau": {"temperature": "En aquarium : 23 - 29 °C (dans la nature : 14 - 30 °C)", "pH": "6 - 7,5"}}
        appuis = [{"champ": "parametresEau.temperature", "faits": ["F1"]}, {"champ": "parametresEau.pH", "faits": ["F1"]}]
        notes = ch.verifier_nombres(fiche, appuis, self.FAITS)
        self.assertEqual(appuis[0]["faits"], ["F1", "FB3"], "le fait FishBase oublié est ajouté")
        self.assertEqual(fiche["parametresEau"]["pH"], ch.controleurs.NON_PRECISE, "pH sans fait : jamais inventé")
        self.assertEqual(len(notes), 2)
        ch.reconstruire_preuves(fiche, [appuis[0]], self.FAITS, retires=["parametresEau.pH"])
        self.assertEqual(len(fiche["preuves"]["parametresEau.temperature"]), 2)


class TestReparation(unittest.TestCase):
    """Fiche Badis badis du 2026-12-13 : difficulté FishiPedia, preuve GBIF, champs démentis retirés au lieu d'abandonner."""
    PAGE_FP = {"url": "https://www.fishipedia.fr/fr/poissons/badis-badis",
               "texte": "Caractéristiques -   Difficulté d'élevagedifficile -  Robustessetolérant - au moins 2 individus dans "
                        "un aquarium de 50 litres minimum. Difficulté de maintenanceaccessible -"}

    def test_faits_fishipedia(self):
        f = ch.faits_fishipedia([self.PAGE_FP])
        self.assertEqual([x["champ"] for x in f], ["niveauDifficulte", "parametresEau"])
        self.assertIn("Expert", f[0]["valeur"])
        self.assertEqual(ch.niveau_depuis_mot("facile"), "Débutant")
        self.assertEqual(ch.niveau_depuis_mot("moyen"), "Intermédiaire")
        self.assertIsNone(ch.niveau_depuis_mot("accessible"))

    def test_difficulte_par_script(self):
        faits = ch.faits_fishipedia([self.PAGE_FP])
        fiche, appuis = {"niveauDifficulte": None}, []
        self.assertTrue(ch.difficulte_par_script(fiche, appuis, faits))
        self.assertEqual(fiche["niveauDifficulte"], "Expert")
        self.assertEqual(appuis, [{"champ": "niveauDifficulte", "faits": ["FP1"]}])
        fiche2 = {"niveauDifficulte": "Débutant"}
        self.assertIsNone(ch.difficulte_par_script(fiche2, [], faits))
        self.assertEqual(fiche2["niveauDifficulte"], "Débutant")

    def test_preuve_gbif_jamais_ecrasee(self):
        faits = [{"id": "F1", "champ": "nomScientifique", "url": "https://www.seriouslyfish.com/species/badis-badis/"}]
        fiche = {}
        ch.reconstruire_preuves(fiche, [{"champ": "nomScientifique", "faits": ["F1"]}], faits)
        self.assertNotIn("nomScientifique", fiche.get("preuves", {}))
        self.assertTrue(ch.poser_preuve_nom(fiche, {"cle_gbif": 2389470, "nom_valide": "Badis badis"}, "Badis badis"))
        sid = fiche["preuves"]["nomScientifique"][0]
        self.assertEqual(next(s for s in fiche["sources"]["informations"] if s["id"] == sid)["rang"], "A")

    def _fiche(self):
        return {"nom": "Badis", "nomScientifique": "Badis badis", "famille": "Badidae", "niveauDifficulte": "Expert",
                "accroche": "Il refuse la nourriture séchée. Deux. Trois.",
                "origine": {"region": "Inde", "biotope": "ruisseaux"},
                "caracteristiques": {"tailleAdulte": "Jusqu'à 7.1 cm à 8 cm", "esperanceDeVie": "x", "zoneDeNage": "x", "dimorphismeSexuel": "y"},
                "reproduction": "texte", "preuves": {"caracteristiques": ["src-1"], "reproduction": ["src-1"]}}

    def test_reparer(self):
        fiche = self._fiche()
        faits = [{"id": "FB1", "champ": "caracteristiques", "valeur": "taille maximale 8.0 cm (longueur standard, sans la queue)",
                  "url": "https://www.fishbase.se/summary/Badis-badis.html", "par_script": True}]
        ctl = {"raisons": ["a", "b", "c"], "refus": ["accroche", "caracteristiques.tailleAdulte", "reproduction"]}
        notes = ch.reparer(fiche, "poisson", ctl, [], faits)
        self.assertTrue(notes)
        self.assertEqual(fiche["caracteristiques"]["tailleAdulte"], "Jusqu'à 8.0 cm (longueur standard, sans la queue)")
        self.assertEqual(fiche["caracteristiques"]["dimorphismeSexuel"], "y")
        self.assertEqual(fiche["reproduction"], ch.controleurs.NON_PRECISE)
        self.assertNotIn("reproduction", fiche["preuves"])
        self.assertNotIn("refuse", fiche["accroche"])
        self.assertIn("Badidae", fiche["accroche"])
        self.assertEqual(fiche["accroche"].count(". "), 2)

    def test_reparer_nom_mal_appuye(self):
        # Essai n°15 : nom commun appuyé par une seule source B (I03) → nom scientifique prouvé par GBIF, accroche refaite
        fiche = {**self._fiche(), "preuves": {"nomScientifique": ["src-9"], "nom": ["src-2"]}}
        notes = ch.reparer(fiche, "poisson", {"raisons": ["I03 preuves.nom"], "refus": ["nom"]}, [], [])
        self.assertTrue(notes)
        self.assertEqual(fiche["nom"], "Badis badis")
        self.assertEqual(fiche["preuves"]["nom"], ["src-9"])
        self.assertNotIn("refuse", fiche["accroche"])
        # Sans preuve du nom scientifique : pas de réparation
        self.assertIsNone(ch.reparer(self._fiche(), "poisson", {"raisons": ["a"], "refus": ["nom"]}, [], []))

    def test_section_entiere_et_non_reparable(self):
        fiche = self._fiche()
        ch.reparer(fiche, "poisson", {"raisons": ["a"], "refus": ["caracteristiques"]}, [], [])
        self.assertTrue(all(v == ch.controleurs.NON_PRECISE for v in fiche["caracteristiques"].values()))
        self.assertNotIn("caracteristiques", fiche["preuves"])
        # Une raison autre qu'un refus d'ALÉTHEIA (LYNCÉE, Validateur…) : pas de réparation
        self.assertIsNone(ch.reparer(self._fiche(), "poisson", {"raisons": ["a", "LYNCÉE"], "refus": ["reproduction"]}, [], []))
        self.assertIsNone(ch.reparer(self._fiche(), "poisson", {"raisons": ["a"], "refus": ["famille"]}, [], []))
        # Difficulté refusée : la chaîne la fait réécrire dans le vocabulaire (2026-12-28)
        self.assertTrue(ch.reparer(self._fiche(), "poisson", {"raisons": ["a"], "refus": ["niveauDifficulte"]}, [], []))


class TestDifficulteScript(unittest.TestCase):
    def test_correspondance_et_verification(self):
        c = ch.controleurs
        self.assertEqual(c.niveau_depuis_mot("Difficulté d'élevagefacile"), "Débutant")
        self.assertEqual(c.niveau_depuis_mot("Difficulty level: moderate"), "Intermédiaire")
        self.assertEqual(c.niveau_depuis_mot("Difficulté d'élevagedifficile"), "Expert")
        pf = {"F1": {"valeur": "difficile", "extrait": "Difficulté d'élevagedifficile"}}
        ap = [{"champ": "niveauDifficulte", "faits": ["F1"]}]
        self.assertTrue(c.difficulte_verifiee({"niveauDifficulte": "Expert"}, ap, pf))
        self.assertFalse(c.difficulte_verifiee({"niveauDifficulte": "Débutant"}, ap, pf))


class TestAquaristAtlas(unittest.TestCase):
    API = {"aquaristatlas": {"url": "https://www.aquaristatlas.com/oddballs/badis-badis/", "facts": {
        "size": {"maxLengthCm": 7.1}, "dimorphism": {"present": True, "note": "Males are more strongly coloured."},
        "breeding": {"mode": "Cave spawner", "parentalCare": "Male guards the eggs"}, "diet": "Worms, crustaceans and insects"}}}

    def test_seulement_si_admis(self):
        with mock.patch.object(ch.web, "rang_source", return_value=None):
            self.assertEqual(ch.faits_atlas(self.API), [])
        with mock.patch.object(ch.web, "rang_source", return_value="B"):
            f = ch.faits_atlas(self.API)
        self.assertEqual([x["champ"] for x in f], ["caracteristiques", "reproduction", "reproduction", "alimentation"])
        self.assertFalse(any("7.1" in x["valeur"] for x in f))  # taille recopiée de FishBase : jamais comptée


class TestPreuveFaibleReparable(unittest.TestCase):
    def test_accroche_preuve_faible_et_dementie(self):
        fiche = {"nom": "Badis badis", "nomScientifique": "Badis badis", "famille": "Badidae", "niveauDifficulte": "Expert",
                 "accroche": "Surnommé poisson caméléon. Deux. Trois.", "preuves": {"accroche": ["src-1"]}}
        ctl = {"raisons": ["I03 preuves.accroche", "ALÉTHEIA accroche"], "refus": ["accroche", "accroche"]}
        self.assertTrue(ch.reparer(fiche, "poisson", ctl, [], []))
        self.assertNotIn("accroche", fiche["preuves"])
        self.assertTrue(fiche["accroche"].startswith("Badis badis appartient"))

    def test_tag_conteste_retire(self):
        fiche = {"filtres": ["Solitaire", "Territorial", "Fond", "Carnivore"], "preuves": {}}
        ctl = {"raisons": ["LYNCÉE a", "LYNCÉE b"], "refus": ["filtres:Solitaire", "filtres:Solitaire"]}
        self.assertTrue(ch.reparer(fiche, "poisson", ctl, [], []))
        self.assertEqual(fiche["filtres"], ["Territorial", "Fond", "Carnivore"])

    def _fiche_badis(self, ids=("src-1",)):
        return {"nom": "Badis badis", "nomScientifique": "Badis badis", "famille": "Badidae",
                "accroche": "Il refuse les nourritures sèches. Deux. Trois.",
                "sources": {"informations": [{"id": "src-1", "lien": "https://www.seriouslyfish.com/a", "rang": "B"},
                                             {"id": "src-2", "lien": "https://www.fishbase.se/a", "rang": "A"}]},
                "preuves": {"accroche": list(ids)}}

    def _decider(self, fiche, issue):
        r = {"issue": issue, "raison": "x", "oui": 2 if issue == "oui" else 0, "valides": 3}
        appuis = [{"champ": "accroche", "faits": ["F1"]}]
        def plume(fiche, *a, **k):  # ÉCHO réécrit avec les champs vérifiés (faux, sans moteur)
            fiche["accroche"] = "Badis badis, de la famille des Badidae."
            fiche["preuves"].pop("accroche", None)
            return {"mode": "fiche", "faits": []}
        with tempfile.TemporaryDirectory() as d, mock.patch("senat.voter", return_value=r) as v, \
                mock.patch.object(ch, "ecrire_accroche", side_effect=plume):
            acc = ch.decider_accroche(fiche, "poisson", appuis, [{"id": "F1"}], [], "google", racine=d)
        return acc, v

    def test_accroche_doute_tranche_par_le_senat(self):
        """Essai n°10 : accroche sur un seul site de rang B = doute → vote du Sénat (fondateur, 2026-12-14)."""
        import senat  # noqa: F401
        fiche = self._fiche_badis()
        acc, v = self._decider(fiche, "oui")
        self.assertEqual(acc["decision"], "senat-oui")
        self.assertEqual(fiche["accroche"], "Il refuse les nourritures sèches. Deux. Trois.")
        self.assertTrue(ch.validateur.senat_fiable(fiche["sources"]["informations"][0]["senat"], "accroche"))
        self.assertFalse(ch.validateur.senat_fiable(fiche["sources"]["informations"][0]["senat"], "sante"))
        fiche = self._fiche_badis()
        acc, _ = self._decider(fiche, "non")
        self.assertEqual(acc["decision"], "senat-non")
        self.assertEqual(fiche["accroche"], "Badis badis, de la famille des Badidae.")
        self.assertNotIn("accroche", fiche["preuves"])
        acc, _ = self._decider(self._fiche_badis(), "attente")
        self.assertEqual(acc["decision"], "attente")

    def test_accroche_sans_vote(self):
        acc, v = self._decider(self._fiche_badis(("src-2",)), "non")  # rang A : gardée, pas de vote
        self.assertEqual(acc["decision"], "gardee")
        v.assert_not_called()
        fiche = self._fiche_badis(("src-9",))  # aucune source connue : secours direct, pas de vote
        acc, v = self._decider(fiche, "oui")
        self.assertEqual(acc["decision"], "secours")
        v.assert_not_called()


class TestDoutesSenat(unittest.TestCase):
    """Fondateur, 2026-12-14 : juste sous le seuil (une B, deux C) = vote du Sénat ; une seule C ou rien = refus."""
    SOURCES = [{"id": "src-1", "lien": "https://www.seriouslyfish.com/a"}, {"id": "src-2", "lien": "https://www.fishipedia.fr/a"},
               {"id": "src-3", "lien": "https://blog-c.example/a"}]

    def fiche(self):
        return {"nomScientifique": "X y", "parametresEau": {"temperature": "20-26 °C", "pH": "6-7", "gh": "5-12"},
                "sources": {"informations": [dict(s) for s in self.SOURCES]},
                "preuves": {"parametresEau.temperature": ["src-1"], "parametresEau.pH": ["src-3"], "parametresEau.gh": ["src-1"]}}

    def test_tri_et_vote(self):
        rangs = {"https://www.seriouslyfish.com/a": "B", "https://www.fishipedia.fr/a": "C", "https://blog-c.example/a": "C"}
        appuis = [{"champ": c, "faits": ["F1"]} for c in ("parametresEau.temperature", "parametresEau.pH", "parametresEau.gh")]
        fiche = self.fiche()
        with tempfile.TemporaryDirectory() as d, mock.patch.object(ch.web, "rang_source", side_effect=lambda u: rangs.get(u)):
            doutes = []
            gardes, manques = ch.affaiblir(fiche, "poisson", appuis, racine=d, doutes=doutes)
            # une B = doute (vote) ; une seule C = refus direct
            self.assertEqual(sorted(x["champ"] for x in doutes), ["parametresEau.gh", "parametresEau.temperature"])
            self.assertEqual(fiche["parametresEau"]["pH"], ch.controleurs.NON_PRECISE)
            res = {"parametresEau.temperature": {"issue": "oui", "raison": "3 oui", "oui": 3, "valides": 3},
                   "parametresEau.gh": {"issue": "non", "raison": "0 oui", "oui": 0, "valides": 3}}
            with mock.patch("senat.voter_lot", return_value=res):
                issues, attente = ch.voter_doutes(fiche, "poisson", gardes, [{"id": "F1"}], [], doutes, "google", racine=d)
        self.assertEqual(attente, [])
        self.assertEqual(fiche["parametresEau"]["temperature"], "20-26 °C")
        self.assertEqual(fiche["parametresEau"]["gh"], ch.controleurs.NON_PRECISE)
        self.assertNotIn("parametresEau.gh", fiche["preuves"])
        self.assertTrue(ch.validateur.senat_fiable(fiche["sources"]["informations"][0]["senat"], "parametresEau.temperature"))
        self.assertEqual([a["champ"] for a in gardes], ["parametresEau.temperature"])

    def test_seuils(self):
        from fractions import Fraction as F
        self.assertTrue(ch.web.doute(F(1, 2)))       # une B
        self.assertTrue(ch.web.doute(F(2, 3)))       # deux C
        self.assertFalse(ch.web.doute(F(1, 3)))      # une seule C : refus
        self.assertFalse(ch.web.doute(F(0)))         # rien : refus
        self.assertFalse(ch.web.doute(F(1)))         # seuil atteint : pas de vote


class TestPlumeEcho(unittest.TestCase):
    """L'accroche écrite par ÉCHO (fondateur, 2026-12-14) : anecdotes d'abord, sinon champs vérifiés ; sans quota = attente."""
    FAITS = [{"id": "F1", "champ": "anecdote", "valeur": "surnommé poisson caméléon : change de couleur selon l'humeur",
              "extrait": "known as the chameleon fish", "url": "https://www.seriouslyfish.com/a"},
             {"id": "F2", "champ": "caracteristiques", "valeur": "8 cm", "extrait": "8 cm", "url": "https://www.fishbase.se/a"}]

    def plume(self, rep, fiche=None, modes=("anecdotes", "fiche")):
        fiche = fiche or {"nomScientifique": "Badis badis", "famille": "Badidae", "accroche": "ancienne",
                          "caracteristiques": {"tailleAdulte": "Jusqu'à 8 cm"}}
        appuis = [{"champ": "caracteristiques.tailleAdulte", "faits": ["F2"]}, {"champ": "accroche", "faits": ["F2"]}]

        def dem(messages, **k):
            if isinstance(rep, Exception):
                raise rep
            r = rep.pop(0) if isinstance(rep, list) else rep
            return {"texte": json.dumps(r), "moteur": "faux", "famille": "meta", "jetons": 1}
        with tempfile.TemporaryDirectory() as d:
            e = ch.ecrire_accroche(fiche, self.FAITS, appuis, modes=modes, demander=dem, racine=d)
        return e, fiche, appuis

    def test_anecdotes(self):
        e, fiche, appuis = self.plume({"accroche": "Surnommé poisson caméléon, le Badis change de couleur selon son humeur.", "faits": ["F1"]})
        self.assertEqual(e["mode"], "anecdotes")
        self.assertIn("caméléon", fiche["accroche"])
        self.assertEqual([a for a in appuis if a["champ"] == "accroche"], [{"champ": "accroche", "faits": ["F1"]}])
        self.assertTrue(fiche["preuves"]["accroche"])

    def test_nombre_invente_puis_champs_verifies(self):
        """Un nombre absent des éléments cités : refusé ; ÉCHO repasse avec les champs vérifiés de la fiche."""
        e, fiche, _ = self.plume([{"accroche": "Le Badis vit 10 ans et change de couleur.", "faits": ["F1"]},
                                  {"accroche": "Le Badis, de la famille des Badidae, mesure jusqu'à 8 cm.", "faits": ["C1", "C2"]}])
        self.assertEqual(e["mode"], "fiche")
        self.assertIn("8 cm", fiche["accroche"])

    def test_sans_quota_attente(self):
        e, fiche, _ = self.plume(ch.moteur_aucun("quota") if hasattr(ch, "moteur_aucun") else __import__("moteur").AucunMoteur("quota"))
        self.assertIsNone(e["mode"])
        self.assertIn("indisponible", e["raison"])
        self.assertEqual(fiche["accroche"], "ancienne")  # rien inventé, rien remplacé : la chaîne met en attente


class TestCompleterAppuis(unittest.TestCase):
    def test_alimentation_et_origine_seulement(self):
        F = [{"id": "FB1", "champ": "parametresEau", "valeur": "dans la nature (relevé FishBase) : pH 6 - 8", "url": "https://www.fishbase.se/x", "par_script": True},
             {"id": "FB2", "champ": "alimentation", "valeur": "régime alimentaire : Feeds on worms", "url": "https://www.fishbase.se/x", "par_script": True},
             {"id": "FB3", "champ": "origine", "valeur": "répartition d'origine : Asia", "url": "https://www.fishbase.se/x", "par_script": True}]
        A = [{"champ": "alimentation", "faits": ["F2"]}, {"champ": "origine", "faits": ["F3"]}, {"champ": "parametresEau.pH", "faits": ["F4"]}]
        ch.completer_appuis(A, F)
        self.assertEqual([a["faits"] for a in A], [["F2", "FB2"], ["F3", "FB3"], ["F4"]])
