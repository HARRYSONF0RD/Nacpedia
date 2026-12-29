"""Construit le site statique de Nacpedia dans public/ (hébergement GitHub Pages, sans serveur).

  python scripts/construire.py

Remplace l'ancien build.ps1 (Cloudflare). Fonctionne sous Windows et Linux (Python 3 + Pillow avec AVIF).
Étapes : réassemblage des fiches (scripts/fiches.py) -> copie du site -> données versionnées (donnees/*.json) ->
photos et vignettes (JPEG + AVIF) -> résumé du portail, notes de version publiques -> pages statiques
(fiches/*.html, journal, sitemap.xml : scripts/pages_statiques.py) -> sw.js.
Tout est en adresses relatives : le site fonctionne sous un sous-chemin (https://<compte>.github.io/Nacpedia/).
"""
import hashlib
import json
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import images_avif  # noqa: E402
import statut_uicn  # noqa: E402
import pages_statiques  # noqa: E402

SITE = RACINE / "site"
GENERE = RACINE / ".genere"
PUBLIC = RACINE / "public"
CACHE = RACINE / ".cache-images"
FICHIERS = ["poisson", "plantes", "terrarium", "invertebres", "amphibiens", "mammiferes", "oiseaux"]
PORTAIL = ["Apistogramma-cacatuoides-couple.jpg", "terrario-portail.jpg", "portail-mammiferes.jpg", "portail-oiseaux.jpg"]
# Changer le sel force de nouvelles adresses pour toutes les photos (ex. : nouveau réglage d'image).
SEL = b"a1"
# Hobby d'une fiche (même règle que l'ancien serveur) : sert au résumé du portail.
HOBBY_TERRARIUM = {"Reptiles", "Invertébrés", "Amphibiens"}


def hobby_de(fiche):
    r = fiche.get("regne")
    if r in HOBBY_TERRARIUM:
        return "terrariophilie"
    return {"Mammifères": "mammiferes", "Oiseaux": "oiseaux"}.get(r, "aquariophilie")


def ecrire_json(chemin, objet):
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(json.dumps(objet, ensure_ascii=False, separators=(",", ":")), encoding="utf-8", newline="\n")


