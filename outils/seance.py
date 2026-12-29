"""Étape 8 : une séance du conseil (le samedi), avec les agents IA et le calcul des votes par script (outils/conseil.py).

  1. CALLIOPE propose des idées en trois passages (contenu, formats, tendances), 3 à 4 par passage, dont au moins une inédite (sites visités en preuve)
  2. Pré-vote des trois experts POSEIDON, ARTEMIS, DEMETER (jamais leurs propres idées) → 8 à 10 idées
  3. MOMOS (Avocat du diable) écrit une objection par idée
  4. CLIO, MÉTIS, MOMOS, ASCLÉPIOS, HERMÈS votent (barème du plan), objections sous les yeux
  5. Calcul par script ; ZEUS (Président) ne fait que départager les ex aequo et écrire le compte rendu
Les idées déposées dans la boîte de PHÉMÉ (agents et visiteurs, outils/pheme.py) rejoignent celles des Idéateurs au
pré-vote ; un auteur ne note ni ne vote jamais sa propre idée (outils/conseil.py).
Le planning (MÉTIS) et le plan technique (DÉDALE) viennent après, sur les seules idées retenues.
"""
import json
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "outils"))
from agent import Agent, ErreurAgent  # noqa: E402
import conseil  # noqa: E402
import igph  # noqa: E402

TEXTE = {"type": "string", "minLength": 10}
NOTE = {"type": "object", "required": ["note", "raison"], "properties": {"note": {"type": "integer", "minimum": 1, "maximum": 5},
                                                                      "raison": TEXTE}}
TYPES_IDEE = ["section", "fonction", "format", "fiches", "amelioration"]

IDEATEURS = {
    # passage : (métier = consigne prompts/<métier>.md, nom) ; un seul auteur, CALLIOPE (fusion du 2026-12-29)
    "contenu": ("ideateur-contenu", "CALLIOPE"),
    "formats": ("ideateur-formats", "CALLIOPE"),
    "tendances": ("ideateur-tendances", "CALLIOPE"),
}
AUTEUR_IDEES = "Idéateur Contenu"
PREVOTANTS = {"Expert aquatique": ("expert-aquatique", "POSEIDON"), "Expert terrestre": ("expert-terrestre", "ARTEMIS"),
              "Expert plantes": ("expert-plantes", "DEMETER")}
VOTANTS = {
    "Analyste": ("analyste", "CLIO"),
    "Stratège": ("stratege", "MÉTIS"),
    "Avocat du diable": ("avocat", "MOMOS"),
    "Gardien bien-être": ("gardien", "ASCLÉPIOS"),
    "Chargé de com": ("com", "HERMÈS"),
}
SCHEMA_IDEES = {"type": "object", "required": ["idees"], "properties": {"idees": {"type": "array", "minItems": 1, "maxItems": 4, "items": {
    "type": "object", "required": ["titre", "type", "but", "public", "effort", "risque", "inedite"],
    "properties": {"titre": {"type": "string", "minLength": 3, "maxLength": 120}, "type": {"enum": TYPES_IDEE}, "but": TEXTE, "public": TEXTE, "effort": {"enum": ["petit", "moyen", "gros"]},
                   "risque": TEXTE, "inedite": {"type": "boolean"}, "sites_visites": {"type": "array", "items": {"type": "string"}},
                   "inspiration": {"type": "string"}}}}}}
SCHEMA_PREVOTE = {"type": "object", "required": ["notes"], "properties": {"notes": {"type": "array", "items": {
    "type": "object", "required": ["idee", "note"], "properties": {"idee": {"type": "string"}, "note": {"type": "integer", "minimum": 1, "maximum": 10}}}}}}
SCHEMA_OBJECTIONS = {"type": "object", "required": ["objections"], "properties": {"objections": {"type": "array", "items": {
    "type": "object", "required": ["idee", "objection"], "properties": {"idee": {"type": "string"}, "objection": TEXTE}}}}}
SCHEMA_VOTES = {"type": "object", "required": ["votes"], "properties": {"votes": {"type": "array", "items": {
    "type": "object", "required": ["idee", "regles_or", "notes"],
    "properties": {"idee": {"type": "string"}, "regles_or": {"type": "boolean"}, "regles_or_raison": {"type": "string"},
                   "notes": {"type": "object", "required": list(conseil.POIDS), "properties": {c: NOTE for c in conseil.POIDS}}}}}}}
SCHEMA_PRESIDENT = {"type": "object", "required": ["compte_rendu"], "properties": {
    "ordre_ex_aequo": {"type": "array", "items": {"type": "array", "items": {"type": "string"}}},
    "compte_rendu": {"type": "string", "minLength": 50, "maxLength": 4000}}}


def _agent(fonction, nom, schema, **k):
    return Agent(fonction, nom, schema, **k)


