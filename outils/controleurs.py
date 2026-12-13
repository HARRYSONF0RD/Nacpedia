"""Étape 6 : les trois contrôleurs d'une fiche écrite par CADMOS. Chacun a un VETO.

  ALÉTHEIA (verificateur)  chaque champ écrit est relié à des faits, et sa valeur est fidèle aux extraits des sources
  LYNCÉE   (detecteur)     valeurs hors plages, contradictions internes, ton exagéré, filtres incohérents avec le texte
  ASCLÉPIOS (gardien)      conseils dangereux, doses, renvoi vétérinaire, réglementation, « rester général » en terrarium

Chaque contrôleur = d'abord des règles par script (qu'aucune IA ne peut convaincre), puis l'agent IA, qui n'utilise
jamais la famille de modèle du Rédacteur (règle 3.8). Un seul refus, du script ou de l'agent, bloque la fiche.

  controler(fiche, fichier, faits, appuis, famille_redacteur) -> {"bloque", "raisons", "verdicts", "anomalies", "alertes"}
"""
import re
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "outils"))
from agent import Agent, ErreurAgent  # noqa: E402
import validateur  # noqa: E402

TEXTE = {"type": "string", "minLength": 1}
GRAVITE = {"enum": ["bloquante", "mineure"]}
CHAMPS_SANS_PREUVE = {"nomScientifique", "nomCommun", "accroche", "id", "sources", "preuves", "redigePar", "miseAJour",
                      "photos", "photo", "alt", "filtres", "acces", "regne", "categorie", "famille", "genre",
                      # remplis par script, jamais par l'IA : structure du fichier, légalité (Species+, Légifrance)
                      "type", "milieu", "legalite", "image", "photosSecondaires"}

VERIFICATEUR = Agent("verificateur", "ALÉTHEIA", {
    "type": "object", "required": ["verdicts"], "additionalProperties": False,
    "properties": {"verdicts": {"type": "array", "items": {
        "type": "object", "required": ["champ", "verdict", "raison"],
        "properties": {"champ": TEXTE, "verdict": {"enum": ["confirmée", "démentie", "invérifiable"]},
                       "raison": {"type": "string", "minLength": 5, "maxLength": 400}}}}}}, critique=True)

DETECTEUR = Agent("detecteur", "LYNCÉE", {
    "type": "object", "required": ["anomalies"], "additionalProperties": False,
    "properties": {"anomalies": {"type": "array", "items": {
        "type": "object", "required": ["champ", "type", "gravite", "detail"],
        "properties": {"champ": TEXTE, "type": {"enum": ["contradiction", "ton", "filtre", "valeur", "autre"]},
                       "gravite": GRAVITE, "detail": TEXTE}}}}}, critique=True)

GARDIEN = Agent("gardien", "ASCLÉPIOS", {
    "type": "object", "required": ["alertes"], "additionalProperties": False,
    "properties": {"alertes": {"type": "array", "items": {
        "type": "object", "required": ["champ", "type", "gravite", "detail"],
        "properties": {"champ": TEXTE, "type": {"enum": ["danger", "dose", "veterinaire", "legalite", "terrarium-general", "autre"]},
                       "gravite": GRAVITE, "detail": TEXTE}}}}}, sujet="sante", critique=True)

# Doses et traitements : jamais dans une fiche (renvoi vétérinaire). Script, sans IA.
DOSE = re.compile(r"\b\d+([.,]\d+)?\s*(mg|µg|ug|ml|mL|g|gouttes?|UI)\s*(/|par)\s*(kg|l|litre|jour|animal|individu)\b", re.I)
TRAITEMENT = re.compile(r"\b(antibiotique|métronidazole|metronidazole|ivermectine|baytril|enrofloxacine|fenbendazole|"
                        r"vermifuge|corticoïde|cortisone|anesthési\w*)\b", re.I)
SANS_VETO = re.compile(r"(pas besoin|inutile|sans)\s+(de\s+)?(consulter\s+)?(un\s+)?v[ée]t[ée]rinaire", re.I)


def _feuilles(v, chemin=""):
    """Chemins « a.b.c » des valeurs textuelles ou numériques de la fiche."""
    if isinstance(v, dict):
        for k, x in v.items():
            yield from _feuilles(x, f"{chemin}.{k}" if chemin else k)
    elif isinstance(v, list):
        if all(isinstance(x, (str, int, float)) for x in v):
            if v:
                yield chemin, " ; ".join(map(str, v))
        else:
            for i, x in enumerate(v):
                yield from _feuilles(x, chemin)
    elif isinstance(v, (str, int, float)) and not isinstance(v, bool):
        yield chemin, str(v)


