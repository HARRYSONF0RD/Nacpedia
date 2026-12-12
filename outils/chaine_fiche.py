"""La chaîne complète d'une fiche (étapes 5 à 7 réunies), sans aucune publication.

  API (script) → ARGOS → sources : pré-notation par script, THÉMIS pour les inconnues → lecture des pages (script)
  → ARIANE (extraits vérifiés) → CADMOS → ALÉTHEIA + LYNCÉE + ASCLÉPIOS → HÉLIOS → Validateur strict

Le résultat est un BROUILLON : etat/brouillons/<nom-scientifique>.json (fiche + rapport de chaque étape), jamais
data/especes/. La mise en ligne passe plus tard par le conseil (vote, rodage) puis par le Publieur, seul à publier.
Le même moteur d'IA n'est jamais imposé d'une étape à l'autre ; le contrôle croisé (3.8) est appliqué partout.
Chaque étape est notée par le Greffier. STOP actif = rien ne démarre.

  python outils/chaine_fiche.py "Nom scientifique" <fichier> [--modele <chemin d'une fiche existante>]
"""
import json
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "outils"))
import agents  # noqa: E402
import apis  # noqa: E402
import controleurs  # noqa: E402
import igph  # noqa: E402
import photographe  # noqa: E402
import photos  # noqa: E402
import validateur  # noqa: E402
import web  # noqa: E402
from agent import ErreurAgent  # noqa: E402

BROUILLONS = "etat/brouillons"
FAITS_MIN = 6           # moins de faits prouvés = pas de rédaction
SOURCES_MAX = 10
TEXTE_PAGE_MAX = 1800   # caractères par page envoyés à ARIANE (limite de 8 000 jetons par minute chez Groq)


def _api(nom):
    donnees = {}
    for cle in ("gbif", "inaturalist", "wikidata", "uicn"):
        try:
            donnees[cle] = apis.CLIENTS[cle](nom)
        except Exception as e:  # noqa: BLE001 — une API muette n'arrête pas la chaîne
            donnees[cle] = {"erreur": str(e)[:200]}
    return donnees


# Adresses directes vers des sites sérieux (liste blanche surtout), construites par script à partir du nom
# scientifique : sans moteur de recherche web (config/web.json « aucun »), c'est ce qui donne à ARGOS des pages
# lisibles (les pages de GBIF, iNaturalist et UICN refusent les robots). Une page absente est simplement écartée.
ADRESSES = {
    "*": ["https://fr.wikipedia.org/wiki/{Genre_espece}", "https://en.wikipedia.org/wiki/{Genre_espece}",
          "https://animaldiversity.org/accounts/{Genre_espece}/"],
    "poisson": ["https://www.fishbase.se/summary/{Genre-espece}.html", "https://www.seriouslyfish.com/species/{genre-espece}/"],
    "terrarium": ["https://reptile-database.reptarium.cz/species?genus={Genre}&species={espece}", "https://reptifiles.com/{genre-espece}-care/"],
    "amphibiens": ["https://amphibiaweb.org/cgi/amphib_query?where-genus={Genre}&where-species={espece}"],
    "plantes": ["https://powo.science.kew.org/results?q={Genre}%20{espece}"],
}


def adresses_directes(nom, fichier):
    mots = (nom or "").split()
    if len(mots) < 2:
        return []
    g, e = mots[0].capitalize(), mots[1].lower()
    valeurs = {"{Genre_espece}": f"{g}_{e}", "{Genre-espece}": f"{g}-{e}", "{genre-espece}": f"{g.lower()}-{e}",
               "{Genre}": g, "{espece}": e}
    sortie = []
    for modele in ADRESSES.get(fichier, []) + ADRESSES["*"]:
        for cle, v in valeurs.items():
            modele = modele.replace(cle, v)
        sortie.append(modele)
    return sortie


def _lire(url):
    p = web.lire_page(url)
    return p["texte"]


def champs_voulus(modele):
    return sorted({c.split(".")[0] for c, _ in controleurs._feuilles(modele)} - controleurs.CHAMPS_SANS_PREUVE)


