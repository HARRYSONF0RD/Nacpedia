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
SORTIE_FLUX = "site/journal-flux.json"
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
    "HERMÈS": ("Chargé de communication", "Communiquer"), "ZEUS": ("Président", "Décider"), "MÉTIS": ("Stratège", "Décider"),
    "CALLIOPE": ("Idées et nouveaux projets", "Décider"), "POSEIDON": ("Expert aquatique", "Conseil GAIA"),
    "ARTEMIS": ("Experte terrestre", "Conseil GAIA"), "DEMETER": ("Experte des plantes", "Conseil GAIA"),
    "PROMÉTHÉE": ("Forgeron des outils", "Construire"), "APHRODITE": ("Graphiste", "Construire"), "DÉDALE": ("Architecte", "Construire"),
}
ORDRE_GROUPES = ["Décider", "Chercher", "Écrire", "Contrôler", "Publier", "Construire", "Conseil GAIA", "Communiquer", "Autres"]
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
    etat = etat_gouvernement(nuits, racine)
    nuits = [nuit_publique(n) for n in nuits[-NUITS_MAX:]][::-1]
    return {"mis_a_jour": datetime.now(timezone.utc).strftime("%Y-%m-%d"), "gouvernement": etat, "nuits": nuits}


def nuit_reussie(n):
    """Séance menée au bout, sans aucune tâche en erreur (« rien à faire » n'est pas une erreur)."""
    return n.get("etat") == "terminée" and not any(str(t.get("resultat", "")).startswith("erreur") for t in n.get("taches", []))


def file_vide(racine):
    """Vrai si toutes les espèces de config/session.json ont déjà été tentées (même règle que la session de nuit)."""
    import session
    return session._fiche_suivante({"racine": racine, "config": session.config(racine)}) is None


def etat_gouvernement(nuits, racine=RACINE):
    """Ligne d'état en haut de « Le travail des IA » (accord du fondateur du 2026-12-28) : dernière nuit réussie, dernière
    fiche publiée, ce qui bloque. Le « rouge après 36 h » est calculé dans le navigateur : une panne se voit sans mise à jour."""
    e = {"derniere_nuit_reussie": None, "derniere_fiche": None, "blocages": []}
    chaine = None
    for n in nuits:
        if nuit_reussie(n):
            e["derniere_nuit_reussie"] = n.get("date")
        for t in n.get("taches", []):
            resultat = str(t.get("resultat", ""))
            if t.get("tache") == "Chaîne d'une fiche" and not resultat.startswith("rien à faire"):
                chaine = resultat
            if t.get("tache") == "Publication en bêta (IRIS)":
                for m in re.finditer(r"([^:;,]+?) : publié\b", resultat):
                    e["derniere_fiche"] = {"nom": propre(m.group(1).strip()), "date": n.get("date")}
    if nuits and not nuit_reussie(nuits[-1]):
        ratees = [t.get("tache") for t in nuits[-1].get("taches", []) if str(t.get("resultat", "")).startswith("erreur")]
        e["blocages"].append("Dernière séance incomplète : " + propre(", ".join(ratees) or nuits[-1].get("etat", "état inconnu")))
    if chaine and " : brouillon" not in chaine:
        e["blocages"].append("Dernière fiche tentée, pas encore publiable : " + propre(chaine))
    import taches
    b = taches.bilan(racine)
    if b:
        e["taches"] = {"a_jour": b["a_jour"], "total": b["total"], "alertes": b["alertes"]}
        if b["bloquees"]:
            e["blocages"].append("Tâches ratées 3 fois de suite : " + propre(", ".join(b["bloquees"])) + ".")
        if b["alertes_graves"]:
            e["blocages"].append(f"{b['alertes_graves']} alerte(s) grave(s) trouvée(s) par l'entretien.")
    if file_vide(racine):
        e["blocages"].append("Plus aucune espèce en attente d'écriture : la liste est épuisée.")
    return e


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
        objet = {"admission": "admettre", "notation": "noter"}.get(d.get("objet"), "retirer")
        for votant, v in (d.get("votes") or {}).items():
            c = carte(VOTANT_VERS_AGENT.get(votant, votant))
            choix = "VETO" if v.get("veto") else ("OUI" if v.get("oui") else "NON")
            if d.get("objet") == "notation":
                texte = f"Note la source {d.get('domaine')} : rang {v.get('rang', '?')} (issue : {d.get('statut')}"
                texte += f", rang retenu {d['rang_apres']}). " if d.get("rang_apres") else "). "
            else:
                texte = f"Vote {choix} pour {objet} la source {d.get('domaine')}"
                texte += f", rang {v['rang']}" if v.get("rang") else ""
                texte += f" (issue : {d.get('statut')}). "
            c["actions"].append({"date": v.get("le", ""), "type": "vote",
                                 "texte": texte + f"Raison : {propre(v.get('raison', ''))}"})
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


