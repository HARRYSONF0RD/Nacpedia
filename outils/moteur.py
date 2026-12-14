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
- sujets interdits par moteur (Mistral : santé, maladies, légalité) ;
- rôles critiques : jamais un modèle de moins de 9 milliards de paramètres ;
- le PC (Ollama) seulement en dernier recours ;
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
from datetime import datetime, timezone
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


def charger_quotas():
    try:
        q = json.loads(QUOTAS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        q = {}
    if q.get("jour") != aujourd_hui():  # nouveau jour : compteurs du jour à zéro ; pauses et semaine gardées
        services = {}
        for n, s in q.get("services", {}).items():
            semaine = dict(s.get("semaine", {}))
            if q.get("jour"):
                semaine[q["jour"]] = s.get("requetes", 0)
            semaine = {j: v for j, v in sorted(semaine.items())[-6:]}  # 6 jours passés + aujourd'hui = 7
            services[n] = {"pause_jusqu_a": s.get("pause_jusqu_a", 0),
                           "plafond_appris": s.get("plafond_appris"), "semaine": semaine,
                           "facteur_jetons": s.get("facteur_jetons", 1.0)}
        q = {"jour": aujourd_hui(), "services": services}
    q.setdefault("services", {})
    return q


def sauver_quotas(q):
    QUOTAS.parent.mkdir(parents=True, exist_ok=True)
    QUOTAS.write_text(json.dumps(q, ensure_ascii=False, indent=1), encoding="utf-8")


def etat(q, nom):
    s = q["services"].setdefault(nom, {})
    for k, v in (("requetes", 0), ("jetons", 0), ("minute", []), ("pause_jusqu_a", 0),
                 ("plafond_appris", None), ("echecs_429", 0), ("semaine", {}), ("jetons_minute", []),
                 ("facteur_jetons", 1.0)):
        s.setdefault(k, v)
    return s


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


def estimer_jetons(messages, max_jetons):
    """Jetons d'une requête, estimés large : ~3 caractères par jeton (français, JSON) + réponse maximale."""
    return len(json.dumps(messages, ensure_ascii=False)) // 3 + max_jetons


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
    connus = []
    for m in cfg["moteurs"]:
        if m.get("dernier_recours") or disponible(m, marges, etat(q, m["nom"]), sujet, critique, exclure_familles, vision, 0):
            continue
        pt = plafond_jetons(m, marges)
        if pt:  # limite exprimée dans NOTRE estimation (facteur appris après un 413)
            connus.append(int(pt / etat(q, m["nom"]).get("facteur_jetons", 1.0)))
    return max(connus) - MARGE_RENVOI if connus else BUDGET_DEFAUT


def disponible(moteur, marges, s, sujet, critique, exclure_familles=(), vision=False, estimation=0):
    """Renvoie None si utilisable, sinon la raison (en français)."""
    if not moteur.get("actif", True):
        return "désactivé"
    if vision and not moteur.get("vision"):
        return "ne voit pas les images"
    if moteur.get("famille") in exclure_familles:
        return f"même famille de modèle ({moteur.get('famille')}) que l'agent contrôlé (règle 3.8)"
    if sujet and sujet in moteur.get("sujets_interdits", []):
        return f"interdit pour le sujet « {sujet} »"
    if critique and moteur.get("taille_b", 0) < TAILLE_MIN_CRITIQUE:
        return "modèle trop petit pour un rôle critique"
    cle = moteur.get("cle_env")
    if cle and not os.environ.get(cle):
        return f"clé {cle} absente"
    if s["pause_jusqu_a"] > time.time():
        return "en pause après des erreurs 429"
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
    except urllib.error.HTTPError as e:
        limite = e.headers.get("x-ratelimit-limit-requests") if e.headers else None
        detail = e.read()[:500].decode("utf-8", "replace")  # 500 : le « Requested N » d'un 413 doit rester lisible
        raise ErreurMoteur(f"HTTP {e.code} : {detail}", code=e.code,
                           limite=int(limite) if limite and limite.isdigit() else None)
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise ErreurMoteur(f"injoignable : {e}")
    try:
        texte = rep["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise ErreurMoteur("réponse illisible : " + json.dumps(rep)[:300])
    # Certains modèles (Gemma) écrivent leur réflexion avant la réponse : elle est retirée.
    texte = re.sub(r"<(thought|think)>.*?</\1>", "", texte or "", flags=re.S).strip()
    jetons = (rep.get("usage") or {}).get("total_tokens", 0)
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
             moteur_impose=None, journal=print, exclure_familles=(), vision=False):
    """Pose la question au premier moteur disponible.

    messages : liste {"role", "content"} (contenu PUBLIC uniquement).
    sujet : ex. "sante", "maladies", "legalite" (exclut les moteurs qui l'interdisent).
    critique : rôle critique (Vérificateur, Gardien…) → modèle ≥ 9B.
    moteur_impose : garder le même moteur pendant toute une tâche (PLAN : pas de
                    changement au milieu d'une fiche) ; s'il échoue, AucunMoteur.
    vision : la question contient des images (seuls les moteurs marqués "vision" dans la configuration).
    exclure_familles : contrôle croisé (règle 3.8) : familles de modèle interdites pour cette question.
    Renvoie {"texte", "moteur", "modele", "famille", "jetons"}.
    """
    cfg = charger_config()
    marges = cfg["marges"]
    q = charger_quotas()
    moteurs = cfg["moteurs"]
    if moteur_impose:
        moteurs = [m for m in moteurs if m["nom"] == moteur_impose]
    en_ligne = [m for m in moteurs if not m.get("dernier_recours")]
    recours = [m for m in moteurs if m.get("dernier_recours")]
    raisons = {}
    base = estimer_jetons(messages, max_jetons)
    for moteur in en_ligne + recours:
        nom = moteur["nom"]
        s = etat(q, nom)
        estimation = estimation_moteur(s, base)
        raison = disponible(moteur, marges, s, sujet, critique, exclure_familles, vision, estimation)
        if raison:
            raisons[nom] = raison
            continue
        for essai, attente in enumerate(marges["attentes_429_s"] + [None]):
            attendre_debit(moteur, marges, s, estimation)
            s["minute"].append(time.time())
            s["jetons_minute"].append([time.time(), estimation])
            s["requetes"] += 1
            sauver_quotas(q)
            try:
                texte, jetons, _ = appeler(moteur, messages, max_jetons, temperature)
            except ErreurMoteur as e:
                if e.code == 429 and attente is not None:
                    journal(f"[aiguilleur] {nom} : trop de requêtes, nouvel essai dans {attente} s")
                    time.sleep(attente)
                    continue
                if e.code == 429:
                    s["pause_jusqu_a"] = time.time() + marges["pause_apres_429_h"] * 3600
                    constatee = e.limite or s["requetes"]
                    s["plafond_appris"] = max(1, int(constatee * marges["baisse_apres_429"]))
                    raisons[nom] = "429 répétés : pause 24 h"
                elif e.code == 413:  # trop long selon le moteur : on apprend son compte et on passe au moteur suivant
                    f = apprendre_413(s, base, str(e))
                    raisons[nom] = f"requête trop longue (HTTP 413, ~{estimation} jetons estimés) : estimation × {f} désormais"
                else:
                    raisons[nom] = str(e)[:200]
                sauver_quotas(q)
                break
            s["jetons"] += jetons
            if jetons:  # jetons réels à la place de l'estimation
                s["jetons_minute"][-1][1] = jetons
            s["echecs_429"] = 0
            sauver_quotas(q)
            return {"texte": texte, "moteur": nom, "modele": moteur["modele"], "famille": moteur.get("famille"), "jetons": jetons}
    raise AucunMoteur("aucun moteur disponible : " + "; ".join(f"{k} = {v}" for k, v in raisons.items()))


ATTENTE_RETEST_S = 30


def tester(alerte=False):
    """Essaie chaque moteur un par un avec une petite question. Code de sortie 1 si aucun ne répond ; avec alerte
    (test hebdomadaire, résilience 2026-12-14), code 1 dès qu'un moteur actif muni de sa clé ne répond plus : l'échec
    du flux GitHub envoie alors un courriel au propriétaire (le moteur « pc », dernier recours local, est ignoré)."""
    cfg = charger_config()
    question = [{"role": "user", "content": "Réponds uniquement par le mot : OK"}]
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
                texte, jetons, limites = appeler(m, question, 300, 0, delai_max=60)
            except ErreurMoteur as e:
                # Raté passager (surcharge 429/503, coupure) : une seconde chance avant d'alerter.
                if m.get("dernier_recours") or not (alerte and (e.code in (429, 500, 502, 503, 504) or e.code is None)):
                    raise
                print(f"- {m['nom']} : raté passager ({str(e)[:80]}), nouvel essai dans 30 s")
                time.sleep(ATTENTE_RETEST_S)
                debut = time.time()
                texte, jetons, limites = appeler(m, question, 300, 0, delai_max=60)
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
