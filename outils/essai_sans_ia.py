"""Essai à part (2026-12-29) : les cases chiffrées de la fiche sont remplies par outils/fiche_sans_ia.py, sans IA, et les
nuances par outils/expert.py. Les IA écrivent l'accroche, votent et contrôlent. Aucun contrôle n'est retiré ni baissé.
Aucun fichier de la chaîne n'est modifié : six fonctions sont remplacées ici, le temps de l'essai. Rien n'est publié.

  python outils/essai_sans_ia.py "Pseudomugil gertrudae" sortie/
"""
import collections
import datetime
import json
import re
import shutil
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "outils"))
import agents  # noqa: E402
import chaine_fiche as cf  # noqa: E402
import expert  # noqa: E402
import fiche_sans_ia as sans  # noqa: E402
import moteur  # noqa: E402
import web  # noqa: E402

CIBLES = {"temperature": "parametresEau.temperature", "ph": "parametresEau.pH", "gh": "parametresEau.gh", "volume": "parametresEau.volumeMinimum",
          "bac": "parametresEau.dimensionsBacMin", "taille": "caracteristiques.tailleAdulte", "longevite": "caracteristiques.esperanceDeVie",
          "groupe": "comportement.tailleGroupe", "difficulte": "niveauDifficulte", "regime": "alimentation", "social": "comportement.sociabilite",
          "caractere": "comportement.sociabilite", "region": "origine.region", "nom": "nom"}
MOTS = {"temperature": "température {} °C", "ph": "pH {}", "gh": "dureté totale {} °dGH", "volume": "volume minimum : {} litres",
        "bac": "base du bac : {} cm", "taille": "taille maximale {} cm", "longevite": "espérance de vie : {} ans", "groupe": "groupe d'au moins {} individus",
        "difficulte": "difficulté : {}", "regime": "régime alimentaire : {}", "social": "vie sociale : {}", "caractere": "caractère : {}", "region": "répartition d'origine : {}", "nom": "nom commun français : {}"}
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
        x["id"] = f"R{1001 + len(faits)}"  # forme acceptée par la chaîne (agents.ID_FAIT) ; 1001+ = chiffres du programme
        faits.append({"id": x["id"], "champ": cible.split(".")[0], "cible": cible, "extrait": x["extrait"], "url": x["url"],
                      "valeur": ("dans la nature : " if nature else "") + MOTS[x["champ"]].format(texte(x["v"])),
                      "rang": web.rang_source(x["url"]) or "C", "par_script": True})
    ETAT["R"], ETAT["notes"] = sans.comparer([x for x in brut if "id" in x])
    return faits


def chercher(entree, **k):
    ETAT["atlas"] = (entree.get("api") or {}).get("aquaristatlas") or {}
    return {"moteur": "script", "famille": "script", "sortie": {"changements": [], "sources_candidates": []}}


def extraire(espece, champs, pages, **k):
    return {"acceptes": [], "rejetes": [], "moteur": "programme expert", "famille": "script"}


_recettes = cf.faits_recettes


def faits_recettes(pages, deja):
    """Les faits du programme remplacent les anciennes lectures par script des mêmes cases."""
    nouveaux = faits_programme(pages, ETAT.get("atlas") or {})
    ETAT["idees"], ETAT["pas_compris"] = expert.lire(pages)
    ETAT["lieux_douteux"] = sans.lieux_douteux(pages)
    textes, deja_vus = {p["url"]: p["texte"] for p in pages}, {}
    for x in ETAT["idees"]:
        cle = (x["case"], x["cle"], x["extrait"], x["url"])
        extrait = elargir(x["extrait"], textes[x["url"]])
        if not web.extrait_present(extrait, textes[x["url"]]):
            continue
        if cle not in deja_vus:
            deja_vus[cle] = f"R{2001 + len(deja_vus)}"  # 2001+ = idées du programme expert
            cond = ", ".join(v for v in (x.get("quand"), x.get("entre"), "parfois" if x.get("peut") else "") if v)
            nouveaux.append({"id": deja_vus[cle], "champ": CASES[x["case"]], "valeur": f"{x['case']} : {x['cle']}" + (f" ({cond})" if cond else ""),
                             "extrait": extrait[:600], "url": x["url"], "rang": web.rang_source(x["url"]) or "C", "idee": True})
        x["id"] = deja_vus[cle]
    vus = {(f["url"], f["cible"]) for f in nouveaux if f.get("cible")}
    deja[:] = [f for f in deja if not (f.get("par_script") and (f["url"], cf.cible_fait(f)) in vus)]
    return nouveaux + [f for f in _recettes(pages, deja) if (f["url"], f["cible"]) not in vus]


