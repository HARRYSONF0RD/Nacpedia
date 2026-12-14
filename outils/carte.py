"""Carte de l'architecture de Nacpedia (script sans IA, décision du fondateur du 2026-12-14).

Une seule carte pour les humains (page publique site/architecture.html) et pour les IA (DÉDALE, l'Architecte, la
reçoit pour chaque plan et chaque relecture de la chaîne du code). Elle est lue DANS LE CODE, jamais devinée :
  - site (pages, scripts, styles) : scripts et feuilles de style chargés par chaque page, pages reliées, données lues ;
  - gouvernement (outils/*.py) : modules importés, agents définis dans chaque module ;
  - flux GitHub (.github/workflows) : outils lancés, horaires ;
  - tests : modules couverts par chaque fichier de tests.
Les DESCRIPTIONS (texte lisible par un humain) sont écrites par DÉDALE après chaque modification du code, dans
site/architecture-descriptions.json, avec l'empreinte du fichier décrit : un fichier modifié depuis sa description
est marqué « à revoir ». Les liens, eux, sont toujours recalculés : la carte ne peut pas mentir sur la structure.

  python outils/carte.py                  écrit site/architecture.json
  python outils/carte.py impact <fichier>…  fichiers touchés par une modification (eux + tout ce qui en dépend)
"""
import ast
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
SORTIE = "site/architecture.json"
DESCRIPTIONS = "site/architecture-descriptions.json"

# Grands blocs (lisibles par un humain) ; une description de DÉDALE peut changer le bloc d'un fichier.
BLOCS = {
    "Chaîne des fiches": ["chaine_fiche", "agents", "controleurs", "validateur", "photos", "photographe", "senat",
                          "sources", "web", "apis", "langue", "anticipation", "iris"],
    "Aiguilleur (moteurs d'IA)": ["moteur", "agent", "votants"],
    "Gouvernement et décisions": ["session", "conseil", "decideurs", "planning", "pheme", "gaia", "com", "envoi_com",
                                  "coherence", "amendements", "seance", "retour", "chevauchements"],
    "Chaîne du code": ["chaine_code", "reperage_code", "carte"],
    "Sécurité et garde-fous": ["igph", "garde", "retour_arriere", "filtre_signalements", "sauvegarde_auto"],
    "Publication et suivi": ["publieur", "testeur", "indexation", "stats", "rapport", "journal_nuits", "reprise"],
}
BLOC_SITE, BLOC_FLUX, BLOC_AUTRE = "Site public", "Flux automatiques (GitHub)", "Autres outils"


def _empreinte(texte):
    return hashlib.sha256(texte.encode("utf-8", "replace")).hexdigest()[:12]


def _lire(p):
    return p.read_text(encoding="utf-8", errors="replace")


def _premiere_phrase(texte, maxi=220):
    t = " ".join((texte or "").split())
    m = re.match(r"(.+?[.!?])(\s|$)", t)
    return (m.group(1) if m else t)[:maxi]


def _role_web(chemin, texte):
    if chemin.endswith(".html"):
        m = re.search(r"<title>(.*?)</title>", texte, re.S | re.I)
        d = re.search(r'<meta name="description" content="([^"]*)"', texte, re.I)
        return _premiere_phrase((m.group(1).strip() + " : " if m else "") + (d.group(1) if d else ""))
    m = re.match(r"\s*(?:/\*(.*?)\*/|((?://[^\n]*\n\s*)+))", texte, re.S)
    if m:
        brut = m.group(1) if m.group(1) is not None else re.sub(r"^\s*//\s?", "", m.group(2), flags=re.M)
        return _premiere_phrase(brut)
    return ""


