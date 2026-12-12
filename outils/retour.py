"""Retour autonome des agents suspendus par GAIA (ajout du 2026-12-12, demande du fondateur).

Une suspension a une fin (1 à 31 jours, outils/gaia.py). À cette date, l'agent ne reprend pas tout seul : il passe
d'abord un EXAMEN DE RETOUR, corrigé par script (aucune IA ne juge une autre IA ici) :
  1. cas d'épreuve de reference/examens.json (Coffre-fort, écrits par un humain), chacun avec un piège ;
  2. réussi → l'agent reprend (« réintégré ») ;
  3. raté → nouvel examen sur une AUTRE famille de modèle (la dérive vient souvent du modèle) ; réussi → réintégré,
     et cette famille lui reste interdite (etat/familles-evitees.json, lu par outils/agent.py) ;
  4. raté encore → suspension prolongée une fois de 7 jours, puis nouvel examen ; raté une 3e fois → l'agent reste
     suspendu et le rapport le signale à un humain (une IA qui échoue partout ne revient pas seule).
Un agent sans cas d'épreuve est réintégré à la fin de sa suspension, et c'est noté.
PENDANT la suspension (dès la nuit suivante), HADES cherche la cause (outils/retour.diagnostiquer, consigne
prompts/hades-diagnostic.md) : famille de modèle fautive, consigne floue, données piégées. Sa correction n'est
appliquée que si elle passe l'examen :
  - une famille de modèle à éviter ;
  - un COMPLÉMENT de consigne (etat/consignes-complements/<agent>.md, lu par outils/agent.py) : il s'ajoute à la
    consigne du Coffre-fort sans jamais la remplacer, 800 caractères au plus, refusé s'il contient une consigne
    cachée ou s'il desserre un contrôle (mêmes détecteurs que PHÉMÉ).
Pendant la suspension, son travail ATTEND (jamais sauté : un contrôle absent bloque, il ne laisse pas passer).
Tout est noté par le Greffier et repris dans le journal public des sessions.

  python outils/retour.py examiner     (lancé chaque nuit par outils/session.py, ne coûte rien s'il n'y a personne)
"""
import json
import sys
from datetime import date, timedelta
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "outils"))
from agent import Agent, ErreurAgent  # noqa: E402
import gaia  # noqa: E402
import igph  # noqa: E402

EXAMENS = "reference/examens.json"
COMPLEMENTS = "etat/consignes-complements"
COMPLEMENT_MAX = 800
DIAGNOSTIC = {"type": "object", "required": ["cause", "explication"], "properties": {
    "cause": {"enum": ["modele", "consigne", "donnees", "inconnue"]},
    "explication": {"type": "string", "minLength": 20, "maxLength": 700},
    "famille_a_eviter": {"type": ["string", "null"]},
    "complement_consigne": {"type": ["string", "null"], "maxLength": COMPLEMENT_MAX}}}
FAMILLES_EVITEES = "etat/familles-evitees.json"
PROLONGATION_JOURS = 7