def main():
    debut = datetime.now()
    # 1. Fiches : une par fichier dans data/especes/, réassemblées en poisson.json, plantes.json...
    subprocess.run([sys.executable, str(RACINE / "scripts" / "fiches.py"), "assembler", str(GENERE)], check=True)

    if PUBLIC.exists():
        shutil.rmtree(PUBLIC)
    for d in ("donnees", "photos", "vignettes", "images", "pwa", "polices"):
        (PUBLIC / d).mkdir(parents=True)

    # 2. Pages, scripts, styles, manifeste, icônes, polices (sw.js est traité à part)
    for f in SITE.iterdir():
        if f.is_file() and f.name != "sw.js":
            shutil.copy2(f, PUBLIC / f.name)
    for f in (SITE / "pwa").glob("*.png"):
        shutil.copy2(f, PUBLIC / "pwa" / f.name)
    for f in (SITE / "polices").glob("*.woff2"):
        shutil.copy2(f, PUBLIC / "polices" / f.name)
    (PUBLIC / ".nojekyll").write_text("", encoding="utf-8")

    # 3. Fiches : adresses de photos versionnées (x.jpg -> photos/x.v<empreinte>.jpg)
    brut = {n: (GENERE / f"{n}.json").read_text(encoding="utf-8") for n in FICHIERS}
    motif = re.compile(r'"images/([^"]+)\.jpg"')
    versions = {}
    for texte in brut.values():
        for m in motif.finditer(texte):
            nom = m.group(1) + ".jpg"
            if nom not in versions:
                src = SITE / "images" / nom
                if not src.exists():
                    raise SystemExit(f"Photo introuvable : site/images/{nom}")
                versions[nom] = hashlib.md5(src.read_bytes() + SEL).hexdigest()[:8]
    fiches = {}
    statuts = statut_uicn.charger()
    principales = set()
    for n, texte in brut.items():
        texte = motif.sub(lambda m: f'"photos/{m.group(1)}.v{versions[m.group(1) + ".jpg"]}.jpg"', texte)
        fiches[n] = json.loads(texte)
        statut_uicn.completer(fiches[n], statuts)
        ecrire_json(PUBLIC / "donnees" / f"{n}.json", fiches[n])
        for f in fiches[n]:
            if f.get("image"):
                principales.add(re.sub(r"\.v[0-9a-f]{8}\.jpg$", ".jpg", Path(f["image"]).name))

    # 4. Photos, vignettes, AVIF (cache dans .cache-images/)
    caches = images_avif.traiter(str(SITE / "images"), str(CACHE), sorted(versions), sorted(principales), (PORTAIL, 320))
    for nom, v in versions.items():
        base = nom[:-4]
        shutil.copyfile(SITE / "images" / nom, PUBLIC / "photos" / f"{base}.v{v}.jpg")
        shutil.copyfile(Path(caches["avif-photos"]) / f"{base}.avif", PUBLIC / "photos" / f"{base}.v{v}.avif")
        if nom in principales:
            shutil.copyfile(Path(caches["vignettes"]) / nom, PUBLIC / "vignettes" / f"{base}.v{v}.jpg")
            shutil.copyfile(Path(caches["avif-vignettes"]) / f"{base}.avif", PUBLIC / "vignettes" / f"{base}.v{v}.avif")
    for nom in PORTAIL:
        shutil.copyfile(Path(caches["portail"]) / nom, PUBLIC / "images" / nom)

    # 5. Résumé du portail (comptes par hobby ; tout est public, rien n'est verrouillé)
    resume = {}
    for liste in fiches.values():
        for f in liste:
            r = resume.setdefault(hobby_de(f), {"total": 0, "verrouilles": 0, "beta": False, "tousBeta": True, "regleBeta": False})
            r["total"] += 1
            if f.get("acces") == "beta":
                r["beta"] = True
            else:
                r["tousBeta"] = False
    ecrire_json(PUBLIC / "donnees" / "resume.json", resume)

    # 6. Notes de version : uniquement les nouveautés publiques (jamais « beta » ni « supreme »)
    tout = json.loads((RACINE / "versions.json").read_text(encoding="utf-8-sig"))
    releases = []
    for r in tout:
        items = [i["texte"] for i in r.get("items", []) if i.get("pour") == "public"]
        if items:
            releases.append({"version": r["version"], "date": r.get("date", ""), "items": items})
    numero = tout[0]["version"]
    # Commit construit : CERBÈRE (outils/garde.py) sait ainsi quel commit est réellement en ligne.
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=RACINE, capture_output=True, text=True).stdout.strip()
    ecrire_json(PUBLIC / "donnees" / "versions.json", {"actuelle": numero, "commit": commit, "releases": releases})

    # 7. Pages lisibles sans JavaScript (moteurs de recherche, aperçus de liens) : une page par fiche, index, journal, sitemap.xml
    n_fiches, n_urls = pages_statiques.construire(PUBLIC, fiches, releases)
    print(f"pages statiques : {n_fiches} fiches, sitemap.xml de {n_urls} adresses")

    # 8. Service worker : la version (horodatage) change à chaque construction, ce qui permet de détecter un nouveau déploiement
    sw = (SITE / "sw.js").read_text(encoding="utf-8")
    sw = sw.replace("__VERSION__", debut.strftime("%Y%m%d%H%M%S")).replace("__NUM__", numero)
    (PUBLIC / "sw.js").write_text(sw, encoding="utf-8", newline="\n")

    n = sum(1 for _ in PUBLIC.rglob("*") if _.is_file())
    print(f"public/ prêt : {n} fichiers ({len(versions)} photos de fiches, {len(principales)} vignettes), version {numero}")


if __name__ == "__main__":
    main()
