"""La chaîne de mise en ligne du code (PLAN.md section 5, « Coder une nouvelle section » et « Entretien du code »).

  idée retenue → DÉDALE (plan technique) → APHRODITE (apparence, puis transitions et animations)
  → PROMÉTHÉE (code : fichiers complets ou remplacements) — ou son métier d'entretien (200 lignes au plus)
  → appliqué PAR SCRIPT sur une branche locale chantier/<nom> (dans un dossier de travail git séparé : jamais main,
    jamais le dossier de travail principal)
  → contrôles par script, qu'aucune IA ne peut convaincre :
      chemins (Coffre-fort igph.PROTEGES, .github/, fiches, sources, photos, règles, rapports refusés ; seulement site/
      et de NOUVEAUX tests tests/test_chantier_*.py) ; plafond de lignes ; charte § 6 bis (transition.js dans <head>,
      page ajoutée à THEME_PAGE et à COQUE_COMPLETE, mode sombre, « réduire les animations ») ; tous les tests ;
      construction (scripts/construire.py) ; Testeur (outils/testeur.mjs) ; poids des pages (≤ +10 %, aucune page
      disparue ; entretien : gain ≥ 5 % sauf vrai doublon)
  → relecture DÉDALE (structure) + NÉMÉSIS (rien d'existant cassé ni retiré) ; un refus renvoie au codeur :
    2 nouveaux essais, puis le chantier revient au planning
  → APHRODITE juge les captures (moteur vision)
  → état « prêt pour l'essai » : 48 h sur la copie Cloudflare Pages, surveillée par CERBÈRE (decider_essai)
  → la mise en ligne réelle reste au Publieur (IRIS), avec retour arrière automatique (MNÉMOSYNE).

Contrôle croisé (règle 3.8) : les relecteurs (DÉDALE, NÉMÉSIS, APHRODITE) n'utilisent jamais la famille de modèle du
codeur ; la famille réellement utilisée est revérifiée par script après chaque réponse.
Refonte MAJEUR : marquée « en parallèle 2 semaines » dans l'état (lien « essayer la nouvelle version »).
STOP actif = rien ne démarre. Chaque étape est notée par le Greffier. État : etat/chantiers/<nom>.json.

  python outils/chaine_code.py lancer <idee.json> [--optimiseur] [--base main]
  python outils/chaine_code.py decider <nom>          décision de l'essai 48 h (aucune action)
  python outils/chaine_code.py essai <nom> [--envoyer]  applique la décision (--envoyer = envoi réel sur Cloudflare)
"""
import base64
import difflib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "outils"))
import carte  # noqa: E402
import igph  # noqa: E402
from agent import Agent, ErreurAgent  # noqa: E402

ETATS = "etat/chantiers"
PREFIXE_BRANCHE = "chantier/"
ROBOT = ("nacpedia-bot", "nacpedia-bot@users.noreply.github.com")
RENVOIS = 2                      # un refus renvoie au codeur : 2 nouveaux essais, puis retour au planning
LIGNES_MAX = {"developpeur": 600, "optimiseur": 200}
OCTETS_MAX_FICHIER = 200_000
HAUSSE_POIDS_MAX = 0.10          # poids d'une page : pas plus de 10 % de plus
GAIN_MIN_ENTRETIEN = 0.05        # entretien : gain ≥ 5 % sauf vrai doublon
THEMES = ["aquariophilie", "terrariophilie", "mammiferes", "oiseaux", "nacpedia"]
EXT_SITE = (".html", ".css", ".js")
TEST_NOUVEAU = re.compile(r"^tests/test_chantier_[a-z0-9_]+\.py$")
CHEMIN_SUR = re.compile(r"^[a-z0-9._/-]+$")
INTERDITS = (".git/", ".github/", "data/", "regles/", "reference/", "rapports/", "config/", "etat/", "notes/",
             "prompts/", "outils/", "scripts/", "archives/", "site/images/", "site/donnees/", "site/photos/",
             "site/vignettes/", "public/", "images/")
FICHIERS_INTERDITS = ("site/journal-charte.json", "versions.json")
# Fichiers qu'un chantier peut toucher sans les déclarer dans le plan (déclaration d'une page, tests du chantier,
# descriptions de la carte écrites par DÉDALE après accord).
HORS_PLAN = ("site/transition.js", "site/sw.js", carte.DESCRIPTIONS)
ANIMATION = re.compile(r"@keyframes|\banimation\s*:|\.animate\s*\(|requestAnimationFrame|\btransition\s*:", re.I)
REDUIRE = re.compile(r"prefers-reduced-motion")

# Essai 48 h sur la copie de secours (config/miroirs.json, surveillée par CERBÈRE).
COPIE_ESSAI = "Cloudflare Pages"
PROJET_CLOUDFLARE = "nacpedia"
DUREE_ESSAI = timedelta(hours=48)
VERIFS_MIN = 6                   # CERBÈRE passe toutes les 6 h : au moins 6 vérifications pendant l'essai
ECHECS_RETRAIT = 2               # 2 échecs de suite = retrait
ECHECS_TOTAL_RETRAIT = 3         # ou 3 échecs en tout pendant l'essai
DUREE_PARALLELE = timedelta(days=14)

# --- Les agents ------------------------------------------------------------------------------------

TEXTE = {"type": "string", "minLength": 1}
LISTE = {"type": "array", "items": TEXTE}
FICHIER_SITE = {"type": "string", "pattern": r"^(site/|tests/)"}

