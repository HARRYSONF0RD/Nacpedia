"""Répétition générale d'une fiche, sans dépenser une requête d'IA (2026-12-29, demande du fondateur : préparer le terrain).

La chaîne est rejouée pour de vrai avec les réponses que les IA ont déjà données (branche travail, etat/reprises/) ; les votes du
Sénat et les contrôles sont SIMULÉS. On voit donc les murs des scripts AVANT la nuit, pas ce que les IA décideront.
Rien n'est publié ni écrit : tout se passe dans un dossier temporaire.

  python outils/repetition.py "Pseudomugil gertrudae"                       votes et contrôles favorables
  python outils/repetition.py "Pseudomugil gertrudae" --non amenagement,nom   ces champs sont refusés (Sénat ou ALÉTHEIA)
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "outils"))
import agent  # noqa: E402
import agents  # noqa: E402
import briques  # noqa: E402
import chaine_fiche  # noqa: E402
import controleurs  # noqa: E402
import langue  # noqa: E402
import moteur  # noqa: E402
import senat  # noqa: E402
import validateur  # noqa: E402

_PAGE = re.compile(r'"id":\s*"(p\d+)",\s*"url":\s*"([^"]+)')


def _travail(chemin):
    r = subprocess.run(["git", "show", f"origin/travail:{chemin}"], cwd=RACINE, capture_output=True)
    return r.stdout.decode("utf-8") if r.returncode == 0 else None


def preparer(nom, dossier, lire=_travail):
    """Copie l'état de la fiche dans le dossier temporaire. Renvoie (mémoire, brouillon)."""
    s, sortie = validateur.slug(nom), []
    for chemin in (f"etat/reprises/{s}.json", f"etat/brouillons/{s}.json", "etat/recettes.json"):
        t = lire(chemin)
        if t:
            (dossier / chemin).parent.mkdir(parents=True, exist_ok=True)
            (dossier / chemin).write_text(t, encoding="utf-8")
        sortie.append(json.loads(t) if t else {})
    if (RACINE / briques.RECETTES).exists():
        shutil.copytree(RACINE / briques.RECETTES, dossier / briques.RECETTES, dirs_exist_ok=True)
    return sortie[0], sortie[1]


def repondeur(reponses, dire):
    """Faux Aiguilleur : une demande qui n'est pas en mémoire reçoit l'ancienne réponse la plus proche (même page, ou ancienne
    rédaction de CADMOS) ; sinon « aucun moteur »."""
    servies = set()

    def demander(messages, **k):
        m = _PAGE.search(str(messages[-1].get("content")))
        for cle, liste in reversed(list(reponses.items())):
            t = liste[-1]["texte"]
            if m and cle not in servies and '"extrait"' in t and re.search(r'"source":\s*"' + m[1] + '"', t):
                servies.add(cle)
                dire(f"page changée depuis la nuit, ancienne lecture reprise : {m[2]}")
                return dict(liste[-1])
            if not m and k.get("seulement") and '"tri"' in t[:40] and "Réécriture" not in str(messages[0].get("content"))[:9000]:
                dire("la demande à CADMOS a changé : il réécrira vraiment cette nuit (ancienne rédaction reprise ici)")
                return dict(liste[-1])
        raise moteur.AucunMoteur("aucun moteur disponible : répétition")
    demander.vrai_moteur = True
    return demander


