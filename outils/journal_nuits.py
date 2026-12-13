"""Journal public des nuits (script sans IA, demande du fondateur du 2026-12-12 : transparence maximale).

Transforme l'historique des sessions (etat/sessions.jsonl, écrit par outils/session.py) en un fichier public
site/journal-nuits.json, affiché sur la page « Journal » du site (site/journal.html). Le texte est fabriqué par ce
script à partir des comptes rendus : aucune IA ne l'écrit, il ne peut ni enjoliver ni cacher un échec.
Rien de personnel : pas de nom de compte de visiteur, pas de contenu de message rejeté, pas de clé ; les suites
de caractères qui ressemblent à une clé sont masquées par précaution.
Publié une fois par semaine (le dimanche, flux « Session de nuit »), pour ne pas reconstruire le site chaque nuit.

  python outils/journal_nuits.py            écrit site/journal-nuits.json et site/journal-actions.json

journal-actions.json (« Qui a fait quoi », demande du fondateur du 2026-12-13) : une carte par agent IA, rangée par
groupe comme l'organigramme, avec ses tâches (etat/agents.jsonl), ses votes sur les sources et leurs raisons
(data/sources-candidates.json) et les fiches qu'il a refusées (etat/brouillons/*.json, raisons préfixées du nom).
"""
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
HISTORIQUE = "etat/sessions.jsonl"
SORTIE = "site/journal-nuits.json"
SORTIE_ACTIONS = "site/journal-actions.json"
AGENTS = "etat/agents.jsonl"
CANDIDATS = "data/sources-candidates.json"
BROUILLONS = "etat/brouillons"
ACTIONS_MAX = 30
# Nom de l'agent → (fonction lisible, groupe de l'organigramme). Un agent absent de la liste va dans « Autres ».
FICHES_AGENTS = {
    "ARGOS": ("Chercheur-Veilleur", "Chercher"), "THÉMIS": ("Évaluatrice des sources", "Chercher"),
    "ARIANE": ("Extractrice de faits", "Chercher"), "CADMOS": ("Rédacteur", "Écrire"), "ÉCHO": ("Traductrice-vérificatrice", "Écrire"),
    "HÉLIOS": ("Photographe", "Écrire"), "ALÉTHEIA": ("Vérificatrice", "Contrôler"),
    "LYNCÉE": ("Détecteur", "Contrôler"), "ASCLÉPIOS": ("Gardien", "Contrôler"),
    "IRIS": ("Publieuse", "Publier"), "HADES": ("Gardien de ce qui est mort", "Conseil GAIA"),
    "GAIA": ("Superviseure", "Conseil GAIA"), "MOMOS": ("Avocat du diable", "Décider"),
    "NÉMÉSIS": ("Régulateur", "Décider"), "CLIO": ("Analyste", "Décider"), "PHÉMÉ": ("Boîte à idées", "Décider"),
    "HERMÈS": ("Chargé de communication", "Communiquer"),
}
ORDRE_GROUPES = ["Décider", "Chercher", "Écrire", "Contrôler", "Publier", "Conseil GAIA", "Communiquer", "Autres"]
VOTANT_VERS_AGENT = {"HADES": "HADES", "Avocat du diable": "MOMOS", "Évaluateur": "THÉMIS",
                     "Vérificateur": "ALÉTHEIA", "Gardien": "ASCLÉPIOS"}
NUITS_MAX = 90
CLE = re.compile(r"\b[A-Za-z0-9_\-]{32,}\b")
ADRESSE = re.compile(r"https?://\S+")


def propre(texte):
    t = CLE.sub("[masqué]", str(texte))
    t = ADRESSE.sub(lambda m: m.group(0) if "harrysonf0rd" in m.group(0).lower() else "[lien]", t)
    return t[:400]


JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")


def jour_reel(date_iso):
    try:
        return JOURS[datetime.fromisoformat(str(date_iso)).weekday()]
    except ValueError:
        return None


def nuit_publique(n):
    lignes = [f"{propre(t['tache'])} : {propre(t['resultat'])}" for t in n.get("taches", [])]
    # Le jour affiché est le vrai jour de la date ; un essai lancé à la main avec le programme d'un autre jour
    # (option « jour » du flux) est signalé à part (remarque du fondateur du 2026-12-13 : « jeudi 13 décembre »).
    vrai = jour_reel(n.get("date"))
    return {
        "date": str(n.get("date", ""))[:10], "jour": vrai or n.get("jour"),
        "programme": n.get("jour") if vrai and n.get("jour") and n.get("jour") != vrai else None,
        "essai": n.get("mode") == "a_blanc",
        "etat": propre(n.get("etat", "")),
        "requetes": n.get("requetes", 0), "budget": n.get("budget"),
        "lignes": lignes,
    }


