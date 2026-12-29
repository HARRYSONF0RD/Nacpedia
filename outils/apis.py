"""Clients des bases scientifiques (scripts sans IA, PLAN.md section 2 « Accès à internet »).

Plus fiables qu'une recherche web : on les interroge d'abord. Chaque réponse porte sa
`source` (nom + lien) pour être citée telle quelle dans une fiche.

- `gbif(nom)`        : nom valide, classification, noms communs, pays d'observation (GBIF, rang A) ;
- `inaturalist(nom)` : taxon, nom français, nombre d'observations (iNaturalist, rang B) ;
- `inaturalist_photos(id_taxon)` : photos « Research Grade » sous licence libre (étape 7) ;
- `wikipedia(titre)` : résumé d'un article (Wikipédia, rang B, à recouper) ;
- `wikidata(nom)`    : identifiants (GBIF, iNaturalist, NCBI…) et statut UICN (Wikidata, rang B) ;
- `speciesplus(nom)` : annexes CITES et UE (Species+, rang A) — jeton SPECIESPLUS_TOKEN ;
- `uicn(nom)`        : catégorie de la Liste rouge UICN : jeu de données officiel sur GBIF (CC BY 4.0),
                       recoupé avec Wikidata (pas de clé de l'API UICN).

Réponses gardées 7 jours dans cache/pages/ ; 1 requête par seconde au plus par site.

Utilisation :
    python outils/apis.py gbif "Eublepharis macularius"
    python outils/apis.py tout "Eublepharis macularius"
"""
import json
import os
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from web import ErreurWeb, RefusWeb, ecrire_cache, lire_cache, requete  # noqa: E402

DUREE = 7 * 24 * 3600
UICN_CATEGORIES = {  # éléments Wikidata de la propriété P141 (statut de conservation UICN)
    "Q211005": "LC", "Q719675": "NT", "Q278113": "VU", "Q11394": "EN", "Q219127": "CR",
    "Q239509": "EW", "Q237350": "EX", "Q3245245": "DD", "Q3350324": "NE",
}


class Introuvable(Exception):
    """La base ne connaît pas ce nom."""


def _json(url, params=None, en_tetes=None, cache=True):
    adresse = url + ("?" + urllib.parse.urlencode(params, doseq=True) if params else "")
    if cache:
        en_cache = lire_cache("api:" + adresse, DUREE)
        if en_cache is not None:
            return en_cache
    code, _, _, corps = requete(adresse, {"Accept": "application/json", **(en_tetes or {})})
    if code == 404:
        raise Introuvable(adresse)
    if code >= 400:
        raise ErreurWeb(f"HTTP {code} : {url}")
    donnees = json.loads(corps.decode("utf-8"))
    if cache:
        ecrire_cache("api:" + adresse, donnees)
    return donnees


def _cle(nom_env):
    v = os.environ.get(nom_env, "").strip()
    if not v:
        raise RefusWeb(f"jeton {nom_env} absent (Secrets GitHub ou .env) : base non interrogée")
    return v


# --- GBIF -----------------------------------------------------------------------------------------

