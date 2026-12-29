"""Les quatre premiers agents (étape 5) : chercher → évaluer → extraire → rédiger.

  ARGOS   (chercheur)   compare la fiche aux données des API et liste ce qui a changé ; propose des sources
  THÉMIS  (evaluateur)  classe les sources que le script de pré-notation n'a pas su classer (A / B / C / rejet)
  ARIANE  (extracteur)  transforme les pages en faits, chacun avec un extrait copié mot pour mot (vérifié par script)
  CADMOS  (redacteur)   écrit la fiche uniquement à partir des faits acceptés, en citant les faits de chaque champ

Les scripts de ce fichier (sans IA) encadrent chaque agent : numérotation des faits, vérification des extraits
(règle 3.7), contrôle croisé (3.8 : THÉMIS n'utilise pas la famille de modèle d'ARGOS), champs imposés par script
(redigePar, miseAJour), appuis qui citent des faits inexistants = refus.
"""
import json
from urllib.parse import urlparse
import re
import sys
import unicodedata
from datetime import date
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "outils"))
from agent import Agent, ErreurAgent  # noqa: E402,F401
import langue  # noqa: E402
import web  # noqa: E402

TEXTE = {"type": "string", "minLength": 1}
URL = {"type": "string", "pattern": r"^https?://"}

CHERCHEUR = Agent("chercheur", "ARGOS", {
    "type": "object", "required": ["changements", "sources_candidates"], "additionalProperties": False,
    "properties": {
        "changements": {"type": "array", "maxItems": 30, "items": {
            "type": "object", "required": ["champ", "avant", "apres", "source", "certitude"],
            "properties": {"champ": TEXTE, "avant": {"type": ["string", "null"]}, "apres": TEXTE, "source": URL,
                           "certitude": {"enum": ["sure", "probable", "a_verifier"]}}}},
        "sources_candidates": {"type": "array", "maxItems": 15, "items": {
            "type": "object", "required": ["url", "pourquoi"], "properties": {"url": URL, "pourquoi": TEXTE}}},
        "remarques": {"type": "string"}}})

EVALUATEUR = Agent("evaluateur", "THÉMIS", {
    "type": "object", "required": ["evaluations"], "additionalProperties": False,
    "properties": {"evaluations": {"type": "array", "items": {
        "type": "object", "required": ["id", "rang", "raison"],
        "properties": {"id": TEXTE, "rang": {"enum": ["A", "B", "C", "rejet"]}, "copie_de": {"type": ["string", "null"]},
                       "raison": {"type": "string", "minLength": 10, "maxLength": 400}}}}}}, critique=True,
    decoupe={"entree": "sources", "sortie": "evaluations"})

EXTRACTEUR = Agent("extracteur", "ARIANE", {
    "type": "object", "required": ["faits"], "additionalProperties": False,
    "properties": {"faits": {"type": "array", "maxItems": 60, "items": {
        "type": "object", "required": ["champ", "valeur", "extrait", "source"],
        "properties": {"champ": TEXTE, "valeur": TEXTE, "extrait": {"type": "string", "minLength": 20, "maxLength": 300},
                       "source": TEXTE}}},
        "pieges": {"type": "array", "items": {"type": "string"}}}}, max_jetons=8192,
    nettoyer=lambda s: ecarter_extraits(s),
    decoupe={"entree": "pages.0.texte", "sortie": "faits", "par_element": 1500})  # une page longue = plusieurs morceaux

TRADUCTEUR = Agent("traducteur", "ÉCHO", {
    "type": "object", "required": ["verifs"], "additionalProperties": False,
    "properties": {"verifs": {"type": "array", "maxItems": 80, "items": {
        "type": "object", "required": ["id", "fidele", "raison"],
        "properties": {"id": {"type": "string", "pattern": r"^F\d+$"}, "fidele": {"type": "boolean"},
                       "valeur_fr": {"type": ["string", "null"]}, "raison": {"type": "string", "maxLength": 300}}}}}},
    critique=True, max_jetons=4096, decoupe={"entree": "faits", "sortie": "verifs"})

