"""L'atelier : les gestes d'entretien et de développement en une commande (2026-12-29, demande du fondateur). Script sans IA.

  python outils/atelier.py verifier [--rapide]    tout contrôler avant un envoi (carte, coffre, tests, construction, navigateur)
  python outils/atelier.py bilan [--jours 7]      taux de réussite des fiches, causes d'échec, tâches, forge, alertes
  python outils/atelier.py photo <fiche>          photos libres possibles pour une fiche (nom du fichier sans .json)
  python outils/atelier.py photo <fiche> <principale|gauche|droite> <n° ou lien> [--appliquer]
                                                  change une photo : licence, auteur, taille et doublon vérifiés

« verifier » scelle le coffre-fort : réservé à une personne sur son PC, jamais dans une session de nuit.
"""
import argparse
import json
import os
import subprocess
import sys
import time
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "outils"))
import anticipation  # noqa: E402
import entretien  # noqa: E402
import iris  # noqa: E402
import photographe  # noqa: E402
import photos  # noqa: E402
import validateur  # noqa: E402

# --- Vérifier avant d'envoyer ---------------------------------------------------------------------

PY = sys.executable
ETAPES = [  # (nom, commande, gardée en mode rapide)
    ("Carte de l'architecture", [PY, "outils/carte.py"], True),
    ("Coffre-fort scellé", [PY, "outils/igph.py", "coffre", "sceller"], True),
    ("Fiches conformes", [PY, "outils/validateur.py", "tout"], True),
    ("Tests", [PY, "-m", "unittest", "discover", "-s", "tests"], False),
    ("Site construit", [PY, "scripts/construire.py"], True),
    ("Pages dans un navigateur", ["node", "outils/testeur.mjs", "public"], False),
]


