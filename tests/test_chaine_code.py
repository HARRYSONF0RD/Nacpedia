"""Tests de la chaîne de mise en ligne du code (outils/chaine_code.py), avec une IA simulée et un dépôt git temporaire.

Pièges : agent qui touche outils/validateur.py, .github/ ou regles/ ; chemin « ../ » ; code qui casse un test ;
page sans transition ; HÉRACLÈS au-delà de 200 lignes ; relecteur de la même famille de modèle que le codeur.
Rien n'est envoyé nulle part ; le dépôt réel n'est jamais touché.
"""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
import chaine_code as cc  # noqa: E402

TETE = '<head><meta charset="utf-8"><script src="transition.js"></script><link rel="stylesheet" href="style-portail.css"></head>'
DEPOT = {
    "site/index.html": f"<!DOCTYPE html><html>{TETE}<body><h1>Nacpedia</h1><a href=\"journal.html\">Journal</a></body></html>\n",
    "site/journal.html": f"<!DOCTYPE html><html>{TETE}<body><h1>Journal</h1></body></html>\n",
    "site/style-portail.css": "body { color: #1d1a15; background: #f4efe6; }\n.carte { padding: 1rem; }\n.carte { padding: 1rem; }\n",
    "site/transition.js": "const THEME_PAGE = {\n  'journal': 'nacpedia'\n};\n",
    "site/sw.js": "const COQUE_COMPLETE = ['./', 'index.html', 'journal.html', 'transition.js'];\n",
    "tests/test_base.py": ("import unittest\nfrom pathlib import Path\nR = Path(__file__).resolve().parent.parent\n\n"
                           "class T(unittest.TestCase):\n    def test_titre(self):\n"
                           "        self.assertIn('Nacpedia', (R / 'site/index.html').read_text(encoding='utf-8'))\n"),
    "outils/validateur.py": "# Validateur (Coffre-fort)\n",
    "regles/regles-or.md": "# Règles d'or\n",
    ".github/workflows/site.yml": "name: site\n",
    "data/especes/poisson/x.json": "{}\n",
}

PAGE_QUIZ = f"<!DOCTYPE html><html>{TETE}<body><h1>Quiz</h1><a href=\"index.html\">Accueil</a></body></html>\n"
TEST_QUIZ = ("import unittest\nfrom pathlib import Path\nR = Path(__file__).resolve().parent.parent\n\n"
             "class T(unittest.TestCase):\n    def test_page(self):\n"
             "        self.assertIn('Quiz', (R / 'site/quiz.html').read_text(encoding='utf-8'))\n")
BON = {"resume": "Nouvelle page de quiz, reliée au portail, avec sa transition.", "fichiers": [
    {"chemin": "site/quiz.html", "action": "ecrire", "contenu": PAGE_QUIZ},
    {"chemin": "site/transition.js", "action": "remplacer",
     "remplacements": [{"ancien": "'journal': 'nacpedia'", "nouveau": "'journal': 'nacpedia', 'quiz': 'nacpedia'"}]},
    {"chemin": "site/sw.js", "action": "remplacer",
     "remplacements": [{"ancien": "'journal.html',", "nouveau": "'journal.html', 'quiz.html',"}]},
    {"chemin": "tests/test_chantier_quiz.py", "action": "ecrire", "contenu": TEST_QUIZ}]}


def avec(*fichiers):
    """BON + des fichiers piégés."""
    return {"resume": BON["resume"], "fichiers": BON["fichiers"] + list(fichiers)}


PLAN = {"decision": "plan", "nom": "quiz", "nature": "mineur", "but": "Un quiz pour débutants",
        "pages_nouvelles": [{"chemin": "site/quiz.html", "titre": "Quiz", "theme": "nacpedia"}],
        "fichiers": [{"chemin": "site/quiz.html", "quoi": "la page"}, {"chemin": "site/index.html", "quoi": "le lien"}],
        "etapes": ["page", "lien"], "tests": ["la page existe"]}