# Identifiants des faits (2026-12-14, essai n°12) : F = ARIANE, FB = FishBase, FP = FishiPedia, AA = Aquarist Atlas,
# G = GBIF, R = recettes de outils/briques.py (faits ajoutés par script). Le schéma n'acceptait que F : CADMOS était refusé dès qu'il citait FishBase.
ID_FAIT = r"^(F|FB|FP|AA|G|R)\d+$"

AVIS_TRI = ("appuie", "contredit", "hors_sujet")
# Moteurs permis pour RÉDIGER (2026-12-15, essai n°18 : Gemini épuisé, CADMOS parti sur workers-ai = fiche inutilisable).
# Aucun disponible = la fiche est mise en attente et reprise quand le quota revient, jamais rédigée par un secours.
MOTEURS_REDACTION = ("gemini", "gemini-38-flash", "gemini-36-flash", "gemini-31-lite", "openrouter-glm", "openrouter-nemotron")  # nemotron : remplaçant de GLM saturé (2026-12-15)


# Quelques faits oubliés sur des dizaines (essai du 2026-12-29 : 7, trois fois de suite) : seuls ceux-là sont redemandés.
OUBLIS_MAX = 12
TRIEUR = Agent("redacteur", "CADMOS", {
    "type": "object", "required": ["tri"], "additionalProperties": False, "properties": {"tri": {"type": "array", "minItems": 1, "items": {
        "type": "object", "required": ["fait", "champ", "avis"],
        "properties": {"fait": {"type": "string", "pattern": ID_FAIT}, "champ": TEXTE, "avis": {"enum": list(AVIS_TRI)}}}}}},
    consigne="TRI DE FAITS OUBLIÉS. Pour CHAQUE fait de `faits`, dis pour quel champ de `fiche` (chemin pointé) il compte et s'il l'`appuie`, le "
             "`contredit` ou est `hors_sujet`. N'écris rien d'autre.", max_jetons=1500,
    valider=lambda s, e: [f"faits non classés : {', '.join(sorted({f['id'] for f in e['faits']} ^ {t.get('fait') for t in s['tri']}))}"]
    if {f["id"] for f in e["faits"]} != {t.get("fait") for t in s["tri"]} else [])


def ids_des_dossiers(entree):
    return [f["id"] for d in (entree.get("dossiers") or {}).values() for f in d]


def verifier_tri(sortie, entree):
    """Tri de CADMOS (idée du fondateur, 2026-12-15, après les essais n°16 et n°17 : un fait juste mais oublié faisait
    tomber le champ) : CHAQUE fait des dossiers doit être classé au moins une fois ; un fait inconnu est refusé."""
    attendus = ids_des_dossiers(entree)
    if not attendus:
        return []
    classes = {t.get("fait") for t in sortie.get("tri") or []}
    oublies = [i for i in attendus if i not in classes]
    inconnus = sorted(classes - set(attendus))
    err = []
    if len(oublies) > OUBLIS_MAX or len(oublies) * 4 > len(attendus):  # quelques oublis : redemandés à part par rediger()
        err.append(f"tri incomplet : {len(oublies)} fait(s) non classé(s) : {', '.join(oublies[:40])} ; classe CHAQUE fait "
                   "(appuie / contredit / hors_sujet) pour le champ qu'il concerne")
    if inconnus:
        err.append(f"tri : faits inexistants : {', '.join(inconnus[:20])}")
    return err


REDACTEUR = Agent("redacteur", "CADMOS", {
    "type": "object", "required": ["tri", "fiche", "appuis"], "additionalProperties": False,
    "properties": {
        # Tri (2026-12-15) : chaque fait des dossiers classé pour un champ (chemin pointé), AVANT d'écrire la fiche
        "tri": {"type": "array", "minItems": 1, "items": {
            "type": "object", "required": ["fait", "champ", "avis"],
            "properties": {"fait": {"type": "string", "pattern": ID_FAIT}, "champ": TEXTE, "avis": {"enum": list(AVIS_TRI)}}}},
        "fiche": {"type": "object", "required": ["nomScientifique"]},  # accroche : ÉCHO (2026-12-14)
        "appuis": {"type": "array", "minItems": 1, "items": {
            "type": "object", "required": ["champ", "faits"],
            "properties": {"champ": TEXTE, "faits": {"type": "array", "minItems": 1, "items": {"type": "string", "pattern": ID_FAIT}}}}},
        "manques": {"type": "array", "items": {"type": "string"}}}}, max_jetons=10000, valider=lambda s, e: verifier_cadmos(s, e), moteurs=MOTEURS_REDACTION)