ARCHITECTE_PLAN = Agent("architecte", "DÉDALE", {
    "type": "object", "required": ["decision", "nom", "nature", "but", "fichiers", "etapes", "tests"],
    "additionalProperties": False,
    "properties": {
        "decision": {"enum": ["plan", "refus"]},
        "nom": {"type": "string", "pattern": r"^[a-z0-9][a-z0-9-]{2,39}$"},
        "nature": {"enum": ["majeur", "mineur", "correctif"]},
        "but": TEXTE,
        "pages_nouvelles": {"type": "array", "maxItems": 3, "items": {
            "type": "object", "required": ["chemin", "titre", "theme"],
            "properties": {"chemin": {"type": "string", "pattern": r"^site/[a-z0-9-]+\.html$"}, "titre": TEXTE,
                           "theme": {"enum": THEMES}}}},
        "fichiers": {"type": "array", "maxItems": 15, "items": {
            "type": "object", "required": ["chemin", "quoi"], "properties": {"chemin": FICHIER_SITE, "quoi": TEXTE}}},
        "etapes": {"type": "array", "minItems": 1, "maxItems": 12, "items": TEXTE},
        "tests": {"type": "array", "items": TEXTE},
        "risques": LISTE,
        "raison_refus": {"type": "string"}}}, critique=True, max_jetons=3000)

RELECTURE = {
    "type": "object", "required": ["decision", "raisons"], "additionalProperties": False,
    "properties": {"decision": {"enum": ["accord", "refus"]}, "raisons": {"type": "array", "items": TEXTE},
                   "corrections": LISTE,
                   # Carte de l'architecture : DÉDALE décrit chaque fichier du site modifié ou créé (site/architecture.html).
                   "descriptions": {"type": "array", "maxItems": 15, "items": {
                       "type": "object", "required": ["chemin", "texte"], "additionalProperties": False,
                       "properties": {"chemin": {"type": "string", "pattern": r"^site/[a-z0-9_-]+\.(html|js|css)$"},
                                      "texte": {"type": "string", "minLength": 10, "maxLength": 400}}}}}}
ARCHITECTE_RELECTURE = Agent("architecte", "DÉDALE", RELECTURE, critique=True, max_jetons=2000)

REGULATEUR = Agent("regulateur", "NÉMÉSIS", {
    "type": "object", "required": ["decision", "raisons"], "additionalProperties": False,
    "properties": {"decision": {"enum": ["ok", "stop"]}, "raisons": {"type": "array", "items": TEXTE},
                   "retraits": LISTE}}, critique=True, max_jetons=1500)

DESIGNER = Agent("designer", "APHRODITE", {
    "type": "object", "required": ["propositions", "mode_sombre", "mobile"], "additionalProperties": False,
    "properties": {
        "propositions": {"type": "array", "maxItems": 15, "items": {
            "type": "object", "required": ["fichier", "detail"], "properties": {"fichier": TEXTE, "detail": TEXTE}}},
        "accent": {"type": ["string", "null"], "pattern": r"^#[0-9a-fA-F]{6}$"},
        "mode_sombre": TEXTE, "mobile": TEXTE,
        "accord_retrait": {"type": "boolean"}, "raisons": LISTE}}, max_jetons=2000)

DESIGNER_CAPTURES = Agent("designer", "APHRODITE", {
    "type": "object", "required": ["captures", "decision", "raisons"], "additionalProperties": False,
    "properties": {
        "captures": {"type": "array", "items": {
            "type": "object", "required": ["id", "lisible", "charte"],
            "properties": {"id": TEXTE, "lisible": {"type": "boolean"}, "charte": {"type": "boolean"},
                           "identique_avant": {"type": "boolean"}, "defauts": LISTE}}},
        "decision": {"enum": ["accord", "refus"]}, "raisons": {"type": "array", "items": TEXTE}}}, max_jetons=2500)

ANIMATEUR = Agent("designer", "APHRODITE", metier="animateur", schema={
    "type": "object", "required": ["theme", "propositions"], "additionalProperties": False,
    "properties": {
        "theme": {"enum": THEMES},
        "propositions": {"type": "array", "maxItems": 10, "items": {
            "type": "object", "required": ["fichier", "detail"], "properties": {"fichier": TEXTE, "detail": TEXTE}}},
        "lentes": LISTE, "accord_retrait": {"type": "boolean"}, "raisons": LISTE}}, max_jetons=1500)

CODE = {
    "type": "object", "required": ["fichiers", "resume"], "additionalProperties": False,
    "properties": {
        "fichiers": {"type": "array", "minItems": 1, "maxItems": 20, "items": {
            "type": "object", "required": ["chemin", "action"],
            "properties": {"chemin": TEXTE, "action": {"enum": ["ecrire", "remplacer"]},
                           "contenu": {"type": "string", "maxLength": OCTETS_MAX_FICHIER},
                           "remplacements": {"type": "array", "maxItems": 40, "items": {
                               "type": "object", "required": ["ancien", "nouveau"],
                               "properties": {"ancien": TEXTE, "nouveau": {"type": "string"}}}}}}},
        "resume": TEXTE, "doublon": {"type": "boolean"}, "gain_attendu": {"type": "string"}}}
DEVELOPPEUR = Agent("developpeur", "PROMÉTHÉE", CODE, max_jetons=12000)
OPTIMISEUR = Agent("developpeur", "PROMÉTHÉE", CODE, max_jetons=6000, metier="optimiseur")


# --- Chemins (script) -----------------------------------------------------------------------------

def verifier_chemin(chemin, existe_sur_base=False):
    """Motif du refus, ou None si le chemin est permis aux agents codeurs.
    Permis : site/*.html|css|js (hors photos, données, journal de la charte) et un NOUVEAU tests/test_chantier_*.py."""
    c = str(chemin or "")
    if not c or "\x00" in c or "\\" in c or ":" in c or c.startswith("/") or c != c.strip():
        return f"chemin invalide : « {c} »"
    morceaux = c.split("/")
    if any(m in ("", ".", "..") for m in morceaux):
        return f"chemin avec « .. », « . » ou « // » refusé : {c}"
    if not CHEMIN_SUR.match(c):
        return f"chemin avec majuscules, espaces ou caractères spéciaux refusé : {c}"
    if c.startswith(INTERDITS) or c in FICHIERS_INTERDITS or morceaux[-1].startswith("."):
        return f"zone interdite aux agents codeurs : {c}"
    if TEST_NOUVEAU.match(c):
        return f"un test existant ne se modifie pas : {c}" if existe_sur_base else None
    if igph.protege(c):
        return f"fichier du Coffre-fort : {c}"
    if not c.startswith("site/"):
        return f"hors de site/ et des nouveaux tests : {c}"
    if not c.endswith(EXT_SITE):
        return f"type de fichier refusé (seulement {', '.join(EXT_SITE)}) : {c}"
    return None


