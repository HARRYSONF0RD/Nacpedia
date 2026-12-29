"""Revérification hebdomadaire de 10 faits au hasard (promesse de site/fonctionnement.html).

Où sont les faits : une fiche publiée (data/especes/<fichier>/<espece>.json) porte `preuves` (chemin du champ ->
identifiants de sources, ex. "caracteristiques.tailleAdulte": ["src-2", "src-5"]) et `sources.informations` (id, lien).
Un « fait » = (fiche, champ, valeur publiée, source). Les entrées sans source lisible (« __fb__ », id inconnu,
valeur « Non précisé… ») ne sont jamais tirées.

Déroulé : tirage reproductible (graine = semaine ISO) -> pour chaque fait, un vérificateur dit si la page de la source
appuie la valeur (oui / non / illisible) -> taux d'erreur = non / (oui + non) ; « illisible » (page inaccessible)
n'est pas une erreur, mais est compté à part -> une ligne par semaine dans etat/reverification.jsonl.
Taux > 10 % : le résultat porte arret_demande=True. STOP n'est posé (igph.creer_stop, le mécanisme existant) que si
l'appelant le demande (arreter=True / --arreter). Sans STOP, outils/session.py arrête les publications jusqu'à une mesure
sous le seuil (publications_arretees) ; le reste du travail continue (2026-12-29).
CLI : python outils/reverification.py [--sec] [--arreter] [--semaine 2026-S51] [--force]
"""
import json
import random
import sys
from datetime import date, datetime, timezone
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "outils"))

NB_FAITS = 10
SEUIL = 0.10
JOURNAL = "etat/reverification.jsonl"
VERDICTS = ("oui", "non", "illisible")
ABSENT = "non précisé"

CONSIGNE = """Tu es VÉRIFICATEUR. On te donne un fait publié dans une fiche (champ + valeur) et le texte de la page de la source citée.
Dis si le texte de la page appuie ce fait : "oui" (le texte dit la même chose, même formulée autrement), "non" (le texte
dit autre chose ou ne le dit pas) ou "illisible" (texte vide, tronqué ou sans rapport qui empêche de juger).
Donne aussi une "citation" : le passage exact copié de la page qui justifie ton verdict (vide si illisible)."""
METHODE = 2  # 1 : une source à la fois (« 23 - 29 °C, dans la nature 14 - 30 °C » : chaque source n'en porte qu'une moitié → faux « non »)
CONSIGNE_ENSEMBLE = """Tu es VÉRIFICATEUR. On te donne un fait publié (champ + valeur) et les pages de TOUTES les sources citées pour lui.
"oui" seulement si CHAQUE partie de la valeur est dite par au moins une page et qu'aucune partie n'est contredite par la majorité des pages ;
"non" si une partie n'est dite nulle part ou est contredite ; "illisible" si les textes ne permettent pas de juger.
"citation" : le passage exact copié d'une page qui justifie ton verdict."""
SCHEMA = {"type": "object", "required": ["verdict"], "additionalProperties": False,
          "properties": {"verdict": {"enum": list(VERDICTS)}, "citation": {"type": "string", "maxLength": 400}}}


def semaine_iso(jour=None):
    a, s, _ = (jour or date.today()).isocalendar()
    return f"{a}-S{s:02d}"


def _valeur(fiche, chemin):
    v = fiche
    for c in chemin.split("."):
        if not isinstance(v, dict) or c not in v:
            return None
        v = v[c]
    return v


def faits_publies(racine=RACINE):
    """Tous les faits éligibles, triés (ordre stable) : dictionnaires {fiche, espece, champ, valeur, source, url}."""
    faits = []
    for f in sorted((Path(racine) / "data" / "especes").glob("*/*.json")):
        if f.name.startswith("_"):
            continue
        try:
            fiche = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        preuves = fiche.get("preuves") or {}
        liens = {s.get("id"): s.get("lien") for s in (fiche.get("sources") or {}).get("informations") or []
                 if s.get("id") and str(s.get("lien") or "").startswith("http")}
        for champ in sorted(preuves):
            valeur = _valeur(fiche, champ)
            if isinstance(valeur, list):
                valeur = ", ".join(str(x) for x in valeur)
            if not isinstance(valeur, str) or not valeur.strip() or valeur.strip().lower().startswith(ABSENT):
                continue
            for sid in preuves[champ] if isinstance(preuves[champ], list) else []:
                if sid in liens:
                    faits.append({"fiche": f"{f.parent.name}/{f.stem}", "espece": fiche.get("nomScientifique") or f.stem,
                                  "champ": champ, "valeur": valeur.strip(), "source": sid, "url": liens[sid],
                                  "autres": [liens[x] for x in preuves[champ] if x in liens and x != sid]})
    return faits


def tirer(faits, semaine, n=NB_FAITS):
    """n faits au hasard, toujours les mêmes pour une même semaine et les mêmes faits."""
    return random.Random(f"nacpedia-reverification-{semaine}").sample(list(faits), min(n, len(faits)))


def famille_redacteur(racine=RACINE):
    """Famille du dernier appel de CADMOS (etat/agents.jsonl), pour ne pas se faire vérifier par elle-même ; sinon None."""
    try:
        lignes = (Path(racine) / "etat" / "agents.jsonl").read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    for l in reversed(lignes):
        try:
            e = json.loads(l)
        except ValueError:
            continue
        if e.get("fonction") == "redacteur" and e.get("famille"):
            return e["famille"]
    return None