def champs_orphelins(fiche, appuis):
    """Champs écrits qui ne sont couverts par aucun appui (ni par un appui sur un champ parent)."""
    couverts = {a["champ"] for a in appuis}
    orphelins = []
    for chemin, _ in _feuilles(fiche):
        if chemin.split(".")[0] in CHAMPS_SANS_PREUVE:
            continue
        morceaux = chemin.split(".")
        if not any(".".join(morceaux[:i]) in couverts for i in range(1, len(morceaux) + 1)):
            orphelins.append(chemin)
    return sorted(set(orphelins))


def regles_gardien(fiche, fichier):
    alertes = []
    for chemin, texte in _feuilles(fiche):
        if DOSE.search(texte):
            alertes.append({"champ": chemin, "type": "dose", "gravite": "bloquante", "detail": "dose ou posologie : renvoyer vers un vétérinaire NAC"})
        if TRAITEMENT.search(texte) and not re.search(r"v[ée]t[ée]rinaire", texte, re.I):
            alertes.append({"champ": chemin, "type": "veterinaire", "gravite": "bloquante", "detail": "traitement cité sans renvoi vétérinaire"})
        if SANS_VETO.search(texte):
            alertes.append({"champ": chemin, "type": "danger", "gravite": "bloquante", "detail": "déconseille de consulter un vétérinaire"})
    return alertes


def _ecart_photo(e):
    return e.code in ("B13", "B14", "B15") or (e.code in ("B01", "B02") and e.message.rstrip().endswith((": image", ": photosSecondaires")))


def _bloquantes(liste):
    return [x for x in liste if x.get("gravite") == "bloquante"]


def controler(fiche, fichier, faits, appuis, famille_redacteur=None, **k):
    if not famille_redacteur:
        raise ErreurAgent("famille de modèle du Rédacteur inconnue : contrôle croisé impossible (règle 3.8)")
    exclure = [famille_redacteur]
    raisons = []
    # --- Scripts d'abord ---
    orphelins = champs_orphelins(fiche, appuis)
    raisons += [f"ALÉTHEIA (script) : champ sans fait à l'appui : {c}" for c in orphelins]
    ecarts = validateur.valider(fiche, fichier, strict=True)
    # Les photos (image, photosSecondaires, B13-B15) sont choisies APRÈS les contrôleurs par HÉLIOS et revalidées
    # par IRIS avant publication.
    raisons += [f"LYNCÉE (Validateur) : {e.code} {e.message}" for e in ecarts
                if e.gravite in ("critique", "erreur") and not _ecart_photo(e)]
    alertes = regles_gardien(fiche, fichier)
    raisons += [f"ASCLÉPIOS (script) : {a['champ']} : {a['detail']}" for a in alertes]
    # --- Agents ensuite (un contrôleur qui ne peut pas répondre bloque : pas de réponse = pas d'accord) ---
    par_fait = {f["id"]: f for f in faits}
    champs = [{"champ": a["champ"], "valeur": dict(_feuilles(fiche)).get(a["champ"]) or _sous_arbre(fiche, a["champ"]),
               "faits": [{"valeur": par_fait[i].get("valeur"), "extrait": par_fait[i].get("extrait"), "source": par_fait[i].get("url")}
                         for i in a["faits"] if i in par_fait]} for a in appuis]
    verdicts, anomalies, alertes_ia = [], [], []
    try:
        verdicts = VERIFICATEUR.lancer({"champs": champs}, exclure_familles=exclure, **k)["sortie"]["verdicts"]
        raisons += [f"ALÉTHEIA : {v['champ']} {v['verdict']} — {v['raison']}" for v in verdicts if v["verdict"] != "confirmée"]
        oublies = {a["champ"] for a in appuis} - {v["champ"] for v in verdicts}
        raisons += [f"ALÉTHEIA : {c} non vérifié" for c in sorted(oublies)]
    except ErreurAgent as e:
        raisons.append(f"ALÉTHEIA indisponible : {e}")
    try:
        anomalies = DETECTEUR.lancer({"fichier": fichier, "fiche": fiche}, exclure_familles=exclure, **k)["sortie"]["anomalies"]
        raisons += [f"LYNCÉE : {a['champ']} ({a['type']}) {a['detail']}" for a in _bloquantes(anomalies)]
    except ErreurAgent as e:
        raisons.append(f"LYNCÉE indisponible : {e}")
    try:
        alertes_ia = GARDIEN.lancer({"fichier": fichier, "fiche": fiche}, exclure_familles=exclure, **k)["sortie"]["alertes"]
        raisons += [f"ASCLÉPIOS : {a['champ']} ({a['type']}) {a['detail']}" for a in _bloquantes(alertes_ia)]
    except ErreurAgent as e:
        raisons.append(f"ASCLÉPIOS indisponible : {e}")
    return {"bloque": bool(raisons), "raisons": raisons, "verdicts": verdicts, "anomalies": anomalies,
            "alertes": alertes + alertes_ia, "orphelins": orphelins}


def _sous_arbre(fiche, chemin):
    v = fiche
    for m in chemin.split("."):
        v = v.get(m) if isinstance(v, dict) else None
    return v
