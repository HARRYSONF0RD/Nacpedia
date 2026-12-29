"""Aiguilleur des moteurs d'IA de Nacpedia (script sans IA, PLAN.md section 2).

Les agents n'appellent jamais un service précis : ils appellent `demander()`.
L'Aiguilleur essaie les moteurs dans l'ordre de config/moteurs.json et passe au
suivant si l'un est en panne, saturé, en pause ou interdit pour le sujet.

Règles appliquées :
- marges : 50 % du quota par minute, 70 % du quota par jour,
  50 % du quota cumulé sur 7 jours (pour ne jamais tout consommer) ;
- quota inconnu : 1 requête toutes les 5 s, 300 par jour au plus ;
- jetons par minute (quota "jetons_par_minute") : estimation de chaque requête
  (texte envoyé / 3 + réponse maximale) ; on attend que la minute glissante ait
  de la place (marge "par_minute"), et un moteur dont la limite est plus petite
  que la requête est sauté (sinon 429 assuré) ;
- erreur 429 : attentes 30 s / 2 min / 10 min, puis pause 24 h et plafond
  abaissé à 70 % de la limite constatée ;
- enveloppe partagée (Cloudflare : 10 000 neurones par jour pour TOUS ses modèles, 2026-12-29) : vide = tous ses moteurs
  en pause d'un coup jusqu'à la remise à zéro (0 h UTC), sans attendre moteur par moteur ; les rôles non critiques
  (lecture, rédaction) n'en prennent que 40 %, le reste est gardé pour le contrôle et le Sénat ;
- sujets interdits par moteur (Mistral : santé, maladies, légalité) ;
- rôles critiques : jamais un modèle de moins de 9 milliards de paramètres ;
- le PC (Ollama) seulement en dernier recours ;
- réponse VIDE (modèle qui a passé toute sa place à réfléchir) = panne de ce moteur
  pour cette question : on passe au moteur suivant (2026-12-14, essai n°11) ;
- erreur passagère (5xx, coupure) : un seul nouvel essai après 5 s, puis moteur suivant ;
- santé : chaque panne (vide, erreur, JSON illisible signalé par l'agent) est notée ;
  un moteur qui a échoué 2 fois en 6 h passe APRÈS les moteurs sains (pas exclu) ; s'il a seulement fait des fautes
  de forme (réponse reçue mais mal remplie), il reste devant les remplaçants de secours ;
- chaque question rend la liste des moteurs écartés et pourquoi (« ecartes »),
  écrite au journal des agents : on sait toujours pourquoi un moteur n'a pas servi ;
- les clés viennent des variables d'environnement (Secrets GitHub ou .env),
  ne sont jamais écrites ni affichées.

Utilisation :
    python outils/moteur.py --test        essaie chaque moteur (petite question)
    python outils/moteur.py "question"    pose une question via l'Aiguilleur
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
CONFIG = RACINE / "config" / "moteurs.json"
QUOTAS = RACINE / "cache" / "quotas.json"
TAILLE_MIN_CRITIQUE = 9


class AucunMoteur(Exception):
    """Aucun moteur disponible : la tâche attend la session suivante."""


class ErreurMoteur(Exception):
    def __init__(self, message, code=None, limite=None):
        super().__init__(message)
        self.code = code
        self.limite = limite


def charger_config():
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def aujourd_hui():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _decalage_pacifique(t):
    """Heure du Pacifique (États-Unis) : UTC-7 de 2e dimanche de mars 10 h UTC au 1er dimanche de novembre 9 h UTC, sinon UTC-8."""
    def dimanche(annee, mois, rang):
        d = datetime(annee, mois, 1, tzinfo=timezone.utc)
        premier = d + timedelta(days=(6 - d.weekday()) % 7)
        return premier + timedelta(weeks=rang - 1)
    debut = dimanche(t.year, 3, 2) + timedelta(hours=10)
    fin = dimanche(t.year, 11, 1) + timedelta(hours=9)
    return timedelta(hours=-7 if debut <= t < fin else -8)


def jour_du_moteur(moteur, maintenant=None):
    """Jour du compteur d'un moteur, à l'heure de SA remise à zéro (2026-12-15) : Google remet les quotas par jour à
    minuit heure du Pacifique (ai.google.dev, « Rate limits ») ; les autres, faute de mieux, à 0 h UTC."""
    t = maintenant or datetime.now(timezone.utc)
    if (moteur or {}).get("quota", {}).get("remise") == "pacifique":
        t = t + _decalage_pacifique(t)
    return t.strftime("%Y-%m-%d")


def enveloppe(moteur):
    """Moteur qui partage une réserve par jour avec d'autres (Cloudflare Workers AI : neurones du compte). None sinon."""
    return (moteur or {}).get("quota", {}).get("neurones_par_jour")


