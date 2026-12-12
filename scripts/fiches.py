"""Fiches de Nacpedia : une fiche par fichier dans data/especes/<fichier>/<nom-scientifique>.json.

Le site lit toujours les grands fichiers (poisson.json, plantes.json, ...) : ce script les réassemble,
dans le même ordre et au même format (indentation 2, UTF-8, fins de ligne CRLF), sans rien changer au contenu.

  python scripts/fiches.py decouper <dossier_des_json>   (une seule fois : grands fichiers -> data/especes/)
  python scripts/fiches.py assembler <dossier_sortie>    (à chaque build)
  python scripts/fiches.py verifier <dossier_reference>  (test : le réassemblage est identique aux fichiers de référence)

Ordre : data/especes/<fichier>/_ordre.json liste les fiches dans l'ordre d'affichage d'origine.
Une fiche ajoutée sans être dans _ordre.json est placée à la fin (ordre alphabétique) : rien ne se perd.
"""
import json
import re
import sys
import tempfile
import unicodedata
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
ESPECES = RACINE / "data" / "especes"
FICHIERS = ["poisson", "plantes", "terrarium", "amphibiens", "invertebres", "mammiferes", "oiseaux"]
ORDRE = "_ordre.json"


def slug(nom_scientifique: str) -> str:
    """« Hoplisoma paleatum (anciennement Corydoras paleatus) » -> « hoplisoma-paleatum »."""
    n = nom_scientifique.split("(")[0].strip()
    n = unicodedata.normalize("NFKD", n).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", n).strip("-")


def ecrire_fiche(chemin: Path, fiche: dict) -> None:
    chemin.write_text(json.dumps(fiche, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def texte_assemble(fiches: list) -> bytes:
    return json.dumps(fiches, indent=2, ensure_ascii=False).replace("\n", "\r\n").encode("utf-8")


def decouper(source: Path) -> None:
    for nom in FICHIERS:
        fiches = json.loads((source / f"{nom}.json").read_text(encoding="utf-8"))
        dossier = ESPECES / nom
        dossier.mkdir(parents=True, exist_ok=True)
        ordre = []
        for fiche in fiches:
            s = slug(fiche["nomScientifique"])
            if s in ordre:
                raise SystemExit(f"Deux fiches donnent le même fichier : {nom}/{s}")
            ecrire_fiche(dossier / f"{s}.json", fiche)
            ordre.append(s)
        (dossier / ORDRE).write_text(json.dumps(ordre, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        print(f"{nom} : {len(ordre)} fiches")


def lire(nom: str) -> list:
    dossier = ESPECES / nom
    ordre = json.loads((dossier / ORDRE).read_text(encoding="utf-8"))
    presents = {p.stem for p in dossier.glob("*.json") if p.name != ORDRE}
    manquants = [s for s in ordre if s not in presents]
    if manquants:
        raise SystemExit(f"{nom} : fiches listées dans {ORDRE} mais absentes : {', '.join(manquants)}")
    suite = ordre + sorted(presents - set(ordre))
    return [json.loads((dossier / f"{s}.json").read_text(encoding="utf-8")) for s in suite]


def assembler(sortie: Path) -> None:
    sortie.mkdir(parents=True, exist_ok=True)
    for nom in FICHIERS:
        fiches = lire(nom)
        (sortie / f"{nom}.json").write_bytes(texte_assemble(fiches))
        print(f"{nom}.json : {len(fiches)} fiches")


def verifier(reference: Path) -> None:
    erreurs = 0
    with tempfile.TemporaryDirectory() as tmp:
        assembler(Path(tmp))
        for nom in FICHIERS:
            ref = (reference / f"{nom}.json").read_bytes()
            neuf = (Path(tmp) / f"{nom}.json").read_bytes()
            meme_contenu = json.loads(ref) == json.loads(neuf)
            meme_octets = ref == neuf
            etat = "identique octet pour octet" if meme_octets else ("même contenu, mise en forme différente" if meme_contenu else "DIFFÉRENT")
            print(f"  {nom}.json : {etat}")
            erreurs += not meme_contenu
    if erreurs:
        raise SystemExit(f"{erreurs} fichier(s) au contenu différent")
    print("OK : contenu identique pour tous les fichiers")


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("decouper", "assembler", "verifier"):
        raise SystemExit(__doc__)
    {"decouper": decouper, "assembler": assembler, "verifier": verifier}[sys.argv[1]](Path(sys.argv[2]))
