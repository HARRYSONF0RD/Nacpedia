"""Correcteur de français par script, sans IA (2026-12-13) : première brique de l'agent du français (ÉCHO).

API publique LanguageTool (gratuite, ~20 requêtes/min, 20 000 caractères par requête). Signale seulement : ne corrige
rien. Les corrections seront proposées par ÉCHO, sans jamais changer un fait ni un nombre (vérifié par script).

  python outils/langue.py fiche data/especes/poisson/<fichier>.json   → fautes des textes d'une fiche
  python outils/langue.py texte "Les poisson est paisibles."          → fautes d'un texte
"""
import json
import re
import sys
import time
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import web  # noqa: E402

API = "https://api.languagetool.org/v2/check"
PAUSE = 3.5  # secondes entre deux requêtes : sous la limite publique de ~20 par minute
# Règles trop bavardes pour des fiches techniques (typographie fine, espaces insécables, répétitions de style)
IGNOREES = {"WHITESPACE_RULE", "FRENCH_WHITESPACE", "APOS_TYP", "TIRET", "UPPERCASE_SENTENCE_START", "FR_SPELLING_RULE_NOMS"}


def verifier(texte, envoyer=None):
    """Fautes de langue d'un texte : [{"message", "extrait", "propositions", "regle"}]."""
    if not isinstance(texte, str) or len(texte.strip()) < 3:
        return []
    params = urllib.parse.urlencode({"language": "fr", "text": texte[:6000]})  # GET : texte limité pour l'adresse
    if envoyer:
        donnees = envoyer(params)
    else:
        code, _, _, brut = web.requete(f"{API}?{params}", {"Accept": "application/json"})
        if code >= 400:
            raise web.ErreurWeb(f"LanguageTool HTTP {code}")
        donnees = json.loads(brut.decode("utf-8"))
    fautes = []
    for m in donnees.get("matches", []):
        regle = (m.get("rule") or {}).get("id", "")
        if regle in IGNOREES:
            continue
        debut, long_ = m.get("offset", 0), m.get("length", 0)
        fautes.append({"message": m.get("message", ""), "extrait": texte[max(0, debut - 20):debut + long_ + 20],
                       "propositions": [r["value"] for r in (m.get("replacements") or [])[:3]], "regle": regle})
    return fautes


_EN = set("the and of with for from to is are its at by or in this that which it be can has have their they not but as while when during no will these one two between near over among several days usually more most only also up".split())
_FR = set("le la les de des du et un une dans pour avec en à au aux est sont par sur ou qui que ne pas se son sa ses ce cette plus".split())


def en_anglais(texte):
    """Vrai si un texte destiné à la fiche est resté en anglais (script, 2026-12-29 : 5 champs de Pseudomugil gertrudae
    recopiés tels quels des pages anglaises, qu'aucun contrôle ne voyait). Une citation entre « » n'est pas comptée."""
    mots = re.findall(r"[a-zà-ÿœ]+", re.sub(r"«[^»]*»", " ", texte or "").lower())
    en, fr = sum(m in _EN for m in mots), sum(m in _FR for m in mots)
    return en >= 2 and en > fr


def textes_fiche(fiche, chemin=""):
    """Textes français d'une fiche (hors noms, liens, sources, preuves, photos)."""
    sauter = {"nomScientifique", "sources", "preuves", "image", "photosSecondaires", "lien", "id", "filtres", "legalite"}
    if isinstance(fiche, dict):
        for k, v in fiche.items():
            if k not in sauter:
                yield from textes_fiche(v, f"{chemin}.{k}" if chemin else k)
    elif isinstance(fiche, str) and len(fiche) > 15 and " " in fiche:
        yield chemin, fiche


def verifier_fiche(fiche, envoyer=None, pause=PAUSE):
    rapport = {}
    for i, (chemin, texte) in enumerate(textes_fiche(fiche)):
        if i and pause:
            time.sleep(pause)
        fautes = verifier(texte, envoyer)
        if fautes:
            rapport[chemin] = fautes
    return rapport


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    if len(argv) == 2 and argv[0] == "texte":
        res = {"texte": verifier(argv[1])}
    elif len(argv) == 2 and argv[0] == "fiche":
        res = verifier_fiche(json.loads(Path(argv[1]).read_text(encoding="utf-8")))
    else:
        print(__doc__)
        return 2
    for chemin, fautes in res.items():
        for f in fautes:
            print(f"- {chemin} : {f['message']} « …{f['extrait']}… » → {', '.join(f['propositions']) or '?'}")
    return 1 if any(res.values()) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