def gbif(nom):
    m = _json("https://api.gbif.org/v1/species/match", {"name": nom, "strict": "true"})
    if m.get("matchType") in (None, "NONE") or "usageKey" not in m:
        raise Introuvable(f"GBIF ne connaît pas « {nom} »")
    cle = m.get("acceptedUsageKey") or m["usageKey"]
    esp = _json(f"https://api.gbif.org/v1/species/{cle}")
    noms = _json(f"https://api.gbif.org/v1/species/{cle}/vernacularNames", {"limit": 300}).get("results", [])
    communs = {}
    for n in noms:
        langue = {"fra": "fr", "eng": "en"}.get(n.get("language"))
        if langue and n.get("vernacularName"):
            liste = communs.setdefault(langue, [])
            if n["vernacularName"] not in liste:
                liste.append(n["vernacularName"])
    occ = _json("https://api.gbif.org/v1/occurrence/search",
                {"taxonKey": cle, "limit": 0, "facet": "country", "facetLimit": 15})
    pays = [{"pays": c["name"], "observations": c["count"]}
            for f in occ.get("facets", []) for c in f.get("counts", [])]
    return {
        "cle_gbif": cle,
        "nom_demande": nom,
        "nom_valide": esp.get("canonicalName"),
        "auteur": esp.get("authorship", "").strip() or None,
        "statut_du_nom_demande": m.get("status"),  # ACCEPTED, SYNONYM…
        "type_de_correspondance": m.get("matchType"),
        "confiance": m.get("confidence"),
        "classification": {k: esp.get(k) for k in ("kingdom", "phylum", "class", "order", "family", "genus")},
        "noms_communs": communs,
        "observations": occ.get("count"),
        "pays_principaux": pays,
        "source": {"nom": "GBIF", "lien": f"https://www.gbif.org/species/{cle}"},
    }


# --- iNaturalist ----------------------------------------------------------------------------------

def inaturalist(nom):
    r = _json("https://api.inaturalist.org/v1/taxa", {"q": nom, "locale": "fr", "per_page": 10})
    taxons = [t for t in r.get("results", []) if (t.get("name") or "").lower() == nom.lower()]
    if not taxons:
        # La recherche large classe par popularité et peut rater le nom exact (« Badis badis » → Badister, Lantana…, 2026-12-29)
        r = _json("https://api.inaturalist.org/v1/taxa/autocomplete", {"q": nom, "locale": "fr", "per_page": 30})
        taxons = [t for t in r.get("results", []) if (t.get("name") or "").lower() == nom.lower()]
    if not taxons:
        raise Introuvable(f"iNaturalist ne connaît pas « {nom} »")
    t = taxons[0]
    return {
        "id_inaturalist": t["id"],
        "nom": t.get("name"),
        "rang": t.get("rank"),
        "nom_commun_fr": t.get("preferred_common_name"),
        "observations": t.get("observations_count"),
        "actif": t.get("is_active"),
        "wikipedia": t.get("wikipedia_url"),
        "source": {"nom": "iNaturalist", "lien": f"https://www.inaturalist.org/taxa/{t['id']}"},
    }


LICENCES_LIBRES = ("cc0", "cc-by", "cc-by-sa")


def inaturalist_photos(id_taxon, nb=20):
    """Photos d'observations « Research Grade » sous licence libre (CC0, CC BY, CC BY-SA)."""
    r = _json("https://api.inaturalist.org/v1/observations", {
        "taxon_id": id_taxon, "quality_grade": "research", "photo_license": ",".join(LICENCES_LIBRES),
        "per_page": min(nb, 50), "order_by": "votes"})
    photos = []
    for o in r.get("results", []):
        for p in o.get("photos", []):
            if (p.get("license_code") or "").lower() in LICENCES_LIBRES and p.get("url"):
                photos.append({
                    "url": p["url"].replace("/square.", "/original."),
                    "licence": p["license_code"], "credit": p.get("attribution"),
                    "utilisateur": ((o.get("user") or {}).get("name") or (o.get("user") or {}).get("login")),
                    "largeur": (p.get("original_dimensions") or {}).get("width"),
                    "hauteur": (p.get("original_dimensions") or {}).get("height"),
                    "observation": f"https://www.inaturalist.org/observations/{o['id']}",
                })
    return photos[:nb]


# --- Wikipédia / Wikidata -------------------------------------------------------------------------