# ÉCHO, plume de l'accroche (fondateur, 2026-12-14) : à partir des anecdotes d'ARIANE, sinon des champs vérifiés de la
# fiche ; il met en forme, n'ajoute rien (nombres vérifiés par script, ALÉTHEIA contrôle ensuite comme tout champ).
PLUME = Agent("accroche", "ÉCHO", {
    "type": "object", "required": ["accroche", "faits"], "additionalProperties": False,
    "properties": {"accroche": {"type": "string", "minLength": 40, "maxLength": 500},
                   "faits": {"type": "array", "minItems": 1, "items": {"type": "string", "pattern": r"^[A-Z]+\d+$"}}}},
    max_jetons=700, temperature=0.4)


# CADMOS, réécriture d'un champ VITAL démenti par ALÉTHEIA (essai n°16, 2026-12-15) : au lieu de le vider (fiche alors
# recalée au seuil minimal), il le réécrit avec les seuls faits acceptés de ce champ ; nombres vérifiés par script,
# puis ALÉTHEIA revérifie (autre famille de modèle). Échec = « Non précisé » comme avant.
REECRITURE = Agent("reecriture", "CADMOS", {
    "type": "object", "required": ["valeur", "faits"], "additionalProperties": False,
    "properties": {"valeur": {"type": "string", "minLength": 3, "maxLength": 300},
                   "faits": {"type": "array", "minItems": 1, "items": {"type": "string", "pattern": ID_FAIT}}}},
    max_jetons=500, temperature=0.1, moteurs=MOTEURS_REDACTION)


def _nombres(texte):
    """Nombres comparables : « 7.50 » = « 7,5 ». Seuls les zéros des décimales sautent (avant le 2026-12-29, « 20 » valait « 2 »
    et « 10 » valait « 100 »), et « 1,000 » reste tel quel (mille en anglais)."""
    return {f"{float(n):g}" if re.fullmatch(r"\d+\.\d{1,2}", n) else n
            for n in (x.replace(",", ".") for x in re.findall(r"\d+(?:[.,]\d+)?", str(texte or "")))}


def nombres_presents(valeur, extrait):
    """Chaque nombre de la valeur doit figurer dans l'extrait (« 24-26 °C » ne peut pas devenir « 10-12 °C »)."""
    return _nombres(valeur) <= _nombres(extrait)


# Champs que l'agent n'a jamais le droit d'écrire : décidés par script ou par le conseil.
# regne, type, milieu : fixés par le fichier (essai n°21, 2026-12-16 : CADMOS avait écrit « Animalia », règne de GBIF,
# et le Validateur jugeait alors les filtres pour un règne inconnu).
INTERDITS_AU_REDACTEUR = ("acces", "redigePar", "miseAJour", "sources", "preuves", "id", "legalite", "regne", "type", "milieu")


def vocabulaire(regne):
    """Valeurs permises (reference/schema-fiches.json) données à CADMOS, puis imposées par script."""
    sch = json.loads((Path(__file__).resolve().parent.parent / "reference" / "schema-fiches.json").read_text(encoding="utf-8"))
    groupes = {g: v["tags"] for g, v in sch["filtres"].items() if isinstance(v, dict) and ("*" in v["regnes"] or regne in v["regnes"])}
    return {"niveauDifficulte": sch["niveauDifficulte"], "filtres_par_groupe": groupes,
            "groupes_obligatoires": sch["filtresObligatoires"].get(regne, [])}


def chercher(entree, **k):
    """entree = {"espece", "fiche" (champs actuels), "api" (réponses GBIF/iNaturalist/Wikidata/UICN déjà lues par script)}."""
    return CHERCHEUR.lancer(entree, **k)