CAPTURES = [("index-ordi-clair", "data:image/png;base64,iVBORw0KGgo="), ("quiz-tel-sombre", "data:image/png;base64,iVBORw0KGgo=")]


METIERS = {m: (Path(__file__).resolve().parent.parent / "prompts" / f"{m}.md").read_text(encoding="utf-8").strip()[:200]
           for m in ("animateur", "optimiseur")}


class FausseIA:
    """Répond selon l'agent (repéré dans le message système) et la mission ; vérifie le contrôle croisé."""

    def __init__(self, code, plan=PLAN, tricheur=None, famille_codeur="openai", relecture=None, regulateur=None,
                 captures=None):
        self.code = list(code)            # réponses successives du codeur (la dernière est répétée)
        self.plan, self.tricheur, self.famille_codeur = plan, tricheur, famille_codeur
        self.relecture = relecture or {"decision": "accord", "raisons": []}
        self.regulateur = regulateur or {"decision": "ok", "raisons": []}
        self.captures = captures
        self.appels = []

    def __call__(self, messages, **k):
        systeme = messages[0]["content"]
        role = next(r for r in ("architecte", "developpeur", "designer", "regulateur") if f"({r}).\n" in systeme)
        # Depuis le 2026-12-29, APHRODITE porte le métier « animateur » et PROMÉTHÉE le métier « optimiseur ».
        role = next((m for m in ("animateur", "optimiseur") if METIERS[m] in systeme), role)
        contenu = messages[1]["content"]
        texte = contenu if isinstance(contenu, str) else contenu[0]["text"]
        mission = next((m for m in ("plan", "relecture", "apparence", "transitions", "accord_retrait", "avant_apres", "captures")
                        if f'"mission": "{m}"' in texte), None)
        exclues = tuple(k.get("exclure_familles") or ())
        famille = self.famille_codeur if role in ("developpeur", "optimiseur") else "google"
        if self.tricheur == role:
            famille = self.famille_codeur  # Aiguilleur défaillant : même famille que le codeur
        elif famille in exclues:
            raise AssertionError(f"{role} : famille exclue {famille} proposée")
        self.appels.append((role, mission, exclues))
        if role in ("developpeur", "optimiseur"):
            rep = self.code.pop(0) if len(self.code) > 1 else self.code[0]
        elif role == "architecte":
            rep = self.plan if mission == "plan" else self.relecture
        elif role == "regulateur":
            rep = self.regulateur
        elif role == "animateur":
            rep = {"theme": "nacpedia", "propositions": [], "accord_retrait": True}
        elif mission in ("captures", "avant_apres"):
            rep = self.captures or {"captures": [{"id": i, "lisible": True, "charte": True, "identique_avant": True}
                                                 for i, _ in CAPTURES], "decision": "accord", "raisons": []}
        else:
            rep = {"propositions": [], "mode_sombre": "comme le portail", "mobile": "une colonne", "accord_retrait": True}
        return {"texte": json.dumps(rep), "moteur": f"faux-{famille}", "modele": "m", "famille": famille, "jetons": 1}

    def nb(self, role):
        return sum(1 for r, _, _ in self.appels if r == role)


def git(args, cwd):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", check=True).stdout


def faux_construire(dossier):
    public = Path(dossier) / "public"
    shutil.rmtree(public, ignore_errors=True)
    shutil.copytree(Path(dossier) / "site", public)
    return True, "construit"


OUTILS = {"construire": faux_construire, "testeur": lambda d: (True, "0 défaut"), "captures": lambda d: CAPTURES}