def _site(racine):
    noeuds = {}
    dossier = Path(racine) / "site"
    fichiers = sorted(p for ext in ("*.html", "*.js", "*.css") for p in dossier.glob(ext))
    noms = {p.name for p in fichiers}
    for p in fichiers:
        texte = _lire(p)
        id_ = f"site/{p.name}"
        deps, lit = set(), set()
        if p.suffix == ".html":
            for r in re.findall(r"<(?:script|link)\b[^>]*?(?:src|href)=[\"'](?:\./)?([^\"'#?]+)", texte, re.I):
                if r in noms:
                    deps.add(f"site/{r}")
            for r in re.findall(r"<a\b[^>]*href=[\"'](?:\./)?([a-z0-9-]+\.html)", texte, re.I):
                if r in noms and r != p.name:
                    deps.add(f"site/{r}")
        else:
            for r in re.findall(r"[\"'`](?:\./)?([a-z0-9_-]+\.(?:js|css|html))[\"'`?#]", texte, re.I):
                if r in noms and r != p.name:
                    deps.add(f"site/{r}")
        for r in re.findall(r"[\"'`](?:\./)?((?:donnees/)?[a-z0-9_-]+\.json)[\"'`?]", texte, re.I):
            lit.add(r)
        noeuds[id_] = {"id": id_, "type": {"html": "page", "js": "script", "css": "style"}[p.suffix[1:]],
                       "bloc": BLOC_SITE, "role": _role_web(id_, texte), "lignes": texte.count("\n") + 1,
                       "depend_de": sorted(deps), "lit": sorted(lit), "empreinte": _empreinte(texte)}
    return noeuds


def _imports_locaux(arbre, modules):
    vus = set()
    for n in ast.walk(arbre):
        if isinstance(n, ast.Import):
            vus |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module and not n.level:
            vus.add(n.module.split(".")[0])
    return sorted(v for v in vus if v in modules)


def _agents(texte):
    return sorted({nom for _, nom in re.findall(r"\bAgent\(\s*f?[\"']([\w-]+)[\"']\s*,\s*f?[\"']([^\"']+)[\"']", texte)})


def _outils(racine):
    dossier = Path(racine) / "outils"
    fichiers = sorted(dossier.glob("*.py"))
    modules = {p.stem for p in fichiers}
    bloc_de = {m: b for b, ms in BLOCS.items() for m in ms}
    noeuds = {}
    for p in fichiers:
        texte = _lire(p)
        try:
            arbre = ast.parse(texte)
            doc, deps = ast.get_docstring(arbre) or "", _imports_locaux(arbre, modules - {p.stem})
        except SyntaxError:
            doc, deps = "", []
        id_ = f"outils/{p.name}"
        noeuds[id_] = {"id": id_, "type": "module", "bloc": bloc_de.get(p.stem, BLOC_AUTRE),
                       "role": _premiere_phrase(doc), "lignes": texte.count("\n") + 1,
                       "depend_de": [f"outils/{d}.py" for d in deps], "agents": _agents(texte),
                       "empreinte": _empreinte(texte)}
    return noeuds


def _flux(racine, cibles):
    noeuds = {}
    for p in sorted((Path(racine) / ".github" / "workflows").glob("*.yml")):
        texte = _lire(p)
        nom = re.search(r"^name:\s*(.+)$", texte, re.M)
        lances = sorted({c for c in re.findall(r"\b((?:outils|scripts)/[\w-]+\.(?:py|mjs|sh))", texte) if c in cibles})
        horaires = re.findall(r"cron:\s*[\"']([^\"']+)[\"']", texte)
        id_ = f".github/workflows/{p.name}"
        noeuds[id_] = {"id": id_, "type": "flux", "bloc": BLOC_FLUX,
                       "role": (nom.group(1).strip() if nom else p.stem) + (f" (programmé : {', '.join(horaires)})" if horaires else ""),
                       "lignes": texte.count("\n") + 1, "depend_de": lances, "empreinte": _empreinte(texte)}
    return noeuds


def _tests(racine, modules):
    couverts = {}
    for p in sorted((Path(racine) / "tests").glob("test_*.py")):
        try:
            arbre = ast.parse(_lire(p))
        except SyntaxError:
            continue
        for m in _imports_locaux(arbre, modules):
            couverts.setdefault(f"outils/{m}.py", []).append(f"tests/{p.name}")
    return couverts