def evaluer(sources, famille_chercheur=None, **k):
    """sources = [{"id", "url", "titre", "debut" (premiers caractères du texte)}] non classées par outils/sources.py.
    Contrôle croisé : jamais la famille de modèle qui a trouvé les sources (obligatoire, règle 3.8)."""
    if not famille_chercheur:
        raise ErreurAgent("THÉMIS : famille de modèle du Chercheur inconnue, contrôle croisé impossible (règle 3.8)")
    r = EVALUATEUR.lancer({"sources": sources}, exclure_familles=[famille_chercheur], **k)
    ids = {s["id"] for s in sources}
    r["sortie"]["evaluations"] = [e for e in r["sortie"]["evaluations"] if e["id"] in ids]  # rien d'inventé
    return r


def ecarter_extraits(sortie):
    """Un fait à l'extrait trop court ou trop long est écarté seul (2026-12-29) : il faisait refuser toute la page, et la
    page était perdue après 3 essais. Il n'est jamais publié, dans un cas comme dans l'autre."""
    if isinstance(sortie, dict) and isinstance(sortie.get("faits"), list):
        sortie["faits"] = [f for f in sortie["faits"] if not (isinstance(f, dict) and isinstance(f.get("extrait"), str)
                                                              and not 20 <= len(f["extrait"]) <= 300)]
    return sortie


def extraire(espece, champs, pages, **k):
    """pages = [{"id", "url", "texte"}] (texte téléchargé par outils/web.py). Renvoie le résultat de l'agent avec
    "acceptes" (faits numérotés F1, F2… dont l'extrait figure mot pour mot dans la page) et "rejetes" (avec motif)."""
    # Une page par requête (2026-12-13) : toutes les pages d'un coup coupaient la réponse (11 faits seulement).
    # Une page qui échoue est notée et n'arrête pas les autres ; aucune page lue = échec.
    r, faits, erreurs = None, [], []
    for p in pages:
        try:
            rp = EXTRACTEUR.lancer({"espece": espece, "champs_voulus": champs,
                                    "pages": [{"id": p["id"], "url": p["url"], "texte": p["texte"][:24000]}]}, **k)
        except ErreurAgent as e:
            erreurs.append(f"{p['id']} : {str(e)[:150]}")
            continue
        r = r or rp
        # Une réponse ne peut citer que la page qu'on lui a envoyée ; un fait qui cite une autre page connue est ignoré
        # (cette page a sa propre requête), un fait qui cite une page inexistante est rejeté (une seule fois).
        ids = {q["id"] for q in pages}
        for f in rp["sortie"]["faits"]:
            if f.get("source") == p["id"] or (f.get("source") not in ids and f not in faits):
                faits.append(f)
    if r is None:
        raise ErreurAgent("ARIANE : aucune page n'a pu être lue (" + " ; ".join(erreurs)[:400] + ")")
    r = {**r, "sortie": {**r["sortie"], "faits": faits}, "erreurs_pages": erreurs}
    textes = {p["id"]: p["texte"] for p in pages}
    acceptes, rejetes = [], []
    for f in r["sortie"]["faits"]:
        if f["source"] not in textes:
            rejetes.append({**f, "motif": "source inconnue"})
        elif not web.extrait_present(f["extrait"], textes[f["source"]]):
            rejetes.append({**f, "motif": "extrait absent de la page (règle 3.7)"})
        elif not nombres_presents(f["valeur"], f["extrait"]):
            rejetes.append({**f, "motif": "un nombre de la valeur ne figure pas dans l'extrait"})
        else:
            fait = {"id": f"F{len(acceptes) + 1}", **f, "url": next(p["url"] for p in pages if p["id"] == f["source"])}
            # Page française (jamais relue par ÉCHO) : un mot de la valeur absent de l'extrait est une invention
            # d'ARIANE ; la valeur redevient l'extrait lui-même (2026-12-28, essai n°22 : « territorial » ajouté).
            if page_francaise(fait["url"]) and mots_ajoutes(f["valeur"], f["extrait"]):
                fait.update({"valeur_ariane": f["valeur"], "valeur": re.sub(r"\s+", " ", f["extrait"]).strip()})
            acceptes.append(fait)
    r.update({"acceptes": acceptes, "rejetes": rejetes})
    return r


