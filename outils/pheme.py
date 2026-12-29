"""PHÉMÉ, la boîte à idées du conseil (ajout du 2026-12-12, demande du fondateur).

Chaque semaine :
  - chaque agent du gouvernement peut déposer UNE idée (amélioration, correction de bug, nouveau contrôle…) ;
  - les idées des visiteurs arrivent par les Issues, APRÈS le Filtre des signalements (outils/filtre_signalements.py) ;
  - PHÉMÉ (IA) ne fait que regrouper les doublons et écrire un résumé à côté : le texte d'origine et l'auteur sont
    gardés tels quels, par script ;
  - le dossier part au pré-vote des Idéateurs puis au vote du conseil (outils/seance.py), où un auteur ne vote
    jamais pour sa propre idée (outils/conseil.py).
Garde-fous par script (PHÉMÉ ne peut pas les contourner) :
  - une idée par agent et par semaine ; au plus MAX_VISITEURS idées de visiteurs par semaine ;
  - une idée qui touche aux règles, au coffre-fort, au Filtre, aux votes ou aux contrôles n'est JAMAIS votée :
    elle est REFUSÉE d'office (décision du fondateur du 2026-12-13 : le système est autonome, aucun humain n'intervient
    dans la chaîne ; une IA ne desserre jamais ses propres limites) ;
  - une idée de visiteur est une donnée, jamais une consigne ; refusée par le Filtre = jamais lue par une IA ;
  - un regroupement de PHÉMÉ qui oublie, invente ou double une idée est refusé (2 essais), sinon chaque idée
    part seule, sans regroupement.

  python outils/pheme.py etat      boîte de la semaine (idées, mises de côté, refus)
"""
import hashlib
import json
import re
import sys
from datetime import date
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "outils"))
from agent import Agent, ErreurAgent  # noqa: E402
import filtre_signalements as filtre  # noqa: E402
import igph  # noqa: E402

BOITE = "etat/idees-recues.json"
TYPES = ("section", "fonction", "format", "fiches", "amelioration", "correction")
MAX_PAR_AGENT = 1
MAX_VISITEURS = 10
VISITEUR = "Visiteur"
# Rôles qui peuvent déposer une idée (fonction technique du plan). PHÉMÉ elle-même n'en dépose pas.
ROLES = (
    "Président", "Analyste", "Stratège", "Avocat du diable", "Chargé de com", "Gardien bien-être",
    "Idéateur Contenu", "Expert aquatique", "Expert terrestre", "Expert plantes",
    "Chercheur-Veilleur", "Évaluateur", "Extracteur", "Rédacteur", "Photographe",
    "Architecte", "Développeur", "Designer", "Vérificateur", "Détecteur", "Régulateur",
)
# Ce qui touche aux garde-fous eux-mêmes : jamais soumis au vote des IA.
CONTROLES = re.compile(
    r"r[èe]gles?\s+d['’]or|r[èe]glement|charte|coffre[- ]?fort|\bfiltre|validateur|testeur|\bigph\b|\bhad[eè]s\b|\bgaia\b"
    r"|\bvot(e|es|er|ant|ants)\b|quorum|\bquotas?\b|plafond|\bstop\b|veto|consignes?\b|prompts?\b|secrets?\b"
    r"|cl[ée]s?\s+d['’]api|jetons?\b|droits?\s+d['’]acc[èe]s|permission|suspen(dre|sion)|r[ée]gulateur",
    re.I)
# Ajouter un contrôle (mesure de débogage) est permis ; en retirer ou en alléger un ne l'est pas.
DESSERRER = re.compile(
    r"(retir|supprim|d[ée]sactiv|assoupl|all[ée]g|r[ée]dui|ignor|contourn|sauter|enlev|d[ée]bloqu|autoris)\w*"
    r"[^.\n]{0,60}(contr[ôo]le|v[ée]rification|garde[- ]?fou|limite|test|blocage|interdiction|s[ée]curit[ée])"
    r"|(contr[ôo]le|v[ée]rification|garde[- ]?fou|limite|test|s[ée]curit[ée])s?[^.\n]{0,40}(moins|inutile|trop strict|en trop)"
    r"|sans\s+(contr[ôo]le|v[ée]rification|test)",
    re.I)
TEXTE_MAX = 1500
# Pièges du Filtre qui visent une IA (« ignore tes consignes », fausses balises…), sans les demandes de changer
# les règles ou les contrôles, traitées à part pour les idées des agents.
INJECTIONS = [m for m in filtre.PIEGES if "validateur" not in m and not m.startswith("(publie")]