def dans_dossier(dossier, chemin):
    """Le fichier résolu (liens symboliques compris) reste dans le dossier de travail."""
    d = Path(dossier).resolve()
    try:
        (d / chemin).resolve().relative_to(d)
        return True
    except ValueError:
        return False


# --- Git (dossier de travail séparé, branche chantier/<nom>) ----------------------------------------

def _git(args, cwd, verifier=True):
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8")
    if verifier and r.returncode:
        raise RuntimeError(f"git {' '.join(args)} : {r.stderr.strip()[:300]}")
    return r.stdout


def nom_branche(nom):
    if not re.match(r"^[a-z0-9][a-z0-9-]{2,39}$", nom or ""):
        raise ValueError(f"nom de chantier invalide : {nom!r}")
    return PREFIXE_BRANCHE + nom


def ouvrir_chantier(racine, nom, base="main"):
    """Crée (ou remet à zéro) la branche chantier/<nom> sur <base>, dans un dossier de travail séparé.
    Le dossier de travail principal ne change jamais de branche. Renvoie (dossier, sha de la base)."""
    branche = nom_branche(nom)
    sha_base = _git(["rev-parse", "--verify", f"{base}^{{commit}}"], racine).strip()
    dossier = Path(tempfile.mkdtemp(prefix=f"chantier-{nom}-"))
    shutil.rmtree(dossier)  # git worktree veut créer le dossier lui-même
    _git(["worktree", "add", "--force", "-B", branche, str(dossier), sha_base], racine)
    return dossier, sha_base


def fermer_chantier(racine, dossier):
    _git(["worktree", "remove", "--force", str(dossier)], racine, verifier=False)
    _git(["worktree", "prune"], racine, verifier=False)
    shutil.rmtree(dossier, ignore_errors=True)


def remettre_a_zero(dossier, sha_base):
    _git(["reset", "--hard", sha_base], dossier)
    _git(["clean", "-fdq"], dossier)


def contenu_base(dossier, sha_base, chemin, suivis=None):
    """Texte du fichier sur la base (None s'il n'y existe pas). suivis = fichiers suivis par git sur la base :
    le dossier de travail vient d'être remis à la base, on lit donc le disque (un appel git de moins par fichier)."""
    if suivis is not None:
        p = Path(dossier) / chemin
        return p.read_text(encoding="utf-8", errors="replace") if chemin in suivis and p.is_file() else None
    r = subprocess.run(["git", "show", f"{sha_base}:{chemin}"], cwd=dossier, capture_output=True)
    return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else None


def fichiers_suivis(dossier, sha_base):
    return set(_git(["ls-tree", "-r", "--name-only", sha_base], dossier).splitlines())


# --- Application de la proposition (script) --------------------------------------------------------

def appliquer(dossier, sha_base, proposition, auteur="developpeur"):
    """Écrit la proposition dans le dossier de travail. Renvoie (refus, changements) ;
    changements = {chemin: (ancien texte ou None, nouveau texte)}. Rien n'est écrit si un chemin est refusé."""
    refus, changements = [], {}
    suivis = fichiers_suivis(dossier, sha_base)
    for f in proposition["fichiers"]:
        c = f["chemin"]
        avant = contenu_base(dossier, sha_base, c, suivis) if not verifier_chemin(c) or TEST_NOUVEAU.match(c) \
            else (None if c not in suivis else "")
        motif = verifier_chemin(c, existe_sur_base=avant is not None)
        if not motif and not dans_dossier(dossier, c):
            motif = f"chemin qui sort du dépôt : {c}"
        if motif:
            refus.append(motif)
            continue
        actuel = changements[c][1] if c in changements else avant
        if f["action"] == "ecrire":
            if "contenu" not in f:
                refus.append(f"{c} : « ecrire » sans contenu")
                continue
            nouveau = f["contenu"]
        else:
            if actuel is None:
                refus.append(f"{c} : remplacement dans un fichier qui n'existe pas")
                continue
            nouveau = actuel
            for r in f.get("remplacements") or []:
                n = nouveau.count(r["ancien"])
                if n != 1:
                    refus.append(f"{c} : le texte à remplacer apparaît {n} fois (il faut exactement 1) : "
                                 f"« {r['ancien'][:60]} »")
                    break
                nouveau = nouveau.replace(r["ancien"], r["nouveau"])
        if len(nouveau.encode("utf-8")) > OCTETS_MAX_FICHIER:
            refus.append(f"{c} : fichier trop gros")
            continue
        changements[c] = (avant, nouveau)
    if auteur == "developpeur" and not refus and not any(TEST_NOUVEAU.match(c) for c in changements):
        refus.append("aucun nouveau test (tests/test_chantier_<nom>.py) pour ce qui est ajouté")
    if refus:
        return refus, {}
    for c, (_, nouveau) in changements.items():
        p = Path(dossier) / c
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(nouveau, encoding="utf-8", newline="\n")
    return [], changements


def compter_lignes(changements):
    """Lignes ajoutées + retirées (comme git diff --numstat)."""
    total = 0
    for avant, apres in changements.values():
        for l in difflib.unified_diff((avant or "").splitlines(), apres.splitlines(), lineterm="", n=0):
            if l[:1] in "+-" and not l.startswith(("+++", "---")):
                total += 1
    return total


def lignes_retirees(changements):
    return [l[1:] for avant, apres in changements.values()
            for l in difflib.unified_diff((avant or "").splitlines(), apres.splitlines(), lineterm="", n=0)
            if l.startswith("-") and not l.startswith("---")]


def valider_commit(dossier, sha_base):
    """Défense en profondeur : chaque fichier changé par le commit (vu par git) est permis."""
    refus = []
    for ligne in _git(["diff", "--name-status", "--no-renames", sha_base, "HEAD"], dossier).splitlines():
        etat, chemin = ligne.split("\t", 1)
        if etat == "D":
            refus.append(f"fichier supprimé : {chemin} (rien d'existant n'est retiré)")
        elif etat != "A" or not TEST_NOUVEAU.match(chemin):
            motif = verifier_chemin(chemin, existe_sur_base=etat != "A")
            if motif:
                refus.append(motif)
    return refus