# « Bilan de la nuit » (site/bilan-nuit.html, demande du fondateur du 2026-12-13) : qui a fait quoi, dans l'ordre, et à qui
# il a transmis son travail. Une séance = les tâches entre « début de la nuit » et « fin de la nuit » du Greffier ;
# les tâches successives d'un même agent sont réunies en une carte. Les votes des sources forment leur propre séance.
FAIT = {
    "chercheur": ("a cherché des pages sur l'espèce", "les pages trouvées"),
    "evaluateur": ("a jugé la fiabilité des pages", "les pages retenues"),
    "extracteur": ("a relevé les faits dans les pages", "les faits relevés"),
    "traducteur": ("a vérifié la traduction des faits", "les faits vérifiés"),
    "redacteur": ("a rédigé le brouillon de la fiche", "le brouillon"),
    "verificateur": ("a vérifié chaque champ contre ses sources", "son avis"),
    "detecteur": ("a cherché les erreurs et les incohérences", "son avis"),
    "gardien": ("a contrôlé la sécurité des conseils de santé", "son avis"),
    "photographe": ("a cherché des photos sous licence libre", "les photos"),
    "publieur": ("a publié la fiche", "la fiche publiée"),
    "com": ("a préparé le README et la note de version", "le texte"),
}
FLUX_JOURS = 7


def _etape(nom, fonction, date, reussi, moteur):
    fait, transmet = FAIT.get(fonction, ("a fait une tâche", "son travail"))
    role, groupe = FICHES_AGENTS.get(nom, (fonction or "", "Autres"))
    return {"agent": nom, "role": role, "groupe": groupe, "fait": fait, "transmet": transmet, "n": 1,
            "reussies": 1 if reussi else 0, "moteurs": [moteur] if moteur else [], "debut": date, "fin": date}


