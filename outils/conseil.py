"""Étape 8 (partie script, sans IA) : le calcul des votes du conseil, que personne ne peut arranger.

Règles (PLAN.md section 5, « Vote des idées » et « Statut bêta ») :
- Pré-vote : les trois experts (aquatique, terrestre, plantes) notent les idées (jamais les leurs) ; 8 à 10 idées passent, dont au moins
  2 nouvelles sections ou fonctions.
- Vote : Analyste, Stratège, Avocat du diable, Gardien bien-être, Chargé de com. Critères : règles d'or (oui/non,
  un « non » argumenté écarte l'idée), audience ×3, originalité ×2, faisabilité ×2, légèreté ×1 (notes 1 à 5) ;
  score = moyenne des votants sur 40, minimum 25 ; chaque note a une phrase de justification ; égalité = le Président.
- Idées perdantes gardées dans data/idees.json, archivées après 3 rejets.
- Bêta → public : majorité des votants, et conditions par script : 4 semaines sans signalement confirmé (8 pour santé
  et réglementation), Validateur sans erreur, audit GAIA passé ; veto argumenté du Gardien ou du Vérificateur.
"""
import json
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
IDEES = "data/idees.json"
VOTANTS = ("Analyste", "Stratège", "Avocat du diable", "Gardien bien-être", "Chargé de com")
# Pré-vote par les trois experts (2026-12-29) : CALLIOPE, seule idéatrice depuis la fusion, ne note jamais ses idées.
IDEATEURS = ("Expert aquatique", "Expert terrestre", "Expert plantes")
POIDS = {"audience": 3, "originalite": 2, "faisabilite": 2, "legerete": 1}
SCORE_MIN = 25
QUORUM = 3  # votants valides minimum, auteurs exclus ; sinon l'idée est reportée (ni retenue ni rejetée)
PRECONSEIL_MIN, PRECONSEIL_MAX, SECTIONS_MIN = 8, 10, 2
REJETS_ARCHIVE = 3
SEMAINES_PUBLIC, SEMAINES_PUBLIC_SENSIBLE = 4, 8
VETOS_PUBLIC = ("Gardien bien-être", "Vérificateur")


class VoteInvalide(ValueError):
    pass


def controler_vote(vote):
    """vote = {"votant", "regles_or": bool, "regles_or_raison", "notes": {critère: {"note", "raison"}}}."""
    if not isinstance(vote.get("regles_or"), bool):
        raise VoteInvalide(f"{vote.get('votant')} : règles d'or sans réponse oui/non")
    if vote["regles_or"] is False and len((vote.get("regles_or_raison") or "").strip()) < 15:
        raise VoteInvalide(f"{vote.get('votant')} : un « non » aux règles d'or doit être argumenté")
    for critere in POIDS:
        n = (vote.get("notes") or {}).get(critere) or {}
        if not isinstance(n.get("note"), int) or isinstance(n.get("note"), bool) or not 1 <= n["note"] <= 5:
            raise VoteInvalide(f"{vote.get('votant')} : note « {critere} » absente ou hors de 1 à 5")
        if len((n.get("raison") or "").strip()) < 10:
            raise VoteInvalide(f"{vote.get('votant')} : note « {critere} » sans phrase de justification")


def score(vote):
    return sum(vote["notes"][c]["note"] * p for c, p in POIDS.items())


def auteurs_de(idee):
    """Auteurs d'une idée (une idée regroupée par PHÉMÉ peut en avoir plusieurs)."""
    a = idee.get("auteurs") or [idee.get("auteur")]
    return {x for x in a if x}


def resultat(votes, votants=VOTANTS, auteurs=()):
    """Résultat d'UNE idée. Renvoie {"retenue", "score", "elimine_par", "manquants", "exclus", "reportee"}.
    Seuls les votants prévus comptent ; un auteur ne vote jamais pour sa propre idée (son vote est ignoré) ;
    la moyenne porte sur les votants réels, et moins de QUORUM votants = idée reportée."""
    exclus = [x for x in votants if x in set(auteurs)]
    votants = [x for x in votants if x not in set(auteurs)]
    valides = {}
    for v in votes:
        if v.get("votant") in votants and v["votant"] not in valides:
            controler_vote(v)
            valides[v["votant"]] = v
    manquants = [x for x in votants if x not in valides]
    non = [x for x, v in valides.items() if v["regles_or"] is False]
    moyenne = round(sum(score(v) for v in valides.values()) / len(valides), 2) if valides else 0
    reportee = len(valides) < QUORUM and not non
    retenue = not reportee and bool(valides) and not non and moyenne >= SCORE_MIN
    return {"retenue": retenue, "score": moyenne, "elimine_par": non, "manquants": manquants, "exclus": exclus,
            "reportee": reportee}