def construire(racine=RACINE):
    f = Path(racine) / HISTORIQUE
    nuits = []
    if f.exists():
        for ligne in f.read_text(encoding="utf-8").splitlines():
            try:
                nuits.append(json.loads(ligne))
            except ValueError:
                continue
    nuits = [nuit_publique(n) for n in nuits[-NUITS_MAX:]][::-1]
    return {"mis_a_jour": datetime.now(timezone.utc).strftime("%Y-%m-%d"), "nuits": nuits}


def _jsonl(f):
    sortie = []
    if f.exists():
        for ligne in f.read_text(encoding="utf-8").splitlines():
            try:
                sortie.append(json.loads(ligne))
            except ValueError:
                continue
    return sortie


def actions_par_agent(racine=RACINE):
    racine = Path(racine)
    cartes = {}

    def carte(nom, fonction=None):
        if nom not in cartes:
            role, groupe = FICHES_AGENTS.get(nom, (fonction or "", "Autres"))
            cartes[nom] = {"nom": nom, "role": role, "groupe": groupe, "taches": 0, "reussies": 0, "moteurs": {},
                           "derniere": "", "actions": []}
        return cartes[nom]

    for a in _jsonl(racine / AGENTS):
        c = carte(a.get("agent") or "?", a.get("fonction"))
        c["taches"] += 1
        c["reussies"] += 1 if a.get("reussi") else 0
        if a.get("moteur"):
            c["moteurs"][a["moteur"]] = c["moteurs"].get(a["moteur"], 0) + 1
        c["derniere"] = max(c["derniere"], str(a.get("date", ""))[:10])
    try:
        demandes = json.loads((racine / CANDIDATS).read_text(encoding="utf-8")).get("demandes", [])
    except (OSError, ValueError):
        demandes = []
    for d in demandes:
        objet = "admettre" if d.get("objet") == "admission" else "retirer"
        for votant, v in (d.get("votes") or {}).items():
            c = carte(VOTANT_VERS_AGENT.get(votant, votant))
            choix = "VETO" if v.get("veto") else ("OUI" if v.get("oui") else "NON")
            c["actions"].append({"date": v.get("le", ""), "type": "vote",
                                 "texte": f"Vote {choix} pour {objet} la source {d.get('domaine')} (issue : {d.get('statut')}). "
                                          f"Raison : {propre(v.get('raison', ''))}"})
    # Date d'une fiche = dernière entrée du Greffier « abandon : <espèce> » ou « brouillon : <espèce> ».
    dates_fiches = {}
    for g in _jsonl(racine / "etat" / "greffier.jsonl"):
        if g.get("acteur") == "chaîne des fiches" and " : " in str(g.get("action")):
            dates_fiches[g["action"].split(" : ", 1)[1]] = str(g.get("date", ""))
    for f in sorted((racine / BROUILLONS).glob("*.json")) if (racine / BROUILLONS).exists() else []:
        try:
            b = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            continue
        par_agent = {}
        for raison in b.get("raisons") or []:
            nom = str(raison).split(" ", 1)[0]
            if nom in FICHES_AGENTS:
                par_agent[nom] = par_agent.get(nom, 0) + 1
        jour = str(b.get("date") or dates_fiches.get(b.get("espece"), ""))[:10]
        for nom, n in par_agent.items():
            carte(nom)["actions"].append({"date": jour, "type": "refus",
                                          "texte": f"A refusé la fiche « {b.get('espece')} » : {n} point(s) à corriger."})
    sortie = []
    for c in cartes.values():
        c["actions"] = sorted(c["actions"], key=lambda x: x["date"], reverse=True)[:ACTIONS_MAX]
        c["moteurs"] = sorted(c["moteurs"], key=lambda m: -c["moteurs"][m])
        sortie.append(c)
    sortie.sort(key=lambda c: (ORDRE_GROUPES.index(c["groupe"]) if c["groupe"] in ORDRE_GROUPES else 99, c["nom"]))
    return {"mis_a_jour": datetime.now(timezone.utc).strftime("%Y-%m-%d"), "agents": sortie}


def ecrire(racine=RACINE):
    j = construire(racine)
    sortie = Path(racine) / SORTIE
    sortie.write_text(json.dumps(j, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    a = actions_par_agent(racine)
    (Path(racine) / SORTIE_ACTIONS).write_text(json.dumps(a, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    return j


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(f"{len(ecrire()['nuits'])} nuit(s) dans {SORTIE}")
