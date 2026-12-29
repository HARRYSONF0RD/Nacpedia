"""Essai à part (2026-12-29) : les cases chiffrées de la fiche sont remplies par outils/fiche_sans_ia.py, sans IA. Les IA ne lisent
que les nuances (aménagement, cohabitation, reproduction…), rédigent, votent et contrôlent. Aucun contrôle n'est retiré ni baissé.
Aucun fichier de la chaîne n'est modifié : quatre fonctions sont remplacées ici, le temps de l'essai. Rien n'est publié.

  python outils/essai_sans_ia.py "Pseudomugil gertrudae" sortie/
"""
import collections
import json
import re
import shutil
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "outils"))
import agents  # noqa: E402
import chaine_fiche as cf  # noqa: E402
import fiche_sans_ia as sans  # noqa: E402
import moteur  # noqa: E402
import web  # noqa: E402

NUANCES = ["nom", "origine", "caracteristiques", "comportement", "amenagement", "alimentation", "reproduction", "anecdote"]
CIBLES = {"temperature": "parametresEau.temperature", "ph": "parametresEau.pH", "gh": "parametresEau.gh", "volume": "parametresEau.volumeMinimum",
          "bac": "parametresEau.dimensionsBacMin", "taille": "caracteristiques.tailleAdulte", "longevite": "caracteristiques.esperanceDeVie",
          "groupe": "comportement.tailleGroupe", "difficulte": "niveauDifficulte", "regime": "alimentation", "social": "comportement.sociabilite",
          "caractere": "comportement.sociabilite", "region": "origine.region"}
MOTS = {"temperature": "température {} °C", "ph": "pH {}", "gh": "dureté totale {} °dGH", "volume": "volume minimum : {} litres",
        "bac": "base du bac : {} cm", "taille": "taille maximale {} cm", "longevite": "espérance de vie : {} ans", "groupe": "groupe d'au moins {} individus",
        "difficulte": "difficulté : {}", "regime": "régime alimentaire : {}", "social": "vie sociale : {}", "caractere": "caractère : {}", "region": "répartition d'origine : {}"}
ETAT = {}
n = sans.g