def classement(idees, votes_par_idee, departage=None, places=None):
    """idees = [{"id", "titre", "type": "section" | "fonction" | "fiches" | …}]. departage(ids_ex_aequo) -> ordre choisi
    par le Président. Renvoie la liste triée des résultats (retenues d'abord, par score)."""
    res = [{"id": i["id"], "titre": i.get("titre"), **resultat(votes_par_idee.get(i["id"], []), auteurs=auteurs_de(i))}
           for i in idees]
    res.sort(key=lambda r: (not r["retenue"], -r["score"]))
    if departage:
        # Ex aequo parmi les retenues : l'ordre du Président fait foi (il ne peut que réordonner, pas repêcher).
        i = 0
        while i < len(res):
            j = i
            while j + 1 < len(res) and res[j + 1]["retenue"] == res[i]["retenue"] and res[j + 1]["score"] == res[i]["score"]:
                j += 1
            if j > i and res[i]["retenue"]:
                groupe = {r["id"]: r for r in res[i:j + 1]}
                ordre = [x for x in departage(list(groupe)) if x in groupe]
                ordre += [x for x in groupe if x not in ordre]
                res[i:j + 1] = [groupe[x] for x in ordre]
            i = j + 1
    if places is not None:
        for r in res[places:]:
            if r["retenue"]:
                r["retenue"], r["hors_places"] = False, True
    return res


def preconseil(idees, prevotes):
    """prevotes = [{"votant": expert, "idee": id, "note": 1-10}] ; un expert ne note jamais ses idées.
    Renvoie les ids qui passent au conseil (8 à 10, dont au moins 2 sections ou fonctions si elles existent)."""
    auteur = {i["id"]: auteurs_de(i) for i in idees}
    total = {i["id"]: [] for i in idees}
    for p in prevotes:
        if p["idee"] in total and p["votant"] in IDEATEURS and p["votant"] not in auteur.get(p["idee"], set()) and 1 <= p["note"] <= 10:
            total[p["idee"]].append(p["note"])
    moy = {k: (sum(v) / len(v) if v else 0) for k, v in total.items()}
    ordre = sorted(moy, key=lambda k: -moy[k])
    choisies = ordre[:PRECONSEIL_MAX]
    nouveautes = [i["id"] for i in idees if i.get("type") in ("section", "fonction")]
    manque = SECTIONS_MIN - sum(1 for x in choisies if x in nouveautes)
    for x in [n for n in ordre if n in nouveautes and n not in choisies][:max(0, manque)]:
        # On remplace la plus faible idée « ordinaire » par la meilleure nouveauté restante.
        faibles = [c for c in reversed(choisies) if c not in nouveautes]
        if faibles:
            choisies[choisies.index(faibles[0])] = x
    return sorted(choisies, key=lambda k: -moy[k])


def mettre_a_jour_idees(resultats, racine=RACINE):
    """Retenues → statut « retenue » ; perdantes → +1 rejet, archivées au 3e. Renvoie le contenu de data/idees.json."""
    chemin = Path(racine) / IDEES
    try:
        donnees = json.loads(chemin.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        donnees = {"_lisez_moi": "Idées du conseil (outils/conseil.py) : statut, rejets, scores.", "idees": []}
    par_id = {i["id"]: i for i in donnees["idees"]}
    for r in resultats:
        if r["id"] not in par_id:
            par_id[r["id"]] = {"id": r["id"], "titre": r.get("titre"), "rejets": 0, "statut": "proposée"}
            donnees["idees"].append(par_id[r["id"]])
        i = par_id[r["id"]]
        i["dernier_score"] = r["score"]
        if r.get("reportee"):
            i["statut"] = "reportée"  # pas assez de votants : ni retenue ni rejet compté
        elif r["retenue"]:
            i["statut"] = "retenue"
        else:
            i["rejets"] = i.get("rejets", 0) + 1
            i["statut"] = "archivée" if i["rejets"] >= REJETS_ARCHIVE else "rejetée"
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(json.dumps(donnees, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    return donnees


def passage_public(conditions, votes):
    """conditions = {"semaines_sans_signalement", "sensible": bool (santé/réglementation), "erreurs_validateur",
    "audit_gaia": bool}. votes = [{"votant", "oui": bool, "veto": bool, "raison"}]. Renvoie (accepté, motifs)."""
    motifs = []
    requis = SEMAINES_PUBLIC_SENSIBLE if conditions.get("sensible") else SEMAINES_PUBLIC
    if conditions.get("semaines_sans_signalement", 0) < requis:
        motifs.append(f"{conditions.get('semaines_sans_signalement', 0)} semaine(s) sans signalement confirmé, il en faut {requis}")
    if conditions.get("erreurs_validateur", 1):
        motifs.append("le Validateur signale encore des erreurs")
    if not conditions.get("audit_gaia"):
        motifs.append("audit du Conseil GAIA pas encore passé")
    for v in votes:
        if v.get("veto") and v.get("votant") in VETOS_PUBLIC:
            if len((v.get("raison") or "").strip()) < 15:
                motifs.append(f"veto de {v['votant']} non argumenté (ignoré)")
            else:
                motifs.append(f"veto de {v['votant']} : {v['raison']}")
    exprimes = {v["votant"]: v for v in votes if v.get("votant") in VOTANTS}
    oui = sum(1 for v in exprimes.values() if v.get("oui"))
    if oui <= len(VOTANTS) / 2:
        motifs.append(f"{oui} oui sur {len(VOTANTS)} votants : pas de majorité")
    bloquants = [m for m in motifs if "(ignoré)" not in m]
    return not bloquants, motifs
