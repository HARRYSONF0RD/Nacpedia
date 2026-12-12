"""MNÉMOSYNE, le Retour arrière (script sans IA, PLAN.md section 5) : si le site en ligne est cassé après un changement,
remet le dépôt dans son dernier état sain connu (mesuré par CERBÈRE, outils/garde.py).

Décision (fonction decider, testée) :
- copie principale en panne moins de 2 vérifications de suite → rien (panne passagère) ;
- aucun état sain connu, ou état sain = commit actuel → alerte seulement (panne de l'hébergeur : rien à annuler) ;
- un retour arrière déjà fait dans les dernières 24 h et toujours en panne → STOP (un humain doit regarder) ;
- sinon → retour : un commit qui remet tous les fichiers suivis tels qu'ils étaient au commit sain
  (rien n'est effacé de l'historique), avec la ligne « Retour-arriere: <sha> » que l'IGPH reconnaît.

  python outils/retour_arriere.py decider            affiche la décision (aucune action)
  python outils/retour_arriere.py appliquer [--envoyer]   applique (commit ; --envoyer = push sur main)
"""
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "outils"))
import garde  # noqa: E402
import igph  # noqa: E402

ECHECS_AVANT_RETOUR = 2
DELAI_ENTRE_RETOURS = timedelta(hours=24)
ROBOT = ("github-actions[bot]", "41898282+github-actions[bot]@users.noreply.github.com")
LIGNE = "Retour-arriere: "


def _git(args, racine=RACINE, robot=False):
    pre = ["-c", f"user.name={ROBOT[0]}", "-c", f"user.email={ROBOT[1]}"] if robot else []
    r = subprocess.run(["git", *pre, *args], cwd=racine, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        raise RuntimeError(f"git {' '.join(args)} : {r.stderr.strip()}")
    return r.stdout


def est_ancetre(sha, racine=RACINE):
    return subprocess.run(["git", "merge-base", "--is-ancestor", sha, "HEAD"], cwd=racine, capture_output=True).returncode == 0


def decider(etat, commit_actuel, ancetre=lambda sha: True, maintenant=None):
    """Renvoie (action, motif) ; action = "rien" | "alerte" | "stop" | "retour"."""
    principale = (etat or {}).get("principale")
    echecs = (etat or {}).get("echecs_consecutifs", {}).get(principale, 0)
    if echecs < ECHECS_AVANT_RETOUR:
        return "rien", f"copie principale : {echecs} échec(s) de suite (seuil {ECHECS_AVANT_RETOUR})"
    sain = (etat or {}).get("dernier_sain") or {}
    if not sain.get("commit"):
        return "alerte", "site en panne, mais aucun état sain connu : rien à restaurer"
    if commit_actuel and commit_actuel.startswith(sain["commit"][:12]):
        return "alerte", "site en panne sans changement depuis le dernier état sain : panne de l'hébergeur"
    if not ancetre(sain["commit"]):
        return "alerte", f"état sain {sain['commit'][:8]} absent de l'historique de main : retour refusé"
    dernier = (etat or {}).get("dernier_retour")
    now = maintenant or datetime.now(timezone.utc)
    if dernier and now - datetime.fromisoformat(dernier["date"]) < DELAI_ENTRE_RETOURS:
        return "stop", "toujours en panne après un retour arrière de moins de 24 h : arrêt, un humain doit regarder"
    return "retour", f"retour à la version {sain.get('version')} ({sain['commit'][:8]})"


def revenir(sain, version, racine=RACINE):
    """Commit qui remet tous les fichiers suivis dans l'état du commit sain. Renvoie le nouveau sha."""
    # .github exclu : le jeton du robot n'a pas le droit de pousser des flux GitHub (l'humain est prévenu).
    _git(["restore", f"--source={sain}", "--staged", "--worktree", "--", ":/", ":(exclude,top).github"], racine)
    if not _git(["status", "--porcelain", "--untracked-files=no"], racine).strip():
        raise RuntimeError("rien à restaurer : l'arbre est déjà celui du commit sain")
    message = (f"MNÉMOSYNE : retour à la version {version} (site en ligne en panne)\n\n"
               f"Retour automatique décidé par outils/retour_arriere.py après les vérifications de CERBÈRE.\n\n{LIGNE}{sain}")
    _git(["commit", "-q", "-m", message], racine, robot=True)
    return _git(["rev-parse", "HEAD"], racine).strip()


def appliquer(racine=RACINE, envoyer=False, maintenant=None):
    racine = Path(racine)
    etat = garde.lire_json(racine / garde.SANTE, {})
    action, motif = decider(etat, garde.commit_local(racine), lambda s: est_ancetre(s, racine), maintenant)
    if action == "retour":
        sain = etat["dernier_sain"]
        igph.greffer("MNÉMOSYNE", "retour arrière", {"vers": sain["commit"], "version": sain.get("version"), "motif": motif},
                     ["etat/sante.json"], racine=racine)
        nouveau = revenir(sain["commit"], sain.get("version"), racine)
        # Noté AVANT l'envoi : si l'envoi échoue, la vérification suivante passe à STOP au lieu de boucler.
        etat["dernier_retour"] = {"date": (maintenant or datetime.now(timezone.utc)).isoformat(timespec="seconds"),
                                  "vers": sain["commit"], "commit": nouveau}
        (racine / garde.SANTE).write_text(json.dumps(etat, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        if subprocess.run(["git", "diff", "--quiet", sain["commit"], "HEAD", "--", ".github"], cwd=racine).returncode:
            motif += " ; ATTENTION : les flux .github n'ont pas été remis (à faire par un humain)"
        if envoyer:
            _git(["push", "-q", "origin", "HEAD:main"], racine)
    elif action == "stop" and not igph.stop_actif(racine):
        igph.creer_stop(motif, "MNÉMOSYNE (script de sécurité)", racine)
    return action, motif


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    if not argv or argv[0] not in ("decider", "appliquer"):
        print(__doc__)
        return 2
    if argv[0] == "decider":
        etat = garde.lire_json(RACINE / garde.SANTE, {})
        action, motif = decider(etat, garde.commit_local(), est_ancetre)
    else:
        action, motif = appliquer(envoyer="--envoyer" in argv)
    print(f"MNÉMOSYNE : {action} — {motif}")
    # Code 1 = un humain doit être prévenu (le flux GitHub échoue et envoie un courriel au propriétaire).
    return 0 if action == "rien" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
