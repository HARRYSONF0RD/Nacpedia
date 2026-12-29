"""La forge (principe du fondateur, 2026-12-29) : PROMÉTHÉE fabrique et répare les outils de lecture, sans écrire de code.

Une nuit = au plus un outil :
  1. le script choisit le travail : une recette muette (à réparer), sinon un site reconnu souvent lu et encore sans recette ;
  2. PROMÉTHÉE reçoit de vraies pages et les blocs (outils/briques.py), et écrit une RECETTE ;
  3. EXAMEN par script, que PROMÉTHÉE ne peut pas changer : recette valide, valeurs trouvées sur au moins PAGES_MIN pages de
     plusieurs espèces, valeurs qui diffèrent d'une page à l'autre, accord avec les autres sources quand elles existent ;
  4. ALÉTHEIA, d'une autre famille de modèle, relit chaque valeur face à la page ; un seul « non » refuse l'outil ;
  5. NÉMÉSIS et MOMOS votent : il faut deux oui ;
  6. l'outil entre en service dans etat/recettes.json. L'ancienne version est gardée ; si le nouvel outil devient muet, elle revient.
Les blocs, l'examen et les recettes du fondateur (data/recettes/) sont dans le Coffre-fort : la forge ne peut pas y toucher.

  python outils/forge.py etat
"""
import json
import re
import sys
from datetime import date, timedelta
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "outils"))
import briques  # noqa: E402
import igph  # noqa: E402
import validateur  # noqa: E402
import web  # noqa: E402
from agent import Agent, ErreurAgent  # noqa: E402

ETAT = briques.RECETTES_FORGE
PAGES_MIN = 3
ESSAIS = 2
TRAVAUX_PAR_NUIT = 8  # un site qui ne parle pas du champ est écarté par script, sans IA ; un seul outil fabriqué par nuit
# Texte libre, déjà lu par script, ou site de noms et de statuts : aucune valeur d'élevage à y lire.
SANS_ELEVAGE = re.compile(r"wiki|fishbase|gbif|marinespecies|itis\.gov|inaturalist|iucn|cites|speciesplus|eur-lex|europa\.eu|legifrance|doi\.org|catalogueoflife|reptile-database|amphibiaweb|powo|kew\.org|worldfloraonline|calacademy")
REPOS_JOURS = 21  # après un échec, le même travail attend
# Champs qu'un outil peut lire, avec les bornes du vraisemblable (imposées : un outil ne choisit pas les siennes).
CIBLES = {"parametresEau.temperature": (0, 40, "{min} - {max} °C"), "parametresEau.pH": (3, 10, "pH {min} - {max}"),
          "parametresEau.gh": (0, 40, "{min} - {max} °dGH"), "caracteristiques.tailleAdulte": (0.5, 200, "{max} cm"),
          "parametresEau.volumeMinimum": (5, 5000, "{min} litres")}

# La page parle-t-elle du champ ? (script, avant toute requête d'IA)
INDICES = {"parametresEau.temperature": r"\d\s*°\s*[CF]\b", "parametresEau.pH": r"\bpH\b\W{0,20}\d", "parametresEau.gh": r"\d\s*°?\s*d?GH\b|\d\s*dH\b|hardness|duret[ée]",
           "caracteristiques.tailleAdulte": r"(?:size|length|taille|longueur)\W[^\n]{0,40}\d", "parametresEau.volumeMinimum": r"\d\s*(?:litres|gallons?|gal\b|l\b)"}

SCHEMA = {"type": "object", "required": ["blocs"], "additionalProperties": False, "properties": {
    "blocs": {"type": "array", "minItems": 2, "maxItems": briques.BLOCS_MAX, "items": {
        "type": "object", "required": ["bloc"], "properties": {"bloc": {"enum": list(briques.BLOCS)}}}},
    "explication": {"type": "string", "maxLength": 400}}}
