"""Rapport de la semaine (script sans IA, PLAN.md étape 9) : ce que le système a fait, en français clair.

Rassemble etat/ (branche travail) : santé du site (CERBÈRE), retours arrière (MNÉMOSYNE), STOP, statistiques,
appels aux agents (etat/agents.jsonl : par agent, réussites, échecs, jetons), brouillons de fiches (prêts / abandonnés
et pourquoi), Greffier (chaîne intacte ?). Écrit etat/rapports/<année>-S<semaine>.md.

  python outils/rapport.py [--jours 7]
"""
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "outils"))
import igph  # noqa: E402


def _json(p, defaut=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return defaut


def _lignes(p):
    try:
        return [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l.strip()]
    except (OSError, ValueError):
        return []


def _recent(date_iso, depuis):
    try:
        d = datetime.fromisoformat(date_iso)
    except (TypeError, ValueError):
        return False
    return (d if d.tzinfo else d.replace(tzinfo=timezone.utc)) >= depuis


def construire(racine=RACINE, jours=7, maintenant=None):
    racine = Path(racine)
    now = maintenant or datetime.now(timezone.utc)
    depuis = now - timedelta(days=jours)
    annee, semaine, _ = now.date().isocalendar()
    l = [f"# Rapport de Nacpedia — semaine {annee}-S{semaine:02d}", "",
         f"Du {depuis.date().isoformat()} au {now.date().isoformat()}. Rapport écrit par un script, sans IA.", ""]

    # Arrêt d'urgence
    if igph.stop_actif(racine):
        l += ["## ⚠ ARRÊT D'URGENCE (STOP) ACTIF", "", "Aucune publication tant qu'un humain n'a pas effacé STOP "
              "(fichier `STOP` sur main et `etat/STOP` sur la branche travail).", ""]

    # Santé
    sante = _json(racine / "etat" / "sante.json", {})
    histo = [h for h in sante.get("historique", []) if _recent(h.get("date"), depuis)]
    l += ["## Santé du site", ""]
    if histo:
        par_copie = defaultdict(lambda: [0, 0])
        for h in histo:
            for nom, ok in h["ok"].items():
                par_copie[nom][0 if ok else 1] += 1
        for nom, (ok, ko) in par_copie.items():
            l.append(f"- {nom} : {ok} vérification(s) réussie(s), {ko} en panne")
        sain = sante.get("dernier_sain") or {}
        l.append(f"- Dernier état sain : version {sain.get('version')} (commit {str(sain.get('commit'))[:8]})")
        if sante.get("dernier_retour") and _recent(sante["dernier_retour"]["date"], depuis):
            l.append(f"- **Retour arrière automatique** le {sante['dernier_retour']['date'][:16]} vers {sante['dernier_retour']['vers'][:8]}")
        for nom, r in (sante.get("copies") or {}).items():
            if r.get("alerte"):
                l.append(f"- Alerte {nom} : {r['alerte']}")
        if sante.get("alerte_session"):
            l.append(f"- Alerte : {sante['alerte_session']}")
    else:
        l.append("- Aucune vérification de santé cette semaine.")
    l.append("")

    # Statistiques
    st = _json(racine / "etat" / "stats" / "derniere.json")
    l += ["## Contenu et signalements", ""]
    if st:
        c = st["contenu"]
        l.append(f"- {c['total']} fiches ({c['beta']} en bêta, {c['ecrites_par_le_conseil']} écrites par le conseil) ; "
                 f"{c['plus_de_6_mois']} non modifiées depuis plus de 6 mois")
        sig = st.get("signalements")
        if isinstance(sig, dict):
            recues = ", ".join(f"{n} {k}" for k, n in sig["recues_cette_semaine"].items()) or "aucun"
            l.append(f"- Tickets reçus cette semaine : {recues} ; {sig['ouvertes']} ouvert(s) en tout")
    else:
        l.append("- Statistiques pas encore collectées.")
    l.append("")

    # Agents
    appels = [a for a in _lignes(racine / "etat" / "agents.jsonl") if _recent(a.get("date"), depuis)]
    l += ["## Travail des agents IA", ""]
    if appels:
        par_agent = defaultdict(Counter)
        for a in appels:
            par_agent[a["agent"]]["ok" if a["reussi"] else "echec"] += 1
            par_agent[a["agent"]]["jetons"] += a.get("jetons") or 0
        for nom, c in sorted(par_agent.items()):
            l.append(f"- {nom} : {c['ok']} réponse(s) conforme(s), {c['echec']} échec(s), {c['jetons']} jetons")
        moteurs = Counter(a.get("moteur") for a in appels if a.get("moteur"))
        l.append("- Moteurs utilisés : " + ", ".join(f"{m} ({n})" for m, n in moteurs.most_common()))
    else:
        l.append("- Aucun appel à un agent cette semaine.")
    l.append("")

    # Brouillons
    brouillons = [b for b in (_json(p) for p in sorted((racine / "etat" / "brouillons").glob("*.json"))) if b]
    l += ["## Fiches en préparation", ""]
    if brouillons:
        for b in brouillons:
            if b.get("etat") == "brouillon":
                l.append(f"- {b['espece']} : brouillon prêt (contrôles passés), en attente du conseil")
            else:
                l.append(f"- {b['espece']} : abandonnée à l'étape « {b.get('etape')} » : " + "; ".join(b.get("raisons", [])[:3]))
    else:
        l.append("- Aucune fiche en préparation.")
    l.append("")

    # Greffier
    probl = igph.verifier_journal(racine)
    l += ["## Journal du Greffier", "", f"- {len(igph.lire_journal(racine))} entrées ; chaîne "
          + ("**ROMPUE** : " + "; ".join(probl[:3]) if probl else "intacte"), ""]
    return "\n".join(l), f"{annee}-S{semaine:02d}"


def ecrire(racine=RACINE, jours=7, maintenant=None):
    texte, nom = construire(racine, jours, maintenant)
    dossier = Path(racine) / "etat" / "rapports"
    dossier.mkdir(parents=True, exist_ok=True)
    (dossier / f"{nom}.md").write_text(texte + "\n", encoding="utf-8", newline="\n")
    return texte


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    jours = int(argv[argv.index("--jours") + 1]) if "--jours" in argv else 7
    print(ecrire(jours=jours))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
