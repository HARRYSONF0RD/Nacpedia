"""Validateur des fiches (script sans IA, PLAN.md section 5) : il peut interrompre toute publication.

  python outils/validateur.py fiche <chemin.json> [--strict] [--liens]   une fiche (code 1 si refusée)
  python outils/validateur.py tout [--rapport <fichier.md>] [--liens]    audit de toutes les fiches de data/especes/
  python outils/validateur.py plages                                     reconstruit reference/plages-valides.json

Deux niveaux de règles :
- « base » : le format actuel des fiches (notes/schema-*.md, regles/regles-nacpedia.md § 2). Appliqué à toutes les fiches.
- « IA » : les ajouts du plan (≥ 6 sources dont ≥ 3 de la liste blanche, preuves, rang A, France + CITES, alt,
  miseAJour, redigePar, plages valides, liens vivants). Appliqué aux fiches marquées "redigePar": "conseil-ia",
  ou à toute fiche avec --strict.
Une fiche écrite par l'IA est refusée à la moindre erreur. Les fiches anciennes ne bloquent rien : leurs écarts
sont listés pour l'audit (le site en ligne n'est jamais bloqué par elles), sauf un défaut « critique » qui
casserait le site (champ lu par le site absent, doublon, eau salée dans un fichier d'eau douce).
Données de référence (protégées, Coffre-fort) : reference/schema-fiches.json, reference/plages-valides.json,
data/liste-blanche.json, data/liste-noire.json.
"""
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "outils"))
import langue  # noqa: E402
import web  # noqa: E402

ESPECES = RACINE / "data" / "especes"
SITE = RACINE / "site"
SCHEMA = RACINE / "reference" / "schema-fiches.json"
PLAGES = RACINE / "reference" / "plages-valides.json"
FICHIERS = ["poisson", "plantes", "terrarium", "amphibiens", "invertebres", "mammiferes", "oiseaux"]
# Champs lus directement par le site (app.js / portail.js) : absents = page cassée.
CHAMPS_SITE = ["nom", "nomScientifique", "regne", "type", "image", "famille", "genre"]
NOMBRE = re.compile(r"(?<![\w.,])(\d+(?:[.,]\d+)?)(?!\w)")
DATE_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")
ID_SOURCE = re.compile(r"^src-[a-z0-9-]+$")
# Sécurité (audit du 2026-12-13) : le site insère le texte des fiches dans la page (innerHTML). Une fiche écrite par l'IA
# à partir d'une page web piégée ne doit jamais contenir de balise, de lien javascript: ni d'attribut d'événement.
CODE_INJECTE = re.compile(r"<\s*[a-zA-Z/!?]|javascript\s*:|data\s*:\s*text/html|\bon[a-z]+\s*=|&#|&lt;|`", re.I)


def _charger(chemin):
    return json.loads(Path(chemin).read_text(encoding="utf-8"))


SCH = _charger(SCHEMA)


class Ecart:
    """Un manquement : code de règle, gravité (critique | erreur | conseil), niveau (base | ia), message."""

    def __init__(self, code, gravite, niveau, message):
        self.code, self.gravite, self.niveau, self.message = code, gravite, niveau, message

    def __repr__(self):
        return f"[{self.code} {self.gravite}] {self.message}"

    def dict(self):
        return {"code": self.code, "gravite": self.gravite, "niveau": self.niveau, "message": self.message}


# --- Outils ---------------------------------------------------------------------------------------

def _texte(v):
    return isinstance(v, str) and v.strip() != ""


def _valeur(fiche, chemin):
    v = fiche
    for k in chemin.split("."):
        if not isinstance(v, dict) or k not in v:
            return None
        v = v[k]
    return v


def _nombres(texte):
    return [float(n.replace(",", ".")) for n in NOMBRE.findall(str(texte or ""))]


def _type_borne(champ):
    c = champ.split(".")[-1].lower()
    if c.startswith("temperature"):
        return "temperature"
    return {"ph": "pH", "gh": "gh", "kh": "kh", "hygrometrie": "hygrometrie"}.get(c)


