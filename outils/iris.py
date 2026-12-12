"""IRIS, publication des fiches écrites par le gouvernement (script sans IA ; décision du fondateur du 2026-12-12 :
pas de semaine à blanc, tout ce que le gouvernement publie porte le badge Bêta).

Pour chaque brouillon complet de la chaîne des fiches (etat/brouillons/*.json, état « brouillon » : tous les
contrôleurs ont dit oui, HÉLIOS a choisi 3 photos) :
  1. télécharge les 3 photos (licence et auteur déjà vérifiés par outils/photos.py), les redimensionne (1600 px)
     et les range dans site/images/<nom>.jpg, -2.jpg, -3.jpg ;
  2. complète la fiche : chemins des photos, crédits, textes alternatifs, "acces": "beta", "redigePar": "conseil-ia" ;
  3. repasse la fiche au Validateur STRICT : la moindre erreur = pas de publication (brouillon marqué « refusé ») ;
  4. l'ajoute dans data/especes/<fichier>/ et à la fin de _ordre.json, avec une entrée de version publique ;
  5. commit sous l'identité du robot, contrôle du Coffre-fort (igph.verifier_commits), envoi sur main ; la
     publication du site (pages.yml) refait TOUS les contrôles avant la mise en ligne.
Au plus « fiches_par_semaine » fiches (config/session.json). STOP actif = rien.
"""
import io
import json
import subprocess
import sys
from datetime import date
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "outils"))
import igph  # noqa: E402
import validateur  # noqa: E402

BROUILLONS = "etat/brouillons"
TAILLE_MAX = 1600
ROBOT = ("github-actions[bot]", "41898282+github-actions[bot]@users.noreply.github.com")


def _telecharger(url):
    import photographe
    return photographe.telecharger(url)[0]


def enregistrer_photo(octets, chemin):
    from PIL import Image
    im = Image.open(io.BytesIO(octets))
    im = im.convert("RGB")
    im.thumbnail((TAILLE_MAX, TAILLE_MAX))
    chemin.parent.mkdir(parents=True, exist_ok=True)
    im.save(chemin, "JPEG", quality=85, optimize=True)


def completer(fiche, photos, s, telecharger, racine):
    """Photos + crédits + badge bêta. Renvoie les chemins d'images créés."""
    crees = []
    suffixes = {"principale": "", "gauche": "-2", "droite": "-3"}
    par_role = {p["role"]: p for p in photos}
    for role, suffixe in suffixes.items():
        p = par_role[role]
        rel = f"images/{s}{suffixe}.jpg"
        enregistrer_photo(telecharger(p["url"]), Path(racine) / "site" / rel)
        crees.append(Path(racine) / "site" / rel)
        credit = {"auteur": p["auteur"], "licence": p["licence"], "lien": p["lien"], "alt": p["legende"]}
        if role == "principale":
            fiche["image"] = rel
            fiche.setdefault("sources", {})["photo"] = credit
        else:
            fiche.setdefault("photosSecondaires", {})[role] = {"image": rel, "legende": p["legende"], **credit}
    fiche["acces"] = "beta"
    fiche["redigePar"] = "conseil-ia"
    return crees


def _git(args, racine, robot=True):
    pre = ["-c", f"user.name={ROBOT[0]}", "-c", f"user.email={ROBOT[1]}"] if robot else []
    r = subprocess.run(["git", *pre, *args], cwd=racine, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        raise RuntimeError(f"git {' '.join(args)} : {(r.stdout + r.stderr)[-500:]}")
    return r.stdout


def publier(racine=RACINE, maximum=2, envoyer=True, telecharger=None, jour=None):
    """Publie les brouillons prêts. Renvoie [{"espece", "etat", "raisons"}]."""
    import publieur
    racine = Path(racine)
    if igph.stop_actif(racine):
        return [{"espece": "-", "etat": "refusé", "raisons": ["STOP actif"]}]
    telecharger = telecharger or _telecharger
    resultats, publiees = [], []
    for b in sorted((racine / BROUILLONS).glob("*.json")):
        if len(publiees) >= maximum:
            break
        rapport = json.loads(b.read_text(encoding="utf-8"))
        if rapport.get("etat") != "brouillon" or rapport.get("publication"):
            continue
        nom, fichier, fiche = rapport["espece"], rapport["fichier"], dict(rapport.get("fiche") or {})
        s = validateur.slug(nom)
        cible = racine / "data" / "especes" / fichier / f"{s}.json"
        raisons, crees = [], []
        if cible.exists():
            raisons.append("une fiche existe déjà pour cette espèce")
        elif len(rapport.get("photos") or []) != 3:
            raisons.append("3 photos attendues")
        else:
            try:
                crees = completer(fiche, rapport["photos"], s, telecharger, racine)
            except Exception as e:  # photo illisible, réseau…
                raisons.append(f"photos : {type(e).__name__} : {str(e)[:150]}")
        if not raisons:
            ecarts = validateur.valider(fiche, fichier, strict=True)
            raisons = [f"{e.code} {e.message}" for e in ecarts if e.gravite in ("critique", "erreur")]
        if raisons:
            for c in crees:
                c.unlink(missing_ok=True)
            rapport["publication"] = {"etat": "refusé", "date": (jour or date.today()).isoformat(), "raisons": raisons[:10]}
            b.write_text(json.dumps(rapport, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
            igph.greffer("IRIS", f"publication refusée : {nom}", {"raisons": raisons[:5]}, racine=racine)
            resultats.append({"espece": nom, "etat": "refusé", "raisons": raisons[:5]})
            continue
        cible.write_text(json.dumps(fiche, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
        ordre_f = cible.parent / "_ordre.json"
        ordre = json.loads(ordre_f.read_text(encoding="utf-8")) if ordre_f.exists() else []
        if s not in ordre:
            ordre.append(s)
            ordre_f.write_text(json.dumps(ordre, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        rapport["publication"] = {"etat": "publié", "date": (jour or date.today()).isoformat()}
        b.write_text(json.dumps(rapport, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
        publiees.append((nom, fiche.get("nom") or nom, [cible, ordre_f, *crees]))
        resultats.append({"espece": nom, "etat": "publié", "raisons": []})
    if not publiees:
        return resultats
    textes = [f"Nouvelle fiche en bêta, écrite et vérifiée par le gouvernement d'IA : {commun} ({nom})." for nom, commun, _ in publiees]
    numero = publieur.ajouter_version("mineur", textes, racine, jour)
    if envoyer:
        base = _git(["rev-parse", "HEAD"], racine, robot=False).strip()
        fichiers = [str(p.relative_to(racine)) for _, _, ps in publiees for p in ps] + [publieur.VERSIONS]
        _git(["add", "--", *fichiers], racine)
        _git(["commit", "-q", "-m", f"Fiches du gouvernement d'IA en bêta (v{numero})"], racine)
        violations = igph.verifier_commits(base, "HEAD", racine)
        if violations:
            _git(["reset", "-q", "--hard", base], racine, robot=False)
            igph.greffer("IRIS", "publication refusée (Coffre-fort)", {"fichiers": [f for _, f in violations]}, racine=racine)
            return [{**r, "etat": "refusé", "raisons": ["Coffre-fort"]} if r["etat"] == "publié" else r for r in resultats]
        _git(["push", "-q", "origin", "HEAD:main"], racine, robot=False)
        subprocess.run(["gh", "workflow", "run", "pages.yml", "--ref", "main"], cwd=racine, capture_output=True)
    igph.greffer("IRIS", f"publication v{numero}", {"fiches": [n for n, _, _ in publiees]}, racine=racine)
    return resultats
