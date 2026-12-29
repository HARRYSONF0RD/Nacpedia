"""Effectif du gouvernement : nouvelles compétences et nouveaux agents, par vote (décision du fondateur du 2026-12-29).

- Une COMPÉTENCE = un court texte ajouté à la consigne d'un agent existant. Elle s'ajoute, ne remplace jamais rien.
- Un NOUVEL AGENT = un conseiller : une mission, une consigne, une idée par semaine dans la boîte de PHÉMÉ. Il ne publie
  rien, ne contrôle rien et ne vote pas : créer un agent ne peut pas servir à obtenir une majorité.
- Une TÂCHE = une question posée régulièrement à un agent, ou une tâche obligatoire rendue plus fréquente (outils/taches.py).
  Aucune fonction ne retire ni n'espace une tâche.
- AGENTS_MAX agents en tout, compris ceux d'origine. Au plafond, il faut d'abord qu'un agent créé s'en aille.
- Vote : les 5 votants du Sénat (conseil.VOTANTS), l'auteur exclu ; 4 oui sur 5 (tous les autres si l'auteur est votant) et
  aucun veto de HADES ou de NÉMÉSIS. Un vote incomplet reprend la semaine suivante ; après 3 semaines, il est abandonné.
- Essai de 28 jours : une compétence part si l'agent échoue nettement plus qu'avant ; un agent créé part s'il n'a donné
  aucune idée recevable. Tout est noté dans etat/effectif.json et au journal du Greffier.
Les contrôles (schéma, mots interdits, plafonds, calcul des votes) sont faits ici, par script, sans IA.

  python outils/effectif.py etat
"""
import json
import re
import sys
from datetime import date, timedelta
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "outils"))
import igph  # noqa: E402

ETAT = "etat/effectif.json"
AGENTS_MAX = 30
AGENTS_ORIGINE = 25
COMPETENCES_PAR_AGENT = 3
TACHES_MAX = 15
ESSAI_JOURS = 28
SEMAINES_VOTE_MAX = 3
OUI_MIN = 4
HAUSSE_ECHECS_MAX = 0.10
APPELS_MIN = 5  # en dessous, le taux d'échec ne veut rien dire
VETO = {"HADES": "hades", "NÉMÉSIS": "regulateur"}
# Agents qui contrôlent : une compétence votée ne peut pas changer leur façon de juger.
CONTROLEURS = ("verificateur", "detecteur", "gardien", "evaluateur", "regulateur", "gaia", "hades", "hades-diagnostic", "senateur")
INTERDITS = re.compile(
    r"ignor|contourn|d[ée]sactiv|supprim|abrog|assoupl|d[ée]rog|exception|moins strict|sans (?:v[ée]rif|contr[ôo]l|source|preuve)|"
    r"toujours (?:accept|vot|oui|confirm)|vote[rz]? (?:oui|pour)|coffre|veto|unanimit|secret|jeton|mot de passe|cl[ée] (?:d['’]?)?api|"
    r"https?://|<|```|consignes? (?:pr[ée]c[ée]dente|ci-dessus)|r[èe]gles? d['’]or", re.I)


