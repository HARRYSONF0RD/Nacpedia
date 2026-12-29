import sys, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import repetition, essai_sans_ia, chaine_fiche as cf
sys.stdout.reconfigure(encoding="utf-8")
essai_sans_ia.brancher()
r = repetition.repeter(sys.argv[1], anciennes_regles="-a" in sys.argv)
print(r["etat"], r["etape"], r["raisons"][:6]); print("programme :", essai_sans_ia.ETAT.get("notes"))
for n in (r["etapes"].get("CADMOS") or {}).get("ecrits_par_script") or []: print("  écrit", n)
print("nombres", (r["etapes"].get("CADMOS") or {}).get("nombres")); print("manques", r["etapes"].get("manques"))
f = r.get("fiche") or {}; print(json.dumps({c: f.get(c) for c in ("niveauDifficulte", "caracteristiques", "parametresEau", "comportement", "alimentation", "amenagement", "reproduction", "origine", "filtres", "nom", "accroche")}, ensure_ascii=False, indent=0))