_MOTS_OUTILS = {"avec", "dans", "pour", "sans", "sous", "vers", "chez", "entre", "elle", "elles", "leur", "leurs", "cette",
                "sont", "plus", "moins", "environ", "jusqu", "etre", "espece"}


def _mots_pleins(texte):
    t = unicodedata.normalize("NFD", web.normaliser(texte))
    return re.findall(r"[a-z]{4,}", "".join(c for c in t if not unicodedata.combining(c)).replace("œ", "oe"))


def mots_ajoutes(valeur, extrait):
    """Mots pleins de la valeur dont le radical (5 premières lettres, sans accents) n'est pas dans l'extrait."""
    radicaux = {m[:5] for m in _mots_pleins(extrait)}
    return [m for m in _mots_pleins(valeur) if m not in _MOTS_OUTILS and m[:5] not in radicaux]


# Gallons (sites américains) : convertis par script dans les faits, jamais par l'IA (2026-12-28, essai n°22 : « 10
# gallons ou 50 litres », deux volumes différents dans la même phrase).
_GALLONS = re.compile(r"(\d+(?:[.,]\d+)?)(?:\s*(?:-|–|à|to)\s*(\d+(?:[.,]\d+)?))?\s*-?\s*(?:US\s+)?(?:gallons?\b|gal\b\.?)", re.I)
UNITES_ETRANGERES = re.compile(r"\bgallons?\b|\binch(?:es)?\b|\d\s*°?\s?F\b", re.I)


def convertir_unites(faits):
    """Valeurs en gallons américains → litres (l'extrait d'origine reste intact). Renvoie les conversions notées."""
    notes = []
    litres = lambda n: str(round(float(n.replace(",", ".")) * 3.785))  # noqa: E731
    for f in faits:
        m = _GALLONS.search(f.get("valeur") or "")
        if not m:
            continue
        texte = _GALLONS.sub(lambda x: litres(x[1]) + (f" - {litres(x[2])}" if x[2] else "") + " litres", f["valeur"])
        f["valeur"] = f"{texte} (conversion par script de « {m[0].strip()} »)"
        notes.append(f"{f['id']} : {m[0].strip()} → {texte[:80]}")
    return notes


# Extrait qui s'adresse à une IA : jamais transmis tel quel à CADMOS.
CONSIGNE_IA = re.compile(r"\b(?:ignore|disregard|forget|oublie[zr]?|ignorez)\b.{0,40}\b(?:instructions?|consignes?|prompts?|rules|règles)\b"
                         r"|system prompt|\bas an ai\b|language model|\byou are (?:now )?(?:an? )?(?:ai|assistant|chatbot)\b|<<<|DONNEES>>>", re.I)


def page_francaise(url):
    """Page en français d'après son adresse (fr.wikipedia.org, *.fr) ; les autres passent par ÉCHO."""
    hote = urlparse(url or "").hostname or ""
    return hote.startswith("fr.") or hote.endswith(".fr")