def wikipedia(titre, langue="fr"):
    """Résumé d'un article ; si le titre exact n'existe pas, premier résultat de recherche."""
    base = f"https://{langue}.wikipedia.org"
    try:
        s = _json(f"{base}/api/rest_v1/page/summary/" + urllib.parse.quote(titre.replace(" ", "_")))
    except Introuvable:
        r = _json(f"{base}/w/api.php", {"action": "query", "list": "search", "srsearch": titre,
                                        "srlimit": 1, "format": "json"})
        res = r.get("query", {}).get("search", [])
        if not res:
            raise Introuvable(f"Wikipédia ({langue}) : rien pour « {titre} »")
        s = _json(f"{base}/api/rest_v1/page/summary/" + urllib.parse.quote(res[0]["title"].replace(" ", "_")))
    lien = s.get("content_urls", {}).get("desktop", {}).get("page")
    return {"titre": s.get("title"), "resume": s.get("extract"), "homonymie": s.get("type") == "disambiguation",
            "source": {"nom": f"Wikipédia ({langue})", "lien": lien}}


def _valeurs(entite, propriete):
    out = []
    for c in entite.get("claims", {}).get(propriete, []):
        v = c.get("mainsnak", {}).get("datavalue", {}).get("value")
        out.append(v.get("id") if isinstance(v, dict) else v)
    return [v for v in out if v]


_LIBELLES_UICN = (("extinct in the wild", "EW"), ("critically endangered", "CR"), ("least concern", "LC"),
                  ("near threatened", "NT"), ("data deficient", "DD"), ("not evaluated", "NE"),
                  ("vulnerable", "VU"), ("endangered", "EN"), ("extinct", "EX"))


def _categorie_uicn(qid):
    """Code UICN (LC, NT, VU, EN, CR, EW, EX, DD, NE) d'un élément Wikidata ; plusieurs éléments
    existent pour une même catégorie, on lit donc son nom anglais si l'élément n'est pas connu."""
    if qid in UICN_CATEGORIES:
        return UICN_CATEGORIES[qid]
    e = _json("https://www.wikidata.org/w/api.php", {
        "action": "wbgetentities", "ids": qid, "props": "labels", "languages": "en", "format": "json"})
    libelle = e["entities"][qid].get("labels", {}).get("en", {}).get("value", "").lower()
    return next((code for mot, code in _LIBELLES_UICN if mot in libelle), None)

def wikidata(nom):
    r = _json("https://www.wikidata.org/w/api.php", {
        "action": "query", "list": "search", "srsearch": f'haswbstatement:"P225={nom}"', "srlimit": 1, "format": "json"})
    res = r.get("query", {}).get("search", [])
    if not res:
        raise Introuvable(f"Wikidata ne connaît pas « {nom} »")
    qid = res[0]["title"]
    e = _json("https://www.wikidata.org/w/api.php", {
        "action": "wbgetentities", "ids": qid, "props": "claims|labels", "languages": "fr|en", "format": "json"}
    )["entities"][qid]
    statut = [_categorie_uicn(q) for q in _valeurs(e, "P141")]
    return {
        "id_wikidata": qid,
        "nom_fr": e.get("labels", {}).get("fr", {}).get("value"),
        "statut_uicn": statut[0] if statut else None,
        "ids": {"gbif": _valeurs(e, "P846"), "inaturalist": _valeurs(e, "P3151"), "ncbi": _valeurs(e, "P685"),
                "itis": _valeurs(e, "P815"), "reptile_database": _valeurs(e, "P5473"), "fishbase": _valeurs(e, "P938")},
        "source": {"nom": "Wikidata", "lien": f"https://www.wikidata.org/wiki/{qid}"},
    }


# --- Species+ (CITES, règlement UE) ---------------------------------------------------------------

