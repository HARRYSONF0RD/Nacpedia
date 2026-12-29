"""Repérage du code mort et des doublons du site (script, sans IA ; ne supprime rien).

  python outils/reperage_code.py           rapport lisible
  python outils/reperage_code.py --json    rapport JSON (donné à PROMÉTHÉE (métier entretien), dans outils/chaine_code.py)

Ce qu'il repère dans site/ (2026-12-14, demande du fondateur) :
  - fonctions JavaScript déclarées mais jamais appelées ni citées ailleurs ;
  - classes et identifiants CSS qu'aucune page ni aucun script n'utilise (les noms construits par morceaux,
    comme `badge-${niveau}`, sont mis à part en « peut-être dynamiques » : jamais à retirer sans vérification) ;
  - images de site/images/ citées par aucune page, aucun script, aucun style ni aucune fiche ;
  - blocs de code en double (mêmes lignes significatives, au moins TAILLE_BLOC d'affilée).
Ce ne sont que des suspects : un nom peut être utilisé d'une façon qu'un script ne voit pas. La décision reste
à PROMÉTHÉE, sous les contrôles de la chaîne du code (captures identiques, tests verts).
"""
import hashlib
import json
import re
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
SITE = RACINE / "site"
DONNEES = RACINE / "data" / "especes"
TAILLE_BLOC = 6

FONCTION = re.compile(r"\bfunction\s+([A-Za-z_$][\w$]*)\s*\(|\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?(?:function\b|\([^()]*\)\s*=>|[A-Za-z_$][\w$]*\s*=>)")
SELECTEUR = re.compile(r"([.#])(-?[A-Za-z_][\w-]*)")


def _lire(chemin):
    try:
        return chemin.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


def _sans_commentaires_css(t):
    return re.sub(r"/\*.*?\*/", "", t, flags=re.S)


def _sans_commentaires_js(t):
    t = re.sub(r"/\*.*?\*/", "", t, flags=re.S)
    return re.sub(r"(?m)(^|[^:\\'\"`])//.*$", r"\1", t)


def fichiers(site=SITE):
    return {"js": sorted(site.glob("*.js")), "css": sorted(site.glob("*.css")), "html": sorted(site.glob("*.html"))}


def fonctions_mortes(f):
    textes = {p: _sans_commentaires_js(_lire(p)) for p in f["js"]}
    tout = "\n".join(textes.values()) + "\n".join(_lire(p) for p in f["html"])
    mortes = []
    for p, t in textes.items():
        for m in FONCTION.finditer(t):
            nom = m.group(1) or m.group(2)
            # 1 occurrence = la déclaration seule (ni appel, ni passage en argument, ni export, ni attribut onclick)
            if len(re.findall(rf"(?<![\w$.]){re.escape(nom)}(?![\w$])", tout)) <= 1:
                mortes.append({"fichier": f"site/{p.name}", "fonction": nom, "ligne": t[:m.start()].count("\n") + 1})
    return mortes


def selecteurs_inutilises(f):
    usages = "\n".join(_lire(p) for p in f["html"] + f["js"])
    # morceaux de noms construits dynamiquement : 'badge-' + x, `badge-${x}`, "carte-" + ...
    prefixes = set(re.findall(r"([\w-]+-)(?:\$\{|['\"`]\s*\+)", usages))
    mots = set(re.findall(r"[\w-]+", usages))
    morts, dynamiques = [], []
    for p in f["css"]:
        t = _sans_commentaires_css(_lire(p))
        vus = set()
        for bloc in re.findall(r"([^{}]+)\{", t):
            if bloc.strip().startswith("@"):
                continue
            for genre, nom in SELECTEUR.findall(re.sub(r"\([^)]*\)|\[[^\]]*\]|::?[\w-]+", " ", bloc)):
                if (genre, nom) in vus or re.fullmatch(r"\d.*", nom):
                    continue
                vus.add((genre, nom))
                if nom in mots:
                    continue
                item = {"fichier": f"site/{p.name}", "selecteur": genre + nom}
                (dynamiques if any(nom.startswith(x) for x in prefixes) else morts).append(item)
    return morts, dynamiques


