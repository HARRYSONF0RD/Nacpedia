"""Boîte de blocs du gouvernement (« Scratch pour les IA », idée du fondateur du 2026-12-29).

Une IA n'écrit pas de code : elle écrit une RECETTE (data/recettes/*.json), une suite de blocs pris dans BLOCS.
Une recette lit une page déjà téléchargée et rend un fait, avec son extrait mot pour mot. Un bloc ne touche ni au réseau,
ni aux fichiers, ni aux clés ; une recette mal formée est refusée ; un bloc qui ne trouve rien rend « rien », jamais une
valeur devinée.

  {"id": "fishipedia-ph", "hote": "fishipedia.fr", "champ": "parametresEau", "cible": "parametresEau.pH",
   "blocs": [{"bloc": "apres", "etiquette": "pH (acidité)", "rang": 2}, {"bloc": "intervalle"},
             {"bloc": "bornes", "min": 3, "max": 10}, {"bloc": "phrase", "modele": "pH {min} - {max}"}]}

  python outils/briques.py verifier           contrôle toutes les recettes
  python outils/briques.py lire <adresse>     applique les recettes à une page
"""
import json
import re
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
RECETTES = "data/recettes"
RECETTES_FORGE = "etat/recettes.json"  # outils fabriqués et votés par les IA (outils/forge.py)
BLOCS_MAX = 12
_N = r"(\d{1,5}(?:[.,]\d{1,3})?)"
_NOMBRE = re.compile(_N)
# « 23 - 29 °C », « 14°C - 30°C », « 6.0 to 8.0 », « 22 à 26 »
_INTERVALLE = re.compile(_N + r"\s*(?:°\s*)?(?:[CF]\b)?\s*(?:-|–|—|à|to|et|and)\s*" + _N)


class Rien(Exception):
    """Le bloc n'a rien trouvé : la recette ne rend aucun fait."""


class RecetteInvalide(ValueError):
    pass


def _nombre(t):
    return float(t.replace(",", "."))


def ecrire_nombre(x):
    """7.0 → « 7 », 7.1 → « 7,1 »."""
    return f"{round(x, 1):g}".replace(".", ",")


# Chaque bloc reçoit l'état {"texte", "extrait", "min", "max", "mot", "valeur"} et le complète.
def b_apres(e, etiquette, rang=1, longueur=80):
    """Se place juste après la énième apparition d'une étiquette ; ne garde que la fin de cette ligne."""
    pos = -1
    for _ in range(rang):
        pos = e["texte"].find(etiquette, pos + 1)
        if pos < 0:
            raise Rien
    fin = e["texte"].find("\n", pos)
    fin = len(e["texte"]) if fin < 0 else fin
    debut = pos + len(etiquette)
    e["extrait"] = e["texte"][pos:min(fin, debut + longueur)].strip()
    e["texte"] = e["texte"][debut:min(fin, debut + longueur)]


def b_ligne_suivante(e, etiquette):
    """La ligne juste après celle qui ne contient que l'étiquette (tableaux « - Social » puis « best in a pair »)."""
    lignes = e["texte"].split("\n")
    for i, ligne in enumerate(lignes[:-1]):
        if ligne.strip(" -\t") == etiquette:
            e["extrait"] = ligne + "\n" + lignes[i + 1].rstrip()
            e["texte"] = lignes[i + 1].strip()
            return
    raise Rien


def b_nombre(e):
    m = _NOMBRE.search(e["texte"])
    if not m:
        raise Rien
    e["min"] = e["max"] = _nombre(m[1])


def b_intervalle(e):
    """« de … à … ». Un ordre inversé est une page mal lue : rien."""
    m = _INTERVALLE.search(e["texte"])
    if not m:
        raise Rien
    e["min"], e["max"] = _nombre(m[1]), _nombre(m[2])
    if e["min"] > e["max"]:
        raise Rien


CONVERSIONS = {"F_vers_C": lambda x: (x - 32) * 5 / 9, "gallons_vers_litres": lambda x: x * 3.785,
               "pouces_vers_cm": lambda x: x * 2.54, "mm_vers_cm": lambda x: x / 10, "ppm_vers_dH": lambda x: x / 17.85}