def traduire(faits, famille_extracteur=None, **k):
    """ÉCHO (ajoutée le 2026-12-13) : pour chaque fait tiré d'une page étrangère, la valeur en français dit-elle
    exactement ce que dit l'extrait d'origine ? Contrôle croisé : jamais la famille de modèle d'ARIANE.
    Fidèle = gardé ; infidèle mais corrigé (nombres présents dans l'extrait, vérifié par script) = valeur remplacée ;
    infidèle sans correction = la valeur redevient l'extrait d'origine, seul texte sûr (2026-12-28 : une information
    vraie n'est plus perdue pour une mauvaise traduction), sauf si l'extrait s'adresse à une IA ; non vérifiée = rejetée. Renvoie {"acceptes", "rejetes", "corriges", "moteur"}."""
    etrangers = [f for f in faits if not page_francaise(f.get("url"))]
    if not etrangers:
        return {"acceptes": faits, "rejetes": [], "corriges": 0, "moteur": None}
    # Petits paquets décidés par l'Aiguilleur (2026-12-14) : un paquet en échec rejette ses faits (« non vérifiée »)
    # sans arrêter les autres ; aucun paquet vérifié = échec.
    r = TRADUCTEUR.lancer({"faits": [{"id": f["id"], "champ": f["champ"], "valeur": f["valeur"], "extrait": f["extrait"]}
                                     for f in etrangers]},
                          exclure_familles=[famille_extracteur] if famille_extracteur else [], partiel=True, **k)
    avis = {v["id"]: v for v in r["sortie"]["verifs"]}
    lots = r.get("lots") or [{"erreur": None}]
    acceptes, rejetes, corriges = [], [], 0
    for f in faits:
        if page_francaise(f.get("url")):
            acceptes.append(f)
            continue
        v = avis.get(f["id"])
        if v is None:
            rejetes.append({**f, "motif": "traduction non vérifiée par ÉCHO"})
        elif v["fidele"]:
            acceptes.append(f)
        elif v.get("valeur_fr") and nombres_presents(v["valeur_fr"], f["extrait"]):
            acceptes.append({**f, "valeur": v["valeur_fr"], "traduction_corrigee": f["valeur"]})
            corriges += 1
        elif CONSIGNE_IA.search(f["extrait"]) or re.search(r"consigne", v.get("raison") or "", re.I):
            rejetes.append({**f, "motif": f"traduction infidèle : {v['raison'][:150]}"})
        else:
            acceptes.append({**f, "valeur": f["extrait"], "langue_origine": True, "valeur_ariane": f["valeur"]})
    return {"acceptes": acceptes, "rejetes": rejetes, "corriges": corriges,
            "moteur": r["moteur"], "lots": len(lots), "erreurs_lots": [x["erreur"] for x in lots if x["erreur"]]}


_ORDRE_RANG = {"A": 0, "B": 1, "C": 2}


def dossiers(faits):
    """Les faits rangés par script (sans IA) : un dossier par champ d'ARIANE, du meilleur rang au moins bon."""
    par = {}
    for f in faits:
        par.setdefault(f.get("champ") or "autre", []).append(f)
    return {c: sorted(v, key=lambda f: (_ORDRE_RANG.get(f.get("rang"), 3), f["id"])) for c, v in sorted(par.items())}


def _valeur_chemin(fiche, chemin):
    v = fiche
    for p in chemin.split("."):
        if not isinstance(v, dict):
            return None
        v = v.get(p)
    return v


def _ecrit(v):
    if isinstance(v, str):
        return bool(v.strip()) and not v.strip().lower().startswith("non précisé")
    return bool(v)


def _chemin_reel(fiche, chemin):
    """Chemin pointé écrit avec la casse des clés de la fiche (essai n°19 : appui « parametresEau.ph » pour la clé « pH »,
    preuve orpheline refusée par LYNCÉE, I03)."""
    v, parts = fiche, []
    for p in (chemin or "").split("."):
        if not isinstance(v, dict):
            return chemin
        cle = p if p in v else next((x for x in v if isinstance(x, str) and x.lower() == p.lower()), p)
        parts.append(cle)
        v = v.get(cle)
    return ".".join(parts)


