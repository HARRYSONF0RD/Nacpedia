"""Tri AVANT écriture (accord du fondateur du 2026-12-29), sans IA : une espèce qui ne pourra pas être publiée ne coûte
ni nuit ni quota. Vérifie : doublon (synonymes compris), liste européenne des espèces interdites, photos libres, pages
sérieuses lisibles. Une panne de réseau n'est jamais un refus : l'espèce sera revue une autre nuit.

  python outils/tri.py "Nom scientifique" [fichier]
"""
import json
import sys
from datetime import date
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "outils"))
import apis  # noqa: E402
import liste_ue  # noqa: E402
import validateur  # noqa: E402
import web  # noqa: E402

REGISTRE = "etat/tri.json"
PHOTOS_MIN = 3
PAGES_MIN = 3
JOURS_AVANT_REVUE = 90  # de nouvelles photos ou pages peuvent paraître


def synonymes(nom):
    """Autres noms scientifiques de l'espèce : GBIF, puis iNaturalist (souvent plus à jour pour les poissons)."""
    noms = set(liste_ue.synonymes_gbif(nom))
    r = apis._json("https://api.inaturalist.org/v1/taxa/autocomplete", {"q": nom, "locale": "fr", "per_page": 30})
    for t in r.get("results", []):
        if (t.get("matched_term") or "").lower() == nom.lower() and t.get("rank") == "species" and t.get("name"):
            noms.add(t["name"])
    return sorted(noms - {nom})


def _photos(nom):
    """Photos libres, ou une erreur si une banque est en panne et que l'autre ne suffit pas."""
    import photos
    libres, panne = [], None
    for source in (photos.inaturalist, photos.commons):
        try:
            libres += photos.filtrer(source(nom, 20))[0]
        except apis.Introuvable:
            pass
        except Exception as e:  # noqa: BLE001
            panne = e
    if panne and len(libres) < PHOTOS_MIN:
        raise panne
    return len(libres)


def _pages(nom, fichier):
    import chaine_fiche
    lues, panne = 0, None
    for u in chaine_fiche.adresses_directes(nom, fichier):
        if web.rang_source(u) is None:
            continue
        try:
            lues += bool(web.lire_page(u)["texte"])
        except Exception as e:  # noqa: BLE001
            if "HTTP 404" not in str(e) and "robots" not in str(e):
                panne = e
    if panne and lues < PAGES_MIN:
        raise panne
    return lues


def trier(nom, fichier, racine=RACINE, outils=None):
    """{"etat": "ok" | "refus" | "indecis", "raisons": [...]}. Du contrôle le moins coûteux au plus coûteux."""
    o = {"synonymes": synonymes, "photos": _photos, "pages": _pages, **(outils or {})}
    refus = lambda r: {"etat": "refus", "raisons": [r]}
    sur_le_site = {p.stem for p in (Path(racine) / "data" / "especes").glob("*/*.json") if not p.name.startswith("_")}
    if validateur.slug(nom) in sur_le_site:
        return refus(f"{nom} est déjà sur le site")
    try:
        noms = [nom, *o["synonymes"](nom)]
        double = next((n for n in noms if validateur.slug(n) in sur_le_site), None)
        if double:
            return refus(f"{nom} est déjà sur le site sous le nom {double}")
        for n in noms:
            if liste_ue.verifier(n)["etat"] != "absente":
                return refus(f"{n} est sur la liste européenne des espèces interdites")
        n = o["photos"](nom)
        if n < PHOTOS_MIN:
            return refus(f"{n} photo(s) libre(s) trouvée(s), il en faut {PHOTOS_MIN}")
        n = o["pages"](nom, fichier)
        if n < PAGES_MIN:
            return refus(f"{n} page(s) sérieuse(s) lisible(s), il en faut {PAGES_MIN}")
    except Exception as e:  # noqa: BLE001 — réseau, quota d'une base : on ne conclut pas
        return {"etat": "indecis", "raisons": [f"{type(e).__name__} : {str(e)[:150]}"]}
    return {"etat": "ok", "raisons": []}


def charger(racine=RACINE):
    try:
        return json.loads((Path(racine) / REGISTRE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def refusee(registre, nom, jour):
    """Vrai si l'espèce a été refusée il y a moins de JOURS_AVANT_REVUE jours."""
    e = registre.get(validateur.slug(nom)) or {}
    return e.get("etat") == "refus" and (date.fromisoformat(jour) - date.fromisoformat(e["date"])).days < JOURS_AVANT_REVUE


def choisir(candidates, jour, racine=RACINE, trier_=trier):
    """Première espèce qui passe le tri. Les refus sont notés avec leur raison. Renvoie (espèce ou None, notes)."""
    registre, notes, choix = charger(racine), [], None
    for f in candidates:
        if refusee(registre, f["nom"], jour):
            continue
        r = trier_(f["nom"], f["fichier"], racine)
        if r["etat"] == "ok":
            registre.pop(validateur.slug(f["nom"]), None)
            choix = f
            break
        notes.append(f"{f['nom']} : {r['raisons'][0]}")
        if r["etat"] == "refus":
            registre[validateur.slug(f["nom"])] = {"nom": f["nom"], "date": jour, **r}
    p = Path(racine) / REGISTRE
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(registre, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    return choix, notes


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    print(json.dumps(trier(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "poisson"), ensure_ascii=False))
