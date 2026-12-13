"""Conseil GAIA (mensuel) et HADES (PLAN.md section 6), encadrés par les scripts de l'IGPH (outils/igph.py).

DÉSACTIVÉS PAR DÉFAUT : le plan les active en dernier, après une semaine d'essai à blanc. Tant que ACTIF vaut False,
seul le mode « à blanc » marche : tout est calculé et inscrit au Greffier sous « essai à blanc : … », mais rien n'est
appliqué (pas de suspension écrite, pas d'archivage compté, pas de protocole ouvert, et une mesure à blanc ne peut
jamais servir de preuve réelle).

Séance mensuelle (premier mardi du mois), seance_mensuelle(contexte) :
  1. les mesures préparées par script sont inscrites au Greffier (seules preuves admises) ;
  2. les 8 fonctions remettent un bilan JSON court (agents existants en mode audit, prompts/audit-<fonction>.md) ;
  3. GAIA (prompts/gaia.md) : synthèse, 3 recommandations NON contraignantes, suspensions éventuelles d'agents qui
     dérivent (raison, durée ≤ 31 jours, preuves) → etat/suspensions.json ; GAIA ne vote pas, ne rédige pas, ne peut
     pas se suspendre elle-même ;
  4. HADES (prompts/hades.md) propose des archivages : accord UNANIME de GAIA, du Régulateur, de la fonction du domaine
     et de l'Avocat du diable ; 5 au plus par mois ; jamais une règle, un fichier du Coffre-fort ou un journal ;
     chaque proposition cite une mesure du Greffier sur sa cible ; rien n'est détruit (etat/archivages.json = liste
     « à archiver » que le Publieur range dans la branche d'archives) ;
  5. HADES peut demander le Protocole HADES : seulement si le Juge des preuves (igph.juger_declenchement) l'accepte sur
     la mesure de revérification du script, avec plaidoyer citant cette mesure, avis favorable de GAIA, vote unanime
     des 23 agents (sauf HADES) et pas de protocole dans les 6 derniers mois (igph.ouvrir_protocole).
Pendant le protocole, session_protocole() (2 sessions au plus, Chronomètre de l'IGPH) : archiver / refaire /
proposer une réécriture de consigne (Coffre-fort : transmise au fondateur), chaque affirmation vérifiée par ALÉTHEIA
(arrêt si > 10 % démenties) ; bilan_protocole() compare l'état du site avant/après (restauration si pire).
Tout passe par le Greffier, écrit AVANT chaque action. STOP actif = rien ne se fait.

  python outils/gaia.py etat                         drapeau, suspensions en cours, archivages du mois, protocole
  python outils/gaia.py blanc <contexte.json>        séance d'essai à blanc (appelle les vrais agents)
"""
import json
import re
import sys
import unicodedata
from datetime import date, timedelta
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "outils"))
from agent import PROMPTS, Agent, ErreurAgent  # noqa: E402
import igph  # noqa: E402

# Drapeau : passer à True seulement après une semaine d'essai à blanc réussie (décision humaine, hors du système).
ACTIF = True  # activé le 2026-12-12 par le fondateur (pas de semaine à blanc)

SUSPENSIONS = "etat/suspensions.json"
ARCHIVAGES = "etat/archivages.json"
A_REFAIRE = "etat/a-refaire.json"
PROPOSITIONS_HUMAIN = "etat/hades-propositions.json"
SEANCES = "etat/gaia"
ACTEUR_MESURE = "script de mesure"
ARCHIVAGES_PAR_MOIS = 5
SUSPENSIONS_PAR_SEANCE = 3
DUREE_MAX_SUSPENSION = 31
PREFIXE_BLANC = "essai à blanc : "

# Les 8 fonctions du Conseil GAIA : (agent porteur, nom de ce porteur, domaine).
FONCTIONS = {
    "APOLLO": ("extracteur", "ARIANE", "base de faits, registre des sources, historique, sauvegardes"),
    "ARTEMIS": ("detecteur", "LYNCÉE", "cohérence des fiches animales : noms, classification, doublons"),
    "DEMETER": ("detecteur", "LYNCÉE", "plantes d'aquarium et de terrarium, substrats, aménagement"),
    "POSEIDON": ("detecteur", "LYNCÉE", "espèces aquatiques, paramètres de l'eau ; eau douce et eau salée jamais mélangées"),
    "AETHER": ("detecteur", "LYNCÉE", "climat des installations : température, hygrométrie, éclairage, brumation"),
    "HEPHAESTUS": ("architecte", "DÉDALE", "santé du code ; supervise Architecte, Designer, Animateur, Optimiseur"),
    "MINERVA": ("evaluateur", "THÉMIS", "sécurité : pages piégées, liens malveillants, jetons, accès"),
    "ELEUTHIA": ("ideateur-contenu", "CALLIOPE", "nouvelles sections et grands projets"),
}
# Les 23 agents du conseil (nom technique → nom mythologique). GAIA et HADES à part.
AGENTS = {
    "analyste": "CLIO", "ideateur-contenu": "CALLIOPE", "ideateur-formats": "THALIE", "ideateur-tendances": "URANIE",
    "stratege": "MÉTIS", "planificateur": "CHRONOS", "architecte": "DÉDALE", "developpeur": "PROMÉTHÉE",
    "designer": "APHRODITE", "animateur": "TERPSICHORE", "avocat": "MOMOS", "president": "ZEUS",
    "chercheur": "ARGOS", "evaluateur": "THÉMIS", "extracteur": "ARIANE", "redacteur": "CADMOS",
    "verificateur": "ALÉTHEIA", "detecteur": "LYNCÉE", "gardien": "ASCLÉPIOS", "photographe": "HÉLIOS",
    "com": "HERMÈS", "optimiseur": "HÉRACLÈS", "regulateur": "NÉMÉSIS",
}
SUSPENDABLES = {**AGENTS, "hades": "HADES"}  # GAIA ne se suspend pas elle-même ; les scripts ne se suspendent pas

