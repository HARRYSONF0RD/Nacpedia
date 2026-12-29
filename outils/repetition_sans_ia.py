import sys, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import repetition, essai_sans_ia, chaine_fiche as cf
sys.stdout.reconfigure(encoding="utf-8")
essai_sans_ia.brancher()
import agents, subprocess
from unittest import mock
old = json.loads(subprocess.run(["git","show","origin/travail:etat/brouillons/pseudomugil-gertrudae.json"],capture_output=True).stdout.decode("utf-8"))["fiche"]
def faux(espece, faits, modele, **k):
    """Rédactrice simulée : l'ancienne rédaction, rattachée aux faits d'aujourd'hui (même site, même sujet)."""
    url = {x["id"]: x["lien"] for x in old["sources"]["informations"]}
    f = json.loads(json.dumps({c: v for c, v in old.items() if c not in agents.INTERDITS_AU_REDACTEUR})); f["alimentation"] = "Omnivore : petits invertébrés et un peu de végétaux."
    ap = []
    for c in list(old["preuves"]) + ["alimentation"]:
        if c in ("legalite", "nomScientifique"): continue
        ids = [x["id"] for x in faits if x["champ"] == c.split(".")[0] and (c == "alimentation" or x["url"] in {url.get(i) for i in old["preuves"][c]})]
        if ids: ap.append({"champ": c, "faits": ids})
    f["preuves"], f["redigePar"], f["miseAJour"], f["sources"] = {}, "conseil-ia", "2026-12-29", {"informations": []}
    print("faits envoyés à la rédactrice :", len(faits))
    return {"sortie": {"fiche": f, "appuis": ap, "manques": [], "tri": []}, "moteur": "simulé", "famille": "google", "contraires": {}, "completes": [], "essais": 1}
essai_sans_ia._rediger = faux
r = repetition.repeter(sys.argv[1], anciennes_regles="-a" in sys.argv)
print(r["etat"], r["etape"], r["raisons"][:6]); print("programme :", essai_sans_ia.ETAT.get("notes"))
for n in (r["etapes"].get("CADMOS") or {}).get("ecrits_par_script") or []: print("  écrit", n)
print("nombres", (r["etapes"].get("CADMOS") or {}).get("nombres")); print("manques", r["etapes"].get("manques"))
f = r.get("fiche") or {}; print(json.dumps({c: f.get(c) for c in ("niveauDifficulte", "caracteristiques", "parametresEau", "comportement", "alimentation", "preuves")}, ensure_ascii=False, indent=0))