def soutient(c, v, w):
    """La source dit-elle bien la valeur retenue (ou une valeur qui la contient) ? Sinon elle n'est pas citée comme preuve."""
    if c in ("temperature", "ph", "gh"):
        return w[0] <= v[0] and v[1] <= w[1]
    if c == "bac":
        return tuple(w[:2]) == tuple(v[:2])
    if c == "taille":
        return .9 * v <= w <= v
    if c in ("groupe", "volume"):
        return w >= v if c == "volume" else w == v
    if c == "longevite":
        return w[0] >= v[0] and w[1] <= v[1]
    return w == v


PLUS_DE = re.compile(r"\b(?:plus de|au-delà de|over|more than|in excess of|at least|au moins)\s*\d", re.I)


def plus_de(ids, faits):
    """« peuvent vivre plus de 5 ans » ne veut pas dire « 5 ans » (refus justifié du Sénat, essai n° 2)."""
    l = [f["extrait"] for f in faits if f["id"] in ids]
    return bool(l) and all(PLUS_DE.search(x) for x in l)


def ecrire_par_script(fiche, appuis, faits):
    """Remplace l'écriture par modèles : la valeur comparée par le programme, avec les seules sources qui la soutiennent."""
    R, notes = ETAT.get("R") or {}, []
    for c in ("temperature", "ph", "gh", "volume", "bac", "taille", "longevite", "groupe", "difficulte"):
        v, ids = choix(c)
        if v is None:
            continue
        t = texte(v)
        phrase = {"temperature": f"{t} °C", "ph": t, "gh": f"{t} °dGH", "volume": f"{t} litres", "bac": f"{t} cm", "taille": f"Jusqu'à {t} cm",
                  "longevite": ("Plus de " if plus_de(ids, faits) else "") + f"{t.replace(' - ', ' à ')} ans", "groupe": f"Au moins {t} individus", "difficulte": t}[c]
        if R[c].get("nature"):
            phrase += f" (dans la nature : {texte(R[c]['nature'])}{ {'temperature': ' °C', 'gh': ' °dGH'}.get(c, '')})"
        if c == "taille":
            sl = any(re.search(r"\d cm SL\b", f["extrait"]) for f in faits if f["id"] in ids)
            if R[c].get("autres"):
                phrase += f"{' sans la queue' if sl else ''} (FishBase) ; jusqu'à {texte(R[c]['autres'])} cm selon d'autres sources"
            elif sl:
                phrase += " (longueur sans la queue)"
        if c == "groupe" and R[c].get("fishbase"):
            a, b = R[c]["fishbase"], v
            phrase = f"Au moins {a} individus (FishBase) ; d'autres sources en conseillent au moins {b}"
        cible = CIBLES[c]
        cf._poser(fiche, cible, phrase)
        appuis[:] = [a for a in appuis if a["champ"] != cible] + [{"champ": cible, "faits": ids}]
        notes.append(f"{cible} : {phrase} ({', '.join(ids)}) {R[c]['com']}")
    return notes