def _consigne_role(fonction, tache, racine=RACINE):
    """Consigne du rôle (prompts/<fonction>.md) + consigne de la tâche : un votant juge depuis son rôle."""
    f = Path(racine) / "prompts" / f"{fonction}.md"
    if not f.exists():
        f = RACINE / "prompts" / f"{fonction}.md"
    role = f.read_text(encoding="utf-8").strip() if f.exists() else ""
    return f"{role}\n\n--- Tâche de cette séance ---\n{tache}" if role else tache


def reconnaitre(ref, idees):
    """Identifiant de l'idée désignée par un agent : son identifiant, ou son titre exact (casse et espaces ignorés).
    2026-12-28 : des votants citaient le titre ; leurs votes étaient jetés sans trace. Titre porté par deux idées = None."""
    ref = " ".join(str(ref or "").split()).strip(" «»\"'").casefold()
    if any(i["id"].casefold() == ref for i in idees):
        return next(i["id"] for i in idees if i["id"].casefold() == ref)
    ids = [i["id"] for i in idees if " ".join(i["titre"].split()).strip(" «»\"'").casefold() == ref]
    return ids[0] if len(ids) == 1 else None


def seance(contexte, k=None, racine=RACINE):
    """contexte = {"stats", "pages", "idees_passees"} (préparé par script). Renvoie le procès-verbal de la séance."""
    k = {"racine": racine, **(k or {})}
    if igph.stop_actif(racine):
        return {"etat": "annulée", "raison": "STOP actif"}
    igph.greffer("conseil", "ouverture de séance", {}, racine=racine)
    pv = {"idees": [], "objections": {}, "resultats": []}
    # 1. Idées
    for passage, (fonction, nom) in IDEATEURS.items():
        try:
            r = _agent("ideateur-contenu", nom, SCHEMA_IDEES, temperature=0.8, metier=fonction).lancer(contexte, **k)
        except ErreurAgent as e:
            pv.setdefault("absents", []).append(f"{nom} : {e}")
            continue
        for i, idee in enumerate(r["sortie"]["idees"]):
            # Une idée « inédite » sans liste de sites visités n'est pas crue (preuve exigée par le plan).
            if idee["inedite"] and len(idee.get("sites_visites") or []) < 3:
                idee["inedite"] = False
            pv["idees"].append({**idee, "id": f"{fonction}-{i + 1}", "auteur": AUTEUR_IDEES})
    # 1 bis. Boîte à idées de PHÉMÉ (dossier préparé par script : outils/pheme.dossier)
    for idee in contexte.get("idees_pheme") or []:
        pv["idees"].append({**idee, "id": f"{idee['id']}-{len(pv['idees']) + 1}"})
    if len(pv["idees"]) < 3:
        return {**pv, "etat": "annulée", "raison": "trop peu d'idées"}
    # 2. Pré-vote croisé
    prevotes = []
    from agent import familles_vote, lancer_en_famille, IDENTITE_VOTE
    fam_pre = dict(zip(PREVOTANTS, familles_vote(len(PREVOTANTS), "prevote")))
    for role, (fonction, nom) in PREVOTANTS.items():
        autres = [{"id": i["id"], "titre": i["titre"], "type": i["type"], "but": i["but"]} for i in pv["idees"]
                  if role not in conseil.auteurs_de(i)]
        try:
            r = lancer_en_famille(_agent(fonction, nom, SCHEMA_PREVOTE, consigne=CONSIGNE_PREVOTE + IDENTITE_VOTE),
                                  {"idees": autres}, fam_pre[role], **k)
            for n in r["sortie"]["notes"]:
                i = reconnaitre(n["idee"], pv["idees"])
                if i:
                    prevotes.append({"votant": role, "idee": i, "note": n["note"]})
                else:
                    pv.setdefault("votes_refuses", []).append(f"{nom} (pré-vote) : idée inconnue « {str(n['idee'])[:80]} »")
        except ErreurAgent as e:
            pv.setdefault("absents", []).append(f"{nom} (pré-vote) : {e}")
    retenues = set(conseil.preconseil(pv["idees"], prevotes))
    au_vote = [i for i in pv["idees"] if i["id"] in retenues]
    # 3. Objections
    try:
        r = _agent("avocat", "MOMOS", SCHEMA_OBJECTIONS, consigne=_consigne_role("avocat", CONSIGNE_OBJECTIONS)).lancer({"idees": au_vote}, **k)
        pv["objections"] = {reconnaitre(o["idee"], au_vote) or o["idee"]: o["objection"] for o in r["sortie"]["objections"]}
    except ErreurAgent as e:
        pv.setdefault("absents", []).append(f"MOMOS (objections) : {e}")
    # 4. Votes
    votes = {i["id"]: [] for i in au_vote}
    dossier = [{**i, "objection": pv["objections"].get(i["id"])} for i in au_vote]
    fam_vote = dict(zip(VOTANTS, familles_vote(len(VOTANTS), "vote")))
    for role, (fonction, nom) in VOTANTS.items():
        # Un auteur ne reçoit même pas ses propres idées à noter (et son vote serait ignoré par le calcul).
        a_noter = [i for i in dossier if role not in conseil.auteurs_de(i)]
        if not a_noter:
            continue
        try:
            import votants
            # Chacun sa fonction : les chiffres de fréquentation vont à ceux dont c'est le métier (Analyste, Stratège).
            entree = {"idees": a_noter, "ta_memoire": votants.memoire(fonction, racine)}
            if role in ("Analyste", "Stratège"):
                entree["stats"] = contexte.get("stats")
            r = lancer_en_famille(_agent(fonction, nom, SCHEMA_VOTES, consigne=_consigne_role(fonction, CONSIGNE_VOTE.format(role=role)) + IDENTITE_VOTE),
                                  entree, fam_vote[role], **k)
            for v in r["sortie"]["votes"][:5]:
                votants.se_souvenir(fonction, f"idée {v['idee']}", "règles d'or respectées" if v.get("regles_or") else "règles d'or en cause",
                                    json.dumps(v.get("notes"), ensure_ascii=False), racine=racine)
        except ErreurAgent as e:
            pv.setdefault("absents", []).append(f"{nom} (vote) : {e}")
            continue
        for v in r["sortie"]["votes"]:
            i = reconnaitre(v["idee"], a_noter)
            if i is None:
                pv.setdefault("votes_refuses", []).append(f"{nom} : idée inconnue « {str(v['idee'])[:80]} »")
                continue
            if any(x["votant"] == role for x in votes[i]):  # la même idée notée deux fois (titre et identifiant)
                pv.setdefault("votes_refuses", []).append(f"{nom} : second vote ignoré pour {i}")
                continue
            vote = {**v, "idee": i, "votant": role}
            try:
                conseil.controler_vote(vote)
                votes[i].append(vote)
            except conseil.VoteInvalide as e:
                pv.setdefault("votes_refuses", []).append(str(e))
    # 5. Calcul par script, départage et compte rendu par ZEUS
    president = _agent("president", "ZEUS", SCHEMA_PRESIDENT)
    provisoire = conseil.classement(au_vote, votes)
    try:
        z = president.lancer({"resultats": provisoire, "objections": pv["objections"], "absents": pv.get("absents", [])}, **k)["sortie"]
    except ErreurAgent as e:
        z = {"compte_rendu": f"Compte rendu indisponible ({e}) ; résultats calculés par script.", "ordre_ex_aequo": []}
    ordres = z.get("ordre_ex_aequo") or []
    departage = lambda ids: next((o for o in ordres if set(ids) <= set(o)), ids)
    pv["resultats"] = conseil.classement(au_vote, votes, departage=departage)
    pv["compte_rendu"] = z["compte_rendu"]
    conseil.mettre_a_jour_idees(pv["resultats"], racine)
    igph.greffer("conseil", "fin de séance", {"retenues": [r["id"] for r in pv["resultats"] if r["retenue"]]}, racine=racine)
    pv["etat"] = "tenue"
    return pv


