"""Amendements de la constitution (décision du fondateur du 2026-12-13). Script sans IA pour tous les calculs.

Une IA peut proposer de changer un RÉGLAGE CHIFFRÉ listé dans config/amendements.json (Coffre-fort, valeurs d'origine
du fondateur). Garde-fous, tous par script :
  - sens STRICT (plus prudent) : libre, sans pourcentage, jusqu'à la borne « limite_stricte » ;
  - sens SOUPLE : écart par rapport à la VALEUR D'ORIGINE du fondateur (jamais dans le temps) ≤ « total » (20 %), et un
    seul amendement ne bouge la valeur actuelle que de « par_amendement » (10 %) au plus : pas de grignotage ;
  - adoption = UNANIMITÉ des IA du pouvoir législatif (l'auteur ne vote pas) + pas de veto de HADES ; un seul non = rejet ;
  - les règles écrites, les contrôles, les votes et le Coffre-fort ne sont jamais amendables (seuls les réglages listés) ;
  - essai de 14 jours : retour automatique à l'ancienne valeur si le Validateur compte plus de fiches en erreur ;
  - tout est tracé dans data/amendements.json (origine, historique, total déjà utilisé) ;
  - le commit porte « Coffre-fort: amendement <id> » (ou « amendement-retour <id> ») ; igph.py revérifie tout.

AJOUTS À LA CONSTITUTION (décision du fondateur du 2026-12-14) : même circuit (unanimité des IA législatives, veto de
HADES, essai de 14 jours), sans limite de nombre. Rien n'est jamais retiré ni changé dans le texte d'origine
(regles/regles-or.md reste protégé sans exception) : un ajout est un nouvel article, écrit dans
regles/constitution-ajouts.json. Refusé par script s'il parle de retirer, remplacer, suspendre, déroger, assouplir, ou s'il touche
à la gouvernance (votes, veto, Coffre-fort, amendements) ; refusé par le vote s'il contredit un objectif ou une règle, ou
s'il empêche une IA de bien fonctionner. Essai : retour automatique si le Validateur compte plus d'erreurs OU si le
taux d'échec des agents monte de plus de 10 points.

Utilisation :
    python outils/amendements.py proposer <réglage> <valeur> <auteur> "raison"
    python outils/amendements.py proposer-ajout <auteur> "texte de l'article" "raison"
    python outils/amendements.py voter-ia       fait voter les IA législatives (et HADES) sur chaque amendement au vote
    python outils/amendements.py fin-essais     fin des essais : garde ou retour automatique (mesure du Validateur)
    python outils/amendements.py etat
"""
import json
import sys
from datetime import date, timedelta
from fractions import Fraction
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
CONSTITUTION = "config/amendements.json"
DEMANDES = "data/amendements.json"
AJOUTS = "regles/constitution-ajouts.json"
AJOUT_MIN, AJOUT_MAX = 30, 500
HAUSSE_ECHECS_MAX = 0.10  # essai d'un ajout : hausse tolérée du taux d'échec des agents
# Un ajout ne retire, ne remplace, ne suspend rien, et ne touche ni aux votes ni aux contrôles (refus par script).
import re as _re  # noqa: E402
INTERDITS_AJOUT = _re.compile(
    r"supprim|abrog|retir|annul|remplac|n'est plus|ne s'applique|dérog|derog|exception|désactiv|desactiv|suspend|"
    r"ignor|contourn|coffre|veto|unanimit|amendement|vote|votant|n'est pas tenu|facultati|moins strict|assoupl",
    _re.I)


