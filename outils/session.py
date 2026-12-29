"""Le chef d'orchestre des sessions de nuit (étape 10, PLAN.md section 1 bis « Répartition du travail sur la semaine »).

Une session par nuit : il lit le jour, lance les tâches prévues pour ce jour-là, et s'arrête proprement.
Garde-fous (tous par script, réglés par un humain dans config/session.json, fichier du Coffre-fort) :
  - BUDGET de requêtes d'IA par nuit (« budget_requetes ») : au-delà, plus aucun agent n'est appelé ; la tâche en
    cours s'arrête sans rien publier et reprend la nuit suivante. C'est en plus des marges de l'Aiguilleur
    (outils/moteur.py : 70 % par jour, 50 % sur 7 jours) ;
  - le compteur de quotas de l'Aiguilleur (cache/quotas.json) est gardé d'une nuit à l'autre dans etat/quotas.json
    (branche travail), sinon le plafond sur 7 jours repartirait de zéro à chaque lancement GitHub ;
  - mode « a_blanc » : tout tourne, mais rien n'est publié (brouillons et comptes rendus dans etat/ seulement) ;
  - STOP actif = rien ne démarre ; GAIA/HADES et la chaîne du code ne tournent que si config/session.json les active ;
  - durée maximale de la session (« minutes_max », 90 par défaut) : aucune nouvelle tâche après.
Le compte rendu de la nuit est écrit dans etat/derniere-session.json (lu par CERBÈRE et par le rapport).

  python outils/session.py nuit [--jour lundi|…|dimanche] [--a-blanc]
  python outils/session.py etat
"""
import json
import shutil
import sys
import time
import traceback
from datetime import date, datetime, timezone
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "outils"))
import igph  # noqa: E402
import moteur  # noqa: E402

CONFIG = "config/session.json"
SESSION = "etat/derniere-session.json"
QUOTAS_ETAT = "etat/quotas.json"
HISTORIQUE = "etat/sessions.jsonl"
DOSSIER = "etat/session"
JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
DEFAUT = {"mode": "a_blanc", "budget_requetes": 40, "minutes_max": 90, "fiches_par_semaine": 2,
          "gaia": False, "chaine_code": False, "fiches_a_ecrire": []}


class BudgetEpuise(moteur.AucunMoteur):
    pass