def phrases(texte):
    """Découpe en phrases (. ! ? … suivis d'un espace et d'une majuscule, ou fin du texte)."""
    t = re.sub(r"\s+", " ", texte or "").strip()
    morceaux = re.split(r"(?<=[.!?…])\s+(?=[«\"A-ZÀÂÉÈÊÎÔÛÇ])", t)
    return [m for m in morceaux if m.strip()]


def licence_acceptee(licence):
    """CC0, domaine public, CC BY, CC BY-SA ; GFDL seulement avec une licence CC ; jamais NC ni ND."""
    l = (licence or "").upper()
    if not l or "NON V" in l:
        return False
    if re.search(r"\bNC\b|\bND\b|NON[- ]COMMERCIAL|NO[- ]?DERIV", l):
        return False
    cc = bool(re.search(r"\bCC0\b|\bCC[- ]BY\b|CC BY-SA|DOMAINE PUBLIC|PUBLIC DOMAIN", l))
    if "GFDL" in l and not cc:
        return False
    return cc


def _photos(fiche):
    """Les 3 photos : (nom, chemin de l'image, crédit)."""
    sec = fiche.get("photosSecondaires") or {}
    credit = (fiche.get("sources") or {}).get("photo") or {}
    return [("principale", fiche.get("image"), credit),
            ("gauche", (sec.get("gauche") or {}).get("image"), sec.get("gauche") or {}),
            ("droite", (sec.get("droite") or {}).get("image"), sec.get("droite") or {})]


def _sources(fiche):
    infos = (fiche.get("sources") or {}).get("informations")
    return infos if isinstance(infos, list) else []


# --- Règles « base » (format actuel) --------------------------------------------------------------

def _chaines(v, chemin=""):
    if isinstance(v, dict):
        for k, x in v.items():
            yield from _chaines(x, f"{chemin}.{k}" if chemin else str(k))
    elif isinstance(v, list):
        for x in v:
            yield from _chaines(x, chemin)
    elif isinstance(v, str):
        yield chemin, v