CHIFFRES = {CIBLES[c] for c in ("temperature", "ph", "gh", "volume", "bac", "taille", "longevite", "groupe", "difficulte")}
def choix(c):
    """(valeur écrite, identifiants des faits qui la disent) pour une case chiffrée, ou (None, [])."""
    r = (ETAT.get("R") or {}).get(c)
    if not r:
        return None, []
    v = r["v"]
    ids = [x["id"] for x in r["sources"] if x["champ"] == c and (soutient(c, v, x["v"]) or c == "groupe" and x["v"] == r.get("fishbase") or c == "taille" and x["v"] == r.get("autres") or r.get("nature") and x["v"] == r["nature"])]
    directes = [x for x in r["sources"] if x["champ"] == c]
    if c == "volume" and not ids and directes:  # volume calculé depuis les dimensions : on garde le plus grand volume ÉCRIT par un site
        v = max(x["v"] for x in directes)
        ids = [x["id"] for x in directes if x["v"] == v]
    return (v, ids) if ids else (None, [])


CASES = {"decor": "amenagement", "caractere": "comportement", "cohabitation": "comportement", "repas": "alimentation", "reproduction": "reproduction",
         "sexes": "caracteristiques", "milieu": "origine", "zone": "caracteristiques"}


def zone_connue(nom, famille):
    """Zone de nage des poissons du même genre (2 fiches), sinon de la même famille (4 fiches), si 80 % sont d'accord."""
    genre, fam = [], []
    for f in (RACINE / "data/especes/poisson").glob("*.json"):
        if f.name.startswith("_"):
            continue
        d = json.loads(f.read_text(encoding="utf-8"))
        z = [t for t in d.get("filtres") or [] if t in ("Fond", "Surface", "Pleine eau")]
        if len(z) == 1 and d["nomScientifique"] != nom:
            (genre if d["nomScientifique"].split()[0] == nom.split()[0] else fam if d.get("famille") == famille else []).append(z[0])
    for l, n_min in ((genre, 2), (genre + fam, 4)):
        haut = collections.Counter(l).most_common(1)
        if len(l) >= n_min and haut[0][1] >= .8 * len(l):
            return haut[0][0]
    return None


def rediger(espece, faits, modele, **k):
    """La fiche est écrite par le programme expert (outils/expert.py), à partir des faits seulement. Même forme de réponse que
    CADMOS : la suite de la chaîne (preuves, Sénat, contrôleurs, réécriture) ne change pas."""
    par_id, R = {f["id"]: f for f in faits}, ETAT["R"]
    famille = (R.get("famille") or {}).get("v")
    S = expert.raisonner(ETAT["idees"], R, zone_connue(espece, famille))
    fiche, appuis, contraires = {"nom": "", "redigePar": "conseil-ia", "miseAJour": datetime.date.today().isoformat(), "filtres": expert.filtres(S, R)}, [], {}

    def poser(champ, texte_, ids):
        ids = [i for i in dict.fromkeys(ids) if i in par_id]
        if texte_ and ids:
            cf._poser(fiche, champ, texte_)
            appuis.append({"champ": champ, "faits": ids})

    du_programme = lambda *cs: [x["id"] for c in cs for x in (R.get(c) or {}).get("sources", []) if x["v"] == R[c]["v"] or (c == "regime" and "mnivore" in str(R[c]["v"]))]
    for champ, x in S.items():
        if champ[0] == "_":
            continue
        plus = {"alimentation": du_programme("regime"), "comportement.sociabilite": du_programme("social", "caractere")}.get(champ, [])
        poser(champ, x["texte"], [y["id"] for y in x["idees"] if "id" in y] + plus)
    region = [f for f in faits if cf.cible_fait(f) == "origine.region"]
    for f in region:
        lieu = sans.origine(f["extrait"], ETAT.get("lieux_douteux") or ())
        if lieu:
            poser("origine.region", lieu, [f["id"]])
            break
    noms = [f for f in faits if cf.cible_fait(f) == "nom"]
    if noms:
        poser("nom", noms[0]["valeur"].split(" : ", 1)[1], [noms[0]["id"]])
    zone = [x["id"] for x in (S.get("caracteristiques.zoneDeNage") or {}).get("idees", [])]
    appuis.append({"champ": "filtres", "faits": [i for i in dict.fromkeys(zone + du_programme("regime", "social")) if i in par_id]})
    appuis = [a for a in appuis if a["faits"]]
    for c in ("temperature", "ph", "gh", "volume", "bac", "taille", "longevite", "groupe", "difficulte"):
        v, ids = choix(c)
        autres = [f["id"] for f in faits if f.get("par_script") and cf.cible_fait(f) == CIBLES[c] and f["id"] not in ids]
        if v is not None and autres:
            contraires[CIBLES[c]] = autres
    return {"sortie": {"fiche": fiche, "appuis": appuis, "manques": ETAT["notes"], "tri": []}, "moteur": "programme expert", "famille": "script",
            "contraires": contraires, "completes": [], "essais": 1}


