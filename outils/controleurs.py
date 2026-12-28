"""Étape 6 : les trois contrôleurs d'une fiche écrite par CADMOS. Chacun a un VETO.

  ALÉTHEIA (verificateur)  chaque champ écrit est relié à des faits, et sa valeur est fidèle aux extraits des sources
  LYNCÉE   (detecteur)     valeurs hors plages, contradictions internes, ton exagéré, filtres incohérents avec le texte
  ASCLÉPIOS (gardien)      conseils dangereux, doses, renvoi vétérinaire, réglementation, « rester général » en terrarium

Chaque contrôleur = d'abord des règles par script (qu'aucune IA ne peut convaincre), puis l'agent IA, qui n'utilise
jamais la famille de modèle du Rédacteur (règle 3.8). Un seul refus, du script ou de l'agent, bloque la fiche.

  controler(fiche, fichier, faits, appuis, famille_redacteur) -> {"bloque", "raisons", "verdicts", "anomalies", "alertes"}
"""
import json
import re
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "outils"))
from agent import Agent, ErreurAgent  # noqa: E402
import validateur  # noqa: E402
import web  # noqa: E402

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
                       "raison": {"type": "string", "minLength": 5, "maxLength": 400},
                       "citation": {"type": ["string", "null"], "maxLength": 300}}}}}}, critique=True,
    decoupe={"entree": "champs", "sortie": "verdicts"})

DETECTEUR = Agent("detecteur", "LYNCÉE", {
    "type": "object", "required": ["anomalies"], "additionalProperties": False,
    "properties": {"anomalies": {"type": "array", "items": {
        "type": "object", "required": ["champ", "type", "gravite", "detail"],
        "properties": {"champ": TEXTE, "type": {"enum": ["contradiction", "ton", "filtre", "valeur", "autre"]},
                       "gravite": GRAVITE, "detail": TEXTE, "citation": {"type": ["string", "null"], "maxLength": 300}}}}}},
    critique=True, decoupe={"entree": "fiche", "sortie": "anomalies", "toujours": ["nomScientifique"]})

GARDIEN = Agent("gardien", "ASCLÉPIOS", {
    "type": "object", "required": ["alertes"], "additionalProperties": False,
    "properties": {"alertes": {"type": "array", "items": {
        "type": "object", "required": ["champ", "type", "gravite", "detail"],
        "properties": {"champ": TEXTE, "type": {"enum": ["danger", "dose", "veterinaire", "legalite", "terrarium-general", "autre"]},
                       "gravite": GRAVITE, "detail": TEXTE, "citation": {"type": ["string", "null"], "maxLength": 300}}}}}},
    sujet="sante", critique=True, decoupe={"entree": "fiche", "sortie": "alertes", "toujours": ["nomScientifique"]})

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


# Mention honnête d'un champ obligatoire qu'aucune source ne donne (même formule que les fiches faites à la main) :
# elle n'affirme rien, donc elle ne demande pas de preuve (2026-12-13).
NON_PRECISE = "Non précisé par les sources consultées."


DOSE = re.compile(r"\d+(?:[.,]\d+)?\s*(?:mg|ml|µl|g/l|mg/l|ml/l|gouttes?|drops?|cc|ui|%)\b", re.I)
NOMBRE = re.compile(r"\d+(?:[.,]\d+)?")


# Difficulté : mot de la source → vocabulaire imposé (jamais plus facile que ce que dit la source). Une difficulté
# dont un fait cité donne le mot correspondant est vérifiée par script : ALÉTHEIA ne la juge plus (elle prenait la
# traduction « difficile » → « Expert » pour une invention, essai Badis badis du 2026-12-13).
MOTS_DIFFICULTE = [(re.compile(r"tr[eè]s difficile|expert|difficile|difficult|exigeant|d[ée]licat", re.I), "Expert"),
                   (re.compile(r"moyen|mod[ée]r|interm[ée]diaire", re.I), "Intermédiaire"),
                   (re.compile(r"facile|d[ée]butant|easy|robuste", re.I), "Débutant")]


