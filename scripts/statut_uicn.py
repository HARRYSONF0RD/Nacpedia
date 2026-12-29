"""Statut de conservation UICN de chaque fiche, sans IA (demande du fondateur du 2026-12-29).

Source : jeu de données officiel de la Liste rouge republié par GBIF (CC BY 4.0), recoupé avec Wikidata (outils/apis.py).
Aucune clé. Les statuts sont rangés dans data/statuts-uicn.json et ajoutés aux fiches par scripts/construire.py.

Règle : une information non vérifiée n'est pas citée. Le statut n'est affiché que si le jeu officiel le donne ET que
Wikidata ne le contredit pas ; sinon la fiche ne dit rien et le désaccord reste noté dans le fichier.

  python scripts/statut_uicn.py maj [nombre]   relève les fiches sans statut, puis les plus anciennes (20 par défaut)
"""
import json
import sys
from datetime import date
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "outils"))
sys.path.insert(0, str(RACINE / "scripts"))
from fiches import slug  # noqa: E402

FICHIER = "data/statuts-uicn.json"
LIBELLES = {"LC": "Préoccupation mineure", "NT": "Quasi menacée", "VU": "Vulnérable", "EN": "En danger",
            "CR": "En danger critique", "EW": "Éteinte à l'état sauvage", "EX": "Éteinte", "DD": "Données insuffisantes"}


def charger(racine=RACINE):
    try:
        return json.loads((Path(racine) / FICHIER).read_text(encoding="utf-8")).get("statuts", {})
    except (OSError, ValueError):
        return {}


def affichable(s):
    """Bloc ajouté à la fiche, ou None si le statut est absent, non évalué ou contredit."""
    if not s or s.get("gbif") not in LIBELLES or s.get("wikidata") not in (None, s["gbif"]):
        return None
    return {"code": s["gbif"], "libelle": LIBELLES[s["gbif"]], "verifieLe": s["verifie_le"], "lien": s["lien"]}


def completer(fiches, statuts):
    """Ajoute `statutUICN` aux fiches (à la construction seulement, jamais dans data/especes/). Renvoie le nombre ajouté."""
    n = 0
    for f in fiches:
        bloc = affichable(statuts.get(slug(f.get("nomScientifique") or "")))
        if bloc:
            f["statutUICN"] = bloc
            n += 1
    return n


def relever(nom, jour):
    import apis
    try:
        r = apis.uicn(nom)
    except apis.Introuvable:
        r = {}
    return {"nom": nom, "gbif": r.get("categorie_gbif"), "wikidata": r.get("categorie_wikidata"), "verifie_le": jour,
            "lien": (r.get("source") or {}).get("lien")}


def maj(nombre=20, racine=RACINE, lire=relever, jour=None):
    """Une panne réseau garde l'ancien statut : rien n'est effacé."""
    jour = jour or date.today().isoformat()
    noms = {}
    for p in sorted((Path(racine) / "data" / "especes").glob("*/*.json")):
        if not p.name.startswith("_"):
            nom = json.loads(p.read_text(encoding="utf-8")).get("nomScientifique")
            if nom:
                noms[slug(nom)] = nom
    statuts = {k: v for k, v in charger(racine).items() if k in noms}
    a_faire = sorted(noms, key=lambda k: (statuts.get(k, {}).get("verifie_le", ""), k))[:nombre]
    erreurs = 0
    for k in a_faire:
        try:
            statuts[k] = lire(noms[k], jour)
        except Exception as e:  # noqa: BLE001 — GBIF ou Wikidata muet : on réessaiera
            erreurs += 1
            print(f"{noms[k]} : {type(e).__name__} : {str(e)[:120]}", file=sys.stderr)
    (Path(racine) / FICHIER).write_text(json.dumps({
        "_lisez_moi": "Écrit par scripts/statut_uicn.py, sans IA. gbif = jeu officiel de la Liste rouge UICN (CC BY 4.0, DOI 10.15468/0qnb58).",
        "statuts": dict(sorted(statuts.items()))}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    return {"releves": len(a_faire) - erreurs, "erreurs": erreurs, "affiches": sum(1 for s in statuts.values() if affichable(s)),
            "contredits": [s["nom"] for s in statuts.values() if s.get("gbif") and s.get("wikidata") not in (None, s["gbif"])]}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) < 2 or sys.argv[1] != "maj":
        print(__doc__)
        sys.exit(2)
    print(json.dumps(maj(int(sys.argv[2]) if len(sys.argv) > 2 else 20), ensure_ascii=False, indent=1))