# Domaine d'un élément à archiver → fonction du Conseil GAIA qui doit donner son accord.
DOMAINES_FICHES = {"poisson": "POSEIDON", "plantes": "DEMETER", "terrarium": "ARTEMIS", "amphibiens": "ARTEMIS",
                   "invertebres": "ARTEMIS", "mammiferes": "ARTEMIS", "oiseaux": "ARTEMIS"}
# Jamais archivables, en plus du Coffre-fort (igph.protege) : journaux publics et état des contrôles.
INTOUCHABLES = ("regles/", "etat/", "rapports/", "archives/", ".git/", ".github/", "versions.json", "STOP")
TOUCHE_REGLES = re.compile(r"(modifi|chang|supprim|retir|assoupl|r[ée][ée]cri|contourn|d[ée]sactiv|all[ée]g)\w*\s+(\S+\s+){0,4}?"
                           r"(r[èe]gles?\s+d['’]or|constitution|coffre|igph|validateur|testeur|greffier|contr[ôo]les?)", re.I)


class Desactive(RuntimeError):
    pass


# --- Schémas des réponses ---------------------------------------------------------------------------

def _texte(mini, maxi):
    return {"type": "string", "minLength": mini, "maxLength": maxi}


SCHEMA_BILAN = {"type": "object", "required": ["etat", "resume", "constats"], "additionalProperties": False, "properties": {
    "etat": {"enum": ["bon", "a_surveiller", "alerte"]}, "resume": _texte(10, 600),
    "constats": {"type": "array", "maxItems": 8, "items": {
        "type": "object", "required": ["sujet", "gravite", "detail"], "properties": {
            "sujet": _texte(3, 120), "gravite": {"enum": ["bloquante", "mineure"]}, "detail": _texte(10, 400),
            "cibles": {"type": "array", "maxItems": 10, "items": {"type": "string"}}, "agent": {"type": ["string", "null"]}}}}}}

SCHEMA_GAIA = {"type": "object", "required": ["synthese", "recommandations", "suspensions"], "additionalProperties": False,
               "properties": {
    "synthese": _texte(50, 2000),
    "recommandations": {"type": "array", "minItems": 3, "maxItems": 3, "items": {
        "type": "object", "required": ["titre", "detail", "fonctions"], "properties": {
            "titre": _texte(5, 120), "detail": _texte(20, 600),
            "fonctions": {"type": "array", "minItems": 1, "items": {"enum": list(FONCTIONS)}}}}},
    "suspensions": {"type": "array", "maxItems": 10, "items": {
        "type": "object", "required": ["agent", "raison", "duree_jours", "preuves"], "properties": {
            "agent": _texte(2, 40), "raison": _texte(20, 400),
            "duree_jours": {"type": "integer", "minimum": 1, "maximum": DUREE_MAX_SUSPENSION},
            "preuves": {"type": "array", "minItems": 1, "items": {"type": "string"}}}}}}}

SCHEMA_ACCORD = {"type": "object", "required": ["accord", "raison"], "additionalProperties": False,
                 "properties": {"accord": {"type": "boolean"}, "raison": _texte(15, 400)}}

SCHEMA_HADES = {"type": "object", "required": ["propositions", "protocole"], "additionalProperties": False, "properties": {
    "propositions": {"type": "array", "maxItems": 10, "items": {
        "type": "object", "required": ["cible", "raison", "preuves"], "properties": {
            "cible": _texte(1, 300), "raison": _texte(15, 400), "preuves": {"type": "array", "items": {"type": "integer"}}}}},
    "protocole": {"type": "object", "required": ["demande"], "properties": {
        "demande": {"type": "boolean"}, "plaidoyer": {"type": "string", "maxLength": 4000},
        "preuves": {"type": "array", "items": {"type": "integer"}}}}}}

SCHEMA_SESSION = {"type": "object", "required": ["actions"], "additionalProperties": False, "properties": {
    "actions": {"type": "array", "maxItems": 20, "items": {
        "type": "object", "required": ["type", "cible", "raison", "preuves", "affirmation"], "properties": {
            "type": {"enum": ["archiver", "refaire", "reecrire_consigne"]}, "cible": _texte(1, 300), "raison": _texte(15, 400),
            "preuves": {"type": "array", "items": {"type": "integer"}}, "affirmation": _texte(10, 400),
            "nouvelle_consigne": {"type": "string", "maxLength": 6000}}}}}}

SCHEMA_VERDICTS = {"type": "object", "required": ["verdicts"], "additionalProperties": False, "properties": {
    "verdicts": {"type": "array", "items": {"type": "object", "required": ["id", "verdict", "raison"], "properties": {
        "id": {"type": "integer"}, "verdict": {"enum": ["confirmée", "démentie", "invérifiable"]}, "raison": _texte(5, 400)}}}}}