def config(racine=RACINE):
    try:
        c = json.loads((Path(racine) / CONFIG).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        c = {}
    return {**DEFAUT, **{k: v for k, v in c.items() if not k.startswith("_")}}


def _lire(racine, chemin, defaut=None):
    try:
        return json.loads((Path(racine) / chemin).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return defaut


def _ecrire(racine, chemin, valeur):
    f = Path(racine) / chemin
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(valeur, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


class Compteur:
    """Enveloppe de l'Aiguilleur : compte les requêtes de la nuit et refuse au-delà du budget."""

    def __init__(self, budget, demander=None):
        self.budget, self.requetes, self.jetons = budget, 0, 0
        self._demander = demander or moteur.demander
        # 2026-12-14 (essai n°12) : l'agent doit savoir qu'il parle aux VRAIS moteurs à travers ce compteur, sinon il ne
        # découpe pas en paquets (ÉCHO avait envoyé ~9 200 jetons d'un bloc, refusés par Groq) ni ne signale les pannes.
        self.vrai_moteur = demander is None or demander is moteur.demander

    def __call__(self, messages, **k):
        if self.requetes >= self.budget:
            raise BudgetEpuise(f"budget de la nuit atteint ({self.budget} requêtes)")
        self.requetes += 1
        r = self._demander(messages, **k)
        self.jetons += r.get("jetons") or 0
        return r


def premier_du_mois(jour, jour_semaine):
    return jour.weekday() == jour_semaine and jour.day <= 7


# --- Tâches de chaque jour (chacune reçoit le contexte ; elle écrit ses résultats dans etat/) ---------------------

def t_constat(ctx):
    import decideurs
    stats = _lire(ctx["racine"], "etat/stats/derniere.json")
    if not stats:
        return "rien à faire : pas encore de statistiques (flux « Stats de la semaine »)"
    c, refus = decideurs.constat(stats, racine=ctx["racine"], demander=ctx["demander"])
    _ecrire(ctx["racine"], f"{DOSSIER}/constat.json", {"date": ctx["date"], "constat": c, "refus": refus})
    return "constat de CLIO écrit" if c else f"constat refusé : {'; '.join(refus[:3])}"


def t_idees(ctx):
    """Idée de la semaine des agents (débogage, amélioration, amendement) : quelques agents par nuit, lundi et mardi."""
    import pheme
    r = pheme.recolter(demander=ctx["demander"], racine=ctx["racine"])
    if not r:
        return "tous les agents ont déjà proposé leur idée cette semaine"
    return "; ".join(f"{a} : {e}" for a, e in r.items())


def t_coherence(ctx):
    """Session de cohérence des propos (décision du fondateur du 2026-12-13) : contradictions entre fiches, dans une
    fiche, ou entre les pages du site et les règles ; examinées par LYNCÉE, confirmées par citation."""
    import coherence
    cas = coherence.candidats(ctx["racine"])
    if not cas:
        return "aucune contradiction possible repérée par le script"
    b = coherence.examiner(cas, demander=ctx["demander"], racine=ctx["racine"])
    idee = coherence.deposer_idee(b, racine=ctx["racine"])
    return (f"{len(cas)} cas repérés, {b['examines']} examinés par LYNCÉE, {len(b['confirmes'])} contradiction(s) "
            f"confirmée(s), {b['ecartes']} écartée(s)" + (f" ; idée de correction : {idee}" if idee else ""))


def t_pheme(ctx):
    import pheme
    d = pheme.dossier(racine=ctx["racine"], k={"demander": ctx["demander"]})
    _ecrire(ctx["racine"], f"{DOSSIER}/pheme.json", {"date": ctx["date"], **d})
    return f"PHÉMÉ : {len(d['idees'])} idée(s) pour le conseil, {len(d.get('refus', []))} refusée(s)"


def t_gaia(ctx):
    if not ctx["config"].get("gaia"):
        return "désactivé (config/session.json)"
    import gaia
    # Tant que gaia.ACTIF est faux (fichier du Coffre-fort), la séance n'est qu'un essai à blanc : rien n'est appliqué.
    a_blanc = not gaia.ACTIF or ctx["config"]["mode"] == "a_blanc"
    contexte = {"commun": {"stats": _lire(ctx["racine"], "etat/stats/derniere.json", {})}}
    r = gaia.seance_mensuelle(contexte, k={"demander": ctx["demander"]}, racine=ctx["racine"], a_blanc=a_blanc)
    _ecrire(ctx["racine"], f"{DOSSIER}/gaia.json", {"date": ctx["date"], "a_blanc": a_blanc, "resultat": r})
    return f"séance du Conseil GAIA {'à blanc' if a_blanc else 'réelle'} : {r.get('etat', 'tenue')}"


def _fiches_possibles(ctx):
    """Espèces de la liste encore à écrire : (déjà commencées ou refusées à retenter, jamais essayées)."""
    # Une fiche « en attente » (vote du Sénat sans quorum ni quota, 2026-12-14) n'est pas faite : elle est reprise.
    # Une fiche refusée est retentée ESSAIS_MAX fois, en ne refaisant que les champs refusés (2026-12-29).
    import chaine_fiche
    import tri
    faites, commencees = set(), set()
    for b in (Path(ctx["racine"]) / "etat" / "brouillons").glob("*.json"):
        try:
            r = json.loads(b.read_text(encoding="utf-8"))
            if r.get("etat") == "attente" or chaine_fiche.a_retenter(r):
                if r.get("etat") == "attente" or r.get("essais"):
                    commencees.add(b.stem)
                continue
        except (OSError, ValueError):
            pass
        faites.add(b.stem)
    import validateur
    registre, jour = tri.charger(ctx["racine"]), str(ctx.get("date") or date.today().isoformat())[:10]
    voulues = {validateur.slug(f["nom"]): f for f in (_lire(ctx["racine"], "etat/file-especes.json", {}) or {}).get("especes", [])}
    voulues = {**{validateur.slug(f["nom"]): f for f in ctx["config"].get("fiches_a_ecrire") or []}, **voulues}  # celles du fondateur d'abord
    reste = [f for s, f in voulues.items() if s not in faites]
    return ([f for f in reste if validateur.slug(f["nom"]) in commencees],
            [f for f in reste if validateur.slug(f["nom"]) not in commencees and not tri.refusee(registre, f["nom"], jour)])


def _fiche_suivante(ctx):
    commencees, nouvelles = _fiches_possibles(ctx)
    return next(iter(commencees + nouvelles), None)


def _plafond(ctx):
    """Fiches permises cette semaine : le réglage, plus les exceptions écrites par le fondateur (config/session.json)."""
    a, s, _ = date.fromisoformat(ctx["date"][:10]).isocalendar()
    # Une exception = au plus 2 de plus, puis une décision écrite par essai (5 au plus, sauf « phase_deboguage »).
    exc = (ctx["config"].get("exceptions_semaine") or {}).get(f"{a}-W{s:02d}") or {}
    permis = 2 + len([d for d in exc.get("decisions_supplementaires") or [] if str(d).strip()])
    if not str(exc.get("phase_deboguage") or "").strip():
        permis = min(permis, 5)
    return ctx["config"]["fiches_par_semaine"] + min(int(exc.get("en_plus", 0)), permis)


def t_taches(ctx):
    import taches
    return taches.nuit(ctx)


def t_forge(ctx):
    import forge
    return forge.nuit(ctx)


def t_fiche(ctx):
    semaine = date.fromisoformat(ctx["date"][:10]).isocalendar()[:2]
    fait = [x for x in (_lire(ctx["racine"], f"{DOSSIER}/fiches.json", []) or []) if tuple(x["semaine"]) == tuple(semaine)]
    plafond = _plafond(ctx)
    if len(fait) >= plafond:
        return f"rien à faire : {len(fait)} fiche(s) déjà tentée(s) cette semaine (plafond de rodage)"
    commencees, nouvelles = _fiches_possibles(ctx)
    f, notes = (commencees[0], []) if commencees else (None, [])
    if not f and nouvelles:  # tri par script avant toute requête d'IA (outils/tri.py)
        import tri
        f, notes = tri.choisir(nouvelles, ctx["date"][:10], ctx["racine"])
    if not f:
        return "rien à faire : " + ("aucune espèce ne passe le tri : " + " ; ".join(notes) if notes
                                    else "aucune espèce en attente (config/session.json, « fiches_a_ecrire »)")
    import chaine_fiche
    modele_dir = Path(ctx["racine"]) / "data" / "especes" / f["fichier"]
    modele = json.loads(next(p for p in sorted(modele_dir.glob("*.json")) if not p.name.startswith("_")).read_text(encoding="utf-8"))
    r = chaine_fiche.lancer(f["nom"], f["fichier"], modele, outils={"demander": ctx["demander"]}, racine=ctx["racine"])
    historique = _lire(ctx["racine"], f"{DOSSIER}/fiches.json", []) or []
    historique.append({"semaine": list(semaine), "nom": f["nom"], "etat": r["etat"], "etape": r.get("etape")})
    _ecrire(ctx["racine"], f"{DOSSIER}/fiches.json", historique)
    idee = deposer_manques(ctx["racine"]) if (r.get("etapes") or {}).get("manques") else None
    return f"{f['nom']} : {r['etat']} ({r.get('etape')})" + (f" ; informations manquantes → idée pour le conseil : {idee}" if idee else "")


def deposer_manques(racine):
    """Décision du fondateur du 2026-12-13 : les informations non publiées faute de 3 sources (etat/infos-manquantes.json)
    deviennent une idée d'ARGOS (Chercheur-Veilleur) dans la boîte de PHÉMÉ ; le conseil la vote et, si elle est
    retenue, MÉTIS la met au planning. Une idée par semaine au plus (règle de PHÉMÉ) : elle reprend tout le registre."""
    import pheme
    reg = (_lire(racine, "etat/infos-manquantes.json", {}) or {}).get("fiches", {})
    if not reg:
        return None
    champs = {}
    for v in reg.values():
        for m in v["manques"]:
            champs[m["champ"]] = champs.get(m["champ"], 0) + 1
    liste = ", ".join(f"{c} ({n} fiche(s))" for c, n in sorted(champs.items(), key=lambda x: -x[1])[:8])
    r = pheme.deposer("Chercheur-Veilleur", {
        "type": "amelioration",
        "titre": f"Trouver de nouveaux sites sérieux pour compléter {len(reg)} fiche(s)",
        "but": (f"Des informations ne sont pas publiées (« Non précisé ») faute de 3 organismes indépendants : {liste}. "
                "Chercher des sites sérieux, lisibles par nos robots, qui les donnent, demander leur admission comme "
                "sources, puis relancer ces fiches pour les compléter.")[:pheme.TEXTE_MAX]}, racine=racine)
    return r.get("etat") + (f" ({r['raison']})" if r.get("raison") else "")


def t_code(ctx):
    if not ctx["config"].get("chaine_code"):
        return "désactivé (config/session.json)"
    import chaine_code
    if not hasattr(chaine_code, "nuit"):
        return "outils/chaine_code.py ne propose pas encore de tâche de nuit"
    return chaine_code.nuit(racine=ctx["racine"], k={"demander": ctx["demander"]})


def t_conseil(ctx):
    import seance
    import decideurs
    racine = ctx["racine"]
    stats = _lire(racine, "etat/stats/derniere.json", {}) or {}
    pheme = _lire(racine, f"{DOSSIER}/pheme.json", {}) or {}
    pv = seance.seance({"stats": stats, "pages": [], "idees_pheme": pheme.get("idees", [])},
                       k={"demander": ctx["demander"]}, racine=racine)
    _ecrire(racine, f"{DOSSIER}/conseil.json", {"date": ctx["date"], **pv})
    if pv.get("etat") != "tenue":
        return f"séance {pv.get('etat')} : {pv.get('raison')}"
    d = decideurs.decider(stats, pv["resultats"], pv["idees"], racine=racine, demander=ctx["demander"]) if stats else {}
    _ecrire(racine, f"{DOSSIER}/actions.json", {"date": ctx["date"], **d})
    retenues = [r["id"] for r in pv["resultats"] if r["retenue"]]
    return f"séance tenue : {len(retenues)} idée(s) retenue(s)"


def t_effectif(ctx):
    """Votes sur les compétences, les tâches et les agents ; fin des essais (les amendements ont leur flux : vote-sources.yml)."""
    import effectif
    return effectif.seance_effectif({"demander": ctx["demander"]}, ctx["racine"], date.fromisoformat(ctx["date"][:10]))


def t_com(ctx):
    import com
    faits = com.faits_publies(racine=ctx["racine"], stats=_lire(ctx["racine"], "etat/stats/derniere.json"))
    sortie = []
    for type_, nom in (("readme", "README"), ("release", "note de version (Release)")):
        b, refus = com.preparer(type_, faits, racine=ctx["racine"], demander=ctx["demander"])
        sortie.append(f"{nom} préparé par HERMÈS" if b else f"{nom} : {'; '.join(refus[:2])}")
    return " ; ".join(sortie) + " (envoi sur GitHub par outils/envoi_com.py, après revérification)"


def t_publier(ctx):
    if ctx["config"]["mode"] == "a_blanc":
        return "mode à blanc : rien n'est publié"
    import iris
    import reverification
    arret = reverification.publications_arretees(ctx["racine"])
    if arret:
        return f"publications arrêtées : {arret}"
    semaine = date.fromisoformat(ctx["date"][:10]).isocalendar()[:2]
    publiees = _lire(ctx["racine"], f"{DOSSIER}/publiees.json", []) or []
    deja = sum(1 for p in publiees if tuple(p["semaine"]) == tuple(semaine))
    reste = _plafond(ctx) - deja
    if reste <= 0:
        return "plafond de la semaine atteint"
    r = iris.publier(racine=ctx["racine"], maximum=reste, envoyer=ctx.get("envoyer", True))
    publiees += [{"semaine": list(semaine), "espece": x["espece"]} for x in r if x["etat"] == "publié"]
    _ecrire(ctx["racine"], f"{DOSSIER}/publiees.json", publiees)
    return "; ".join(f"{x['espece']} : {x['etat']}" + (f" ({'; '.join(x['raisons'][:2])})" if x["raisons"] else "") for x in r) \
        or "aucun brouillon prêt à publier"


def t_retour(ctx):
    import retour
    d = retour.examiner(date.fromisoformat(ctx["date"][:10]), k={"demander": ctx["demander"]}, racine=ctx["racine"])
    if d:
        _ecrire(ctx["racine"], f"{DOSSIER}/retours.json", {"date": ctx["date"], "decisions": d})
    return "; ".join(f"{x['nom'] or x['agent']} : {x['decision'][:120]}" for x in d) or "aucun agent suspendu à examiner"


def taches_du_jour(jour, cfg, aujourd_hui):
    """Le tableau du plan, version rodage (une fiche par nuit, au plus fiches_par_semaine)."""
    t = {
        "lundi": [("Constat de CLIO", t_constat), ("Idées des agents (dont amendements)", t_idees)],
        "mardi": [("Idées des agents (dont amendements)", t_idees), ("Boîte à idées de PHÉMÉ", t_pheme)],
        "mercredi": [("Chaîne d'une fiche", t_fiche), ("Publication en bêta (IRIS)", t_publier)],
        "jeudi": [("Chaîne d'une fiche", t_fiche), ("Publication en bêta (IRIS)", t_publier)],
        "vendredi": [("Chaîne du code", t_code)],
        "samedi": [("Conseil de décision", t_conseil), ("Effectif : compétences, tâches, agents", t_effectif), ("Cohérence des propos (LYNCÉE)", t_coherence)],
        "dimanche": [("Publication en bêta (IRIS)", t_publier), ("Communication (brouillons)", t_com)],
    }[jour]
    t = [("Agents suspendus (diagnostic de HADES, examen de retour)", t_retour), ("Tâches obligatoires et réactions", t_taches)] + t
    # Exceptionnel (2026-12-29) : la forge et une fiche chaque nuit, dans la limite du plafond de la semaine. La fiche en
    # dernier : c'est la plus grosse consommatrice, et une fiche commencée reprend la nuit suivante.
    fiche = [("Chaîne d'une fiche", t_fiche), ("Publication en bêta (IRIS)", t_publier)]
    if cfg.get("fiches_chaque_nuit") or any(f is t_fiche for _, f in t):
        t = [x for x in t if x[1] not in (t_fiche, t_publier)] + [("La forge des outils", t_forge)] + fiche
    else:
        t.append(("La forge des outils", t_forge))
    if jour == "mardi" and premier_du_mois(aujourd_hui, 1):
        t = t[:2] + [("Conseil GAIA", t_gaia)] + t[2:]
    return t


def nuit(jour=None, a_blanc=None, demander=None, racine=RACINE, maintenant=None):
    racine = Path(racine)
    cfg = config(racine)
    if a_blanc is not None:
        cfg["mode"] = "a_blanc" if a_blanc else cfg["mode"]
    debut = maintenant or datetime.now(timezone.utc)
    jour = jour or JOURS[debut.weekday()]
    compte_rendu = {"date": debut.isoformat(timespec="seconds"), "jour": jour, "mode": cfg["mode"], "taches": []}
    if igph.stop_actif(racine):
        compte_rendu["etat"] = "annulée : STOP actif"
        _ecrire(racine, SESSION, compte_rendu)
        return compte_rendu
    # Compteur de quotas de l'Aiguilleur : repris de la nuit précédente, rendu à la fin.
    q_etat, q_cache = racine / QUOTAS_ETAT, moteur.QUOTAS
    if demander is None and q_etat.exists():
        q_cache.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(q_etat, q_cache)
    compteur = Compteur(cfg["budget_requetes"], demander)
    ctx = {"racine": racine, "config": cfg, "demander": compteur, "date": compte_rendu["date"], "envoyer": demander is None}
    igph.greffer("session", f"début de la nuit ({jour}, {cfg['mode']})", {"budget": cfg["budget_requetes"]}, racine=racine)
    t0 = time.monotonic()
    for nom, tache in taches_du_jour(jour, cfg, debut.date()):
        if time.monotonic() - t0 > cfg["minutes_max"] * 60:
            compte_rendu["taches"].append({"tache": nom, "resultat": "reportée : durée maximale atteinte"})
            continue
        try:
            resultat = tache(ctx)
        except BudgetEpuise as e:
            resultat = f"arrêtée : {e} ; reprise la nuit suivante"
        except Exception as e:  # une tâche qui plante ne fait pas tomber la nuit : elle est notée au rapport
            # Trace complète dans le journal du flux, et dernier endroit du code dans le rapport (essai n°20 :
            # « TypeError » sans trace, impossible à localiser sans relancer).
            traceback.print_exc()
            ou = traceback.extract_tb(e.__traceback__)[-1]
            resultat = f"erreur : {type(e).__name__} : {str(e)[:200]} ({Path(ou.filename).name}:{ou.lineno})"
        compte_rendu["taches"].append({"tache": nom, "resultat": resultat})
    compte_rendu.update({"etat": "terminée", "requetes": compteur.requetes, "jetons": compteur.jetons,
                         "budget": cfg["budget_requetes"], "minutes": round((time.monotonic() - t0) / 60, 1)})
    if demander is None and q_cache.exists():
        q_etat.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(q_cache, q_etat)
    _ecrire(racine, SESSION, compte_rendu)
    # Historique de toutes les nuits : source du journal public (outils/journal_nuits.py).
    with (racine / HISTORIQUE).open("a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(compte_rendu, ensure_ascii=False) + "\n")
    igph.greffer("session", "fin de la nuit", {"requetes": compteur.requetes, "taches": len(compte_rendu["taches"])}, racine=racine)
    return compte_rendu


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    if argv[:1] == ["nuit"]:
        jour = argv[argv.index("--jour") + 1] if "--jour" in argv else None
        r = nuit(jour=jour, a_blanc=True if "--a-blanc" in argv else None)
        print(f"Nuit du {r['jour']} ({r['mode']}) : {r.get('etat')} ; {r.get('requetes', 0)}/{r.get('budget', '?')} requêtes")
        for t in r["taches"]:
            print(f"- {t['tache']} : {t['resultat']}")
        return 0
    if argv[:1] == ["etat"]:
        print(json.dumps(_lire(RACINE, SESSION, {}), ensure_ascii=False, indent=1))
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
