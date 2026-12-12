"""Publieur (script sans IA, PLAN.md section 5) : le SEUL à publier, et seulement si tous les contrôles sont verts.

  python outils/publieur.py version <majeur|mineur|correctif> "texte public" ["texte public" …]   ajoute l'entrée en tête de versions.json
  python outils/publieur.py controles                        Validateur + tests + construction + Testeur (code 1 si un échec)
  python outils/publieur.py publier <majeur|mineur|correctif> "message" "texte public"… [--pr]
        contrôles -> entrée de version -> commit (identité du robot) -> envoi sur main (ou pull request avec --pr,
        fusionnée automatiquement après 48 h le premier mois : python outils/publieur.py fusionner)
  python outils/publieur.py fusionner                        fusionne les pull requests « fusion-auto » de plus de 48 h, contrôles verts

Règle des numéros (notes/regle-versions.md) : lot de fiches = MINEUR, correction = CORRECTIF, refonte = MAJEUR.
Refus si le fichier STOP existe, si un contrôle échoue, ou si le Coffre-fort est touché par un agent (vérifié par l'IGPH).
"""
import json
import re
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "outils"))
import igph  # noqa: E402

VERSIONS = "versions.json"
ROBOT = ("github-actions[bot]", "41898282+github-actions[bot]@users.noreply.github.com")
ETIQUETTE_PR = "fusion-auto"
DELAI_PR = timedelta(hours=48)
NATURES = ("majeur", "mineur", "correctif")


def prochaine_version(actuelle, nature):
    ma, mi, co = (int(x) for x in re.match(r"^(\d+)\.(\d+)\.(\d+)$", actuelle).groups())
    if nature == "majeur":
        return f"{ma + 1}.0.0"
    if nature == "mineur":
        return f"{ma}.{mi + 1}.0"
    if nature == "correctif":
        return f"{ma}.{mi}.{co + 1}"
    raise ValueError(f"nature inconnue : {nature} (majeur, mineur ou correctif)")


def ajouter_version(nature, textes, racine=RACINE, jour=None):
    """Ajoute l'entrée en tête de versions.json (en gardant le format du fichier). Renvoie le numéro."""
    if not textes or not all(t.strip() for t in textes):
        raise ValueError("au moins une phrase publique, claire, par changement")
    chemin = Path(racine) / VERSIONS
    texte = chemin.read_text(encoding="utf-8-sig")
    actuelle = json.loads(texte)[0]["version"]
    numero = prochaine_version(actuelle, nature)
    items = ",\n".join(f'      {{ "pour": "public", "texte": {json.dumps(t.strip(), ensure_ascii=False)} }}' for t in textes)
    entree = (f'  {{\n    "version": "{numero}",\n    "date": "{(jour or date.today()).isoformat()}",\n'
              f'    "items": [\n{items}\n    ]\n  }},\n')
    debut = texte.index("[") + 1
    nouveau = texte[:debut] + "\n" + entree + texte[debut:].lstrip("\r\n")
    json.loads(nouveau)  # le fichier doit rester valide
    chemin.write_text(nouveau, encoding="utf-8", newline="")
    return numero