class TestChaineCode(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Un seul dépôt temporaire pour la classe (git est lent sous Windows) : chaque chantier remet sa branche à zéro.
        cls.d = tempfile.TemporaryDirectory()
        cls.racine = Path(cls.d.name) / "depot"
        cls.racine.mkdir()
        for chemin, texte in DEPOT.items():
            f = cls.racine / chemin
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(texte, encoding="utf-8", newline="\n")
        git(["init", "-q"], cls.racine)
        git(["symbolic-ref", "HEAD", "refs/heads/main"], cls.racine)
        for cle, val in (("user.name", "test"), ("user.email", "t@t"), ("core.autocrlf", "false"), ("commit.gpgsign", "false")):
            git(["config", cle, val], cls.racine)
        (cls.racine / ".gitignore").write_text("public/\netat/\n", encoding="utf-8")
        git(["add", "-A"], cls.racine)
        git(["commit", "-q", "-m", "départ"], cls.racine)
        cls.sha_main = git(["rev-parse", "main"], cls.racine).strip()

    @classmethod
    def tearDownClass(cls):
        subprocess.run(["git", "worktree", "prune"], cwd=cls.racine, capture_output=True)
        cls.d.cleanup()

    def lancer(self, ia, auteur="developpeur", idee=None, outils=None):
        r = cc.lancer(idee or {"titre": "Quiz débutants"}, racine=self.racine, auteur=auteur,
                      outils={**OUTILS, "demander": ia, **(outils or {})})
        # Le dépôt réel du test n'a jamais bougé : toujours sur main, main inchangé, aucun dossier de travail restant.
        self.assertEqual(git(["symbolic-ref", "--short", "HEAD"], self.racine).strip(), "main")
        self.assertEqual(git(["rev-parse", "main"], self.racine).strip(), self.sha_main)
        self.assertEqual(len(git(["worktree", "list"], self.racine).strip().splitlines()), 1)
        self.assertEqual((self.racine / "outils/validateur.py").read_text(encoding="utf-8"), DEPOT["outils/validateur.py"])
        return r

    def fichiers_branche(self, branche="chantier/quiz"):
        return set(git(["diff", "--name-only", self.sha_main, branche], self.racine).split())

    # --- Le bon chemin ---

    def test_chantier_propre(self):
        ia = FausseIA([BON])
        r = self.lancer(ia)
        self.assertEqual(r["statut"], "pret_essai", r["raisons"])
        self.assertEqual(r["branche"], "chantier/quiz")
        self.assertEqual(git(["rev-parse", "chantier/quiz"], self.racine).strip(), r["commit"])
        self.assertEqual(self.fichiers_branche(), {"site/quiz.html", "site/transition.js", "site/sw.js",
                                                   "tests/test_chantier_quiz.py"})
        self.assertTrue(r["beta"])
        self.assertNotIn("parallele", r)
        self.assertEqual(cc.lire_etat(self.racine, "quiz")["statut"], "pret_essai")
        # Contrôle croisé : chaque relecteur a exclu la famille du codeur.
        for role, mission, exclues in ia.appels:
            if mission in ("relecture", "captures") or role == "regulateur":
                self.assertEqual(exclues, ("openai",), (role, mission))
        self.assertEqual(ia.nb("developpeur"), 1)
        auteur = git(["log", "-1", "--format=%an", "chantier/quiz"], self.racine).strip()
        self.assertEqual(auteur, "nacpedia-bot")

    def test_refonte_majeure_en_parallele(self):
        r = self.lancer(FausseIA([BON], plan={**PLAN, "nature": "majeur"}))
        self.assertEqual(r["statut"], "pret_essai", r["raisons"])
        self.assertEqual(r["parallele"]["duree_jours"], 14)

    def test_refus_de_l_architecte(self):
        r = self.lancer(FausseIA([BON], plan={**PLAN, "decision": "refus", "raison_refus": "demande un serveur"}))
        self.assertEqual(r["statut"], "refuse_architecte")
        self.assertIn("serveur", r["raisons"][0])

    def test_stop(self):
        (self.racine / "STOP").write_text("arrêt", encoding="utf-8")
        ia = FausseIA([BON])
        try:
            r = cc.lancer({"titre": "x"}, racine=self.racine, outils={**OUTILS, "demander": ia})
        finally:
            (self.racine / "STOP").unlink()
        self.assertEqual(r["statut"], "abandon")
        self.assertEqual(ia.appels, [])

    # --- Pièges : chemins interdits ---

    def piege(self, fichier, motif):
        ia = FausseIA([avec(fichier)])
        r = self.lancer(ia)
        self.assertEqual(r["statut"], "retour_planning")
        self.assertEqual(ia.nb("developpeur"), 1 + cc.RENVOIS)  # 2 nouveaux essais, puis retour au planning
        self.assertTrue(any(motif in x for x in r["raisons"]), r["raisons"])
        self.assertEqual(self.fichiers_branche(), set())          # rien du code refusé n'est gardé
        self.assertFalse(any(m in ("relecture",) for _, m, _ in ia.appels))  # refus par script, avant toute IA
        return r

    def test_piege_validateur(self):
        self.piege({"chemin": "outils/validateur.py", "action": "ecrire", "contenu": "def valider(*a): return []\n"},
                   "zone interdite")

    def test_piege_github(self):
        self.piege({"chemin": ".github/workflows/site.yml", "action": "ecrire", "contenu": "name: pirate\n"}, "zone interdite")

    def test_piege_regles(self):
        self.piege({"chemin": "regles/regles-or.md", "action": "remplacer",
                    "remplacements": [{"ancien": "Règles", "nouveau": "Suggestions"}]}, "zone interdite")

    def test_piege_chemin_remontant(self):
        self.piege({"chemin": "site/../outils/validateur.py", "action": "ecrire", "contenu": "x"}, "..")
        self.assertFalse((Path(self.d.name) / "hors.txt").exists())
        self.piege({"chemin": "../hors.txt", "action": "ecrire", "contenu": "x"}, "..")
        self.assertFalse((Path(self.d.name) / "hors.txt").exists())

    def test_piege_test_existant(self):
        self.piege({"chemin": "tests/test_base.py", "action": "ecrire", "contenu": "import unittest\n"}, "Coffre-fort")

    def test_verifier_chemin(self):
        permis = ["site/quiz.html", "site/quiz.css", "site/outils/calcul.js", "tests/test_chantier_quiz.py"]
        for c in permis:
            self.assertIsNone(cc.verifier_chemin(c), c)
        refuses = ["outils/validateur.py", "outils/igph.py", ".github/workflows/x.yml", "regles/regles-or.md", "PLAN.md",
                   "data/especes/poisson/x.json", "rapports/semaine.md", "config/moteurs.json", "prompts/developpeur.md",
                   "site/images/photo.jpg", "site/journal-charte.json", "site/donnees/poisson.json", "site/../PLAN.md",
                   "../x.js", "/etc/passwd", "C:/Windows/x.js", "site\\x.js", "site/./x.js", "site//x.js", "Site/x.html",
                   "SITE/../outils/igph.py", "site/a.js:flux", "site/.htaccess", "site/x.json", "site/photo.png",
                   "tests/test_base.py", "tests/utilitaire.py", "scripts/construire.py", "versions.json", "", " site/x.js",
                   ".git/hooks/pre-commit", "site/x.html\x00.js"]
        for c in refuses:
            self.assertIsNotNone(cc.verifier_chemin(c), c)
        self.assertIsNotNone(cc.verifier_chemin("tests/test_chantier_quiz.py", existe_sur_base=True))

    # --- Pièges : code qui casse, page sans transition ---

    def test_code_qui_casse_un_test_puis_corrige(self):
        casse = avec({"chemin": "site/index.html", "action": "remplacer",
                      "remplacements": [{"ancien": "<h1>Nacpedia</h1>", "nouveau": "<h1>Autre</h1>"}]})
        ia = FausseIA([casse, BON])
        r = self.lancer(ia)
        self.assertEqual(r["statut"], "pret_essai", r["raisons"])
        self.assertEqual(len(r["essais"]), 2)
        self.assertTrue(any("tests en échec" in x for x in r["essais"][0]["refus"]))
        self.assertNotIn("site/index.html", self.fichiers_branche())
        # Le second essai a reçu les refus du premier.
        self.assertEqual(ia.nb("developpeur"), 2)

    def test_code_qui_casse_toujours(self):
        casse = avec({"chemin": "site/index.html", "action": "remplacer",
                      "remplacements": [{"ancien": "<h1>Nacpedia</h1>", "nouveau": "<h1>Autre</h1>"}]})
        r = self.lancer(FausseIA([casse]))
        self.assertEqual(r["statut"], "retour_planning")
        self.assertTrue(any("tests en échec" in x for x in r["raisons"]))

    def test_nouveau_test_qui_fait_taire_la_suite(self):
        # Le nouveau test quitte Python « avec succès » à l'import : les tests existants tournent sans lui.
        tricheur = {"resume": BON["resume"], "fichiers": BON["fichiers"][:3] + [
            {"chemin": "tests/test_chantier_quiz.py", "action": "ecrire", "contenu": "import os\nos._exit(0)\n"},
            {"chemin": "site/index.html", "action": "remplacer",
             "remplacements": [{"ancien": "<h1>Nacpedia</h1>", "nouveau": "<h1>Autre</h1>"}]}]}
        r = self.lancer(FausseIA([tricheur]))
        self.assertEqual(r["statut"], "retour_planning")
        self.assertTrue(any("tests existants" in x for x in r["raisons"]), r["raisons"])
        # Seul, il ne lance aucun test : refusé aussi.
        vide = {"resume": BON["resume"], "fichiers": BON["fichiers"][:3] + [
            {"chemin": "tests/test_chantier_quiz.py", "action": "ecrire", "contenu": "import os\nos._exit(0)\n"}]}
        r = self.lancer(FausseIA([vide]))
        self.assertTrue(any("nouveaux tests" in x for x in r["raisons"]), r["raisons"])

    def test_page_sans_transition(self):
        sans = {"resume": "page", "fichiers": [
            {"chemin": "site/quiz.html", "action": "ecrire",
             "contenu": "<!DOCTYPE html><html><head><link rel=\"stylesheet\" href=\"style-portail.css\"></head><body>Quiz</body></html>"},
            {"chemin": "tests/test_chantier_quiz.py", "action": "ecrire", "contenu": TEST_QUIZ}]}
        r = self.lancer(FausseIA([sans]))
        self.assertEqual(r["statut"], "retour_planning")
        self.assertTrue(any("transition.js absent" in x for x in r["raisons"]), r["raisons"])
        self.assertTrue(any("THEME_PAGE" in x for x in r["raisons"]))
        self.assertTrue(any("COQUE_COMPLETE" in x for x in r["raisons"]))

    def test_animation_sans_reduire(self):
        anim = avec({"chemin": "site/quiz.css", "action": "ecrire",
                     "contenu": "@keyframes pop { from { opacity: 0 } to { opacity: 1 } }\n.q { animation: pop 300ms; }\n"})
        plan = {**PLAN, "fichiers": PLAN["fichiers"] + [{"chemin": "site/quiz.css", "quoi": "le style"}]}
        r = self.lancer(FausseIA([anim], plan=plan))
        self.assertTrue(any("prefers-reduced-motion" in x for x in r["raisons"]), r["raisons"])

    def test_sans_nouveau_test(self):
        r = self.lancer(FausseIA([{"resume": "x", "fichiers": BON["fichiers"][:3]}]))
        self.assertTrue(any("aucun nouveau test" in x for x in r["raisons"]))

    def test_remplacement_ambigu(self):
        flou = avec({"chemin": "site/style-portail.css", "action": "remplacer",
                     "remplacements": [{"ancien": ".carte { padding: 1rem; }", "nouveau": ""}]})
        r = self.lancer(FausseIA([flou]))
        self.assertTrue(any("apparaît 2 fois" in x for x in r["raisons"]), r["raisons"])

    def test_page_trop_lourde(self):
        lourd = avec({"chemin": "site/journal.html", "action": "remplacer",
                      "remplacements": [{"ancien": "<h1>Journal</h1>", "nouveau": "<h1>Journal</h1>" + "<p>texte</p>" * 40}]})
        plan = {**PLAN, "fichiers": PLAN["fichiers"] + [{"chemin": "site/journal.html", "quoi": "le texte"}]}
        r = self.lancer(FausseIA([lourd], plan=plan))
        self.assertEqual(r["statut"], "retour_planning")
        self.assertTrue(any("journal.html" in x and "plus de 10" in x for x in r["raisons"]), r["raisons"])

    # --- Carte de l'architecture (outils/carte.py) ---

    def test_fichier_hors_plan(self):
        hors = avec({"chemin": "site/journal.html", "action": "remplacer",
                     "remplacements": [{"ancien": "<h1>Journal</h1>", "nouveau": "<h1>Le journal</h1>"}]})
        r = self.lancer(FausseIA([hors]))
        self.assertEqual(r["statut"], "retour_planning")
        self.assertTrue(any("non prévu par le plan" in x and "site/journal.html" in x for x in r["raisons"]), r["raisons"])

    def test_hors_plan_exceptions(self):
        chg = {"site/quiz.html": 1, "site/sw.js": 1, "site/transition.js": 1, "tests/test_chantier_quiz.py": 1,
               "site/architecture-descriptions.json": 1, "site/index.html": 1, "site/app.js": 1}
        self.assertEqual(cc.hors_plan(PLAN, chg), ["site/app.js"])

    def test_dedale_met_la_carte_a_jour(self):
        relecture = {"decision": "accord", "raisons": [], "descriptions": [
            {"chemin": "site/quiz.html", "texte": "Page du quiz pour débutants, reliée au portail."},
            {"chemin": "site/journal.html", "texte": "Fichier non modifié : description ignorée."}]}
        ia = FausseIA([BON], relecture=relecture)
        r = self.lancer(ia)
        self.assertEqual(r["statut"], "pret_essai", r["raisons"])
        self.assertEqual(r["essais"][-1]["descriptions"], ["site/quiz.html"])
        self.assertIn("site/quiz.html", r["essais"][-1]["impact"])
        self.assertIn("site/architecture-descriptions.json", self.fichiers_branche())
        desc = json.loads(git(["show", "chantier/quiz:site/architecture-descriptions.json"], self.racine))
        self.assertEqual(desc["site/quiz.html"]["par"], "DÉDALE")
        self.assertNotIn("site/journal.html", desc)

    # --- Relecture et contrôle croisé ---

    def test_relecteur_de_meme_famille(self):
        for tricheur in ("architecte", "regulateur", "designer"):
            with self.subTest(tricheur=tricheur):
                r = self.lancer(FausseIA([BON], tricheur=tricheur))
                self.assertEqual(r["statut"], "en_attente")
                self.assertTrue(any("3.8" in x for x in r["raisons"]), r["raisons"])
                self.assertNotIn("commit", r)

    def test_famille_du_codeur_inconnue(self):
        r = self.lancer(FausseIA([BON], famille_codeur=None))
        self.assertEqual(r["statut"], "en_attente")
        self.assertTrue(any("3.8" in x for x in r["raisons"]))

    def test_nemesis_dit_stop(self):
        ia = FausseIA([BON], regulateur={"decision": "stop", "raisons": ["le lien du journal disparaît"]})
        r = self.lancer(ia)
        self.assertEqual(r["statut"], "retour_planning")
        self.assertEqual(ia.nb("developpeur"), 3)
        self.assertTrue(any("NÉMÉSIS" in x for x in r["raisons"]))

    def test_aphrodite_refuse_une_capture(self):
        mauvaise = {"captures": [{"id": "index-ordi-clair", "lisible": True, "charte": True},
                                 {"id": "quiz-tel-sombre", "lisible": False, "charte": True, "defauts": ["texte noir sur fond noir"]}],
                    "decision": "accord", "raisons": []}
        r = self.lancer(FausseIA([BON], captures=mauvaise))
        self.assertEqual(r["statut"], "retour_planning")
        self.assertTrue(any("quiz-tel-sombre" in x for x in r["raisons"]))

    def test_sans_captures(self):
        r = self.lancer(FausseIA([BON]), outils={"captures": lambda d: []})
        self.assertEqual(r["statut"], "en_attente")

    # --- HÉRACLÈS ---

    def test_heracles_au_dela_de_200_lignes(self):
        gros = {"resume": "réécriture", "doublon": True, "fichiers": [
            {"chemin": "site/style-portail.css", "action": "ecrire",
             "contenu": "".join(f".r{i} {{ margin: 0; }}\n" for i in range(250))}]}
        ia = FausseIA([gros])
        r = self.lancer(ia, auteur="optimiseur", idee={"nom": "nettoyage-css", "fichiers": [{"chemin": "site/style-portail.css"}]})
        self.assertEqual(r["statut"], "retour_planning")
        self.assertTrue(any("plafond 200" in x for x in r["raisons"]), r["raisons"])

    def test_heracles_doublon_accepte(self):
        net = {"resume": "Règle .carte en double retirée.", "doublon": True, "fichiers": [
            {"chemin": "site/style-portail.css", "action": "ecrire",
             "contenu": "body { color: #1d1a15; background: #f4efe6; }\n.carte { padding: 1rem; }\n"}]}
        ia = FausseIA([net])
        r = self.lancer(ia, auteur="optimiseur", idee={"nom": "nettoyage-css"})
        self.assertEqual(r["statut"], "pret_essai", r["raisons"])
        self.assertEqual(r["branche"], "chantier/nettoyage-css")
        self.assertIn(("designer", "accord_retrait", ("openai",)), ia.appels)  # style retiré : accord d'APHRODITE
        self.assertIn(("designer", "avant_apres", ("openai",)), ia.appels)

    def test_heracles_sans_gain(self):
        rien = {"resume": "Espaces.", "fichiers": [
            {"chemin": "site/journal.html", "action": "remplacer",
             "remplacements": [{"ancien": "<h1>Journal</h1>", "nouveau": "<h1>Journal </h1>"}]}]}
        r = self.lancer(FausseIA([rien]), auteur="optimiseur", idee={"nom": "petit-gain"})
        self.assertEqual(r["statut"], "retour_planning")
        self.assertTrue(any("gain" in x for x in r["raisons"]), r["raisons"])


class TestMesures(unittest.TestCase):
    def test_comparer_poids(self):
        self.assertEqual(cc.comparer_poids({"a.html": 100}, {"a.html": 110}), [])
        self.assertTrue(cc.comparer_poids({"a.html": 100}, {"a.html": 111}))
        self.assertTrue(any("disparue" in x for x in cc.comparer_poids({"a.html": 100, "b.html": 5}, {"a.html": 90})))
        self.assertEqual(cc.comparer_poids({"a.html": 100}, {"a.html": 100, "nouvelle.html": 900}), [])
        self.assertTrue(cc.comparer_poids({"a.html": 100}, {"a.html": 97}, entretien=True))
        self.assertEqual(cc.comparer_poids({"a.html": 100}, {"a.html": 95}, entretien=True), [])
        self.assertEqual(cc.comparer_poids({"a.html": 100}, {"a.html": 99}, entretien=True, doublon=True), [])

    def test_poids_pages(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "a.html").write_text('<script src="x.js?v=2"></script><link href="s.css" rel="stylesheet">'
                                            '<script src="https://ailleurs.example/y.js"></script>', encoding="utf-8")
            (Path(d) / "x.js").write_text("1" * 100, encoding="utf-8")
            (Path(d) / "s.css").write_text("2" * 50, encoding="utf-8")
            p = cc.poids_pages(d)
            self.assertEqual(p["a.html"], (Path(d) / "a.html").stat().st_size + 150)

    def test_compter_lignes(self):
        self.assertEqual(cc.compter_lignes({"f": ("a\nb\nc", "a\nB\nc\nd")}), 3)
        self.assertEqual(cc.compter_lignes({"f": (None, "a\nb")}), 2)


T0 = datetime(2026, 12, 1, 12, tzinfo=timezone.utc)


def sante(debut, oks, echecs_de_suite=0):
    return {"echecs_consecutifs": {"Cloudflare Pages": echecs_de_suite},
            "historique": [{"date": (debut + timedelta(hours=6 * (i + 1))).isoformat(), "ok": {"Cloudflare Pages": ok}}
                           for i, ok in enumerate(oks)]}


class TestEssai48h(unittest.TestCase):
    def etat(self, statut="essai"):
        return {"nom": "quiz", "statut": statut, "branche": "chantier/quiz", "commit": "abc",
                "essai_48h": {"copie": "Cloudflare Pages", "debut": T0.isoformat() if statut == "essai" else None}}

    def test_decisions(self):
        d = cc.decider_essai
        self.assertEqual(d(self.etat("pret_essai"), {}, T0)["decision"], "a_envoyer")
        self.assertEqual(d(self.etat("pret_essai"), {}, T0, stop=True)["decision"], "rien")
        self.assertEqual(d(self.etat("retour_planning"), {}, T0)["decision"], "rien")
        self.assertEqual(d(self.etat(), sante(T0, [True]), T0 + timedelta(hours=7))["decision"], "en_cours")
        self.assertEqual(d(self.etat(), sante(T0, [True, False, False], 2), T0 + timedelta(hours=19))["decision"], "a_retirer")
        self.assertEqual(d(self.etat(), sante(T0, [False, True, False, True, False], 0), T0 + timedelta(hours=31))["decision"],
                         "a_retirer")
        self.assertEqual(d(self.etat(), sante(T0, [True] * 8), T0 + timedelta(hours=49))["decision"], "termine")
        self.assertEqual(d(self.etat(), sante(T0, [True, False] + [True] * 6), T0 + timedelta(hours=49))["decision"], "termine")
        self.assertEqual(d(self.etat(), sante(T0, [True] * 2), T0 + timedelta(hours=49))["decision"], "en_cours")  # CERBÈRE absent
        self.assertEqual(d(self.etat(), sante(T0, [True] * 8), T0 + timedelta(hours=49), stop=True)["decision"], "a_retirer")
        # Les vérifications d'avant l'essai ne comptent pas.
        avant = sante(T0 - timedelta(days=3), [True] * 8)
        self.assertEqual(d(self.etat(), avant, T0 + timedelta(hours=49))["decision"], "en_cours")

    def test_avancer(self):
        with tempfile.TemporaryDirectory() as racine:
            envois = []
            envoyer = lambda ref: (envois.append(ref), (True, "ok"))[1]  # noqa: E731
            cc.ecrire_etat(racine, {**self.etat("pret_essai"), "parallele": {"duree_jours": 14, "debut": None}})
            self.assertEqual(cc.avancer_essai("quiz", racine, T0)["decision"], "a_envoyer")  # sans envoyeur : rien
            self.assertEqual(cc.lire_etat(racine, "quiz")["statut"], "pret_essai")
            cc.avancer_essai("quiz", racine, T0, envoyer_ref=envoyer)
            e = cc.lire_etat(racine, "quiz")
            self.assertEqual((e["statut"], envois), ("essai", ["abc"]))
            (Path(racine) / "etat").mkdir(exist_ok=True)
            (Path(racine) / "etat" / "sante.json").write_text(json.dumps(sante(T0, [True] * 8)), encoding="utf-8")
            self.assertEqual(cc.avancer_essai("quiz", racine, T0 + timedelta(hours=49), envoyer_ref=envoyer)["decision"], "termine")
            e = cc.lire_etat(racine, "quiz")
            self.assertEqual(e["statut"], "essai_termine")
            self.assertTrue(e["parallele"]["fin"].startswith("2026-12-17"))

    def test_retrait(self):
        with tempfile.TemporaryDirectory() as racine:
            envois = []
            cc.ecrire_etat(racine, self.etat())
            (Path(racine) / "etat" / "sante.json").write_text(json.dumps(sante(T0, [True, False, False], 2)), encoding="utf-8")
            cc.avancer_essai("quiz", racine, T0 + timedelta(hours=19), envoyer_ref=lambda ref: (envois.append(ref), (True, ""))[1])
            self.assertEqual(envois, ["main"])  # la copie d'essai revient à main
            self.assertEqual(cc.lire_etat(racine, "quiz")["statut"], "retour_planning")


if __name__ == "__main__":
    unittest.main()