def images_orphelines(site=SITE, donnees=DONNEES):
    dossier = site / "images"
    if not dossier.is_dir():
        return []
    cites = "\n".join(_lire(p) for p in list(site.rglob("*.html")) + list(site.rglob("*.js")) + list(site.rglob("*.css"))
                      + list(site.rglob("*.json")) + list(site.rglob("*.webmanifest")) + list(donnees.rglob("*.json"))
                      + [RACINE / "scripts" / "construire.py"])
    return [f"site/images/{p.name}" for p in sorted(dossier.iterdir())
            if p.is_file() and p.name not in cites and p.stem not in cites]


def _lignes_utiles(t):
    sortie = []
    for i, l in enumerate(t.splitlines(), 1):
        n = re.sub(r"\s+", " ", l).strip()
        if len(n) >= 12 and not re.fullmatch(r"[{}()\[\];,]*|//.*|/\*.*|\*.*", n):
            sortie.append((i, n))
    return sortie


def doublons(f, taille=TAILLE_BLOC):
    """Suites d'au moins `taille` lignes significatives identiques (espaces ignorés) ; une suite = un seul signalement."""
    vus, par_fichier = {}, {}
    for p in f["js"] + f["css"]:
        nom = f"site/{p.name}"
        lignes = _lignes_utiles(_lire(p))
        for k in range(len(lignes) - taille + 1):
            bloc = lignes[k:k + taille]
            h = hashlib.sha1("\n".join(n for _, n in bloc).encode()).hexdigest()
            if h in vus:
                par_fichier.setdefault(nom, []).append((k, vus[h], bloc[0][0], bloc[0][1], len(lignes)))
            else:
                vus[h] = f"{nom}:{bloc[0][0]}"
    trouves = []
    for nom, liste in par_fichier.items():
        precedent = None
        for k, premier, ligne, texte, _ in liste:
            if precedent is not None and k == precedent + 1:
                trouves[-1]["lignes"] += 1
            else:
                trouves.append({"copie": f"{nom}:{ligne}", "premier": premier, "debut": texte[:80], "lignes": taille})
            precedent = k
    return trouves


def poids(f):
    return {f"site/{p.name}": p.stat().st_size for k in ("js", "css", "html") for p in f[k]}


def reperer(site=SITE):
    f = fichiers(site)
    morts, dynamiques = selecteurs_inutilises(f)
    return {"fonctions_jamais_appelees": fonctions_mortes(f), "selecteurs_css_inutilises": morts,
            "selecteurs_peut_etre_dynamiques": dynamiques, "images_orphelines": images_orphelines(site),
            "doublons": doublons(f), "poids_octets": poids(f)}


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    r = reperer()
    if "--json" in sys.argv:
        print(json.dumps(r, ensure_ascii=False, indent=1))
        sys.exit(0)
    print(f"Fonctions jamais appelées : {len(r['fonctions_jamais_appelees'])}")
    for x in r["fonctions_jamais_appelees"]:
        print(f"  {x['fichier']}:{x['ligne']}  {x['fonction']}")
    print(f"Sélecteurs CSS inutilisés : {len(r['selecteurs_css_inutilises'])} (+{len(r['selecteurs_peut_etre_dynamiques'])} peut-être dynamiques)")
    for x in r["selecteurs_css_inutilises"][:60]:
        print(f"  {x['fichier']}  {x['selecteur']}")
    print(f"Images orphelines : {len(r['images_orphelines'])}")
    for x in r["images_orphelines"]:
        print(f"  {x}")
    print(f"Blocs en double (≥ {TAILLE_BLOC} lignes) : {len(r['doublons'])}")
    for x in r["doublons"]:
        print(f"  {x['copie']}  ~{x['lignes']} lignes (déjà en {x['premier']}) : {x['debut']}")