def texte(v):
    if isinstance(v, (tuple, list)):
        v = [x for x in v if x is not None]
        return n(v[0]) if len(v) == 2 and v[0] == v[1] else (" - " if isinstance(v[0], float) else " × ").join(n(x) for x in v)
    return n(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else str(v)


def elargir(extrait, page):
    """Extrait trop court pour la règle des citations : on prend aussi les mots voisins, mot pour mot dans la page."""
    m = re.search(r"\s*".join(re.escape(x) for x in extrait.split()), page)
    if not m or len(extrait) >= 30:
        return extrait
    a, b = m.start(), m.end()
    while len(" ".join(page[a:b].split())) < 45 and (a > 0 or b < len(page)):
        a, b = max(0, a - 1), min(len(page), b + 1)
    while a > 0 and not page[a - 1].isspace():
        a -= 1
    while b < len(page) and not page[b].isspace():
        b += 1
    return re.sub(r"\s+", " ", page[a:b]).strip()


def faits_programme(pages, api_atlas):
    """Les lectures du programme au format des faits de la chaîne ; chaque extrait doit être mot pour mot dans la page."""
    pages = [p for p in pages if p.get("texte")]
    if api_atlas.get("url"):
        groupe = (api_atlas.get("keeping") or {}).get("group") or ""
        pages = pages + [{"url": api_atlas["url"], "texte": f"Diet: {(api_atlas.get('facts') or {}).get('diet') or ''}\n{groupe}"}]
    textes, brut, faits = {p["url"]: p["texte"] for p in pages}, sans.lire(pages), []
    for x in brut:
        if x["champ"] in CIBLES:
            x["extrait"] = elargir(x["extrait"], textes[x["url"]])
        if x["champ"] not in CIBLES or not web.extrait_present(x["extrait"], textes[x["url"]]):
            if x["champ"] in CIBLES:
                print("  fait écarté (extrait introuvable) :", x["champ"], x["site"], x["extrait"][:80])
            continue
        cible, nature = CIBLES[x["champ"]], x["cadre"] == "nature"
        x["id"] = f"SP{len(faits) + 1}"
        faits.append({"id": x["id"], "champ": cible.split(".")[0], "cible": cible, "extrait": x["extrait"], "url": x["url"],
                      "valeur": ("dans la nature : " if nature else "") + MOTS[x["champ"]].format(texte(x["v"])),
                      "rang": web.rang_source(x["url"]) or "C", "par_script": True})
    ETAT["R"], ETAT["notes"] = sans.comparer([x for x in brut if "id" in x])
    return faits


def chercher(entree, **k):
    ETAT["atlas"] = (entree.get("api") or {}).get("aquaristatlas") or {}
    return {"moteur": "script", "famille": "script", "sortie": {"changements": [], "sources_candidates": []}}


_extraire = agents.extraire


def extraire(espece, champs, pages, **k):
    utiles = [p for p in pages if re.search(r"seriouslyfish|fishipedia|en\.wikipedia", p["url"])]
    return _extraire(espece, NUANCES, utiles or pages[:3], **k)


_recettes = cf.faits_recettes


def faits_recettes(pages, deja):
    """Les faits du programme remplacent les anciennes lectures par script des mêmes cases."""
    nouveaux = faits_programme(pages, ETAT.get("atlas") or {})
    vus = {(f["url"], f["cible"]) for f in nouveaux}
    deja[:] = [f for f in deja if not (f.get("par_script") and (f["url"], cf.cible_fait(f)) in vus)]
    return nouveaux + [f for f in _recettes(pages, deja) if (f["url"], f["cible"]) not in vus]


def soutient(c, v, w):
    """La source dit-elle bien la valeur retenue (ou une valeur qui la contient) ? Sinon elle n'est pas citée comme preuve."""
    if c in ("temperature", "ph", "gh"):
        return w[0] <= v[0] and v[1] <= w[1]
    if c == "taille":
        return .9 * v <= w <= v
    if c in ("groupe", "volume"):
        return w >= v if c == "volume" else w == v
    if c == "longevite":
        return w[0] >= v[0] and w[1] <= v[1]
    return w == v


def ecrire_par_script(fiche, appuis, faits):
    """Remplace l'écriture par modèles : la valeur comparée par le programme, avec les seules sources qui la soutiennent."""
    R, notes = ETAT.get("R") or {}, []
    for c in ("temperature", "ph", "gh", "volume", "bac", "taille", "longevite", "groupe", "difficulte"):
        v, ids = choix(c)
        if v is None:
            continue
        t = texte(v)
        phrase = {"temperature": f"{t} °C", "ph": t, "gh": f"{t} °dGH", "volume": f"{t} litres", "bac": f"{t} cm", "taille": f"Jusqu'à {t} cm",
                  "longevite": f"{t.replace(' - ', ' à ')} ans", "groupe": f"Au moins {t} individus", "difficulte": t}[c]
        cible = CIBLES[c]
        cf._poser(fiche, cible, phrase)
        appuis[:] = [a for a in appuis if a["champ"] != cible] + [{"champ": cible, "faits": ids}]
        notes.append(f"{cible} : {phrase} ({', '.join(ids)}) {R[c]['com']}")
    return notes


CHIFFRES = {CIBLES[c] for c in ("temperature", "ph", "gh", "volume", "bac", "taille", "longevite", "groupe", "difficulte")}
_rediger = agents.rediger


def choix(c):
    """(valeur écrite, identifiants des faits qui la disent) pour une case chiffrée, ou (None, [])."""
    r = (ETAT.get("R") or {}).get(c)
    if not r:
        return None, []
    v = r["v"]
    ids = [x["id"] for x in r["sources"] if x["champ"] == c and soutient(c, v, x["v"])]
    directes = [x for x in r["sources"] if x["champ"] == c]
    if c == "volume" and not ids and directes:  # volume calculé depuis les dimensions : on garde le plus grand volume ÉCRIT par un site
        v = max(x["v"] for x in directes)
        ids = [x["id"] for x in directes if x["v"] == v]
    return (v, ids) if ids else (None, [])


def rediger(espece, faits, modele, **k):
    """La rédactrice ne reçoit que les faits à mettre en phrases. Les faits chiffrés qui contredisent la valeur retenue sont
    transmis aux contrôleurs comme « contraires », exactement comme le fait son propre tri."""
    textes = [f for f in faits if not (f.get("par_script") and cf.cible_fait(f) in CHIFFRES)]
    r = _rediger(espece, textes, modele, **k)
    for c in ("temperature", "ph", "gh", "volume", "bac", "taille", "longevite", "groupe", "difficulte"):
        v, ids = choix(c)
        autres = [f["id"] for f in faits if f.get("par_script") and cf.cible_fait(f) == CIBLES[c] and f["id"] not in ids]
        if v is not None and autres:
            r["contraires"].setdefault(CIBLES[c], [])
            r["contraires"][CIBLES[c]] = list(dict.fromkeys(list(r["contraires"][CIBLES[c]]) + autres))
    return r


def brancher():
    agents.chercher, agents.extraire, agents.rediger = chercher, extraire, rediger
    cf.faits_recettes, cf.ecrire_par_script = faits_recettes, ecrire_par_script


class Compteur:
    """Compte les vraies requêtes d'IA, avec un plafond."""
    vrai_moteur = True

    def __init__(self, plafond=80):
        self.n, self.plafond, self.par = 0, plafond, collections.Counter()

    def __call__(self, messages, **k):
        if self.n >= self.plafond:
            raise moteur.AucunMoteur("budget de la nuit atteint (plafond de l'essai)")
        self.n += 1
        m = re.search(r"\((\w+)\)", str(messages[0].get("content", ""))[:3000])
        qui = m[1] if m else "?"
        try:
            r = moteur.demander(messages, **k)
        except Exception as e:
            self.par[f"{qui} | échec"] += 1
            print(f"{self.n:3d} {qui} : ÉCHEC {str(e)[:260]}", flush=True)
            raise
        self.par[f"{qui} | {r['moteur']}"] += 1
        print(f"{self.n:3d} {qui} : {r['moteur']}", flush=True)
        return r


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    nom, sortie = argv[0], Path(argv[1])
    (sortie / "etat").mkdir(parents=True, exist_ok=True)
    if (RACINE / "etat" / "quotas.json").exists():  # les limites et pauses déjà connues sont respectées
        moteur.QUOTAS.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(RACINE / "etat" / "quotas.json", moteur.QUOTAS)
    brancher()
    modele = json.loads(next(p for p in sorted((RACINE / "data/especes/poisson").glob("*.json")) if not p.name.startswith("_")).read_text(encoding="utf-8"))
    compteur = Compteur()
    r = cf.lancer(nom, "poisson", modele, outils={"demander": compteur}, racine=sortie)
    r["requetes_ia"] = {"total": compteur.n, "detail": dict(compteur.par)}
    r["programme"] = {"notes": ETAT.get("notes"), "cases": {c: {"v": x["v"], "com": x["com"]} for c, x in (ETAT.get("R") or {}).items()}}
    (sortie / "rapport.json").write_text(json.dumps(r, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"\n{nom} : {r['etat']} ({r['etape']}), {compteur.n} requêtes d'IA")
    print("\n".join(f"  - {x}" for x in r["raisons"]))
    print(json.dumps(dict(compteur.par), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