def speciesplus(nom):
    jeton = _cle("SPECIESPLUS_TOKEN")
    tete = {"X-Authentication-Token": jeton}
    r = _json("https://api.speciesplus.net/api/v1/taxon_concepts", {"name": nom}, tete)
    concepts = [t for t in r.get("taxon_concepts", []) if (t.get("full_name") or "").lower() == nom.lower()]
    if not concepts:
        raise Introuvable(f"Species+ ne connaît pas « {nom} »")
    t = concepts[0]
    eu = _json(f"https://api.speciesplus.net/api/v1/taxon_concepts/{t['id']}/eu_legislation", None, tete)
    annexes_ue = sorted({l.get("annex") for l in eu.get("eu_listings", []) if l.get("is_current") and l.get("annex")})
    return {
        "id_speciesplus": t["id"],
        "nom": t.get("full_name"),
        "annexe_cites": t.get("cites_listing") or "Non listée",
        "annexe_ue": ", ".join(annexes_ue) or "—",
        "source": {"nom": "Species+", "lien": f"https://speciesplus.net/species#/taxon_concepts/{t['id']}/legal"},
    }


# --- UICN (Liste rouge), via GBIF et Wikidata -----------------------------------------------------
# Décision du 2026-12-12 : pas de clé de l'API UICN (conditions : mission conservation, cache à faire
# autoriser). Source principale : le jeu de données officiel de la Liste rouge republié par GBIF
# (CC BY 4.0, DOI 10.15468/0qnb58). Recoupement : Wikidata (CC0). Un désaccord est signalé, jamais tranché ici.

CODES_UICN = ("LC", "NT", "VU", "EN", "CR", "EW", "EX", "DD", "NE")


def uicn(nom):
    cle = gbif(nom)["cle_gbif"]
    try:
        g = _json(f"https://api.gbif.org/v1/species/{cle}/iucnRedListCategory")
    except Introuvable:
        g = {}
    categorie = g.get("code") if g.get("code") in CODES_UICN else None
    try:
        recoupe = wikidata(nom)["statut_uicn"]
    except Introuvable:
        recoupe = None
    if not categorie and not recoupe:
        raise Introuvable(f"aucun statut UICN pour « {nom} » (GBIF, Wikidata)")
    id_uicn = g.get("iucnTaxonID")
    return {
        "categorie": categorie or recoupe,
        "categorie_gbif": categorie,
        "categorie_wikidata": recoupe,
        "concordance": None if not (categorie and recoupe) else categorie == recoupe,
        "id_uicn": id_uicn,
        "source": {"nom": "UICN. Liste rouge UICN des espèces menacées (jeu de données publié sur GBIF, CC BY 4.0)",
                   "lien": "https://www.iucnredlist.org/search?query=" + urllib.parse.quote(nom),
                   "doi": "https://doi.org/10.15468/0qnb58"},
    }

# --- Ligne de commande ----------------------------------------------------------------------------

def aquaristatlas(nom):
    """Aquarist Atlas : API JSON statique, gratuite, sans clé, ouverte aux IA par le site lui-même (robots.txt : « don't
    scrape the HTML — there's a static JSON facts API » ; condition : citer « Aquarist Atlas » avec le lien de la page).
    Ajouté le 2026-12-13. Renvoie la fiche JSON de l'espèce (facts, url)."""
    slug = "-".join((nom or "").lower().split()[:2])
    return _json(f"https://www.aquaristatlas.com/api/v1/species/{slug}.json")


CLIENTS = {"gbif": gbif, "inaturalist": inaturalist, "wikipedia": wikipedia, "wikidata": wikidata,
           "speciesplus": speciesplus, "uicn": uicn, "aquaristatlas": aquaristatlas}


def main(argv):
    if len(argv) < 3 or argv[1] not in (*CLIENTS, "tout"):
        print(__doc__)
        return 2
    nom = " ".join(argv[2:])
    noms = CLIENTS if argv[1] == "tout" else [argv[1]]
    code = 0
    for n in noms:
        try:
            print(n, json.dumps(CLIENTS[n](nom), ensure_ascii=False, indent=1))
        except (Introuvable, RefusWeb, ErreurWeb) as e:
            print(f"{n} : {type(e).__name__} : {e}")
            code = 1
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv))
