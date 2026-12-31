"""Banc du Sénat : 12 phrases vraies et 12 fausses, votées avec l'ancienne consigne puis la nouvelle. Même code de vote, rien de publié."""
import json
from pathlib import Path

import senat
import web


def main(sortie, demander, precision):
    lots = json.loads((Path(__file__).parent / "banc_senat.json").read_text(encoding="utf-8"))
    base, tout, pages = senat.CONSIGNE_SENATEUR, [], {}
    for lot in lots:
        for it in lot["items"]:
            for f in it["faits"]:
                if f["url"] not in pages:
                    t = web.lire_page(f["url"])
                    pages[f["url"]] = t if isinstance(t, str) else (t or {}).get("texte") or ""
    P = [{"url": u, "texte": t} for u, t in pages.items()]
    for lot in lots:  # les deux consignes l'une après l'autre sur chaque lot : si le quota manque, la comparaison reste équilibrée
        for nom, consigne in (("ancienne", base), ("nouvelle", base + precision)):
            senat.CONSIGNE_SENATEUR = consigne
            items = [{c: it[c] for c in ("champ", "valeur", "faits")} for it in lot["items"]]
            r = senat.voter_lot(items, P, "script", racine=sortie, demander=demander)
            for it in lot["items"]:
                v = r.get(it["champ"]) or {}
                tout.append({"consigne": nom, "espece": lot["espece"], "champ": it["champ"], "valeur": it["valeur"], "vrai": it["vrai"],
                             "issue": v.get("issue"), "raison": v.get("raison"),
                             "votes": [{c: x.get(c) for c in ("famille", "vote", "valide", "raison")} for x in v.get("votes") or []]})
                print(nom, "VRAI " if it["vrai"] else "FAUX ", v.get("issue"), it["champ"], "=", it["valeur"][:70], flush=True)
            (sortie / "rapport.json").write_text(json.dumps(tout, ensure_ascii=False, indent=1), encoding="utf-8")
    for nom in ("ancienne", "nouvelle"):
        for vrai in (True, False):
            l = [x for x in tout if x["consigne"] == nom and x["vrai"] == vrai]
            print(nom, "phrases", "vraies" if vrai else "fausses", ":", sum(x["issue"] == "oui" for x in l), "acceptées,", sum(x["issue"] == "non" for x in l), "refusées,", sum(x["issue"] == "attente" for x in l), "sans vote")
    return 0