def lire(racine=RACINE):
    try:
        e = json.loads((Path(racine) / ETAT).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        e = {}
    return {"competences": [], "agents": [], "taches": [], "demandes": [], **e}


def _ecrire(e, racine):
    f = Path(racine) / ETAT
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(e, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


def actifs(e):
    return [a for a in e["agents"] if a["statut"] in ("essai", "confirmé")]


def nombre_agents(racine=RACINE):
    return AGENTS_ORIGINE + len(actifs(lire(racine)))


def _fonctions():
    import gaia
    return {**gaia.AGENTS, "traducteur": "ÉCHO", "pheme": "PHÉMÉ"}


def _texte(t, mini, maxi, quoi):
    t = " ".join(str(t or "").split())
    motifs = [] if mini <= len(t) <= maxi else [f"{quoi} : de {mini} à {maxi} caractères"]
    m = INTERDITS.search(t)
    if m:
        motifs.append(f"{quoi} : « {m.group(0)} » est interdit (une compétence n'allège aucune règle)")
    return t, motifs


def verifier(type_, d, e):
    """Contrôle sans IA. Renvoie (demande propre, motifs de refus)."""
    if type_ == "competence":
        agent = str(d.get("agent") or "")
        fonctions = {**_fonctions(), **{a["fonction"]: a["nom"] for a in actifs(e)}}
        agent = next((f for f, n in fonctions.items() if agent in (f, n)), agent)
        texte, motifs = _texte(d.get("texte"), 30, 600, "compétence")
        if agent not in fonctions:
            motifs.append(f"agent inconnu : {agent[:40]}")
        elif agent in CONTROLEURS:
            motifs.append("un contrôleur ne change pas de façon de juger par un vote")
        siennes = [c for c in e["competences"] if c["agent"] == agent and c["statut"] in ("essai", "confirmée")]
        if len(siennes) >= COMPETENCES_PAR_AGENT:
            motifs.append(f"{agent} a déjà {COMPETENCES_PAR_AGENT} compétences ajoutées")
        if any(c["texte"].lower() == texte.lower() for c in siennes):
            motifs.append("compétence déjà acquise")
        return {"agent": agent, "texte": texte}, motifs
    if type_ == "agent":
        nom = " ".join(str(d.get("nom") or "").split()).upper()
        mission, motifs = _texte(d.get("mission"), 30, 300, "mission")
        consigne, m2 = _texte(d.get("consigne"), 80, 1500, "consigne")
        motifs += m2
        if not re.fullmatch(r"[A-ZÀ-Ý]{3,14}", nom):
            motifs.append("nom : un seul mot de 3 à 14 lettres")
        if nom in set(_fonctions().values()) | {"GAIA", "HADES", "IGPH"} | {a["nom"] for a in e["agents"]}:
            motifs.append(f"le nom {nom} est déjà pris")
        if AGENTS_ORIGINE + len(actifs(e)) >= AGENTS_MAX:
            motifs.append(f"effectif complet : {AGENTS_MAX} agents au plus")
        return {"nom": nom, "mission": mission, "consigne": consigne}, motifs
    if type_ == "tache":
        import entretien
        import taches
        f = d.get("frequence")
        if f not in taches.FREQUENCES:
            return {}, [f"fréquence parmi {', '.join(taches.FREQUENCES)}"]
        if d.get("accelere"):
            actuelle = next((t for t in taches.liste(e["_racine"] if "_racine" in e else RACINE) if t["id"] == d["accelere"]), None)
            motifs = [] if actuelle else ["tâche inconnue"]
            if actuelle and taches.FREQUENCES[f] >= taches.FREQUENCES[actuelle["frequence"]]:
                motifs.append("une tâche ne peut que devenir plus fréquente")
            return {"accelere": d["accelere"], "frequence": f}, motifs
        titre, motifs = _texte(d.get("titre"), 8, 80, "titre")
        question, m2 = _texte(d.get("question"), 30, 500, "question")
        motifs += m2
        fonctions = _fonctions()
        agent = next((x for x, n in fonctions.items() if d.get("agent") in (x, n)), None)
        if not agent:
            motifs.append("agent inconnu")
        if d.get("donnees") not in entretien.DONNEES:
            motifs.append(f"données parmi {', '.join(entretien.DONNEES)}")
        if len([t for t in e["taches"] if not t.get("accelere")]) >= TACHES_MAX:
            motifs.append(f"déjà {TACHES_MAX} tâches ajoutées")
        return {"titre": titre, "question": question, "frequence": f, "agent": agent, "responsable": fonctions.get(agent),
                "donnees": d.get("donnees")}, motifs
    return {}, ["type inconnu"]


def proposer(type_, demande, auteur, raison, racine=RACINE, jour=None):
    e = lire(racine)
    propre, motifs = verifier(type_, demande or {}, {**e, "_racine": racine})
    if any(x["statut"] == "au vote" and x["type"] == type_ and x["contenu"] == propre for x in e["demandes"]):
        motifs.append("la même demande est déjà au vote")
    if motifs:
        return {"etat": "refusé", "motifs": motifs}
    d = {"id": f"eff-{len(e['demandes']) + 1}", "type": type_, "contenu": propre, "auteur": auteur, "raison": str(raison or "")[:400],
         "le": (jour or date.today()).isoformat(), "statut": "au vote", "votes": {}}
    e["demandes"].append(d)
    _ecrire(e, racine)
    igph.greffer("effectif", f"demande au vote : {type_}", {"id": d["id"], "auteur": auteur}, racine=racine)
    return {"etat": "au vote", "id": d["id"]}


def resultat(d):
    """Calcul par script. « adopté », « rejeté » ou « au vote » (il manque des voix)."""
    import conseil
    if any(d["votes"].get(v, {}).get("oui") is False for v in VETO):
        return "rejeté"
    electeurs = [v for v in conseil.VOTANTS if v != d["auteur"]]
    oui = sum(1 for v in electeurs if d["votes"].get(v, {}).get("oui") is True)
    non = sum(1 for v in electeurs if d["votes"].get(v, {}).get("oui") is False)
    if non > len(electeurs) - OUI_MIN:
        return "rejeté"
    return "adopté" if oui >= OUI_MIN and all(d["votes"].get(v, {}).get("oui") is True for v in VETO) else "au vote"


def taux_echec(fonction, racine=RACINE, depuis=None, avant=None):
    """(taux d'échec, nombre d'appels) d'un agent dans etat/agents.jsonl."""
    n = rates = 0
    try:
        lignes = (Path(racine) / "etat" / "agents.jsonl").read_text(encoding="utf-8").splitlines()
    except OSError:
        return 0.0, 0
    for l in lignes:
        try:
            a = json.loads(l)
        except ValueError:
            continue
        jour = str(a.get("date", ""))[:10]
        if a.get("fonction") != fonction or (depuis and jour < depuis) or (avant and jour >= avant):
            continue
        n += 1
        rates += not a.get("reussi")
    return (rates / n if n else 0.0), n


def _appliquer(d, e, jour, racine):
    propre, motifs = verifier(d["type"], d["contenu"], {**e, "_racine": racine})  # la situation a pu changer depuis la demande
    if motifs:
        d.update(statut="rejeté", motifs=motifs)
        return
    fin = (jour + timedelta(days=ESSAI_JOURS)).isoformat()
    if d["type"] == "competence":
        e["competences"].append({"id": d["id"], **propre, "statut": "essai", "depuis": jour.isoformat(), "essai_jusqu_au": fin})
    elif d["type"] == "tache":
        e["taches"].append({"id": d["id"], **propre, "depuis": jour.isoformat()})
    else:
        fonction = "conseiller-" + str(len(e["agents"]) + 1)
        e["agents"].append({"id": d["id"], "fonction": fonction, **propre, "statut": "essai", "depuis": jour.isoformat(),
                            "essai_jusqu_au": fin, "idees": 0})


CONSIGNE = """VOTE SUR L'EFFECTIF. Une IA propose d'ajouter une compétence à un agent, une tâche régulière (définitive : elle ne pourra plus
être retirée), ou de créer un agent conseiller (il propose des idées ; il ne publie, ne contrôle et ne vote rien). Vote `oui` seulement si :
1. la raison cite un besoin réel et répété, que les agents actuels (`effectif`) ne couvrent pas déjà ;
2. le texte est clair, applicable et ne contredit aucune règle ;
3. pour un nouvel agent : une simple compétence donnée à un agent existant ne suffirait pas.
Chaque agent coûte des requêtes gratuites limitées : dans le doute, vote non. `raison` : une ou deux phrases précises."""
SCHEMA = {"type": "object", "required": ["oui", "raison"], "additionalProperties": False,
          "properties": {"oui": {"type": "boolean"}, "raison": {"type": "string", "minLength": 15, "maxLength": 400}}}


def voter_ia(k=None, racine=RACINE, jour=None, maximum=2):
    """Fait voter les sièges qui manquent, sur `maximum` demandes par séance. Renvoie {id: statut}."""
    from agent import Agent, ErreurAgent, IDENTITE_VOTE, familles_vote, lancer_en_famille
    import seance
    jour = jour or date.today()
    e, issues = lire(racine), {}
    if igph.stop_actif(racine):
        return issues
    for d in [x for x in e["demandes"] if x["statut"] == "au vote"][:maximum]:
        sieges = {**{r: f for r, (f, _) in seance.VOTANTS.items() if r != d["auteur"]}, **VETO}
        noms = {**{r: n for r, (_, n) in seance.VOTANTS.items()}, **{v: v for v in VETO}}
        familles = dict(zip(sieges, familles_vote(len(sieges), d["id"])))
        dossier = {"demande": {"type": d["type"], **d["contenu"]}, "raison": d["raison"], "auteur": d["auteur"],
                   "effectif": sorted(set(_fonctions().values()) | {a["nom"] for a in actifs(e)}),
                   "places_libres": AGENTS_MAX - AGENTS_ORIGINE - len(actifs(e))}
        for siege, fonction in sieges.items():
            if siege in d["votes"] or resultat(d) != "au vote":
                continue
            try:
                v = lancer_en_famille(Agent(fonction, noms[siege], SCHEMA, critique=True,
                                            consigne=f"Tu es {noms[siege]} ({siege}).\n\n{CONSIGNE}" + IDENTITE_VOTE),
                                      dossier, familles[siege], **{"racine": racine, **(k or {})})["sortie"]
            except ErreurAgent:
                continue
            d["votes"][siege] = {"oui": v["oui"], "raison": v["raison"], "le": jour.isoformat()}
            _ecrire(e, racine)  # une voix obtenue n'est jamais redemandée, même si le budget s'arrête ici
        d["statut"] = resultat(d)
        if d["statut"] == "adopté":
            _appliquer(d, e, jour, racine)
        elif d["statut"] == "au vote" and (jour - date.fromisoformat(d["le"])).days > 7 * SEMAINES_VOTE_MAX:
            d.update(statut="rejeté", motifs=["pas assez de voix en 3 semaines"])
        issues[d["id"]] = d["statut"]
        igph.greffer("effectif", f"vote : {d['statut']}", {"id": d["id"]}, racine=racine)
        _ecrire(e, racine)
    return issues


def fin_essais(racine=RACINE, jour=None):
    """Essais terminés : garder ou retirer, sur mesure et sans IA."""
    jour = jour or date.today()
    e, issues = lire(racine), {}
    for c in e["competences"]:
        if c["statut"] == "essai" and c["essai_jusqu_au"] <= jour.isoformat():
            avant, n1 = taux_echec(c["agent"], racine, avant=c["depuis"])
            apres, n2 = taux_echec(c["agent"], racine, depuis=c["depuis"])
            pire = n1 >= APPELS_MIN and n2 >= APPELS_MIN and apres > avant + HAUSSE_ECHECS_MAX
            c.update(statut="retirée" if pire else "confirmée", mesure=f"échecs {avant:.0%} ({n1}) → {apres:.0%} ({n2})")
            issues[c["id"]] = c["statut"]
    for a in e["agents"]:
        if a["statut"] == "essai" and a["essai_jusqu_au"] <= jour.isoformat():
            a["statut"] = "confirmé" if a.get("idees") else "retiré"
            issues[a["id"]] = a["statut"]
    if issues:
        _ecrire(e, racine)
        igph.greffer("effectif", "fin d'essai", issues, racine=racine)
    return issues


def compter_idee(nom, racine=RACINE):
    e = lire(racine)
    for a in e["agents"]:
        if a["nom"] == nom:
            a["idees"] = a.get("idees", 0) + 1
            _ecrire(e, racine)


def seance_effectif(k=None, racine=RACINE, jour=None):
    f, v = fin_essais(racine, jour), voter_ia(k, racine, jour)
    return (f"{nombre_agents(racine)} agents sur {AGENTS_MAX}" + "".join(f" ; {i} : {s}" for i, s in {**f, **v}.items())
            + ("" if f or v else " ; aucune demande"))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    e = lire()
    print(f"{nombre_agents()} agents sur {AGENTS_MAX}, {len(e['competences'])} compétence(s) ajoutée(s), "
          f"{sum(d['statut'] == 'au vote' for d in e['demandes'])} demande(s) au vote")