ETIQUETTES_DIFFICULTE = re.compile(r"difficult(?:y|[ée]s?)\b(?:\s+(?:d['’][ée]levage|de maintenance|level))?|niveau", re.I)


def niveau_depuis_mot(mot):
    """« Difficulté d'élevage : facile » → « Débutant » (l'étiquette « difficulté » est retirée avant la lecture)."""
    texte = ETIQUETTES_DIFFICULTE.sub(" ", mot or "")
    return next((n for motif, n in MOTS_DIFFICULTE if motif.search(texte)), None)


def difficulte_verifiee(fiche, appuis, par_fait):
    """Vrai si un fait cité pour niveauDifficulte donne, par la table de correspondance, la valeur écrite."""
    v = fiche.get("niveauDifficulte")
    return any(niveau_depuis_mot(f"{par_fait[i].get('valeur')} {par_fait[i].get('extrait')}".split("vocabulaire du site")[0]) == v
               for a in appuis if a["champ"] == "niveauDifficulte" for i in a["faits"] if i in par_fait)


def champs_orphelins(fiche, appuis):
    """Champs écrits qui ne sont couverts par aucun appui (ni par un appui sur un champ parent)."""
    couverts = {a["champ"] for a in appuis}
    orphelins = []
    for chemin, _ in _feuilles(fiche):
        if chemin.split(".")[0] in CHAMPS_SANS_PREUVE or _ == NON_PRECISE or (chemin == "nom" and _ == fiche.get("nomScientifique")):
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


def _indisponible(nom, r, decrire):
    """Paquets sans réponse (contrôle du flux par l'Aiguilleur, 2026-12-14) : raisons bloquantes pour leurs éléments."""
    return [f"{nom} indisponible pour {decrire(l['elements'] or [])} : {l['erreur'][:200]}" for l in r.get("lots") or [] if l["erreur"]]


def _bloquantes(liste):
    return [x for x in liste if x.get("gravite") == "bloquante"]


def tags_contestes(filtres, texte):
    """Tags de la fiche nommés dans une anomalie de LYNCÉE sur les filtres (2026-12-14, « Solitaire » de Badis badis) :
    la chaîne les retire au lieu d'abandonner (la fiche perd une information, n'en invente aucune)."""
    return [t for t in filtres or [] if isinstance(t, str)
            and re.search(r"(?<!\w)" + re.escape(t) + r"(?!\w)", texte or "", re.I)]


def localiser(fiche, champ, citation=""):
    """Champ de la fiche visé par une alerte (2026-12-28, essai n°22 : l'alerte juste de LYNCÉE sur l'aménagement faisait
    abandonner la fiche, faute de champ à réparer). Le champ nommé s'il existe, sinon le seul champ qui contient la
    citation. None = introuvable, ambigu, ou champ posé par script : non réparable, la fiche est abandonnée."""
    feuilles = {c: t for c, t in _feuilles(fiche)
                if c == "accroche" or c.split(".")[0] not in CHAMPS_SANS_PREUVE}
    nomme = next((c for c in feuilles if c.casefold() == str(champ or "").strip().casefold()), None)
    if nomme:
        return nomme
    cit = web.normaliser(citation or "")
    if len(cit) < 3:
        return None
    trouves = [c for c, t in feuilles.items() if cit in web.normaliser(t)]
    dedans = [c for c in trouves if c.casefold().startswith(str(champ or "").strip().casefold() + ".")]
    return (dedans if len(dedans) == 1 else trouves)[0] if len(dedans) == 1 or len(trouves) == 1 else None