def _lancer(cmd, racine=RACINE):
    r = subprocess.run(cmd, cwd=racine, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.returncode, (r.stdout + r.stderr)[-3000:]


CONTROLES = [
    ("Validateur", [sys.executable, "outils/validateur.py", "tout", "--rapport", "rapports/audit-validateur.md"]),
    ("Tests", [sys.executable, "-m", "unittest", "discover", "-s", "tests"]),
    ("Construction", [sys.executable, "scripts/construire.py"]),
    ("Testeur", ["node", "outils/testeur.mjs", "public", "--rapport", "rapports/testeur.json"]),
]


def controles(racine=RACINE, liste=CONTROLES):
    """Renvoie [(nom, réussi, fin de sortie)] ; s'arrête au premier échec."""
    res = []
    for nom, cmd in liste:
        code, sortie = _lancer(cmd, racine)
        res.append((nom, code == 0, sortie))
        if code:
            break
    return res


def _git(args, racine=RACINE, robot=True):
    pre = ["-c", f"user.name={ROBOT[0]}", "-c", f"user.email={ROBOT[1]}"] if robot else []
    code, sortie = _lancer(["git", *pre, *args], racine)
    if code:
        raise RuntimeError(f"git {' '.join(args)} : {sortie}")
    return sortie


def publier(nature, message, textes, pr=False, racine=RACINE, liste_controles=CONTROLES, envoyer=True):
    """Publie si tout est vert. Renvoie (publié, détail)."""
    if igph.stop_actif(racine):
        return False, "STOP actif : aucune publication"
    if "retour-arriere:" in message.lower() or any("retour-arriere:" in t.lower() for t in textes):
        return False, "message refusé : « Retour-arriere: » est réservé à MNÉMOSYNE"
    base = _git(["rev-parse", "HEAD"], racine).strip()
    igph.greffer("Publieur", "contrôles avant publication", {"nature": nature, "message": message}, racine=racine)
    for nom, ok, sortie in controles(racine, liste_controles):
        if not ok:
            igph.greffer("Publieur", "publication refusée", {"controle": nom}, racine=racine)
            return False, f"{nom} en échec :\n{sortie}"
    numero = ajouter_version(nature, textes, racine)
    _git(["add", "-A"], racine)
    _git(["commit", "-q", "-m", f"{message} (v{numero})"], racine)
    violations = igph.verifier_commits(base, "HEAD", racine)
    if violations:
        _git(["reset", "-q", "--hard", base], racine, robot=False)
        igph.greffer("Publieur", "publication refusée", {"coffre_fort": [f for _, f in violations]}, racine=racine)
        return False, "Coffre-fort : " + ", ".join(f for _, f in violations)
    igph.greffer("Publieur", "publication", {"version": numero, "pr": pr}, racine=racine)
    if envoyer:
        if pr:
            branche = f"publication/v{numero}"
            _git(["push", "-q", "origin", f"HEAD:refs/heads/{branche}"], racine)
            code, sortie = _lancer(["gh", "pr", "create", "--head", branche, "--base", "main", "--title", f"{message} (v{numero})",
                                    "--body", "Publication automatique : fusion après 48 h de surveillance si les contrôles restent verts.",
                                    "--label", ETIQUETTE_PR], racine)
            if code:
                return False, "pull request impossible : " + sortie
        else:
            _git(["push", "-q", "origin", "HEAD:main"], racine)
    return True, numero


def fusionner(racine=RACINE, maintenant=None):
    """Fusionne les pull requests fusion-auto ouvertes depuis plus de 48 h, contrôles verts, sans étiquette « bloqué »."""
    if igph.stop_actif(racine):
        return []
    code, sortie = _lancer(["gh", "pr", "list", "--label", ETIQUETTE_PR, "--state", "open",
                            "--json", "number,createdAt,labels,statusCheckRollup"], racine)
    if code:
        raise RuntimeError(sortie)
    fusionnees = []
    now = maintenant or datetime.now(timezone.utc)
    for pr in json.loads(sortie or "[]"):
        if any(l["name"] == "bloqué" for l in pr.get("labels", [])):
            continue
        if now - datetime.fromisoformat(pr["createdAt"].replace("Z", "+00:00")) < DELAI_PR:
            continue
        verts = all(c.get("conclusion") in ("SUCCESS", "NEUTRAL", "SKIPPED") for c in pr.get("statusCheckRollup") or [])
        if not verts:
            continue
        igph.greffer("Publieur", "fusion automatique", {"pr": pr["number"]}, racine=racine)
        code, sortie = _lancer(["gh", "pr", "merge", str(pr["number"]), "--squash", "--delete-branch"], racine)
        if not code:
            fusionnees.append(pr["number"])
    return fusionnees


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    cmd = argv[0]
    if cmd == "version" and len(argv) >= 3:
        print(ajouter_version(argv[1], argv[2:]))
        return 0
    if cmd == "controles":
        res = controles()
        for nom, ok, sortie in res:
            print(f"{'✓' if ok else '✗'} {nom}" + ("" if ok else f"\n{sortie}"))
        return 0 if all(ok for _, ok, _ in res) and len(res) == len(CONTROLES) else 1
    if cmd == "publier" and len(argv) >= 4:
        pr = "--pr" in argv
        reste = [a for a in argv[1:] if a != "--pr"]
        ok, detail = publier(reste[0], reste[1], reste[2:], pr=pr)
        print(("PUBLIÉ : v" if ok else "REFUSÉ : ") + str(detail))
        return 0 if ok else 1
    if cmd == "fusionner":
        print(f"Fusionnées : {fusionner()}")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
