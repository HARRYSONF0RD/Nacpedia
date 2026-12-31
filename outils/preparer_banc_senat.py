"""Prépare outils/banc_senat.json : 12 phrases vraies (relues face aux sources) et 12 phrases faussées exprès, avec les mêmes faits."""
import json, re, sys
from pathlib import Path
R = {x["espece"]: x for x in json.load(open(sys.argv[1], encoding="utf-8"))}
CAS = {
 "Hemigrammus pulcher": {
  "comportement.cohabitation": (r"^cohabitation :", None, "Peut vivre avec de grands cichlidés et des poissons très vifs, qui le stimulent. Éviter les Corydoras et les rasboras."),
  "niveauDifficulte": (r"^difficulté :", "Intermédiaire", "Débutant"),
  "caracteristiques.zoneDeNage": (r"^zone :", "Pleine eau", "Fond"),
  "caracteristiques.esperanceDeVie": (r"^espérance", "5 ans", "12 ans")},
 "Hyphessobrycon sweglesi": {
  "parametresEau.volumeMinimum": (r"^volume", "80 litres", "30 litres"),
  "parametresEau.dimensionsBacMin": (r"^base du bac", "80 × 30 cm", "40 × 20 cm"),
  "nom": (r"^nom commun", "Fantôme rouge", "Néon rose"),
  "caracteristiques.dimorphismeSexuel": (r"^sexes :", None, "La femelle a les nageoires plus développées ; le mâle a le ventre plus rond.")},
 "Pseudomugil signifer": {
  "comportement.tailleGroupe": (r"^groupe", None, "Au moins 2 individus"),
  "parametresEau.volumeMinimum": (r"^volume", "60 litres", "20 litres"),
  "parametresEau.dimensionsBacMin": (r"^base du bac", "60 × 30 cm", "30 × 20 cm"),
  "comportement.cohabitation": (r"^cohabitation :", "Convient à un aquarium communautaire paisible.", "Convient à un aquarium communautaire paisible. Possible avec des poissons arc-en-ciel.") if True else (r"", None, "Peut vivre avec de gros poissons vifs ou agressifs, il sait se défendre.")}}
lots = []
for nom, champs in CAS.items():
    r = R[nom]; faits = r["etapes"]["faits"]; votes = r["programme"]["votes"]; a, b = [], []
    for i, (c, (motif, vrai, faux)) in enumerate(champs.items()):
        f = [x for x in faits if re.search(motif, x["valeur"])]
        vrai = vrai or votes[c]["valeur"]
        if c == "comportement.cohabitation": f = f[:6]
        print(nom, c, len(f), "|", vrai, "|", faux, "|", [x["extrait"][:110] for x in f][:6])
        assert f, c
        v, x = {"champ": c, "valeur": vrai, "faits": f, "vrai": True}, {"champ": c, "valeur": faux, "faits": f, "vrai": False}
        (a if i % 2 else b).append(v); (b if i % 2 else a).append(x)
    lots += [{"espece": nom, "items": a}, {"espece": nom, "items": b}]
Path("outils/banc_senat.json").write_text(json.dumps(lots, ensure_ascii=False, indent=1), encoding="utf-8")
print(len(lots), "lots")
