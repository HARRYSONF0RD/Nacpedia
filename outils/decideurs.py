"""Étape 8 : les rôles propres de deux votants du conseil, en plus de leur vote (outils/seance.py).

  CLIO  (analyste)  résume les stats de la semaine (outils/stats.py) en constat chiffré
  MÉTIS (stratege)  propose 3 à 5 actions pour la semaine à partir du constat et des idées votées

Les scripts de ce fichier (sans IA) refusent la réponse si :
- CLIO : un indicateur n'existe pas dans les stats, sa valeur n'est pas recopiée telle quelle, un nombre d'une phrase
  ne figure pas dans les stats (aucun calcul, aucune estimation), une fiche « faible » n'est pas dans les stats ;
- MÉTIS : un appui n'est ni un indicateur du constat ni une idée votée, une action porte une idée écartée ou inconnue,
  la mieux classée des idées retenues manque, plus d'un grand chantier (section ou fonction), nombre inventé.
Comme pour le planning : 2 essais, les refus du script sont renvoyés à l'agent ; ensuite (None, refus) et rien n'est retenu.
"""
import re
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "outils"))
from agent import Agent  # noqa: E402
import igph  # noqa: E402

TEXTE = {"type": "string", "minLength": 10}
ESSAIS_SCRIPT = 2
TYPES_ACTION = ["fiches", "mise-a-jour", "idee", "correction", "entretien"]
TYPES_CHANTIER = ("section", "fonction")

ANALYSTE = Agent("analyste", "CLIO", {
    "type": "object", "required": ["constat", "resume"], "additionalProperties": False,
    "properties": {
        "constat": {"type": "array", "minItems": 3, "maxItems": 12, "items": {
            "type": "object", "required": ["indicateur", "valeur", "phrase"],
            "properties": {"indicateur": {"type": "string", "minLength": 3}, "valeur": {"type": ["integer", "number", "string"]},
                           "phrase": TEXTE}}},
        "pages_faibles": {"type": "array", "maxItems": 10, "items": {
            "type": "object", "required": ["fiche", "raison"], "properties": {"fiche": {"type": "string"}, "raison": TEXTE}}},
        "indisponible": {"type": "array", "items": {"type": "string"}},
        "resume": {"type": "string", "minLength": 30, "maxLength": 1200}}})

STRATEGE = Agent("stratege", "MÉTIS", {
    "type": "object", "required": ["actions", "resume"], "additionalProperties": False,
    "properties": {
        "actions": {"type": "array", "minItems": 3, "maxItems": 5, "items": {
            "type": "object", "required": ["titre", "type", "pourquoi", "appuis", "mesure"],
            "properties": {"titre": {"type": "string", "minLength": 3, "maxLength": 120}, "type": {"enum": TYPES_ACTION},
                           "idee": {"type": "string"}, "pourquoi": TEXTE,
                           "appuis": {"type": "array", "minItems": 1, "items": {"type": "string"}}, "mesure": TEXTE}}},
        "resume": {"type": "string", "minLength": 20, "maxLength": 1000}}})


# --- Nombres : aucun chiffre ne peut apparaître s'il n'est pas dans les données reçues ------------

_NOMBRE = re.compile(r"\d{1,3}(?:[  ]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?")


def _norme(n):
    n = re.sub(r"[  ]", "", n).replace(",", ".")
    if "." in n:
        n = n.rstrip("0").rstrip(".")
    return n.lstrip("0") or "0"


def nombres(texte):
    return {_norme(n) for n in _NOMBRE.findall(str(texte or ""))}


def nombres_de(objet):
    """Tous les nombres d'un objet JSON (valeurs ET clés : « plus_de_6_mois » autorise « 6 mois »)."""
    if isinstance(objet, dict):
        return set().union(set(), *(nombres(k) | nombres_de(v) for k, v in objet.items()))
    if isinstance(objet, (list, tuple)):
        return set().union(set(), *(nombres_de(v) for v in objet))
    if isinstance(objet, bool) or objet is None:
        return set()
    return nombres(objet)


def inventes(textes, autorises):
    """Nombres des textes absents des nombres autorisés (triés)."""
    return sorted(set().union(set(), *(nombres(t) for t in textes)) - autorises)


def valeur_a(stats, chemin):
    """Valeur au chemin « contenu.par_fichier.poisson » (index numériques permis). KeyError si absent."""
    v = stats
    for morceau in chemin.split("."):
        if isinstance(v, dict) and morceau in v:
            v = v[morceau]
        elif isinstance(v, list) and morceau.isdigit() and int(morceau) < len(v):
            v = v[int(morceau)]
        else:
            raise KeyError(chemin)
    return v


# --- CLIO ------------------------------------------------------------------------------------------

def verifier_constat(sortie, stats):
    refus = []
    autorises = nombres_de(stats)
    for c in sortie["constat"]:
        try:
            vraie = valeur_a(stats, c["indicateur"])
        except KeyError:
            refus.append(f"indicateur « {c['indicateur']} » absent des stats")
            continue
        if isinstance(vraie, (dict, list)):
            refus.append(f"indicateur « {c['indicateur']} » : c'est un groupe, donne une valeur précise")
        elif c["valeur"] != vraie and str(c["valeur"]).strip() != str(vraie).strip():
            refus.append(f"indicateur « {c['indicateur']} » : valeur {c['valeur']!r} au lieu de {vraie!r} (recopie la valeur des stats)")
    textes = [c["phrase"] for c in sortie["constat"]] + [sortie["resume"]] + [p["raison"] for p in sortie.get("pages_faibles", [])]
    faux = inventes(textes, autorises)
    if faux:
        refus.append(f"nombre(s) absent(s) des stats : {', '.join(faux)} (aucun calcul ni estimation)")
    connues = _textes_de(stats)
    for p in sortie.get("pages_faibles", []):
        if p["fiche"] not in connues:
            refus.append(f"fiche faible « {p['fiche']} » absente des stats")
    return refus