def lire_descriptions(racine=RACINE):
    try:
        return json.loads((Path(racine) / DESCRIPTIONS).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def generer(racine=RACINE, maintenant=None):
    """Construit la carte. Renvoie {"genere_le", "blocs", "noeuds", "a_revoir", "sans_description"}."""
    noeuds = {**_site(racine), **_outils(racine)}
    autres = {f"scripts/{p.name}" for p in (Path(racine) / "scripts").glob("*.py")} | {
        f"outils/{p.name}" for p in (Path(racine) / "outils").glob("*.mjs")} | {
        f"outils/{p.name}" for p in (Path(racine) / "outils").glob("*.sh")}
    noeuds.update(_flux(racine, set(noeuds) | autres))
    for id_, t in _tests(racine, {Path(i).stem for i in noeuds if i.startswith("outils/")}).items():
        if id_ in noeuds:
            noeuds[id_]["tests"] = t
    for n in noeuds.values():  # liens inverses : qui utilise ce fichier
        n["utilise_par"] = []
    for n in noeuds.values():
        for d in n["depend_de"]:
            if d in noeuds:
                noeuds[d]["utilise_par"].append(n["id"])
    desc = lire_descriptions(racine)
    a_revoir, sans = [], []
    for id_, n in noeuds.items():
        d = desc.get(id_)
        if d:
            n["description"] = d.get("texte", "")
            n["decrit_par"], n["decrit_le"] = d.get("par"), d.get("date")
            if d.get("bloc"):
                n["bloc"] = d["bloc"]
            n["a_revoir"] = d.get("empreinte") != n["empreinte"]
            if n["a_revoir"]:
                a_revoir.append(id_)
        elif n["type"] != "flux":
            sans.append(id_)
    blocs = {}
    for n in noeuds.values():
        blocs.setdefault(n["bloc"], []).append(n["id"])
    return {"genere_le": (maintenant or datetime.now(timezone.utc)).isoformat(timespec="seconds"),
            "blocs": {b: sorted(v) for b, v in sorted(blocs.items())}, "noeuds": dict(sorted(noeuds.items())),
            "a_revoir": sorted(a_revoir), "sans_description": sorted(sans)}


def impact(carte, fichiers):
    """Fichiers touchés par une modification : les fichiers eux-mêmes + tout ce qui en dépend (de proche en proche)."""
    noeuds = carte["noeuds"]
    vus, a_voir = set(), [f for f in fichiers if f in noeuds]
    while a_voir:
        f = a_voir.pop()
        if f in vus:
            continue
        vus.add(f)
        a_voir += noeuds[f].get("utilise_par", [])
    return sorted(vus | set(fichiers))


def resume_site(carte):
    """Partie de la carte utile à DÉDALE (le site, seul domaine de la chaîne du code), en court."""
    return {i: {k: n[k] for k in ("type", "role", "description", "a_revoir", "depend_de", "utilise_par", "lit") if n.get(k)}
            for i, n in carte["noeuds"].items() if i.startswith("site/")}


def noter_descriptions(racine, descriptions, par, maintenant=None):
    """DÉDALE décrit les fichiers après une modification : {chemin: texte}. Seuls les fichiers du site existants sont
    acceptés ; l'empreinte du fichier est gardée (une modification ultérieure rendra la description « à revoir »)."""
    actuelles = lire_descriptions(racine)
    jour = (maintenant or datetime.now(timezone.utc)).strftime("%Y-%m-%d")
    notees = []
    for chemin, texte in (descriptions or {}).items():
        p = Path(racine) / chemin
        if not re.fullmatch(r"site/[a-z0-9_-]+\.(?:html|js|css)", chemin or "") or not p.is_file():
            continue
        texte = " ".join(str(texte).split())[:400]
        if len(texte) < 10:
            continue
        actuelles[chemin] = {**actuelles.get(chemin, {}), "texte": texte, "par": par, "date": jour,
                             "empreinte": _empreinte(_lire(p))}
        notees.append(chemin)
    if notees:
        (Path(racine) / DESCRIPTIONS).write_text(json.dumps(dict(sorted(actuelles.items())), ensure_ascii=False, indent=1)
                                                 + "\n", encoding="utf-8", newline="\n")
    return notees


def ecrire(racine=RACINE):
    carte = generer(racine)
    (Path(racine) / SORTIE).write_text(json.dumps(carte, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    return carte


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    if argv and argv[0] == "impact":
        print("\n".join(impact(generer(), argv[1:])))
        return 0
    c = ecrire()
    print(f"{len(c['noeuds'])} fichiers, {sum(len(n['depend_de']) for n in c['noeuds'].values())} liens, "
          f"{len(c['blocs'])} blocs ; {len(c['sans_description'])} sans description, {len(c['a_revoir'])} à revoir → {SORTIE}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
