"""Tri sans IA : toute la chaîne est jouée avec des votes simulés « oui ». Une espèce qui échoue ici échouerait à un contrôle par
script : elle n'est pas envoyée aux IA. Un « prête » ne dit PAS que les vraies IA l'accepteront.
  python outils/tri_sans_ia.py "Espèce une" "Espèce deux" """
import collections, json, sys
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).parent))
import chaine_fiche as cf, essai_sans_ia, repetition
sys.stdout.reconfigure(encoding="utf-8")
essai_sans_ia.brancher()
import subprocess
# Légalité SIMULÉE (forme d'une vraie réponse gardée) : la vraie vient de Species+ pendant l'essai, avec sa clé.
VIEILLE = json.loads(subprocess.run(["git", "show", "origin/travail:etat/brouillons/pseudomugil-gertrudae.json"], capture_output=True).stdout.decode("utf-8"))["fiche"]
bilan, sorties = collections.Counter(), {}
for nom in sys.argv[1:]:
    votes = []
    ancienne = VIEILLE
    try:
        r = repetition.repeter(nom, etat=({"reponses": {"x": [{"texte": ""}]}}, {"fichier": "poisson", "fiche": ancienne}), dire=votes.append)
    except Exception as e:
        r = {"etat": "erreur", "etape": type(e).__name__, "raisons": [str(e)[:200]], "etapes": {}}
    f = r.get("fiche") or {}
    vides = [c for c, v in __import__("controleurs")._feuilles(f) if isinstance(v, str) and v.startswith("Non précisé")]
    ok = bool(r.get("franchie")); bilan["prête" if ok else "bloquée"] += 1
    nv = sum("Sénat" in v for v in votes)
    print(("PRÊTE   " if ok else "BLOQUÉE ") + nom, "| votes", nv, "| vides", [v.split(".")[-1] for v in vides], "" if ok else "| " + " ; ".join(str(x)[:130] for x in r["raisons"][:3]), flush=True)
    sorties[nom] = {"prete": ok, "votes": nv, "fiche": f, "raisons": r["raisons"], "pas_compris": essai_sans_ia.ETAT.get("pas_compris")}
print(dict(bilan)); Path("tri.json").write_text(json.dumps(sorties, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