def _textes_de(objet):
    if isinstance(objet, dict):
        return set().union(set(), *(_textes_de(v) for v in objet.values()))
    if isinstance(objet, list):
        return set().union(set(), *(_textes_de(v) for v in objet))
    return {objet} if isinstance(objet, str) else set()


def constat(stats, racine=RACINE, **k):
    """stats = sortie de outils/stats.py (collecter). Renvoie (constat, refus) ; constat None si refusé deux fois."""
    refus = []
    for _ in range(ESSAIS_SCRIPT):
        r = ANALYSTE.lancer({"stats": stats, "refus_precedents": refus}, racine=racine, **k)
        refus = verifier_constat(r["sortie"], stats)
        if not refus:
            igph.greffer("CLIO", "constat de la semaine", {"semaine": stats.get("semaine"),
                                                           "indicateurs": [c["indicateur"] for c in r["sortie"]["constat"]]}, racine=racine)
            return r["sortie"], []
    igph.greffer("CLIO", "constat refusé par script", {"refus": refus[:10]}, racine=racine)
    return None, refus


# --- MÉTIS -----------------------------------------------------------------------------------------

def verifier_actions(sortie, constat_clio, resultats, idees=()):
    """resultats = classement de outils/conseil.py (retenues d'abord) ; idees = idées de la séance (pour leur type)."""
    refus = []
    retenues = [r["id"] for r in resultats if r.get("retenue")]
    ecartees = {r["id"] for r in resultats if not r.get("retenue")}
    type_de = {i["id"]: i.get("type") for i in idees}
    indicateurs = {c["indicateur"] for c in constat_clio["constat"]}
    for a in sortie["actions"]:
        for ap in a["appuis"]:
            if ap not in indicateurs and ap not in retenues and ap not in ecartees:
                refus.append(f"action « {a['titre']} » : appui « {ap} » inconnu (ni indicateur du constat, ni idée votée)")
        idee = a.get("idee")
        if a["type"] == "idee" and not idee:
            refus.append(f"action « {a['titre']} » : de type idee sans identifiant d'idée")
        if idee and idee in ecartees:
            refus.append(f"action « {a['titre']} » : l'idée « {idee} » a été écartée par le vote")
        elif idee and idee not in retenues:
            refus.append(f"action « {a['titre']} » : idée « {idee} » inconnue")
    portees = [a.get("idee") for a in sortie["actions"] if a.get("idee") in retenues]
    if retenues and retenues[0] not in portees:
        refus.append(f"la mieux classée des idées retenues (« {retenues[0]} ») manque aux actions")
    chantiers = {i for i in portees if type_de.get(i) in TYPES_CHANTIER}
    if len(chantiers) > 1:
        refus.append(f"plusieurs grands chantiers la même semaine ({', '.join(sorted(chantiers))}) : un seul à la fois")
    autorises = nombres_de(constat_clio) | nombres_de([{"titre": r.get("titre"), "score": r.get("score")} for r in resultats])
    textes = [x for a in sortie["actions"] for x in (a["titre"], a["pourquoi"], a["mesure"])] + [sortie["resume"]]
    faux = inventes(textes, autorises)
    if faux:
        refus.append(f"nombre(s) absent(s) du constat et des idées : {', '.join(faux)}")
    return refus


def actions(constat_clio, resultats, idees=(), pages=None, racine=RACINE, **k):
    """Renvoie (actions, refus) ; actions None si refusées deux fois."""
    votees = [{"id": r["id"], "titre": r.get("titre"), "retenue": r.get("retenue"), "score": r.get("score"),
               "type": next((i.get("type") for i in idees if i["id"] == r["id"]), None)} for r in resultats]
    entree = {"constat": constat_clio, "idees_votees": votees, "pages": pages or []}
    refus = []
    for _ in range(ESSAIS_SCRIPT):
        r = STRATEGE.lancer({**entree, "refus_precedents": refus}, racine=racine, **k)
        refus = verifier_actions(r["sortie"], constat_clio, resultats, idees)
        if not refus:
            igph.greffer("MÉTIS", "actions de la semaine", {"actions": [a["titre"] for a in r["sortie"]["actions"]]}, racine=racine)
            return r["sortie"], []
    igph.greffer("MÉTIS", "actions refusées par script", {"refus": refus[:10]}, racine=racine)
    return None, refus


def decider(stats, resultats, idees=(), pages=None, racine=RACINE, **k):
    """Après la séance : constat de CLIO puis actions de MÉTIS. Renvoie {"constat", "actions", "refus"}."""
    c, refus = constat(stats, racine=racine, **k)
    if c is None:
        return {"constat": None, "actions": None, "refus": [f"CLIO : {r}" for r in refus]}
    a, refus = actions(c, resultats, idees, pages, racine=racine, **k)
    return {"constat": c, "actions": a, "refus": [f"MÉTIS : {r}" for r in refus]}