CONSIGNE = """FABRIQUE UN OUTIL DE LECTURE. Tu n'écris pas de code : tu assembles des blocs, dans l'ordre.
Blocs : `apres` {etiquette, rang?, longueur?} se place après la énième apparition d'un texte EXACT de la page ; `ligne_suivante`
{etiquette} prend la ligne après une ligne qui ne contient que l'étiquette ; `nombre` lit un nombre ; `intervalle` lit « a - b » ;
`convertir` {vers: F_vers_C | gallons_vers_litres | pouces_vers_cm | mm_vers_cm | ppm_vers_dH} ; `exiger` {texte} impose une unité ;
`bornes` {min, max} (les valeurs données dans `bornes`) ; `phrase` {modele} (le modèle donné) termine toujours.
Le premier bloc est `apres` ou `ligne_suivante`. L'étiquette doit être la même sur TOUTES les pages : jamais le nom de l'espèce ni
une valeur. Si la page donne plusieurs unités ou un relevé naturel et un conseil d'aquarium, vise le conseil d'aquarium.
Corrige exactement les `refus_precedents`."""
SCHEMA_AVIS = {"type": "object", "required": ["avis"], "additionalProperties": False, "properties": {"avis": {"type": "array", "items": {
    "type": "object", "required": ["page", "juste", "raison"], "additionalProperties": False,
    "properties": {"page": {"type": "string"}, "juste": {"type": "boolean"}, "raison": {"type": "string", "minLength": 5, "maxLength": 300}}}}}}
SCHEMA_VOTE = {"type": "object", "required": ["oui", "raison"], "additionalProperties": False,
               "properties": {"oui": {"type": "boolean"}, "raison": {"type": "string", "minLength": 15, "maxLength": 300}}}