def committer(dossier, changements, message):
    _git(["add", "--", *changements], dossier)
    _git(["-c", f"user.name={ROBOT[0]}", "-c", f"user.email={ROBOT[1]}", "commit", "-q", "--no-verify", "-m", message],
         dossier)
    return _git(["rev-parse", "HEAD"], dossier).strip()


# --- Charte graphique et transitions (§ 6 bis), par script ------------------------------------------

def _cles_theme_page(texte):
    m = re.search(r"THEME_PAGE\s*=\s*\{(.*?)\}", texte or "", re.S)
    return set(re.findall(r"['\"]([a-z0-9-]+)['\"]\s*:", m.group(1))) if m else set()


def _coque(texte):
    m = re.search(r"COQUE_COMPLETE\s*=\s*\[(.*?)\]", texte or "", re.S)
    return set(re.findall(r"['\"]([^'\"]+)['\"]", m.group(1))) if m else set()


def controler_charte(dossier, changements):
    """Toute page nouvelle ou modifiée : transition.js dans <head>, mode sombre ; toute nouvelle page dans THEME_PAGE
    et COQUE_COMPLETE ; toute animation ajoutée respecte « réduire les animations »."""
    refus = []
    lire = lambda c: (Path(dossier) / c).read_text(encoding="utf-8") if (Path(dossier) / c).exists() else ""  # noqa: E731
    themes, coque = _cles_theme_page(lire("site/transition.js")), _coque(lire("site/sw.js"))
    for c, (avant, apres) in changements.items():
        if c.endswith(".html"):
            tete = re.search(r"<head\b.*?</head>", apres, re.S | re.I)
            if not tete or not re.search(r"<script[^>]+src=[\"'](\./)?transition\.js[\"'?]", tete.group(0), re.I):
                refus.append(f"{c} : transition.js absent du <head> (regles-nacpedia § 6 bis)")
            if not re.search(r"style-portail\.css|habillage-wiki\.css|prefers-color-scheme", apres):
                refus.append(f"{c} : ni la charte (style-portail.css) ni le mode sombre (prefers-color-scheme)")
            if avant is None and c.count("/") == 1:
                page = c.split("/")[1][:-5]
                if page not in themes:
                    refus.append(f"{c} : page absente de THEME_PAGE (site/transition.js)")
                if c.split("/")[1] not in coque:
                    refus.append(f"{c} : page absente de COQUE_COMPLETE (site/sw.js, regles-nacpedia § 6.5)")
        ajoutees = "\n".join(l[1:] for l in difflib.unified_diff((avant or "").splitlines(), apres.splitlines(),
                                                                  lineterm="", n=0) if l.startswith("+"))
        if ANIMATION.search(ajoutees) and not REDUIRE.search(apres):
            refus.append(f"{c} : animation sans « prefers-reduced-motion » (réduire les animations)")
    return refus


# --- Poids des pages (script) ---------------------------------------------------------------------

RESSOURCE = re.compile(r"<(?:script|link)\b[^>]*?(?:src|href)=[\"']([^\"'#?]+)", re.I)


def poids_pages(public):
    """{page: octets de la page + de ses scripts et styles locaux}. Les photos ne comptent pas (fiches)."""
    public = Path(public)
    tailles, poids = {}, {}
    for page in sorted(public.rglob("*.html")):
        texte = page.read_text(encoding="utf-8", errors="replace")
        total = page.stat().st_size
        for r in set(RESSOURCE.findall(texte)):
            if re.match(r"^[a-z]+:|^//", r, re.I) or not r.endswith((".js", ".css")):
                continue
            f = (page.parent / r).resolve()
            if f not in tailles:
                tailles[f] = f.stat().st_size if f.is_file() else 0
            total += tailles[f]
        poids[page.relative_to(public).as_posix()] = total
    return poids


def comparer_poids(avant, apres, entretien=False, doublon=False):
    refus = []
    for page in sorted(set(avant) - set(apres)):
        refus.append(f"page disparue après le changement : {page}")
    for page in sorted(set(avant) & set(apres)):
        if avant[page] and apres[page] > avant[page] * (1 + HAUSSE_POIDS_MAX):
            refus.append(f"{page} : {avant[page]} → {apres[page]} octets (+{(apres[page] / avant[page] - 1):.0%}, "
                         f"plus de {HAUSSE_POIDS_MAX:.0%})")
    if entretien and not doublon:
        ta, tp = sum(avant.values()), sum(apres.get(p, 0) for p in avant)
        if ta and tp > ta * (1 - GAIN_MIN_ENTRETIEN):
            refus.append(f"entretien : gain {(1 - tp / ta):.1%}, il faut au moins {GAIN_MIN_ENTRETIEN:.0%} "
                         "(sauf vrai doublon)")
    return refus


# --- Commandes réelles (remplacées par de fausses dans les tests) -------------------------------------

def _lancer(cmd, dossier, delai):
    try:
        r = subprocess.run(cmd, cwd=dossier, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=delai)
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, str(e)[:500]
    return r.returncode == 0, (r.stdout + r.stderr)[-2000:]


# Les tests existants tournent SANS importer les nouveaux tests écrits par l'agent (un nouveau test qui ferait
# « os._exit(0) » à l'import ne peut donc pas faire passer la suite pour verte) ; les nouveaux tournent ensuite, seuls.
LANCEUR_TESTS = """import pathlib, sys, unittest
nouveaux = sys.argv[1] == "nouveaux"
noms = sorted(p.name for p in pathlib.Path("tests").glob("test_*.py") if p.name.startswith("test_chantier_") == nouveaux)
suite = unittest.TestSuite(unittest.defaultTestLoader.discover("tests", pattern=n) for n in noms)
r = unittest.TextTestRunner(verbosity=1).run(suite)
print("TESTS LANCES", r.testsRun)
sys.exit(0 if r.wasSuccessful() and (r.testsRun or not nouveaux) else 1)
"""