def b_convertir(e, vers):
    if "min" not in e:
        raise Rien
    e["min"], e["max"] = CONVERSIONS[vers](e["min"]), CONVERSIONS[vers](e["max"])


def b_exiger(e, texte):
    """Le passage doit contenir ce texte (une unité, par exemple) ; sinon rien."""
    if texte.lower() not in e["texte"].lower():
        raise Rien


def b_bornes(e, min, max):  # noqa: A002 — noms lisibles dans les recettes
    """Garde-fou : une valeur impossible pour l'espèce visée est une erreur de lecture, pas un fait."""
    if "min" not in e or e["min"] < min or e["max"] > max:
        raise Rien


def b_vocabulaire(e, mots):
    """Traduction par liste fermée : le passage ENTIER doit être une des entrées ; un mot inconnu ne rend rien."""
    t = e["texte"].strip().lower()
    trouve = {k.lower(): v for k, v in mots.items()}.get(t)
    if trouve is None:
        raise Rien
    e["mot"] = trouve


def b_phrase(e, modele):
    """Écrit la valeur avec un modèle : {min}, {max} et {mot} seulement."""
    champs = {"min": ecrire_nombre(e["min"]), "max": ecrire_nombre(e["max"])} if "min" in e else {}
    if "mot" in e:
        champs["mot"] = e["mot"]
    if champs.get("min") is not None and champs["min"] == champs["max"]:
        modele = modele.replace("{min} - {max}", "{min}")
    for cle in re.findall(r"\{(\w+)\}", modele):
        if cle not in champs:
            raise Rien
        modele = modele.replace("{" + cle + "}", champs[cle])
    e["valeur"] = modele


# nom → (fonction, réglages obligatoires, réglages permis avec leur type)
BLOCS = {
    "apres": (b_apres, {"etiquette"}, {"etiquette": str, "rang": int, "longueur": int}),
    "ligne_suivante": (b_ligne_suivante, {"etiquette"}, {"etiquette": str}),
    "nombre": (b_nombre, set(), {}),
    "intervalle": (b_intervalle, set(), {}),
    "convertir": (b_convertir, {"vers"}, {"vers": str}),
    "exiger": (b_exiger, {"texte"}, {"texte": str}),
    "bornes": (b_bornes, {"min", "max"}, {"min": (int, float), "max": (int, float)}),
    "vocabulaire": (b_vocabulaire, {"mots"}, {"mots": dict}),
    "phrase": (b_phrase, {"modele"}, {"modele": str}),
}


def verifier_recette(r):
    """Liste des défauts d'une recette (vide = utilisable)."""
    if not isinstance(r, dict):
        return ["la recette n'est pas un objet"]
    d = [f"« {c} » absent" for c in ("id", "hote", "champ", "cible", "blocs") if not r.get(c)]
    d += [f"réglage inconnu : {c}" for c in r if c not in ("id", "hote", "champ", "cible", "blocs")]
    if d:
        return d
    if not isinstance(r["cible"], str) or r["cible"].split(".")[0] != r["champ"]:
        d.append("la cible n'est pas dans le champ")
    blocs = r["blocs"]
    if not isinstance(blocs, list) or not 2 <= len(blocs) <= BLOCS_MAX:
        return d + [f"il faut entre 2 et {BLOCS_MAX} blocs"]
    for i, b in enumerate(blocs, 1):
        nom = b.get("bloc") if isinstance(b, dict) else None
        if nom not in BLOCS:
            d.append(f"bloc {i} inconnu : {nom}")
            continue
        _, obligatoires, permis = BLOCS[nom]
        reglages = {k: v for k, v in b.items() if k != "bloc"}
        d += [f"bloc {i} ({nom}) : « {k} » absent" for k in sorted(obligatoires - set(reglages))]
        for k, v in reglages.items():
            if k not in permis or not isinstance(v, permis[k]) or isinstance(v, bool) or v in ("", {}):
                d.append(f"bloc {i} ({nom}) : réglage « {k} » invalide")
            elif k in ("rang", "longueur") and not 1 <= v <= 400:
                d.append(f"bloc {i} ({nom}) : « {k} » hors limites")
        if nom == "convertir" and reglages.get("vers") not in CONVERSIONS:
            d.append(f"bloc {i} : conversion inconnue")
        if nom == "vocabulaire" and not all(isinstance(x, str) for kv in (reglages.get("mots") or {}).items() for x in kv):
            d.append(f"bloc {i} : le vocabulaire associe des textes à des textes")
    noms = [b.get("bloc") for b in blocs if isinstance(b, dict)]
    if noms[:1] and noms[0] not in ("apres", "ligne_suivante"):
        d.append("le premier bloc doit trouver un passage (apres, ligne_suivante)")
    if noms[-1:] != ["phrase"] or noms.count("phrase") != 1:
        d.append("le dernier bloc, et lui seul, doit écrire la phrase")
    if {"nombre", "intervalle"} & set(noms) and "bornes" not in noms:
        d.append("un nombre lu doit passer par « bornes »")
    return d