def verifier_champ(fiche, chemin, faits, appuis, famille_redacteur, **k):
    """ALÉTHEIA sur un seul champ réécrit après les contrôleurs (accroche d'ÉCHO après réparation, 2026-12-14).
    Renvoie (True | False | None si ALÉTHEIA indisponible, raison)."""
    par_fait = {f["id"]: f for f in faits}
    ids = next((a["faits"] for a in appuis if a["champ"] == chemin), [])
    champ = {"champ": chemin, "valeur": validateur._valeur(fiche, chemin),
             "faits": [{"valeur": par_fait[i].get("valeur"), "extrait": par_fait[i].get("extrait"),
                        "source": par_fait[i].get("url"), "rang": par_fait[i].get("rang")} for i in ids if i in par_fait]}
    if not champ["faits"]:
        return True, "aucun fait cité : faite des seuls champs posés par script"
    try:
        # famille_redacteur : une famille, ou une liste (rédacteur + réécrivain d'un champ vital, 2026-12-15)
        exclure = list(famille_redacteur) if isinstance(famille_redacteur, (list, tuple)) else [famille_redacteur] if famille_redacteur else []
        r = VERIFICATEUR.lancer({"champs": [champ]}, exclure_familles=exclure, **k)
    except ErreurAgent as e:
        return None, f"ALÉTHEIA indisponible : {str(e)[:150]}"
    v = next((x for x in r["sortie"]["verdicts"] if x["champ"] == chemin), None)
    if v is None:
        return None, "ALÉTHEIA muette sur ce champ"
    return v["verdict"] == "confirmée", v["raison"]