def _executer(commande):
    r = subprocess.run(commande, cwd=RACINE, capture_output=True, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    return r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace")


def verifier(rapide=False, executer=_executer, dire=print):
    """Vrai si tout est vert. S'arrête à la première étape ratée et montre pourquoi."""
    if os.environ.get("GITHUB_ACTIONS") == "true":
        raise SystemExit("refusé : le coffre-fort ne se scelle jamais dans une session automatique")
    executer(["git", "fetch", "-q", "origin", "main"])
    code, sortie = executer(["git", "rev-list", "--count", "HEAD..origin/main"])
    if code == 0 and sortie.strip().isdigit() and int(sortie):
        dire(f"✘ En retard de {sortie.strip()} envoi(s) sur GitHub : lancer d'abord « git pull --rebase »")
        return False
    for nom, commande, toujours in ETAPES:
        if rapide and not toujours:
            dire(f"– {nom} : sauté (mode rapide)")
            continue
        debut = time.time()
        code, sortie = executer(commande)
        dire(f"{'✘' if code else '✔'} {nom} ({time.time() - debut:.0f} s)")
        if code:
            dire("\n".join("    " + l[:200] for l in sortie.strip().splitlines()[-15:]))
            return False
    _, etat = executer(["git", "status", "--short"])
    dire(f"Tout est vert. {len(etat.splitlines())} fichier(s) à envoyer." + (" Mode rapide : tests et navigateur restent à faire." if rapide else ""))
    return True


# --- Bilan ----------------------------------------------------------------------------------------

def _travail(chemin):
    r = subprocess.run(["git", "show", f"origin/travail:{chemin}"], cwd=RACINE, capture_output=True)
    return r.stdout.decode("utf-8") if r.returncode == 0 else ""


def _json(texte, defaut):
    try:
        return json.loads(texte)
    except ValueError:
        return defaut


def bilan(jours=7, lire=_travail, aujourd_hui=None):
    """Chiffres de la période, tirés des journaux de la branche travail. Une fiche en attente n'est ni réussie ni ratée."""
    fin = aujourd_hui or date.today()
    depuis = (fin - timedelta(days=jours - 1)).isoformat()
    lignes = lambda f: [x for x in (_json(l, None) for l in lire(f).splitlines()) if isinstance(x, dict)]
    nuits = [n for n in lignes("etat/sessions.jsonl") if n.get("date", "")[:10] >= depuis]
    essais = []
    for n in nuits:
        for t in n.get("taches") or []:
            if t.get("tache") == "Chaîne d'une fiche" and " : " in t.get("resultat", ""):
                nom, reste = t["resultat"].split(" : ", 1)
                if reste.split(" ")[0] in ("brouillon", "abandon", "attente"):
                    essais.append((n["date"][:10], nom, reste.split(" ")[0], reste.partition("(")[2].partition(")")[0]))
    reussis, rates = [e for e in essais if e[2] == "brouillon"], [e for e in essais if e[2] == "abandon"]
    causes = Counter(anticipation.type_de(r) for e in lignes("etat/erreurs-chaine.jsonl") if e.get("date", "") >= depuis for r in e.get("raisons") or [])
    suivi = (_json(lire("etat/taches.json"), {}) or {}).get("suivi") or {}
    alertes = _json(lire("etat/entretien/alertes.json"), {}) or {}
    finis = len(reussis) + len(rates)
    return {"depuis": depuis, "nuits": len(nuits), "requetes": sum(n.get("requetes") or 0 for n in nuits), "essais": essais,
            "reussies": len(reussis), "refusees": len(rates), "en_attente": len(essais) - finis,
            "taux": round(100 * len(reussis) / finis) if finis else None, "causes": causes.most_common(6),
            "taches": len(suivi), "taches_en_echec": sorted(t.get("titre") or c for c, t in suivi.items() if t.get("echecs")),
            "outils_forge": len((_json(lire("etat/recettes.json"), {}) or {}).get("recettes") or []),
            "alertes_graves": [f"{a.get('sujet')} : {a.get('detail')} ({a.get('cible')})" for l in alertes.values() if isinstance(l, list)
                               for a in l if a.get("gravite") == "bloquante"]}


def afficher_bilan(b, dire=print):
    dire(f"BILAN depuis le {b['depuis']} : {b['nuits']} nuit(s), {b['requetes']} requête(s) d'IA")
    dire(f"Fiches : {b['reussies']} réussie(s), {b['refusees']} refusée(s), {b['en_attente']} passage(s) en attente. "
         + (f"Taux de réussite : {b['taux']} % (objectif 80 %)" if b["taux"] is not None else "Aucun essai terminé : pas de taux.")
         + (" Trop peu d'essais pour conclure." if b["taux"] is not None and b["reussies"] + b["refusees"] < 10 else ""))
    for jour, nom, etat, etape in b["essais"]:
        dire(f"  {jour}  {nom} : {etat} ({etape})")
    if b["causes"]:
        dire("Causes de refus : " + " ; ".join(f"{c} ({n})" for c, n in b["causes"]))
    dire(f"Tâches : {b['taches']} suivies" + (f", en échec : {', '.join(b['taches_en_echec'])}" if b["taches_en_echec"] else ", aucune en échec"))
    dire(f"Outils adoptés par la forge : {b['outils_forge']}")
    dire(f"Alertes graves : {len(b['alertes_graves'])}")
    for a in b["alertes_graves"][:10]:
        dire("  - " + a[:200])


# --- Changer une photo ----------------------------------------------------------------------------

ROLES = {"principale": "", "gauche": "-2", "droite": "-3"}


def _fiche(slug, racine):
    trouve = [p for p in (Path(racine) / "data" / "especes").glob(f"*/{slug}.json")]
    if len(trouve) != 1:
        raise SystemExit(f"fiche introuvable : {slug}")
    return trouve[0], json.loads(trouve[0].read_text(encoding="utf-8"))


def photos_possibles(slug, racine=RACINE, candidates=photos.candidates):
    _, fiche = _fiche(slug, racine)
    nom = entretien.nom_binominal(fiche)
    if not nom:
        raise SystemExit(f"nom scientifique inutilisable : {fiche.get('nomScientifique')}")
    return candidates(nom)[0]


def changer_photo(slug, role, choix, racine=RACINE, candidates=photos.candidates, telecharger=None, appliquer=False, legende=None):
    """Seules les photos déjà filtrées (licence libre, auteur connu, taille) sont acceptées. Le Validateur repasse sur la fiche :
    une erreur nouvelle = tout est remis comme avant. Renvoie (réussi, message)."""
    if role not in ROLES:
        raise SystemExit("place inconnue : " + ", ".join(ROLES))
    p, fiche = _fiche(slug, racine)
    liste = photos_possibles(slug, racine, candidates)
    c = liste[int(choix) - 1] if str(choix).isdigit() and 0 < int(choix) <= len(liste) else next((x for x in liste if x["lien"] == choix), None)
    if not c:
        return False, "photo absente de la liste des photos libres : refusée"
    actuelles = {"principale": fiche.get("image"), **{r: ((fiche.get("photosSecondaires") or {}).get(r) or {}).get("image") for r in ("gauche", "droite")}}
    octets = (telecharger or (lambda u: photographe.telecharger(u)[0]))(c["url"])
    empreinte = photos.dhash(octets)
    for r, image in actuelles.items():
        f = Path(racine) / "site" / (image or "")
        if r != role and image and f.exists() and photos.distance(empreinte, photos.dhash(f.read_bytes())) <= photos.DISTANCE_DOUBLON:
            return False, f"même photo que « {r} » : refusée"
    resume = f"{c['lien']} ({c['auteur']}, {c['licence']})"
    if not appliquer:
        return True, f"possible : {resume}. Ajouter --appliquer pour la poser, après l'avoir regardée (bonne espèce ?)"
    rel = actuelles[role] or f"images/{slug}{ROLES[role]}.jpg"
    cible, texte_avant = Path(racine) / "site" / rel, p.read_bytes()
    image_avant = cible.read_bytes() if cible.exists() else None
    fautes = lambda x: {(e.code, e.message) for e in validateur.valider(x, p.parent.name) if e.gravite in ("critique", "erreur")}
    deja = fautes(fiche)
    credit = {"auteur": c["auteur"], "licence": c["licence"], "lien": c["lien"], "alt": legende or fiche["nomScientifique"]}
    try:
        iris.enregistrer_photo(octets, cible)
        if role == "principale":
            fiche["image"] = rel
            fiche.setdefault("sources", {})["photo"] = credit
        else:
            fiche.setdefault("photosSecondaires", {})[role] = {"image": rel, "legende": legende or fiche["nomScientifique"], **credit}
        nouvelles = fautes(fiche) - deja
        if nouvelles:
            raise ValueError(" ; ".join(m for _, m in sorted(nouvelles)))
        entretien._ecrire_fiche(p, fiche)
    except Exception as e:  # noqa: BLE001 — quoi qu'il arrive, la fiche et l'image reviennent à leur état d'avant
        p.write_bytes(texte_avant)
        if image_avant is None:
            cible.unlink(missing_ok=True)
        else:
            cible.write_bytes(image_avant)
        return False, f"remis comme avant : {str(e)[:300]}"
    return True, f"posée : {resume}. Ensuite : atelier.py verifier, une entrée dans versions.json, puis l'envoi"


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(dest="geste", required=True)
    s.add_parser("verifier").add_argument("--rapide", action="store_true")
    s.add_parser("bilan").add_argument("--jours", type=int, default=7)
    f = s.add_parser("photo")
    f.add_argument("fiche")
    f.add_argument("role", nargs="?")
    f.add_argument("choix", nargs="?")
    f.add_argument("--legende")
    f.add_argument("--appliquer", action="store_true")
    a = p.parse_args(argv)
    if a.geste == "verifier":
        return 0 if verifier(a.rapide) else 1
    if a.geste == "bilan":
        subprocess.run(["git", "fetch", "-q", "origin", "travail"], cwd=RACINE, capture_output=True)
        afficher_bilan(bilan(a.jours))
        return 0
    if not a.choix:
        for i, c in enumerate(photos_possibles(a.fiche), 1):
            print(f"{i:>2}. {c['lien']}\n    {c['auteur']} | {c['licence']} | {c.get('largeur') or '?'} px")
        return 0
    ok, message = changer_photo(a.fiche, a.role, a.choix, appliquer=a.appliquer, legende=a.legende)
    print(("✔ " if ok else "✘ ") + message)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