def _lire(chemin, defaut=None):
    try:
        return json.loads(Path(chemin).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return defaut


def constitution(racine=RACINE):
    return _lire(Path(racine) / CONSTITUTION, {"votants": {}, "veto": {}, "reglages": {}})


def _demandes(racine):
    return _lire(Path(racine) / DEMANDES, {"_lisez_moi": "Amendements proposés et votés (outils/amendements.py).",
                                            "demandes": []})


def _ecrire(chemin, valeur):
    Path(chemin).parent.mkdir(parents=True, exist_ok=True)
    Path(chemin).write_text(json.dumps(valeur, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def _nombre(v):
    if isinstance(v, Fraction):
        return v
    return Fraction(str(v)) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def verifier(reglage, actuelle, nouvelle, const):
    """Contrôle sans IA. Renvoie la liste des motifs de refus (vide = amendement recevable)."""
    r = (const.get("reglages") or {}).get(reglage)
    if not r:
        return [f"« {reglage} » n'est pas un réglage amendable (seuls : {', '.join(const.get('reglages') or {})})"]
    o, a, n = _nombre(r.get("origine")), _nombre(actuelle), _nombre(nouvelle)
    if o is None or a is None or n is None or o == 0:
        return ["valeurs non numériques"]
    motifs = []
    if r.get("entier") and n.denominator != 1:
        motifs.append("valeur entière attendue")
    if n == a:
        motifs.append("aucun changement")
    if sens_strict(r, a, n):
        lim = _nombre(r["limite_stricte"])
        if (n < lim) if r["sens_strict"] == "baisse" else (n > lim):
            motifs.append(f"au-delà de la borne stricte {r['limite_stricte']} fixée par le fondateur")
        return motifs
    # Sens souple : plafonné par rapport à l'origine du fondateur ET par amendement.
    o_ref = o
    souple = (n - o_ref) if r["sens_strict"] == "baisse" else (o_ref - n)  # > 0 = plus souple que l'origine
    if souple > Fraction(str(r["total"])) * abs(o):
        motifs.append(f"hors de la constitution d'origine : {float(souple / abs(o)):.0%} plus souple que {r['origine']} "
                      f"(au plus {r['total']:.0%})")
    if abs(n - a) > Fraction(str(r["par_amendement"])) * abs(a):
        motifs.append(f"pas trop grand : {float(abs(n - a) / abs(a)):.0%} > {r['par_amendement']:.0%} de la valeur actuelle {actuelle}")
    return motifs


def ajouts(racine=RACINE):
    return _lire(Path(racine) / AJOUTS, {"_lisez_moi": "Articles ajoutés à la Constitution par amendement (outils/amendements.py).",
                                         "ajouts": []})


def verifier_ajout(texte, racine=RACINE):
    """Contrôle sans IA d'un ajout à la Constitution. Renvoie les motifs de refus (vide = recevable)."""
    texte = str(texte or "").strip()
    motifs = []
    if not AJOUT_MIN <= len(texte) <= AJOUT_MAX:
        motifs.append(f"un article fait de {AJOUT_MIN} à {AJOUT_MAX} caractères")
    m = INTERDITS_AJOUT.search(texte)
    if m:
        motifs.append(f"« {m.group(0)} » : un ajout ne retire, ne remplace, n'assouplit rien et ne touche pas à la "
                      "gouvernance (votes, veto, Coffre-fort) (rien n'est enlevé de la Constitution d'origine)")
    if any(a["texte"].strip().lower() == texte.lower() for a in ajouts(racine)["ajouts"]):
        motifs.append("article déjà adopté")
    return motifs


def proposer_ajout(texte, auteur, raison, racine=RACINE):
    """Tout agent peut proposer un article (une idée par semaine, via PHÉMÉ) ; seules les IA législatives votent."""
    auteur = ROLE_VERS_SIEGE.get(auteur, auteur)
    texte = str(texte or "").strip()
    motifs = verifier_ajout(texte, racine)
    d = _demandes(racine)
    if any(x.get("type") == "ajout" and x["statut"] == "au vote" and x["texte"].lower() == texte.lower() for x in d["demandes"]):
        motifs.append("le même article est déjà au vote")
    if motifs:
        return {"etat": "refusé", "motifs": motifs}
    dem = {"id": f"amd-{len(d['demandes']) + 1}", "type": "ajout", "texte": texte, "auteur": auteur,
           "raison": str(raison)[:400], "le": date.today().isoformat(), "statut": "au vote", "votes": {}}
    d["demandes"].append(dem)
    _ecrire(Path(racine) / DEMANDES, d)
    return {"etat": "au vote", "id": dem["id"]}


def taux_echec_agents(racine=RACINE, n=200):
    """Part des appels d'agents en échec parmi les n derniers (etat/agents.jsonl) : « une IA fonctionne-t-elle bien ? »."""
    try:
        lignes = (Path(racine) / "etat" / "agents.jsonl").read_text(encoding="utf-8").splitlines()[-n:]
        appels = [json.loads(x) for x in lignes if x.strip()]
    except (OSError, ValueError):
        return 0.0
    return sum(1 for a in appels if not a.get("reussi")) / len(appels) if appels else 0.0


def sens_strict(r, actuelle, nouvelle):
    """Vrai si le changement va dans le sens plus prudent (baisse pour un réglage dont le sens strict est la baisse)."""
    a, n = _nombre(actuelle), _nombre(nouvelle)
    return n < a if r.get("sens_strict") == "baisse" else n > a


def total_utilise(reglage, racine=RACINE, const=None):
    """Part du plafond souple déjà utilisée (0 à 1), par rapport à l'origine du fondateur."""
    const = const or constitution(racine)
    r = const["reglages"][reglage]
    o, a = _nombre(r["origine"]), _nombre(valeur_actuelle(reglage, racine, const))
    souple = (a - o) if r["sens_strict"] == "baisse" else (o - a)
    return max(0.0, float(souple / (Fraction(str(r["total"])) * abs(o))))


def valeur_actuelle(reglage, racine=RACINE, const=None):
    r = (const or constitution(racine))["reglages"][reglage]
    return (_lire(Path(racine) / r["fichier"], {}) or {}).get(r["cle"])


# Rôles de PHÉMÉ -> nom des sièges législatifs (pour qu'un auteur ne vote jamais sa propre proposition).
ROLE_VERS_SIEGE = {"Président": "ZEUS", "Analyste": "CLIO", "Stratège": "MÉTIS", "Avocat du diable": "MOMOS",
                   "Chargé de com": "HERMÈS", "Gardien bien-être": "ASCLÉPIOS", "Idéateur Contenu": "CALLIOPE",
                   "Idéateur Formats": "THALIE", "Idéateur Tendances": "URANIE"}


def proposer(reglage, valeur, auteur, raison, racine=RACINE):
    """Tout agent peut proposer (une idée par semaine, via PHÉMÉ) ; seules les IA législatives votent."""
    const = constitution(racine)
    auteur = ROLE_VERS_SIEGE.get(auteur, auteur)
    actuelle = valeur_actuelle(reglage, racine, const) if reglage in const["reglages"] else None
    motifs = verifier(reglage, actuelle, valeur, const)
    d = _demandes(racine)
    if any(x["reglage"] == reglage and x["statut"] == "au vote" for x in d["demandes"]):
        motifs.append("un amendement est déjà au vote pour ce réglage")
    if motifs:
        return {"etat": "refusé", "motifs": motifs}
    dem = {"id": f"amd-{len(d['demandes']) + 1}", "reglage": reglage, "avant": actuelle, "valeur": valeur,
           "auteur": auteur, "raison": str(raison)[:400], "le": date.today().isoformat(), "statut": "au vote", "votes": {}}
    d["demandes"].append(dem)
    _ecrire(Path(racine) / DEMANDES, d)
    return {"etat": "au vote", "id": dem["id"]}


def electeurs(dem, const):
    """Les IA législatives sauf l'auteur (un auteur ne vote jamais pour sa propre proposition)."""
    return [v for v in const["votants"] if v != dem["auteur"]]


def resultat(dem, const):
    votes = dem["votes"]
    if any(v.get("veto") for v in votes.values()):
        return "rejeté"
    if any(not v["oui"] for n, v in votes.items() if n in const["votants"]):
        return "rejeté"
    attendus = set(electeurs(dem, const)) | set(const["veto"])
    return "adopté" if attendus <= set(votes) else "au vote"


def voter(id_dem, votant, oui, raison, veto=False, racine=RACINE):
    const = constitution(racine)
    d = _demandes(racine)
    dem = next((x for x in d["demandes"] if x["id"] == id_dem), None)
    if not dem or dem["statut"] != "au vote":
        raise ValueError(f"aucun amendement {id_dem} au vote")
    if votant not in electeurs(dem, const) and votant not in const["veto"]:
        raise ValueError(f"{votant} ne vote pas sur {id_dem} (auteur ou sans pouvoir législatif)")
    if veto and votant not in const["veto"]:
        raise ValueError("seul HADES a un droit de veto")
    dem["votes"][votant] = {"oui": bool(oui and not veto), "veto": bool(veto), "raison": str(raison)[:400],
                            "le": date.today().isoformat()}
    dem["statut"] = resultat(dem, const)
    if dem["statut"] == "adopté":
        _appliquer(dem, const, racine)
    _ecrire(Path(racine) / DEMANDES, d)
    return dem["statut"]


def _appliquer(dem, const, racine):
    """Revérifie (la valeur actuelle a pu changer) puis écrit la nouvelle valeur dans le fichier de réglages."""
    if dem.get("type") == "ajout":
        motifs = verifier_ajout(dem["texte"], racine)
        if motifs:
            dem["statut"], dem["motifs"] = "rejeté", motifs
            return
        a = ajouts(racine)
        a["ajouts"].append({"id": dem["id"], "texte": dem["texte"], "adopte_le": date.today().isoformat()})
        _ecrire(Path(racine) / AJOUTS, a)
        dem["applique_le"] = date.today().isoformat()
        dem["essai_jusqu_au"] = (date.today() + timedelta(days=int(const.get("essai_jours", 14)))).isoformat()
        dem["erreurs_avant"] = mesure_erreurs(racine)
        dem["echecs_avant"] = taux_echec_agents(racine)
        return
    r = const["reglages"][dem["reglage"]]
    chemin = Path(racine) / r["fichier"]
    cfg = _lire(chemin, {})
    motifs = verifier(dem["reglage"], cfg.get(r["cle"]), dem["valeur"], const)
    if motifs:
        dem["statut"], dem["motifs"] = "rejeté", motifs
        return
    cfg[r["cle"]] = dem["valeur"]
    _ecrire(chemin, cfg)
    dem["applique_le"] = date.today().isoformat()
    dem["essai_jusqu_au"] = (date.today() + timedelta(days=int(const.get("essai_jours", 14)))).isoformat()
    dem["erreurs_avant"] = mesure_erreurs(racine)


def mesure_erreurs(racine=RACINE):
    """Nombre de fiches refusées par le Validateur (script sans IA)."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import validateur
    resultats, _ = validateur.audit()
    return sum(1 for x in resultats if x["refusee"])


def fin_essais(jour=None, racine=RACINE, mesure=None):
    """Essais finis : l'amendement reste si le Validateur ne compte pas plus d'erreurs qu'avant, sinon retour
    automatique à l'ancienne valeur. Renvoie {id: "confirmé" | "retour"}."""
    jour = jour or date.today()
    const, d = constitution(racine), _demandes(racine)
    issues = {}
    for dem in d["demandes"]:
        if dem.get("statut") != "adopté" or not dem.get("essai_jusqu_au") or date.fromisoformat(dem["essai_jusqu_au"]) > jour:
            continue
        apres = (mesure or mesure_erreurs)(racine)
        dem.pop("essai_jusqu_au")
        dem["erreurs_apres"] = apres
        if dem.get("type") == "ajout":
            echecs = taux_echec_agents(racine)
            dem["echecs_apres"] = round(echecs, 3)
            if apres > dem.get("erreurs_avant", 0) or echecs > dem.get("echecs_avant", 0) + HAUSSE_ECHECS_MAX:
                a = ajouts(racine)
                a["ajouts"] = [x for x in a["ajouts"] if x["id"] != dem["id"]]
                _ecrire(Path(racine) / AJOUTS, a)
                dem["statut"], issues[dem["id"]] = "annulé après essai", "retour"
            else:
                dem["statut"], issues[dem["id"]] = "confirmé", "confirmé"
            continue
        if apres > dem.get("erreurs_avant", 0):
            r = const["reglages"][dem["reglage"]]
            chemin = Path(racine) / r["fichier"]
            cfg = _lire(chemin, {})
            if cfg.get(r["cle"]) == dem["valeur"]:
                cfg[r["cle"]] = dem["avant"]
                _ecrire(chemin, cfg)
            dem["statut"] = "annulé après essai"
            import votants
            votants.issue(f"amendement {dem['id']}", f"annulé après essai : erreurs {dem.get('erreurs_avant')} -> {apres}", racine=racine)
            issues[dem["id"]] = "retour"
        else:
            dem["statut"] = "confirmé"
            issues[dem["id"]] = "confirmé"
    if issues:
        _ecrire(Path(racine) / DEMANDES, d)
    return issues


def amendement_valide(id_dem, avant, apres, demandes, const, retour=False):
    """Pour igph.py (Coffre-fort) : le fichier protégé `avant` -> `apres` ne change QUE le réglage de l'amendement
    id_dem : adopté, à la valeur votée, dans les bornes de la constitution d'origine ; ou (retour) annulé après essai,
    revenu exactement à l'ancienne valeur."""
    dem = next((x for x in (demandes or {}).get("demandes", []) if x.get("id") == id_dem), None)
    if not dem or dem.get("statut") != ("annulé après essai" if retour else "adopté"):
        return False
    if dem.get("type") == "ajout":  # le fichier des ajouts : un article en plus (ou en moins après un essai raté), rien d'autre
        if not isinstance(avant, dict) or not isinstance(apres, dict):
            return False
        av, ap = list(avant.get("ajouts") or []), list(apres.get("ajouts") or [])
        if {k: v for k, v in avant.items() if k != "ajouts"} != {k: v for k, v in apres.items() if k != "ajouts"}:
            return False
        if retour:
            return [x for x in av if x.get("id") != id_dem] == ap and len(ap) == len(av) - 1
        return (ap[:-1] == av and ap and ap[-1].get("id") == id_dem and ap[-1].get("texte") == dem.get("texte")
                and not INTERDITS_AJOUT.search(dem.get("texte") or ""))
    if retour:
        r = (const.get("reglages") or {}).get(dem["reglage"])
        return bool(r) and isinstance(avant, dict) and isinstance(apres, dict) \
            and {k: v for k, v in avant.items() if k != r["cle"]} == {k: v for k, v in apres.items() if k != r["cle"]} \
            and avant.get(r["cle"]) == dem["valeur"] and apres.get(r["cle"]) == dem["avant"]
    r = (const.get("reglages") or {}).get(dem["reglage"])
    if not r or not isinstance(avant, dict) or not isinstance(apres, dict):
        return False
    autres_avant = {k: v for k, v in avant.items() if k != r["cle"]}
    autres_apres = {k: v for k, v in apres.items() if k != r["cle"]}
    return (autres_avant == autres_apres and apres.get(r["cle"]) == dem["valeur"]
            and not verifier(dem["reglage"], avant.get(r["cle"]), dem["valeur"], const))


CONSIGNE = """VOTE SUR UN AMENDEMENT. Une IA propose de changer un réglage chiffré du système (dans les bornes que le fondateur
a fixées ; un script a déjà vérifié ces bornes). Tu reçois le réglage, son sens, la valeur actuelle, la valeur proposée,
la valeur d'origine du fondateur et la raison de l'auteur. Vote `oui` seulement si le changement sert clairement le
site (qualité des fiches, fiabilité, bien-être animal) sans affaiblir la prudence ; dans le doute, vote non. Il faut
l'unanimité : ton non suffit à rejeter. `raison` : une ou deux phrases précises, depuis ton rôle."""
CONSIGNE_AJOUT = """VOTE SUR UN AJOUT À LA CONSTITUTION. Une IA propose d'ajouter un article à la Constitution (`constitution` :
objectifs du site, règles d'or et articles déjà ajoutés ; rien ne peut en être retiré). Un script a déjà vérifié que
l'article ne retire, ne remplace ni ne suspend rien. Vote `oui` seulement si les trois conditions sont remplies :
1. il sert au moins un objectif du site et n'en dessert aucun ;
2. il ne contredit aucune règle ni aucun article existant, même en partie ;
3. il n'empêche aucune IA de bien fonctionner (consigne impossible à suivre, contradictoire, qui bloque une tâche
   légitime ou qui ferait échouer les agents).
Dans le doute, vote non : il faut l'unanimité, ton non suffit à rejeter. `raison` : la condition qui décide ton vote."""


def texte_constitution(racine=RACINE, maximum=6000):
    """Constitution d'origine (regles/regles-or.md) + articles ajoutés, pour les votants."""
    try:
        base = (Path(racine) / "regles" / "regles-or.md").read_text(encoding="utf-8")
    except OSError:
        base = ""
    plus = "\n".join(f"- {a['texte']}" for a in ajouts(racine)["ajouts"])
    return (base + ("\n\n## Articles ajoutés par amendement\n" + plus if plus else ""))[:maximum]


SCHEMA = {"type": "object", "required": ["oui", "raison"], "additionalProperties": False,
          "properties": {"oui": {"type": "boolean"}, "veto": {"type": "boolean"},
                         "raison": {"type": "string", "minLength": 15, "maxLength": 400}}}


def voter_ia(k=None, racine=RACINE):
    """Fait voter les IA qui n'ont pas encore voté sur chaque amendement au vote. Renvoie {id: statut}."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from agent import Agent, ErreurAgent
    const = constitution(racine)
    issues = {}
    for dem in [x for x in _demandes(racine)["demandes"] if x["statut"] == "au vote"]:
        if dem.get("type") == "ajout":
            dossier = {"article_propose": dem["texte"], "raison": dem["raison"], "auteur": dem["auteur"],
                       "constitution": texte_constitution(racine)}
            consigne = CONSIGNE_AJOUT
        else:
            r = const["reglages"][dem["reglage"]]
            dossier = {"reglage": dem["reglage"], "sens": r.get("sens"), "actuelle": dem["avant"], "proposee": dem["valeur"],
                       "origine_du_fondateur": r["origine"], "raison": dem["raison"], "auteur": dem["auteur"]}
            consigne = CONSIGNE
        statut = "au vote"
        tous = {**{n: f for n, f in const["votants"].items() if n != dem["auteur"]}, **const["veto"]}
        from agent import familles_vote, lancer_en_famille, IDENTITE_VOTE
        import votants
        familles = dict(zip(tous, familles_vote(len(tous), dem["id"])))
        for nom, fonction in tous.items():
            if nom in dem["votes"] or statut != "au vote":
                continue
            role = "Tu es HADES : tu as un droit de veto (`veto` vrai) si le changement est dangereux." if nom in const["veto"] else f"Tu es {nom}."
            try:
                v = lancer_en_famille(Agent(fonction, nom, SCHEMA, consigne=role + "\n\n" + consigne + IDENTITE_VOTE, critique=True),
                                      {**dossier, "ta_memoire": votants.memoire(fonction, racine)}, familles[nom], **(k or {}))["sortie"]
            except ErreurAgent:
                continue
            objet = dem["texte"][:120] if dem.get("type") == "ajout" else f"{dem['reglage']} {dem['avant']} -> {dem['valeur']}"
            votants.se_souvenir(fonction, f"amendement {dem['id']}", f"{'oui' if v['oui'] else 'non'} : {objet}",
                                v["raison"], racine=racine)
            statut = voter(dem["id"], nom, v["oui"], v["raison"], veto=bool(v.get("veto")) and nom in const["veto"], racine=racine)
        issues[dem["id"]] = statut
    return issues


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    if len(argv) == 6 and argv[1] == "proposer":
        print(json.dumps(proposer(argv[2], json.loads(argv[3]), argv[4], argv[5]), ensure_ascii=False))
        return 0
    if len(argv) == 5 and argv[1] == "proposer-ajout":
        print(json.dumps(proposer_ajout(argv[3], argv[2], argv[4]), ensure_ascii=False))
        return 0
    if len(argv) == 2 and argv[1] == "voter-ia":
        print(json.dumps(voter_ia(), ensure_ascii=False, indent=1))
        return 0
    if len(argv) == 2 and argv[1] == "fin-essais":
        print(json.dumps(fin_essais(), ensure_ascii=False))
        return 0
    if len(argv) == 2 and argv[1] == "etat":
        const = constitution()
        for n, r in const["reglages"].items():
            print(f"- {n} : {valeur_actuelle(n, const=const)} (origine {r['origine']} ; plus prudent = {r['sens_strict']} "
                  f"jusqu'à {r['limite_stricte']} ; plus souple : {r['par_amendement']:.0%} par amendement, "
                  f"{r['total']:.0%} au total, {total_utilise(n, const=const):.0%} déjà utilisé)")
        for d in _demandes(RACINE)["demandes"]:
            objet = f"ajout « {d['texte'][:60]} »" if d.get("type") == "ajout" else f"{d['reglage']} {d['avant']} -> {d['valeur']}"
            print(f"  {d['id']} {objet} : {d['statut']} ({len(d['votes'])} vote(s))")
        print(f"Articles ajoutés à la Constitution : {len(ajouts()['ajouts'])}")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