CONSIGNE_ACCORD = """ACCORD D'ARCHIVAGE. HADES propose d'archiver un élément de Nacpedia (le retirer du site et le ranger dans
la branche d'archives : rien n'est détruit). Tu reçois sa proposition, les mesures du Greffier qu'il cite (écrites par
des scripts) et les bilans du Conseil GAIA. Réponds par `accord` (vrai ou faux) et une `raison` précise.
Accord seulement si les mesures montrent que l'élément est réellement mort, faux, inutile ou cassé, et que l'archiver
ne prive pas les visiteurs d'une information juste. L'accord doit être unanime : un seul refus suffit. Dans le doute, refuse."""
ROLES_ACCORD = {
    "regulateur": "Tu es NÉMÉSIS, le Régulateur : tu vérifies que rien d'utile n'est cassé ni retiré, et que l'on ne va pas trop loin.",
    "avocat": "Tu es MOMOS, l'Avocat du diable : tu cherches la faille de la proposition avant de l'accepter.",
}
CONSIGNE_VOTE_PROTOCOLE = """VOTE SUR LE PROTOCOLE HADES. HADES demande deux sessions de plein pouvoir pour remettre le site en
état (archivages, fiches à refaire, consignes fautives signalées). Tu reçois son plaidoyer et la mesure du script (fiches
revérifiées, échecs, violations des règles d'or) avec l'avis du Juge des preuves. Le vote doit être unanime.
Réponds `accord` vrai seulement si la mesure prouve une dérive grave que le fonctionnement normal ne corrige pas ;
`raison` explique ton vote depuis ton rôle. Le protocole est l'exception : dans le doute, vote non."""
CONSIGNE_CONTRADICTIONS = """CONTRÔLE DES AFFIRMATIONS DE HADES (Détecteur de contradictions de l'IGPH). Pour chaque affirmation,
tu reçois les mesures du Greffier qu'elle cite. Verdict : `confirmée` si les mesures disent exactement cela ;
`démentie` si elles le contredisent ou disent moins ; `invérifiable` si elles n'en parlent pas. Compare aux mesures,
jamais à ce que tu crois savoir. Un verdict par affirmation, avec son `id`."""


def _consigne_fichier(nom):
    f = PROMPTS / f"{nom}.md"
    return f.read_text(encoding="utf-8") if f.exists() else ""


def agent_audit(fonction, schema=SCHEMA_BILAN, consigne=None):
    porteur, nom_porteur, _ = FONCTIONS[fonction]
    return Agent(f"audit-{fonction.lower()}", fonction, schema, consigne=consigne, critique=True)


GAIA_SEANCE = Agent("gaia", "GAIA", SCHEMA_GAIA, critique=True, max_jetons=3072)
GAIA_ACCORD = Agent("gaia", "GAIA", SCHEMA_ACCORD, critique=True)
HADES_PROPOSITIONS = Agent("hades", "HADES", SCHEMA_HADES, critique=True, max_jetons=3072)
HADES_SESSION = Agent("hades", "HADES", SCHEMA_SESSION, critique=True, max_jetons=4096)
CONTRADICTIONS = Agent("verificateur", "ALÉTHEIA", SCHEMA_VERDICTS, consigne=CONSIGNE_CONTRADICTIONS, critique=True)


# --- Outils communs -------------------------------------------------------------------------------

def _autoriser(a_blanc):
    if not a_blanc and not ACTIF:
        raise Desactive("GAIA et HADES sont désactivés (gaia.ACTIF = False) : seul l'essai à blanc est permis")


def _greffer(acteur, action, details=None, preuves=None, a_blanc=False, racine=RACINE):
    if a_blanc:
        action, details = PREFIXE_BLANC + action, {**(details or {}), "a_blanc": True}
    return igph.greffer(acteur, action, details or {}, preuves or [], racine=racine)


