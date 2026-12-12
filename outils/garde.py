"""CERBÈRE, le Chien de garde (script sans IA, PLAN.md section 1 bis) : santé du site toutes les 6 h.

Pour chaque copie de config/miroirs.json : la page d'accueil, un wiki, les données (versions, résumé, une liste de fiches)
et le service worker répondent et sont cohérents. Les API utilisées par les agents sont testées (information seulement).
Résultat dans etat/sante.json (branche travail) : échecs consécutifs par copie, dernier état sain connu (commit déployé),
historique court. MNÉMOSYNE (outils/retour_arriere.py) décide ensuite d'un retour arrière.

  python outils/garde.py verifier [--commit <sha>]   écrit etat/sante.json ; code 1 si la copie principale est en panne
"""
import json
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
MIROIRS = "config/miroirs.json"
SANTE = "etat/sante.json"
SESSION = "etat/derniere-session.json"
AGENT = "Nacpedia-garde/1.0 (+https://github.com/HARRYSONF0RD/Nacpedia)"
DELAI = 20
BAISSE_MAX = 0.05          # plus de 5 % de fiches en moins en ligne = panne
SESSION_MAX_H = 26         # aucune session depuis 26 h = alerte
HISTORIQUE = 40


def lire(url, delai=DELAI):
    """Renvoie (code HTTP, corps en texte). Code 0 si injoignable."""
    req = urllib.request.Request(url, headers={"User-Agent": AGENT, "Cache-Control": "no-cache"})
    try:
        with urllib.request.urlopen(req, timeout=delai) as r:
            return r.status, r.read(30_000_000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except Exception as e:  # noqa: BLE001 — toute panne réseau compte comme injoignable
        return 0, str(e)[:200]


def verifier_copie(base, lecteur=lire):
    """Renvoie {"ok", "erreurs", "version", "fiches", "duree"}."""
    base = base.rstrip("/") + "/"
    debut, erreurs, version, fiches, commit = time.monotonic(), [], None, 0, None
    code, corps = lecteur(base)
    if code != 200 or "Nacpedia" not in corps:
        erreurs.append(f"accueil : HTTP {code}" + ("" if code != 200 else ", contenu inattendu"))
    code, corps = lecteur(base + "wiki-eau-douce.html")
    if code != 200 or "<html" not in corps.lower():
        erreurs.append(f"wiki eau douce : HTTP {code}")
    code, corps = lecteur(base + "donnees/versions.json")
    try:
        version = json.loads(corps)["actuelle"]
        commit = json.loads(corps).get("commit")
    except (ValueError, KeyError, TypeError):
        erreurs.append(f"versions.json illisible (HTTP {code})")
    code, corps = lecteur(base + "donnees/resume.json")
    try:
        fiches = sum(int(h.get("total", 0)) for h in json.loads(corps).values())
        if fiches <= 0:
            erreurs.append("resume.json : aucune fiche")
    except (ValueError, AttributeError, TypeError):
        erreurs.append(f"resume.json illisible (HTTP {code})")
    code, corps = lecteur(base + "donnees/poisson.json")
    try:
        if not isinstance(json.loads(corps), list) or not json.loads(corps):
            erreurs.append("poisson.json vide")
    except ValueError:
        erreurs.append(f"poisson.json illisible (HTTP {code})")
    code, corps = lecteur(base + "sw.js")
    if code != 200:
        erreurs.append(f"sw.js : HTTP {code}")
    elif version and f"'{version}'" not in corps:
        erreurs.append(f"sw.js ne correspond pas à la version {version} (déploiement à moitié fait)")
    return {"ok": not erreurs, "erreurs": erreurs, "version": version, "commit": commit, "fiches": fiches,
            "duree": round(time.monotonic() - debut, 1)}


def verifier_apis(apis, lecteur=lire):
    return {a["nom"]: lecteur(a["url"], 15)[0] == 200 for a in apis}


def lire_json(chemin, defaut):
    try:
        return json.loads(Path(chemin).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return defaut


def version_locale(racine=RACINE):
    try:
        return json.loads((Path(racine) / "versions.json").read_text(encoding="utf-8-sig"))[0]["version"]
    except (OSError, ValueError, KeyError, IndexError):
        return None


def commit_local(racine=RACINE):
    r = subprocess.run(["git", "rev-parse", "HEAD"], cwd=racine, capture_output=True, text=True)
    return r.stdout.strip() or None


def alerte_session(racine=RACINE, maintenant=None):
    """Sessions de nuit manquées (actif dès que la première session a écrit etat/derniere-session.json)."""
    s = lire_json(Path(racine) / SESSION, None)
    if not s or not s.get("date"):
        return None
    debut = datetime.fromisoformat(s["date"])
    if debut.tzinfo is None:
        debut = debut.replace(tzinfo=timezone.utc)
    ecart = (maintenant or datetime.now(timezone.utc)) - debut
    heures = ecart.total_seconds() / 3600
    return f"aucune session depuis {heures:.0f} h" if heures > SESSION_MAX_H else None


def mettre_a_jour(etat, resultats, apis, commit, version_depot, alerte=None, maintenant=None, connu=None):
    """Calcule le nouvel état de santé (fonction pure, testée)."""
    quand = (maintenant or datetime.now(timezone.utc)).isoformat(timespec="seconds")
    etat = dict(etat or {})
    echecs = dict(etat.get("echecs_consecutifs", {}))
    sain = etat.get("dernier_sain")
    for nom, r in resultats.items():
        # Une chute brutale du nombre de fiches est signalée (alerte) sans déclencher de retour arrière : elle peut
        # être voulue (archivage décidé par le conseil). Le rapport et le Bilan de l'IGPH en jugent.
        if r["ok"] and sain and sain.get("fiches") and r["fiches"] < sain["fiches"] * (1 - BAISSE_MAX):
            r["alerte"] = f"fiches en ligne : {sain['fiches']} → {r['fiches']} (plus de 5 % disparues)"
        echecs[nom] = 0 if r["ok"] else echecs.get(nom, 0) + 1
    principale = etat.get("principale")
    p = resultats.get(principale)
    # Dernier état sain = le commit du dépôt est réellement en ligne (son numéro est écrit dans versions.json par
    # scripts/construire.py ; à défaut, la version) et la copie principale fonctionne.
    # Si le site publie son commit, c'est CE commit qui est sain (même si d'autres ont été poussés depuis).
    en_ligne = (p or {}).get("commit")
    if p and p["ok"] and en_ligne and (connu is None or connu(en_ligne)):
        sain = {"commit": en_ligne, "version": p.get("version"), "fiches": p["fiches"], "date": quand}
    elif p and p["ok"] and not en_ligne and commit and version_depot and p.get("version") == version_depot:
        sain = {"commit": commit, "version": version_depot, "fiches": p["fiches"], "date": quand}
    histo = (etat.get("historique") or [])[-(HISTORIQUE - 1):]
    histo.append({"date": quand, "ok": {n: r["ok"] for n, r in resultats.items()}})
    etat.update({"date": quand, "copies": resultats, "apis": apis, "echecs_consecutifs": echecs,
                 "dernier_sain": sain, "alerte_session": alerte, "historique": histo})
    return etat


def verifier(racine=RACINE, lecteur=lire, commit=None):
    racine = Path(racine)
    conf = lire_json(racine / MIROIRS, {"copies": [], "apis": []})
    copies = conf.get("copies", [])
    principale = next((c["nom"] for c in copies if c.get("principale")), copies[0]["nom"] if copies else None)
    etat = lire_json(racine / SANTE, {})
    etat["principale"] = principale
    resultats = {c["nom"]: verifier_copie(c["url"], lecteur) for c in copies}
    apis = verifier_apis(conf.get("apis", []), lecteur)
    connu = lambda sha: subprocess.run(["git", "cat-file", "-e", f"{sha}^{{commit}}"], cwd=racine, capture_output=True).returncode == 0
    etat = mettre_a_jour(etat, resultats, apis, commit or commit_local(racine), version_locale(racine), alerte_session(racine),
                         connu=connu)
    (racine / SANTE).parent.mkdir(parents=True, exist_ok=True)
    (racine / SANTE).write_text(json.dumps(etat, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    return etat


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    if not argv or argv[0] != "verifier":
        print(__doc__)
        return 2
    commit = argv[argv.index("--commit") + 1] if "--commit" in argv else None
    e = verifier(commit=commit)
    for nom, r in e["copies"].items():
        print(f"{'✓' if r['ok'] else '✗'} {nom} : version {r['version']}, {r['fiches']} fiches, {r['duree']} s"
              + "".join(f"\n    - {x}" for x in r["erreurs"]))
    print("API : " + ", ".join(f"{n} {'✓' if ok else '✗'}" for n, ok in e["apis"].items()))
    if e.get("alerte_session"):
        print("ALERTE : " + e["alerte_session"])
    print(f"Dernier état sain : {(e.get('dernier_sain') or {}).get('version')} ({((e.get('dernier_sain') or {}).get('commit') or '')[:8]})")
    p = e["copies"].get(e["principale"])
    return 0 if p and p["ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