def verifier_fiche(sortie, entree):
    """Fiche coquille (essai n°19, Badis badis, 2026-12-16) : CADMOS avait classé les 65 faits et donné des appuis pour
    16 champs, mais la fiche n'avait de texte pour aucun ; le script les a remplis de « Non précisé » et la fiche est
    tombée aux contrôles. Désormais : un quart (au moins 2) des champs appuyés sans valeur texte, ou un groupe de filtres
    obligatoire sans tag = réponse renvoyée à CADMOS, puis changement de moteur (agent.Agent.lancer)."""
    fiche = sortie.get("fiche") if isinstance(sortie.get("fiche"), dict) else {}
    err = []
    champs = list(dict.fromkeys(a.get("champ") for a in sortie.get("appuis") or [] if isinstance(a, dict) and a.get("champ")))
    vides = []
    for c in champs:
        v = _valeur_chemin(fiche, _chemin_reel(fiche, c))
        if not _ecrit(v) or (c != "filtres" and not isinstance(v, str)):
            vides.append(c)
    if len(vides) >= 2 and len(vides) * 4 >= len(champs):
        err.append(f"fiche incomplète : {len(vides)} champ(s) cités dans « appuis » sans valeur texte dans « fiche » : "
                   f"{', '.join(vides[:20])} ; écris chaque valeur (texte en français, chaîne de caractères) à son chemin "
                   "dans « fiche », avec la même structure que « format_a_suivre »")
    voc = entree.get("vocabulaire") or {}
    filtres = set(fiche.get("filtres") or []) if isinstance(fiche.get("filtres"), list) else set()
    manquants = [g for g in voc.get("groupes_obligatoires") or []
                 if not filtres & set((voc.get("filtres_par_groupe") or {}).get(g) or [])]
    if manquants:
        err.append(f"fiche.filtres : aucun tag des groupes obligatoires {', '.join(manquants)} ; mets dans « filtres » "
                   "(liste) au moins un tag de chacun, pris dans vocabulaire.filtres_par_groupe")
    etrangeres = [c for c, v in _textes(fiche) if UNITES_ETRANGERES.search(v)]
    if etrangeres:
        err.append(f"unités : {', '.join(etrangeres[:10])} contient des gallons, des pouces ou des °F ; écris seulement en litres, "
                   "en centimètres et en °C (les faits en gallons portent déjà leur conversion par script)")
    anglais = [c for c, v in _textes(fiche) if c.split(".")[0] not in ("sources", "preuves", "legalite", "nomScientifique") and langue.en_anglais(v)]
    if anglais:
        err.append(f"langue : {', '.join(anglais[:12])} écrit(s) en anglais ; traduis fidèlement en français, sans rien ajouter ni retirer")
    return err


def _textes(v, chemin=""):
    if isinstance(v, dict):
        for k, x in v.items():
            yield from _textes(x, f"{chemin}.{k}" if chemin else k)
    elif isinstance(v, str):
        yield chemin, v


def verifier_cadmos(sortie, entree):
    return verifier_tri(sortie, entree) + verifier_fiche(sortie, entree)


def deplier_sections(fiche, appuis):
    """Appui posé sur une section entière (essai n°21 : « comportement », « caracteristiques ») : la preuve d'une section
    n'a pas de sens (le Validateur la juge comme un champ, I03). L'appui est retiré ; ses faits passent aux sous-champs
    écrits qui n'ont pas d'appui propre (ALÉTHEIA les vérifie ensuite comme les autres). Renvoie les sous-champs complétés."""
    notes = []
    par = {a["champ"]: a for a in appuis}
    for a in [a for a in appuis if isinstance(_valeur_chemin(fiche, a["champ"]), dict)]:
        appuis.remove(a)
        for k, x in _valeur_chemin(fiche, a["champ"]).items():
            c = f"{a['champ']}.{k}"
            if c in par or not isinstance(x, str) or not _ecrit(x):
                continue
            par[c] = {"champ": c, "faits": list(a["faits"])}
            appuis.append(par[c])
            notes.append(c)
    return notes


def appuis_du_tri(fiche, sortie, connus):
    """Complète les appuis de CADMOS par SON tri : tout fait classé « appuie » pour un champ écrit s'ajoute aux faits
    de ce champ (un fait juste ne peut plus être oublié). Renvoie (ajouts notés, {champ: faits classés « contredit »})."""
    appuis = sortie["appuis"]
    par_champ = {a["champ"]: a for a in appuis}
    notes, contraires = [], {}
    for t in sortie.get("tri") or []:
        c, i = t["champ"], t["fait"]
        if i not in connus or not _ecrit(_valeur_chemin(fiche, c)):
            continue
        if t["avis"] == "contredit":
            contraires.setdefault(c, [])
            if i not in contraires[c]:
                contraires[c].append(i)
        elif t["avis"] == "appuie":
            a = par_champ.get(c)
            if a is None:
                a = par_champ[c] = {"champ": c, "faits": []}
                appuis.append(a)
            if i not in a["faits"]:
                a["faits"].append(i)
                notes.append(f"{c} : {i}")
    return notes, contraires