def traduire(faits, famille=None, **k):
    """Rien à traduire : le programme reconnaît des idées et écrit directement en français."""
    return {"acceptes": faits, "rejetes": [], "corriges": 0, "moteur": None}


# Accord de Harry du 2026-12-31 (« si ça ne nuit pas à la qualité, oui ») : essayé ici seulement ; gardé seulement si le banc
# (outils/banc_senat.py) montre qu'il ne laisse pas passer plus de phrases fausses.
CONSIGNE_PRECISEE = False
PRECISION = (
    "\n\nPRÉCISION. Tu es consulté justement parce que l'information n'a qu'un appui partiel : « une seule source », « rang B » "
    "ou « il faudrait deux sources » ne sont PAS à eux seuls des raisons de voter « non ». Compare plutôt le texte à publier "
    "aux passages, élément par élément : chaque nombre, chaque mot, chaque espèce citée, qui est le mâle et qui est la femelle. "
    "Vote « non » dès qu'il y a un vrai problème : élément absent des passages, nombre différent, sens inversé, phrase qui parle "
    "d'une autre espèce, contradiction entre passages, risque pour l'animal. Dis alors lequel. Niveaux de difficulté du site : "
    "facile = Débutant, modéré = Intermédiaire, difficile = Expert.")


def brancher():
    agents.chercher, agents.extraire, agents.traduire, agents.rediger = chercher, extraire, traduire, rediger
    cf.faits_recettes, cf.ecrire_par_script = faits_recettes, ecrire_par_script
    import senat
    if CONSIGNE_PRECISEE and PRECISION not in senat.CONSIGNE_SENATEUR:
        senat.CONSIGNE_SENATEUR += PRECISION
    vrai = senat.voter_lot

    def voter_lot(items, *a, **k):  # même vote ; seules les raisons écrites et les plaidoiries sont gardées en plus
        r = vrai(items, *a, **k)
        ETAT.setdefault("votes", {}).update({i["champ"]: {"valeur": i["valeur"], **(r.get(i["champ"]) or {})} for i in items})
        return r
    senat.voter_lot = voter_lot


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
    if nom.startswith("BANC"):
        import banc_senat
        return banc_senat.main(sortie, Compteur(90), PRECISION)
    brancher()
    modele = json.loads(next(p for p in sorted((RACINE / "data/especes/poisson").glob("*.json")) if not p.name.startswith("_")).read_text(encoding="utf-8"))
    rapports = []
    for espece in [x.strip() for x in nom.splitlines() if x.strip()]:  # une espèce par ligne
        ETAT.clear()
        compteur = Compteur()
        r = cf.lancer(espece, "poisson", modele, outils={"demander": compteur}, racine=sortie)
        r["requetes_ia"] = {"total": compteur.n, "detail": dict(compteur.par)}
        r["programme"] = {"notes": ETAT.get("notes"), "pas_compris": ETAT.get("pas_compris"), "votes": ETAT.get("votes"), "lieux_douteux": sorted(ETAT.get("lieux_douteux") or []),
                          "cases": {c: {"v": x["v"], "com": x["com"]} for c, x in (ETAT.get("R") or {}).items()}}
        rapports.append(r)
        (sortie / "rapport.json").write_text(json.dumps(rapports, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        print(f"\n{espece} : {r['etat']} ({r['etape']}), {compteur.n} requêtes d'IA")
        print("\n".join(f"  - {x}" for x in r["raisons"]))
        print(json.dumps(dict(compteur.par), ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
