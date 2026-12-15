"""Résumé compact pour la reprise d'une séance de travail avec Claude (0 token : script seul).

  python outils/reprise.py            tâches ouvertes + git + dernier essai + quotas (~30 lignes)
  python outils/reprise.py essai [N]  diagnostic du dernier essai (ou du run N) : étapes, moteurs, raisons d'abandon
  python outils/reprise.py archiver   déplace les lignes de notes/historique.md de plus de 7 jours dans l'archive

Pourquoi (2026-12-14) : lire a-faire-demain + prochaines-etapes + quotas + brouillons coûtait ~15 000 jetons à chaque
reprise ; ce script donne les mêmes informations, filtrées (rien n'est résumé par une IA, donc rien n'est perdu ou inventé).
"""
import json
import re
import subprocess
import sys
import time
from datetime import date, timedelta
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
NOTES = RACINE / "notes"
WORKFLOW = "session-nuit.yml"


def sh(*cmd, defaut=""):
    try:
        r = subprocess.run(cmd, cwd=RACINE, capture_output=True, text=True, encoding="utf-8", timeout=60)
        return r.stdout.strip() if r.returncode == 0 else defaut
    except (OSError, subprocess.SubprocessError):
        return defaut


def court(texte, n=160):
    texte = re.sub(r"\s+", " ", str(texte)).strip()
    return texte if len(texte) <= n else texte[:n - 1] + "…"


def taches_ouvertes(max_lignes=40):
    """Lignes de a-faire-demain.md encore ouvertes (titres + puces non barrées / non « FAIT »)."""
    f = NOTES / "a-faire-demain.md"
    if not f.exists():
        return ["(pas de notes/a-faire-demain.md)"]
    sortie = []
    for l in f.read_text(encoding="utf-8").splitlines():
        s = l.strip()
        if not s or s.startswith("Lire au démarrage"):
            continue
        if s.startswith("#"):
            sortie.append(s)
        elif not re.search(r"~~|\bFAIT\b", s) and re.match(r"^([-*]|\d+\.)\s", s):
            sortie.append("  " + court(s, 230))
    # titres de section sans contenu ouvert : retirés
    propre = [l for i, l in enumerate(sortie) if not (l.startswith("##") and (i + 1 == len(sortie) or sortie[i + 1].startswith("#")))]
    return propre[:max_lignes] + ([f"  … (+{len(propre) - max_lignes} lignes)"] if len(propre) > max_lignes else [])


def etat_git():
    lignes = [f"Branche {sh('git', 'branch', '--show-current')} — dernier commit : {court(sh('git', 'log', '--oneline', '-1'), 120)}"]
    modifs = [l for l in sh("git", "status", "--short").splitlines() if l.strip()]
    lignes.append(f"Fichiers non commités : {len(modifs)}" + (" (" + ", ".join(m[3:] for m in modifs[:8]) + ")" if modifs else ""))
    ecart = sh("git", "rev-list", "--left-right", "--count", "origin/main...HEAD")
    if ecart:
        derriere, devant = ecart.split()
        if derriere != "0" or devant != "0":
            lignes.append(f"main : {devant} commit(s) à pousser, {derriere} à récupérer")
    return lignes


def travail(chemin):
    """Lit un fichier de la branche travail (sans la récupérer à nouveau)."""
    return sh("git", "show", f"origin/travail:{chemin}")


def brouillons():
    """[(chemin, brouillon)] ; brouillon["_date"] = date UTC (ISO) du dernier commit qui l'a écrit sur travail."""
    noms = [l for l in sh("git", "ls-tree", "--name-only", "origin/travail", "etat/brouillons/").splitlines() if l.endswith(".json")]
    sortie = []
    for n in noms:
        try:
            d = json.loads(travail(n))
        except ValueError:
            continue
        d["_date"] = sh("git", "log", "-1", "--format=%cI", "origin/travail", "--", n, defaut="")
        sortie.append((n, d))
    return sortie


def _utc(iso):
    """'2026-12-14T13:48:32+01:00' ou '…Z' → '2026-12-14 12:48' (UTC, comparable entre eux)."""
    from datetime import datetime, timezone
    try:
        return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M")
    except (ValueError, AttributeError):
        return ""