CONSIGNE_PREVOTE = """Pré-vote : note chaque idée de 1 à 10 (10 = à présenter absolument au conseil).
Critères : utile aux visiteurs, originale, réalisable avec des services gratuits, conforme aux règles d'or (fiable, sourçable,
sans piège à clics). Tu ne reçois jamais tes propres idées : note-les toutes, honnêtement, depuis ton métier."""
CONSIGNE_OBJECTIONS = """Tu es l'Avocat du diable. Pour chaque idée, écris l'objection la plus forte que tu trouves : risque pour
la fiabilité, pour les animaux, coût caché en calcul ou en quotas, faible intérêt réel, doublon avec l'existant.
Une phrase précise et vérifiable par idée ; pas d'objection de principe."""
CONSIGNE_VOTE = """Tu votes au conseil de Nacpedia en tant que {role}. Pour chaque idée :
- regles_or : false seulement si l'idée viole une règle d'or (information non sourçable, piège à clics, danger pour les
  animaux, publicité, collecte de données personnelles) ; dans ce cas regles_or_raison explique laquelle et pourquoi ;
- notes de 1 à 5 avec une phrase de justification chacune : audience (attire des visiteurs nouveaux ?), originalite
  (rare sur les autres sites NAC ?), faisabilite (réalisable avec nos outils gratuits ?), legerete (5 = très peu de calcul).
Lis l'objection de l'Avocat du diable avant de noter. Juge depuis ton rôle, sans complaisance."""