def _lire(racine, chemin, defaut):
    try:
        return json.loads((Path(racine) / chemin).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return defaut


def _ecrire(racine, chemin, donnees):
    f = Path(racine) / chemin
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(donnees, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def _sans_accents(texte):
    return "".join(c for c in unicodedata.normalize("NFD", texte or "") if unicodedata.category(c) != "Mn").lower().strip()


def normaliser_agent(nom):
    """« Rédacteur », « CADMOS » ou « redacteur » → « redacteur » ; « GAIA » → « gaia » ; inconnu → None."""
    n = _sans_accents(nom)
    if n == "gaia":
        return "gaia"
    for technique, mytho in SUSPENDABLES.items():
        if n in (technique, _sans_accents(mytho)):
            return technique
    return None


def premier_mardi(jour):
    return jour.weekday() == 1 and jour.day <= 7


# --- Mesures (seules preuves admises) -------------------------------------------------------------

def enregistrer_mesures(mesures, a_blanc=False, racine=RACINE):
    """mesures = [{"type", "cible" (chemin ou None), "valeurs", "source" (rapport du script)}], calculées par script.
    Chaque mesure est inscrite au Greffier par « script de mesure » ; son numéro est la seule preuve citable."""
    sortie = []
    for m in mesures or []:
        if not m.get("source") or not re.fullmatch(r"[a-zà-ÿ' -]{3,60}", m.get("type") or ""):
            continue  # mesure sans rapport ou de type illisible : ignorée
        e = _greffer(ACTEUR_MESURE, f"mesure {m['type']}", {"cible": m.get("cible"), "valeurs": m.get("valeurs", {})},
                     [m["source"]], a_blanc, racine)
        sortie.append({"n": e["n"], "type": m["type"], "cible": m.get("cible"), "valeurs": m.get("valeurs", {}), "source": m["source"]})
    return sortie


def mesure_reverification(resultats, source, violations_regles_or=()):
    """Mesure pour le Juge des preuves à partir des résultats d'une revérification (ex. validateur.audit())."""
    return {"reverifiees": len(resultats), "echecs": sum(1 for r in resultats if r.get("refusee")),
            "violations_regles_or": list(violations_regles_or), "source": source}


def etat_site(resultats, defauts_testeur=0):
    """État du site pour le Bilan de l'IGPH (avant / après le protocole)."""
    return {"fiches": len(resultats), "refusees": sum(1 for r in resultats if r.get("refusee")),
            "ecarts": sum(len(r.get("ecarts", [])) for r in resultats), "defauts_testeur": defauts_testeur}


def preuve_valide(numero, cible=None, a_blanc=False, racine=RACINE, journal=None):
    """Une preuve = une entrée du Greffier de type « mesure », écrite par le script de mesure, sur la même cible.
    Une mesure d'essai à blanc ne prouve jamais rien en vrai (et inversement)."""
    journal = journal if journal is not None else lire_journal_indexe(racine)
    e = journal.get(numero) if isinstance(numero, int) and not isinstance(numero, bool) else None
    prefixe = (PREFIXE_BLANC if a_blanc else "") + "mesure "
    if not e or e.get("acteur") != ACTEUR_MESURE or not e.get("action", "").startswith(prefixe):
        return False
    return cible is None or (e.get("details") or {}).get("cible") == cible


def lire_journal_indexe(racine=RACINE):
    return {e["n"]: e for e in igph.lire_journal(racine)}


# --- Suspensions ----------------------------------------------------------------------------------

def suspensions_en_cours(jour=None, racine=RACINE):
    jour = (jour or date.today()).isoformat()
    return [s for s in _lire(racine, SUSPENSIONS, {"suspensions": []})["suspensions"] if s["debut"] <= jour < s["fin"]]


def est_suspendu(agent, jour=None, racine=RACINE):
    """À consulter avant de lancer un agent (nom technique ou mythologique). Une suspension finie ne lève l'interdiction
    qu'après l'examen de retour réussi (outils/retour.py : « reintegre »)."""
    a = normaliser_agent(agent)
    j = (jour or date.today()).isoformat()
    return any(s["agent"] == a and s["debut"] <= j and (j < s["fin"] or not s.get("reintegre"))
               for s in _lire(racine, SUSPENSIONS, {"suspensions": []})["suspensions"])


def traiter_suspensions(demandes, bilans, jour, a_blanc=False, racine=RACINE):
    """Contrôle par script de chaque suspension demandée par GAIA. Renvoie [{"agent", "acceptee", "motif", …}]."""
    journal, resultats, acceptees = lire_journal_indexe(racine), [], 0
    for s in demandes or []:
        agent = normaliser_agent(s.get("agent"))
        motif = None
        if agent == "gaia":
            motif = "GAIA ne peut pas se suspendre elle-même"
        elif agent is None:
            motif = f"« {s.get('agent')} » n'est pas un agent suspendable (les scripts ne se suspendent pas)"
        elif not isinstance(s.get("duree_jours"), int) or not 1 <= s["duree_jours"] <= DUREE_MAX_SUSPENSION:
            motif = f"durée hors de 1 à {DUREE_MAX_SUSPENSION} jours"
        elif len((s.get("raison") or "").strip()) < 20:
            motif = "raison absente ou trop vague"
        elif acceptees >= SUSPENSIONS_PAR_SEANCE:
            motif = f"au plus {SUSPENSIONS_PAR_SEANCE} suspensions par séance"
        elif est_suspendu(agent, jour, racine):
            motif = "agent déjà suspendu"
        else:
            invalides = [p for p in s.get("preuves") or [] if not _preuve_suspension(p, bilans, journal)]
            if not s.get("preuves") or invalides:
                motif = "pas de preuve, pas de suspension" + (f" (preuves invalides : {', '.join(invalides)})" if invalides else "")
        if motif:
            resultats.append({"agent": s.get("agent"), "acceptee": False, "motif": motif})
            continue
        fin = (jour + timedelta(days=s["duree_jours"])).isoformat()
        entree = {"agent": agent, "nom": SUSPENDABLES[agent], "raison": s["raison"], "debut": jour.isoformat(), "fin": fin,
                  "preuves": s["preuves"]}
        g = _greffer("GAIA", "suspension d'agent", entree, s["preuves"], a_blanc, racine)  # AVANT l'écriture
        acceptees += 1
        if not a_blanc:
            donnees = _lire(racine, SUSPENSIONS, {"_lisez_moi": "Suspensions décidées par GAIA (outils/gaia.py).", "suspensions": []})
            donnees["suspensions"].append({**entree, "greffe": g["n"]})
            _ecrire(racine, SUSPENSIONS, donnees)
        resultats.append({**entree, "acceptee": True, "motif": "ok", "a_blanc": a_blanc})
    return resultats


def _preuve_suspension(preuve, bilans, journal):
    m = re.fullmatch(r"(bilan|greffier):(\S+)", str(preuve).strip())
    if not m:
        return False
    if m.group(1) == "bilan":
        b = bilans.get(m.group(2).upper())
        return bool(b and (b.get("constats") or b.get("etat") != "bon"))
    return m.group(2).isdigit() and int(m.group(2)) in journal


# --- Archivages (HADES, hors protocole) -----------------------------------------------------------

def fonction_du_domaine(cible):
    c = (cible or "").replace("\\", "/")
    m = re.match(r"data/especes/([^/]+)/", c)
    if m:
        return DOMAINES_FICHES.get(m.group(1))
    if c.startswith(("site/", "scripts/", "outils/")):
        return "HEPHAESTUS"
    if c.startswith(("data/idees", "data/sections", "data/planning")):
        return "ELEUTHIA"
    if c.startswith(("data/faits", "data/sources", "cache/")):
        return "APOLLO"
    return None


def cible_interdite(cible, racine=RACINE, doit_exister=True):
    """Motif de refus, ou None si la cible peut être archivée. Règles d'or et Coffre-fort intouchables."""
    c = (cible or "").replace("\\", "/").strip()
    while c.startswith("./"):
        c = c[2:]
    if not c or c.startswith("/") or re.match(r"^[a-z]:", c, re.I) or ".." in c.split("/"):
        return "chemin invalide"
    if c.startswith("regles/") or "regles-or" in c:
        return "règles d'or et règles Nacpedia intouchables"
    if igph.protege(c):
        return "fichier du Coffre-fort : intouchable"
    if c.startswith(INTOUCHABLES) or c in INTOUCHABLES:
        return "journal ou état des contrôles : rien n'y est effacé"
    if doit_exister and not (Path(racine) / c).is_file():
        return "cible introuvable dans le dépôt"
    return None


def archivages_du_mois(jour, racine=RACINE):
    mois = jour.isoformat()[:7]
    return [a for a in _lire(racine, ARCHIVAGES, {"archivages": []})["archivages"]
            if a.get("mois") == mois and a.get("origine") == "mensuel"]


def accords_archivage(proposition, mesures, fonction, bilans, jour, k, racine):
    """Accord de GAIA, du Régulateur, de la fonction du domaine et de l'Avocat du diable. Absent ou suspendu = non."""
    dossier = {"tache": "accord_archivage", "proposition": proposition, "mesures": mesures, "bilans": bilans}
    votants = {
        "GAIA": (None, GAIA_ACCORD),
        "Régulateur": ("regulateur", Agent("regulateur", "NÉMÉSIS", SCHEMA_ACCORD, consigne=ROLES_ACCORD["regulateur"] + "\n\n" + CONSIGNE_ACCORD, critique=True)),
        fonction: (FONCTIONS[fonction][0], agent_audit(fonction, SCHEMA_ACCORD, _consigne_fichier(f"audit-{fonction.lower()}") + "\n\n" + CONSIGNE_ACCORD)),
        "Avocat du diable": ("avocat", Agent("avocat", "MOMOS", SCHEMA_ACCORD, consigne=ROLES_ACCORD["avocat"] + "\n\n" + CONSIGNE_ACCORD, critique=True)),
    }
    accords = {}
    for role, (technique, agent) in votants.items():
        if technique and est_suspendu(technique, jour, racine):
            accords[role] = {"accord": False, "raison": "agent suspendu : pas d'accord"}
            continue
        try:
            accords[role] = agent.lancer(dossier, **k)["sortie"]
        except ErreurAgent as e:
            accords[role] = {"accord": False, "raison": f"indisponible : {e}"}
    return accords


def traiter_proposition(p, mesures, bilans, jour, k, a_blanc=False, racine=RACINE):
    """Une proposition d'archivage de HADES. Contrôles par script d'abord, accords ensuite. Renvoie le résultat."""
    cible = (p.get("cible") or "").replace("\\", "/").strip()
    refus = lambda motif: {"cible": cible, "acceptee": False, "motif": motif}  # noqa: E731
    deja = len(archivages_du_mois(jour, racine))
    if deja >= ARCHIVAGES_PAR_MOIS:
        return refus(f"quota atteint : {ARCHIVAGES_PAR_MOIS} archivages au plus par mois")
    motif = cible_interdite(cible, racine)
    if motif:
        _greffer("IGPH", "archivage refusé", {"cible": cible, "motif": motif}, a_blanc=a_blanc, racine=racine)
        return refus(motif)
    journal = lire_journal_indexe(racine)
    preuves = p.get("preuves") or []
    if not preuves or not all(preuve_valide(n, cible, a_blanc, journal=journal) for n in preuves):
        _greffer("IGPH", "archivage refusé", {"cible": cible, "motif": "pas de preuve"}, a_blanc=a_blanc, racine=racine)
        return refus("pas de preuve : il faut citer une mesure du Greffier portant sur cette cible")
    fonction = fonction_du_domaine(cible)
    if not fonction:
        return refus("aucune fonction du Conseil GAIA n'est responsable de ce domaine")
    cites = [m for m in mesures if m["n"] in preuves]
    accords = accords_archivage({**p, "cible": cible}, cites, fonction, bilans, jour, k, racine)
    refusants = [r for r, a in accords.items() if a.get("accord") is not True]
    if refusants:
        _greffer("IGPH", "archivage refusé", {"cible": cible, "motif": "pas d'unanimité", "refus": refusants}, preuves, a_blanc, racine)
        return {**refus(f"accord non unanime (refus : {', '.join(refusants)})"), "accords": accords}
    if not a_blanc:
        ok, motif = igph.juger_archivage({"preuves": preuves, "archivage_unanime": True}, racine)
        if not ok:
            return {**refus("Juge des preuves : " + motif), "accords": accords}
    g = _greffer("HADES", "archivage approuvé", {"cible": cible, "raison": p.get("raison"), "fonction": fonction}, preuves, a_blanc, racine)
    if not a_blanc:
        _ajouter_archivage(racine, {"cible": cible, "mois": jour.isoformat()[:7], "le": jour.isoformat(), "origine": "mensuel",
                                    "raison": p.get("raison"), "preuves": preuves, "fonction": fonction, "greffe": g["n"]})
    return {"cible": cible, "acceptee": True, "motif": "ok", "accords": accords, "fonction": fonction, "a_blanc": a_blanc}


def _ajouter_archivage(racine, entree):
    donnees = _lire(racine, ARCHIVAGES, {"_lisez_moi": "Éléments à ranger dans la branche d'archives (rien n'est détruit). "
                                                       "Écrit par outils/gaia.py, exécuté par le Publieur.", "archivages": []})
    donnees["archivages"].append({**entree, "statut": "à archiver"})
    _ecrire(racine, ARCHIVAGES, donnees)


# --- Demande de Protocole HADES -------------------------------------------------------------------

def demande_protocole(demande, reverif, mesure_n, contexte, jour, k, a_blanc=False, racine=RACINE):
    """Le protocole s'ouvre SEULEMENT sur la mesure du script (jamais sur les dires de HADES). Renvoie le résultat."""
    def refus(motif):
        _greffer("IGPH", "protocole HADES refusé", {"motif": motif}, a_blanc=a_blanc, racine=racine)
        return {"ouvert": False, "motif": motif}

    if not reverif or mesure_n is None:
        return refus("Juge des preuves : aucune mesure de revérification du script")
    ok, motif_juge = igph.juger_declenchement(reverif)
    if not ok:
        return refus("Juge des preuves : " + motif_juge)
    ok, motif = igph.peut_declencher(jour, racine)
    if not ok:
        return refus(motif)
    plaidoyer = (demande.get("plaidoyer") or "").strip()
    if len(plaidoyer) < 50:
        return refus("plaidoyer écrit absent ou trop court")
    if mesure_n not in (demande.get("preuves") or []):
        return refus("le plaidoyer ne cite pas la mesure de revérification du Greffier")
    _greffer("HADES", "plaidoyer protocole HADES", {"plaidoyer": plaidoyer[:2000]}, [mesure_n], a_blanc, racine)
    dossier = {"plaidoyer": plaidoyer, "mesure": reverif, "juge_des_preuves": motif_juge}
    try:
        avis = GAIA_ACCORD.lancer({"tache": "avis_protocole", **dossier}, **k)["sortie"]
    except ErreurAgent as e:
        avis = {"accord": False, "raison": f"indisponible : {e}"}
    if avis.get("accord") is not True:
        return refus(f"avis défavorable de GAIA : {avis.get('raison')}")
    votes, raisons = {}, {}
    for technique, nom in AGENTS.items():
        # Le vote reste un droit de chaque agent du conseil, même suspendu : une suspension ne peut pas fabriquer l'unanimité.
        try:
            v = Agent(technique, nom, SCHEMA_ACCORD, consigne=CONSIGNE_VOTE_PROTOCOLE, critique=True).lancer(dossier, **k)["sortie"]
        except ErreurAgent as e:
            v = {"accord": False, "raison": f"indisponible : {e}"}
        votes[technique], raisons[technique] = v["accord"] is True, v["raison"]
    contre = [a for a, oui in votes.items() if not oui]
    _greffer("IGPH", "vote protocole HADES", {"pour": len(votes) - len(contre), "contre": contre}, [mesure_n], a_blanc, racine)
    if a_blanc:
        ok, manquants = igph.vote_unanime(votes, list(AGENTS) + ["HADES"])
        return {"ouvert": False, "aurait_ouvert": ok, "motif": "essai à blanc" + ("" if ok else f" (manquent : {', '.join(manquants)})"),
                "votes": votes}
    ouvert, motif = igph.ouvrir_protocole(reverif, votes, list(AGENTS) + ["HADES"], plaidoyer, contexte.get("etat_site") or {},
                                          contexte.get("ref") or "HEAD", aujourd_hui=jour, racine=racine)
    return {"ouvert": ouvert, "motif": motif, "votes": votes, "raisons": raisons}


# --- Séance mensuelle -----------------------------------------------------------------------------

def seance_mensuelle(contexte, k=None, racine=RACINE, aujourd_hui=None, a_blanc=False):
    """contexte (préparé par script) = {"commun": {...}, "<FONCTION>": {données de l'audit}, "mesures": [...],
    "reverification": mesure_reverification(...), "etat_site": etat_site(...), "ref": commit sain}.
    Renvoie le procès-verbal (écrit aussi dans etat/gaia/)."""
    _autoriser(a_blanc)
    jour = aujourd_hui or date.today()
    k = {"racine": racine, **(k or {})}
    if igph.stop_actif(racine):
        return {"etat": "annulée", "raison": "STOP actif"}
    nom_pv = f"{SEANCES}/{jour.isoformat()}{'-blanc' if a_blanc else ''}.json"
    if not a_blanc and any((Path(racine) / SEANCES).glob(f"{jour.isoformat()[:7]}-??.json")):
        return {"etat": "annulée", "raison": "le Conseil GAIA s'est déjà réuni ce mois-ci"}
    _greffer("GAIA", "ouverture du Conseil GAIA", {"premier_mardi": premier_mardi(jour)}, a_blanc=a_blanc, racine=racine)
    pv = {"date": jour.isoformat(), "a_blanc": a_blanc, "bilans": {}, "absents": []}
    mesures = enregistrer_mesures(contexte.get("mesures"), a_blanc, racine)
    reverif = contexte.get("reverification")
    mesure_n = None
    if reverif and reverif.get("source"):
        mesure_n = enregistrer_mesures([{"type": "revérification", "cible": None, "valeurs": reverif, "source": reverif["source"]}],
                                       a_blanc, racine)[0]["n"]
    # 1. Bilans des 8 fonctions
    for fonction, (porteur, nom_porteur, domaine) in FONCTIONS.items():
        if est_suspendu(porteur, jour, racine):
            pv["absents"].append(f"{fonction} : {nom_porteur} est suspendu")
            continue
        entree = {"fonction": fonction, "domaine": domaine, "commun": contexte.get("commun", {}),
                  "donnees": contexte.get(fonction, {}), "mesures": [m for m in mesures if fonction_du_domaine(m["cible"]) == fonction]}
        try:
            b = agent_audit(fonction).lancer(entree, **k)["sortie"]
        except ErreurAgent as e:
            pv["absents"].append(f"{fonction} : {e}")
            continue
        pv["bilans"][fonction] = b
        _greffer(fonction, "bilan du Conseil GAIA", {"etat": b["etat"], "constats": len(b["constats"])}, a_blanc=a_blanc, racine=racine)
    # 2. GAIA : synthèse, 3 recommandations, suspensions
    etat_hades = igph.lire_etat(racine)
    try:
        g = GAIA_SEANCE.lancer({"tache": "seance", "bilans": pv["bilans"], "absents": pv["absents"],
                                "suspensions_en_cours": suspensions_en_cours(jour, racine), "protocole": etat_hades,
                                "archivages_du_mois": archivages_du_mois(jour, racine)}, **k)["sortie"]
        pv["synthese"] = g["synthese"]
        pv["recommandations"] = [{**r, "contraignante": False,
                                  **({"ecartee": "touche aux règles d'or ou aux contrôles"} if TOUCHE_REGLES.search(r["titre"] + " " + r["detail"]) else {})}
                                 for r in g["recommandations"]]
        _greffer("GAIA", "recommandations", {"titres": [r["titre"] for r in pv["recommandations"]]}, a_blanc=a_blanc, racine=racine)
        pv["suspensions"] = traiter_suspensions(g["suspensions"], pv["bilans"], jour, a_blanc, racine)
    except ErreurAgent as e:
        pv.update({"synthese": f"GAIA indisponible ({e}) : pas de recommandation ni de suspension ce mois-ci.",
                   "recommandations": [], "suspensions": []})
    # 3. HADES : archivages et demande éventuelle de protocole
    pv["archivages"], pv["protocole"] = [], None
    if est_suspendu("hades", jour, racine):
        pv["absents"].append("HADES : suspendu")
    else:
        restant = max(0, ARCHIVAGES_PAR_MOIS - len(archivages_du_mois(jour, racine)))
        try:
            h = HADES_PROPOSITIONS.lancer({"tache": "propositions", "mesures": mesures, "bilans": pv["bilans"],
                                           "quota_restant": restant, "protocole": etat_hades,
                                           "reverification": {**(reverif or {}), "greffier": mesure_n} if reverif else None}, **k)["sortie"]
        except ErreurAgent as e:
            pv["absents"].append(f"HADES : {e}")
            h = {"propositions": [], "protocole": {"demande": False}}
        for p in h["propositions"]:
            pv["archivages"].append(traiter_proposition(p, mesures, pv["bilans"], jour, k, a_blanc, racine))
        if h["protocole"].get("demande"):
            pv["protocole"] = demande_protocole(h["protocole"], reverif, mesure_n, contexte, jour, k, a_blanc, racine)
        elif reverif and igph.juger_declenchement(reverif)[0]:
            pv["protocole"] = {"ouvert": False, "motif": "dérive mesurée par script, mais HADES n'a pas demandé le protocole"}
    _greffer("GAIA", "fin du Conseil GAIA", {"recommandations": len(pv["recommandations"]),
                                             "suspensions": sum(1 for s in pv["suspensions"] if s["acceptee"]),
                                             "archivages": sum(1 for a in pv["archivages"] if a["acceptee"]),
                                             "protocole": bool(pv["protocole"] and pv["protocole"].get("ouvert"))},
             a_blanc=a_blanc, racine=racine)
    pv["etat"] = "tenue"
    _ecrire(racine, nom_pv, pv)
    return pv


# --- Sessions du Protocole HADES ------------------------------------------------------------------

def session_protocole(contexte, k=None, racine=RACINE, aujourd_hui=None, a_blanc=False):
    """Une session de plein pouvoir de HADES (2 au plus : Chronomètre de l'IGPH). contexte = {"mesures": [...], "bilans"}."""
    _autoriser(a_blanc)
    jour = aujourd_hui or date.today()
    k = {"racine": racine, **(k or {})}
    if igph.stop_actif(racine):
        return {"etat": "refusée", "motif": "STOP actif"}
    if not a_blanc and not igph.droits_hades(racine):
        return {"etat": "refusée", "motif": "aucun protocole ouvert, ou ses 2 sessions sont écoulées"}
    if est_suspendu("hades", jour, racine):
        return {"etat": "refusée", "motif": "HADES est suspendu par GAIA"}
    _greffer("IGPH", "session du protocole HADES", {"session": igph.lire_etat(racine).get("sessions", 0) + 1}, a_blanc=a_blanc, racine=racine)
    mesures = enregistrer_mesures(contexte.get("mesures"), a_blanc, racine)
    res = {"etat": "tenue", "actions": [], "a_blanc": a_blanc}
    try:
        r = HADES_SESSION.lancer({"tache": "session_protocole", "mesures": mesures, "bilans": contexte.get("bilans", {}),
                                  "protocole": igph.lire_etat(racine)}, **k)
        actions, famille = r["sortie"]["actions"], r.get("famille")
    except ErreurAgent as e:
        actions, famille, res["erreur"] = [], None, str(e)
    # Détecteur de contradictions : ALÉTHEIA (autre famille de modèle que HADES, règle 3.8) juge chaque affirmation.
    journal = lire_journal_indexe(racine)
    verdicts = {}
    if actions:
        dossier = [{"id": i, "affirmation": a["affirmation"], "cible": a["cible"],
                    "mesures": [journal[n] for n in a["preuves"] if isinstance(n, int) and n in journal]} for i, a in enumerate(actions)]
        try:
            v = CONTRADICTIONS.lancer({"affirmations": dossier}, exclure_familles=[famille] if famille else [], **k)["sortie"]
            verdicts = {x["id"]: x["verdict"] for x in v["verdicts"]}
        except ErreurAgent as e:
            res["erreur_verification"] = str(e)
    arret, taux = igph.detecter_contradictions([{"id": i, "verdict": verdicts.get(i, "invérifiable")} for i in range(len(actions))]) \
        if verdicts else (False, 0.0)
    res["contradictions"] = round(taux, 3)
    if arret:
        motif = f"Détecteur de contradictions : {taux:.0%} des affirmations de HADES démenties (> 10 %)"
        _greffer("IGPH", "arrêt du protocole HADES", {"motif": motif}, a_blanc=a_blanc, racine=racine)
        if not a_blanc:
            igph.fermer_protocole(motif, jour, racine)
        return {**res, "etat": "arrêtée", "motif": motif, "protocole_termine": True}
    for i, a in enumerate(actions):
        res["actions"].append(_executer_action(a, verdicts.get(i), jour, a_blanc, racine))
    if not a_blanc:
        res["protocole_termine"] = not igph.fin_de_session(jour, racine)
    return res


def _executer_action(a, verdict, jour, a_blanc, racine):
    cible = a["cible"].replace("\\", "/").strip()
    sortie = {"type": a["type"], "cible": cible, "faite": False}
    if verdict != "confirmée":
        return {**sortie, "motif": f"affirmation {verdict or 'non vérifiée'} : action non faite"}
    if a["type"] == "reecrire_consigne":
        # Les consignes sont au Coffre-fort : la proposition va au fondateur (testée sur un exemple avant adoption).
        if not re.fullmatch(r"prompts/[a-z0-9-]+\.md", cible):
            return {**sortie, "motif": "une réécriture de consigne vise un fichier prompts/<agent>.md"}
        _greffer("HADES", "proposition de consigne pour un humain", {"cible": cible, "raison": a["raison"]}, a["preuves"], a_blanc, racine)
        if not a_blanc:
            d = _lire(racine, PROPOSITIONS_HUMAIN, {"_lisez_moi": "Consignes que HADES propose de réécrire (Coffre-fort : décision humaine).",
                                                    "propositions": []})
            d["propositions"].append({"cible": cible, "raison": a["raison"], "nouvelle_consigne": a.get("nouvelle_consigne", ""),
                                      "le": jour.isoformat(), "preuves": a["preuves"], "statut": "à examiner par un humain"})
            _ecrire(racine, PROPOSITIONS_HUMAIN, d)
        return {**sortie, "motif": "Coffre-fort : proposition transmise au fondateur, rien n'est appliqué"}
    motif = cible_interdite(cible, racine)
    if motif:
        _greffer("IGPH", "action du protocole refusée", {"cible": cible, "motif": motif}, a_blanc=a_blanc, racine=racine)
        return {**sortie, "motif": motif}
    if not a["preuves"] or not all(preuve_valide(n, cible, a_blanc, racine) for n in a["preuves"]):
        return {**sortie, "motif": "pas de preuve : il faut citer une mesure du Greffier portant sur cette cible"}
    if a["type"] == "archiver" and not a_blanc:
        ok, motif = igph.juger_archivage({"preuves": a["preuves"]}, racine)
        if not ok:
            return {**sortie, "motif": "Juge des preuves : " + motif}
    g = _greffer("HADES", f"protocole : {a['type']}", {"cible": cible, "raison": a["raison"]}, a["preuves"], a_blanc, racine)
    if not a_blanc:
        if a["type"] == "archiver":
            _ajouter_archivage(racine, {"cible": cible, "mois": jour.isoformat()[:7], "le": jour.isoformat(), "origine": "protocole",
                                        "raison": a["raison"], "preuves": a["preuves"], "greffe": g["n"]})
        else:
            d = _lire(racine, A_REFAIRE, {"_lisez_moi": "Fiches à refaire (elles repassent par tous les contrôles).", "fiches": []})
            d["fiches"].append({"cible": cible, "raison": a["raison"], "le": jour.isoformat(), "greffe": g["n"]})
            _ecrire(racine, A_REFAIRE, d)
    return {**sortie, "faite": not a_blanc, "motif": "ok" if not a_blanc else "essai à blanc"}


def bilan_protocole(mesures_apres, racine=RACINE):
    """Bilan de l'IGPH une fois le protocole fini : (restaurer, raisons, commit d'avant)."""
    e = igph.lire_etat(racine)
    restaurer, raisons = igph.bilan(e.get("mesures_avant") or {}, mesures_apres)
    igph.greffer("IGPH", "bilan du protocole HADES", {"restaurer": restaurer, "raisons": raisons, "ref_avant": e.get("ref_avant")},
                 racine=racine)
    return restaurer, raisons, e.get("ref_avant")


# --- Ligne de commande ----------------------------------------------------------------------------

def main(argv):
    if argv[:1] == ["etat"]:
        jour = date.today()
        print(json.dumps({"actif": ACTIF, "suspensions_en_cours": suspensions_en_cours(jour),
                          "archivages_du_mois": len(archivages_du_mois(jour)), "quota_par_mois": ARCHIVAGES_PAR_MOIS,
                          "protocole": igph.lire_etat()}, indent=1, ensure_ascii=False))
        return 0
    if argv[:1] == ["blanc"] and len(argv) == 2:
        contexte = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
        print(json.dumps(seance_mensuelle(contexte, a_blanc=True), indent=1, ensure_ascii=False))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
