"""Les actions d'entretien du site, lancées par outils/taches.py (accord du fondateur du 2026-12-29).

Une action = une fonction(ctx, cibles) → {"ok", "resume", "preuve", "alertes"}. « ok » : le travail a VRAIMENT été fait (la
preuve est relue par taches.py) ; un défaut trouvé est une alerte, pas un échec. Presque tout est fait par script ; les
rares actions qui demandent une IA le déclarent (IA) et ont leur propre plafond de requêtes.
Une panne de réseau n'est jamais prise pour un défaut du site : un lien n'est « mort » qu'après 3 constats, des nuits
différentes. Aucune action ne supprime ni ne réécrit une information d'une fiche.
"""
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "outils"))
import validateur  # noqa: E402
import web  # noqa: E402

LIENS_PAR_NUIT = 140
MINUTES_LIENS = 5
ECHECS_LIEN_MORT = 3
FILE_VISEE = 10


def _lire(ctx, chemin, defaut=None):
    try:
        return json.loads((Path(ctx["racine"]) / chemin).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return defaut


def _ecrire(ctx, chemin, valeur):
    f = Path(ctx["racine"]) / chemin
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(valeur, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


def _jour(ctx):
    return str(ctx["date"])[:10]


def fiches(racine):
    for p in sorted((Path(racine) / "data" / "especes").glob("*/*.json")):
        if not p.name.startswith("_"):
            yield p, json.loads(p.read_text(encoding="utf-8"))


def nom_binominal(fiche):
    """« Megalamphodus eques (anciennement …) » → « Megalamphodus eques » ; None si ce n'est pas genre + espèce."""
    m = re.match(r"([A-Z][a-zë-]+) ([a-z][a-zë-]{2,})(?=$|[\s,(])", str(fiche.get("nomScientifique") or ""))
    return f"{m[1]} {m[2]}" if m and m[2] not in ("spp", "var", "hybride") else None


def _alerte(sujet, detail, cible=None, gravite="mineure"):
    return {"sujet": sujet, "detail": str(detail)[:300], "cible": cible, "gravite": gravite}


def _fait(resume, preuve, alertes=(), ok=True):
    return {"ok": ok, "resume": resume, "preuve": preuve, "alertes": list(alertes)}


def _tour(ctx, nom, cles, n):
    """Les n éléments vus il y a le plus longtemps (jamais vus d'abord). Renvoie (choisis, registre)."""
    reg = _lire(ctx, f"etat/entretien/{nom}.json", {}) or {}
    reg = {c: reg[c] for c in reg if c in cles}
    return sorted(cles, key=lambda c: (reg.get(c, {}).get("vu_le", ""), c))[:n], reg


# --- Chaque nuit ---------------------------------------------------------------------------------------------------

def copies(ctx, cibles=None):
    """Les copies publiques répondent et portent la même version."""
    import garde
    c = json.loads((Path(ctx["racine"]) / garde.MIROIRS).read_text(encoding="utf-8"))["copies"]
    r = {x["nom"]: garde.verifier_copie(x["url"]) for x in c}
    alertes = [_alerte("copie en panne", "; ".join(v["erreurs"]), n, "bloquante") for n, v in r.items() if not v["ok"]]
    versions = {n: v.get("version") for n, v in r.items() if v["ok"]}
    if len(set(versions.values())) > 1:
        alertes.append(_alerte("copies de versions différentes", versions, gravite="bloquante"))
    return _fait(", ".join(f"{n} {v or 'en panne'}" for n, v in {**dict.fromkeys(r), **versions}.items()), {"copies": len(r)}, alertes)


def fiches_conformes(ctx, cibles=None):
    """Toutes les fiches passent le Validateur ; les champs obligatoires sont là."""
    n, alertes = 0, []
    for p, f in fiches(ctx["racine"]):
        n += 1
        ecarts = [e for e in validateur.valider(f, p.parent.name) if e.gravite == "critique" or (e.gravite == "erreur" and validateur.est_ia(f))]
        if ecarts:
            alertes.append(_alerte("fiche refusée par le Validateur", "; ".join(e.message for e in ecarts[:3]), p.stem, "bloquante"))
        manquants = [c for c in ("legalite", "filtres", "accroche") if not f.get(c)]
        if manquants:
            alertes.append(_alerte("champ obligatoire absent", ", ".join(manquants), p.stem))
    return _fait(f"{n} fiches contrôlées, {len(alertes)} à reprendre", {"fiches": n}, alertes)


def examen_outils(ctx, cibles=None):
    """Les blocs et les recettes repassent leur examen avant d'être utilisés cette nuit."""
    import briques
    recettes = briques.charger(ctx["racine"])
    alertes = [_alerte("recette invalide", "; ".join(briques.verifier_recette(r)), r.get("id"), "bloquante") for r in recettes if briques.verifier_recette(r)]
    if not (Path(ctx["racine"]) / "tests" / "test_briques.py").exists():
        return _fait("examen absent", {}, ok=False)
    r = subprocess.run([sys.executable, "-m", "unittest", "tests.test_briques"], cwd=ctx["racine"], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=300)
    if r.returncode:
        alertes.append(_alerte("examen des outils raté", (r.stderr or "")[-250:], "briques", "bloquante"))
    return _fait(f"{len(recettes)} recettes, examen {'raté' if r.returncode else 'réussi'}", {"recettes": len(recettes)}, alertes)


def _etat_lien(url):
    """« vivant », « mort » (404, 410) ou « muet » (panne, refus des robots : on ne conclut pas)."""
    try:
        code = web.requete(url, max_octets=200_000)[0]
    except web.RefusWeb as e:
        return "vivant" if "trop lourde" in str(e) else "muet"
    except Exception:  # noqa: BLE001
        return "muet"
    return "mort" if code in (404, 410) else "vivant" if code < 400 else "muet"


def _etats(urls, verifier, minutes=MINUTES_LIENS):
    """{adresse: état}. Plusieurs sites à la fois, une seule page à la fois par site ; ce qui dépasse le temps attend la nuit suivante."""
    par_hote, fin = {}, time.monotonic() + minutes * 60
    for u in urls:
        par_hote.setdefault(web.hote_de(u), []).append(u)

    def un_site(lot):
        sortie = {}
        for u in lot:
            if time.monotonic() > fin:
                break
            sortie[u] = verifier(u)
        return sortie
    with ThreadPoolExecutor(12) as ex:
        return {u: e for s in ex.map(un_site, par_hote.values()) for u, e in s.items()}


def liens(ctx, cibles=None):
    """Tous les liens du site en un mois environ, les plus anciens d'abord."""
    ou = {}
    for p, f in fiches(ctx["racine"]):
        for u in re.findall(r'https?://[^"\s]+', json.dumps(f, ensure_ascii=False)):
            ou.setdefault(u, p.stem)
    choisis, reg = _tour(ctx, "liens", list(ou), LIENS_PAR_NUIT)
    suspects = [u for u, v in reg.items() if v.get("etat") == "mort" and u not in choisis and v["vu_le"] < _jour(ctx) and v["echecs"] < ECHECS_LIEN_MORT]
    etats = _etats(choisis + suspects[:40], ctx.get("etat_lien") or _etat_lien)
    muets = sum(e == "muet" for e in etats.values())
    choisis = [u for u in choisis if u in etats]
    for u, etat in etats.items():
        echecs = reg.get(u, {}).get("echecs", 0)
        reg[u] = {"vu_le": _jour(ctx), "etat": etat, "echecs": echecs + 1 if etat == "mort" else echecs if etat == "muet" else 0}
    _ecrire(ctx, "etat/entretien/liens.json", reg)
    morts = [u for u, v in reg.items() if v["echecs"] >= ECHECS_LIEN_MORT]
    n = len(choisis)
    return _fait(f"{n} liens vérifiés ({len(reg)}/{len(ou)} du tour), {len(morts)} mort(s), {muets} sans réponse", {"verifies": n},
                 [_alerte("lien mort", u, ou.get(u)) for u in morts], ok=muets < max(1, n) * 0.9)


def noms(ctx, cibles=None):
    """Noms scientifiques comparés à GBIF. Un écart est noté pour les experts : GBIF est parfois en retard sur les révisions."""
    import apis
    par = {n: p.stem for p, f in fiches(ctx["racine"]) if (n := nom_binominal(f))}
    choisis, reg = _tour(ctx, "noms", list(par), 15)
    pannes = 0
    for n in choisis:
        try:
            m = apis._json("https://api.gbif.org/v1/species/match", {"name": n, "strict": "true"})
        except Exception:  # noqa: BLE001
            pannes += 1
            continue
        reg[n] = {"vu_le": _jour(ctx), "statut": m.get("status") or "INCONNU", "accepte": m.get("species")}
    _ecrire(ctx, "etat/entretien/noms.json", reg)
    ecarts = {n: v for n, v in reg.items() if v["statut"] == "SYNONYM" and v.get("accepte") and v["accepte"] != n}
    return _fait(f"{len(choisis) - pannes} noms vérifiés, {len(ecarts)} écart(s) avec GBIF à examiner", {"verifies": len(choisis) - pannes},
                 [_alerte("nom scientifique à examiner", f"{n} : GBIF préfère {v['accepte']}", par[n], "info") for n, v in ecarts.items()],
                 ok=pannes < len(choisis))


def cites(ctx, cibles=None):
    """Annexes CITES et UE (Species+), 12 espèces par nuit. Un changement d'annexe déclenche une alerte."""
    import apis
    if not os.environ.get("SPECIESPLUS_TOKEN") and not ctx.get("speciesplus"):
        return _fait("clé Species+ absente", {}, ok=False)
    lire = ctx.get("speciesplus") or apis.speciesplus
    par = {n: (p.stem, f) for p, f in fiches(ctx["racine"]) if (n := nom_binominal(f))}
    choisis, reg = _tour(ctx, "cites", [n for n in par], 12)
    pannes, alertes = 0, []
    for n in choisis:
        try:
            s = lire(n)
            annexe = f"{s['annexe_cites']} / {s['annexe_ue']}"
        except apis.Introuvable:
            annexe = "Non listée / —"
        except Exception:  # noqa: BLE001
            pannes += 1
            continue
        avant = reg.get(n, {}).get("annexe")
        reg[n] = {"vu_le": _jour(ctx), "annexe": annexe, **({"avant": avant} if avant and avant != annexe else {})}
    for n, v in reg.items():
        slug, f = par[n]
        if v.get("avant"):
            alertes.append(_alerte("annexe CITES ou UE changée", f"{n} : {v['avant']} → {v['annexe']}", slug, "bloquante"))
        elif re.match(r"(I|II|III)\b", v["annexe"]) and "CITES" not in json.dumps(f.get("legalite") or {}, ensure_ascii=False):
            alertes.append(_alerte("CITES absente de la fiche", f"{n} : annexe {v['annexe']}", slug))
    _ecrire(ctx, "etat/entretien/cites.json", reg)
    return _fait(f"{len(choisis) - pannes} espèces vérifiées dans Species+", {"verifies": len(choisis) - pannes}, alertes, ok=pannes < len(choisis))


def signalements(ctx, cibles=None):
    """Aucun signalement de visiteur ne reste sans réponse plus de 7 jours."""
    r = subprocess.run(["gh", "issue", "list", "--state", "open", "--limit", "100", "--json", "number,title,createdAt,labels"],
                       cwd=ctx["racine"], capture_output=True, text=True, encoding="utf-8")
    if r.returncode:
        return _fait("GitHub illisible", {}, ok=False)
    ouverts = [i for i in json.loads(r.stdout) if not {"compte-rendu", "rejeté"} & {l["name"] for l in i["labels"]}]
    limite = (date.fromisoformat(_jour(ctx)) - timedelta(days=7)).isoformat()
    vieux = [i for i in ouverts if i["createdAt"][:10] < limite]
    return _fait(f"{len(ouverts)} signalement(s) ouvert(s), {len(vieux)} depuis plus de 7 jours", {"ouverts": len(ouverts)},
                 [_alerte("signalement sans réponse", f"n° {i['number']}", gravite="bloquante") for i in vieux])


def file_especes(ctx, cibles=None):
    """Garde au moins FILE_VISEE espèces d'avance, déjà triées (photos, sources, liste européenne)."""
    import tri
    reserve = _lire(ctx, "data/reserve-especes.json", {}).get("especes", [])
    file_ = _lire(ctx, "etat/file-especes.json", {"especes": []})
    ecrites = {p.stem for p in (Path(ctx["racine"]) / "data" / "especes").glob("*/*.json")}
    ecrites |= {b.stem for b in (Path(ctx["racine"]) / "etat" / "brouillons").glob("*.json")}
    deja = {validateur.slug(e["nom"]) for e in file_["especes"] + (ctx["config"].get("fiches_a_ecrire") or [])}
    attente = [e for e in file_["especes"] if validateur.slug(e["nom"]) not in ecrites]
    registre, essais, nouveaux = tri.charger(ctx["racine"]), 0, []
    for e in reserve:
        if len(attente) + len(nouveaux) >= FILE_VISEE or essais >= 4:
            break
        if validateur.slug(e["nom"]) in deja | ecrites or tri.refusee(registre, e["nom"], _jour(ctx)):
            continue
        essais += 1
        f, _ = tri.choisir([e], _jour(ctx), ctx["racine"])
        if f:
            nouveaux.append(e)
    file_["especes"] += nouveaux
    _ecrire(ctx, "etat/file-especes.json", file_)
    n = len(attente) + len(nouveaux)
    vide = n < FILE_VISEE and essais == 0
    return _fait(f"{n} espèce(s) d'avance, {len(nouveaux)} ajoutée(s)", {"avance": n},
                 [_alerte("réserve d'espèces épuisée", f"il reste {n} espèce(s) d'avance")] if vide else [])


# --- Preuves des anciennes fiches ------------------------------------------------------------------------------------

def _identifiants(fiche):
    """Donne un identifiant src-n aux sources qui n'en ont pas. Renvoie {adresse: identifiant}."""
    infos = (fiche.get("sources") or {}).get("informations") or []
    pris = {s.get("id") for s in infos}
    n = 0
    for s in infos:
        if not s.get("id"):
            n += 1
            while f"src-{n}" in pris:
                n += 1
            s["id"] = f"src-{n}"
            pris.add(s["id"])
    return {s.get("lien"): s["id"] for s in infos if s.get("lien")}


def _pages_de(fiche, lire_page, maximum=6):
    pages = []
    for s in (fiche.get("sources") or {}).get("informations") or []:
        u = s.get("lien") or ""
        if len(pages) >= maximum or web.rang_source(u) is None:
            continue
        try:
            pages.append({"id": f"p{len(pages) + 1}", "url": u, "texte": lire_page(u)["texte"]})
        except Exception:  # noqa: BLE001
            continue
    return pages


def prouver_par_script(fiche, pages):
    """{champ: [identifiants de sources]} : tous les nombres du champ sont dans le fait lu par script sur la page."""
    import agents
    import chaine_fiche
    ids = _identifiants(fiche)
    faits = chaine_fiche.faits_fishbase(pages) + chaine_fiche.faits_fishipedia(pages)
    faits += chaine_fiche.faits_recettes(pages, faits)
    preuves = {}
    for f in faits:
        champ = chaine_fiche.cible_fait(f)
        valeur = validateur._valeur(fiche, champ) if champ else None
        if not isinstance(valeur, str) or not agents._nombres(valeur) or f["url"] not in ids:
            continue
        if agents._nombres(valeur) <= agents._nombres(f"{f['valeur']} {f['extrait']}"):
            preuves.setdefault(champ, [])
            if ids[f["url"]] not in preuves[champ]:
                preuves[champ].append(ids[f["url"]])
    return preuves


def _ecrire_fiche(p, fiche):
    """Garde l'indentation et les fins de ligne du fichier : seul ce qui change apparaît dans l'historique."""
    avant = p.read_bytes().decode("utf-8")
    m = re.search(r"\n( *)\"", avant)
    t = json.dumps(fiche, ensure_ascii=False, indent=len(m[1]) if m else 1) + ("\n" if avant.endswith("\n") else "")
    p.write_bytes((t.replace("\n", "\r\n") if "\r\n" in avant else t).encode("utf-8"))


def _poser_preuves(ctx, p, fiche, preuves):
    """Ajoute les preuves à la fiche. Le texte ne change pas ; la fiche doit rester valide."""
    avant = json.loads(p.read_text(encoding="utf-8"))
    actuel = fiche.setdefault("preuves", {})
    for c, ids in preuves.items():
        actuel[c] = list(dict.fromkeys([*(actuel.get(c) or []), *ids]))
    if not actuel:
        return False
    sans = lambda f: {k: ({**v, "informations": [{a: b for a, b in s.items() if a != "id"} for s in v.get("informations", [])]} if k == "sources" else v)
                      for k, v in f.items() if k != "preuves"}
    graves = lambda f: sum(e.gravite in ("critique", "erreur") for e in validateur.valider(f, p.parent.name))
    if sans(avant) != sans(fiche) or graves(fiche) > graves(avant):
        return False
    _ecrire_fiche(p, fiche)
    ctx.setdefault("fichiers", []).append(p)
    return True


def _a_prouver(ctx, registre, n):
    par = {p.stem: (p, f) for p, f in fiches(ctx["racine"]) if not validateur.est_ia(f)}
    # Les poissons d'abord : ce sont les seuls que nos outils de lecture savent lire.
    _, reg = _tour(ctx, registre, list(par), 0)
    reste = sorted((s for s in par if s not in reg), key=lambda s: (par[s][0].parent.name != "poisson", s))
    return [(s, *par[s]) for s in reste[:n]], reg, par


def preuves_script(ctx, cibles=None):
    """10 anciennes fiches par nuit : chiffres prouvés par script, sans IA."""
    lot, reg, par = _a_prouver(ctx, "preuves-script", 10)
    if not lot:
        return _fait("toutes les anciennes fiches sont passées", {"vues": len(reg)})
    lues = champs = 0
    for s, p, f in lot:
        pages = _pages_de(f, ctx.get("lire_page") or web.lire_page)
        if not pages:
            reg[s] = {"vu_le": _jour(ctx), "champs": 0, "pages": 0}
            continue
        lues += 1
        pr = prouver_par_script(f, pages)
        posees = pr and _poser_preuves(ctx, p, f, pr)
        reg[s] = {"vu_le": _jour(ctx), "champs": len(pr) if posees else 0, "pages": len(pages)}
        champs += reg[s]["champs"]
    if lues:
        _ecrire(ctx, "etat/entretien/preuves-script.json", reg)
    return _fait(f"{lues} fiches lues, {champs} champs prouvés ({len(reg)}/{len(par)} fiches passées)", {"lues": lues}, ok=lues > 0)


def preuves_ia(ctx, cibles=None):
    """Une ancienne fiche par nuit : ARIANE relève les faits de ses sources, ALÉTHEIA confirme ou dément chaque champ."""
    import chaine_fiche
    from agent import ErreurAgent
    lot, reg, par = _a_prouver(ctx, "preuves-ia", 1)
    # Plafond atteint au milieu d'une fiche : la suite la nuit suivante, sans reposer les mêmes questions.
    memoire = chaine_fiche.Memoire(ctx["demander"], ctx["racine"], "preuves-ia " + lot[0][0]) if lot else None
    if not lot:
        return _fait("toutes les anciennes fiches sont passées", {"vues": len(reg)})
    try:
        r = _preuves_ia(ctx, memoire, lot[0], reg, par)
    except ErreurAgent:
        if not memoire.coupee:
            memoire.vider()
            raise
        memoire.garder()
        n = sum(map(len, memoire.reponses.values()))
        return _fait(f"{lot[0][0]} : commencée, {n} réponses gardées, suite la nuit suivante", {"nouvelles": memoire.nouvelles}, ok=memoire.nouvelles > 0)
    memoire.vider()
    return r


def _preuves_ia(ctx, memoire, fiche, reg, par):
    import agents
    import controleurs
    s, p, f = fiche
    pages = _pages_de(f, ctx.get("lire_page") or web.lire_page, 4)
    ids = _identifiants(f)
    k = {"demander": memoire, "racine": ctx["racine"]}
    if not pages:
        reg[s] = {"vu_le": _jour(ctx), "pages": 0}
        _ecrire(ctx, "etat/entretien/preuves-ia.json", reg)
        return _fait(f"{s} : aucune source lisible", {"fiche": s}, [_alerte("aucune source lisible", s, s)])
    sections = [c for c in ("origine", "caracteristiques", "parametresEau", "comportement", "alimentation", "reproduction", "niveauDifficulte",
                            "climat", "groupe", "entretienEtPlantation", "multiplication", "fertilisation") if f.get(c)]
    ex = agents.extraire(nom_binominal(f) or f["nom"], sections, pages, **k)
    if memoire.coupee:
        raise controleurs.ErreurAgent("coupée par le plafond")
    champs = []
    for c, valeur in controleurs._feuilles({x: f[x] for x in sections}):
        faits = [x for x in ex["acceptes"] if x["champ"].split(".")[0] == c.split(".")[0]]
        if isinstance(valeur, str) and valeur.strip() and faits:
            champs.append({"champ": c, "valeur": valeur, "faits": [{"valeur": x["valeur"], "extrait": x["extrait"], "source": x["url"],
                                                                      "rang": web.rang_source(x["url"])} for x in faits[:8]]})
    if not champs:
        return _fait(f"{s} : aucun fait relevé", {}, ok=False)
    r = controleurs.VERIFICATEUR.lancer({"champs": champs}, exclure_familles=[x for x in [ex.get("famille")] if x], partiel=True, **k)
    par_champ, preuves, dementis = {x["champ"]: x for x in champs}, {}, []
    for v in r["sortie"]["verdicts"]:
        x = par_champ.get(v["champ"])
        if x and v["verdict"] == "confirmée":
            # Preuve = les sources dont un extrait contient la citation d'ALÉTHEIA ; sans citation retrouvée, pas de preuve.
            c = web.normaliser(v.get("citation") or "")
            sources = [ids[y["source"]] for y in x["faits"] if len(c) >= 10 and c in web.normaliser(y["extrait"]) and y["source"] in ids]
            if sources:
                preuves[v["champ"]] = list(dict.fromkeys(sources))
        elif x and v["verdict"] == "démentie":
            dementis.append({"champ": v["champ"], "raison": v["raison"][:250]})
    if memoire.coupee:  # des paquets manquent : rien n'est écrit avant d'avoir tout lu
        raise controleurs.ErreurAgent("coupée par le plafond")
    posees = bool(preuves) and _poser_preuves(ctx, p, f, preuves)
    reg[s] = {"vu_le": _jour(ctx), "champs": len(preuves) if posees else 0, "pages": len(pages), "dementis": dementis}
    _ecrire(ctx, "etat/entretien/preuves-ia.json", reg)
    return _fait(f"{s} : {reg[s]['champs']} champs prouvés, {len(dementis)} à corriger ({len(reg)}/{len(par)} fiches)", {"fiche": s},
                 [_alerte("information démentie par ses sources", f"{x['champ']} : {x['raison']}", s) for x in dementis])


# --- Bêta → public ---------------------------------------------------------------------------------------------------

SCHEMA_PASSAGE = {"type": "object", "required": ["avis"], "additionalProperties": False, "properties": {"avis": {"type": "array", "items": {
    "type": "object", "required": ["fiche", "oui", "raison"], "additionalProperties": False,
    "properties": {"fiche": {"type": "string"}, "oui": {"type": "boolean"}, "veto": {"type": "boolean"}, "raison": {"type": "string", "minLength": 15, "maxLength": 300}}}}}}
CHAMPS_PROUVES_MIN = 5


def candidates_public(ctx):
    """Fiches bêta que les scripts jugent prêtes : preuves suffisantes, rien de démenti, 4 semaines sans signalement."""
    import conseil
    dementies = {s for s, v in (_lire(ctx, "etat/entretien/preuves-ia.json", {}) or {}).items() if v.get("dementis")}
    relues = set(_lire(ctx, "etat/entretien/preuves-ia.json", {}) or {})
    sortie = []
    for p, f in fiches(ctx["racine"]):
        if f.get("acces") != "beta" or len(f.get("preuves") or {}) < CHAMPS_PROUVES_MIN or p.stem in dementies:
            continue
        if not validateur.est_ia(f) and p.stem not in relues:
            continue
        r = subprocess.run(["git", "log", "--diff-filter=A", "--format=%cs", "--", str(p)], cwd=ctx["racine"], capture_output=True, text=True, encoding="utf-8")
        nee = (r.stdout.split() or [None])[-1]
        semaines = (date.fromisoformat(_jour(ctx)) - date.fromisoformat(nee)).days // 7 if nee else 0
        erreurs = sum(e.gravite in ("critique", "erreur") for e in validateur.valider(f, p.parent.name))
        if semaines >= conseil.SEMAINES_PUBLIC and not erreurs:
            sortie.append((p, f, {"semaines_sans_signalement": semaines, "sensible": False, "erreurs_validateur": erreurs}))
    return sortie


def passages_publics(ctx, cibles=None):
    """Vote du Sénat sur 5 fiches bêta prêtes au plus par semaine (outils/conseil.passage_public décide, sans IA)."""
    import conseil
    import seance
    from agent import Agent, ErreurAgent, IDENTITE_VOTE, familles_vote, lancer_en_famille
    import reverification as rv
    if rv.publications_arretees(ctx["racine"]):
        return _fait("passages arrêtés par la revérification", {"arret": True})
    audit = any((Path(ctx["racine"]) / "etat" / "gaia").glob("*.json"))
    pretes = candidates_public(ctx)
    if not pretes or not audit:
        return _fait(f"{len(pretes)} fiche(s) prête(s)" + ("" if audit else ", audit de GAIA attendu"), {"pretes": len(pretes), "audit": audit})
    lot = {p.stem: (p, f, c) for p, f, c in pretes[:5]}
    dossier = {"fiches": [{"fiche": s, **{k: v for k, v in f.items() if k not in ("sources", "photosSecondaires", "image", "preuves")}} for s, (_, f, _) in lot.items()]}
    sieges = {**seance.VOTANTS, "Vérificateur": ("verificateur", "ALÉTHEIA")}
    votes = {s: [] for s in lot}
    for (role, (fonction, nom)), fam in zip(sieges.items(), familles_vote(len(sieges), _jour(ctx))):
        try:
            r = lancer_en_famille(Agent(fonction, nom, SCHEMA_PASSAGE, critique=True, consigne=(
                f"Tu es {nom} ({role}). PASSAGE EN PUBLIC : ces fiches bêta ont leurs preuves et 4 semaines sans erreur signalée. `oui` si la fiche est "
                "claire, complète et sans danger pour l'animal ; `veto` seulement pour un danger ou une erreur que tu cites.") + IDENTITE_VOTE),
                dossier, fam, demander=ctx["demander"], racine=ctx["racine"])
        except ErreurAgent:
            continue
        for a in r["sortie"]["avis"]:
            if a["fiche"] in votes and not any(v["votant"] == role for v in votes[a["fiche"]]):
                votes[a["fiche"]].append({**a, "votant": role})
    passees = []
    for s, (p, f, c) in lot.items():
        oui, _ = conseil.passage_public({**c, "audit_gaia": audit}, votes[s])
        if oui:
            f.pop("acces")
            _ecrire_fiche(p, f)
            ctx.setdefault("fichiers", []).append(p)
            passees.append(s)
    n = sum(len(v) for v in votes.values())
    return _fait(f"{len(passees)} fiche(s) passée(s) en public sur {len(lot)} : {', '.join(passees) or 'aucune'}", {"votes": n}, ok=n > 0)


# --- Chaque semaine --------------------------------------------------------------------------------------------------

def reverification(ctx, cibles=None):
    """10 informations publiées, tirées au hasard, comparées à leur source (promesse de « Comment ça marche »)."""
    import reverification as rv
    v = rv.verificateur_par_defaut([x for x in [rv.famille_redacteur(ctx["racine"])] if x], ctx["racine"], demander=ctx["demander"])
    r = rv.lancer(v, semaine=rv.semaine_iso(date.fromisoformat(_jour(ctx))), racine=ctx["racine"])
    if r.get("deja_fait"):
        return _fait("déjà faite cette semaine", {"semaine": r["semaine"]})
    if not r["oui"] + r["non"]:
        return _fait(f"aucun des {r['tires']} faits tirés n'a pu être jugé", {}, ok=False)
    alertes = [_alerte("fait non confirmé par sa source", f"{d['champ']} ({d['url']})", d["fiche"], "bloquante" if r["arret_demande"] else "mineure")
               for d in r["details"] if d["verdict"] == "non"]
    alertes += [_alerte("source citée qui ne porte pas tout le fait", f"{d['champ']} ({d['url']})", d["fiche"], "info")
                for d in r["details"] if d["verdict"] == "oui" and d.get("source_seule") == "non"]
    return _fait(f"{r['oui']} confirmés, {r['non']} non confirmés, {r['illisibles']} illisibles, sur {r['eligibles']} faits prouvés",
                 {"juges": r["oui"] + r["non"]}, alertes)


ESPECES_TEMOINS = ["Betta splendens", "Paracheirodon innesi", "Trichogaster lalius", "Danio rerio"]


def recettes_en_direct(ctx, cibles=None):
    """Chaque recette lit encore de vraies pages : une recette muette partout = le site source a changé."""
    import briques
    import chaine_fiche
    lire, pages, muets = ctx.get("lire_page") or web.lire_page, {}, set()
    for e in ESPECES_TEMOINS:
        for u in chaine_fiche.adresses_directes(e, "poisson"):
            try:
                pages.setdefault(web.hote_de(u), []).append(lire(u)["texte"])
            except Exception:  # noqa: BLE001
                muets.add(web.hote_de(u))
    n, alertes = 0, []
    for r in briques.charger(ctx["racine"]):
        textes = [t for h, ts in pages.items() if h == r["hote"] or h.endswith("." + r["hote"]) for t in ts]
        if len(textes) < 2:
            continue  # site en panne ou recette d'un autre domaine : on ne conclut pas
        n += 1
        if not any(briques.executer(r, t) for t in textes):
            alertes.append(_alerte("recette muette", f"{r['hote']} : aucune valeur sur {len(textes)} pages", r["id"], "bloquante"))
    return _fait(f"{n} recettes essayées sur de vraies pages, {len(alertes)} muette(s)", {"recettes": n}, alertes, ok=n > 0)


def photos_presentes(ctx, cibles=None):
    """Chaque photo citée existe chez nous et porte auteur et licence acceptée."""
    n, alertes = 0, []
    for p, f in fiches(ctx["racine"]):
        blocs = [{"image": f.get("image"), **((f.get("sources") or {}).get("photo") or {})}, *(f.get("photosSecondaires") or {}).values()]
        for b in blocs:
            if not isinstance(b, dict) or not b.get("image"):
                continue
            n += 1
            if not (Path(ctx["racine"]) / "site" / b["image"]).exists():
                alertes.append(_alerte("photo absente", b["image"], p.stem, "bloquante"))
            elif not b.get("auteur") or not validateur.licence_acceptee(b.get("licence")):
                alertes.append(_alerte("crédit de photo incomplet", b["image"], p.stem))
    return _fait(f"{n} photos présentes, {len(alertes)} à reprendre", {"photos": n}, alertes)


def affichage(ctx, cibles=None):
    """Relance le contrôle d'affichage (téléphone, tablette, ordinateur) et lit le résultat du précédent."""
    r = subprocess.run(["gh", "run", "list", "--workflow", "affichage.yml", "--limit", "1", "--json", "conclusion,createdAt"],
                       cwd=ctx["racine"], capture_output=True, text=True, encoding="utf-8")
    x = subprocess.run(["gh", "workflow", "run", "affichage.yml", "--ref", "main"], cwd=ctx["racine"], capture_output=True, text=True, encoding="utf-8")
    if r.returncode or x.returncode:
        return _fait("contrôle d'affichage impossible à lancer", {}, ok=False)
    d = (json.loads(r.stdout) or [{}])[0]
    return _fait(f"relancé ; précédent : {d.get('conclusion') or 'en cours'}", {"precedent": d.get("createdAt")},
                 [_alerte("affichage en défaut", d.get("createdAt"), gravite="bloquante")] if d.get("conclusion") == "failure" else [])


# --- Chaque mois ------------------------------------------------------------------------------------------------------

SPARQL = ("https://publications.europa.eu/webapi/rdf/sparql?format=application%2Fsparql-results%2Bjson&query="
          "PREFIX%20cdm%3A%3Chttp%3A%2F%2Fpublications.europa.eu%2Fontology%2Fcdm%23%3E%20SELECT%20%3Fc%20WHERE%20%7B%20%3Fw%20"
          "cdm%3Aresource_legal_id_celex%20%3Fc%20.%20FILTER%28STRSTARTS%28STR%28%3Fc%29%2C%2202016R1141-%22%29%29%20%7D")


def liste_europeenne(ctx, cibles=None):
    """Dernier texte en vigueur du règlement européen. Plus récent que le nôtre : lu, appliqué tout de suite aux nouvelles fiches."""
    import liste_ue
    try:  # réponse lente (30 à 90 s) : délai plus long que celui de web.requete
        with urllib.request.urlopen(urllib.request.Request(SPARQL, headers={"User-Agent": web.AGENT}), timeout=180) as rep:
            octets = rep.read(5_000_000)
    except OSError as e:
        return _fait(f"EUR-Lex injoignable ({type(e).__name__})", {}, ok=False)
    dates = [b["c"]["value"].split("-")[1] for b in json.loads(octets)["results"]["bindings"] if "-" in b["c"]["value"]]
    dates = [d for d in dates if d <= _jour(ctx).replace("-", "")]
    if not dates:
        return _fait("EUR-Lex : aucune version trouvée", {}, ok=False)
    ici, derniere, alertes = liste_ue.charger(), max(dates), []
    if derniere > ici["texte_consolide"].replace("-", ""):
        code, _, _, octets = web.requete(liste_ue.CELLAR.format(derniere), {"Accept": "application/xhtml+xml, text/html", "Accept-Language": "fra"})
        neuve = liste_ue.construire(octets.decode("utf-8"), derniere) if code == 200 else {}
        if len(neuve.get("especes") or []) < len(ici["especes"]) * 0.95:
            return _fait(f"nouveau texte du {derniere} illisible", {}, [_alerte("nouvelle liste européenne à lire", derniere, gravite="bloquante")], ok=False)
        _ecrire(ctx, "etat/liste-ue-recente.json", neuve)
        ici = neuve
        alertes.append(_alerte("nouvelle liste européenne appliquée", f"texte du {neuve['texte_consolide']}", gravite="info"))
    for p, f in fiches(ctx["racine"]):
        n = nom_binominal(f)
        if n and liste_ue.verifier(n, ici)["etat"] in ("listee", "synonyme") and not f.get("alerteUE") and not (f.get("legalite") or {}).get("restrictions"):
            alertes.append(_alerte("espèce interdite sans alerte", n, p.stem, "bloquante"))
    return _fait(f"texte en vigueur : {ici['texte_consolide']}, {len(ici['especes'])} espèces", {"texte": derniere}, alertes)


def _licence(t):
    t = re.sub(r"\(.*?\)|/\s*gfdl.*", "", str(t or "").lower()).replace("domaine public", "publicdomain")
    return re.sub(r"[^a-z0-9.]", "", t)


def licences(ctx, cibles=None):
    """Chaque photo de Wikimedia Commons existe encore, sous la même famille de licence."""
    import apis
    par = {}
    for p, f in fiches(ctx["racine"]):
        for b in [(f.get("sources") or {}).get("photo") or {}, *(f.get("photosSecondaires") or {}).values()]:
            m = re.match(r"https://commons\.wikimedia\.org/wiki/(File:[^?#]+)", (b or {}).get("lien") or "")
            if m:
                par[urllib.request.unquote(m[1]).replace("_", " ")] = (p.stem, b.get("licence"))
    titres, vus, alertes = sorted(par), 0, []
    for i in range(0, len(titres), 50):
        try:
            r = apis._json("https://commons.wikimedia.org/w/api.php", {"action": "query", "titles": "|".join(titres[i:i + 50]), "redirects": 1,
                           "prop": "imageinfo", "iiprop": "extmetadata", "iiextmetadatafilter": "LicenseShortName", "format": "json"}, cache=False)
        except Exception:  # noqa: BLE001
            continue
        q = r.get("query") or {}
        origine = {x["to"]: x["from"] for x in (q.get("redirects") or []) + (q.get("normalized") or [])}
        for page in q.get("pages", {}).values():
            t = page.get("title")
            t = t if t in par else origine.get(t, t)
            if t not in par:
                continue
            vus += 1
            if "missing" in page:
                alertes.append(_alerte("photo retirée de Commons", t, par[t][0]))
                continue
            lic = (((page.get("imageinfo") or [{}])[0].get("extmetadata") or {}).get("LicenseShortName") or {}).get("value")
            if lic and not validateur.licence_acceptee(lic):
                alertes.append(_alerte("licence de photo changée", f"{t} : {par[t][1]} → {lic}", par[t][0], "bloquante"))
            elif lic and _licence(lic) != _licence(par[t][1]):
                alertes.append(_alerte("licence de photo à préciser", f"{t} : {par[t][1]} → {lic}", par[t][0], "info"))
    return _fait(f"{vus} photos Commons vérifiées sur {len(titres)}", {"verifiees": vus}, alertes, ok=vus >= len(titres) * 0.8)


def quotas_moteurs(ctx, cibles=None):
    """Conditions et quotas des moteurs d'IA relevés il y a moins de 90 jours."""
    m = json.loads((Path(ctx["racine"]) / "config" / "moteurs.json").read_text(encoding="utf-8"))["moteurs"]
    limite = (date.fromisoformat(_jour(ctx)) - timedelta(days=90)).isoformat()
    vieux = [x["nom"] for x in m if x.get("actif") and x["nom"] != "pc" and ((x.get("quota") or {}).get("verifie_le") or "") < limite]
    return _fait(f"{len(m)} moteurs, {len(vieux)} quota(s) à relire", {"moteurs": len(m)},
                 [_alerte("quotas à relire", ", ".join(vieux))] if vieux else [])


CLES = {"GEMINI_API_KEY": "https://generativelanguage.googleapis.com/v1beta/openai/models", "GROQ_API_KEY": "https://api.groq.com/openai/v1/models",
        "OPENROUTER_API_KEY": "https://openrouter.ai/api/v1/key", "CLOUDFLARE_API_TOKEN": "https://api.cloudflare.com/client/v4/user/tokens/verify"}


def cles(ctx, cibles=None):
    """Les clés marchent encore, et leur date de fin quand le service la donne. Jamais de clé écrite nulle part ; seul Harry les change."""
    lire = ctx.get("lire_cle") or (lambda nom, url: web.requete(url, {"Authorization": f"Bearer {os.environ[nom]}"}))
    essayees, alertes = 0, []
    for nom, url in CLES.items():
        if not os.environ.get(nom):
            alertes.append(_alerte("clé absente", nom, gravite="bloquante"))
            continue
        try:
            code, _, _, corps = lire(nom, url)
        except Exception:  # noqa: BLE001
            continue
        essayees += 1
        if code in (401, 403):
            alertes.append(_alerte("clé refusée", f"{nom} : à refaire par le fondateur", gravite="bloquante"))
            continue
        m = re.search(rb'"expires_(?:on|at)"\s*:\s*"(\d{4}-\d{2}-\d{2})', corps or b"")
        if m and date.fromisoformat(m[1].decode()) <= date.fromisoformat(_jour(ctx)) + timedelta(days=30):
            alertes.append(_alerte("clé bientôt expirée", f"{nom} : {m[1].decode()}", gravite="bloquante"))
    return _fait(f"{essayees} clé(s) essayée(s), {len(alertes)} à voir", {"essayees": essayees}, alertes, ok=essayees > 0)


def textes_du_site(ctx, cibles=None):
    """Les chiffres et les noms de la page « Comment ça marche » disent la vérité."""
    import effectif
    racine, alertes = Path(ctx["racine"]), []
    page = (racine / "site" / "fonctionnement.html").read_text(encoding="utf-8")
    annonces = {int(x) for x in re.findall(r"(\d+) agents IA", page)}
    if annonces != {effectif.AGENTS_ORIGINE}:
        alertes.append(_alerte("nombre d'agents faux", f"{sorted(annonces)} annoncés, {effectif.AGENTS_ORIGINE} d'origine", "site/fonctionnement.html"))
    table = (racine / "site" / "conseil.js").read_text(encoding="utf-8")
    import gaia
    absents = [n for n in [*gaia.AGENTS.values(), "GAIA", "HADES", "ÉCHO", "PHÉMÉ"] if f"nom:'{n}'" not in table]
    if absents:
        alertes.append(_alerte("agent absent de l'organigramme", ", ".join(absents), "site/conseil.js"))
    return _fait("textes comparés au code", {"annonces": sorted(annonces)}, alertes)


def restauration(ctx, cibles=None):
    """Essai réel : la copie de secours de GitLab est téléchargée, ses fiches sont relues et comptées."""
    import tempfile
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        r = subprocess.run(["git", "clone", "-q", "--depth", "1", ctx.get("secours") or "https://gitlab.com/HARRYSONF0RD/Nacpedia.git", d + "/copie"],
                           capture_output=True, text=True, encoding="utf-8", timeout=900, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
        if r.returncode:
            return _fait("copie de secours illisible", {}, [_alerte("copie de secours illisible", r.stderr[-200:], gravite="bloquante")], ok=False)
        la = sum(1 for _ in fiches(d + "/copie"))
        images = (Path(d) / "copie" / "site" / "images").is_dir()
    ici = sum(1 for _ in fiches(ctx["racine"]))
    mauvais = la < ici * 0.95 or not images
    return _fait(f"copie de secours relue : {la} fiches sur {ici}", {"fiches": la},
                 [_alerte("copie de secours incomplète", f"{la} fiches sur {ici}", gravite="bloquante")] if mauvais else [])


# --- Chaque trimestre --------------------------------------------------------------------------------------------------

def sources_sures(ctx, cibles=None):
    """Chaque site de la liste blanche répond encore ; aucun n'est aussi en liste noire."""
    d = json.loads((Path(ctx["racine"]) / "data" / "liste-blanche.json").read_text(encoding="utf-8"))["domaines"]
    noms_ = [x["domaine"] if isinstance(x, dict) else x for x in d]
    etats = _etats([f"https://{n}/" for n in noms_], ctx.get("etat_lien") or _etat_lien)
    morts, muets = [n for n in noms_ if etats.get(f"https://{n}/") == "mort"], sum(e == "muet" for e in etats.values())
    alertes = [_alerte("site de la liste blanche introuvable", n, n) for n in morts]
    alertes += [_alerte("site dans les deux listes", n, n, "bloquante") for n in noms_ if web.en_liste_noire(f"https://{n}/")]
    return _fait(f"{len(noms_)} sites, {len(morts)} introuvable(s), {muets} sans réponse", {"sites": len(noms_)}, alertes, ok=muets < len(noms_) * 0.8)


def limites_de_valeurs(ctx, cibles=None):
    """Les plages de valeurs acceptées ont moins de 6 mois (le fichier est protégé : Harry valide)."""
    g = json.loads((Path(ctx["racine"]) / "reference" / "plages-valides.json").read_text(encoding="utf-8"))["genere"]
    vieux = date.fromisoformat(g) < date.fromisoformat(_jour(ctx)) - timedelta(days=183)
    return _fait(f"plages du {g}", {"genere": g}, [_alerte("plages de valeurs à régénérer", g)] if vieux else [])


def versions_logiciels(ctx, cibles=None):
    """Versions des actions GitHub utilisées, comparées à la dernière publiée."""
    vues = {}
    for w in (Path(ctx["racine"]) / ".github" / "workflows").glob("*.yml"):
        vues.update(re.findall(r"uses: ([\w-]+/[\w-]+)@v(\d+)", w.read_text(encoding="utf-8")))
    n, alertes = 0, []
    for a, v in vues.items():
        r = subprocess.run(["gh", "api", f"repos/{a}/releases/latest", "-q", ".tag_name"], capture_output=True, text=True, encoding="utf-8")
        m = re.match(r"v?(\d+)", r.stdout.strip()) if not r.returncode else None
        n += bool(m)
        if m and int(m[1]) > int(v) + 1:
            alertes.append(_alerte("logiciel à mettre à jour", f"{a} : v{v} → v{m[1]}", a))
    return _fait(f"{n} logiciels comparés", {"compares": n}, alertes, ok=n > 0)


def poids_du_site(ctx, cibles=None):
    """Poids du code et des images ; accessibilité de base (langue, titre, texte des images)."""
    site = Path(ctx["racine"]) / "site"
    code = sum(f.stat().st_size for f in site.glob("*.*"))
    images = [f for f in (site / "images").glob("*") if f.is_file()]
    lourdes = [f.name for f in images if f.stat().st_size > 1_500_000]
    avant = _lire(ctx, "etat/entretien/poids.json", {}) or {}
    alertes = [_alerte("image trop lourde", ", ".join(lourdes[:8]))] if lourdes else []
    if avant.get("code") and code > avant["code"] * 1.2:
        alertes.append(_alerte("code alourdi de plus de 20 %", f"{avant['code'] // 1024} → {code // 1024} Ko"))
    for h in site.glob("*.html"):
        t = h.read_text(encoding="utf-8")
        d = [x for x, ok in (("langue", 'lang="fr"' in t), ("titre", "<title>" in t), ("texte d'image", not re.search(r"<img(?![^>]*\balt=)[^>]*>", t))) if not ok]
        if d:
            alertes.append(_alerte("accessibilité", f"manque : {', '.join(d)}", h.name))
    _ecrire(ctx, "etat/entretien/poids.json", {"vu_le": _jour(ctx), "code": code, "images": len(images)})
    return _fait(f"code {code // 1024} Ko, {len(images)} images", {"code": code}, alertes)


def examens(ctx, cibles=None):
    """Rappel : les examens eux-mêmes sont relus par le fondateur, jamais par une IA."""
    r = subprocess.run(["git", "log", "-1", "--format=%cs", "--", "tests/test_briques.py", "reference/examens.json"], cwd=ctx["racine"],
                       capture_output=True, text=True, encoding="utf-8")
    d = r.stdout.strip()
    if not d:
        return _fait("date des examens inconnue", {}, ok=False)
    vieux = date.fromisoformat(d) < date.fromisoformat(_jour(ctx)) - timedelta(days=90)
    return _fait(f"examens du {d}", {"date": d}, [_alerte("examens à relire par le fondateur", d)] if vieux else [])


# --- Tâche ajoutée par vote : une question posée régulièrement à un agent -----------------------------------------------

DONNEES = {"nuits": "etat/derniere-session.json", "stats": "etat/stats/derniere.json", "taches": "etat/taches.json", "alertes": "etat/entretien/alertes.json"}
SCHEMA_VEILLE = {"type": "object", "required": ["constats"], "additionalProperties": False, "properties": {"constats": {
    "type": "array", "maxItems": 5, "items": {"type": "object", "required": ["sujet", "detail"], "additionalProperties": False,
                                              "properties": {"sujet": {"type": "string", "minLength": 3, "maxLength": 80},
                                                             "detail": {"type": "string", "minLength": 10, "maxLength": 300}}}}}}


def veille_ia(ctx, tache):
    from agent import Agent
    donnees = json.dumps(_lire(ctx, DONNEES[tache["donnees"]], {}), ensure_ascii=False)[:9000]
    r = Agent(tache["agent"], tache["responsable"], SCHEMA_VEILLE,
              consigne=f"TÂCHE RÉGULIÈRE adoptée par vote : {tache['question']}\nCite seulement ce que les données montrent ; une liste vide est une "
                       "bonne réponse.").lancer({"donnees": donnees}, demander=ctx["demander"], racine=ctx["racine"])
    c = r["sortie"]["constats"]
    return _fait(f"{len(c)} constat(s)", {"moteur": r["moteur"]}, [_alerte(x["sujet"], x["detail"], gravite="info") for x in c])


ACTIONS = {f.__name__: f for f in (
    copies, fiches_conformes, examen_outils, liens, noms, cites, signalements, file_especes, preuves_script, preuves_ia, reverification, passages_publics,
    recettes_en_direct, photos_presentes, affichage, liste_europeenne, licences, quotas_moteurs, cles, textes_du_site, restauration,
    sources_sures, limites_de_valeurs, versions_logiciels, poids_du_site, examens)}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) == 2 and sys.argv[1] in ACTIONS:
        import session
        r = ACTIONS[sys.argv[1]]({"racine": RACINE, "date": datetime.now(timezone.utc).isoformat(), "config": session.config(), "demander": None})
        print(json.dumps({**r, "alertes": r["alertes"][:15], "total_alertes": len(r["alertes"])}, ensure_ascii=False, indent=1))
    else:
        print(__doc__, "\nActions :", ", ".join(ACTIONS))