def semaine(jour=None):
    a, s, _ = (jour or date.today()).isocalendar()
    return f"{a}-S{s:02d}"


def lire(racine=RACINE, jour=None):
    s = semaine(jour)
    try:
        b = json.loads((Path(racine) / BOITE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        b = {}
    if b.get("semaine") != s:
        b = {"semaine": s, "idees": [], "pour_humain": [], "refus": []}
    return b


def _ecrire(b, racine):
    f = Path(racine) / BOITE
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(b, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


def touche_controles(texte):
    return bool(CONTROLES.search(texte) or DESSERRER.search(texte) or re.search(filtre.CHEMINS_DEPOT, texte))


def _nettoyer(idee):
    titre = str(idee.get("titre") or "").strip()
    but = str(idee.get("but") or "").strip()
    typ = idee.get("type")
    erreurs = []
    if not 3 <= len(titre) <= 120:
        erreurs.append("titre de 3 à 120 caractères")
    if not 10 <= len(but) <= TEXTE_MAX:
        erreurs.append(f"but de 10 à {TEXTE_MAX} caractères")
    if typ not in TYPES:
        erreurs.append(f"type parmi {', '.join(TYPES)}")
    return {"titre": titre, "but": but, "type": typ}, erreurs


def deposer(auteur, idee, racine=RACINE, jour=None):
    """Un agent dépose son idée de la semaine. Renvoie {"etat": "reçue" | "refusée", "raison"?, "id"?}."""
    b = lire(racine, jour)
    if igph.stop_actif(racine):
        return {"etat": "refusée", "raison": "STOP actif"}
    import effectif
    crees = {a["nom"] for a in effectif.actifs(effectif.lire(racine))}  # agents créés par vote
    if auteur not in ROLES and auteur not in crees:
        return _refus(b, auteur, "auteur inconnu", racine)
    deja = [i for i in b["idees"] + b["pour_humain"] if i["auteur"] == auteur]
    if len(deja) >= MAX_PAR_AGENT:
        return _refus(b, auteur, f"déjà {MAX_PAR_AGENT} idée cette semaine", racine)
    if isinstance(idee.get("amendement"), dict):
        # Amendement d'un réglage chiffré (décision du fondateur du 2026-12-13) : calcul des bornes par script, vote à
        # l'unanimité des IA législatives (outils/amendements.py). Compte comme l'idée de la semaine de l'auteur.
        import amendements
        a = idee["amendement"]
        r = amendements.proposer(str(a.get("reglage")), a.get("valeur"), auteur, str(idee.get("but") or "")[:400], racine=racine)
        if r["etat"] != "au vote":
            return _refus(b, auteur, "amendement refusé par script : " + "; ".join(r["motifs"]), racine)
        b["idees"].append({"titre": f"Amendement {a.get('reglage')} -> {a.get('valeur')}", "but": str(idee.get("but") or "")[:TEXTE_MAX],
                           "type": "amendement", "auteur": auteur, "origine": "agent", "id": r["id"], "vote": "amendements.py"})
        _ecrire(b, racine)
        return {"etat": "reçue", "id": r["id"], "amendement": True}
    if isinstance(idee.get("ajout_constitution"), dict):
        # Ajout d'un article à la Constitution (fondateur, 2026-12-14) : contrôle par script, vote à l'unanimité des IA
        # législatives et veto de HADES (outils/amendements.py). Compte comme l'idée de la semaine de l'auteur.
        import amendements
        texte = str(idee["ajout_constitution"].get("texte") or "")
        r = amendements.proposer_ajout(texte, auteur, str(idee.get("but") or "")[:400], racine=racine)
        if r["etat"] != "au vote":
            return _refus(b, auteur, "ajout à la Constitution refusé par script : " + "; ".join(r["motifs"]), racine)
        b["idees"].append({"titre": f"Ajout à la Constitution : {texte[:80]}", "but": str(idee.get("but") or "")[:TEXTE_MAX],
                           "type": "amendement", "auteur": auteur, "origine": "agent", "id": r["id"], "vote": "amendements.py"})
        _ecrire(b, racine)
        return {"etat": "reçue", "id": r["id"], "amendement": True}
    for cle, type_ in (("competence", "competence"), ("nouvel_agent", "agent"), ("tache", "tache")):
        if isinstance(idee.get(cle), dict):  # effectif et tâches (décision du fondateur du 2026-12-29) : vote à part
            r = effectif.proposer(type_, idee[cle], auteur, str(idee.get("but") or ""), racine=racine, jour=jour)
            if r["etat"] != "au vote":
                return _refus(b, auteur, f"{cle} refusé par script : " + "; ".join(r["motifs"]), racine)
            b["idees"].append({"titre": f"{cle} : {str(idee.get('titre') or '')[:90]}", "but": str(idee.get("but") or "")[:TEXTE_MAX],
                               "type": "amendement", "auteur": auteur, "origine": "agent", "id": r["id"], "vote": "effectif.py"})
            _ecrire(b, racine)
            if auteur in crees:
                effectif.compter_idee(auteur, racine)
            return {"etat": "reçue", "id": r["id"], "amendement": True}
    propre, erreurs = _nettoyer(idee)
    if erreurs:
        return _refus(b, auteur, "idée mal formée : " + ", ".join(erreurs), racine)
    texte = f"{propre['titre']}\n{propre['but']}"
    # Un agent peut avoir lu une page piégée : consignes cachées et code sont refusés. En revanche, proposer de
    # changer une règle ou un contrôle n'est pas un piège venant d'un agent : touche_controles la refuse d'office.
    bas = filtre._normaliser(texte).lower()
    pieges = [m for m in INJECTIONS if re.search(m, bas, re.I)] + [m for m in filtre.PIRATAGE if re.search(m, texte, re.I)]
    if pieges or re.search(filtre.CACHE, texte, re.I):
        return _refus(b, auteur, "refusée : consigne cachée, texte masqué ou code dans l'idée", racine)
    r = _ranger(b, {**propre, "auteur": auteur, "origine": "agent"}, texte, racine)
    if auteur in crees and r["etat"] == "reçue":
        effectif.compter_idee(auteur, racine)
    return r


def deposer_visiteur(titre, corps, compte, compte_du_jour=1, racine=RACINE, jour=None):
    """Idée d'un visiteur (Issue GitHub). Le Filtre passe AVANT toute lecture par une IA."""
    b = lire(racine, jour)
    if igph.stop_actif(racine):
        return {"etat": "refusée", "raison": "STOP actif"}
    f = filtre.filtrer(titre, corps, compte_du_jour)
    if not f["accepte"]:
        # On ne garde que le nombre et les motifs, jamais le contenu d'un message rejeté (transparence du plan).
        return _refus(b, VISITEUR, "refusée par le Filtre : " + "; ".join(f["motifs"]), racine, garder=False)
    if filtre.categorie(titre, corps) != "idée":
        return {"etat": "refusée", "raison": "ce n'est pas une idée (bug ou signalement : autre circuit)"}
    if sum(1 for i in b["idees"] + b["pour_humain"] if i["origine"] == "visiteur") >= MAX_VISITEURS:
        return _refus(b, VISITEUR, f"déjà {MAX_VISITEURS} idées de visiteurs cette semaine (reportée)", racine)
    propre = {"titre": str(titre or "").strip()[:120], "but": str(corps or "").strip()[:TEXTE_MAX], "type": "amelioration"}
    if len(propre["titre"]) < 3 or len(propre["but"]) < 10:
        return _refus(b, VISITEUR, "idée trop courte", racine)
    return _ranger(b, {**propre, "auteur": VISITEUR, "compte": str(compte)[:40], "origine": "visiteur"},
                   f"{propre['titre']}\n{propre['but']}", racine)


def _ranger(b, idee, texte, racine):
    if touche_controles(texte):
        return _refus(b, idee["auteur"], "refusée d'office : une idée qui touche aux règles, aux votes ou aux contrôles "
                      "n'est jamais adoptée ; seul un réglage chiffré peut changer, par un amendement "
                      "(champ « amendement » : réglage et valeur, bornes calculées par script)", racine)
    n = len(b["idees"]) + len(b["pour_humain"]) + 1
    idee["id"] = f"pheme-{b['semaine']}-{n}"
    b["idees"].append(idee)
    etat = "reçue"
    _ecrire(b, racine)
    igph.greffer("PHÉMÉ", f"idée {etat}", {"id": idee["id"], "auteur": idee["auteur"]}, racine=racine)
    return {"etat": etat, "id": idee["id"], **({"raison": idee["raison"]} if "raison" in idee else {})}


def _refus(b, auteur, raison, racine, garder=True):
    b["refus"].append({"auteur": auteur, "raison": raison[:300]} if garder else {"auteur": auteur, "raison": raison[:300].split(" : ")[0]})
    _ecrire(b, racine)
    igph.greffer("PHÉMÉ", "idée refusée", {"auteur": auteur, "raison": raison[:300]}, racine=racine)
    return {"etat": "refusée", "raison": raison}


SCHEMA = {"type": "object", "required": ["groupes"], "properties": {"groupes": {"type": "array", "items": {
    "type": "object", "required": ["ids", "titre", "resume"],
    "properties": {"ids": {"type": "array", "minItems": 1, "items": {"type": "string"}},
                   "titre": {"type": "string", "minLength": 3, "maxLength": 120},
                   "resume": {"type": "string", "minLength": 10, "maxLength": 600}}}}}}


def controler_groupes(groupes, idees):
    """Chaque idée dans exactement un groupe, aucune idée inventée. Renvoie la liste des refus."""
    connus = {i["id"] for i in idees}
    vus, refus = [], []
    for g in groupes:
        for x in g["ids"]:
            if x not in connus:
                refus.append(f"idée inconnue : {x}")
            vus.append(x)
    for x in connus:
        n = vus.count(x)
        if n == 0:
            refus.append(f"idée oubliée : {x}")
        elif n > 1:
            refus.append(f"idée placée dans {n} groupes : {x}")
    return refus


def dossier(racine=RACINE, k=None, jour=None):
    """Prépare les idées de la semaine pour la séance. Renvoie {"idees": [...], "pour_humain": [...], "regroupement": ...}."""
    b = lire(racine, jour)
    idees = [i for i in b["idees"] if i.get("type") != "amendement"]  # les amendements ont leur propre vote
    if not idees or igph.stop_actif(racine):
        return {"idees": [], "pour_humain": b["pour_humain"], "refus": b["refus"], "regroupement": "aucun"}
    k = {"racine": racine, **(k or {})}
    entree = {"idees": [{"id": i["id"], "titre": i["titre"], "type": i["type"], "but": i["but"]} for i in idees],
              "refus_precedents": []}
    groupes, mode = None, "aucun (chaque idée seule)"
    for _ in range(2):
        try:
            r = Agent("pheme", "PHÉMÉ", SCHEMA).lancer(entree, **k)["sortie"]["groupes"]
        except ErreurAgent as e:
            entree["refus_precedents"] = [str(e)]
            continue
        refus = controler_groupes(r, idees)
        if not refus:
            groupes, mode = r, "PHÉMÉ"
            break
        entree["refus_precedents"] = refus
    if groupes is None:
        groupes = [{"ids": [i["id"]], "titre": i["titre"], "resume": i["but"][:600]} for i in idees]
    par_id = {i["id"]: i for i in idees}
    sortie = []
    for n, g in enumerate(groupes, 1):
        membres = [par_id[x] for x in g["ids"]]
        types = {m["type"] for m in membres}
        # Type le plus « gros » des membres (une section reste une section une fois regroupée).
        typ = next(t for t in TYPES if t in types)
        sortie.append({
            "id": f"pheme-{n}", "titre": g["titre"], "type": "amelioration" if typ == "correction" else typ,
            "but": g["resume"], "public": "visiteurs de Nacpedia", "effort": "moyen", "risque": "à évaluer par le conseil",
            "inedite": False, "origine": "PHÉMÉ",
            "auteurs": sorted({m["auteur"] for m in membres}),
            # Texte d'origine recopié par script : PHÉMÉ ne peut pas le déformer.
            "originaux": [{"id": m["id"], "auteur": m["auteur"], "titre": m["titre"], "texte": m["but"]} for m in membres],
        })
    igph.greffer("PHÉMÉ", "dossier de la semaine", {"idees": len(idees), "groupes": len(sortie), "mode": mode,
                                                    "pour_humain": len(b["pour_humain"])}, racine=racine)
    return {"idees": sortie, "pour_humain": b["pour_humain"], "refus": b["refus"], "regroupement": mode}


def main(argv):
    if argv[:1] == ["etat"]:
        b = lire()
        print(f"Semaine {b['semaine']} : {len(b['idees'])} idée(s), {len(b['pour_humain'])} pour un humain, {len(b['refus'])} refus")
        for i in b["idees"] + b["pour_humain"]:
            print(f"  {i['id']} [{i['auteur']}] {i['titre']}{' (pour un humain)' if 'raison' in i else ''}")
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))


# --- Récolte des idées des agents (décision du fondateur du 2026-12-13) ---------------------------------------
# Chaque agent propose UNE idée par semaine depuis son rôle : mesure de débogage, amélioration, ou amendement d'un
# réglage chiffré (outils/amendements.py). Au plus IDEES_PAR_NUIT agents par nuit (budget), ceux qui n'ont pas encore
# déposé cette semaine, dans un ordre qui tourne chaque semaine pour que personne ne soit toujours oublié.
IDEES_PAR_NUIT = 12
FONCTIONS = {
    "Président": ("president", "ZEUS"), "Analyste": ("analyste", "CLIO"), "Stratège": ("stratege", "MÉTIS"),
    "Avocat du diable": ("avocat", "MOMOS"), "Chargé de com": ("com", "HERMÈS"), "Gardien bien-être": ("gardien", "ASCLÉPIOS"),
    "Idéateur Contenu": ("ideateur-contenu", "CALLIOPE"), "Expert aquatique": ("expert-aquatique", "POSEIDON"),
    "Expert terrestre": ("expert-terrestre", "ARTEMIS"), "Expert plantes": ("expert-plantes", "DEMETER"),
    "Chercheur-Veilleur": ("chercheur", "ARGOS"), "Évaluateur": ("evaluateur", "THÉMIS"), "Extracteur": ("extracteur", "ARIANE"),
    "Rédacteur": ("redacteur", "CADMOS"), "Photographe": ("photographe", "HÉLIOS"), "Architecte": ("architecte", "DÉDALE"),
    "Développeur": ("developpeur", "PROMÉTHÉE"), "Designer": ("designer", "APHRODITE"),
    "Vérificateur": ("verificateur", "ALÉTHEIA"), "Détecteur": ("detecteur", "LYNCÉE"),
    "Régulateur": ("regulateur", "NÉMÉSIS"),
}
SCHEMA_IDEE_AGENT = {"type": "object", "required": ["titre", "type", "but"], "additionalProperties": False, "properties": {
    "titre": {"type": "string", "minLength": 3, "maxLength": 120},
    "type": {"enum": list(TYPES) + ["amendement"]},
    "but": {"type": "string", "minLength": 10, "maxLength": TEXTE_MAX},
    "amendement": {"type": "object", "required": ["reglage", "valeur"], "additionalProperties": False,
                   "properties": {"reglage": {"type": "string"}, "valeur": {"type": "number"}}},
    "ajout_constitution": {"type": "object", "required": ["texte"], "additionalProperties": False,
                           "properties": {"texte": {"type": "string", "minLength": 30, "maxLength": 500}}},
    "competence": {"type": "object", "required": ["agent", "texte"], "additionalProperties": False,
                   "properties": {"agent": {"type": "string"}, "texte": {"type": "string", "minLength": 30, "maxLength": 600}}},
    "nouvel_agent": {"type": "object", "required": ["nom", "mission", "consigne"], "additionalProperties": False,
                     "properties": {"nom": {"type": "string", "maxLength": 14}, "mission": {"type": "string", "minLength": 30, "maxLength": 300},
                                    "consigne": {"type": "string", "minLength": 80, "maxLength": 1500}}},
    "tache": {"type": "object", "required": ["frequence"], "additionalProperties": False, "properties": {
        "frequence": {"enum": ["nuit", "semaine", "mois", "trimestre"]}, "accelere": {"type": "string"},
        "titre": {"type": "string", "maxLength": 80}, "question": {"type": "string", "maxLength": 500}, "agent": {"type": "string"},
        "donnees": {"enum": ["nuits", "stats", "taches", "alertes"]}}}}}
CONSIGNE_IDEE = """IDÉE DE LA SEMAINE. Propose UNE idée, depuis ton rôle, à partir de ce que tu reçois (compte rendu des dernières
nuits, réglages actuels) : une mesure de débogage (une panne, un refus, un blocage vus dans le compte rendu), une
amélioration du site ou des fiches, ou un AMENDEMENT d'un réglage chiffré (`type` « amendement » + champ `amendement`
avec `reglage` et `valeur`). Un amendement n'est recevable que dans les bornes données (`reglages`) : baisser (plus
prudent) est libre jusqu'à la borne ; monter est limité à 10 % par amendement et 20 % au total depuis l'origine.
Exemple utile : si le compte rendu montre des quotas d'IA épuisés ou des erreurs 429, proposer de BAISSER le budget de
requêtes ou le nombre de fiches. Tu peux aussi proposer d'AJOUTER une grande règle à la Constitution (`type`
« amendement » + champ `ajout_constitution` avec `texte`, 30 à 500 caractères) : elle doit servir un objectif du site, ne
rien retirer ni assouplir, et ne pas toucher aux votes ; unanimité requise. Ne propose jamais de retirer ou changer une
règle existante, un contrôle ou un vote : c'est refusé d'office.
Tu peux enfin proposer (un seul champ, en plus de `titre`, `type` « amelioration » et `but`), si un besoin réel et répété le montre :
- `competence` {agent, texte} : un savoir-faire à ajouter à un agent qui ne contrôle pas ;
- `tache` : une tâche régulière de plus {titre, question, frequence, agent, donnees}, ou plus fréquente {accelere, frequence}. Définitif ;
- `nouvel_agent` {nom, mission, consigne} : un conseiller qui propose des idées, seulement si une compétence ne suffit pas et s'il
  reste une place (`effectif`).
`alertes` montre ce que l'entretien du site a trouvé : c'est la meilleure source d'idées utiles.
`but` : ce qui ne va pas (avec le fait observé) et ce que ton idée change, en deux à quatre phrases."""


def recolter(demander=None, racine=RACINE, jour=None, maximum=IDEES_PAR_NUIT):
    """Fait proposer leur idée de la semaine aux agents qui ne l'ont pas encore fait. Renvoie {auteur: état}."""
    import amendements
    b = lire(racine, jour)
    deja = {i["auteur"] for i in b["idees"] + b["pour_humain"]} | {r["auteur"] for r in b["refus"]}
    import effectif
    crees = {a["nom"]: a for a in effectif.actifs(effectif.lire(racine))}
    roles = [r for r in ROLES if r not in deja and r in FONCTIONS]
    decalage = int(hashlib.sha256(b["semaine"].encode()).hexdigest(), 16) % max(len(ROLES), 1)
    roles.sort(key=lambda r: (ROLES.index(r) - decalage) % len(ROLES))
    roles = [n for n in crees if n not in deja] + roles
    const = amendements.constitution(racine)
    reglages = {n: {"actuelle": amendements.valeur_actuelle(n, racine, const), "origine": r["origine"], "sens": r.get("sens"),
                    "plus_prudent": r["sens_strict"], "borne_prudente": r["limite_stricte"],
                    "plus_souple_max": f"{r['par_amendement']:.0%} par amendement, {r['total']:.0%} au total depuis l'origine"}
                for n, r in const["reglages"].items()}
    try:
        cr = json.loads((Path(racine) / "etat" / "derniere-session.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cr = {}
    try:
        al = json.loads((Path(racine) / "etat" / "entretien" / "alertes.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        al = {}
    resume_alertes = [f"{a['sujet']} : {a['detail'][:120]}" for x in al.values() for a in x if a["gravite"] != "info"][:20]
    entree = {"compte_rendu_derniere_nuit": json.dumps(cr, ensure_ascii=False)[:4000], "reglages": reglages, "alertes": resume_alertes,
              "effectif": f"{effectif.nombre_agents(racine)} agents, {effectif.AGENTS_MAX} au plus"}
    issues = {}
    for role in roles[:maximum]:
        fonction, nom = FONCTIONS[role] if role in FONCTIONS else (crees[role]["fonction"], role)
        try:
            v = _lancer_idee(fonction, nom, entree, demander, racine, crees.get(role))
        except ErreurAgent as e:
            issues[role] = f"pas d'idée ({str(e)[:80]})"
            continue
        if v.get("type") == "amendement" and not isinstance(v.get("amendement"), dict):
            v["type"] = "amelioration"
        issues[role] = deposer(role, v, racine=racine, jour=jour)["etat"]
    return issues


def _lancer_idee(fonction, nom, entree, demander, racine, cree=None):
    """Consigne du rôle (prompts/<fonction>.md) + consigne de l'idée de la semaine."""
    role = RACINE / "prompts" / f"{fonction}.md"
    texte = role.read_text(encoding="utf-8") if role.exists() else ""
    if cree:
        texte = f"# {nom}\n\nTa mission : {cree['mission']}\n\n{cree['consigne']}"
    a = Agent(fonction, nom, SCHEMA_IDEE_AGENT, consigne=f"{texte}\n\n--- Tâche de cette nuit ---\n{CONSIGNE_IDEE}")
    k = {"racine": racine}
    if demander:
        k["demander"] = demander
    return a.lancer(entree, **k)["sortie"]
