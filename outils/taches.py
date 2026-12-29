"""Le chef d'orchestre des tâches (script sans IA ; format accepté par le fondateur le 2026-12-29).

Trois listes, toujours dans cet ordre :
  1. OBLIGATOIRES (config/taches.json) : chaque nuit, semaine, mois ou trimestre ;
  2. RÉACTIONS (même fichier) : « si ceci a changé depuis la dernière nuit, refaire cela » ;
  3. EXCEPTIONNEL : les travaux votés (fiches, idées, code), lancés ensuite par outils/session.py.
Les listes 1 et 2 ne changent qu'en PLUS : un vote (outils/effectif.py) peut ajouter une tâche ou en accélérer une, aucune
fonction ne sait en retirer ou en espacer. Une tâche sous le plancher (reference/taches-plancher.json) est rétablie d'office.
Une tâche n'est faite que si son action rend « ok » ET une preuve non vide. Ratée = en tête la nuit suivante ; après
ECHECS_MAX échecs de suite, elle passe en rouge sur « Le travail des IA » et part à la forge (outils/forge.py).

  python outils/taches.py etat       où en est chaque tâche
"""
import fnmatch
import json
import os
import subprocess
import sys
import time
import traceback
from datetime import date
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "outils"))
import igph  # noqa: E402
import moteur  # noqa: E402

LISTE = "config/taches.json"
PLANCHER = "reference/taches-plancher.json"
ETAT = "etat/taches.json"
ALERTES = "etat/entretien/alertes.json"
FREQUENCES = {"nuit": 1, "semaine": 7, "mois": 28, "trimestre": 90}
ECHECS_MAX = 3
MINUTES_MAX = 25
REQUETES_MAX = 30  # sur les 160 de la nuit : le reste va à la forge, aux votes et à la fiche


