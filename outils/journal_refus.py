"""Journal complet des refus (2026-12-29, discussion des trois Claude) : il OBSERVE la chaîne et ne change aucun résultat.

Une ligne par passage devant les contrôleurs, dans etat/journal-refus.jsonl : version du code, champs refusés avec leur valeur,
la raison, les extraits joints, tous les extraits qui étaient disponibles, et ce que la réécriture a donné. On peut donc savoir
si la faute vient de la rédaction, du choix des extraits ou de la vérificatrice. Une panne du journal n'arrête jamais la chaîne.

  python outils/journal_refus.py [--depuis AAAA-MM-JJ]     bilan (lit la branche travail)
"""
import argparse
import hashlib
import json
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
FICHIER = "etat/journal-refus.jsonl"
# Ce qui peut changer un verdict : le compte d'une série de mesure repart de zéro si cette empreinte bouge.
_DECIDENT = ("outils/chaine_fiche.py", "outils/controleurs.py", "outils/validateur.py", "outils/senat.py", "outils/agents.py",
             "outils/agent.py", "outils/moteur.py", "outils/briques.py", "outils/langue.py", "outils/web.py",
             "reference/schema-fiches.json", "config/moteurs.json")


def version_code(racine=RACINE):
    h = hashlib.sha256()
    for p in [Path(racine) / c for c in _DECIDENT] + sorted((Path(racine) / "prompts").glob("*.md")):
        if p.exists():
            h.update(p.name.encode() + p.read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()[:12]


def _valeur(fiche, champ):
    for c in champ.split("."):
        fiche = fiche.get(c) if isinstance(fiche, dict) else None
    return fiche


def debut(rapport, fiche, faits, appuis, ctl):
    """Photographie prise juste après les contrôleurs, avant toute réparation (copies : la chaîne modifie ensuite ses listes)."""
    try:
        joints = {a["champ"]: list(a["faits"]) for a in appuis}
        verdicts = {v["champ"]: v for v in ctl.get("verdicts") or []}
        refus = {}
        # « refus » et « raisons » ne se suivent que si chaque raison a son champ ; sinon la raison est cherchée par le nom
        alignes = len(ctl.get("refus") or []) == len(ctl.get("raisons") or [])
        for i, c in enumerate(ctl.get("refus") or []):
            r = refus.setdefault(c, {"champ": c, "valeur": _valeur(fiche, c.split(":")[0]), "joints": joints.get(c, []), "raisons": [],
                                     "verdict": (verdicts.get(c) or {}).get("verdict")})
            r["raisons"] += [ctl["raisons"][i]] if alignes else [x for x in ctl["raisons"] if c in x and x not in r["raisons"]]
        rapport["suivi"] = json.loads(json.dumps({
            "verifies": len(ctl.get("verdicts") or []), "refus": list(refus.values()), "raisons": ctl.get("raisons") or [],
            "disponibles": [{x: f.get(x) for x in ("id", "champ", "extrait", "rang")} for f in faits] if refus else [],
            "reecrits": [], "notes": []}, ensure_ascii=False, default=str))
    except Exception as e:  # noqa: BLE001 — le journal ne doit jamais changer le sort d'une fiche
        rapport["suivi"] = {"erreur": str(e)[:200]}


def suite(rapport, reecrits=(), notes=()):
    """Champs réécrits et confirmés, et le détail de chaque réparation."""
    s = rapport.get("suivi") or {}
    if "reecrits" in s:
        s["reecrits"] = list(dict.fromkeys(s["reecrits"] + list(reecrits)))
        s["notes"] = list(dict.fromkeys(s["notes"] + [str(n) for n in notes]))


def fermer(rapport, racine=RACINE):
    """Écrit la ligne et retire le suivi du brouillon (les extraits y sont déjà)."""
    s = rapport.pop("suivi", None)
    if s is None:
        return
    try:
        ligne = {"date": datetime.now(timezone.utc).isoformat(timespec="seconds"), "code": version_code(), "espece": rapport.get("espece"),
                 "essai": rapport.get("essais"), "etat": rapport.get("etat"), "etape": rapport.get("etape"),
                 "raisons_finales": rapport.get("raisons"), **s}
        p = Path(racine) / FICHIER
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8", newline="\n") as j:
            j.write(json.dumps(ligne, ensure_ascii=False) + "\n")
    except Exception as e:  # noqa: BLE001
        print(f"journal des refus non écrit : {e}", file=sys.stderr)


def bilan(lignes):
    if not lignes:
        return "Aucun passage noté pour l'instant."
    refus = [(l, r) for l in lignes for r in l.get("refus") or []]
    # Réécriture tentée = une note « réécriture/réécrit(e) » porte le nom du champ.
    tentes = [(l, r) for l, r in refus if any(n.startswith(r["champ"]) and "réécri" in n for n in l.get("notes") or [])
              or r["champ"] in (l.get("reecrits") or [])]
    ok = [1 for l, r in tentes if r["champ"] in (l.get("reecrits") or [])]
    s = [f"{len(lignes)} passage(s), {len({l['espece'] for l in lignes})} espèce(s), versions du code : "
         + ", ".join(f"{c} ({n})" for c, n in Counter(l["code"] for l in lignes).items()),
         f"{len(refus)} champ(s) refusé(s). Réécritures réussies : {len(ok)} sur {len(tentes)} tentée(s)."]
    s += [f"  {n} × {c}" for c, n in Counter(r["champ"] for _, r in refus).most_common(10)]
    for l, r in refus[-15:]:
        s.append(f"- {l['espece']} | {r['champ']} | {str(r['valeur'])[:90]} | joints {', '.join(r['joints']) or 'aucun'} sur "
                 f"{len(l.get('disponibles') or [])}\n    {'; '.join(r['raisons'])[:220]}")
    return "\n".join(s)


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--depuis", default="")
    o = a.parse_args(argv)
    r = subprocess.run(["git", "show", f"origin/travail:{FICHIER}"], cwd=RACINE, capture_output=True)
    texte = r.stdout.decode("utf-8") if r.returncode == 0 else ""
    print(f"Version du code ici : {version_code()}")
    print(bilan([x for x in map(json.loads, texte.splitlines()) if x["date"] >= o.depuis]))


if __name__ == "__main__":
    main()