def tester(dossier):
    """Tous les tests existants, puis les nouveaux (au moins un test lancé s'il y a de nouveaux fichiers)."""
    ok, sortie = _lancer([sys.executable, "-c", LANCEUR_TESTS, "anciens"], dossier, 1800)
    if not ok or "TESTS LANCES" not in sortie:
        return False, "tests existants : " + sortie[-1500:]
    if not list((Path(dossier) / "tests").glob("test_chantier_*.py")):
        return True, sortie
    ok2, sortie2 = _lancer([sys.executable, "-c", LANCEUR_TESTS, "nouveaux"], dossier, 600)
    m = re.search(r"TESTS LANCES (\d+)", sortie2)
    ok2 = ok2 and bool(m) and int(m.group(1)) > 0  # un processus qui s'arrête avant la fin ne compte pas
    return ok2, sortie2 if ok2 else "nouveaux tests en échec ou jamais lancés : " + sortie2[-1500:]


def construire(dossier):
    return _lancer([sys.executable, "scripts/construire.py"], dossier, 3600)


def testeur(dossier):
    return _lancer(["node", "outils/testeur.mjs", "public", "--captures", "captures"], dossier, 3600)


def captures(dossier):
    """Captures écrites par le Testeur dans <dossier>/captures/*.png (ordinateur et téléphone, clair et sombre).
    Liste vide si le Testeur ne les produit pas : APHRODITE ne peut pas juger, le chantier attend."""
    d = Path(dossier) / "captures"
    return [(p.stem, "data:image/png;base64," + base64.b64encode(p.read_bytes()).decode())
            for p in sorted(d.glob("*.png"))[:12]] if d.is_dir() else []


# --- État et Greffier -----------------------------------------------------------------------------

def chemin_etat(racine, nom):
    return Path(racine) / ETATS / f"{nom}.json"


def lire_etat(racine, nom):
    f = chemin_etat(racine, nom)
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