def regles_base(fiche, fichier):
    e = []
    sch = SCH["fichiers"].get(fichier)
    if sch is None:
        return [Ecart("B00", "critique", "base", f"fichier de données inconnu : {fichier}")]
    for chemin, texte in _chaines(fiche):
        if CODE_INJECTE.search(texte):
            e.append(Ecart("B16", "critique", "base", f"code ou balise HTML interdit dans {chemin} (sécurité)"))

    for c in CHAMPS_SITE:
        if not _texte(fiche.get(c)):
            e.append(Ecart("B01", "critique", "base", f"champ lu par le site absent ou vide : {c}"))
    obligatoires = [c for c in SCH["communs"] if c not in sch.get("sans", [])]
    for c in obligatoires + list(sch["sections"]) + sch["textes"] + sch.get("champsEnPlus", []):
        if c not in fiche:
            if c not in CHAMPS_SITE:
                e.append(Ecart("B02", "erreur", "base", f"champ obligatoire absent : {c}"))
    for section, sous in sch["sections"].items():
        bloc = fiche.get(section)
        if isinstance(bloc, dict):
            for s in sous:
                if not _texte(bloc.get(s)):
                    e.append(Ecart("B03", "erreur", "base", f"{section}.{s} absent ou vide"))
    for c in sch["textes"]:
        if c in fiche and not _texte(fiche.get(c)):
            e.append(Ecart("B03", "erreur", "base", f"{c} vide"))

    ns, genre = fiche.get("nomScientifique") or "", fiche.get("genre") or ""
    if ns and genre and ns.split()[0] != genre:
        e.append(Ecart("B04", "erreur", "base", f"genre « {genre} » différent du 1er mot du nom scientifique « {ns.split()[0]} »"))
    if fiche.get("niveauDifficulte") not in SCH["niveauDifficulte"]:
        e.append(Ecart("B05", "erreur", "base", f"niveauDifficulte invalide : {fiche.get('niveauDifficulte')!r}"))
    if fiche.get("regne") not in sch["regne"]:
        e.append(Ecart("B05", "erreur", "base", f"regne {fiche.get('regne')!r} hors de {sch['regne']} pour {fichier}"))
    if "milieu" in sch and fiche.get("milieu") not in sch["milieu"]:
        gravite = "critique" if "sal" in str(fiche.get("milieu")).lower() else "erreur"
        e.append(Ecart("B06", gravite, "base", f"milieu {fiche.get('milieu')!r} interdit dans {fichier} (eau salée jamais avec l'eau douce)"))
    if "acces" in fiche and fiche["acces"] != "beta":
        e.append(Ecart("B07", "erreur", "base", f"acces doit valoir \"beta\" ou être absent, pas {fiche['acces']!r}"))

    # Accroche : 3 phrases
    if _texte(fiche.get("accroche")):
        n = len(phrases(fiche["accroche"]))
        if n != 3:
            e.append(Ecart("B08", "conseil", "base", f"accroche en {n} phrase(s) au lieu de 3"))
    # Filtres : vocabulaire fermé
    filtres = fiche.get("filtres")
    if not isinstance(filtres, list) or not filtres:
        e.append(Ecart("B09", "erreur", "base", "filtres absent ou vide (obligatoire)"))
    else:
        regne = fiche.get("regne")
        permis = {t for g in SCH["filtres"].values() if isinstance(g, dict)
                  and ("*" in g["regnes"] or regne in g["regnes"]) for t in g["tags"]}
        for t in filtres:
            if t not in permis:
                e.append(Ecart("B09", "erreur", "base", f"tag de filtre hors vocabulaire pour {regne} : {t!r}"))
        if len(set(filtres)) != len(filtres):
            e.append(Ecart("B09", "conseil", "base", "tag de filtre en double"))

    # Légalité
    leg = fiche.get("legalite")
    if isinstance(leg, dict):
        if not isinstance(leg.get("restrictions"), list):
            e.append(Ecart("B10", "erreur", "base", "legalite.restrictions doit être une liste"))
        else:
            for r in leg["restrictions"]:
                src = (r or {}).get("source") or {}
                if not (_texte((r or {}).get("pays")) and _texte(src.get("lien"))):
                    e.append(Ecart("B10", "erreur", "base", "restriction légale sans pays ou sans source (lien)"))
        for c in ("ailleurs", "capture", "avertissement"):
            if not _texte(leg.get(c)):
                e.append(Ecart("B10", "erreur", "base", f"legalite.{c} absent (dire aussi la limite de la vérification)"))

    # Sources
    infos = _sources(fiche)
    if len(infos) < 3:
        e.append(Ecart("B11", "erreur", "base", f"{len(infos)} source(s) d'information, minimum 3"))
    for s in infos:
        lien = (s or {}).get("lien") or ""
        if not (_texte((s or {}).get("nomSite")) and lien.startswith("https://")):
            e.append(Ecart("B11", "erreur", "base", f"source incomplète ou non HTTPS : {s}"))
        elif web.en_liste_noire(lien):
            e.append(Ecart("B12", "erreur", "base", f"source en liste noire : {lien}"))
    liens = [(s or {}).get("lien") for s in infos]
    for l, n in Counter(liens).items():
        if l and n > 1:
            e.append(Ecart("B11", "conseil", "base", f"source citée {n} fois : {l}"))

    # Photos : 3 exactement, fichier présent, crédit complet, licence acceptée, lien vers le fichier exact
    for nom, image, credit in _photos(fiche):
        if not _texte(image):
            e.append(Ecart("B13", "erreur", "base", f"photo {nom} absente"))
            continue
        if not (SITE / image).is_file():
            e.append(Ecart("B13", "erreur", "base", f"photo {nom} introuvable : site/{image}"))
        for c in ("auteur", "licence"):
            if not _texte(credit.get(c)):
                e.append(Ecart("B14", "erreur", "base", f"photo {nom} : {c} absent"))
        lien = credit.get("lien") or ""
        if not licence_acceptee(credit.get("licence")):
            e.append(Ecart("B14", "erreur", "base", f"photo {nom} : licence non acceptée ou non vérifiée ({credit.get('licence')!r})"))
        if not lien:
            e.append(Ecart("B14", "erreur", "base", f"photo {nom} : lien vers le fichier absent"))
        elif "Category:" in lien or "Catégorie:" in lien:
            e.append(Ecart("B14", "erreur", "base", f"photo {nom} : le crédit pointe vers une catégorie, pas vers le fichier"))
    images = [i for _, i, _ in _photos(fiche) if i]
    if len(set(images)) != len(images):
        e.append(Ecart("B13", "erreur", "base", "la même image est utilisée deux fois"))

    # Légendes des photos secondaires
    plante = fiche.get("regne") == "Plantes"
    for cote in ("gauche", "droite"):
        leg_photo = ((fiche.get("photosSecondaires") or {}).get(cote) or {}).get("legende") or ""
        if not leg_photo.strip():
            e.append(Ecart("B15", "erreur", "base", f"photo {cote} : légende vide"))
            continue
        bas = leg_photo.lower()
        for mot in SCH["legendesInterdites"]:
            if re.search(r"(?<!\w)" + re.escape(mot) + r"(?!\w)", bas):
                e.append(Ecart("B15", "conseil", "base", f"photo {cote} : la légende décrit le cadrage (« {leg_photo} ») : variété, mâle/femelle vérifié ou nom scientifique seulement"))
                break
        if plante and re.search(r"\b(mâle|femelle)\b", bas):
            e.append(Ecart("B15", "erreur", "base", f"photo {cote} : mâle/femelle interdit pour une plante"))
    return e


