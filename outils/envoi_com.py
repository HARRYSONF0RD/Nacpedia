"""Envoi des brouillons de HERMÈS sur GitHub (script sans IA, PLAN.md « Communication sur GitHub »).

HERMÈS (outils/com.py) PRÉPARE ; ce script ENVOIE, après avoir revérifié par lui-même :
- STOP inactif ;
- au plus 1 README et 1 Release ENVOYÉS par week-end (semaine ISO), comptés dans les brouillons marqués « envoyé » ;
- le texte repasse par le Filtre des signalements (consignes cachées, code, chemins) et ne contient aucune mention @compte ;
- liens seulement vers le site et le dépôt (com._lien_permis) ;
- Release : le tag (vX.Y.Z) doit exister dans versions.json ; un tag déjà publié n'est jamais réécrit.
README : seul le bloc entre <!-- nacpedia:debut --> et <!-- nacpedia:fin --> est remplacé (ajouté à la fin la première fois).
Le commit et l'envoi sont faits par le flux GitHub (session du dimanche). Les discussions ne sont pas encore envoyées.

  python outils/envoi_com.py            envoie ce qui est prêt (README écrit sur le disque, Release par gh)
  python outils/envoi_com.py --essai    dit ce qui serait envoyé, sans rien changer
"""
import json
import re
import subprocess
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "outils"))
import com  # noqa: E402
import filtre_signalements as filtre  # noqa: E402
import igph  # noqa: E402

README = "README.md"
DEBUT, FIN = "<!-- nacpedia:debut", "<!-- nacpedia:fin -->"
MENTION_COMPTE = re.compile(r"(?<![\w/])@[A-Za-z0-9-]{1,39}\b")
LIEN = re.compile(r"https?://[^\s)\]>]+")


def controler_texte(texte):
    """Refus (liste) si le texte n'est pas publiable tel quel."""
    refus = []
    if MENTION_COMPTE.search(texte):
        refus.append("mention @compte interdite")
    for u in LIEN.findall(texte):
        if not com._lien_permis(u):
            refus.append(f"lien hors du site et du dépôt : {u}")
    try:
        # Les deux balises du bloc README sont écrites par script : retirées avant le Filtre (commentaires HTML).
        nu = re.sub(r"<!-- nacpedia:(debut[^>]*|fin) -->", "", texte)
        v = filtre.filtrer("Communication HERMÈS", nu)
        if not v["accepte"]:
            refus += [f"Filtre : {m}" for m in v["motifs"]]
    except Exception as e:  # noqa: BLE001 — un filtre en panne bloque l'envoi
        refus.append(f"Filtre indisponible : {e}")
    return refus


def remplacer_bloc(readme, bloc):
    if DEBUT in readme and FIN in readme:
        avant = readme[:readme.index(DEBUT)]
        apres = readme[readme.index(FIN) + len(FIN):]
        return avant + bloc + apres
    return readme.rstrip("\n") + "\n\n" + bloc + "\n"


def _tag_existe(tag):
    r = subprocess.run(["gh", "release", "view", tag, "--repo", com.DEPOT], capture_output=True, text=True)
    return r.returncode == 0


def envoyer(racine=RACINE, essai=False, gh=None):
    """Renvoie la liste des actions [{fichier, type, etat, motif}]."""
    racine = Path(racine)
    if igph.stop_actif(racine):
        return [{"etat": "rien", "motif": "STOP actif"}]
    dossier = racine / com.DOSSIER
    versions = {"v" + v["version"] for v in json.loads((racine / "versions.json").read_text(encoding="utf-8"))}
    actions, envoyes = [], {}
    fichiers = sorted(dossier.glob("*.json")) if dossier.exists() else []
    for f in fichiers:
        b = json.loads(f.read_text(encoding="utf-8"))
        if str(b.get("etat", "")).startswith("envoyé"):
            cle = (b.get("week_end"), b.get("type"))
            envoyes[cle] = envoyes.get(cle, 0) + 1
    for f in fichiers:
        b = json.loads(f.read_text(encoding="utf-8"))
        t, we = b.get("type"), b.get("week_end")
        if not str(b.get("etat", "")).startswith("brouillon") or t not in ("readme", "release"):
            continue
        if envoyes.get((we, t), 0) >= 1:
            actions.append({"fichier": f.name, "type": t, "etat": "refusé", "motif": f"un {t} déjà envoyé ce week-end"})
            continue
        texte = b.get("bloc_readme") if t == "readme" else b.get("corps", "")
        refus = controler_texte(texte or "") + ([] if texte else ["brouillon vide"])
        if t == "release":
            if b.get("tag") not in versions:
                refus.append(f"tag {b.get('tag')} absent de versions.json")
            elif not essai and (gh or _tag_existe)(b["tag"]):
                refus.append(f"la Release {b['tag']} existe déjà (jamais réécrite)")
        if refus:
            b["etat"] = "refusé à l'envoi"
            b["refus_envoi"] = refus
            actions.append({"fichier": f.name, "type": t, "etat": "refusé", "motif": "; ".join(refus)[:300]})
        elif essai:
            actions.append({"fichier": f.name, "type": t, "etat": "serait envoyé", "motif": ""})
            continue
        elif t == "readme":
            chemin = racine / README
            chemin.write_text(remplacer_bloc(chemin.read_text(encoding="utf-8"), texte), encoding="utf-8", newline="\n")
            b["etat"] = "envoyé (README, commit du flux)"
            actions.append({"fichier": f.name, "type": t, "etat": "envoyé", "motif": ""})
        else:
            r = subprocess.run(["gh", "release", "create", b["tag"], "--repo", com.DEPOT, "--title", b.get("titre") or b["tag"],
                                "--notes", texte], capture_output=True, text=True)
            if r.returncode:
                b["etat"] = "brouillon — envoi échoué"
                actions.append({"fichier": f.name, "type": t, "etat": "échec", "motif": r.stderr.strip()[:300]})
            else:
                b["etat"] = f"envoyé (Release {b['tag']})"
                actions.append({"fichier": f.name, "type": t, "etat": "envoyé", "motif": ""})
        if b["etat"].startswith("envoyé"):
            envoyes[(we, t)] = envoyes.get((we, t), 0) + 1
        igph.greffer("HERMÈS (envoi)", b["etat"], {"fichier": f.name, "type": t}, racine=racine)
        f.write_text(json.dumps(b, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    return actions


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(envoyer(essai="--essai" in sys.argv), ensure_ascii=False, indent=1))