def lire(racine=RACINE):
    try:
        e = json.loads((Path(racine) / ETAT).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        e = {}
    return {"recettes": [], "anciennes": [], "essais": [], **e}


def _ecrire(e, racine):
    f = Path(racine) / ETAT
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(e, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


def adresses(racine=RACINE):
    """{hôte: {champ: [(adresse, espèce)]}} : pages déjà citées par les fiches, pour les champs qui ont une valeur."""
    sortie = {}
    for p in sorted((Path(racine) / "data" / "especes" / "poisson").glob("*.json")):
        if p.name.startswith("_"):
            continue
        f = json.loads(p.read_text(encoding="utf-8"))
        for s in (f.get("sources") or {}).get("informations") or []:
            u = s.get("lien") or ""
            if web.rang_source(u):
                sortie.setdefault(web.hote_de(u), []).append((u, p.stem))
    return sortie


def choisir(racine, jour, muettes=()):
    """Travail de la nuit : {"hote", "cible", "raison", "remplace"?} ou None."""
    e, recettes = lire(racine), briques.charger(racine)
    limite = (date.fromisoformat(jour) - timedelta(days=REPOS_JOURS)).isoformat()
    recents = {(x["hote"], x["cible"]) for x in e["essais"] if x["date"] > limite}
    for r in recettes:
        if r["id"] in muettes and r["cible"] in CIBLES and (r["hote"], r["cible"]) not in recents:
            return {"hote": r["hote"], "cible": r["cible"], "raison": f"la recette {r['id']} ne lit plus rien", "remplace": r["id"]}
    faites = {(r["hote"], r["cible"]) for r in recettes}
    par_hote = sorted(adresses(racine).items(), key=lambda x: -len(x[1]))
    for hote, pages in par_hote:
        if len(pages) < 10 or SANS_ELEVAGE.search(hote):
            continue
        for cible in CIBLES:
            if (hote, cible) not in recents and not any(c == cible and (hote == h or hote.endswith("." + h)) for h, c in faites):
                return {"hote": hote, "cible": cible, "raison": f"{len(pages)} fiches citent ce site, aucun outil ne le lit pour ce champ"}
    return None


def _pages(travail, racine, lire_page, maximum=6):
    pages = []
    for u, espece in adresses(racine).get(travail["hote"], [])[:20]:
        if len(pages) >= maximum:
            break
        try:
            pages.append({"id": f"p{len(pages) + 1}", "url": u, "espece": espece, "texte": lire_page(u)["texte"]})
        except Exception:  # noqa: BLE001
            continue
    return pages


def examen(recette, pages):
    """Contrôle par script. Renvoie (valeurs lues, refus)."""
    refus = briques.verifier_recette(recette)
    if refus:
        return [], refus
    mini, maxi, _ = CIBLES[recette["cible"]]
    b = next((x for x in recette["blocs"] if x["bloc"] == "bornes"), None)
    if not b or b["min"] < mini or b["max"] > maxi:
        refus.append(f"bornes obligatoires, entre {mini} et {maxi}")
    for x in recette["blocs"]:
        t = str(x.get("etiquette") or "").lower()
        if t and any(m in t for p in pages for m in p["espece"].split("-") if len(m) > 3):
            refus.append("l'étiquette contient le nom d'une espèce")
        if any(c.isdigit() for c in t):
            refus.append("l'étiquette contient un chiffre")
    lus = [{"page": p["id"], "espece": p["espece"], **r} for p in pages if (r := briques.executer(recette, p["texte"]))]
    if len(lus) < PAGES_MIN:
        refus.append(f"{len(lus)} page(s) lue(s) sur {len(pages)}, il en faut {PAGES_MIN}")
    elif len({(x.get("min"), x.get("max")) for x in lus}) < 2:
        refus.append("la même valeur partout : l'outil lit sans doute un texte fixe du site")
    return lus, sorted(set(refus))


def ecart_aux_fiches(lus, cible, racine):
    """Part des valeurs lues qui ne croisent pas du tout la valeur déjà publiée (autre source) de la même espèce."""
    import agents
    loin = compares = 0
    for x in lus:
        p = next((Path(racine) / "data" / "especes" / "poisson").glob(f"{x['espece']}.json"), None)
        v = validateur._valeur(json.loads(p.read_text(encoding="utf-8")), cible) if p else None
        nombres = [float(n) for n in agents._nombres(str(v).split("(")[0])] if isinstance(v, str) else []
        if nombres and "min" in x:
            compares += 1
            loin += x["max"] < min(nombres) * 0.8 or x["min"] > max(nombres) * 1.25
    return loin, compares


def nuit(ctx, lire_page=None):
    racine, jour = Path(ctx["racine"]), ctx["date"][:10]
    if igph.stop_actif(racine):
        return "STOP actif"
    try:
        alertes = json.loads((racine / "etat" / "entretien" / "alertes.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        alertes = {}
    muettes = {a["cible"] for x in alertes.values() for a in x if a["sujet"] in ("recette muette", "recette invalide")}
    revenues = retour_ancienne(racine, muettes)
    if revenues:
        return "ancien outil remis en service : " + ", ".join(revenues)
    issue = None
    for _ in range(TRAVAUX_PAR_NUIT):
        travail = choisir(racine, jour, muettes)
        if not travail:
            return "rien à faire : tous les sites utiles ont leurs outils"
        issue = fabriquer(travail, racine, jour, {"demander": ctx["demander"], "racine": racine}, lire_page or web.lire_page)
        e = lire(racine)
        if issue["etat"] != "reporté":  # une panne ou un quota ne met pas le travail au repos
            e["essais"] = (e["essais"] + [{"date": jour, "hote": travail["hote"], "cible": travail["cible"], **issue}])[-400:]
        if not issue.get("sans_ia"):
            break
        _ecrire(e, racine)
    if issue["etat"] == "adopté":
        r = issue["recette"]
        e["anciennes"] += [{**x, "retiree_le": jour, "remplacee_par": r["id"]} for x in e["recettes"] if (x["hote"], x["cible"]) == (r["hote"], r["cible"])]
        e["recettes"] = [x for x in e["recettes"] if (x["hote"], x["cible"]) != (r["hote"], r["cible"])] + [r]
    _ecrire(e, racine)
    igph.greffer("forge", f"outil {issue['etat']}", {"hote": travail["hote"], "cible": travail["cible"], "raison": issue.get("raison", "")[:200]}, racine=racine)
    return f"{travail['hote']} / {travail['cible']} : {issue['etat']}" + (f" ({issue['raison'][:160]})" if issue.get("raison") else "")


def retour_ancienne(racine, muettes):
    """Un outil de la forge devenu muet laisse la place à la version qu'il remplaçait."""
    e, faits = lire(racine), []
    for r in [x for x in e["recettes"] if x["id"] in muettes]:
        a = next((x for x in reversed(e["anciennes"]) if x.get("remplacee_par") == r["id"]), None)
        e["recettes"].remove(r)
        if a:
            e["anciennes"].remove(a)
            e["recettes"].append({k: v for k, v in a.items() if k not in ("retiree_le", "remplacee_par")})
            faits.append(a["id"])
    if faits or len(e["recettes"]) != len(lire(racine)["recettes"]):
        _ecrire(e, racine)
    return faits


def _utile(texte, cible):
    """Le passage autour du premier indice : assez pour trouver l'étiquette, sans envoyer toute la page."""
    m = re.search(INDICES[cible], texte, re.I)
    return texte[max(0, m.start() - 1500):m.start() + 1500]


def fabriquer(travail, racine, jour, k, lire_page):
    refuse = lambda raison: {"etat": "refusé", "raison": raison}
    pages = _pages(travail, racine, lire_page)
    if len(pages) < PAGES_MIN:
        return {**refuse(f"{len(pages)} page(s) lisible(s)"), "sans_ia": True}
    parlent = [p for p in pages if re.search(INDICES[travail["cible"]], p["texte"], re.I)]
    if len(parlent) < PAGES_MIN:
        return {**refuse(f"{len(parlent)} page(s) parlent de ce champ"), "sans_ia": True}
    pages = parlent
    mini, maxi, modele = CIBLES[travail["cible"]]
    n = len(lire(racine)["essais"]) + 1
    entree = {"champ": travail["cible"], "bornes": {"min": mini, "max": maxi}, "modele": modele, "refus_precedents": [],
              "pages": [{"id": p["id"], "texte": _utile(p["texte"], travail["cible"])} for p in pages[:3]]}
    refus, lus, recette, famille = ["aucune recette"], [], None, None
    for _ in range(ESSAIS):
        try:
            r = Agent("developpeur", "PROMÉTHÉE", SCHEMA, consigne=CONSIGNE, max_jetons=1500).lancer(entree, **k)
        except ErreurAgent as e:
            return {"etat": "reporté", "raison": str(e)[:200]}
        famille = r["famille"]
        recette = {"id": f"forge-{n}-{travail['hote'].split('.')[-2]}-{travail['cible'].split('.')[-1].lower()}", "hote": travail["hote"],
                   "champ": travail["cible"].split(".")[0], "cible": travail["cible"], "blocs": r["sortie"]["blocs"]}
        lus, refus = examen(recette, pages)
        if not refus:
            break
        entree["refus_precedents"] = refus[:6]
    if refus:
        return refuse("examen : " + " ; ".join(refus[:3]))
    loin, compares = ecart_aux_fiches(lus, travail["cible"], racine)
    if compares >= 3 and loin / compares > 0.34:
        return refuse(f"{loin} valeurs sur {compares} contredisent les autres sources")
    try:
        autour = lambda p, extrait: p["texte"][max(0, p["texte"].find(extrait) - 300):p["texte"].find(extrait) + 400]
        par = {p["id"]: p for p in pages}
        a = Agent("verificateur", "ALÉTHEIA", SCHEMA_AVIS, critique=True, consigne=(
            "CONTRÔLE D'UN OUTIL DE LECTURE. Pour chaque page, dis si la valeur lue est bien celle que le passage donne pour ce champ, dans "
            "la bonne unité, pour l'espèce de la page (`juste`). Un relevé d'autre chose (reproduction, taille du bac…) est faux.")).lancer(
            {"champ": travail["cible"], "lectures": [{"page": x["page"], "valeur": x["valeur"], "passage": autour(par[x["page"]], x["extrait"])} for x in lus]},
            exclure_familles=[famille], **k)["sortie"]["avis"]
        juges = {x["page"]: x for x in a}
        for x in lus:
            if not juges.get(x["page"], {}).get("juste"):
                return refuse(f"ALÉTHEIA : {x['page']} {juges.get(x['page'], {}).get('raison', 'non jugée')}")
        dossier = {"outil": recette, "raison": travail["raison"], "lectures": [{c: x[c] for c in ("espece", "valeur", "extrait")} for x in lus]}
        for fonction, nom in (("regulateur", "NÉMÉSIS"), ("avocat", "MOMOS")):
            v = Agent(fonction, nom, SCHEMA_VOTE, critique=True, consigne=(
                f"Tu es {nom}. VOTE SUR UN OUTIL déjà passé à l'examen et relu par ALÉTHEIA. Vote `oui` s'il sert les fiches et si son étiquette est "
                "assez précise pour ne pas lire autre chose un jour ; sinon non, avec la raison.")).lancer(dossier, exclure_familles=[famille], **k)["sortie"]
            if not v["oui"]:
                return refuse(f"{nom} : {v['raison']}")
    except ErreurAgent as e:
        return {"etat": "reporté", "raison": str(e)[:200]}
    return {"etat": "adopté", "recette": {**recette}, "lues": len(lus), "raison": f"{len(lus)} pages lues"}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    e_ = lire()
    print(f"{len(e_['recettes'])} outil(s) de la forge, {len(e_['essais'])} essai(s)")
    for x_ in e_["essais"][-10:]:
        print(f"- {x_['date']} {x_['hote']} {x_['cible']} : {x_['etat']} {x_.get('raison', '')[:120]}")
    print("Prochain travail :", choisir(RACINE, date.today().isoformat()))