def neurones(moteur, jetons, sortie):
    """Neurones d'un appel (grille officielle, config/moteurs.json « neurones » = [par million envoyé, par million reçu])."""
    prix = (moteur or {}).get("neurones") or [0, 0]
    sortie = min(sortie, jetons)
    return ((jetons - sortie) * prix[0] + sortie * prix[1]) / 1e6


def prochaine_remise(maintenant=None):
    """Remise à zéro de l'enveloppe partagée : 0 h UTC, plus 5 minutes de prudence."""
    t = maintenant or datetime.now(timezone.utc)
    return (t.replace(hour=0, minute=5, second=0, microsecond=0) + timedelta(days=1)).timestamp()


def charger_quotas():
    try:
        q = json.loads(QUOTAS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        q = {}
    if q.get("jour") != aujourd_hui():  # nouveau jour : compteurs du jour à zéro ; pauses et semaine gardées
        services = {}
        try:
            partages = {m["nom"] for m in charger_config()["moteurs"] if enveloppe(m)}
        except (OSError, ValueError, KeyError):
            partages = set()
        for n, s in q.get("services", {}).items():
            if n in partages:  # enveloppe du jour remise à zéro : ni pause ni plafond appris de la veille
                s = {**s, "pause_jusqu_a": 0, "plafond_appris": None}
            semaine = dict(s.get("semaine", {}))
            garde = bool(s.get("jour_compteur")) and s.get("jour_compteur") == _jour_service(n)
            if q.get("jour") and not garde:
                semaine[q["jour"]] = s.get("requetes", 0)
            semaine = {j: v for j, v in sorted(semaine.items())[-6:]}  # 6 jours passés + aujourd'hui = 7
            services[n] = {"pause_jusqu_a": s.get("pause_jusqu_a", 0), "jour_compteur": s.get("jour_compteur"),
                           # compteur gardé si le jour du moteur n'a pas changé (Google : minuit Pacifique, pas 0 h UTC)
                           **({"requetes": s.get("requetes", 0), "jetons": s.get("jetons", 0)}
                              if garde else {}),
                           "plafond_appris": s.get("plafond_appris"), "semaine": semaine,
                           "facteur_jetons": s.get("facteur_jetons", 1.0),
                           "echecs": [e for e in s.get("echecs", []) if e[0] > time.time() - 86400]}
        q = {"jour": aujourd_hui(), "services": services}
    q.setdefault("services", {})
    return q


def sauver_quotas(q):
    QUOTAS.parent.mkdir(parents=True, exist_ok=True)
    QUOTAS.write_text(json.dumps(q, ensure_ascii=False, indent=1), encoding="utf-8")


def _jour_service(nom):
    try:
        return jour_du_moteur(next((x for x in charger_config()["moteurs"] if x["nom"] == nom), None))
    except (OSError, ValueError, KeyError):
        return aujourd_hui()


def etat(q, nom):
    s = q["services"].setdefault(nom, {})
    # Compteur du jour à l'heure de remise du moteur (2026-12-15) : Gemini repart à 9 h à Paris, pas à 1 h.
    try:
        m = next((x for x in charger_config()["moteurs"] if x["nom"] == nom), None)
    except (OSError, ValueError, KeyError):
        m = None
    j = jour_du_moteur(m)
    if s.get("jour_compteur") and s["jour_compteur"] != j:
        s["requetes"], s["jetons"] = 0, 0
    s["jour_compteur"] = j
    for k, v in (("requetes", 0), ("jetons", 0), ("minute", []), ("pause_jusqu_a", 0),
                 ("plafond_appris", None), ("echecs_429", 0), ("semaine", {}), ("jetons_minute", []),
                 ("facteur_jetons", 1.0), ("echecs", [])):
        s.setdefault(k, v)
    return s


SANTE_FENETRE_H = 6      # pannes comptées sur les 6 dernières heures
SANTE_SEUIL = 2          # à partir de 2 pannes récentes, le moteur passe après les moteurs sains
ATTENTE_PASSAGERE_S = 5  # erreur passagère (5xx, coupure) : un seul nouvel essai après 5 s
PASSAGERES = (500, 502, 503, 504, None)


def echecs_recents(s, maintenant=None):
    limite = (maintenant or time.time()) - SANTE_FENETRE_H * 3600
    return [e for e in s.get("echecs", []) if e[0] > limite]


def noter_echec(s, motif, forme=False):
    s["echecs"] = (echecs_recents(s) + [[time.time(), str(motif)[:120]] + (["forme"] if forme else [])])[-20:]


def signaler_echec(nom, motif):
    """Appelé par un agent quand la réponse d'un moteur est inutilisable (JSON illisible…) : la panne compte pour sa santé."""
    q = charger_quotas()
    noter_echec(etat(q, nom), motif, forme=True)
    sauver_quotas(q)


def en_forme(s):
    return len(echecs_recents(s)) < SANTE_SEUIL


def trier_par_sante(moteurs, q):
    """Ordre de config/moteurs.json gardé dans chaque rang (voir rang_sante)."""
    return sorted(moteurs, key=lambda m: rang_sante(m, etat(q, m["nom"])))


def rang_sante(moteur, s):
    """0 = moteur principal sain ; 1 = moteur principal qui répond, avec des fautes de forme ; 2 = secours sain ; 3 = en panne.
    Avant le 2026-12-29, deux extraits trop courts faisaient passer Gemini derrière les secours Cloudflare : la lecture
    vidait l'enveloppe du Sénat (nuit 52510437070 : plus un seul sénateur)."""
    secours = bool(moteur.get("secours"))
    if en_forme(s):
        return 2 if secours else 0
    pannes = [e for e in echecs_recents(s) if len(e) < 3]
    return 1 if not secours and len(pannes) < SANTE_SEUIL else 3


FACTEUR_MAX = 4.0  # correction maximale de l'estimation des jetons pour un moteur


def estimation_moteur(s, estimation):
    """Estimation corrigée pour ce moteur : son propre compte de jetons peut être plus élevé que le nôtre (2026-12-14 :
    groq a refusé en HTTP 413 des requêtes estimées sous sa limite). Le facteur est appris à chaque 413."""
    return int(estimation * s.get("facteur_jetons", 1.0))


def apprendre_413(s, estimation, message):
    """Après un HTTP 413 (« Requested N ») : facteur = jetons comptés par le moteur / notre estimation, +10 %."""
    m = re.search(r"Requested\s+(\d+)", message or "")
    if m and estimation:
        f = int(m.group(1)) / estimation * 1.1
    else:
        f = s.get("facteur_jetons", 1.0) * 1.5
    s["facteur_jetons"] = round(min(FACTEUR_MAX, max(s.get("facteur_jetons", 1.0), f)), 2)
    return s["facteur_jetons"]


def plafonds(moteur, marges, s):
    """(par minute, par jour, délai minimum en s) après marges."""
    if moteur.get("dernier_recours"):
        return None, None, 0
    off = moteur.get("quota", {})
    pm, pj = off.get("par_minute"), off.get("par_jour")
    if s.get("plafond_appris"):
        pj = min(pj or s["plafond_appris"], s["plafond_appris"])
    if pm is None and pj is None:
        return None, marges["inconnu_max_jour"], marges["inconnu_delai_s"]
    pm = max(1, int(pm * marges["par_minute"])) if pm else None
    pj = max(1, int(pj * marges["par_jour"])) if pj else None
    delai = 60 / pm if pm else marges["inconnu_delai_s"]
    return pm, pj, delai


JETONS_IMAGE = 2500  # forfait prudent par image : un modèle vision compte ses pixels, pas la longueur de son adresse


def estimer_jetons(messages, max_jetons):
    """Jetons d'une requête, estimés large : ~3 caractères par jeton (français, JSON) + forfait par image + réponse
    maximale. Une image encodée (data:…) comptée comme du texte donnait ~340 000 jetons pour 12 photos : tous les
    moteurs étaient écartés et aucune fiche ne passait l'étape des photos (essai 23, 2026-12-28)."""
    images, allegees = 0, []
    for m in messages:
        if isinstance(m.get("content"), list):
            textes = [p for p in m["content"] if p.get("type") != "image_url"]
            images += len(m["content"]) - len(textes)
            m = {**m, "content": textes}
        allegees.append(m)
    return len(json.dumps(allegees, ensure_ascii=False)) // 3 + images * JETONS_IMAGE + max_jetons


def plafond_jetons(moteur, marges):
    """Jetons par minute permis après marge (None = pas de limite connue)."""
    tpm = moteur.get("quota", {}).get("jetons_par_minute")
    return max(1, int(tpm * marges["par_minute"])) if tpm else None


BUDGET_DEFAUT = 3400  # taille de paquet quand aucun moteur disponible n'a de limite connue (2026-12-14)
MARGE_RENVOI = 600    # place gardée dans chaque paquet pour un nouvel essai (erreurs renvoyées au moteur)


def budget_jetons(sujet=None, critique=False, exclure_familles=(), vision=False):
    """Contrôle du flux par l'Aiguilleur (décision du fondateur, 2026-12-14) : taille de requête (jetons estimés,
    réponse comprise) que les agents ne doivent pas dépasser, d'après les moteurs disponibles MAINTENANT pour cette
    question. = la plus grande limite par minute parmi les moteurs en ligne disponibles, moins MARGE_RENVOI ; aucun
    moteur à limite connue = BUDGET_DEFAUT. Un agent dont la demande dépasse ce budget l'envoie en petits paquets."""
    cfg = charger_config()
    marges, q = cfg["marges"], charger_quotas()
    dispo = [m for m in cfg["moteurs"] if not m.get("dernier_recours")
             and not disponible(m, marges, etat(q, m["nom"]), sujet, critique, exclure_familles, vision, 0, q)]
    # Les moteurs en mauvaise santé ne fixent pas la taille des paquets (sinon paquets trop gros pour ceux qui marchent).
    rangs = {m["nom"]: rang_sante(m, etat(q, m["nom"])) for m in dispo}
    sains = [m for m in dispo if rangs[m["nom"]] < 2] or [m for m in dispo if rangs[m["nom"]] == 2] or dispo
    connus = []
    for m in sains:
        pt = plafond_jetons(m, marges)
        if pt:  # limite exprimée dans NOTRE estimation (facteur appris après un 413)
            connus.append(int(pt / etat(q, m["nom"]).get("facteur_jetons", 1.0)))
    return max(connus) - MARGE_RENVOI if connus else BUDGET_DEFAUT


def disponible(moteur, marges, s, sujet, critique, exclure_familles=(), vision=False, estimation=0, q=None):
    """Renvoie None si utilisable, sinon la raison (en français)."""
    if not moteur.get("actif", True):
        return "désactivé"
    if vision and not moteur.get("vision"):
        return "ne voit pas les images"
    if moteur.get("famille") in exclure_familles:
        return f"même famille de modèle ({moteur.get('famille')}) que l'agent contrôlé (règle 3.8)"
    if sujet and sujet in moteur.get("sujets_interdits", []):
        return f"interdit pour le sujet « {sujet} »"
    # Taille inconnue (null) = trop petit, jamais un plantage (essai n°20, 2026-12-16 : gemini-38-flash et 36-flash
    # sans taille, TypeError dans la chaîne après CADMOS).
    if critique and (moteur.get("taille_b") or 0) < TAILLE_MIN_CRITIQUE:
        return "modèle trop petit pour un rôle critique"
    cle = moteur.get("cle_env")
    if cle and not os.environ.get(cle):
        return f"clé {cle} absente"
    if s["pause_jusqu_a"] > time.time():
        return "en pause après des erreurs 429"
    if q is not None and enveloppe(moteur) and not critique:
        part = marges.get("part_non_critique", 1)
        if q.get("neurones", 0) >= enveloppe(moteur) * part:
            return f"reste de l'enveloppe gardé pour les contrôles et le Sénat ({int(part * 100)} % déjà utilisés)"
    pt = plafond_jetons(moteur, marges)
    if pt and estimation > pt:
        return f"requête trop longue pour ce moteur (~{estimation} jetons, {pt} par minute permis)"
    _, pj, _ = plafonds(moteur, marges, s)
    if pj is not None and s["requetes"] >= pj:
        return "quota du jour atteint (marge)"
    pj_officiel = moteur.get("quota", {}).get("par_jour") or (None if moteur.get("dernier_recours") else marges["inconnu_max_jour"])
    if pj_officiel and "par_semaine" in marges:
        sur_7_jours = sum(s["semaine"].values()) + s["requetes"]
        if sur_7_jours >= int(pj_officiel * 7 * marges["par_semaine"]):
            return "plafond de la semaine atteint (50 % du quota sur 7 jours)"
    return None


def attendre_debit(moteur, marges, s, estimation=0):
    pm, _, delai = plafonds(moteur, marges, s)
    maintenant = time.time()
    s["minute"] = [t for t in s["minute"] if t > maintenant - 60]
    if s["minute"] and maintenant - s["minute"][-1] < delai:
        time.sleep(delai - (maintenant - s["minute"][-1]))
    if pm is not None and len(s["minute"]) >= pm:
        time.sleep(max(0, 60 - (time.time() - s["minute"][0])))
    pt = plafond_jetons(moteur, marges)
    if pt:  # minute glissante des jetons : attendre que les plus anciennes requêtes sortent de la fenêtre
        while True:
            maintenant = time.time()
            s["jetons_minute"] = [[t, n] for t, n in s["jetons_minute"] if t > maintenant - 60]
            if not s["jetons_minute"] or sum(n for _, n in s["jetons_minute"]) + estimation <= pt:
                break
            time.sleep(max(0.5, 60 - (maintenant - s["jetons_minute"][0][0])))


def url_de(moteur):
    url = moteur["url"]
    if "{CLOUDFLARE_ACCOUNT_ID}" in url:
        compte = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "")
        if not compte:
            raise ErreurMoteur("CLOUDFLARE_ACCOUNT_ID absent")
        url = url.replace("{CLOUDFLARE_ACCOUNT_ID}", compte)
    return url


