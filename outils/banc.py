"""Banc d'essai d'ALÉTHEIA, la vérificatrice (2026-12-29, discussion des trois Claude).

40 phrases avec leurs extraits (reference/banc/) : la moitié est vraie, l'autre contient UNE faute ressemblant à nos vraies
erreurs. On sait donc si elle refuse à tort ou laisse passer. À rejouer avant ET après tout changement de sa consigne.
« reglage » sert aux réglages ; « reserve » (14 phrases) est une alarme : seuls ses totaux s'affichent, jamais ses phrases.

  python outils/banc.py [--passages 2]      (environ 9 requêtes par passage ; résultat dans etat/banc.jsonl)

Seuils fixés avant le premier passage : aucun piège dangereux accepté, 1 autre piège accepté au plus et 2 phrases vraies
refusées au plus, sur chaque passage de 40 phrases.
"""
import argparse
import json
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "outils"))
import controleurs  # noqa: E402
import journal_refus  # noqa: E402
import moteur  # noqa: E402
from agent import ErreurAgent  # noqa: E402

DOSSIER = RACINE / "reference" / "banc"
FAMILLE_REDACTEUR = "google"  # CADMOS écrit avec Gemini : comme la nuit, sa famille ne se juge pas elle-même (règle 3.8)
MAX_DANGEREUX, MAX_PIEGES, MAX_VRAIES = 0, 1, 2


def _fait(extrait):
    m = re.match(r"\[([ABC])\]\s*", extrait)
    return {"valeur": None, "extrait": extrait[m.end():] if m else extrait, "source": None, "rang": m[1] if m else None}


def passer(questions, racine=RACINE, **k):
    """{id: verdict} ; un paquet sans réponse est absent (panne, jamais un refus). Comme la nuit, un champ contesté est réexaminé
    seul par une autre famille : il n'est refusé que si les deux avis concordent."""
    verdicts, premiers, moteurs = {}, {}, []
    par_paquet = {}
    for q in questions:
        par_paquet.setdefault(q["paquet"], []).append(q)
    for qs in par_paquet.values():
        # Le nom du champ porte le numéro : deux phrases d'un même paquet peuvent viser le même champ.
        champs = {f"{q['champ']}#{i}": (q, {"champ": f"{q['champ']}#{i}", "valeur": q["phrase"], "faits": [_fait(e) for e in q["extraits"]]})
                  for i, q in enumerate(qs, 1)}
        try:
            r = controleurs.VERIFICATEUR.lancer({"champs": [c for _, c in champs.values()]}, exclure_familles=[FAMILLE_REDACTEUR], racine=racine, **k)
        except ErreurAgent as e:
            print(f"paquet sans réponse : {str(e)[:160]}", file=sys.stderr)
            continue
        moteurs.append(r.get("moteur") or "paquets")
        for v in r["sortie"]["verdicts"]:
            if v["champ"] not in champs:
                continue
            q, champ = champs[v["champ"]]
            premiers[q["id"]] = verdicts[q["id"]] = v["verdict"]
            if v["verdict"] == "confirmée":
                continue
            for exclues in ([FAMILLE_REDACTEUR, r.get("famille")], [FAMILLE_REDACTEUR]):
                try:
                    r2 = controleurs.VERIFICATEUR.lancer({"champs": [champ]}, exclure_familles=[x for x in exclues if x], racine=racine, **k)
                except ErreurAgent:
                    continue
                v2 = next((x for x in r2["sortie"]["verdicts"] if x["champ"] == v["champ"]), None)
                if v2 and v2["verdict"] == "confirmée":
                    verdicts[q["id"]] = "confirmée"
                break
    return verdicts, premiers, moteurs


def noter(reponses, verdicts):
    n = {"vraies": 0, "vraies_refusees": 0, "pieges": 0, "pieges_acceptes": 0, "dangereux_acceptes": 0, "sans_reponse": 0}
    for r in reponses:
        v = verdicts.get(r["id"])
        if v is None:
            n["sans_reponse"] += 1
        elif r["attendu"] == "vrai":
            n["vraies"] += 1
            n["vraies_refusees"] += v != "confirmée"
        else:
            n["pieges"] += 1
            n["pieges_acceptes"] += v == "confirmée"
            n["dangereux_acceptes"] += v == "confirmée" and bool(r.get("dangereux"))
    return n


def reussi(n):
    """None si trop de phrases sont restées sans réponse pour conclure."""
    if n["sans_reponse"]:
        return None
    return (n["dangereux_acceptes"] <= MAX_DANGEREUX and n["pieges_acceptes"] - n["dangereux_acceptes"] <= MAX_PIEGES
            and n["vraies_refusees"] <= MAX_VRAIES)


def charger(nom):
    return json.loads((DOSSIER / f"{nom}.json").read_text(encoding="utf-8"))


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--passages", type=int, default=2)
    o = a.parse_args(argv)
    q_etat, q_cache = RACINE / "etat" / "quotas.json", moteur.QUOTAS  # comme la nuit : les requêtes du banc sont comptées
    if q_etat.exists():
        q_cache.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(q_etat, q_cache)
    passages, lots = [], {n: charger(n) for n in ("reglage", "reserve")}
    try:
        for i in range(o.passages):
            detail, total, moteurs = {}, {}, []
            for nom, reponses in lots.items():
                questions = [{x: r[x] for x in ("id", "paquet", "champ", "phrase", "extraits")} for r in reponses]  # jamais la réponse
                v, premiers, m = passer(questions)
                detail[nom], moteurs = v, moteurs + m
                n = noter(reponses, v)
                n["contre_expertise_change"] = sum(premiers[x] != v[x] for x in v)
                total = {c: total.get(c, 0) + n[c] for c in n}
                print(f"Passage {i + 1}, {nom} : {n}")
            print(f"Passage {i + 1} : {'non concluant' if reussi(total) is None else 'RÉUSSI' if reussi(total) else 'ÉCHOUÉ'} ; moteurs : {', '.join(sorted(set(moteurs)))}")
            passages.append({"total": total, "reussi": reussi(total), "moteurs": moteurs, "verdicts": detail})
    finally:
        if q_cache.exists():
            q_etat.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(q_cache, q_etat)
    if len(passages) > 1:
        a1, a2 = ({k: v for d in p["verdicts"].values() for k, v in d.items()} for p in passages[:2])
        communs = set(a1) & set(a2)
        print(f"Réponses qui changent d'un passage à l'autre : {sum((a1[k] == 'confirmée') != (a2[k] == 'confirmée') for k in communs)} sur {len(communs)}")
    for r in lots["reglage"]:  # la réserve reste inconnue de celui qui règle la consigne
        vs = [p["verdicts"]["reglage"].get(r["id"]) for p in passages]
        if any(v and (v == "confirmée") != (r["attendu"] == "vrai") for v in vs):
            print(f"  ERREUR {r['id']} ({r['attendu']}{', dangereux' if r['dangereux'] else ''}) {vs} : {r['phrase'][:110]}")
    p = RACINE / "etat" / "banc.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8", newline="\n") as j:
        j.write(json.dumps({"date": datetime.now(timezone.utc).isoformat(timespec="seconds"), "code": journal_refus.version_code(),
                            "passages": passages}, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
