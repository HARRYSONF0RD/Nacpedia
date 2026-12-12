"""Journal public des nuits (script sans IA, demande du fondateur du 2026-12-12 : transparence maximale).

Transforme l'historique des sessions (etat/sessions.jsonl, écrit par outils/session.py) en un fichier public
site/journal-nuits.json, affiché sur la page « Journal » du site (site/journal.html). Le texte est fabriqué par ce
script à partir des comptes rendus : aucune IA ne l'écrit, il ne peut ni enjoliver ni cacher un échec.
Rien de personnel : pas de nom de compte de visiteur, pas de contenu de message rejeté, pas de clé ; les suites
de caractères qui ressemblent à une clé sont masquées par précaution.
Publié une fois par semaine (le dimanche, flux « Session de nuit »), pour ne pas reconstruire le site chaque nuit.

  python outils/journal_nuits.py            écrit site/journal-nuits.json
"""
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
HISTORIQUE = "etat/sessions.jsonl"
SORTIE = "site/journal-nuits.json"
NUITS_MAX = 90
CLE = re.compile(r"\b[A-Za-z0-9_\-]{32,}\b")
ADRESSE = re.compile(r"https?://\S+")


def propre(texte):
    t = CLE.sub("[masqué]", str(texte))
    t = ADRESSE.sub(lambda m: m.group(0) if "harrysonf0rd" in m.group(0).lower() else "[lien]", t)
    return t[:400]


def nuit_publique(n):
    lignes = [f"{propre(t['tache'])} : {propre(t['resultat'])}" for t in n.get("taches", [])]
    return {
        "date": str(n.get("date", ""))[:10], "jour": n.get("jour"),
        "essai": n.get("mode") == "a_blanc",
        "etat": propre(n.get("etat", "")),
        "requetes": n.get("requetes", 0), "budget": n.get("budget"),
        "lignes": lignes,
    }


def construire(racine=RACINE):
    f = Path(racine) / HISTORIQUE
    nuits = []
    if f.exists():
        for ligne in f.read_text(encoding="utf-8").splitlines():
            try:
                nuits.append(json.loads(ligne))
            except ValueError:
                continue
    nuits = [nuit_publique(n) for n in nuits[-NUITS_MAX:]][::-1]
    return {"mis_a_jour": datetime.now(timezone.utc).strftime("%Y-%m-%d"), "nuits": nuits}


def ecrire(racine=RACINE):
    j = construire(racine)
    sortie = Path(racine) / SORTIE
    sortie.write_text(json.dumps(j, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    return j


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(f"{len(ecrire()['nuits'])} nuit(s) dans {SORTIE}")
