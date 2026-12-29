"""Liste européenne des espèces exotiques envahissantes préoccupantes pour l'Union (règlement (UE) n° 1143/2014,
article 7 : ni détention, ni vente, ni élevage, ni échange, ni libération), vérifiée par script, sans IA (2026-12-28).

La liste vient du texte consolidé officiel d'EUR-Lex (règlement d'exécution (UE) 2016/1141 modifié) et est gardée dans
reference/liste-ue-1143.json, avec les synonymes de chaque espèce lus sur GBIF (une fiche peut porter un autre nom que
le règlement : Eichhornia crassipes / Pontederia crassipes).

  verifier("Gambusia holbrooki")  -> {"etat": "listee" | "synonyme" | "forme" | "absente", "entree", "texte", "date"}
  python outils/liste_ue.py verifier "Nom scientifique"
  python outils/liste_ue.py maj <AAAAMMJJ>   (relit le texte consolidé à cette date et reconstruit la liste)
"""
import html
import json
import re
import sys
from datetime import date
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "outils"))
LISTE = RACINE / "reference" / "liste-ue-1143.json"
ENTREES_MIN = 111  # espèces du texte du 2025-08-07 : la liste ne fait que grandir, moins = lecture ratée, jamais acceptée
# Accès de l'Office des publications de l'UE prévu pour les programmes (EUR-Lex freine les robots).
CELLAR = "https://publications.europa.eu/resource/celex/02016R1141-{}"
# Espèces adoptées dont l'interdiction ne s'applique que plus tard : absentes du texte consolidé tant que la date n'est
# pas passée, mais aucune fiche ne doit les promouvoir entre-temps.
A_VENIR = [
    {"nom": "Celastrus orbiculatus", "applicable_le": "2027-08-02", "acte": "règlement d'exécution (UE) 2022/1203"},
    {"nom": "Castor canadensis", "applicable_le": "2027-08-07", "acte": "règlement d'exécution (UE) 2025/1422"},
    {"nom": "Neogale vison", "applicable_le": "2027-08-07", "acte": "règlement d'exécution (UE) 2025/1422",
     "autres": ["Neovison vison", "Mustela vison"]},
]
REGLEMENT = {"nom": "EUR-Lex — règlement (UE) n° 1143/2014 (espèces exotiques envahissantes)",
             "lien": "https://eur-lex.europa.eu/legal-content/FR/TXT/?uri=CELEX:32014R1143"}
_NOM = r"[A-Z][a-z]+(?: \([A-Z][a-z]+\))? (?:× )?[a-z][a-z-]{2,}"


def lien_texte(date_texte):
    return f"https://eur-lex.europa.eu/legal-content/FR/TXT/?uri=CELEX:02016R1141-{date_texte.replace('-', '')}"


def _propre(x):
    x = html.unescape(re.sub(r"<[^>]+>", " ", x))
    return re.sub(r"\s+", " ", re.sub(r"[►▼]\w+|◄", " ", x)).strip()


def _sans_sous_genre(nom):
    """« Lithobates (Rana) catesbeianus » → les deux noms qu'il désigne."""
    m = re.match(r"([A-Z][a-z]+) \(([A-Z][a-z]+)\) (.+)", nom)
    return [f"{m[1]} {m[3]}", f"{m[2]} {m[3]}"] if m else [nom]


