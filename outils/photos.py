"""Étape 7 (partie script, sans IA) : les photos candidates pour HÉLIOS, le Photographe (PLAN.md section 8).

1. Candidates : iNaturalist « Research Grade » (outils/apis.py) puis Wikimedia Commons (catégorie du nom scientifique),
   10 à 20 au total, avec auteur, licence, lien exact et dimensions.
2. Filtre automatique : licence acceptée (même règle que le Validateur : jamais NC ni ND), largeur ≥ 1200 px,
   auteur connu, pas de doublon (empreinte dHash : distance ≤ 6 = même image, y compris recadrée ou recompressée).
3. Le choix final (note visuelle 1 à 5, 3 vues variées, légende vérifiée) revient à HÉLIOS avec le modèle vision,
   puis le Gardien relit : partie IA à brancher quand l'Aiguilleur saura envoyer des images.

  python outils/photos.py candidates "Nom scientifique"
"""
import html
import io
import json
import re
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "outils"))
import apis  # noqa: E402
import validateur  # noqa: E402
import web  # noqa: E402

LARGEUR_MIN = 1200
DISTANCE_DOUBLON = 6
COMMONS = "https://commons.wikimedia.org/w/api.php"


def _sans_balises(texte):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", texte or ""))).strip()


def commons(nom, nb=20):
    """Fichiers de la catégorie Commons du nom scientifique, avec auteur, licence et dimensions."""
    r = apis._json(COMMONS, {"action": "query", "generator": "categorymembers", "gcmtitle": f"Category:{nom}",
                             "gcmtype": "file", "gcmlimit": min(nb, 50), "prop": "imageinfo",
                             "iiprop": "url|size|extmetadata|mime", "iiurlwidth": 640, "format": "json"})
    photos = []
    for page in (r.get("query") or {}).get("pages", {}).values():
        ii = (page.get("imageinfo") or [{}])[0]
        meta = ii.get("extmetadata") or {}
        if not ii.get("mime", "").startswith("image/") or ii.get("mime") == "image/svg+xml":
            continue
        photos.append({"banque": "Commons", "url": ii.get("url"), "lien": ii.get("descriptionurl"), "apercu": ii.get("thumburl"),
                       "licence": _sans_balises((meta.get("LicenseShortName") or {}).get("value")),
                       "auteur": _sans_balises((meta.get("Artist") or {}).get("value")),
                       "largeur": ii.get("width"), "hauteur": ii.get("height")})
    return photos[:nb]


def inaturalist(nom, nb=20):
    taxon = apis.inaturalist(nom)
    photos = []
    for p in apis.inaturalist_photos(taxon["id_inaturalist"], nb) if taxon else []:
        credit = p.get("credit") or ""
        auteur = re.sub(r"^\(c\)\s*|,.*$", "", credit).strip()
        if not auteur or "rights reserved" in auteur.lower():  # CC0 : « no rights reserved » sans nom
            auteur = p.get("utilisateur") or ""
        photos.append({"banque": "iNaturalist", "url": p["url"], "lien": p["observation"],
                       "apercu": p["url"].replace("/original.", "/medium."),
                       "licence": "CC0" if p["licence"].lower() == "cc0" else p["licence"].upper().replace("CC-", "CC "),
                       "auteur": auteur, "largeur": p.get("largeur"), "hauteur": p.get("hauteur")})
    return photos


def filtrer(candidates):
    """Renvoie (gardées, écartées avec motif). Largeur inconnue = gardée (vérifiée au téléchargement)."""
    gardees, ecartees = [], []
    for c in candidates:
        if not validateur.licence_acceptee(c.get("licence")):
            ecartees.append({**c, "motif": f"licence refusée : {c.get('licence') or 'inconnue'}"})
        elif not (c.get("auteur") or "").strip():
            ecartees.append({**c, "motif": "auteur inconnu"})
        elif c.get("largeur") and c["largeur"] < LARGEUR_MIN:
            ecartees.append({**c, "motif": f"trop petite ({c['largeur']} px < {LARGEUR_MIN})"})
        else:
            gardees.append(c)
    return gardees, ecartees


def dhash(octets, taille=8):
    """Empreinte dHash 64 bits d'une image (Pillow)."""
    from PIL import Image
    img = Image.open(io.BytesIO(octets)).convert("L").resize((taille + 1, taille), Image.LANCZOS)
    px = list(img.tobytes())
    bits = 0
    for y in range(taille):
        for x in range(taille):
            bits = (bits << 1) | (px[y * (taille + 1) + x] > px[y * (taille + 1) + x + 1])
    return bits


def distance(a, b):
    return bin(a ^ b).count("1")


def sans_doublons(candidates, empreintes_existantes=()):
    """candidates avec "dhash" (entier). Écarte les doublons entre elles et avec les photos déjà sur le site."""
    vues, gardees, ecartees = list(empreintes_existantes), [], []
    for c in candidates:
        h = c.get("dhash")
        if h is not None and any(distance(h, v) <= DISTANCE_DOUBLON for v in vues):
            ecartees.append({**c, "motif": "doublon (dHash)"})
            continue
        if h is not None:
            vues.append(h)
        gardees.append(c)
    return gardees, ecartees


def candidates(nom, nb=20):
    toutes = []
    for source in (inaturalist, commons):
        try:
            toutes += source(nom, nb)
        except (apis.Introuvable, web.ErreurWeb, KeyError, ValueError) as e:
            print(f"[photos] {source.__name__} : {e}", file=sys.stderr)
    return filtrer(toutes[:max(nb, 10) * 2])


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    if len(argv) != 2 or argv[0] != "candidates":
        print(__doc__)
        return 2
    gardees, ecartees = candidates(argv[1])
    print(json.dumps({"gardees": gardees, "ecartees": [{"lien": e.get("lien"), "motif": e["motif"]} for e in ecartees]},
                     ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
