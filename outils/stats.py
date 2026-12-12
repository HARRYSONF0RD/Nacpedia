"""Collecteur de stats (script sans IA, PLAN.md section 5) : les chiffres de la semaine pour l'Analyste CLIO.

Ne calcule que ce qui se mesure sans IA et sans pisteur :
- contenu : fiches par fichier, fiches bêta, fiches écrites par le conseil, fiches non modifiées depuis plus de 6 mois
  (date du dernier commit de chaque fiche : la liste de travail d'ARGOS) ;
- signalements : Issues GitHub ouvertes / reçues dans la semaine, par étiquette (signalement, idée, rejeté…) ;
- visites : statistiques du dépôt GitHub si le jeton y a accès, sinon « indisponible » (aucune mesure d'audience
  installée sur le site : choix à faire par le fondateur).
Résultat : etat/stats/<année>-S<semaine>.json et etat/stats/derniere.json (branche travail).

  python outils/stats.py collecter [--sans-github]
"""
import json
import subprocess
import sys
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
DOSSIER = "etat/stats"
DEPOT = "HARRYSONF0RD/Nacpedia"
VIEILLE = timedelta(days=183)


def dates_fiches(racine=RACINE):
    """{chemin de fiche: date du dernier commit} en une seule lecture de l'historique."""
    r = subprocess.run(["git", "log", "--format=%x00%cs", "--name-only", "--", "data/especes"], cwd=racine,
                       capture_output=True, text=True, encoding="utf-8")
    dates = {}
    for bloc in r.stdout.split("\x00")[1:]:
        lignes = [l.strip() for l in bloc.splitlines() if l.strip()]
        if not lignes:
            continue
        for f in lignes[1:]:
            dates.setdefault(f, lignes[0])  # le premier vu = le plus récent
    return dates


def contenu(racine=RACINE, aujourd_hui=None):
    racine = Path(racine)
    jour = aujourd_hui or date.today()
    dates = dates_fiches(racine)
    par_fichier, beta, conseil, vieilles = Counter(), 0, 0, []
    for f in sorted((racine / "data" / "especes").glob("*/*.json")):
        if f.name.startswith("_"):
            continue
        try:
            fiche = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            continue
        par_fichier[f.parent.name] += 1
        beta += fiche.get("acces") == "beta"
        conseil += fiche.get("redigePar") == "conseil-ia"
        rel = f.relative_to(racine).as_posix()
        quand = fiche.get("miseAJour") or dates.get(rel)
        if quand and jour - date.fromisoformat(quand[:10]) > VIEILLE:
            vieilles.append({"fiche": rel, "derniere_modification": quand[:10]})
    vieilles.sort(key=lambda v: v["derniere_modification"])
    return {"total": sum(par_fichier.values()), "par_fichier": dict(par_fichier), "beta": beta, "ecrites_par_le_conseil": conseil,
            "plus_de_6_mois": len(vieilles), "a_mettre_a_jour": vieilles[:50]}


def _gh(chemin):
    r = subprocess.run(["gh", "api", chemin], capture_output=True, text=True, encoding="utf-8")
    if r.returncode:
        return None
    try:
        return json.loads(r.stdout)
    except ValueError:
        return None


def resumer_issues(issues, depuis):
    """issues = réponses de l'API GitHub (sans les pull requests). Fonction pure, testée."""
    ouvertes, semaine = Counter(), Counter()
    for i in issues:
        if "pull_request" in i:
            continue
        etiquettes = [l["name"] for l in i.get("labels", [])] or ["sans étiquette"]
        if i.get("state") == "open":
            ouvertes.update(etiquettes)
        if datetime.fromisoformat(i["created_at"].replace("Z", "+00:00")) >= depuis:
            semaine.update(etiquettes)
    return {"ouvertes": sum(1 for i in issues if i.get("state") == "open" and "pull_request" not in i),
            "ouvertes_par_etiquette": dict(ouvertes), "recues_cette_semaine": dict(semaine)}


def github(maintenant=None):
    depuis = (maintenant or datetime.now(timezone.utc)) - timedelta(days=7)
    issues = _gh(f"repos/{DEPOT}/issues?state=all&per_page=100&since={depuis.date().isoformat()}T00:00:00Z")
    ouvertes = _gh(f"repos/{DEPOT}/issues?state=open&per_page=100")
    vues = _gh(f"repos/{DEPOT}/traffic/views")
    res = {"signalements": resumer_issues({i["id"]: i for i in (issues or []) + (ouvertes or [])}.values(), depuis)
           if issues is not None else "indisponible"}
    res["visites_du_depot"] = {"vues": vues.get("count"), "visiteurs": vues.get("uniques")} if vues else "indisponible"
    res["visites_du_site"] = "indisponible : aucune mesure d'audience installée (à décider par le fondateur)"
    return res


def collecter(racine=RACINE, avec_github=True, maintenant=None):
    racine = Path(racine)
    now = maintenant or datetime.now(timezone.utc)
    annee, semaine, _ = now.date().isocalendar()
    stats = {"date": now.isoformat(timespec="seconds"), "semaine": f"{annee}-S{semaine:02d}", "contenu": contenu(racine, now.date())}
    if avec_github:
        stats.update(github(now))
    dossier = racine / DOSSIER
    dossier.mkdir(parents=True, exist_ok=True)
    texte = json.dumps(stats, indent=1, ensure_ascii=False) + "\n"
    for nom in (f"{stats['semaine']}.json", "derniere.json"):
        (dossier / nom).write_text(texte, encoding="utf-8", newline="\n")
    return stats


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    if not argv or argv[0] != "collecter":
        print(__doc__)
        return 2
    s = collecter(avec_github="--sans-github" not in argv)
    c = s["contenu"]
    print(f"Semaine {s['semaine']} : {c['total']} fiches ({c['beta']} bêta, {c['ecrites_par_le_conseil']} du conseil), "
          f"{c['plus_de_6_mois']} non modifiées depuis plus de 6 mois")
    if "signalements" in s:
        print(f"Signalements : {s['signalements']}")
        print(f"Visites du dépôt : {s['visites_du_depot']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