def trier_brouillons(b, run):
    """(brouillons écrits par ce run ou après, anciens) : un brouillon antérieur au run ne vient PAS de cet essai
    (2026-12-14 : des brouillons du 12 et du 13 étaient lus comme des résultats de l'essai n°10)."""
    debut = _utc((run or {}).get("createdAt", ""))
    if not debut:
        return b, []
    return ([x for x in b if _utc(x[1].get("_date", "")) >= debut],
            [x for x in b if _utc(x[1].get("_date", "")) < debut])


def lignes_anciens(anciens):
    if not anciens:
        return []
    return [f"Anciens brouillons (avant ce run, code d'alors : ne pas diagnostiquer dessus) : "
            + ", ".join(f"{d.get('espece', '?')} ({_utc(d.get('_date', ''))[:10]})" for _, d in anciens)]


def resume_brouillon(d, detail=False):
    tete = f"{d.get('espece', '?')} : {d.get('etat', '?')} à l'étape « {d.get('etape', '?')} »"
    raisons = d.get("raisons") or []
    n = 4 if detail else 1
    lignes = [tete] + [f"    raison : {court(r, 300 if detail else 150)}" for r in raisons[:n]]
    if len(raisons) > n:
        lignes.append(f"    (+{len(raisons) - n} autre(s) raison(s))")
    if detail:
        for nom, e in (d.get("etapes") or {}).items():
            if isinstance(e, dict):
                bits = [f"{k}={court(v, 40) if not isinstance(v, (list, dict)) else len(v)}" for k, v in e.items()][:6]
                lignes.append(f"    {nom} : " + ", ".join(bits))
                for rej in (e.get("rejetes") or [])[:3] if isinstance(e.get("rejetes"), list) else []:
                    if isinstance(rej, dict):
                        lignes.append(f"        rejet {rej.get('champ', '')} : {court(rej.get('motif', ''), 110)}")
            else:
                lignes.append(f"    {nom} : {court(e, 120)}")
    return lignes


def quotas():
    try:
        q = json.loads(travail("etat/quotas.json"))
        moteurs = {m.get("id"): m for m in json.loads((RACINE / "config" / "moteurs.json").read_text(encoding="utf-8"))["moteurs"]}
    except (ValueError, OSError, KeyError):
        return ["(quotas illisibles)"]
    lignes = [f"Quotas (journée du {q.get('jour')}) :"]
    for nom, s in (q.get("services") or {}).items():
        quota = (moteurs.get(nom) or {}).get("quota") or {}
        pj = quota.get("par_jour")
        part = f"{s.get('requetes', 0)}/{pj} req." if pj else f"{s.get('requetes', 0)} req."
        if pj and s.get("requetes", 0) >= 0.8 * pj:
            part += " ⚠ ≥ 80 %"
        pause = s.get("pause_jusqu_a") or 0
        if pause > time.time():
            part += f", en pause jusqu'à {time.strftime('%d/%m %H:%M', time.localtime(pause))}"
        lignes.append(f"  {nom} : {part}, {s.get('jetons', 0)} jetons")
    return lignes


def dernier_run(run=None):
    champs = "databaseId,status,conclusion,createdAt,displayTitle"
    if run:
        brut = sh("gh", "run", "view", str(run), "--json", champs)
        runs = [json.loads(brut)] if brut else []
    else:
        brut = sh("gh", "run", "list", "--workflow", WORKFLOW, "-L", "1", "--json", champs)
        runs = json.loads(brut) if brut else []
    if not runs:
        return ["Dernier essai : (gh indisponible)"], None
    r = runs[0]
    return [f"Dernier essai : run {r['databaseId']} du {r['createdAt'][:16].replace('T', ' ')} UTC — "
            f"{r['status']}{' / ' + r['conclusion'] if r.get('conclusion') else ''}"], r