def controler(fiche, fichier, faits, appuis, famille_redacteur=None, contraires=None, **k):
    """contraires = {champ: [faits classés « contredit » par le tri de CADMOS]} (2026-12-15) : montrés à ALÉTHEIA."""
    if not famille_redacteur:
        raise ErreurAgent("famille de modèle du Rédacteur inconnue : contrôle croisé impossible (règle 3.8)")
    exclure = [famille_redacteur]
    # Chaque raison réparable a son champ dans « refus », dans le même ordre ; une raison sans champ = non réparable.
    raisons, refus = [], []

    def refuser(raison, champ=None):
        raisons.append(raison)
        if champ:
            refus.append(champ)
    # --- Scripts d'abord ---
    orphelins = champs_orphelins(fiche, appuis)
    for c in orphelins:
        refuser(f"ALÉTHEIA (script) : champ sans fait à l'appui : {c}", c)
    ecarts = validateur.valider(fiche, fichier, strict=True)
    # Les photos (image, photosSecondaires, B13-B15) sont choisies APRÈS les contrôleurs par HÉLIOS et revalidées
    # par IRIS avant publication.
    # Preuve insuffisante (I03) : le champ concerné est réparable comme un champ démenti (retiré, ou accroche refaite par
    # script avec les seuls champs vérifiés) ; la chaîne décide, le Validateur repasse ensuite (2026-12-13).
    for e in ecarts:
        if e.gravite not in ("critique", "erreur") or _ecart_photo(e):
            continue
        m = (re.match(r"preuves\.([\w.]+)", e.message) if e.code == "I03"
             else re.match(r"preuves : aucune entrée pour « (alimentation) »", e.message) if e.code == "I04" else None)
        refuser(f"LYNCÉE (Validateur) : {e.code} {e.message}", m and m.group(1))
    alertes = regles_gardien(fiche, fichier)
    for a in alertes:
        c = localiser(fiche, a["champ"])
        refuser(f"ASCLÉPIOS (script) : {c or a['champ']} : {a['detail']}", c)
    # --- Agents ensuite (un contrôleur qui ne peut pas répondre bloque : pas de réponse = pas d'accord) ---
    par_fait = {f["id"]: f for f in faits}
    if difficulte_verifiee(fiche, appuis, par_fait):
        appuis = [a for a in appuis if a["champ"] != "niveauDifficulte"]  # vérifiée par script, pas par l'IA
    champs = [{"champ": a["champ"], "valeur": dict(_feuilles(fiche)).get(a["champ"]) or _sous_arbre(fiche, a["champ"]),
               "faits": [{"valeur": par_fait[i].get("valeur"), "extrait": par_fait[i].get("extrait"), "source": par_fait[i].get("url"), "rang": par_fait[i].get("rang")}
                         for i in a["faits"] if i in par_fait]} for a in appuis]
    for x in champs:  # faits que CADMOS a lui-même classés « contredit » pour ce champ : ALÉTHEIA en juge
        ids = [i for i in (contraires or {}).get(x["champ"], []) if i in par_fait]
        if ids:
            x["faits_contraires"] = [{"valeur": par_fait[i].get("valeur"), "extrait": par_fait[i].get("extrait"),
                                      "source": par_fait[i].get("url"), "rang": par_fait[i].get("rang")} for i in ids]
    verdicts, contre = [], []
    try:
        r1 = VERIFICATEUR.lancer({"champs": champs}, exclure_familles=exclure, partiel=True, **k)
        noms = {x["champ"] for x in champs}
        verdicts = [v for v in r1["sortie"]["verdicts"] if v["champ"] in noms]  # rien hors des champs envoyés
        famille_de = {}
        for l in r1.get("lots") or [{"elements": champs, "famille": r1.get("famille"), "erreur": None}]:
            famille_de.update({x["champ"]: l["famille"] for x in l["elements"] or [] if not l["erreur"]})
        raisons += _indisponible("ALÉTHEIA", r1, lambda els: ", ".join(x["champ"] for x in els))
        sans_avis = {x["champ"] for l in r1.get("lots") or [] if l["erreur"] for x in l["elements"] or []}
        oublies = {a["champ"] for a in appuis} - {v["champ"] for v in verdicts} - sans_avis
        for c in sorted(oublies):
            refuser(f"ALÉTHEIA : {c} non vérifié", c)
        contestes = {v["champ"]: v for v in verdicts if v["verdict"] != "confirmée"}
        # Contre-expertise (2026-12-13) : un champ contesté est réexaminé seul par un vérificateur d'une autre famille
        # de modèle ; il n'est refusé que si les deux avis concordent. Second avis indisponible = le premier s'applique.
        # Contre-expertise champ par champ (2026-12-13) : de petites demandes passent sous les limites de jetons par
        # minute (Groq) ; autre famille que CADMOS et que le premier vérificateur, sinon au moins autre que CADMOS.
        for c, v in contestes.items():
            un = [x for x in champs if x["champ"] == c]
            v2, avis = None, "indisponible"
            for exclues in (exclure + ([famille_de[c]] if famille_de.get(c) else []), exclure):
                try:
                    r2 = VERIFICATEUR.lancer({"champs": un}, exclure_familles=exclues, **k)
                    v2 = next((x for x in r2["sortie"]["verdicts"] if x["champ"] == c), None)
                    contre += r2["sortie"]["verdicts"]
                    avis = "muette" if v2 is None else r2.get("famille")
                    break
                except ErreurAgent:
                    continue
            if v2 is None or v2["verdict"] != "confirmée":
                refuser(f"ALÉTHEIA : {c} {v['verdict']} — {v['raison']}"
                        + (f" (confirmé par la contre-expertise : {v2['raison'][:150]})" if v2 else f" (contre-expertise {avis})"), c)
    except ErreurAgent as e:
        raisons.append(f"ALÉTHEIA indisponible : {e}")
    anomalies, alertes_ia, sans_preuve = _alertes_ia(fiche, fichier, par_fait, appuis, exclure, raisons, refuser, **k)
    return {"bloque": bool(raisons), "raisons": raisons, "verdicts": verdicts, "contre_expertise": contre,
            "anomalies": anomalies, "alertes": alertes + alertes_ia, "orphelins": orphelins, "sans_preuve": sans_preuve,
            "refus": refus}  # champs refusés : réparables par la chaîne (retirés ou réécrits, jamais publiés tels quels)


def relire(fiche, fichier, faits, appuis, famille_redacteur, **k):
    """Second passage de LYNCÉE et d'ASCLÉPIOS sur la fiche RÉPARÉE (2026-12-28) : une réparation ne doit pas créer une
    nouvelle erreur. ALÉTHEIA a déjà revérifié chaque champ réécrit (verifier_champ). Même format que controler()."""
    raisons, refus = [], []

    def refuser(raison, champ=None):
        raisons.append(raison)
        if champ:
            refus.append(champ)
    par_fait = {f["id"]: f for f in faits}
    exclure = [famille_redacteur] if famille_redacteur else []
    anomalies, alertes, sans_preuve = _alertes_ia(fiche, fichier, par_fait, appuis, exclure, raisons, refuser, **k)
    return {"bloque": bool(raisons), "raisons": raisons, "refus": refus, "anomalies": anomalies, "alertes": alertes,
            "sans_preuve": sans_preuve}