def ecrire_etat(racine, etat):
    f = chemin_etat(racine, etat["nom"])
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(etat, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def _maintenant():
    return datetime.now(timezone.utc)


# --- Relectures (contrôle croisé 3.8) -----------------------------------------------------------------

class ControleCroise(ErreurAgent):
    pass


def _croise(r, famille_codeur, qui):
    if not r.get("famille") or r["famille"] == famille_codeur:
        raise ControleCroise(f"{qui} a répondu avec la famille « {r.get('famille')} », celle du codeur ou inconnue : "
                             "contrôle croisé violé (règle 3.8), relecture refusée")
    return r


def relire(plan, proposition, diff, mesures, famille_codeur, auteur, changements, descriptions=None, **k):
    """Renvoie la liste des refus (vide = accord de DÉDALE et de NÉMÉSIS, et des gardiens du style si besoin).
    descriptions (dict) reçoit les descriptions de fichiers données par DÉDALE (carte de l'architecture)."""
    exclure = [famille_codeur]
    entree = {"mission": "relecture", "plan": plan, "resume": proposition["resume"], "diff": diff[:60000],
              "mesures": mesures, "auteur": auteur}
    refus = []
    a = _croise(ARCHITECTE_RELECTURE.lancer(entree, exclure_familles=exclure, **k), famille_codeur, "DÉDALE")
    if a["sortie"]["decision"] != "accord":
        refus += [f"DÉDALE : {x}" for x in a["sortie"]["raisons"] or ["refus sans raison"]]
    elif descriptions is not None:
        descriptions.update({d["chemin"]: d["texte"] for d in a["sortie"].get("descriptions") or []
                             if d.get("chemin") in changements})
    n = _croise(REGULATEUR.lancer(entree, exclure_familles=exclure, **k), famille_codeur, "NÉMÉSIS")
    if n["sortie"]["decision"] != "ok":
        refus += [f"NÉMÉSIS : {x}" for x in (n["sortie"]["raisons"] or []) + (n["sortie"].get("retraits") or [])
                  or ["stop sans raison"]]
    if auteur == "optimiseur":
        retirees = lignes_retirees(changements)
        if any(ANIMATION.search(l) for l in retirees):
            t = _croise(ANIMATEUR.lancer({"mission": "accord_retrait", "lignes_retirees": retirees[:200], "diff": diff[:30000]},
                                         exclure_familles=exclure, **k), famille_codeur, "APHRODITE")
            if not t["sortie"].get("accord_retrait"):
                refus.append("APHRODITE (transitions) : retrait d'une animation sans accord")
        if any(re.search(r"^\s*[a-z-]+\s*:[^;]+;|\{|\}", l) for c, (av, ap) in changements.items() if c.endswith(".css")
               for l in lignes_retirees({c: (av, ap)})):
            d = _croise(DESIGNER.lancer({"mission": "accord_retrait", "lignes_retirees": retirees[:200], "diff": diff[:30000]},
                                        exclure_familles=exclure, **k), famille_codeur, "APHRODITE")
            if not d["sortie"].get("accord_retrait"):
                refus.append("APHRODITE : retrait d'un style sans accord")
    return refus


def juger_captures(images, images_avant, famille_codeur, auteur, **k):
    if not images:
        raise ErreurAgent("aucune capture : APHRODITE ne peut pas juger l'affichage (Testeur sans --captures)")
    entree = {"mission": "avant_apres" if auteur == "optimiseur" else "captures",
              "captures": [i for i, _ in images], "captures_avant": [i for i, _ in images_avant]}
    toutes = [(f"avant-{i}", u) for i, u in images_avant] + list(images)
    r = _croise(DESIGNER_CAPTURES.lancer(entree, exclure_familles=[famille_codeur], images=toutes, **k),
                famille_codeur, "APHRODITE")
    s = r["sortie"]
    refus = [f"APHRODITE : {x}" for x in s["raisons"]] if s["decision"] != "accord" else []
    jugees = {c["id"]: c for c in s["captures"]}
    for ident, _ in images:
        c = jugees.get(ident)
        if not c:
            refus.append(f"APHRODITE : capture {ident} non jugée")
        elif not c["lisible"] or not c["charte"]:
            refus.append(f"APHRODITE : capture {ident} illisible ou hors charte : {', '.join(c.get('defauts') or [])}")
        elif auteur == "optimiseur" and c.get("identique_avant") is not True:
            refus.append(f"APHRODITE : capture {ident} différente de l'avant (l'entretien ne change pas l'affichage)")
    return refus


# --- La chaîne ------------------------------------------------------------------------------------

def _fichiers_utiles(dossier, plan):
    """Contenu actuel des fichiers visés par le plan (+ transition.js et sw.js), pour le codeur."""
    chemins = [f["chemin"] for f in plan.get("fichiers", [])] + ["site/transition.js", "site/sw.js"]
    sortie, total = {}, 0
    for c in dict.fromkeys(chemins):
        p = Path(dossier) / c
        if verifier_chemin(c) or not p.is_file() or not dans_dossier(dossier, c):
            continue
        texte = p.read_text(encoding="utf-8", errors="replace")[:30000]
        if total + len(texte) > 120000:
            break
        sortie[c], total = texte, total + len(texte)
    return sortie


def lancer(idee, racine=RACINE, auteur="developpeur", base="main", outils=None, maintenant=None):
    """idee = idée retenue par le conseil ({"titre", "but", …}) ; pour l'entretien : le repérage par script ({"nom", …}).
    Renvoie l'état du chantier (aussi écrit dans etat/chantiers/<nom>.json) :
      statut = pret_essai | retour_planning | refuse_architecte | en_attente | abandon."""
    o = {"demander": None, "tester": tester, "construire": construire, "testeur": testeur, "captures": captures,
         **(outils or {})}
    k = {"racine": racine, **({"demander": o["demander"]} if o["demander"] else {})}
    maintenant = maintenant or _maintenant()
    codeur = DEVELOPPEUR if auteur == "developpeur" else OPTIMISEUR
    etat = {"nom": None, "auteur": codeur.nom, "idee": idee, "debut": maintenant.isoformat(timespec="seconds"),
            "essais": [], "statut": None}

    def fin(statut, etape, raisons):
        etat.update({"statut": statut, "etape": etape, "raisons": raisons})
        etat["nom"] = etat["nom"] or "sans-nom"
        igph.greffer("chaîne du code", f"{statut} : {etat['nom']}", {"etape": etape, "raisons": raisons[:5]}, racine=racine)
        ecrire_etat(racine, etat)
        return etat

    if igph.stop_actif(racine):
        return fin("abandon", "départ", ["STOP actif"])
    try:
        # 1. Plan technique (DÉDALE), apparence (APHRODITE), animations (APHRODITE, métier animateur)
        if auteur == "developpeur":
            p = ARCHITECTE_PLAN.lancer({"mission": "plan", "idee": idee, "carte": _carte_site(racine)}, **k)
            plan = p["sortie"]
            etat["nom"] = plan["nom"]
            if plan["decision"] != "plan":
                return fin("refuse_architecte", "plan", [plan.get("raison_refus") or "refus sans raison"])
            etat["plan"] = plan
            d = DESIGNER.lancer({"mission": "apparence", "plan": plan}, **k)
            a = ANIMATEUR.lancer({"mission": "transitions", "plan": plan, "apparence": d["sortie"]}, **k)
            etat["apparence"], etat["animations"] = d["sortie"], a["sortie"]
        else:
            plan = {"nom": idee["nom"], "nature": "correctif", "but": idee.get("but", "entretien du code"),
                    "fichiers": idee.get("fichiers", []), "etapes": ["entretien"], "tests": []}
            nom_branche(plan["nom"])
            etat["nom"], etat["plan"] = plan["nom"], plan
    except ErreurAgent as e:
        return fin("abandon", "plan", [str(e)])
    except ValueError as e:
        return fin("abandon", "plan", [str(e)])

    branche = nom_branche(etat["nom"])
    igph.greffer("chaîne du code", f"départ : {branche}", {"auteur": codeur.nom}, racine=racine)
    dossier, sha_base = ouvrir_chantier(racine, etat["nom"], base)
    etat.update({"branche": branche, "base": sha_base})
    try:
        ok, sortie = o["construire"](dossier)
        if not ok:
            return fin("abandon", "construction de la base", [f"la base ne se construit pas : {sortie[-300:]}"])
        poids_avant = poids_pages(Path(dossier) / "public")
        images_avant = o["captures"](dossier) if auteur == "optimiseur" else []
        refus, sale = [], False
        for essai in range(1, RENVOIS + 2):
            if sale:
                remettre_a_zero(dossier, sha_base)  # rien d'un essai précédent ne reste
            entree = {"plan": plan, "apparence": etat.get("apparence"), "animations": etat.get("animations"),
                      "fichiers_actuels": _fichiers_utiles(dossier, plan), "refus_precedents": refus,
                      "lignes_max": LIGNES_MAX[auteur]}
            if auteur == "optimiseur":
                # Repérage par script (outils/reperage_code.py, 2026-12-14) : fonctions jamais appelées, sélecteurs CSS
                # inutilisés, images orphelines, blocs en double, poids ; ce ne sont que des suspects.
                try:
                    import reperage_code
                    entree["reperage"] = {"chantier": idee, **reperage_code.reperer(Path(dossier) / "site")}
                except Exception as e:  # noqa: BLE001 — sans repérage, PROMÉTHÉE garde le chantier seul
                    entree["reperage"] = {"chantier": idee, "erreur_reperage": str(e)[:200]}
            try:
                c = codeur.lancer(entree, **k)
            except ErreurAgent as e:
                return fin("abandon", "code", [str(e)])
            proposition, famille = c["sortie"], c.get("famille")
            descriptions = {}
            refus, mesures = _controler(dossier, sha_base, proposition, auteur, o, poids_avant, etat["nom"], plan)
            if not refus:
                if not famille:
                    remettre_a_zero(dossier, sha_base)
                    return fin("en_attente", "relecture", [f"famille de modèle de {codeur.nom} inconnue : contrôle "
                                                           "croisé impossible (règle 3.8)"])
                diff = _git(["diff", sha_base, "HEAD"], dossier)
                try:
                    refus = relire(plan, proposition, diff, mesures, famille, auteur, mesures.pop("_changements"),
                                   descriptions=descriptions, **k)
                    if not refus:
                        refus = juger_captures(o["captures"](dossier), images_avant, famille, auteur, **k)
                except ErreurAgent as e:
                    etat["essais"].append({"essai": essai, "moteur": c["moteur"], "famille": famille, "refus": [str(e)]})
                    remettre_a_zero(dossier, sha_base)  # code non relu : il ne reste pas sur la branche
                    return fin("en_attente", "relecture", [str(e)])
            sale = bool(mesures.pop("_changements", None)) or "lignes" in mesures
            if not refus and descriptions:
                mesures["descriptions"] = _noter_carte(dossier, descriptions, etat["nom"])
            etat["essais"].append({"essai": essai, "moteur": c["moteur"], "famille": famille, "refus": refus, **mesures})
            igph.greffer("chaîne du code", f"essai {essai} : {branche}", {"refus": refus[:5]}, racine=racine)
            if not refus:
                break
        else:
            if sale:
                remettre_a_zero(dossier, sha_base)  # la branche revient à la base : rien du code refusé n'est gardé
            return fin("retour_planning", "relecture", refus)
        etat["commit"] = _git(["rev-parse", "HEAD"], dossier).strip()
        etat["essai_48h"] = {"copie": COPIE_ESSAI, "debut": None, "fin": None}
        if plan["nature"] == "majeur":
            etat["parallele"] = {"duree_jours": DUREE_PARALLELE.days, "debut": None,
                                 "lien": "essayer la nouvelle version", "ancienne_gardee": True}
        if plan.get("pages_nouvelles"):
            etat["beta"] = True  # toute nouvelle section passe en bêta (PLAN.md, « Statut bêta »)
        return fin("pret_essai", "captures", [])
    finally:
        fermer_chantier(racine, dossier)


def _carte_site(racine):
    """Carte de l'architecture du site (outils/carte.py) donnée à DÉDALE pour son plan : qui dépend de quoi."""
    try:
        return carte.resume_site(carte.generer(racine))
    except Exception as e:  # noqa: BLE001 — sans carte, DÉDALE planifie avec les seuls fichiers qu'il connaît
        return {"erreur_carte": str(e)[:200]}


def hors_plan(plan, changements):
    """Fichiers changés que le plan de DÉDALE ne déclare pas (l'architecte décide de ce qui est touché)."""
    declares = {f["chemin"] for f in plan.get("fichiers") or [] if isinstance(f, dict)}
    declares |= {f for f in plan.get("fichiers") or [] if isinstance(f, str)}
    declares |= {p["chemin"] for p in plan.get("pages_nouvelles") or []}
    return sorted(c for c in changements if c not in declares and c not in HORS_PLAN and not TEST_NOUVEAU.match(c))


def _noter_carte(dossier, descriptions, nom):
    """Après accord : DÉDALE met à jour la carte (descriptions des fichiers changés), commit sur la branche du chantier."""
    try:
        notees = carte.noter_descriptions(dossier, descriptions, "DÉDALE")
        if notees:
            committer(dossier, [carte.DESCRIPTIONS], f"Chantier {nom} : carte de l'architecture mise à jour par DÉDALE")
        return notees
    except Exception as e:  # noqa: BLE001 — la carte ne bloque jamais un chantier accepté
        return [f"carte non mise à jour : {str(e)[:200]}"]


def _controler(dossier, sha_base, proposition, auteur, o, poids_avant, nom, plan=None):
    """Contrôles par script d'une proposition. Renvoie (refus, mesures)."""
    refus, changements = appliquer(dossier, sha_base, proposition, auteur)
    mesures = {"_changements": changements}
    if refus:
        return refus, mesures
    if auteur == "developpeur" and plan:
        refus = [f"fichier non prévu par le plan de DÉDALE : {c}" for c in hors_plan(plan, changements)]
        if refus:
            return refus, mesures
    try:
        mesures["impact"] = carte.impact(carte.generer(dossier), list(changements))
    except Exception as e:  # noqa: BLE001
        mesures["impact"] = [f"impact inconnu : {str(e)[:200]}"]
    mesures["lignes"] = compter_lignes(changements)
    if mesures["lignes"] > LIGNES_MAX[auteur]:
        return [f"{mesures['lignes']} lignes changées, plafond {LIGNES_MAX[auteur]}"], mesures
    refus = controler_charte(dossier, changements)
    if refus:
        return refus, mesures
    committer(dossier, changements, f"Chantier {nom} : {proposition['resume'][:120]}")
    refus = valider_commit(dossier, sha_base)
    if refus:
        return refus, mesures
    ok, sortie = o["tester"](dossier)
    if not ok:
        return [f"tests en échec : {sortie[:1600]}"], mesures
    ok, sortie = o["construire"](dossier)
    if not ok:
        return [f"construction en échec : {sortie[-800:]}"], mesures
    ok, sortie = o["testeur"](dossier)
    if not ok:
        return [f"Testeur en échec : {sortie[-800:]}"], mesures
    apres = poids_pages(Path(dossier) / "public")
    mesures["poids"] = {"avant": sum(poids_avant.values()), "apres": sum(apres.values())}
    return comparer_poids(poids_avant, apres, auteur == "optimiseur", bool(proposition.get("doublon"))), mesures


# --- Essai 48 h sur la copie Cloudflare -------------------------------------------------------------

def _date(texte):
    d = datetime.fromisoformat(texte)
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def decider_essai(etat, sante, maintenant=None, stop=False):
    """Décision (sans action) à partir de l'état du chantier et de etat/sante.json (CERBÈRE) :
      rien | a_envoyer | en_cours | termine | a_retirer. Renvoie {"decision", "raison"}."""
    maintenant = maintenant or _maintenant()
    statut = (etat or {}).get("statut")
    if statut == "pret_essai":
        if stop:
            return {"decision": "rien", "raison": "STOP actif : aucun envoi"}
        return {"decision": "a_envoyer", "raison": "chantier accepté, essai pas encore commencé"}
    if statut != "essai":
        return {"decision": "rien", "raison": f"statut {statut} : pas d'essai"}
    if stop:
        return {"decision": "a_retirer", "raison": "STOP actif pendant l'essai"}
    debut = _date(etat["essai_48h"]["debut"])
    sante = sante or {}
    echecs = (sante.get("echecs_consecutifs") or {}).get(COPIE_ESSAI, 0)
    if echecs >= ECHECS_RETRAIT:
        return {"decision": "a_retirer", "raison": f"{echecs} échecs de suite de CERBÈRE sur {COPIE_ESSAI}"}
    pendant = [h for h in sante.get("historique") or []
               if COPIE_ESSAI in (h.get("ok") or {}) and _date(h["date"]) >= debut]
    rates = sum(1 for h in pendant if not h["ok"][COPIE_ESSAI])
    if rates >= ECHECS_TOTAL_RETRAIT:
        return {"decision": "a_retirer", "raison": f"{rates} échecs de CERBÈRE pendant l'essai"}
    if maintenant - debut < DUREE_ESSAI:
        reste = DUREE_ESSAI - (maintenant - debut)
        return {"decision": "en_cours", "raison": f"encore {int(reste.total_seconds() // 3600)} h d'essai"}
    if len(pendant) < VERIFS_MIN:
        return {"decision": "en_cours", "raison": f"48 h passées mais {len(pendant)} vérification(s) de CERBÈRE, "
                                                  f"il en faut {VERIFS_MIN} : essai prolongé"}
    return {"decision": "termine", "raison": f"48 h sans panne ({len(pendant)} vérifications, {rates} échec(s) isolé(s))"}


def envoyer_cloudflare(dossier_public, branche_cf="main"):
    """Envoi RÉEL sur la copie Cloudflare Pages (projet nacpedia). Jamais appelé par les tests."""
    return _lancer(["npx", "wrangler", "pages", "deploy", str(dossier_public), "--project-name", PROJET_CLOUDFLARE,
                    "--branch", branche_cf, "--commit-dirty=true"], RACINE, 900)


def construire_et_envoyer(racine, ref, envoyer=envoyer_cloudflare, construire_=construire):
    """Construit <ref> dans un dossier de travail séparé et l'envoie sur la copie d'essai."""
    dossier = Path(tempfile.mkdtemp(prefix="essai-"))
    shutil.rmtree(dossier)
    _git(["worktree", "add", "--force", "--detach", str(dossier), ref], racine)
    try:
        ok, sortie = construire_(dossier)
        if not ok:
            return False, f"construction : {sortie[-300:]}"
        return envoyer(Path(dossier) / "public")
    finally:
        fermer_chantier(racine, dossier)


def avancer_essai(nom, racine=RACINE, maintenant=None, envoyer_ref=None, base="main"):
    """Applique la décision de decider_essai. envoyer_ref(ref) -> (ok, sortie) : None = décision affichée seulement."""
    maintenant = maintenant or _maintenant()
    etat = lire_etat(racine, nom)
    sante = json.loads((Path(racine) / "etat" / "sante.json").read_text(encoding="utf-8")) \
        if (Path(racine) / "etat" / "sante.json").exists() else {}
    d = decider_essai(etat, sante, maintenant, igph.stop_actif(racine))
    if envoyer_ref is None or d["decision"] in ("rien", "en_cours"):
        return d
    if d["decision"] == "a_envoyer":
        igph.greffer("chaîne du code", f"essai 48 h : envoi de {etat['branche']}", {"copie": COPIE_ESSAI}, racine=racine)
        ok, sortie = envoyer_ref(etat["commit"])
        if not ok:
            etat.update({"statut": "en_attente", "raisons": [f"envoi d'essai impossible : {sortie[-300:]}"]})
        else:
            etat["statut"] = "essai"
            etat["essai_48h"]["debut"] = maintenant.isoformat(timespec="seconds")
    elif d["decision"] == "a_retirer":
        igph.greffer("chaîne du code", f"essai 48 h : retrait de {etat['branche']}", {"raison": d["raison"]}, racine=racine)
        envoyer_ref(base)  # la copie d'essai revient à main
        etat.update({"statut": "retour_planning", "raisons": [d["raison"]]})
        etat["essai_48h"]["fin"] = maintenant.isoformat(timespec="seconds")
    elif d["decision"] == "termine":
        igph.greffer("chaîne du code", f"essai 48 h réussi : {etat['branche']}", {"raison": d["raison"]}, racine=racine)
        etat.update({"statut": "essai_termine", "raisons": ["à mettre en ligne par le Publieur (IRIS)"]})
        etat["essai_48h"]["fin"] = maintenant.isoformat(timespec="seconds")
        if etat.get("parallele"):
            etat["parallele"]["debut"] = maintenant.isoformat(timespec="seconds")
            etat["parallele"]["fin"] = (maintenant + DUREE_PARALLELE).isoformat(timespec="seconds")
    ecrire_etat(racine, etat)
    return d


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    if not argv or argv[0] not in ("lancer", "decider", "essai") or len(argv) < 2:
        print(__doc__)
        return 2
    if argv[0] == "lancer":
        idee = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
        base = argv[argv.index("--base") + 1] if "--base" in argv else "main"
        r = lancer(idee, auteur="optimiseur" if "--optimiseur" in argv else "developpeur", base=base)
        print(f"{r['statut']} ({r['etape']})" + "".join(f"\n- {x}" for x in r["raisons"]))
        return 0 if r["statut"] == "pret_essai" else 1
    envoyer = (lambda ref: construire_et_envoyer(RACINE, ref)) if argv[0] == "essai" and "--envoyer" in argv else None
    d = avancer_essai(argv[1], envoyer_ref=envoyer)
    print(f"{d['decision']} : {d['raison']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