def appeler(moteur, messages, max_jetons, temperature, delai_max=120):
    """Un appel au format OpenAI. Renvoie (texte, jetons utilisés, entêtes de limites)."""
    corps = {"model": moteur["modele"], "messages": messages,
             "max_tokens": max_jetons, "temperature": temperature}
    # Paramètres propres à un moteur (config/moteurs.json, « parametres ») : ex. reasoning_effort de Groq gpt-oss.
    corps.update({k: v for k, v in (moteur.get("parametres") or {}).items() if k not in corps})
    entetes = {"Content-Type": "application/json", "User-Agent": "nacpedia-aiguilleur"}
    if moteur.get("cle_env"):
        entetes["Authorization"] = "Bearer " + os.environ[moteur["cle_env"]]
    req = urllib.request.Request(url_de(moteur), data=json.dumps(corps).encode(), headers=entetes)
    try:
        with urllib.request.urlopen(req, timeout=delai_max) as r:
            rep = json.loads(r.read().decode("utf-8"))
            limites = {k: v for k, v in r.headers.items() if "ratelimit" in k.lower()}
            limites["jetons-recus"] = (rep.get("usage") or {}).get("completion_tokens") or 0
    except urllib.error.HTTPError as e:
        limite = e.headers.get("x-ratelimit-limit-requests") if e.headers else None
        detail = e.read()[:500].decode("utf-8", "replace")  # 500 : le « Requested N » d'un 413 doit rester lisible
        raise ErreurMoteur(f"HTTP {e.code} : {detail}", code=e.code,
                           limite=int(limite) if limite and limite.isdigit() else None)
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise ErreurMoteur(f"injoignable : {e}")
    try:
        choix = rep["choices"][0]
        texte = choix["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise ErreurMoteur("réponse illisible : " + json.dumps(rep)[:300])
    # Certains modèles (Gemma) écrivent leur réflexion avant la réponse : elle est retirée.
    texte = re.sub(r"<(thought|think)>.*?</\1>", "", texte or "", flags=re.S).strip()
    usage = rep.get("usage") or {}
    jetons = usage.get("total_tokens", 0)
    if not texte:  # 2026-12-14 (essai n°11) : réflexion qui a mangé toute la place = panne, pas une réponse
        reflexion = (usage.get("completion_tokens_details") or {}).get("reasoning_tokens")
        raise ErreurMoteur(f"réponse vide (fin : {choix.get('finish_reason')}, jetons de réflexion : {reflexion}, "
                           f"{jetons} jetons en tout)", code="vide")
    return texte, jetons, limites


def lister_modeles(moteur):
    """Liste les modèles proposés par un moteur (pour corriger config/moteurs.json)."""
    try:
        url = url_de(moteur).replace("/chat/completions", "/models")
        entetes = {"User-Agent": "nacpedia-aiguilleur"}
        if moteur.get("cle_env"):
            entetes["Authorization"] = "Bearer " + os.environ[moteur["cle_env"]]
        with urllib.request.urlopen(urllib.request.Request(url, headers=entetes), timeout=30) as r:
            rep = json.loads(r.read().decode("utf-8"))
        return sorted(str(x.get("id")) for x in rep.get("data", rep.get("result", [])))
    except Exception as e:  # liste indicative seulement
        return [f"(liste impossible : {str(e)[:100]})"]


def demander(messages, sujet=None, critique=False, max_jetons=1024, temperature=0.3,
             moteur_impose=None, journal=print, exclure_familles=(), vision=False, exclure_moteurs=(), seulement=()):
    """Pose la question au premier moteur disponible.

    messages : liste {"role", "content"} (contenu PUBLIC uniquement).
    sujet : ex. "sante", "maladies", "legalite" (exclut les moteurs qui l'interdisent).
    critique : rôle critique (Vérificateur, Gardien…) → modèle ≥ 9B.
    moteur_impose : garder le même moteur pendant toute une tâche (PLAN : pas de
                    changement au milieu d'une fiche) ; s'il échoue, AucunMoteur.
    vision : la question contient des images (seuls les moteurs marqués "vision" dans la configuration).
    exclure_familles : contrôle croisé (règle 3.8) : familles de modèle interdites pour cette question.
    exclure_moteurs : moteurs à ne pas reprendre (l'agent vient d'en recevoir une réponse inutilisable).
    seulement : moteurs permis pour cet agent (2026-12-15 : CADMOS rédigé par un moteur de secours = fiche inutilisable).
    Renvoie {"texte", "moteur", "modele", "famille", "jetons", "ecartes"} (ecartes = {moteur: raison}).
    """
    cfg = charger_config()
    marges = cfg["marges"]
    q = charger_quotas()
    moteurs = cfg["moteurs"]
    if moteur_impose:
        moteurs = [m for m in moteurs if m["nom"] == moteur_impose]
    en_ligne = trier_par_sante([m for m in moteurs if not m.get("dernier_recours")], q)
    recours = [m for m in moteurs if m.get("dernier_recours")]
    raisons = {}
    base = estimer_jetons(messages, max_jetons)
    for moteur in en_ligne + recours:
        nom = moteur["nom"]
        s = etat(q, nom)
        estimation = estimation_moteur(s, base)
        raison = "écarté par l'agent (réponse inutilisable juste avant)" if nom in exclure_moteurs else \
            "non permis pour cet agent" if seulement and nom not in seulement else \
            disponible(moteur, marges, s, sujet, critique, exclure_familles, vision, estimation, q)
        if raison:
            raisons[nom] = raison
            continue
        passagere_deja = False
        for essai, attente in enumerate(marges["attentes_429_s"] + [None]):
            attendre_debit(moteur, marges, s, estimation)
            s["minute"].append(time.time())
            s["jetons_minute"].append([time.time(), estimation])
            s["requetes"] += 1
            sauver_quotas(q)
            try:
                texte, jetons, limites = appeler(moteur, messages, max_jetons, temperature)
            except ErreurMoteur as e:
                if e.code == 429 and enveloppe(moteur) and re.search(r"daily free allocation|\b3036\b", str(e)):
                    # Enveloppe du jour vide : attendre ne sert à rien, et ses autres modèles sont vides aussi.
                    for m in cfg["moteurs"]:
                        if enveloppe(m) and m.get("cle_env") == moteur.get("cle_env"):
                            etat(q, m["nom"])["pause_jusqu_a"] = prochaine_remise()
                    raisons[nom] = "enveloppe gratuite du jour vide : pause jusqu'à la remise à zéro (0 h UTC)"
                    journal(f"[aiguilleur] {nom} écarté : {raisons[nom]}")
                    sauver_quotas(q)
                    break
                if e.code == 429 and attente is not None:
                    journal(f"[aiguilleur] {nom} : trop de requêtes, nouvel essai dans {attente} s")
                    time.sleep(attente)
                    continue
                if e.code in PASSAGERES and not passagere_deja and not moteur.get("dernier_recours"):
                    passagere_deja = True
                    journal(f"[aiguilleur] {nom} : raté passager ({str(e)[:80]}), nouvel essai dans {ATTENTE_PASSAGERE_S} s")
                    time.sleep(ATTENTE_PASSAGERE_S)
                    continue
                if e.code == 429:
                    if enveloppe(moteur):  # modèle saturé : le nombre de requêtes n'apprend rien (limite en neurones)
                        s["pause_jusqu_a"] = prochaine_remise()
                        raisons[nom] = "429 répétés : pause jusqu'à la remise à zéro (0 h UTC)"
                    else:
                        s["pause_jusqu_a"] = time.time() + marges["pause_apres_429_h"] * 3600
                        constatee = e.limite or s["requetes"]
                        s["plafond_appris"] = max(1, int(constatee * marges["baisse_apres_429"]))
                        raisons[nom] = "429 répétés : pause 24 h"
                elif e.code == 413:  # trop long selon le moteur : on apprend son compte et on passe au moteur suivant
                    f = apprendre_413(s, base, str(e))
                    raisons[nom] = f"requête trop longue (HTTP 413, ~{estimation} jetons estimés) : estimation × {f} désormais"
                else:
                    raisons[nom] = str(e)[:200]
                if e.code != 413:  # un 413 n'est pas une panne : la question était trop longue pour lui
                    noter_echec(s, raisons[nom])
                journal(f"[aiguilleur] {nom} écarté : {raisons[nom][:150]}")
                sauver_quotas(q)
                break
            s["jetons"] += jetons
            if enveloppe(moteur):
                q["neurones"] = round(q.get("neurones", 0) + neurones(moteur, jetons, (limites or {}).get("jetons-recus", 0)), 1)
            if jetons:  # jetons réels à la place de l'estimation
                s["jetons_minute"][-1][1] = jetons
            s["echecs_429"] = 0
            sauver_quotas(q)
            return {"texte": texte, "moteur": nom, "modele": moteur["modele"], "famille": moteur.get("famille"), "jetons": jetons,
                    "ecartes": dict(raisons)}
        else:
            continue  # toutes les attentes 429 épuisées sans réponse : moteur suivant
    e = AucunMoteur("aucun moteur disponible : " + "; ".join(f"{k} = {v}" for k, v in raisons.items()))
    e.raisons = dict(raisons)
    raise e


ATTENTE_RETEST_S = 30


def tester(alerte=False):
    """Essaie chaque moteur un par un avec une petite question. Code de sortie 1 si aucun ne répond ; avec alerte
    (test hebdomadaire, résilience 2026-12-14), code 1 dès qu'un moteur actif muni de sa clé ne répond plus : l'échec
    du flux GitHub envoie alors un courriel au propriétaire (le moteur « pc », dernier recours local, est ignoré)."""
    cfg = charger_config()
    # Vraie petite tâche JSON (2026-12-14) : un moteur qui « réfléchit » sans rien rendre est repéré ici, pas en pleine chaîne.
    question = [{"role": "user", "content": 'Réponds uniquement avec ce JSON, sans rien d\'autre : {"ok": true}'}]
    ok = 0
    tombes, familles_ok = [], set()
    for m in cfg["moteurs"]:
        if not m.get("actif", True):
            print(f"- {m['nom']} : désactivé")
            continue
        cle = m.get("cle_env")
        if cle and not os.environ.get(cle):
            print(f"- {m['nom']} : clé {cle} absente")
            continue
        try:
            debut = time.time()
            try:
                texte, jetons, limites = appeler(m, question, 600, 0, delai_max=60)
            except ErreurMoteur as e:
                # Raté passager (surcharge 429/503, coupure) : une seconde chance avant d'alerter.
                if m.get("dernier_recours") or not (alerte and (e.code in (429, 500, 502, 503, 504) or e.code is None)):
                    raise
                print(f"- {m['nom']} : raté passager ({str(e)[:80]}), nouvel essai dans 30 s")
                time.sleep(ATTENTE_RETEST_S)
                debut = time.time()
                texte, jetons, limites = appeler(m, question, 600, 0, delai_max=60)
            if '"ok"' not in texte.replace(" ", "").lower():
                raise ErreurMoteur(f"réponse hors consigne : « {texte.strip()[:80]} »", code="hors-consigne")
            print(f"- {m['nom']} ({m['modele']}) : OK en {time.time() - debut:.1f} s, réponse « {texte.strip()[:40]} », {jetons} jetons")
            if limites:
                print("    limites annoncées : " + ", ".join(f"{k}={v}" for k, v in sorted(limites.items())))
            ok += 1
            familles_ok.add(m.get("famille"))
        except ErreurMoteur as e:
            print(f"- {m['nom']} ({m['modele']}) : ÉCHEC — {str(e)[:300]}")
            if not m.get("dernier_recours"):
                tombes.append(m["nom"])
            if e.code == 404:
                print("    modèles disponibles : " + ", ".join(lister_modeles(m))[:1500])
    print(f"\n{ok} moteur(s) répondent sur {len(cfg['moteurs'])}. Familles qui répondent : {', '.join(sorted(f for f in familles_ok if f))}.")
    if alerte and tombes:
        print(f"ALERTE : moteur(s) tombé(s) : {', '.join(tombes)}. Les remplaçants prennent le relais ; vérifier l'offre "
              "du fournisseur (offre gratuite changée ? clé expirée ?) et mettre à jour config/moteurs.json.")
        return 1
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--test":
        sys.exit(tester(alerte="--alerte" in sys.argv))
    if len(sys.argv) > 1:
        r = demander([{"role": "user", "content": " ".join(sys.argv[1:])}])
        print(f"[{r['moteur']} / {r['modele']}]\n{r['texte']}")
        sys.exit(0)
    print(__doc__)