# --- Règles « IA » (ajouts du plan) ---------------------------------------------------------------

def _plages():
    try:
        return _charger(PLAGES)["plages"]
    except (OSError, ValueError, KeyError):
        return {}


def senat_fiable(decisions, champ):
    """Vrai si la source porte un vote « fiable » complet du Sénat pour ce champ (votes « n/m » avec n ≥ 2, date)."""
    for d in decisions if isinstance(decisions, list) else []:
        if not isinstance(d, dict) or d.get("champ") != champ or d.get("issue") != "fiable" or not d.get("date"):
            continue
        m = re.match(r"^(\d+)/(\d+)$", str(d.get("votes") or ""))
        if m and int(m.group(1)) >= 2 and int(m.group(1)) <= int(m.group(2)):
            return True
    return False


def senat_renforce(decisions, champ):
    """Vote RENFORCÉ (santé, alimentation sans rang A ; fondateur, 2026-12-14) : 5 oui sur 5, rien de moins. Jamais la légalité."""
    return champ.split(".")[0] in SCH["sujetsRangA"]["voteRenforce"] and any(
        isinstance(d, dict) and d.get("champ") == champ and d.get("issue") == "fiable" and d.get("date")
        and d.get("renforce") is True and d.get("votes") == "5/5" for d in (decisions if isinstance(decisions, list) else []))