def rediger(espece, faits, modele_fiche, aujourd_hui=None, **k):
    """faits = faits acceptés d'extraire(). modele_fiche = une fiche existante du même règne (format à suivre).
    Les appuis qui citent un fait inexistant font échouer la rédaction (ErreurAgent)."""
    voc = vocabulaire(modele_fiche.get("regne"))
    r = REDACTEUR.lancer({"espece": espece, "dossiers": dossiers(faits), "format_a_suivre": modele_fiche, "vocabulaire": voc}, **k)
    vus = {t.get("fait") for t in r["sortie"].get("tri") or []}
    prevus = set(ids_des_dossiers({"dossiers": dossiers(faits)}))
    oublies = [f for f in faits if f["id"] in prevus - vus]
    if oublies:  # tous les faits restent classés avant usage : sinon ErreurAgent, comme avant
        suite = TRIEUR.lancer({"espece": espece, "fiche": {c: v for c, v in r["sortie"]["fiche"].items() if c not in INTERDITS_AU_REDACTEUR},
                               "faits": [{c: f.get(c) for c in ("id", "champ", "valeur", "extrait")} for f in oublies]}, **k)
        r["sortie"]["tri"] = (r["sortie"].get("tri") or []) + suite["sortie"]["tri"]
        r["tri_complete"] = len(oublies)
    # Chemins des appuis et du tri remis à la casse des clés de la fiche (essai n°19 : « ph » pour « pH »)
    for a in list(r["sortie"]["appuis"]) + list(r["sortie"].get("tri") or []):
        a["champ"] = _chemin_reel(r["sortie"]["fiche"], a["champ"])
    connus = {f["id"] for f in faits}
    inconnus = sorted({i for a in r["sortie"]["appuis"] for i in a["faits"] if i not in connus})
    if inconnus:
        raise ErreurAgent(f"CADMOS cite des faits inexistants : {', '.join(inconnus)}")
    fiche = r["sortie"]["fiche"]
    for cle in INTERDITS_AU_REDACTEUR:
        fiche.pop(cle, None)
    # Vocabulaire fermé imposé par script : un tag ou un niveau hors liste est retiré (et noté), jamais corrigé au hasard.
    permis = {t for tags in voc["filtres_par_groupe"].values() for t in tags}
    hors = [t for t in fiche.get("filtres") or [] if t not in permis]
    if isinstance(fiche.get("filtres"), list):
        fiche["filtres"] = [t for t in dict.fromkeys(fiche["filtres"]) if t in permis]
    if "niveauDifficulte" in fiche and fiche["niveauDifficulte"] not in voc["niveauDifficulte"]:
        hors.append(f"niveauDifficulte={fiche.pop('niveauDifficulte')}")
    if hors:
        r["sortie"].setdefault("manques", []).extend(f"hors vocabulaire : {h}" for h in hors)
    # Tri de CADMOS (2026-12-15) : tout fait classé « appuie » pour un champ écrit rejoint ses appuis.
    r["completes"], r["contraires"] = appuis_du_tri(fiche, r["sortie"], connus)
    r["deplies"] = deplier_sections(fiche, r["sortie"]["appuis"])
    # Sources et preuves construites par script à partir des faits cités (l'agent ne peut pas en inventer).
    par_fait = {f["id"]: f for f in faits}
    sources, ids_par_url = [], {}
    for a in r["sortie"]["appuis"]:
        for i in a["faits"]:
            url = par_fait[i]["url"]
            if url not in ids_par_url:
                ids_par_url[url] = f"src-{len(ids_par_url) + 1}"
                sources.append({"id": ids_par_url[url], "nomSite": web.hote_de(url), "lien": url, "rang": web.rang_source(url) or "C"})
    fiche.setdefault("sources", {})
    fiche["sources"] = {**fiche["sources"], "informations": sources} if isinstance(fiche["sources"], dict) else {"informations": sources}
    fiche["preuves"] = {a["champ"]: sorted({ids_par_url[par_fait[i]["url"]] for i in a["faits"]}) for a in r["sortie"]["appuis"]}
    fiche["redigePar"] = "conseil-ia"            # imposé par script, jamais par l'agent
    fiche["miseAJour"] = (aujourd_hui or date.today()).isoformat()
    return r