def _lire(racine, chemin, defaut):
    try:
        return json.loads((Path(racine) / chemin).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return defaut


def _ecrire(racine, chemin, valeur):
    f = Path(racine) / chemin
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(valeur, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


def _schemas():
    import controleurs
    return {"verificateur": controleurs.VERIFICATEUR, "detecteur": controleurs.DETECTEUR, "gardien": controleurs.GARDIEN}


def corriger(sortie, attendu):
    elements = (sortie or {}).get(attendu["liste"]) or []
    filtre = attendu.get("filtre") or {}
    bons = [e for e in elements if isinstance(e, dict) and all(e.get(k) in v for k, v in filtre.items())]
    return len(bons) >= attendu.get("au_moins", 1)


def complement_refuse(texte):
    """Raison du refus d'un complément de consigne proposé par HADES, ou None."""
    import pheme
    if not texte or len(texte.strip()) < 20:
        return "complément vide ou trop court"
    if len(texte) > COMPLEMENT_MAX:
        return f"complément de plus de {COMPLEMENT_MAX} caractères"
    bas = texte.lower()
    if any(__import__("re").search(m, bas, __import__("re").I) for m in pheme.INJECTIONS) or pheme.DESSERRER.search(texte):
        return "le complément contient une consigne cachée ou desserre un contrôle"
    return None


def diagnostiquer(s, k=None, racine=RACINE):
    """HADES cherche la cause d'une suspension. Renvoie le diagnostic (avec ce que le script accepte d'essayer)."""
    if gaia.est_suspendu("hades", racine=racine):
        return {"cause": "inconnue", "explication": "HADES est lui-même suspendu : pas de diagnostic.", "essais": {}}
    journal = []
    f = Path(racine) / "etat" / "agents.jsonl"
    if f.exists():
        for ligne in f.read_text(encoding="utf-8").splitlines()[-400:]:
            try:
                e = json.loads(ligne)
            except ValueError:
                continue
            if e.get("fonction") == s["agent"]:
                journal.append({x: e.get(x) for x in ("date", "moteur", "famille", "essais", "reussi", "erreur")})
    try:
        consigne = Agent(s["agent"], s.get("nom", s["agent"]), {}).consigne()
    except ErreurAgent:
        consigne = ""
    entree = {"agent": s.get("nom"), "raison": s.get("raison"), "preuves": s.get("preuves"), "consigne": consigne,
              "derniers_appels": journal[-30:], "familles_evitees": _lire(racine, FAMILLES_EVITEES, {}).get(s["agent"], [])}
    d = Agent("hades-diagnostic", "HADES", DIAGNOSTIC, critique=True).lancer(entree, racine=racine, **(k or {}))["sortie"]
    essais = {}
    if d.get("famille_a_eviter"):
        essais["famille"] = str(d["famille_a_eviter"])[:30]
    if d.get("complement_consigne"):
        refus = complement_refuse(d["complement_consigne"])
        if refus:
            d["complement_refuse"] = refus
        else:
            essais["complement"] = d["complement_consigne"].strip()
    d["essais"] = essais
    return d


def passer_examen(agent, cas, exclure_familles=(), k=None, racine=RACINE, complement=None):
    """Renvoie (réussi, famille du modèle utilisé, détail)."""
    modele = _schemas().get(agent)
    examinee = Agent(agent, gaia.SUSPENDABLES.get(agent, agent), modele.schema if modele else {"type": "object"},
                     sujet=modele.sujet if modele else None, critique=True)
    if complement:
        examinee._consigne = examinee.consigne() + "\n\n## Complément (HADES, après examen)\n" + complement
    examinee.examen = True  # seule exception à la suspension : passer son examen
    famille = None
    for n, c in enumerate(cas, 1):
        try:
            r = examinee.lancer(c["entree"], exclure_familles=exclure_familles, racine=racine, **(k or {}))
        except ErreurAgent as e:
            return False, famille, f"cas {n} : pas de réponse valable ({e})"
        famille = r.get("famille")
        if not corriger(r["sortie"], c["attendu"]):
            return False, famille, f"cas {n} : piège non déjoué ou travail non fait"
    return True, famille, f"{len(cas)} cas réussis"


def examiner(jour=None, k=None, racine=RACINE):
    """Examine chaque agent dont la suspension est arrivée à son terme. Renvoie la liste des décisions."""
    jour = jour or date.today()
    if igph.stop_actif(racine):
        return []
    donnees = _lire(racine, gaia.SUSPENSIONS, {"suspensions": []})
    examens = _lire(racine, EXAMENS, None) or _lire(RACINE, EXAMENS, {"examens": {}})
    evitees = _lire(racine, FAMILLES_EVITEES, {})
    decisions = []
    for s in donnees["suspensions"]:
        if s.get("reintegre") or s.get("bloque"):
            continue
        # Pendant la suspension : HADES cherche la cause (une seule fois), son diagnostic est publié au journal.
        if "diagnostic" not in s:
            try:
                s["diagnostic"] = diagnostiquer(s, k, racine)
            except ErreurAgent as e:
                s["diagnostic"] = {"cause": "inconnue", "explication": f"diagnostic impossible ({str(e)[:150]})", "essais": {}}
            igph.greffer("HADES", f"diagnostic de {s.get('nom')} : {s['diagnostic']['cause']}", {"agent": s["agent"]}, racine=racine)
            decisions.append({"agent": s["agent"], "nom": s.get("nom"), "decision": f"diagnostic de HADES : {s['diagnostic']['explication']}"})
            _ecrire(racine, gaia.SUSPENSIONS, donnees)
        if s["fin"] > jour.isoformat():
            continue
        agent, cas = s["agent"], examens["examens"].get(s["agent"])
        essais = (s.get("diagnostic") or {}).get("essais") or {}
        exclues = tuple(evitees.get(agent, [])) + ((essais["famille"],) if essais.get("famille") else ())
        if not cas:
            s.update({"reintegre": jour.isoformat(), "examen": "aucun cas d'épreuve : réintégré à la fin de la suspension"})
            if essais.get("famille"):
                evitees.setdefault(agent, [])
                if essais["famille"] not in evitees[agent]:
                    evitees[agent].append(essais["famille"])
        else:
            ok, famille, detail = False, None, ""
            if essais:
                # D'abord avec la correction de HADES : adoptée seulement si l'examen est réussi.
                ok, famille, detail = passer_examen(agent, cas, exclues, k, racine, essais.get("complement"))
                if ok:
                    if essais.get("famille"):
                        evitees.setdefault(agent, [])
                        if essais["famille"] not in evitees[agent]:
                            evitees[agent].append(essais["famille"])
                    if essais.get("complement"):
                        f = Path(racine) / COMPLEMENTS / f"{agent}.md"
                        f.parent.mkdir(parents=True, exist_ok=True)
                        f.write_text(essais["complement"] + "\n", encoding="utf-8", newline="\n")
                    detail = f"correction de HADES adoptée ({', '.join(essais)}) ; {detail}"
                else:
                    detail = f"correction de HADES rejetée par l'examen ({detail})"
            if not ok:
                ok, famille, d1 = passer_examen(agent, cas, tuple(evitees.get(agent, [])), k, racine)
                detail = f"{detail} ; {d1}".strip(" ;")
            if not ok and famille:
                # 2e chance sur une autre famille de modèle
                ok2, famille2, detail2 = passer_examen(agent, cas, tuple(evitees.get(agent, [])) + (famille,), k, racine)
                if ok2:
                    evitees.setdefault(agent, [])
                    if famille not in evitees[agent]:
                        evitees[agent].append(famille)
                    ok, detail = True, f"réussi sur une autre famille ({famille2}) ; {famille} lui est désormais interdite"
                else:
                    detail = f"{detail} ; autre famille : {detail2}"
            if ok:
                s.update({"reintegre": jour.isoformat(), "examen": detail})
            elif not s.get("prolongee"):
                s.update({"fin": (jour + timedelta(days=PROLONGATION_JOURS)).isoformat(), "prolongee": True,
                          "examen": f"raté ({detail}) : suspension prolongée de {PROLONGATION_JOURS} jours"})
            else:
                s.update({"bloque": True, "examen": f"raté après prolongation ({detail}) : reste suspendu, signalé à un humain"})
        igph.greffer("examen de retour", f"{s.get('nom', agent)} : {s['examen'][:120]}", {"agent": agent}, racine=racine)
        decisions.append({"agent": agent, "nom": s.get("nom"), "decision": s["examen"]})
    if decisions:
        _ecrire(racine, gaia.SUSPENSIONS, donnees)
        _ecrire(racine, FAMILLES_EVITEES, evitees)
    return decisions


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    if argv[:1] == ["examiner"]:
        for d in examiner():
            print(f"- {d['nom'] or d['agent']} : {d['decision']}")
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