def regles_ia(fiche, fichier, liens=False):
    e = []
    infos = _sources(fiche)

    # ≥ 6 sources dont ≥ 3 domaines de la liste blanche (rang A/B, non suspendus), indépendants
    if len(infos) < 6:
        e.append(Ecart("I01", "erreur", "ia", f"{len(infos)} sources, minimum 6 pour une nouvelle fiche"))
    par_id, domaines_ok = {}, set()
    par_senat = {(s or {}).get("id"): (s or {}).get("senat") for s in infos}
    for s in infos:
        lien = (s or {}).get("lien") or ""
        entree = web.entree_liste_blanche(lien)
        rang_reel = web.rang_source(lien)
        if rang_reel in ("A", "B"):
            domaines_ok.add(web.organisme(entree["domaine"]))
        sid, rang = (s or {}).get("id"), (s or {}).get("rang")
        if not (isinstance(sid, str) and ID_SOURCE.match(sid)):
            e.append(Ecart("I02", "erreur", "ia", f"source sans identifiant src-… : {lien}"))
        elif sid in par_id:
            e.append(Ecart("I02", "erreur", "ia", f"identifiant de source en double : {sid}"))
        else:
            par_id[sid] = (lien, rang_reel, web.organisme(entree["domaine"] if entree else lien))
        if rang != rang_reel and not (rang == "C" and rang_reel is None):
            e.append(Ecart("I02", "erreur", "ia", f"rang déclaré {rang!r} ≠ rang de la liste blanche {rang_reel!r} : {lien}"))
    if len(domaines_ok) < 3:
        e.append(Ecart("I01", "erreur", "ia", f"{len(domaines_ok)} organisme(s) de la liste blanche (rang A/B), minimum 3 indépendants (les versions de Wikipédia comptent pour un)"))

    # Preuves : chaque entrée -> appui pondéré par le rang (A = 1, B = 1/2, C = 1/3, total ≥ 1, web.appui) ; rang A pour santé/alimentation/réglementation
    preuves = fiche.get("preuves")
    if not isinstance(preuves, dict) or not preuves:
        e.append(Ecart("I03", "erreur", "ia", "champ preuves absent ou vide"))
        preuves = {}
    prefixes = SCH["sujetsRangA"]["prefixes"]
    for chemin, ids in preuves.items():
        if _valeur(fiche, chemin) is None:
            e.append(Ecart("I03", "erreur", "ia", f"preuves : le champ « {chemin} » n'existe pas dans la fiche"))
        if not isinstance(ids, list):
            e.append(Ecart("I03", "erreur", "ia", f"preuves.{chemin} doit être une liste d'identifiants"))
            continue
        inconnus = [i for i in ids if i not in par_id]
        if inconnus:
            e.append(Ecart("I03", "erreur", "ia", f"preuves.{chemin} : source(s) inconnue(s) {inconnus}"))
        connus = [par_id[i] for i in ids if i in par_id]
        ok, _, meilleur = web.appui([(rang, d) for _, rang, d in connus])
        # Vote du Sénat (fondateur, 2026-12-14, outils/senat.py) : une source jugée fiable SUR CE CHAMP par 2 sénateurs
        # sur 3 (passages de la page vérifiés par script) suffit, quel que soit son rang. Décision écrite sur la source.
        if not ok and any(senat_fiable(par_senat.get(i), chemin) for i in ids if i in par_id):
            ok = True
        # Niveau de difficulté (fondateur, 2026-12-13) : il varie de toute façon selon les sources ; une seule source
        # de rang B suffit s'il n'y en a pas d'autre, jamais une source de rang C seule.
        if chemin == "niveauDifficulte" and any(r in ("A", "B") for r in meilleur.values()):
            ok = True
        if not ok:
            e.append(Ecart("I03", "erreur", "ia", f"preuves.{chemin} : appui insuffisant ({web.decrire_appui(meilleur)}) ; il faut 1 source de rang A, ou 2 de rang B, ou 3 de rang C (organismes indépendants)"))
        if any(chemin == p or chemin.startswith(p + ".") for p in prefixes) and not any(r == "A" for _, r, _ in connus) \
                and not any(senat_renforce(par_senat.get(i), chemin) for i in ids if i in par_id):
            e.append(Ecart("I04", "erreur", "ia", f"preuves.{chemin} : aucune source de rang A (santé, alimentation, réglementation)"))
    for oblig in ("alimentation", "legalite"):
        if not any(c == oblig or c.startswith(oblig + ".") for c in preuves):
            e.append(Ecart("I04", "erreur", "ia", f"preuves : aucune entrée pour « {oblig} »"))

    # Langue : une fiche écrite par les IA est en français (2026-12-29)
    for chemin, texte in langue.textes_fiche(fiche):
        if langue.en_anglais(texte):
            e.append(Ecart("I10", "erreur", "ia", f"{chemin} : écrit en anglais"))

    # Réglementation : France + CITES
    leg = fiche.get("legalite") or {}
    fr, cites = leg.get("france") or {}, leg.get("cites") or {}
    if fr.get("statut") not in SCH["legalite"]["france"]:
        e.append(Ecart("I05", "erreur", "ia", f"legalite.france.statut invalide : {fr.get('statut')!r}"))
    if cites.get("annexe") not in SCH["legalite"]["citesAnnexe"]:
        e.append(Ecart("I05", "erreur", "ia", f"legalite.cites.annexe invalide : {cites.get('annexe')!r}"))
    if cites.get("annexeUE") not in SCH["legalite"]["citesAnnexeUE"]:
        e.append(Ecart("I05", "erreur", "ia", f"legalite.cites.annexeUE invalide : {cites.get('annexeUE')!r}"))
    for nom, bloc in (("france", fr), ("cites", cites)):
        src = bloc.get("source") or {}
        if not (_texte(src.get("nom")) and str(src.get("lien") or "").startswith("https://")):
            e.append(Ecart("I05", "erreur", "ia", f"legalite.{nom}.source incomplète (nom + lien https)"))

    # Photos : alt
    for nom, image, credit in _photos(fiche):
        if image and not _texte(credit.get("alt")):
            e.append(Ecart("I06", "erreur", "ia", f"photo {nom} : texte alternatif (alt) absent"))

    # Date et rédacteur
    maj = fiche.get("miseAJour")
    if not (isinstance(maj, str) and DATE_ISO.match(maj)):
        e.append(Ecart("I07", "erreur", "ia", f"miseAJour absente ou pas au format AAAA-MM-JJ : {maj!r}"))
    else:
        try:
            if date.fromisoformat(maj) > date.today():
                e.append(Ecart("I07", "erreur", "ia", f"miseAJour dans le futur : {maj}"))
        except ValueError:
            e.append(Ecart("I07", "erreur", "ia", f"miseAJour impossible : {maj}"))
    if fiche.get("redigePar") not in SCH["redigePar"]:
        e.append(Ecart("I07", "erreur", "ia", f"redigePar invalide : {fiche.get('redigePar')!r}"))

    # Règles de base durcies pour l'IA
    regne = fiche.get("regne")
    tags = set(fiche.get("filtres") or [])
    for groupe in SCH["filtresObligatoires"].get(regne, []):
        g = SCH["filtres"][groupe]
        pris = tags & set(g["tags"])
        if not pris:
            e.append(Ecart("I08", "erreur", "ia", f"filtres : aucun tag du groupe « {groupe} »"))
        elif g.get("unSeul") and len(pris) > 1:
            e.append(Ecart("I08", "erreur", "ia", f"filtres : un seul tag permis dans « {groupe} » ({sorted(pris)})"))

    # Plages valides
    plages = _plages().get(fichier, {})
    for chemin in SCH["nombresVerifies"].get(fichier, []):
        p = plages.get(chemin)
        if not p:
            continue
        for n in _nombres(_valeur(fiche, chemin)):
            if not p["min"] <= n <= p["max"]:
                e.append(Ecart("I09", "erreur", "ia", f"{chemin} = {n} hors de la plage valide {p['min']} – {p['max']}"))

    # Liens vivants (réseau)
    if liens:
        a_tester = [(s or {}).get("lien") for s in infos] + [c.get("lien") for _, _, c in _photos(fiche)]
        a_tester += [(r.get("source") or {}).get("lien") for r in (leg.get("restrictions") or []) if isinstance(r, dict)]
        a_tester += [(b.get("source") or {}).get("lien") for b in (fr, cites)]
        for lien in dict.fromkeys(l for l in a_tester if l):
            code = lien_vivant(lien)
            if code is not True:
                e.append(Ecart("I10", "erreur", "ia", f"lien mort ou injoignable ({code}) : {lien}"))
    return e