def flux(racine=RACINE):
    racine = Path(racine)
    greffier = sorted(_jsonl(racine / "etat" / "greffier.jsonl"), key=lambda g: str(g.get("date", "")))
    taches = sorted(_jsonl(racine / AGENTS), key=lambda a: str(a.get("date", "")))
    seances = []
    courante = None
    for g in greffier:
        action, date = str(g.get("action", "")), str(g.get("date", ""))
        if g.get("acteur") == "session" and action.startswith("début de la nuit"):
            courante = {"titre": "Session de nuit", "debut": date, "fin": "", "jour": date[:10], "fiches": [], "etapes": []}
            seances.append(courante)
        elif courante and g.get("acteur") == "session" and action.startswith("fin de la nuit"):
            courante["fin"] = date
            courante = None
        elif courante and g.get("acteur") == "chaîne des fiches" and " : " in action:
            quoi, espece = action.split(" : ", 1)
            etape = (g.get("details") or {}).get("etape")
            deja = next((f for f in courante["fiches"] if f["espece"] == espece), None)
            if quoi in ("abandon", "brouillon", "publiée", "publiee"):
                issue = quoi + (f" (étape : {etape})" if etape else "")
                if deja:
                    deja["issue"] = issue
                else:
                    courante["fiches"].append({"espece": espece, "issue": issue})
            elif quoi == "départ" and not deja:
                courante["fiches"].append({"espece": espece, "issue": "en cours"})
    hors = {}
    for a in taches:
        d = str(a.get("date", ""))
        cible = next((s for s in seances if s["debut"] <= d and (not s["fin"] or d <= s["fin"])), None)
        if cible is None:
            cle = d[:10]
            if cle not in hors:
                hors[cle] = {"titre": "Hors session", "debut": d, "fin": d, "jour": d[:10], "fiches": [], "etapes": []}
                seances.append(hors[cle])
            cible = hors[cle]
            cible["fin"] = d
        nom = a.get("agent") or "?"
        if cible["etapes"] and cible["etapes"][-1]["agent"] == nom:
            e = cible["etapes"][-1]
            e["n"] += 1
            e["reussies"] += 1 if a.get("reussi") else 0
            e["fin"] = d
            if a.get("moteur") and a["moteur"] not in e["moteurs"]:
                e["moteurs"].append(a["moteur"])
        else:
            cible["etapes"].append(_etape(nom, a.get("fonction"), d, a.get("reussi"), a.get("moteur")))
    try:
        demandes = json.loads((racine / CANDIDATS).read_text(encoding="utf-8")).get("demandes", [])
    except (OSError, ValueError):
        demandes = []
    votes = {}
    for dem in demandes:
        for votant, v in (dem.get("votes") or {}).items():
            jour = str(v.get("le") or dem.get("le") or "")[:10]
            s = votes.setdefault(jour, {"titre": "Vote des sources", "debut": jour + "T12:00:00", "fin": jour, "jour": jour,
                                        "fiches": [], "etapes": [], "_par": {}})
            nom = VOTANT_VERS_AGENT.get(votant, votant)
            if nom not in s["_par"]:
                role, groupe = FICHES_AGENTS.get(nom, (votant, "Autres"))
                s["_par"][nom] = {"agent": nom, "role": role, "groupe": groupe, "fait": "", "transmet": "son vote",
                                  "n": 0, "reussies": 0, "moteurs": [], "debut": jour, "fin": jour, "oui": 0, "non": 0, "veto": 0}
                s["etapes"].append(s["_par"][nom])
            e = s["_par"][nom]
            e["n"] += 1
            e["reussies"] += 1
            e["veto" if v.get("veto") else ("oui" if v.get("oui") else "non")] += 1
    for s in votes.values():
        for e in s.pop("_par").values():
            e["fait"] = f"a voté sur {e['n']} source(s) : {e['oui']} oui, {e['non']} non, {e['veto']} veto"
        s["fiches"] = [{"espece": d.get("domaine"), "issue": d.get("statut")} for d in demandes
                       if str(d.get("le", ""))[:10] == s["jour"]]
        seances.append(s)
    seances = [s for s in seances if s["etapes"]]
    seances.sort(key=lambda s: s["debut"])
    for s in seances:
        s["etapes"] = [{k: v for k, v in e.items() if k not in ("oui", "non", "veto")} for e in s["etapes"]]
    jours = sorted({s["jour"] for s in seances})[-FLUX_JOURS:]
    return {"mis_a_jour": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "seances": [s for s in seances if s["jour"] in jours]}


def ecrire(racine=RACINE):
    j = construire(racine)
    sortie = Path(racine) / SORTIE
    sortie.write_text(json.dumps(j, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    a = actions_par_agent(racine)
    (Path(racine) / SORTIE_ACTIONS).write_text(json.dumps(a, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    (Path(racine) / SORTIE_FLUX).write_text(json.dumps(flux(racine), ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    return j


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(f"{len(ecrire()['nuits'])} nuit(s) dans {SORTIE}")