def _alertes_ia(fiche, fichier, par_fait, appuis, exclure, raisons, refuser, **k):
    """LYNCÉE puis ASCLÉPIOS. Renvoie (anomalies, alertes, alertes sans preuve) ; les refus passent par refuser()."""
    anomalies, alertes_ia, sans_preuve = [], [], []
    # LYNCÉE et ASCLÉPIOS : une alerte bloquante doit citer le passage exact de la fiche (vérifié par script) ;
    # sans citation retrouvée, elle est gardée dans le rapport mais ne bloque pas (2026-12-13).
    texte_fiche = web.normaliser(json.dumps(fiche, ensure_ascii=False))
    def prouvee(a):
        cit = web.normaliser(a.get("citation") or "")
        if not (len(cit) >= 3 and cit in texte_fiche):
            return False
        # ASCLÉPIOS « dose » : il faut une vraie dose dans le passage cité (nombre + unité), sinon fausse alerte.
        if a.get("type") == "dose" and not DOSE.search(a.get("citation") or ""):
            return False
        # LYNCÉE « valeur invraisemblable » : si les nombres du champ figurent dans les extraits de ses sources, une
        # source le dit : ce n'est pas une invention (le désaccord entre sources se règle par le rang, pas ici).
        if a.get("type") == "valeur":
            nombres = set(NOMBRE.findall(str(dict(_feuilles(fiche)).get(a.get("champ")) or "")))
            extraits = " ".join(str(par_fait[i].get("extrait")) for ap in appuis if ap["champ"] == a.get("champ")
                                for i in ap["faits"] if i in par_fait)
            if nombres and all(n in extraits for n in nombres):
                return False
        return True
    decrire = lambda els: ", ".join(c for c, _ in els)  # noqa: E731
    try:
        r = DETECTEUR.lancer({"fichier": fichier, "fiche": fiche}, exclure_familles=exclure, partiel=True, **k)
        anomalies = r["sortie"]["anomalies"]
        for a in _bloquantes(anomalies):
            if not prouvee(a):
                sans_preuve.append(f"LYNCÉE : {a['champ']} ({a['type']}) {a['detail']}")
                continue
            # Tag contesté (citation retrouvée) : réparable, la chaîne retire le tag (une entrée de refus par raison).
            if a.get("champ") == "filtres":
                tags = tags_contestes(fiche.get("filtres"), f"{a.get('detail') or ''} {a.get('citation') or ''}")
                c = "filtres:" + "|".join(tags) if tags else None
            else:
                c = localiser(fiche, a["champ"], a.get("citation"))
            refuser(f"LYNCÉE : {a['champ'] if a['champ'] == 'filtres' else c or a['champ']} ({a['type']}) {a['detail']}", c)
        raisons += _indisponible("LYNCÉE", r, decrire)
    except ErreurAgent as e:
        raisons.append(f"LYNCÉE indisponible : {e}")
    try:
        r = GARDIEN.lancer({"fichier": fichier, "fiche": fiche}, exclure_familles=exclure, partiel=True, **k)
        alertes_ia = r["sortie"]["alertes"]
        for a in _bloquantes(alertes_ia):
            if not prouvee(a):
                sans_preuve.append(f"ASCLÉPIOS : {a['champ']} ({a['type']}) {a['detail']}")
                continue
            c = localiser(fiche, a["champ"], a.get("citation"))
            refuser(f"ASCLÉPIOS : {c or a['champ']} ({a['type']}) {a['detail']}", c)
        raisons += _indisponible("ASCLÉPIOS", r, decrire)
    except ErreurAgent as e:
        raisons.append(f"ASCLÉPIOS indisponible : {e}")
    return anomalies, alertes_ia, sans_preuve


def _sous_arbre(fiche, chemin):
    v = fiche
    for m in chemin.split("."):
        v = v.get(m) if isinstance(v, dict) else None
    return v