def lien_vivant(lien):
    """True si la page répond (code < 400), sinon le code ou le motif de l'échec."""
    try:
        code, _, _, _ = web.requete(web.verifier_adresse(lien), max_octets=web.MAX_OCTETS)
    except web.RefusWeb as ex:
        return f"refus : {ex}"
    except web.ErreurWeb as ex:
        return str(ex)
    return True if code < 400 else code


# --- Contrôles croisés (entre fiches) -------------------------------------------------------------

def slug(nom_scientifique):
    n = (nom_scientifique or "").split("(")[0].strip()
    n = unicodedata.normalize("NFKD", n).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", n).strip("-")


def regles_croisees(toutes):
    """toutes = [(fichier, chemin, fiche)]. Renvoie {chemin: [Ecart]}."""
    res = defaultdict(list)
    par_slug = defaultdict(list)
    familles = defaultdict(Counter)
    for fichier, chemin, f in toutes:
        par_slug[slug(f.get("nomScientifique"))].append(chemin)
        if f.get("genre"):
            familles[f["genre"]][f.get("famille")] += 1
    for s, chemins in par_slug.items():
        if len(chemins) > 1:
            for c in chemins:
                res[c].append(Ecart("X01", "critique", "base", f"espèce en double ({s}) : {', '.join(Path(x).as_posix() for x in chemins)}"))
    for fichier, chemin, f in toutes:
        compte = familles.get(f.get("genre"))
        if compte and len(compte) > 1:
            majoritaire = compte.most_common(1)[0][0]
            if f.get("famille") != majoritaire:
                res[chemin].append(Ecart("X02", "erreur", "base", f"famille « {f.get('famille')} » différente des autres fiches du genre {f.get('genre')} (« {majoritaire} ») : doublon dans les filtres"))
    return res