def executer(recette, texte):
    """Renvoie {"valeur", "extrait", "min"?, "max"?} ou None. L'extrait est toujours un morceau exact de la page."""
    defauts = verifier_recette(recette)
    if defauts:
        raise RecetteInvalide(f"{recette.get('id') if isinstance(recette, dict) else '?'} : " + " ; ".join(defauts))
    e = {"texte": texte}
    try:
        for b in recette["blocs"]:
            BLOCS[b["bloc"]][0](e, **{k: v for k, v in b.items() if k != "bloc"})
    except Rien:
        return None
    if e["extrait"] not in texte:
        return None
    return {k: e[k] for k in ("valeur", "extrait", "min", "max") if k in e}


def charger(racine=RACINE):
    recettes = []
    for p in sorted((Path(racine) / RECETTES).glob("*.json")):
        recettes += json.loads(p.read_text(encoding="utf-8"))["recettes"]
    try:
        forge = json.loads((Path(racine) / RECETTES_FORGE).read_text(encoding="utf-8"))["recettes"]
    except (OSError, ValueError, KeyError):
        forge = []
    # Un outil de la forge remplace la recette du même site et du même champ ; une recette invalide est ignorée.
    forge = [r for r in forge if not verifier_recette(r)]
    neuves = {(r["hote"], r["cible"]) for r in forge}
    return [r for r in recettes if (r["hote"], r["cible"]) not in neuves] + forge


def faits(pages, recettes=None, racine=RACINE):
    """Faits lus par les recettes dans les pages (même forme que ceux d'ARIANE). Une recette invalide est ignorée."""
    import web
    sortie = []
    for r in charger(racine) if recettes is None else recettes:
        if verifier_recette(r):
            continue
        for p in pages:
            hote = web.hote_de(p.get("url") or "")
            if hote != r["hote"] and not hote.endswith("." + r["hote"]):
                continue
            f = executer(r, p.get("texte") or "")
            if f:
                sortie.append({"id": f"R{len(sortie) + 1}", "champ": r["champ"], "cible": r["cible"], "recette": r["id"], **f,
                               "url": p["url"], "rang": web.rang_source(p["url"]) or "C", "par_script": True})
    return sortie


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    if argv[:1] == ["verifier"]:
        recettes = charger()
        mauvaises = {r.get("id"): verifier_recette(r) for r in recettes if verifier_recette(r)}
        ids = [r.get("id") for r in recettes]
        doubles = sorted({i for i in ids if ids.count(i) > 1})
        print(f"{len(recettes)} recettes, {len(BLOCS)} blocs" + "".join(f"\n- {i} : {'; '.join(d)}" for i, d in mauvaises.items())
              + (f"\n- en double : {doubles}" if doubles else ""))
        return 1 if mauvaises or doubles else 0
    if argv[:1] == ["lire"] and len(argv) == 2:
        import web
        for f in faits([{"url": argv[1], "texte": web.lire_page(argv[1])["texte"]}]):
            print(f"{f['cible']} : {f['valeur']}   ← {f['extrait']!r}")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.path.insert(0, str(RACINE / "outils"))
    sys.exit(main(sys.argv[1:]))