def _lire(racine, chemin, defaut):
    try:
        return json.loads((Path(racine) / chemin).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return defaut


def _ecrire(racine, chemin, valeur):
    f = Path(racine) / chemin
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(valeur, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


def plus_frequente(a, b):
    return min((a, b), key=lambda f: FREQUENCES[f])


def liste(racine=RACINE):
    """Tâches en vigueur = fichier du fondateur, relevé au plancher, plus les ajouts votés (jamais moins)."""
    base = {t["id"]: dict(t) for t in _lire(racine, LISTE, {}).get("obligatoires", [])}
    for i, f in _lire(racine, PLANCHER, {}).get("obligatoires", {}).items():
        t = base.setdefault(i, {"id": i, "titre": i, "frequence": f, "responsable": "?", "retablie": True})
        t["frequence"] = plus_frequente(t["frequence"], f)
    import effectif
    for a in effectif.lire(racine)["taches"]:
        if a.get("accelere") in base:
            t = base[a["accelere"]]
            t["frequence"] = plus_frequente(t["frequence"], a["frequence"])
        elif not a.get("accelere"):
            base.setdefault(a["id"], {**a, "ia": 3, "votee": True})
    return list(base.values())


def ecarts_au_plancher(donnees, plancher):
    """Ce qui manque ou recule par rapport au plancher (vide = conforme)."""
    par = {t["id"]: t["frequence"] for t in donnees.get("obligatoires", [])}
    r = {x["si"]: set(x["refaire"]) for x in donnees.get("reactions", [])}
    e = [f"tâche retirée : {i}" for i in plancher["obligatoires"] if i not in par]
    e += [f"tâche espacée : {i}" for i, f in plancher["obligatoires"].items() if i in par and FREQUENCES[par[i]] > FREQUENCES[f]]
    e += [f"réaction réduite : {s}" for s, x in plancher.get("reactions", {}).items() if set(x) - r.get(s, set())]
    return e


def fichiers_changes(racine, depuis):
    """Fichiers changés depuis un commit ; None si on ne peut pas savoir."""
    r = subprocess.run(["git", "diff", "--name-only", f"{depuis}..HEAD"], cwd=racine, capture_output=True, text=True, encoding="utf-8")
    return None if r.returncode else r.stdout.split("\n")


def reactions(racine, changes):
    """{tâche: raison} des tâches à refaire à cause des fichiers changés."""
    sortie = {}
    plancher = _lire(racine, PLANCHER, {}).get("reactions", {})
    for r in _lire(racine, LISTE, {}).get("reactions", []):
        if any(fnmatch.fnmatch(c, m) for c in changes if c for m in r["fichiers"]):
            for t in dict.fromkeys([*r["refaire"], *plancher.get(r["si"], [])]):
                sortie.setdefault(t, r["si"])
    return sortie


def a_faire(taches, suivi, jour, demandees):
    """Tâches dues, dans l'ordre : ratées, puis demandées par une réaction, puis les plus en retard. Un travail de fond (des mois,
    coupé et repris chaque nuit) passe en dernier : il prend les requêtes qui restent."""
    dues = []
    for n, t in enumerate(taches):
        s = suivi.get(t["id"], {})
        retard = (date.fromisoformat(jour) - date.fromisoformat(s["fait_le"])).days / FREQUENCES[t["frequence"]] if s.get("fait_le") else 99
        if s.get("echecs") or t["id"] in demandees or retard >= 1:
            # Les plus fréquentes d'abord à retard égal : le premier soir, le quotidien passe avant le trimestriel.
            dues.append(((3 if t.get("fond") else 0 if s.get("echecs") else 1 if t["id"] in demandees else 2), -retard, FREQUENCES[t["frequence"]], n, t))
    return [x[-1] for x in sorted(dues, key=lambda x: x[:4])]


class SousBudget:
    """Plafond de requêtes d'IA propre à l'entretien, pris sur le budget de la nuit."""

    def __init__(self, demander, maximum):
        self._d, self.reste = demander, maximum
        self.vrai_moteur = getattr(demander, "vrai_moteur", False)

    def __call__(self, messages, **k):
        if self.reste <= 0:
            raise moteur.AucunMoteur("plafond de requêtes de l'entretien atteint")
        self.reste -= 1
        return self._d(messages, **k)


def nuit(ctx, actions=None, minutes=MINUTES_MAX):
    import entretien
    actions = entretien.ACTIONS if actions is None else actions
    racine, jour = Path(ctx["racine"]), ctx["date"][:10]
    etat = _lire(racine, ETAT, {})
    suivi = etat.setdefault("suivi", {})
    ici = subprocess.run(["git", "rev-parse", "HEAD"], cwd=racine, capture_output=True, text=True).stdout.strip()
    changes = fichiers_changes(racine, etat["commit"]) if etat.get("commit") else None
    # Une réaction reste demandée tant que la tâche n'a pas réussi, même si la nuit s'arrête avant.
    demandees = {**etat.get("demandees", {}), **(reactions(racine, changes) if changes is not None else {})}
    alertes = _lire(racine, ALERTES, {})
    budget = SousBudget(ctx["demander"], REQUETES_MAX)
    c = {**ctx, "demander": budget}
    t0, faites, ratees, reportees = time.monotonic(), [], [], []
    for t in a_faire(liste(racine), suivi, jour, demandees):
        if time.monotonic() - t0 > minutes * 60 or t.get("ia", 0) > budget.reste:
            reportees.append(t["id"])
            continue
        s = suivi.setdefault(t["id"], {})
        try:
            if t.get("votee"):
                r = entretien.veille_ia(c, t)
            elif t["id"] in actions:
                r = actions[t["id"]](c)
            else:
                r = {"ok": False, "resume": "aucune action de ce nom", "preuve": {}, "alertes": []}
        except Exception as e:  # noqa: BLE001 — une tâche qui plante est notée, les autres continuent
            traceback.print_exc()
            r = {"ok": False, "resume": f"{type(e).__name__} : {str(e)[:150]}", "preuve": {}, "alertes": []}
        s.update(essaye_le=jour, resume=str(r["resume"])[:300], titre=t["titre"], responsable=t["responsable"], frequence=t["frequence"])
        if r.get("ok") and r.get("preuve"):
            s.update(fait_le=jour, echecs=0, preuve=r["preuve"])
            alertes[t["id"]] = r.get("alertes") or []
            demandees.pop(t["id"], None)
            faites.append(t["id"])
        else:
            s["echecs"] = s.get("echecs", 0) + 1
            if r.get("alertes"):
                alertes[t["id"]] = r["alertes"]
            ratees.append(t["id"])
        igph.greffer("chef d'orchestre", f"tâche {'faite' if t['id'] in faites else 'ratée'} : {t['id']}", {"resume": s["resume"]}, racine=racine)
    if ctx.get("fichiers") or c.get("fichiers"):
        envoi = publier_fichiers(ctx, c.pop("fichiers", []))
        if envoi:
            ratees.append(envoi)
    etat.update(demandees=demandees, reportees=reportees, le=jour, **({"commit": ici} if ici else {}))
    _ecrire(racine, ETAT, etat)
    _ecrire(racine, ALERTES, alertes)
    graves = sum(a["gravite"] == "bloquante" for x in alertes.values() for a in x)
    return (f"{len(faites)} tâche(s) faite(s), {len(ratees)} ratée(s)" + (f" ({', '.join(ratees)})" if ratees else "")
            + f", {len(reportees)} reportée(s) ; {graves} alerte(s) grave(s)")


def publier_fichiers(ctx, fichiers):
    """Envoie les fiches mises à jour (preuves, passages en public). Refusé si un fichier protégé est touché. Renvoie None ou le motif d'échec."""
    if not fichiers or not ctx.get("envoyer", True) or ctx["config"].get("mode") == "a_blanc":
        return None
    import iris
    if os.environ.get("GITHUB_ACTIONS") != "true":
        return None  # sur un ordinateur, un échec d'envoi effacerait le travail en cours (reset)
    racine = Path(ctx["racine"])
    noms = [Path(f).relative_to(racine).as_posix() for f in fichiers]
    base = iris._git(["rev-parse", "HEAD"], racine, robot=False).strip()
    try:
        iris._git(["add", "--", *noms], racine)
        if not iris._git(["diff", "--cached", "--name-only"], racine).strip():
            return None  # déjà en ligne
        iris._git(["commit", "-q", "-m", f"Entretien : {len(noms)} fiche(s) mise(s) à jour (preuves, passages en public)"], racine)
        if igph.verifier_commits(base, "HEAD", racine):
            raise RuntimeError("Coffre-fort")
        for _ in range(3):
            try:
                iris._git(["pull", "-q", "--rebase", "--autostash", "origin", "main"], racine)
                iris._git(["push", "-q", "origin", "HEAD:main"], racine, robot=False)
                return None
            except RuntimeError as e:
                erreur = e
        raise erreur
    except RuntimeError as e:
        subprocess.run(["git", "rebase", "--abort"], cwd=racine, capture_output=True)
        iris._git(["reset", "-q", "--hard", base], racine, robot=False)
        return f"envoi des fiches ({str(e)[:80]})"


def bilan(racine=RACINE):
    """Pour la page publique : ce qui est fait, en rouge ce qui échoue ECHECS_MAX fois de suite."""
    e = _lire(racine, ETAT, {})
    suivi, alertes = e.get("suivi", {}), _lire(racine, ALERTES, {})
    noms = [t["id"] for t in liste(racine)]
    if not suivi:
        return None
    return {"le": e.get("le"), "total": len(noms), "a_jour": sum(1 for i in noms if suivi.get(i, {}).get("fait_le") and not suivi[i].get("echecs")),
            "bloquees": [suivi[i]["titre"] for i in noms if suivi.get(i, {}).get("echecs", 0) >= ECHECS_MAX],
            "alertes_graves": sum(a["gravite"] == "bloquante" for x in alertes.values() for a in x),
            "alertes": sum(a["gravite"] != "info" for x in alertes.values() for a in x)}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    suivi_ = _lire(RACINE, ETAT, {}).get("suivi", {})
    for t_ in liste():
        s_ = suivi_.get(t_["id"], {})
        print(f"{t_['frequence']:<10}{t_['id']:<22}{s_.get('fait_le') or 'jamais':<12}{s_.get('echecs', 0)} échec(s)  {s_.get('resume', '')[:90]}")
