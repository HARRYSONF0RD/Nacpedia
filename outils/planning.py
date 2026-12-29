"""Le planning de MÉTIS (métier planificateur, CHRONOS jusqu'au 2026-12-29 ; étape 8) : l'agent propose le planning, ce script le refuse s'il déborde des limites du plan.

Limites (PLAN.md section 5, « Autonomie ») :
- capacité : au plus 70 % de ce que le conseil a réellement produit en moyenne sur les 4 dernières semaines
  (au départ, rodage : 2 fiches par semaine et aucun chantier) ;
- du contenu chaque semaine, et un seul grand chantier à la fois ;
- au plus 1 nouvelle section par mois et 1 chantier de code par semaine ;
- chaque étape tient en une nuit (≤ 90 min) et ses dépendances sont planifiées avant elle ;
- une idée bloquée 3 semaines revient au vote.
"""
import sys
from datetime import date, timedelta
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "outils"))
from agent import Agent  # noqa: E402

MARGE = 0.70
NUIT_MIN = 90
RODAGE = {"fiches": 2, "chantiers": 0}
SEMAINES_BLOCAGE = 3
TEXTE = {"type": "string", "minLength": 3}

PLANIFICATEUR = Agent("stratege", "MÉTIS", metier="planificateur", schema={
    "type": "object", "required": ["semaines"], "properties": {"semaines": {"type": "array", "minItems": 1, "maxItems": 8, "items": {
        "type": "object", "required": ["debut", "etapes"],
        "properties": {"debut": {"type": "string", "pattern": r"^\d{4}-\d{2}-\d{2}$"}, "etapes": {"type": "array", "items": {
            "type": "object", "required": ["id", "type", "minutes"],
            "properties": {"id": TEXTE, "type": {"enum": ["fiche", "mise-a-jour", "section", "code", "autre"]},
                           "chantier": {"type": "string"}, "minutes": {"type": "integer", "minimum": 5},
                           "apres": {"type": "array", "items": {"type": "string"}}}}}}}},
        "resume": {"type": "string"}}})


def capacite(historique, rodage=False):
    """historique = [{"fiches": n, "chantiers": n}] des semaines passées (les plus récentes à la fin)."""
    if rodage or not historique:
        return dict(RODAGE)
    recentes = historique[-4:]
    moy = lambda k: sum(s.get(k, 0) for s in recentes) / len(recentes)
    return {"fiches": max(1, int(moy("fiches") * MARGE)), "chantiers": int(moy("chantiers") * MARGE + 0.5)}


def verifier(planning, cap, sections_du_mois=0):
    """Renvoie la liste des refus (vide = planning acceptable)."""
    refus, faites, sections = [], set(), sections_du_mois
    mois_courant = None
    for s in planning["semaines"]:
        etapes = s["etapes"]
        mois = s["debut"][:7]
        if mois != mois_courant:
            if mois_courant is not None:
                sections = 0
            mois_courant = mois
        fiches = sum(1 for e in etapes if e["type"] in ("fiche", "mise-a-jour"))
        chantiers = {e.get("chantier") for e in etapes if e["type"] in ("section", "code") and e.get("chantier")}
        if fiches == 0:
            refus.append(f"semaine du {s['debut']} : aucun contenu (il faut des fiches chaque semaine)")
        if fiches > cap["fiches"]:
            refus.append(f"semaine du {s['debut']} : {fiches} fiches pour une capacité de {cap['fiches']}")
        if len(chantiers) > 1:
            refus.append(f"semaine du {s['debut']} : plusieurs chantiers en même temps ({', '.join(sorted(chantiers))})")
        if len(chantiers) > cap["chantiers"]:
            refus.append(f"semaine du {s['debut']} : chantier au-delà de la capacité ({cap['chantiers']})")
        nouvelles = {e.get("chantier") for e in etapes if e["type"] == "section"} - faites
        sections += len(nouvelles)
        if sections > 1:
            refus.append(f"mois {mois} : plus d'une nouvelle section")
        for e in etapes:
            if e["minutes"] > NUIT_MIN:
                refus.append(f"étape {e['id']} : {e['minutes']} min, plus d'une nuit ({NUIT_MIN} min)")
            manquantes = [d for d in e.get("apres", []) if d not in faites]
            if manquantes:
                refus.append(f"étape {e['id']} : dépend de {', '.join(manquantes)}, pas planifié avant")
        faites |= {e["id"] for e in etapes} | {e.get("chantier") for e in etapes if e.get("chantier")}
    return refus


def bloquees(idees, aujourd_hui=None):
    """Idées retenues sans avancement depuis 3 semaines : elles reviennent au vote."""
    jour = aujourd_hui or date.today()
    return [i["id"] for i in idees if i.get("statut") == "retenue" and i.get("avance_le")
            and jour - date.fromisoformat(i["avance_le"]) >= timedelta(weeks=SEMAINES_BLOCAGE)]


def planifier(contexte, historique, rodage=False, sections_du_mois=0, **k):
    """Demande le planning à MÉTIS (2 essais avec les refus du script). Renvoie (planning, refus)."""
    cap = capacite(historique, rodage)
    entree = {**contexte, "capacite_par_semaine": cap, "regles": __doc__}
    refus = []
    for _ in range(2):
        r = PLANIFICATEUR.lancer({**entree, "refus_precedents": refus}, **k)
        refus = verifier(r["sortie"], cap, sections_du_mois)
        if not refus:
            return r["sortie"], []
    return None, refus