def famille_coherente(fiche, existantes):
    """Pour une fiche seule : sa famille doit être celle des fiches existantes du même genre."""
    autres = Counter(f.get("famille") for _, _, f in existantes
                     if f.get("genre") == fiche.get("genre") and slug(f.get("nomScientifique")) != slug(fiche.get("nomScientifique")))
    if autres and fiche.get("famille") not in autres:
        return [Ecart("X02", "erreur", "base", f"famille « {fiche.get('famille')} » ≠ « {autres.most_common(1)[0][0]} » des autres fiches du genre {fiche.get('genre')}")]
    return []


# --- Entrées --------------------------------------------------------------------------------------

def est_ia(fiche):
    return fiche.get("redigePar") == "conseil-ia"


def valider(fiche, fichier, strict=False, liens=False, existantes=None):
    """Toutes les règles applicables à une fiche. strict (ou fiche de l'IA) = règles IA en plus."""
    if not isinstance(fiche, dict):
        return [Ecart("B00", "critique", "base", "la fiche n'est pas un objet JSON")]
    e = regles_base(fiche, fichier)
    if strict or est_ia(fiche):
        e += regles_ia(fiche, fichier, liens=liens)
    if existantes is not None:
        e += famille_coherente(fiche, existantes)
    return e


def refusee(ecarts, strict):
    """Une fiche de l'IA (ou --strict) est refusée à la moindre erreur ; une ancienne seulement si critique."""
    if strict:
        return any(x.gravite in ("critique", "erreur") for x in ecarts)
    return any(x.gravite == "critique" for x in ecarts)


def toutes_les_fiches():
    for fichier in FICHIERS:
        dossier = ESPECES / fichier
        for chemin in sorted(dossier.glob("*.json")):
            if chemin.name.startswith("_"):
                continue
            try:
                fiche = _charger(chemin)
            except ValueError as ex:
                fiche = ex
            yield fichier, chemin, fiche


def fichier_de(chemin):
    p = Path(chemin).resolve()
    if p.parent.parent == ESPECES.resolve():
        return p.parent.name
    raise SystemExit(f"Impossible de savoir à quel fichier de données appartient {chemin} : la placer dans data/especes/<fichier>/")


