"""Identité des votants (décision du fondateur du 2026-12-13) : un même moteur doit penser différemment selon le rôle.

1. Dossier propre au rôle : chaque votant ne reçoit que ce qui concerne SA fonction (voir sources.dossier_role).
2. Grille du rôle : le votant note les critères de son métier (0 à 3) avec une citation de son dossier ; c'est LUI qui
   décide oui ou non. Le script vérifie seulement que les citations existent : un vote appuyé sur une citation
   inventée n'est pas enregistré (le votant revotera à la séance suivante).
3. Mémoire personnelle LIMITÉE : ses derniers votes et ce qu'ils sont devenus (source suspendue, amendement annulé…),
   au plus MEMOIRE_ENVOYEE entrées et MEMOIRE_CARACTERES caractères par vote ; au plus MEMOIRE_GARDEE entrées gardées.
"""
import json
import re
from datetime import date
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
DOSSIER_MEMOIRE = "etat/memoire"
MEMOIRE_GARDEE = 20
MEMOIRE_ENVOYEE = 8
MEMOIRE_CARACTERES = 1500


def _fichier(fonction, racine):
    return Path(racine) / DOSSIER_MEMOIRE / f"{fonction}.json"


def memoire(fonction, racine=RACINE):
    """Les derniers souvenirs du votant, prêts à être envoyés (bornés en nombre et en taille)."""
    try:
        tout = json.loads(_fichier(fonction, racine).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    envoi, taille = [], 0
    for e in reversed(tout[-MEMOIRE_ENVOYEE:]):
        t = len(json.dumps(e, ensure_ascii=False))
        if taille + t > MEMOIRE_CARACTERES:
            break
        envoi.insert(0, e)
        taille += t
    return envoi


def se_souvenir(fonction, sujet, vote, raison, racine=RACINE):
    f = _fichier(fonction, racine)
    try:
        tout = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        tout = []
    tout.append({"le": date.today().isoformat(), "sujet": sujet, "vote": vote, "raison": str(raison)[:160]})
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(tout[-MEMOIRE_GARDEE:], ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def issue(sujet, suite, racine=RACINE):
    """Ce qu'est devenu un sujet voté (« source suspendue : valeur fausse », « amendement annulé après essai »…) :
    noté dans la mémoire de chaque votant qui en a parlé, pour qu'il apprenne de ses propres votes."""
    d = Path(racine) / DOSSIER_MEMOIRE
    for f in d.glob("*.json") if d.exists() else []:
        try:
            tout = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        change = False
        for e in tout:
            if e.get("sujet") == sujet:
                e["devenu"] = str(suite)[:160]
                change = True
        if change:
            f.write_text(json.dumps(tout, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def _norm(t):
    return re.sub(r"\s+", " ", str(t or "")).strip().lower()


def citations_valides(criteres, texte_dossier):
    """Vrai si chaque citation de la grille figure dans le dossier reçu par le votant. Renvoie (ok, introuvables)."""
    tout = _norm(texte_dossier)
    manquantes = [c.get("citation") for c in criteres or [] if c.get("citation") and _norm(c["citation"]) not in tout]
    return not manquantes, manquantes


def schema_grille(criteres):
    """Grille du rôle : chaque critère nommé, noté 0 à 3, avec une citation courte (vide si la note est 0)."""
    return {"type": "array", "minItems": len(criteres), "items": {
        "type": "object", "required": ["critere", "note", "citation"], "additionalProperties": False,
        "properties": {"critere": {"enum": list(criteres)}, "note": {"type": "integer", "minimum": 0, "maximum": 3},
                       "citation": {"type": "string", "maxLength": 200}}}}


CONSIGNE_GRILLE = ("\n\nGRILLE DE TON RÔLE : remplis `criteres` (un par critère de ta grille, note de 0 à 3) avec, pour chacun, une "
                   "courte citation COPIÉE MOT POUR MOT de TON dossier (vide si la note est 0). Puis décide toi-même `oui` ou "
                   "non : la grille éclaire ta décision, elle ne la remplace pas. Une citation introuvable annule ton vote. "
                   "`ta_memoire` : tes derniers votes et ce qu'ils sont devenus ; tiens compte de tes propres erreurs.")