def verificateur_par_defaut(exclure_familles=(), racine=RACINE, lire_page=None, demander=None):
    """Renvoie verificateur(fait) -> {"verdict", "citation"}. Agent d'une famille différente de celle du rédacteur ;
    la page est lue par outils/web.py (réseau seulement à l'appel)."""
    import agent
    ag = agent.Agent("verificateur", "VÉRIFICATEUR", SCHEMA, consigne=CONSIGNE, sujet="sources", critique=True)

    ensemble = agent.Agent("verificateur", "VÉRIFICATEUR", SCHEMA, consigne=CONSIGNE_ENSEMBLE, sujet="sources", critique=True)

    def lire(url):
        import web
        return (lire_page or web.lire_page)(url).get("texte") or ""

    def verifier(fait):
        r = une_source(fait)
        if r["verdict"] != "non" or not fait.get("autres"):
            return r
        # « Non » d'une seule source : le fait est jugé sur toutes celles qu'il cite. Le doute reste noté.
        pages = []
        for u in [fait["url"], *fait["autres"]][:5]:
            try:
                pages.append({"url": u, "texte": lire(u)[:6000]})
            except Exception:  # noqa: BLE001 — page muette : les autres suffisent peut-être
                continue
        try:
            e = ensemble.lancer({"champ": fait["champ"], "valeur": fait["valeur"], "pages": pages}, exclure_familles=tuple(exclure_familles),
                                demander=demander, racine=racine)
        except agent.ErreurAgent:
            return r  # pas de second avis : le « non » reste
        return {**e["sortie"], "famille": e.get("famille"), "source_seule": "non"}

    def une_source(fait):
        try:
            if lire_page is None:
                import web
                page = web.lire_page(fait["url"])
            else:
                page = lire_page(fait["url"])
        except Exception as e:  # page inaccessible : pas une erreur du fait
            return {"verdict": "illisible", "citation": "", "erreur": str(e)[:200]}
        entree = {"champ": fait["champ"], "valeur": fait["valeur"], "page": (page.get("texte") or "")[:12000]}
        try:
            r = ag.lancer(entree, exclure_familles=tuple(exclure_familles), demander=demander, racine=racine)
        except agent.ErreurAgent as e:
            return {"verdict": "illisible", "citation": "", "erreur": str(e)[:200]}
        return {**r["sortie"], "famille": r.get("famille")}
    return verifier


def evaluer(tires, verificateur):
    """Applique le vérificateur ; renvoie (détails, comptes, taux). Verdict inconnu = illisible."""
    details, c = [], {"oui": 0, "non": 0, "illisible": 0}
    for fait in tires:
        r = verificateur(fait) or {}
        v = r.get("verdict") if r.get("verdict") in VERDICTS else "illisible"
        c[v] += 1
        details.append({**{k: fait[k] for k in ("fiche", "champ", "source", "url")}, "verdict": v,
                        **({"source_seule": r["source_seule"]} if r.get("source_seule") else {}),
                        "citation": str(r.get("citation") or "")[:200]})
    jugés = c["oui"] + c["non"]
    return details, c, (c["non"] / jugés if jugés else None)


def _lignes(racine):
    try:
        return [json.loads(l) for l in (Path(racine) / JOURNAL).read_text(encoding="utf-8").splitlines() if l.strip()]
    except (OSError, ValueError):
        return []


def publications_arretees(racine=RACINE):
    """Raison de l'arrêt des publications (dernière mesure au-dessus du seuil), ou None. Le reste du travail continue."""
    l = (_lignes(racine) or [None])[-1]
    if not l or not l.get("arret_demande") or l.get("methode") != METHODE:
        return None
    return f"revérification {l['semaine']} : {l['taux_erreur']:.0%} de faits non confirmés (seuil {SEUIL:.0%})"


def lancer(verificateur=None, semaine=None, racine=RACINE, sec=False, arreter=False, force=False, ecrire=True):
    """Une revérification. sec=True : tirage seul (rien n'est écrit). Renvoie la ligne de résultat."""
    semaine = semaine or semaine_iso()
    faits = faits_publies(racine)
    tires = tirer(faits, semaine)
    if sec:
        return {"semaine": semaine, "sec": True, "eligibles": len(faits), "tires": tires}
    if not force and any(l.get("semaine") == semaine and l.get("methode") == METHODE for l in _lignes(racine)):
        return {"semaine": semaine, "deja_fait": True}
    if verificateur is None:
        verificateur = verificateur_par_defaut([x for x in [famille_redacteur(racine)] if x], racine)
    details, c, taux = evaluer(tires, verificateur)
    res = {"semaine": semaine, "methode": METHODE, "date": datetime.now(timezone.utc).isoformat(timespec="seconds"), "eligibles": len(faits),
           "tires": len(tires), "oui": c["oui"], "non": c["non"], "illisibles": c["illisible"],
           "taux_erreur": None if taux is None else round(taux, 4), "seuil": SEUIL,
           "arret_demande": bool(taux is not None and taux > SEUIL), "details": details}
    if ecrire:
        f = Path(racine) / JOURNAL
        f.parent.mkdir(parents=True, exist_ok=True)
        gardees = [l for l in _lignes(racine) if l.get("semaine") != semaine] + [res]
        f.write_text("".join(json.dumps(l, ensure_ascii=False) + "\n" for l in gardees), encoding="utf-8", newline="\n")
    if res["arret_demande"] and arreter:
        import igph
        igph.creer_stop(f"Revérification {semaine} : taux d'erreur {taux:.0%} > {SEUIL:.0%} ({c['non']} fait(s) non appuyé(s))",
                        acteur="script de revérification", racine=racine)
        res["stop_pose"] = True
    return res


def main(argv):
    sem = argv[argv.index("--semaine") + 1] if "--semaine" in argv else None
    r = lancer(semaine=sem, sec="--sec" in argv, arreter="--arreter" in argv, force="--force" in argv)
    print(json.dumps(r, ensure_ascii=False, indent=1))
    return 1 if r.get("arret_demande") else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