def repeter(nom, non=(), etat=None, outils=None, dire=print, anciennes_regles=False):
    """Renvoie le rapport de la chaîne. etat = (mémoire, brouillon) pour les tests ; outils = {"api", "lire"…} de la chaîne.
    anciennes_regles : lecture et langue comme lors de la nuit gardée, pour aller voir les étapes suivantes."""
    non, vrai = set(non), agent.Agent.lancer
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        d = Path(d)
        memoire, brouillon = etat or preparer(nom, d)
        if not (memoire.get("reponses") or memoire.get("point")):
            return {"etat": "impossible", "etape": "mémoire", "raisons": [f"aucune réponse gardée pour {nom} : rien à répéter (la fiche n'est pas en attente)"]}
        fichier, ancienne = brouillon.get("fichier") or "poisson", brouillon.get("fiche") or {}

        def vote(items, pages, famille=None, **k):
            sortie = {}
            for i in items:
                r, n = bool(i.get("renforce")), 5 if i.get("renforce") else 3
                issue = "non" if i["champ"] in non else "oui"
                dire(f"Sénat {'renforcé ' if r else ''}(simulé {issue}) : {i['champ']} = {str(i['valeur'])[:90]}")
                sortie[i["champ"]] = {"issue": issue, "raison": "vote simulé", "votes": [], "renforce": r,
                                      "oui": (n if r else 2) if issue == "oui" else 0, "valides": n, "pour": [], "contre": []}
            return sortie

        def lancer(self, entree, **k):
            base = {"famille": "openai", "moteur": "simulé", "jetons": 0, "essais": 1}
            if self is controleurs.VERIFICATEUR:
                return {**base, "sortie": {"verdicts": [{"champ": c["champ"], "verdict": "démentie" if c["champ"] in non else "confirmée",
                                                         "raison": "verdict simulé"} for c in entree["champs"]]}}
            try:
                return vrai(self, entree, **k)
            except agent.ErreurAgent:
                if self is agents.PLUME:  # accroche provisoire : seulement pour franchir l'étape
                    els = entree["elements"][:2]
                    return {**base, "sortie": {"accroche": " ".join(str(x["valeur"]) for x in els), "faits": [x["id"] for x in els]}}
                dire(f"{self.nom} ({self.fonction}) : pas de réponse gardée")
                raise

        def legalite(*a, **k):
            """Sans la clé Species+ sur le PC : la légalité trouvée la dernière nuit."""
            ids = (ancienne.get("preuves") or {}).get("legalite") or []
            infos = (ancienne.get("sources") or {}).get("informations") or []
            if not ancienne.get("legalite"):
                raise RuntimeError("pas de légalité gardée")
            return ancienne["legalite"], [{c: v for c, v in s.items() if c != "id"} for s in infos if s.get("id") in ids]

        def photos(nom_):
            raise RuntimeError("arrivée aux photos : la répétition s'arrête ici")

        modeles = [p for p in sorted((RACINE / "data" / "especes" / fichier).glob("*.json")) if not p.name.startswith("_")]
        modele = json.loads(modeles[0].read_text(encoding="utf-8"))
        faits_ = briques.faits
        with mock.patch.object(senat, "voter_lot", vote), mock.patch.object(agent.Agent, "lancer", lancer), \
                mock.patch.object(controleurs, "_alertes_ia", lambda *a, **k: ([], [], [])), \
                mock.patch.object(chaine_fiche, "legalite_par_script", legalite), \
                mock.patch.object(briques, "faits", lambda pages: faits_(pages, racine=d)), \
                mock.patch.object(moteur, "budget_jetons", lambda *a, **k: 3400 if "google" in str(a) + str(k) else 124400):
            if anciennes_regles:
                pile = [mock.patch.object(agents.EXTRACTEUR, "nettoyer", None), mock.patch.object(langue, "en_anglais", lambda x: False)]
            else:
                pile = []
            for x in pile:
                x.start()
            o = {"demander": repondeur(memoire.get("reponses") or {}, dire), "photos": photos, **(outils or {})}
            try:
                r = chaine_fiche.lancer(nom, fichier, modele, outils=o, racine=d)
            finally:
                for x in pile:
                    x.stop()
    r["franchie"] = r["etat"] == "attente" and r["etape"] == "photos"
    return r


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("nom")
    p.add_argument("--non", default="", help="champs refusés, séparés par des virgules")
    a = p.parse_args(argv)
    subprocess.run(["git", "fetch", "-q", "origin", "travail"], cwd=RACINE, capture_output=True)
    non = [c for c in a.non.split(",") if c]
    r = repeter(a.nom, non)
    if r["etat"] == "attente" and r["etape"] in ("réponse", "CADMOS"):
        print(f"\nLa rédaction gardée ne suit plus les règles ou les faits d'aujourd'hui : {str(r['raisons'][0])[:220]}…\n"
              "CADMOS la refera donc cette nuit. Second passage avec l'ancienne lecture, pour voir la suite :\n")
        r = repeter(a.nom, non, anciennes_regles=True)
    print("\n" + ("OK : la fiche franchit toutes les étapes par script et arrive aux photos." if r["franchie"] else
                  f"ARRÊT : {r['etat']} à l'étape « {r['etape']} »") if "franchie" in r else "\n" + r["raisons"][0])
    if not r.get("franchie"):
        for x in r["raisons"][:12]:
            print("  -", str(x)[:300])
    for m in (r.get("etapes") or {}).get("manques") or []:
        print(f"  champ vidé : {m['champ']} ({m['motif'][:120]})")
    print("Rappel : votes et contrôles simulés, les vraies IA peuvent refuser.")
    return 0 if r.get("franchie") else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