def lancer(nom, fichier, modele, fiche_actuelle=None, outils=None, racine=RACINE):
    """Renvoie le rapport {"etat": "brouillon" | "abandon", "etape", "raisons", "fiche", …} et l'écrit dans etat/brouillons/."""
    o = {"api": _api, "lire": _lire, "photos": photos.candidates, "demander": None, **(outils or {})}
    k = {"racine": racine, **({"demander": o["demander"]} if o["demander"] else {})}
    rapport = {"espece": nom, "fichier": fichier, "etapes": {}}

    def fin(etat, etape, raisons):
        rapport.update({"etat": etat, "etape": etape, "raisons": raisons})
        igph.greffer("chaîne des fiches", f"{etat} : {nom}", {"etape": etape, "raisons": raisons[:5]}, racine=racine)
        dossier = Path(racine) / BROUILLONS
        dossier.mkdir(parents=True, exist_ok=True)
        (dossier / f"{validateur.slug(nom)}.json").write_text(json.dumps(rapport, indent=1, ensure_ascii=False) + "\n",
                                                               encoding="utf-8", newline="\n")
        return rapport

    if igph.stop_actif(racine):
        return fin("abandon", "départ", ["STOP actif"])
    igph.greffer("chaîne des fiches", f"départ : {nom}", {"fichier": fichier}, racine=racine)
    try:
        # 1. ARGOS
        api = o["api"](nom)
        r = agents.chercher({"espece": nom, "fiche": fiche_actuelle or {}, "api": api}, **k)
        rapport["etapes"]["ARGOS"] = {"moteur": r["moteur"], "changements": r["sortie"]["changements"]}
        famille_argos = r["famille"]
        urls = list(dict.fromkeys([s["url"] for s in r["sortie"]["sources_candidates"]]
                                  + [s.get("lien") for s in ((fiche_actuelle or {}).get("sources") or {}).get("informations", [])
                                     if s.get("lien")] + adresses_directes(nom, fichier)))
        # 2. Sources : liste noire écartée, liste blanche classée par script, le reste par THÉMIS
        urls = [u for u in urls if not web.en_liste_noire(u)][:SOURCES_MAX * 2]
        inconnues = [{"id": f"s{i}", "url": u, "titre": "", "debut": ""} for i, u in enumerate(urls) if web.rang_source(u) is None]
        retenues = [u for u in urls if web.rang_source(u) in ("A", "B", "C")]
        if inconnues:
            ev = agents.evaluer(inconnues, famille_argos, **k)
            par_id = {s["id"]: s["url"] for s in inconnues}
            gardees = [par_id[e["id"]] for e in ev["sortie"]["evaluations"] if e["rang"] in ("A", "B")]
            retenues += gardees
            rapport["etapes"]["THÉMIS"] = {"moteur": ev["moteur"], "evaluations": ev["sortie"]["evaluations"]}
        # 3. Lecture des pages (script)
        pages, illisibles = [], []
        for i, u in enumerate(retenues[:SOURCES_MAX]):
            try:
                pages.append({"id": f"p{i + 1}", "url": u, "texte": o["lire"](u)[:TEXTE_PAGE_MAX]})
            except Exception as e:  # noqa: BLE001
                illisibles.append({"url": u, "erreur": str(e)[:120]})
        rapport["etapes"]["pages"] = {"lues": [p["url"] for p in pages], "illisibles": illisibles}
        if len(pages) < 3:
            return fin("abandon", "sources", [f"{len(pages)} page(s) lisible(s), il en faut 3"])
        # 4. ARIANE
        ex = agents.extraire(nom, champs_voulus(modele), pages, **k)
        rapport["etapes"]["ARIANE"] = {"moteur": ex["moteur"], "acceptes": len(ex["acceptes"]), "rejetes": ex["rejetes"]}
        if len(ex["acceptes"]) < FAITS_MIN:
            return fin("abandon", "faits", [f"{len(ex['acceptes'])} fait(s) prouvé(s), il en faut {FAITS_MIN}"])
        # 5. CADMOS
        red = agents.rediger(nom, ex["acceptes"], modele, **k)
        fiche = red["sortie"]["fiche"]
        # Champs de structure remplis par script (jamais devinés par l'IA) : règne, type, milieu du fichier ; famille et
        # genre selon GBIF.
        for c in ("regne", "type", "milieu"):
            if modele.get(c) and not fiche.get(c):
                fiche[c] = modele[c]
        g = ((api or {}).get("gbif") or {}).get("classification") or {}
        fiche.setdefault("nomScientifique", nom)
        if g.get("family") and not fiche.get("famille"):
            fiche["famille"] = g["family"]
        if not fiche.get("genre"):
            fiche["genre"] = g.get("genus") or nom.split()[0]
        rapport["fiche"] = fiche
        rapport["etapes"]["CADMOS"] = {"moteur": red["moteur"], "manques": red["sortie"].get("manques", [])}
        # 6. Contrôleurs (veto)
        ctl = controleurs.controler(fiche, fichier, ex["acceptes"], red["sortie"]["appuis"], red["famille"], **k)
        rapport["etapes"]["controleurs"] = {k2: ctl[k2] for k2 in ("raisons", "verdicts", "anomalies", "alertes", "orphelins")}
        if ctl["bloque"]:
            return fin("abandon", "controleurs", ctl["raisons"])
        # 7. HÉLIOS
        gardees, _ = o["photos"](nom)
        ph = photographe.choisir(nom, gardees, lecteur=o.get("lecteur_images") or photographe.telecharger, **k)
        rapport["photos"] = ph["photos"]
        rapport["etapes"]["HÉLIOS"] = {"moteur": ph["moteur"], "ecartees": len(ph["ecartees"])}
    except ErreurAgent as e:
        return fin("abandon", "agent", [str(e)])
    return fin("brouillon", "fin", [])


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    if len(argv) < 2:
        print(__doc__)
        return 2
    nom, fichier = argv[0], argv[1]
    if "--modele" in argv:
        modele = json.loads(Path(argv[argv.index("--modele") + 1]).read_text(encoding="utf-8"))
    else:
        premiere = next(f for f in sorted((RACINE / "data" / "especes" / fichier).glob("*.json")) if not f.name.startswith("_"))
        modele = json.loads(premiere.read_text(encoding="utf-8"))
    r = lancer(nom, fichier, modele)
    print(f"{r['etat']} ({r['etape']})" + "".join(f"\n- {x}" for x in r["raisons"]))
    return 0 if r["etat"] == "brouillon" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