def lire_texte(page):
    """Entrées de l'annexe : [{"nom", "autres" (noms donnés par le règlement lui-même), "forme"}]."""
    entrees = []
    for ligne in re.findall(r"<tr[^>]*>(.*?)</tr>", page, re.S):
        cases = [_propre(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", ligne, re.S)]
        # une espèce = trois cases, la deuxième étant un code douanier (NC)
        if len(cases) < 3 or not re.match(r"ex\b", cases[1]):
            continue
        m = re.match(_NOM, cases[0])
        if not m:
            raise ValueError(f"nom d'espèce illisible dans l'annexe : {cases[0][:80]}")
        noms = _sans_sous_genre(m[0])
        reste = cases[0][m.end():]
        noms += [n for x in re.findall(r"[(\[]\s*(" + _NOM + r")\b(?! et\b)", reste) for n in _sans_sous_genre(x)]
        forme = re.search(r"\b(?:f|var|subsp)\. ([a-z]+)", reste)
        sous = re.match(r" ([a-z]{4,})\b(?! )?", reste)  # sous-espèce sans rang écrit : Vespa velutina nigrithorax
        entrees.append({"nom": noms[0], "autres": list(dict.fromkeys(noms[1:])),
                        "forme": forme[1] if forme and forme[0].startswith("f.") else (sous[1] if sous else None)})
    # Notes « X désigne les espèces ou sous-espèces suivantes : L. californiae… » (Lampropeltis getula, 2025)
    texte = _propre(page)
    for m in re.finditer(r"(" + _NOM + r") \([^)]*\) désigne les espèces ou sous-espèces suivantes ?:(.*?)(?=\(\d+\)|$)", texte):
        e = next((e for e in entrees if e["nom"] == m[1]), None)
        if e is None:
            raise ValueError(f"note sur une espèce absente de l'annexe : {m[1]}")
        genre = m[1].split()[0]
        noms = [f"{genre} {x}" for x in re.findall(r"\b" + genre[0] + r"\. ([a-z]{3,})", m[2])]
        e["autres"] = list(dict.fromkeys(e["autres"] + [n for n in noms if n != m[1]]))
    if len(entrees) < ENTREES_MIN:
        raise ValueError(f"{len(entrees)} espèces lues, il en faut au moins {ENTREES_MIN} : page incomplète ou format changé")
    return entrees


def synonymes_gbif(nom, demander=None):
    """Noms (genre + espèce) que GBIF rattache à l'espèce ; noms ambigus ou mal appliqués ignorés."""
    if demander is None:
        import apis
        demander = apis._json
    m = demander("https://api.gbif.org/v1/species/match", {"name": nom, "strict": "true"})
    cle = m.get("acceptedUsageKey") or m.get("usageKey")
    if not cle or m.get("rank") not in ("SPECIES", "SUBSPECIES"):
        return []
    noms = [demander(f"https://api.gbif.org/v1/species/{cle}", {}).get("canonicalName")]
    for x in demander(f"https://api.gbif.org/v1/species/{cle}/synonyms", {"limit": 300}).get("results", []):
        if x.get("rank") == "SPECIES" and x.get("taxonomicStatus") in ("SYNONYM", "HOMOTYPIC_SYNONYM", "HETEROTYPIC_SYNONYM"):
            noms.append(x.get("canonicalName"))
    return sorted({n for n in noms if n and len(n.split()) == 2 and n != nom})


def _cle(nom):
    return " ".join((nom or "").replace("×", " ").replace("_", " ").split()[:2]).lower()


def charger(chemin=LISTE):
    d = json.loads(Path(chemin).read_text(encoding="utf-8"))
    if len(d.get("especes") or []) < ENTREES_MIN:
        raise ValueError("liste UE incomplète")
    if chemin == LISTE:  # texte plus récent lu par l'entretien mensuel (outils/entretien.py)
        try:
            r = json.loads((RACINE / "etat" / "liste-ue-recente.json").read_text(encoding="utf-8"))
            if r["texte_consolide"] > d["texte_consolide"] and len(r["especes"]) >= len(d["especes"]) * 0.95:
                return r
        except (OSError, ValueError, KeyError):
            pass
    return d


def verifier(nom, liste=None):
    """L'espèce est-elle sur la liste ? « listee » (nom du règlement), « synonyme » (nom rattaché par GBIF), « forme »
    (seule une forme ou sous-espèce est listée), « absente ». Un nom sans genre + espèce est refusé (ValueError)."""
    d = liste or charger()
    cle = _cle(nom)
    if len(cle.split()) != 2:
        raise ValueError(f"nom scientifique incomplet : {nom!r}")
    base = {"texte": d["source"], "date": d["texte_consolide"]}
    trouve = None
    for e in d["especes"]:
        directs = [_cle(x) for x in [e["nom"], *e.get("autres", [])]]
        if cle in directs:
            if e.get("forme") and cle == directs[0]:
                mots = nom.lower().split()
                trouve = trouve or {"etat": "listee" if e["forme"] in mots[2:] else "forme", "entree": e["nom"] + " " + e["forme"]}
                continue
            return {"etat": "listee", "entree": e["nom"], **base, **({"applicable_le": e["applicable_le"], "acte": e["acte"]} if e.get("applicable_le") else {})}
        if not e.get("forme") and cle in [_cle(x) for x in e.get("synonymes", [])]:
            trouve = trouve or {"etat": "synonyme", "entree": e["nom"]}
    return {**(trouve or {"etat": "absente", "entree": None}), **base}


def construire(page, date_texte, demander=None):
    d8 = f"{date_texte[:4]}-{date_texte[4:6]}-{date_texte[6:8]}"
    entrees = lire_texte(page)
    presents = {e["nom"] for e in entrees}
    entrees += [{"autres": [], "forme": None, **e} for e in A_VENIR if e["nom"] not in presents]
    for e in entrees:
        e["synonymes"] = [s for s in synonymes_gbif(e["nom"], demander) if s not in e["autres"]]
    return {"_lisez_moi": "Espèces exotiques envahissantes préoccupantes pour l'Union, lues par outils/liste_ue.py dans le "
                          "texte consolidé d'EUR-Lex. « autres » = noms donnés par le règlement ; « synonymes » = GBIF.",
            "texte_consolide": d8, "lu_le": date.today().isoformat(),
            "source": {"nom": f"EUR-Lex — liste de l'Union, règlement d'exécution (UE) 2016/1141, texte consolidé du {d8}",
                       "lien": lien_texte(d8)},
            "especes": entrees}


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    if len(argv) == 2 and argv[0] == "verifier":
        r = verifier(argv[1])
        print(json.dumps(r, ensure_ascii=False))
        return 0 if r["etat"] == "absente" else 1
    if len(argv) == 2 and argv[0] == "maj":
        import web
        code, _, _, octets = web.requete(CELLAR.format(argv[1]), {"Accept": "application/xhtml+xml, text/html", "Accept-Language": "fra"})
        if code != 200:
            print(f"texte consolidé du {argv[1]} : HTTP {code}")
            return 1
        d = construire(octets.decode("utf-8"), argv[1])
        LISTE.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
        print(f"{len(d['especes'])} espèces, texte consolidé du {d['texte_consolide']}")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