def construire_plages():
    """Plages valides = valeurs observées dans les fiches actuelles, élargies d'une marge, dans les bornes physiques."""
    bornes = {k: v for k, v in SCH["bornesAbsolues"].items() if not k.startswith("_")}
    vals = defaultdict(list)
    for fichier, _, f in toutes_les_fiches():
        if not isinstance(f, dict):
            continue
        for chemin in SCH["nombresVerifies"].get(fichier, []):
            vals[(fichier, chemin)] += _nombres(_valeur(f, chemin))
    plages = defaultdict(dict)
    for (fichier, chemin), v in sorted(vals.items()):
        b = bornes.get(_type_borne(chemin))
        if not v or not b:
            continue
        plages[fichier][chemin] = {
            "min": round(max(b["min"], min(v) - b["marge"]), 1),
            "max": round(min(b["max"], max(v) + b["marge"]), 1),
            "observes": len(v),
        }
    sortie = {"_lisez_moi": "Généré par « python outils/validateur.py plages » à partir des fiches existantes (valeurs observées ± marge, "
                            "dans les bornes de reference/schema-fiches.json). Fichier protégé : régénéré seulement par un humain.",
              "genere": date.today().isoformat(), "plages": plages}
    PLAGES.write_text(json.dumps(sortie, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    return sortie


def audit(liens=False):
    """Audit de toutes les fiches. Renvoie (résultats, bloquant)."""
    toutes = [(fi, c, f) for fi, c, f in toutes_les_fiches()]
    croisees = regles_croisees([(fi, c, f) for fi, c, f in toutes if isinstance(f, dict)])
    resultats, bloquant = [], False
    for fichier, chemin, fiche in toutes:
        if isinstance(fiche, Exception):
            ecarts = [Ecart("B00", "critique", "base", f"JSON illisible : {fiche}")]
            strict = False
        else:
            strict = est_ia(fiche)
            ecarts = valider(fiche, fichier, strict=strict, liens=liens and strict) + croisees.get(chemin, [])
        if refusee(ecarts, strict):
            bloquant = True
        resultats.append({"fichier": fichier, "chemin": chemin.relative_to(RACINE).as_posix(), "ia": strict,
                          "refusee": refusee(ecarts, strict), "ecarts": ecarts})
    return resultats, bloquant


def rapport_markdown(resultats):
    total = len(resultats)
    avec = [r for r in resultats if r["ecarts"]]
    codes = Counter((x.code, x.gravite) for r in resultats for x in r["ecarts"])
    lignes = [f"# Audit du Validateur — {date.today().isoformat()}", "",
              f"{total} fiches ; {len(avec)} avec au moins un écart ; {sum(r['refusee'] for r in resultats)} refusée(s) "
              "(fiche de l'IA en erreur, ou défaut critique qui casse le site).", "",
              "Les fiches anciennes ne bloquent pas le site : leurs écarts sont à corriger lors de leur audit.", "",
              "| Règle | Gravité | Nombre |", "|---|---|---|"]
    lignes += [f"| {c} | {g} | {n} |" for (c, g), n in sorted(codes.items())]
    lignes.append("")
    for r in avec:
        etat = " — **REFUSÉE**" if r["refusee"] else ""
        lignes.append(f"## {r['chemin']}{' (IA)' if r['ia'] else ''}{etat}")
        lignes += [f"- `{x.code}` {x.gravite} : {x.message}" for x in r["ecarts"]]
        lignes.append("")
    return "\n".join(lignes)


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    cmd, reste = argv[0], argv[1:]
    liens = "--liens" in reste
    if cmd == "plages":
        s = construire_plages()
        print(f"reference/plages-valides.json : {sum(len(v) for v in s['plages'].values())} plages")
        return 0
    if cmd == "fiche":
        chemins = [a for a in reste if not a.startswith("--")]
        if len(chemins) != 1:
            print("Usage : python outils/validateur.py fiche <chemin.json> [--strict] [--liens]")
            return 2
        try:
            fiche = _charger(chemins[0])
        except (OSError, ValueError) as ex:
            print(f"REFUSÉE : fiche illisible ({ex})")
            return 1
        fichier = fichier_de(chemins[0])
        strict = "--strict" in reste or est_ia(fiche)
        existantes = [t for t in toutes_les_fiches() if isinstance(t[2], dict) and t[1].resolve() != Path(chemins[0]).resolve()]
        ecarts = valider(fiche, fichier, strict=strict, liens=liens, existantes=existantes)
        doublon = [c for _, c, f in existantes if slug(f.get("nomScientifique")) == slug(fiche.get("nomScientifique"))]
        if doublon:
            ecarts.append(Ecart("X01", "critique", "base", f"espèce déjà présente : {doublon[0].relative_to(RACINE).as_posix()}"))
        for x in ecarts:
            print(f"- {x.code} {x.gravite} ({x.niveau}) : {x.message}")
        ko = refusee(ecarts, strict)
        print(("REFUSÉE" if ko else "ACCEPTÉE") + f" ({'règles IA + base' if strict else 'règles de base'}, {len(ecarts)} écart(s))")
        return 1 if ko else 0
    if cmd == "tout":
        resultats, bloquant = audit(liens=liens)
        if "--rapport" in reste:
            cible = Path(reste[reste.index("--rapport") + 1])
            cible.parent.mkdir(parents=True, exist_ok=True)
            cible.write_text(rapport_markdown(resultats), encoding="utf-8", newline="\n")
        n = sum(1 for r in resultats if r["ecarts"])
        codes = Counter(x.code for r in resultats for x in r["ecarts"])
        print(f"{len(resultats)} fiches, {n} avec écarts ; par règle : {dict(sorted(codes.items()))}")
        for r in resultats:
            if r["refusee"]:
                print(f"REFUSÉE : {r['chemin']}")
                for x in r["ecarts"]:
                    if x.gravite == "critique" or r["ia"]:
                        print(f"   - {x}")
        print("BLOQUANT" if bloquant else "OK (aucune fiche de l'IA refusée, aucun défaut critique)")
        return 1 if bloquant else 0
    print(f"Commande inconnue : {cmd}")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