def essai(run=None):
    sh("git", "fetch", "-q", "origin", "travail")
    lignes, r = dernier_run(run)
    if r and r.get("conclusion") == "failure":
        log = sh("gh", "run", "view", str(r["databaseId"]), "--log-failed")
        erreurs = [court(l.split("\t")[-1], 200) for l in log.splitlines() if re.search(r"Error|Erreur|Traceback|abandon", l)]
        lignes += ["  journal en échec :"] + [f"    {e}" for e in erreurs[-8:]]
    recents, anciens = trier_brouillons(brouillons(), r)
    lignes += [f"Brouillons de cet essai : {len(recents)}"]
    for _, d in recents:
        lignes += ["  " + l for l in resume_brouillon(d, detail=True)]
    lignes += lignes_anciens(anciens)
    erreurs = [l for l in travail("etat/erreurs-chaine.jsonl").splitlines() if l.strip()]
    if erreurs:
        lignes.append("Derniers abandons (etat/erreurs-chaine.jsonl) :")
        for l in erreurs[-3:]:
            try:
                e = json.loads(l)
                lignes.append(f"  {e.get('date', '')} {e.get('espece', '')} : {court(e.get('raison') or e.get('raisons') or e, 160)}")
            except ValueError:
                pass
    return lignes


def sauvegarde_disque():
    """Copie de secours sur E: (outils/sauvegarde_disque.ps1, faite par les hooks) : alerte si elle date de plus d'un jour."""
    m = Path("E:/Sauvegarde Nacpedia/derniere-sauvegarde.txt")
    if not m.exists():
        return ["⚠ Copie de secours sur E: introuvable (disque E absent ou jamais faite : powershell -File outils/sauvegarde_disque.ps1 -Force)"]
    texte = m.read_text(encoding="utf-8-sig").strip()
    age_h = (time.time() - m.stat().st_mtime) / 3600
    alerte = " ⚠ plus d'un jour : relancer powershell -File outils/sauvegarde_disque.ps1 -Force" if age_h > 24 or "ÉCHEC" in texte else ""
    return [f"Copie de secours (E:) : {texte}{alerte}"]


def reprise():
    sh("git", "fetch", "-q", "origin")
    lignes = ["== Tâches ouvertes (notes/a-faire-demain.md) =="] + taches_ouvertes()
    lignes += ["", "== Git =="] + etat_git()
    lignes += sauvegarde_disque()
    sauve = NOTES / "sauvegarde-auto.md"
    if sauve.exists() and "aucun fichier modifié" not in sauve.read_text(encoding="utf-8"):
        lignes.append("⚠ notes/sauvegarde-auto.md signale des fichiers non publiés")
    run_lignes, run = dernier_run()
    lignes += ["", "== Chaîne =="] + run_lignes
    recents, anciens = trier_brouillons(brouillons(), run)
    lignes += ["  " + l for _, d in recents for l in resume_brouillon(d)]
    lignes += ["  " + l for l in lignes_anciens(anciens)]
    lignes += quotas()
    lignes.append("\nDétail d'un essai : python outils/reprise.py essai [run]")
    return lignes


def archiver(jours=7):
    """Garde dans notes/historique.md les lignes datées des `jours` derniers jours ; le reste va à la fin de l'archive."""
    f, arch = NOTES / "historique.md", NOTES / "archive" / "historique-complet.md"
    limite = (date.today() - timedelta(days=jours)).isoformat()
    garde, part, dest = [], [], None
    for l in f.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\s*[-*]\s*\**(\d{4}-\d{2}-\d{2})", l)
        if m:
            dest = part if m.group(1) < limite else garde
        (dest if dest is not None and l.strip() else garde).append(l)  # en-tête et lignes vides : gardés
    if not part:
        return ["Rien à archiver."]
    arch.parent.mkdir(parents=True, exist_ok=True)
    with arch.open("a", encoding="utf-8") as a:
        a.write(f"\n## Archivé le {date.today().isoformat()} depuis notes/historique.md\n" + "\n".join(part) + "\n")
    f.write_text(re.sub(r"\n{3,}", "\n\n", "\n".join(garde)) + "\n", encoding="utf-8")
    return [f"{len(part)} ligne(s) archivée(s) dans notes/archive/{arch.name} ; {len(garde)} gardée(s)."]


if __name__ == "__main__":
    for flux in (sys.stdout, sys.stderr):
        try:
            flux.reconfigure(encoding="utf-8")
        except AttributeError:
            pass
    a = sys.argv[1:]
    if a[:1] == ["essai"]:
        sortie = essai(a[1] if len(a) > 1 else None)
    elif a[:1] == ["archiver"]:
        sortie = archiver()
    else:
        sortie = reprise()
    print("\n".join(sortie))
