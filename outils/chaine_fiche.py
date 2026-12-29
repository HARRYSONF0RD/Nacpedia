"""La chaîne complète d'une fiche (étapes 5 à 7 réunies), sans aucune publication.

  API (script) → ARGOS → sources : pré-notation par script, THÉMIS pour les inconnues → lecture des pages (script)
  → ARIANE (extraits vérifiés) → CADMOS → ALÉTHEIA + LYNCÉE + ASCLÉPIOS → HÉLIOS → Validateur strict

Le résultat est un BROUILLON : etat/brouillons/<nom-scientifique>.json (fiche + rapport de chaque étape), jamais
data/especes/. La mise en ligne passe plus tard par le conseil (vote, rodage) puis par le Publieur, seul à publier.
Le même moteur d'IA n'est jamais imposé d'une étape à l'autre ; le contrôle croisé (3.8) est appliqué partout.
Chaque étape est notée par le Greffier. STOP actif = rien ne démarre.

  python outils/chaine_fiche.py "Nom scientifique" <fichier> [--modele <chemin d'une fiche existante>]
"""
import hashlib
import json
import re
from datetime import date
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "outils"))
import agents  # noqa: E402
import apis  # noqa: E402
import briques  # noqa: E402
import controleurs  # noqa: E402
import igph  # noqa: E402
import journal_refus  # noqa: E402
import liste_ue  # noqa: E402
import photographe  # noqa: E402
import photos  # noqa: E402
import validateur  # noqa: E402
import web  # noqa: E402
from agent import ErreurAgent  # noqa: E402

BROUILLONS = "etat/brouillons"
ATTENTES_MAX = 3        # reports d'une même fiche (quota, photos) avant abandon : elle ne bloque pas la file
ATTENTE_JOURS_MAX = 14  # au-delà, une fiche en attente de photos est refaite depuis le début
COUPURES_MAX = 4        # nuits de suite où une fiche coupée par le budget mais qui avance n'est pas comptée comme reportée
ESSAIS_MAX = 3          # essais d'une même espèce après un refus : le 2e garde les faits et les champs confirmés, le 3e relit tout
REECRITURES_LIBRES = 3  # champs non vitaux réécrits au plus par fiche (les vitaux le sont toujours)
FAITS_MIN = 6           # moins de faits prouvés = pas de rédaction
SOURCES_MAX = 10
TEXTE_PAGE_MAX = 24000  # (6000 jusqu'au 2026-12-13 : coupait les sections d'entretien) caractères par page envoyés à ARIANE (Gemini Flash Lite : 250 000 jetons/min ; un moteur trop
                        # petit pour la requête, comme Groq à 8 000 jetons/min, est sauté par l'Aiguilleur)
ARRETE_2018 = {"nom": "Légifrance — arrêté du 8 octobre 2018 (détention d'animaux d'espèces non domestiques)",
               "lien": "https://www.legifrance.gouv.fr/loda/id/JORFTEXT000037491137"}
REGLEMENT_338 = {"nom": "EUR-Lex — règlement (CE) n° 338/97 (commerce des espèces de faune et de flore sauvages)",
                 "lien": "https://eur-lex.europa.eu/legal-content/FR/TXT/?uri=CELEX:31997R0338"}

# Seuil minimal de publication (fondateur, 2026-12-14 ; liste de champs vitaux : avis de Gemini du 2026-12-13, notes/prochaines-etapes.md).
# Contrôle PAR SCRIPT, sans IA, après les réparations : une fiche dont un champ vital manque (absent, vide ou « Non précisé »)
# ou dont la part de « Non précisé » dépasse SEUIL_NON_PRECISE est abandonnée (pas de fiche coquille vide), avec la liste des manques.
# Chemins pointés (comme les preuves). Identité commune à tous les groupes ; l'alimentation s'y ajoute sauf pour les plantes.
VITAUX_COMMUNS = ["nomScientifique", "famille"]
VITAUX = {
    # eau douce : température, pH, dureté (gh), volume, taille adulte, comportement social (+ légalité)
    "poisson": ["legalite", "parametresEau.temperature", "parametresEau.pH", "parametresEau.gh",
                "parametresEau.volumeMinimum", "caracteristiques.tailleAdulte", "comportement.sociabilite"],
    # plantes (extension : non listé par Gemini) : conditions de culture et taille
    "plantes": ["legalite", "parametresEau.temperature", "parametresEau.pH", "parametresEau.lumiere",
                "caracteristiques.tailleAdulte"],
    # reptiles : gradient thermique (point chaud et froid), hygrométrie, UVB, terrarium
    "terrarium": ["legalite", "parametresTerrarium.temperatureJourChaud", "parametresTerrarium.temperatureJourFroid",
                  "parametresTerrarium.hygrometrie", "parametresTerrarium.uvb", "parametresTerrarium.dimensionsTerrariumMin",
                  "comportement.sociabilite"],
    # amphibiens et invertébrés (extension) : une seule température (pas de point chaud/froid), hygrométrie, bac ; sans UVB
    "amphibiens": ["legalite", "parametresTerrarium.temperature", "parametresTerrarium.hygrometrie", "parametresTerrarium.dimensionsTerrariumMin", "comportement.sociabilite"],
    "invertebres": ["legalite", "parametresTerrarium.temperature", "parametresTerrarium.hygrometrie", "parametresTerrarium.dimensionsTerrariumMin", "comportement.sociabilite"],
    # rongeurs : vie sociale, habitat minimal, litière sûre (l'alimentation et ses aliments toxiques sont dans « alimentation »)
    "mammiferes": ["comportement.sociabilite", "parametresHabitat.logement", "parametresHabitat.substrat"],
    # oiseaux : vie sociale, cage ou volière (alimentation et toxiques : « alimentation ») + légalité
    "oiseaux": ["legalite", "comportement.sociabilite", "parametresHabitat.logement"],
}
SEUIL_NON_PRECISE = 0.40  # part maximale de champs texte « Non précisé » dans la fiche (au-delà : abandon)
_HORS_SEUIL = {"nom", "nomScientifique", "famille", "genre", "milieu", "climat", "regne", "type", "acces", "image", "niveauDifficulte",
               "accroche", "filtres", "sources", "photosSecondaires", "preuves", "legalite", "redigePar"}


def _vide(v):
    return v is None or (isinstance(v, str) and (not v.strip() or v.strip().startswith(controleurs.NON_PRECISE.rstrip(".")))) \
        or (isinstance(v, (list, dict)) and not v)


def _feuilles(v):
    if isinstance(v, dict):
        for x in v.values():
            yield from _feuilles(x)
    elif isinstance(v, list):
        for x in v:
            yield from _feuilles(x)
    else:
        yield v


def vitaux(fichier):
    """Champs vitaux du groupe (chemins pointés), identité commune et alimentation comprises."""
    return VITAUX_COMMUNS + VITAUX.get(fichier, []) + ([] if fichier == "plantes" else ["alimentation"])


def verifier_seuil(fiche, fichier):
    """Renvoie la liste des raisons d'abandon (vide = seuil atteint) : champs vitaux du groupe manquants, puis part de « Non précisé »."""
    raisons = []
    manquants = [c for c in vitaux(fichier) if _vide(validateur._valeur(fiche, c))]
    if manquants:
        raisons.append("seuil minimal de publication : champ(s) vital(aux) manquant(s) ou « Non précisé » : " + ", ".join(manquants))
    textes = [x for k, v in fiche.items() if k not in _HORS_SEUIL for x in _feuilles(v)]
    textes = [x for x in textes if isinstance(x, str)]
    if textes:
        part = sum(1 for x in textes if _vide(x)) / len(textes)
        if part > SEUIL_NON_PRECISE:
            raisons.append(f"seuil minimal de publication : {part:.0%} de champs « Non précisé » (maximum {SEUIL_NON_PRECISE:.0%})")
    return raisons


def legalite_par_script(nom, fichier, speciesplus=None):
    """Bloc `legalite` rempli sans IA : CITES et annexes UE lues sur Species+, statut France déduit seulement dans le cas
    simple (poisson ou plante, ni CITES ni annexe UE). Sinon statut None : la fiche est refusée et un humain tranche.
    Renvoie (legalite, sources) ; sources = [{"nomSite", "lien", "rang"}]."""
    try:
        sp = (speciesplus or apis.speciesplus)(nom)
    except apis.Introuvable:
        # Species+ recense tous les taxons inscrits à la CITES et aux annexes du règlement 338/97 : une espèce qu'il ne
        # connaît pas n'y est pas inscrite (2026-12-13, cas d'Hemigrammus bleheri). Source = la recherche Species+.
        from urllib.parse import quote
        lien = f"https://speciesplus.net/species#/taxon_concepts?taxonomy=cites_eu&taxon_concept_query={quote(nom)}"
        sp = {"annexe_cites": "Non listée", "annexe_ue": "—",
              "source": {"nom": "Species+ (PNUE-WCMC et CITES) : espèce absente, donc non inscrite", "lien": lien}}
    annexe = str(sp.get("annexe_cites") or "Non listée").split("/")[0].strip()
    annexe = annexe if annexe in ("I", "II", "III") else ("Non listée" if annexe.lower().startswith("non") or not annexe else None)
    ue = str(sp.get("annexe_ue") or "—").split(",")[0].strip()
    ue = ue if ue in ("A", "B", "C", "D") else "—"
    # Liste de l'Union des espèces exotiques envahissantes (2026-12-28) : contrôlée par script sur le texte officiel.
    eee = liste_ue.verifier(nom)
    le = "/".join(reversed(eee["date"].split("-")))
    simple = annexe == "Non listée" and ue == "—" and fichier in ("poisson", "plantes") and eee["etat"] == "absente"
    leg = {
        "restrictions": [] if eee["etat"] == "absente" else [{
            "pays": "Union européenne (27 États membres)",
            "interdit": ["détention", "élevage", "transport", "vente et échange", "relâcher dans la nature"],
            "precision": f"Espèce exotique envahissante préoccupante pour l'Union ({eee['entree']})"
                         + (f", interdiction applicable le {eee['applicable_le']}." if eee.get("applicable_le") else "."),
            "source": eee["texte"]}],
        "france": {"statut": "Libre" if simple else None, "source": ARRETE_2018},
        "cites": {"annexe": annexe, "annexeUE": ue, "source": sp["source"]},
        "ailleurs": (f"Légale à notre connaissance dans l'Union européenne : espèce absente de la liste des espèces exotiques "
                     f"envahissantes interdites (règlement (UE) n° 1143/2014, texte au {le}), non inscrite à la CITES ni aux "
                     "annexes du règlement (CE) 338/97."
                     if simple else "À vérifier : espèce inscrite à la CITES, aux annexes UE ou sur la liste des espèces exotiques envahissantes."),
        "capture": "Préférer des animaux ou plantes issus d'élevage ou de culture ; ne pas prélever dans la nature.",
        "avertissement": (f"Vérifié automatiquement : liste européenne des espèces exotiques envahissantes (texte au {le}), "
                          "CITES et annexes du règlement (CE) 338/97 (Species+), arrêté français du 8 octobre 2018. Les "
                          "interdictions propres à un autre pays, à une région ou à une commune ne sont pas recensées ici : "
                          "se renseigner auprès des autorités avant d'acheter ou de transporter."),
    }
    sources = [{"nomSite": "speciesplus.net", "lien": sp["source"]["lien"], "rang": "A"},
               {"nomSite": "legifrance.gouv.fr", "lien": ARRETE_2018["lien"], "rang": "A"},
               {"nomSite": "eur-lex.europa.eu", "lien": REGLEMENT_338["lien"], "rang": "A"},
               {"nomSite": "eur-lex.europa.eu", "lien": eee["texte"]["lien"], "rang": "A"}]
    return leg, sources


def _api(nom):
    donnees = {}
    for cle in ("gbif", "inaturalist", "wikidata", "uicn", "aquaristatlas"):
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
          "https://de.wikipedia.org/wiki/{Genre_espece}",
          "https://animaldiversity.org/accounts/{Genre_espece}/"],
    "poisson": ["https://www.fishbase.se/summary/{Genre-espece}.html", "https://www.seriouslyfish.com/species/{genre-espece}/",
                "https://www.fishipedia.fr/fr/poissons/{genre-espece}"],
    "terrarium": ["https://reptile-database.reptarium.cz/species?genus={Genre}&species={espece}", "https://reptifiles.com/{genre-espece}-care/",
                  "https://plants.ces.ncsu.edu/plants/{genre-espece}/", "https://carnivorousplants.org/grow/guides/{Genre}"],
    "amphibiens": ["https://amphibiaweb.org/cgi/amphib_query?where-genus={Genre}&where-species={espece}",
                   "https://www.caudata.org/cc/species/{Genre}/{G}_{espece}.shtml"],
    "plantes": ["https://powo.science.kew.org/results?q={Genre}%20{espece}",
                "https://plant-directory.ifas.ufl.edu/plant-directory/{genre-espece}"],
}


def adresses_directes(nom, fichier):
    mots = (nom or "").split()
    if len(mots) < 2:
        return []
    g, e = mots[0].capitalize(), mots[1].lower()
    valeurs = {"{Genre_espece}": f"{g}_{e}", "{Genre-espece}": f"{g}-{e}", "{genre-espece}": f"{g.lower()}-{e}",
               "{Genre}": g, "{espece}": e, "{G}": g[0]}
    sortie = []
    for modele in ADRESSES.get(fichier, []) + ADRESSES["*"]:
        for cle, v in valeurs.items():
            modele = modele.replace(cle, v)
        sortie.append(modele)
    return sortie


def _lire(url):
    p = web.lire_page(url)
    return p["texte"]


def affaiblir(fiche, fichier, appuis, racine=RACINE, doutes=None):
    """Décision du fondateur du 2026-12-13 : un champ d'entretien sans appui suffisant (pondéré par le rang : 1 A, 2 B ou
    3 C, web.appui) (ou pas de source de rang A quand elle est exigée) n'est pas publié tel quel : sa valeur est remplacée par
    « Non précisé par les sources consultées. », sa preuve retirée, et le manque est noté dans etat/infos-manquantes.json.
    Ce registre est transmis au conseil des idées : les IA devront trouver de nouveaux sites sérieux pour compléter.
    Seuls les sous-champs des sections et les textes d'entretien sont concernés ; accroche, filtres, difficulté et
    légalité restent soumis aux règles normales. Renvoie (appuis gardés, manques).
    doutes (liste) : si elle est donnée, les champs JUSTE sous le seuil (web.doute) y sont ajoutés et laissés en place
    pour le vote du Sénat (voter_doutes) au lieu d'être retirés."""
    sch = validateur.SCH["fichiers"].get(fichier) or {}
    remplacables = {f"{s}.{x}" for s, sous in (sch.get("sections") or {}).items() for x in sous} | set(sch.get("textes") or [])
    prefixes_a = validateur.SCH["sujetsRangA"]["prefixes"]
    par_id = {}
    for s in (fiche.get("sources") or {}).get("informations") or []:
        rang = web.rang_source(s.get("lien") or "")
        if rang in ("A", "B", "C"):
            par_id[s.get("id")] = (rang, web.organisme(s.get("lien") or ""))
    preuves = fiche.get("preuves") or {}
    manques = []
    for chemin in list(preuves):
        # Nom commun et difficulté : jamais remplacés par « Non précisé » ; juste sous le seuil, ils vont au Sénat
        # (fondateur, 2026-12-14, après l'essai n°15 : nom appuyé par une seule source B, refusé sans vote).
        if chemin not in remplacables and chemin not in SENAT_SANS_RETRAIT:
            continue
        connus = [par_id[i] for i in preuves[chemin] if i in par_id]
        ok, total, meilleur = web.appui(connus)
        if chemin in SENAT_SANS_RETRAIT:
            if not ok and doutes is not None and web.doute(total):
                doutes.append({"champ": chemin, "organismes": sorted(meilleur), "appui": web.decrire_appui(meilleur)})
            continue
        orgs = sorted(meilleur)
        manque_a = any(chemin == p or chemin.startswith(p + ".") for p in prefixes_a) and not any(r == "A" for r, _ in connus)
        if ok and not manque_a:
            continue
        # Juste sous le seuil (une B, deux C, une B et une C) : le Sénat tranchera (fondateur, 2026-12-14) ; le champ
        # reste en place en attendant. Jamais pour un champ qui exige le rang A (santé, alimentation, réglementation), sauf
        # le Sénat RENFORCÉ pour santé et alimentation déjà bien appuyées (5 votes sur 5, fondateur, 2026-12-14).
        if doutes is not None and ok and manque_a and chemin.split(".")[0] in validateur.SCH["sujetsRangA"]["voteRenforce"]:
            doutes.append({"champ": chemin, "organismes": orgs, "appui": web.decrire_appui(meilleur) + ", sans rang A", "renforce": True})
            continue
        if doutes is not None and not manque_a and web.doute(total):
            doutes.append({"champ": chemin, "organismes": orgs, "appui": web.decrire_appui(meilleur)})
            continue
        section, _, sous = chemin.partition(".")
        if sous:
            fiche.setdefault(section, {})[sous] = controleurs.NON_PRECISE
        else:
            fiche[section] = controleurs.NON_PRECISE
        del preuves[chemin]
        manques.append({"champ": chemin, "organismes": orgs,
                        "motif": "pas de source de rang A" if ok else f"appui insuffisant : {web.decrire_appui(meilleur)} (il faut 1 A, 2 B ou 3 C)"})
    noter_manques(fiche, fichier, manques, racine)
    retires = {m["champ"] for m in manques}
    return [a for a in appuis if a["champ"] not in retires], manques


# Champs hors sections et textes que le Sénat peut juger quand leur appui est juste sous le seuil (sans jamais les
# remplacer par « Non précisé » : nom non fiable → nom scientifique ; difficulté non fiable → refus du Validateur).
SENAT_SANS_RETRAIT = ("nom", "niveauDifficulte")


def _retirer(fiche, chemin):
    if chemin == "nom":  # nom commun jugé non fiable : le nom scientifique, prouvé par GBIF (rang A)
        fiche["nom"] = fiche.get("nomScientifique")
        preuves = fiche.setdefault("preuves", {})
        if preuves.get("nomScientifique"):
            preuves["nom"] = list(preuves["nomScientifique"])
        else:
            preuves.pop("nom", None)
        return
    if chemin == "niveauDifficulte":  # rien à mettre à la place : la preuve tombe, le Validateur refusera la fiche
        (fiche.get("preuves") or {}).pop(chemin, None)
        return
    section, _, sous = chemin.partition(".")
    if sous:
        fiche.setdefault(section, {})[sous] = controleurs.NON_PRECISE
    else:
        fiche[section] = controleurs.NON_PRECISE
    (fiche.get("preuves") or {}).pop(chemin, None)


def voter_doutes(fiche, fichier, appuis, faits, pages, doutes, famille_redacteur=None, racine=RACINE, detail=None, **k):
    """Champs juste sous le seuil (affaiblir) : votés ensemble par le Sénat (fondateur, 2026-12-14).
    oui = gardé, vote écrit sur ses sources ; non = « Non précisé », noté pour le conseil des idées ;
    attente = renvoyé pour que la chaîne mette la fiche en attente. Renvoie (résultats {champ: issue}, en attente)."""
    import senat
    par_id = {f["id"]: f for f in faits}
    items = [{"champ": d["champ"], "valeur": validateur._valeur(fiche, d["champ"]),
              "faits": [par_id[i] for a in appuis if a["champ"] == d["champ"] for i in a["faits"] if i in par_id],
              **({"renforce": True} if d.get("renforce") else {})}
             for d in doutes]
    res = senat.voter_lot(items, pages, famille_redacteur, racine=racine, **k)
    issues, attente, manques = {}, [], []
    for d in doutes:
        c, r = d["champ"], res.get(d["champ"]) or {"issue": "attente", "raison": "pas de résultat"}
        issues[c] = r["issue"]
        if detail is not None:  # 2026-12-14 (essai n°14) : qui a voté quoi, et pourquoi un vote n'a pas compté
            detail[c] = {"issue": r["issue"], "raison": r.get("raison"),
                         "votes": [{k2: (str(v.get(k2))[:160] if k2 == "citation" else v.get(k2))
                                    for k2 in ("senateur", "famille", "vote", "valide", "motif", "citation") if v.get(k2) is not None}
                                   for v in r.get("votes") or []]}
        if r["issue"] == "oui":
            senat.marquer_sources(fiche, c, (fiche.get("preuves") or {}).get(c) or [], r)
        elif r["issue"] == "non":
            _retirer(fiche, c)
            appuis[:] = [a for a in appuis if a["champ"] != c]
            manques.append({"champ": c, "organismes": d["organismes"],
                            "motif": f"appui juste sous le seuil ({d['appui']}) et jugé non fiable par le Sénat ({r['raison']})"})
        else:
            attente.append(f"{c} : {r['raison']}")
    noter_manques(fiche, fichier, manques, racine)
    igph.greffer("Sénat", f"champs en doute : {len(doutes)}", {"issues": issues}, racine=racine)
    return issues, attente


def decider_accroche(fiche, fichier, appuis, faits, pages, famille_redacteur=None, racine=RACINE, **k):
    """Accroche vérifiée avant les contrôleurs (2026-12-14, Badis badis : 3 faits d'un seul site de rang B).
    Appui suffisant (1 A, 2 B ou 3 C) : gardée. Aucune source connue derrière : accroche de secours (champs vérifiés).
    Sinon, le DOUTE est tranché par le Sénat (outils/senat.py, décision du fondateur) : il lit la page et juge si le
    site est assez fiable sur ce point malgré son rang. oui = gardée (vote écrit sur la source) ; non = accroche de
    secours ; pas de quorum ou de quota = « attente » (la fiche est reprise à une séance suivante).
    Renvoie {"decision": "gardee" | "secours" | "senat-oui" | "senat-non" | "attente", …}."""
    preuves = fiche.get("preuves") or {}
    ids = preuves.get("accroche")
    if not ids:
        return {"decision": "gardee", "detail": "pas de preuve citée"}
    par_id = {}
    for s in (fiche.get("sources") or {}).get("informations") or []:
        rang = web.rang_source(s.get("lien") or "")
        if rang in ("A", "B", "C"):
            par_id[s.get("id")] = (rang, web.organisme(s.get("lien") or ""))
    connus = [par_id[i] for i in ids if i in par_id]
    ok, total, meilleur = web.appui(connus)
    if ok:
        return {"decision": "gardee"}

    def secours(motif):
        """ÉCHO réécrit l'accroche avec les seuls champs vérifiés de la fiche ; ÉCHO indisponible = attente."""
        e = ecrire_accroche(fiche, faits, appuis, modes=("fiche",), racine=racine, **k)
        if not e["mode"]:
            return None
        noter_manques(fiche, fichier, [{"champ": "accroche", "organismes": sorted(meilleur), "motif": motif}], racine)
        return motif + " : réécrite par ÉCHO avec les champs vérifiés"

    if not web.doute(total):  # sous 1/2 (une seule C, aucune source) : pas de vote (fondateur, 2026-12-14)
        d = secours(f"appui trop faible pour un vote ({web.decrire_appui(meilleur)})")
        return {"decision": "secours", "detail": d} if d else {"decision": "attente", "raison": "ÉCHO indisponible"}
    ids_faits = next((a["faits"] for a in appuis if a["champ"] == "accroche"), [])
    cites = [f for f in faits if f.get("id") in ids_faits]
    import senat
    r = senat.voter("accroche", fiche.get("accroche"), cites, pages, famille_redacteur, racine=racine, **k)
    igph.greffer("Sénat", f"accroche : {r['issue']}", {"raison": r["raison"], "appui": web.decrire_appui(meilleur)}, racine=racine)
    if r["issue"] == "oui":
        senat.marquer_sources(fiche, "accroche", ids, r)
        return {"decision": "senat-oui", "senat": r}
    if r["issue"] == "non":
        d = secours(f"appui insuffisant ({web.decrire_appui(meilleur)}) et jugé non fiable par le Sénat ({r['raison']})")
        return ({"decision": "senat-non", "senat": r, "detail": d} if d
                else {"decision": "attente", "senat": r, "raison": "Sénat : non ; ÉCHO indisponible pour réécrire"})
    return {"decision": "attente", "senat": r, "raison": f"Sénat : {r['raison']}"}


ANECDOTES_MAX = 6
_HORS_ACCROCHE = ("accroche", "filtres", "legalite", "nomScientifique", "nom")


def elements_fiche(fiche, appuis):
    """Champs de la fiche qui ont passé les contrôles par script (appuyés après affaiblir), pour ÉCHO quand il n'y a
    pas d'anecdote : (éléments numérotés C1, C2…, {id: faits qui les prouvent})."""
    els, vers = [], {}
    if fiche.get("famille"):  # famille : GBIF, posée par script
        els.append({"id": "C1", "champ": "famille", "valeur": f"famille des {fiche['famille']}"})
        vers["C1"] = []
    for a in appuis:
        if a["champ"].split(".")[0] in _HORS_ACCROCHE:
            continue
        v = validateur._valeur(fiche, a["champ"])
        if not isinstance(v, str) or not v.strip() or v == controleurs.NON_PRECISE:
            continue
        i = f"C{len(els) + 1}"
        els.append({"id": i, "champ": a["champ"], "valeur": v[:300]})
        vers[i] = list(a["faits"])
    return els, vers


def ecrire_accroche(fiche, faits, appuis, modes=("anecdotes", "fiche"), racine=RACINE, **k):
    """ÉCHO écrit l'accroche (fondateur, 2026-12-14) : avec les anecdotes d'ARIANE, sinon avec les champs vérifiés de
    la fiche. Script : éléments cités existants, chaque nombre présent dans un élément cité. L'accroche remplace celle
    de CADMOS (appuis et preuves recalculés). Renvoie {"mode": "anecdotes" | "fiche" | None, "faits", "raison"} ;
    None = ÉCHO indisponible ou refusé partout : la chaîne met la fiche en attente (jamais de gabarit)."""
    raisons = []
    for mode in modes:
        if mode == "anecdotes":
            anec = [f for f in faits if f.get("champ") == "anecdote"][:ANECDOTES_MAX]
            elements = [{"id": f["id"], "valeur": f.get("valeur"), "extrait": f.get("extrait")} for f in anec]
            vers = {f["id"]: [f["id"]] for f in anec}
        else:
            elements, vers = elements_fiche(fiche, appuis)
        if not elements:
            raisons.append(f"{mode} : aucun élément")
            continue
        try:
            r = agents.PLUME.lancer({"espece": fiche.get("nomScientifique"), "nom": fiche.get("nom"),
                                     "elements": elements}, racine=racine, **k)
        except ErreurAgent as e:
            return {"mode": None, "raison": f"ÉCHO indisponible : {str(e)[:200]}"}
        texte, cites = r["sortie"]["accroche"].strip(), [i for i in r["sortie"]["faits"] if i in vers]
        source = " ".join(f"{e.get('valeur')} {e.get('extrait') or ''}" for e in elements if e["id"] in cites)
        if not cites or not agents.nombres_presents(texte, source):
            raisons.append(f"{mode} : refusée par script (élément cité absent ou nombre sans élément)")
            continue
        fiche["accroche"] = texte
        ids_faits = sorted({x for i in cites for x in vers[i]})
        appuis[:] = [a for a in appuis if a["champ"] != "accroche"] + ([{"champ": "accroche", "faits": ids_faits}] if ids_faits else [])
        fiche.setdefault("preuves", {}).pop("accroche", None)
        if ids_faits:
            reconstruire_preuves(fiche, [{"champ": "accroche", "faits": ids_faits}], faits)
        return {"mode": mode, "faits": ids_faits, "moteur": r["moteur"]}
    return {"mode": None, "raison": "; ".join(raisons) or "aucun mode"}


def noter_manques(fiche, fichier, manques, racine=RACINE):
    """Registre etat/infos-manquantes.json, transmis au conseil des idées (PHÉMÉ) : trouver de nouvelles sources
    sérieuses pour compléter la fiche. Les manques d'une même espèce se cumulent (affaiblir puis réparer)."""
    if not manques:
        return
    chemin_reg = Path(racine) / "etat" / "infos-manquantes.json"
    try:
        reg = json.loads(chemin_reg.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        reg = {"_lisez_moi": "Informations non publiées faute de sources suffisantes ou démenties par les contrôleurs "
                             "(décisions du fondateur du 2026-12-13). Transmis au conseil des idées : trouver de nouveaux "
                             "sites sérieux pour compléter ces fiches.", "fiches": {}}
    nom = fiche.get("nomScientifique") or "?"
    ancien = reg["fiches"].get(nom) or {}
    garde = [m for m in ancien.get("manques", []) if ancien.get("date") == date.today().isoformat()
             and m["champ"] not in {x["champ"] for x in manques}]
    reg["fiches"][nom] = {"fichier": fichier, "date": date.today().isoformat(), "manques": garde + manques}
    chemin_reg.parent.mkdir(parents=True, exist_ok=True)
    chemin_reg.write_text(json.dumps(reg, ensure_ascii=False, indent=1), encoding="utf-8")


# Faits FishBase lus par script (sans IA, 2026-12-13) : la page « summary » de FishBase (rang A) donne des valeurs
# structurées (pH, dureté, température, taille maximale, répartition d'origine). Chaque fait garde son extrait mot pour
# mot, comme ceux d'ARIANE ; CADMOS les reçoit avec les autres et les contrôleurs les vérifient de la même façon.
_FB = [
    ("parametresEau", re.compile(r"pH range:\s*(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)"), lambda m: f"dans la nature (relevé FishBase) : pH {m[1]} - {m[2]}"),
    ("parametresEau", re.compile(r"dH range:\s*(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)"), lambda m: f"dans la nature (relevé FishBase) : dureté (dH) {m[1]} - {m[2]}"),
    ("parametresEau", re.compile(r"(\d+(?:\.\d+)?)\s*[^\d\s;]{0,2}C\s*-\s*(\d+(?:\.\d+)?)\s*[^\d\s;]{0,2}C"),
     lambda m: f"dans la nature (relevé FishBase) : température {m[1]} - {m[2]} °C"),
    ("caracteristiques", re.compile(r"Max length\s*:\s*(\d+(?:\.\d+)?)\s*cm\s*(SL|TL)?"),
     lambda m: f"taille maximale {m[1]} cm" + (" (longueur standard, sans la queue)" if m[2] == "SL" else
                                                " (longueur totale)" if m[2] == "TL" else "")),
    ("alimentation", re.compile(r"((?:Adults\s+)?[Ff]eeds? on [^.\n(]{3,200})"), lambda m: f"régime alimentaire : {m[1].strip()}"),
    ("origine", re.compile(r"(?:Tropical|Subtropical|Temperate)[^\n]*\n\s*((?:Asia|Africa|South America|North America|"
                           r"Central America|Europe|Oceania|Eurasia)[^\n]{3,300}?)\s*(?:\n|$)"),
     lambda m: f"répartition d'origine : {m[1].strip()}"),
]


def faits_fishbase(pages):
    """Faits FB1, FB2… tirés par script des pages FishBase lues (rang A)."""
    faits = []
    for p in pages:
        if "fishbase." not in (p.get("url") or ""):
            continue
        for champ, motif, valeur in _FB:
            m = motif.search(p["texte"])
            if m:
                extrait = (m[1] if champ in ("origine", "alimentation") else m[0]).strip()  # la répartition seule, sans la ligne du climat
                faits.append({"id": f"FB{len(faits) + 1}", "champ": champ, "valeur": valeur(m), "extrait": extrait,
                              "url": p["url"], "rang": web.rang_source(p["url"]) or "A", "par_script": True})
    return faits


niveau_depuis_mot = controleurs.niveau_depuis_mot


# Faits FishiPedia lus par script (2026-12-13) : son bloc structuré donne la difficulté d'élevage et le volume minimum.
# « Difficulté de maintenance » de FishiPedia concerne la reproduction : jamais utilisée pour la difficulté.
_FP = [
    ("niveauDifficulte", re.compile(r"Difficult[ée] d['’][ée]levage\s*[-:|]?\s*(tr[eè]s difficile|[a-zéèê]+)", re.I),
     lambda m: f"difficulté d'élevage : {m[1]} (vocabulaire du site : {niveau_depuis_mot(m[1])})"),
    ("parametresEau", re.compile(r"aquarium de (\d+) litres minimum"), lambda m: f"volume minimum : {m[1]} litres"),
]


def faits_fishipedia(pages):
    """Faits FP1, FP2… tirés par script des pages FishiPedia lues."""
    faits = []
    for p in pages:
        if "fishipedia." not in (p.get("url") or ""):
            continue
        for champ, motif, valeur in _FP:
            m = motif.search(p["texte"])
            if m and (champ != "niveauDifficulte" or niveau_depuis_mot(m[1])):
                faits.append({"id": f"FP{len(faits) + 1}", "champ": champ, "valeur": valeur(m), "extrait": m[0].strip(),
                              "url": p["url"], "rang": web.rang_source(p["url"]) or "B", "par_script": True})
    return faits


def faits_atlas(api):
    """Faits AA1, AA2… de l'API d'Aquarist Atlas (2026-12-13), seulement si le site est admis par vote (liste blanche).
    Seules ses données propres sont prises (dimorphisme, reproduction, alimentation) : sa taille et ses paramètres d'eau
    sont recopiés de FishBase et compteraient deux fois la même source."""
    d = (api or {}).get("aquaristatlas") or {}
    url, f = d.get("url") or "", d.get("facts") or {}
    rang = web.rang_source(url) if url else None
    if rang not in ("A", "B", "C"):
        return []
    sortie = []
    def ajouter(champ, valeur, extrait):
        if isinstance(extrait, str) and len(extrait.strip()) >= 5:
            sortie.append({"id": f"AA{len(sortie) + 1}", "champ": champ, "valeur": valeur, "extrait": extrait.strip(),
                           "url": url, "rang": rang, "par_script": True})
    dim = f.get("dimorphism") or {}
    if dim.get("present") and dim.get("note"):
        ajouter("caracteristiques", f"dimorphisme sexuel : {dim['note']}", dim["note"])
    rep_ = f.get("breeding") or {}
    for cle in ("mode", "parentalCare"):
        if rep_.get(cle):
            ajouter("reproduction", f"reproduction : {rep_[cle]}", rep_[cle])
    if f.get("diet"):
        ajouter("alimentation", f"régime alimentaire : {f['diet']}", f["diet"])
    return sortie


# Champ exact que prouve chaque fait lu par script (2026-12-13) : CADMOS oubliait de citer FishBase (rang A) pour
# l'alimentation ou l'origine, qui étaient alors retirées faute de rang A.
def cible_fait(f):
    if f.get("cible"):  # fait lu par une recette (outils/briques.py)
        return f["cible"]
    v = (f.get("valeur") or "").lower()
    if f["champ"] == "parametresEau":
        return ("parametresEau.pH" if " ph " in f" {v} " or "ph " in v else "parametresEau.gh" if "dureté" in v
                else "parametresEau.temperature" if "température" in v else "parametresEau.volumeMinimum" if "volume" in v else None)
    if f["champ"] == "caracteristiques":
        return "caracteristiques.tailleAdulte" if "taille" in v else "caracteristiques.dimorphismeSexuel" if "dimorphisme" in v else None
    if f["champ"] == "origine":
        return "origine.region"
    return f["champ"] if f["champ"] in ("alimentation", "reproduction", "niveauDifficulte") else None


def faits_recettes(pages, deja):
    """Faits des recettes, sauf ceux que les lectures par script plus anciennes donnent déjà pour la même page."""
    connus = {(f["url"], cible_fait(f)) for f in deja}
    return [f for f in briques.faits(pages) if (f["url"], f["cible"]) not in connus]


# Écriture par modèles (principe du fondateur, 2026-12-29 : « l'algorithme écrit, l'IA lit et vérifie »).
_NATURE = {"parametresEau.temperature": (re.compile(r"relevé FishBase\) : température ([\d.]+) - ([\d.]+) °C"), " °C"),
           "parametresEau.pH": (re.compile(r"relevé FishBase\) : pH ([\d.]+) - ([\d.]+)"), ""),
           "parametresEau.gh": (re.compile(r"relevé FishBase\) : dureté \(dH\) ([\d.]+) - ([\d.]+)"), " °dGH")}


def ecrire_par_script(fiche, appuis, faits):
    """Température, pH, dureté et taille écrits par modèle quand les bases donnent leurs chiffres : la valeur d'aquarium
    (recette) et le relevé naturel de FishBase (rang A), chacun nommé pour ce qu'il est. Deux intervalles qui ne se
    croisent pas se contredisent : rien n'est écrit, CADMOS et les contrôleurs décident. Renvoie les champs écrits."""
    notes = []

    def poser(champ, valeur, ids):
        _poser(fiche, champ, valeur)
        appuis[:] = [a for a in appuis if a["champ"] != champ] + [{"champ": champ, "faits": ids}]
        notes.append(f"{champ} : {valeur}")

    n = briques.ecrire_nombre
    plage = lambda a, b, u: (n(a) if a == b else f"{n(a)} - {n(b)}") + u
    for champ, (motif, unite) in _NATURE.items():
        nature = next(((f, motif.search(f["valeur"])) for f in faits if f["id"].startswith("FB") and motif.search(f["valeur"])), None)
        bac = next((f for f in faits if f.get("cible") == champ and "min" in f), None)
        if not nature:
            continue
        a, b = float(nature[1][1]), float(nature[1][2])
        if a > b:
            continue
        if bac and bac["min"] <= b and bac["max"] >= a:
            memes = (bac["min"], bac["max"]) == (a, b)
            poser(champ, plage(a, b, unite) if memes else f"{plage(bac['min'], bac['max'], unite)} (dans la nature : {plage(a, b, unite)})",
                  [bac["id"], nature[0]["id"]])
        elif not bac and _vide(validateur._valeur(fiche, champ)):
            poser(champ, f"Dans la nature : {plage(a, b, unite)}", [nature[0]["id"]])
    taille = next((f for f in faits if f["id"].startswith("FB") and "taille maximale" in f["valeur"]), None)
    if taille:
        poser("caracteristiques.tailleAdulte", "Jusqu'à " + re.sub(r"(\d)\.0\b", r"\1", taille["valeur"].replace("taille maximale ", "")).replace(".", ","),
              [taille["id"]])
    return notes


# Seulement l'alimentation (rang A exigé) et l'origine : un relevé « dans la nature » ajouté aux paramètres d'eau ferait
# démentir une valeur d'aquarium (le meilleur rang l'emporte).
COMPLETES_PAR_SCRIPT = ("alimentation", "origine.region")


def completer_appuis(appuis, faits):
    """Ajoute aux appuis de CADMOS les faits lus par script qui prouvent exactement ce champ (ou un sous-champ de la
    section citée). ALÉTHEIA vérifie ensuite que la valeur écrite correspond. Renvoie les ajouts."""
    notes = []
    for a in appuis:
        for f in faits:
            c = cible_fait(f) if f.get("par_script") else None
            if c not in COMPLETES_PAR_SCRIPT:
                continue
            if c and f["id"] not in a["faits"] and (c == a["champ"] or c.startswith(a["champ"] + ".")):
                a["faits"].append(f["id"])
                notes.append(f"{a['champ']} : {f['id']} ({web.hote_de(f['url'])})")
    return notes


def difficulte_par_script(fiche, appuis, faits):
    """CADMOS n'a pas écrit de difficulté valide : elle est reprise du fait lu par script (meilleur rang d'abord)."""
    if fiche.get("niveauDifficulte") in validateur.SCH["niveauDifficulte"]:
        return None
    ordre = {"A": 0, "B": 1, "C": 2}
    for f in sorted((f for f in faits if f["champ"] == "niveauDifficulte" and f.get("par_script")),
                    key=lambda f: ordre.get(f.get("rang"), 3)):
        niveau = niveau_depuis_mot(f["extrait"].split("levage")[-1])
        if niveau:
            fiche["niveauDifficulte"] = niveau
            appuis[:] = [a for a in appuis if a.get("champ") != "niveauDifficulte"] + [{"champ": "niveauDifficulte", "faits": [f["id"]]}]
            return f"niveauDifficulte : « {niveau} » d'après {f['id']} ({web.hote_de(f['url'])})"
    return None


def poser_preuve_nom(fiche, gb, nom):
    """Nom scientifique prouvé par GBIF (rang A) ; posé en dernier pour qu'aucune preuve de CADMOS ne l'écrase."""
    preuves = fiche.setdefault("preuves", {})
    preuves.pop("nomScientifique", None)
    if not (gb.get("cle_gbif") and gb.get("nom_valide") == nom):
        return False
    infos = fiche.setdefault("sources", {}).setdefault("informations", [])
    lien = f"https://api.gbif.org/v1/species/{gb['cle_gbif']}"
    sid = next((x["id"] for x in infos if x.get("lien") == lien), None)
    if not sid:
        sid = f"src-{len(infos) + 1}"
        infos.append({"id": sid, "nomSite": "api.gbif.org", "lien": lien, "rang": "A"})
    preuves["nomScientifique"] = [sid]
    return True


def accroche_par_script(fiche):
    """Accroche de secours, faite uniquement de champs déjà vérifiés (aucune affirmation nouvelle)."""
    def ok(v):
        return isinstance(v, str) and v.strip() and v != controleurs.NON_PRECISE
    nom = fiche.get("nom") if fiche.get("nom") == fiche.get("nomScientifique") else f"{fiche.get('nom')} ({fiche.get('nomScientifique')})"
    p = [f"{nom} appartient à la famille des {fiche.get('famille')}."
         if fiche.get("famille") else f"{fiche.get('nom')} a pour nom scientifique {fiche.get('nomScientifique')}."]
    region = ((fiche.get("origine") or {}).get("region")) if isinstance(fiche.get("origine"), dict) else None
    if ok(region):
        p.append(f"Origine naturelle : {region.strip().rstrip('.')}.")
    taille = (fiche.get("caracteristiques") or {}).get("tailleAdulte") if isinstance(fiche.get("caracteristiques"), dict) else None
    if ok(taille):
        p.append(f"Taille adulte : {taille.strip().rstrip('.')}.")
    if fiche.get("niveauDifficulte"):
        p.append(f"Niveau de maintenance : {fiche['niveauDifficulte']}.")
    return " ".join(p[:3])


# Traduction mot à mot des régimes FishBase (« Feeds on worms, crustaceans and insects »). Un mot absent de la table :
# le texte anglais est gardé entre guillemets, jamais deviné.
_REGIME = {"worms": "vers", "crustaceans": "crustacés", "insects": "insectes", "insect larvae": "larves d'insectes",
           "zooplankton": "zooplancton", "phytoplankton": "phytoplancton", "algae": "algues", "detritus": "détritus",
           "small fishes": "petits poissons", "fishes": "poissons", "fish": "poissons", "plants": "plantes",
           "plant matter": "végétaux", "small invertebrates": "petits invertébrés", "invertebrates": "invertébrés",
           "benthic invertebrates": "invertébrés du fond", "aquatic insects": "insectes aquatiques",
           "terrestrial insects": "insectes terrestres", "mollusks": "mollusques", "snails": "escargots", "and": "et"}


def alimentation_par_script(faits):
    """Fait de rang A sur le régime (FishBase) → (texte français, url), ou None."""
    f = next((f for f in faits if f.get("par_script") and f["champ"] == "alimentation" and f.get("rang") == "A"), None)
    if not f:
        return None
    m = re.search(r"[Ff]eeds? on (.+)", f["extrait"])
    if not m:
        return None
    morceaux = [x.strip() for x in re.split(r",\s*|\s+and\s+", m.group(1).strip().rstrip(".")) if x.strip()]
    fr = [_REGIME.get(x.lower()) for x in morceaux]
    if all(fr):
        texte = ", ".join(fr[:-1]) + (" et " if len(fr) > 1 else "") + fr[-1]
        return f"Dans la nature, se nourrit de {texte} (FishBase).", f["url"]
    return f"Dans la nature (FishBase) : « {f['extrait']} ».", f["url"]


def reparer(fiche, fichier, ctl, appuis, faits):
    """Réparer plutôt qu'abandonner (2026-12-13) : un champ démenti par ALÉTHEIA (et sa contre-expertise) n'est pas
    publié : il devient « Non précisé » (comme affaiblir), la taille reprend le relevé FishBase (rang A), l'accroche est
    refaite par script avec les seuls champs vérifiés. Rien de nouveau n'est affirmé : la fiche ne fait que perdre de
    l'information. De même pour une alerte prouvée de LYNCÉE ou d'ASCLÉPIOS sur un champ précis (2026-12-28). Une raison
    sans champ (Validateur, contrôleur indisponible) n'est pas réparable. Renvoie la liste des réparations, ou None si la fiche ne peut pas être réparée."""
    if not ctl.get("refus") or len(ctl["refus"]) != len(ctl["raisons"]):
        return None
    ctl = {**ctl, "refus": list(dict.fromkeys(ctl["refus"]))}  # un champ refusé deux fois (preuve + démenti) : une réparation
    sch = validateur.SCH["fichiers"].get(fichier) or {}
    sections = sch.get("sections") or {}
    textes = set(sch.get("textes") or [])
    preuves = fiche.setdefault("preuves", {})
    taille = next((f for f in faits if f.get("par_script") and f["champ"] == "caracteristiques" and "taille maximale" in f["valeur"]), None)
    notes, a_refaire = [], False
    for c in ctl["refus"]:
        if c.startswith("filtres:"):  # tag contesté par LYNCÉE (2026-12-14) : retiré ; le Validateur repasse ensuite
            tags = set(c.split(":", 1)[1].split("|"))
            fiche["filtres"] = [t for t in fiche.get("filtres") or [] if t not in tags]
            notes.append(f"filtres : {', '.join(sorted(tags))} contesté(s) par LYNCÉE → retiré(s)")
            continue
        section, _, sous = c.partition(".")
        if c == "accroche":
            a_refaire = True
            continue
        if c == "niveauDifficulte":  # rien à mettre à la place : la chaîne la fait réécrire dans le vocabulaire, ou abandonne
            preuves.pop(c, None)
            notes.append("niveauDifficulte : refusée → à réécrire")
            continue
        if c == "nom":
            # Nom commun mal appuyé (I03) ou démenti : remplacé par le nom scientifique, prouvé par GBIF (rang A) ;
            # l'accroche, qui peut citer le nom commun, est refaite (essai n°15).
            if not (fiche.get("preuves") or {}).get("nomScientifique"):
                return None
            fiche["nom"] = fiche["nomScientifique"]
            preuves["nom"] = list(preuves["nomScientifique"])
            a_refaire = True
            notes.append("nom : appui insuffisant → nom scientifique (prouvé par GBIF)")
            continue
        if section in sections and isinstance(fiche.get(section), dict):
            for s in ([sous] if sous else sections[section]):
                if s == "tailleAdulte" and taille:
                    fiche[section][s] = "Jusqu'à " + taille["valeur"].replace("taille maximale ", "")
                    preuves[f"{section}.tailleAdulte"] = ["__fb__", taille["url"]]
                else:
                    fiche[section][s] = controleurs.NON_PRECISE
                    preuves.pop(f"{section}.{s}", None)
            if not sous:
                preuves.pop(section, None)
        elif c == "alimentation" and alimentation_par_script(faits):
            fiche[c], url = alimentation_par_script(faits)
            preuves[c] = ["__fb__", url]
        elif c in textes:
            fiche[c] = controleurs.NON_PRECISE
            preuves.pop(c, None)
        else:
            return None
        notes.append(f"{c} : refusé → retiré (« Non précisé »)" + (" ; taille reprise de FishBase" if taille and section == "caracteristiques" else ""))
    # Preuve de la taille reprise de FishBase : source rang A ajoutée si besoin
    for k, v in list(preuves.items()):
        if isinstance(v, list) and v[:1] == ["__fb__"]:
            infos = fiche.setdefault("sources", {}).setdefault("informations", [])
            sid = next((x["id"] for x in infos if x.get("lien") == v[1]), None)
            if not sid:
                sid = f"src-{len(infos) + 1}"
                infos.append({"id": sid, "nomSite": web.hote_de(v[1]), "lien": v[1], "rang": web.rang_source(v[1]) or "A"})
            preuves[k] = [sid]
    if a_refaire:
        fiche["accroche"] = accroche_par_script(fiche)
        preuves.pop("accroche", None)  # faite des seuls champs vérifiés : pas de preuve propre
        notes.append("accroche refaite par script avec les champs vérifiés")
    return notes


FAITS_REECRITURE_MAX = 15


def _poser(fiche, chemin, valeur):
    section, _, sous = chemin.partition(".")
    if sous:
        fiche.setdefault(section, {})[sous] = valeur
    else:
        fiche[section] = valeur


def reecrire_vitaux(fiche, fichier, ctl, anciens, faits, appuis, famille_redacteur, forcer=(), **k):
    """Champ VITAL démenti → réécrit au lieu d'être vidé (essai n°16, 2026-12-15 : « solitaire » de Badis badis, juste
    selon FishBase mais appuyé par CADMOS sur trois faits qui ne le disaient pas → vidé → fiche recalée au seuil).
    Après reparer() : pour chaque champ vital refusé et resté vide, CADMOS le réécrit avec les seuls faits acceptés de
    ce champ (ou de sa section) ; scripts : faits cités existants, nombres présents, appui suffisant (I03) ; puis
    ALÉTHEIA revérifie (autre famille que CADMOS). Tout échec laisse « Non précisé » (le seuil tranche ensuite).
    forcer : champs réécrits même s'ils ne sont ni vitaux ni vides (difficulté refusée par le Sénat, essai n°17) ;
    un champ à vocabulaire fermé (niveauDifficulte) reçoit ses valeurs permises et une valeur hors liste est refusée.
    Un champ ni vital ni à vocabulaire fermé reste « Non précisé » si un agent est indisponible (pas d'attente).
    Renvoie (notes, champs réécrits, raison d'attente ou None si un agent est sans quota)."""
    motifs = {}
    for c, r in zip(ctl.get("refus") or [], ctl.get("raisons") or []):
        motifs.setdefault(c, r)
    notes, reecrits = [], []
    for c in dict.fromkeys(ctl.get("refus") or []):
        if c not in forcer and (c not in vitaux(fichier) or not _vide(validateur._valeur(fiche, c))):
            continue
        permises = list(validateur.SCH["niveauDifficulte"]) if c == "niveauDifficulte" else None  # pas vital, ou déjà repris par script (taille FishBase, alimentation FishBase)
        libre = not permises and c not in vitaux(fichier)
        section = c.split(".")[0]
        # faits du champ ou de sa section, et ceux que CADMOS avait déjà cités pour lui (2026-12-28)
        cites = {i for a in appuis if a["champ"] == c for i in a["faits"]}
        cands = [f for f in faits if f["id"] in cites or f.get("champ") in (c, section)]
        cands = sorted(cands, key=lambda f: f["id"] not in cites)[:FAITS_REECRITURE_MAX]
        if not cands:
            notes.append(f"{c} : aucun fait accepté pour le réécrire")
            continue
        try:
            r = agents.REECRITURE.lancer({
                "espece": fiche.get("nomScientifique"), "champ": c, "ancienne_valeur": anciens.get(c),
                "motif": motifs.get(c, "")[:500], **({"valeurs_permises": permises} if permises else {}),
                "faits": [{"id": f["id"], "valeur": f.get("valeur"), "extrait": f.get("extrait"), "rang": f.get("rang")} for f in cands]},
                **k)
        except ErreurAgent as e:
            if libre:
                notes.append(f"{c} : réécriture impossible ({str(e)[:100]})")
                continue
            return notes, reecrits, f"CADMOS (réécriture de {c}) indisponible : {str(e)[:150]}"
        valeur = r["sortie"]["valeur"].strip()
        ids_ok = {f["id"] for f in cands}
        ids = [i for i in dict.fromkeys(r["sortie"]["faits"]) if i in ids_ok]
        source = " ".join(f"{f.get('valeur')} {f.get('extrait')}" for f in cands if f["id"] in ids)
        if permises and valeur not in permises:
            notes.append(f"{c} : réécriture « {valeur[:40]} » hors vocabulaire ({', '.join(permises)})")
            continue
        if not ids or len(ids) != len(r["sortie"]["faits"]) or (not permises and not agents.nombres_presents(valeur, source)):
            notes.append(f"{c} : réécriture refusée par script (fait cité inconnu ou nombre absent des extraits)")
            continue
        if c.endswith(".kh") and not kh_prouve([f for f in cands if f["id"] in ids]):
            notes.append(f"{c} : réécriture refusée par script (aucun extrait ne parle de KH)")
            continue
        if valeur == anciens.get(c) and set(ids) == set(next((a["faits"] for a in appuis if a["champ"] == c), [])):
            notes.append(f"{c} : réécriture identique à la valeur démentie")
            continue
        _poser(fiche, c, valeur)
        appui = [{"champ": c, "faits": ids}]
        appuis[:] = [a for a in appuis if a["champ"] != c] + appui
        reconstruire_preuves(fiche, appui, faits)

        def annuler(pourquoi):
            _poser(fiche, c, anciens.get(c) if permises else controleurs.NON_PRECISE)
            fiche.get("preuves", {}).pop(c, None)
            appuis[:] = [a for a in appuis if a["champ"] != c]
            notes.append(f"{c} : réécriture « {valeur[:80]} » refusée ({pourquoi[:200]})")
        faible = [e for e in validateur.valider(fiche, fichier, strict=True) if e.code == "I03"
                  and re.match(r"preuves\." + re.escape(c) + r"\b(?!\.)", e.message)]
        if faible:
            annuler(f"LYNCÉE : {faible[0].message}")
            continue
        exclure = [x for x in (famille_redacteur, r.get("famille")) if x]
        ok, pourquoi = controleurs.verifier_champ(fiche, c, faits, appuis, exclure, **k)
        if ok is None:
            annuler(pourquoi)
            if libre:
                continue
            return notes, reecrits, pourquoi
        if not ok:
            annuler(f"ALÉTHEIA : {pourquoi}")
            continue
        reecrits.append(c)
        notes.append(f"{c} : refusé → réécrit par CADMOS (« {valeur[:80]} », faits {', '.join(ids)}) et confirmé par ALÉTHEIA")
    return notes, reecrits, None


_nombres = agents._nombres
_KH = re.compile(r"(?<![a-z])d?kh(?![a-z])|carbonat|karbonat|alcalinit|alkalinit", re.I)


def kh_prouve(faits_cites):
    """« dH » est la dureté totale (gh), jamais la dureté carbonatée (kh) : il faut un extrait qui parle de KH (2026-12-29,
    Badis badis : le « dH range: 5 - 19 » de FishBase était recopié dans kh). L'extrait seul compte, pas la valeur d'ARIANE."""
    return any(_KH.search(str(f.get("extrait"))) for f in faits_cites)


def verifier_nombres(fiche, appuis, faits):
    """Renfort de CADMOS (décision du fondateur du 2026-12-13), par script : chaque nombre d'un champ écrit doit
    figurer dans un fait qu'il cite. Un nombre trouvé dans un autre fait du même sujet : ce fait est ajouté aux appuis.
    Un nombre qu'aucun fait ne donne : le champ devient « Non précisé » (jamais de chiffre inventé). Renvoie les corrections."""
    par_id = {f["id"]: f for f in faits}
    notes = []
    for a in appuis:
        chemin = a["champ"]
        if chemin.split(".")[0] in controleurs.CHAMPS_SANS_PREUVE or chemin in ("niveauDifficulte", "filtres"):
            continue
        valeur = validateur._valeur(fiche, chemin)
        if not isinstance(valeur, str) or valeur == controleurs.NON_PRECISE:
            continue
        cites = lambda: " ".join(f"{par_id[i].get('valeur')} {par_id[i].get('extrait')}" for i in a["faits"] if i in par_id)
        if chemin.endswith(".kh") and not kh_prouve([par_id[i] for i in a["faits"] if i in par_id]):
            _poser(fiche, chemin, controleurs.NON_PRECISE)
            a["faits"] = []
            notes.append(f"{chemin} : aucun extrait ne parle de KH (dH = dureté totale) → « Non précisé »")
            continue
        manquants = _nombres(valeur) - _nombres(cites())
        for n in sorted(manquants):
            autre = next((f for f in faits if f["champ"] == chemin.split(".")[0] and f["id"] not in a["faits"]
                          and n in _nombres(f"{f.get('valeur')} {f.get('extrait')}")), None)
            if autre:
                a["faits"].append(autre["id"])
                notes.append(f"{chemin} : fait {autre['id']} ajouté (nombre {n})")
        if _nombres(valeur) - _nombres(cites()):
            section, _, sous = chemin.partition(".")
            if sous and isinstance(fiche.get(section), dict):
                fiche[section][sous] = controleurs.NON_PRECISE
            elif not sous:
                fiche[section] = controleurs.NON_PRECISE
            a["faits"] = []
            notes.append(f"{chemin} : nombre sans fait à l'appui → « Non précisé »")
    return notes


def reconstruire_preuves(fiche, appuis, faits, retires=()):
    """Après le renfort de CADMOS : preuves (et sources) recalculées pour les champs dont les appuis ont changé."""
    par_id = {f["id"]: f for f in faits}
    infos = fiche.setdefault("sources", {}).setdefault("informations", [])
    id_par_url = {x.get("lien"): x["id"] for x in infos}
    preuves = fiche.setdefault("preuves", {})
    for a in appuis:
        if a["champ"].split(".")[0] in ("nomScientifique", "legalite"):
            continue  # preuves posées par script (GBIF, Species+) : jamais remplacées par celles de CADMOS
        ids = set()
        for i in a["faits"]:
            url = (par_id.get(i) or {}).get("url")
            if not url:
                continue
            if url not in id_par_url:
                id_par_url[url] = f"src-{len(infos) + 1}"
                infos.append({"id": id_par_url[url], "nomSite": web.hote_de(url), "lien": url, "rang": web.rang_source(url) or "C"})
            ids.add(id_par_url[url])
        if ids:
            preuves[a["champ"]] = sorted(ids)
    for c in retires:
        preuves.pop(c, None)


def champs_voulus(modele):
    return sorted({c.split(".")[0] for c, _ in controleurs._feuilles(modele)} - controleurs.CHAMPS_SANS_PREUVE)


_INDISPONIBLE = re.compile(r"^(?:ALÉTHEIA|LYNCÉE|ASCLÉPIOS) indisponible")


def _separer(ctl):
    """(raisons d'indisponibilité, vrai si tout le reste est réparable) : un contrôleur sans quota n'est pas un refus."""
    absents = [r for r in ctl["raisons"] if _INDISPONIBLE.match(r)]
    return absents, len(ctl["refus"]) == len(ctl["raisons"]) - len(absents)


def _precedent(racine, nom):
    """Brouillon « en attente » de la même espèce, ou {}."""
    try:
        r = json.loads((Path(racine) / BROUILLONS / f"{validateur.slug(nom)}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return r if r.get("etat") == "attente" else {}


def essais_faits(r):
    """Essais complets déjà faits pour ce brouillon ; les brouillons d'avant le 2026-12-29 ne comptent pas (chaîne d'alors)."""
    return int(r.get("essais") or 0)


def a_retenter(r):
    """Fiche refusée qui mérite un nouvel essai : jamais pour un problème de légalité ou de sources, ni au-delà de ESSAIS_MAX."""
    return r.get("etat") == "abandon" and r.get("etape") not in ("legalite", "sources", "départ") and essais_faits(r) < ESSAIS_MAX


def reprise_des_champs(ancien, fichier, aujourd_hui=None):
    """2e essai : les faits déjà prouvés et les champs confirmés par ALÉTHEIA sont gardés, le reste est réécrit. Le 3e essai
    relit tout : poser deux fois la même question aux mêmes sources ne ferait qu'attendre un oui par hasard."""
    if not a_retenter(ancien) or essais_faits(ancien) != 1 or ancien.get("fichier") != fichier or not ancien.get("valides"):
        return None
    try:
        if ((aujourd_hui or date.today()) - date.fromisoformat(ancien["essaye_le"])).days > ATTENTE_JOURS_MAX:
            return None
    except (KeyError, ValueError):
        return None
    faits = [f for f in (ancien.get("etapes") or {}).get("faits") or [] if not f["id"].startswith("G")]
    lues = ((ancien.get("etapes") or {}).get("pages") or {}).get("ids") or {}
    return {"faits": faits, "pages": lues, "valides": ancien["valides"]} if len(faits) >= FAITS_MIN and lues else None


def champs_valides(fiche, ctl, appuis):
    """Champs confirmés par ALÉTHEIA et refusés par personne : {champ: {"valeur", "faits"}}."""
    refus = {c.split(":")[0] for c in ctl.get("refus") or []}
    par_champ = {a["champ"]: a["faits"] for a in appuis}
    sortie = {}
    for v in ctl.get("verdicts") or []:
        c = v.get("champ")
        if v.get("verdict") == "confirmée" and c in par_champ and c != "accroche" and not any(c == x or c.startswith(x + ".") or x.startswith(c + ".") for x in refus):
            valeur = validateur._valeur(fiche, c)
            if isinstance(valeur, str) and not _vide(valeur):
                sortie[c] = {"valeur": valeur, "faits": list(par_champ[c])}
    return sortie


def reposer_valides(fiche, appuis, valides, faits):
    """Remet les champs confirmés à l'essai précédent. Ils repassent ensuite TOUS les contrôles avec le reste de la fiche."""
    ids, poses = {f["id"] for f in faits}, []
    for c, v in valides.items():
        if set(v["faits"]) <= ids:
            _poser(fiche, c, v["valeur"])
            appuis[:] = [a for a in appuis if a["champ"] != c] + [{"champ": c, "faits": list(v["faits"])}]
            poses.append(c)
    return poses


def reprenable_aux_photos(precedent, fichier, aujourd_hui=None):
    """La fiche en attente avait passé tous les contrôles et n'attendait que ses photos, depuis 14 jours au plus, et les
    scripts d'aujourd'hui l'acceptent encore : seule l'étape des photos est à refaire (2026-12-28)."""
    if precedent.get("etape") != "photos" or not precedent.get("fiche") or precedent.get("fichier") != fichier:
        return False
    try:
        age = ((aujourd_hui or date.today()) - date.fromisoformat(precedent.get("controlee_le") or "")).days
    except ValueError:
        return False
    fiche = precedent["fiche"]
    return (0 <= age <= ATTENTE_JOURS_MAX and not verifier_seuil(fiche, fichier) and not controleurs.regles_gardien(fiche, fichier)
            and not [e for e in validateur.valider(fiche, fichier, strict=True)
                     if e.gravite in ("critique", "erreur") and not controleurs._ecart_photo(e)])


class Memoire:
    """Une fiche coupée par le budget de la nuit continue la nuit suivante (2026-12-29 : une fiche demande environ 80 requêtes,
    tout le budget d'une nuit ; coupée, elle repartait de zéro). Les réponses déjà reçues sont rejouées, dans l'ordre, pour des
    demandes STRICTEMENT identiques (consigne, données, exclusions de familles) : aucun contrôle n'est sauté ni changé.
    Une fiche refusée ou finie vide sa mémoire : un nouvel essai pose de nouvelles questions."""

    def __init__(self, demander, racine, nom):
        self._d, self.vrai_moteur = demander, getattr(demander, "vrai_moteur", False)
        self._signes = {}
        self.fichier = Path(racine) / "etat" / "reprises" / f"{validateur.slug(nom)}.json"
        self.nouvelles, self.coupee, self._vus, self.pannes, self.point = 0, False, {}, 0, None
        try:
            d = json.loads(self.fichier.read_text(encoding="utf-8"))
            vieux = (date.today() - date.fromisoformat(d["le"])).days > ATTENTE_JOURS_MAX
            self.reponses = {} if vieux else d["reponses"]
            self.point = None if vieux else d.get("point")  # rédaction acceptée la nuit précédente
        except (OSError, ValueError, KeyError):
            self.reponses = {}

    def __call__(self, messages, **k):
        cle = hashlib.sha256(json.dumps([messages, k], sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")).hexdigest()[:24]
        rang = self._vus[cle] = self._vus.get(cle, 0) + 1
        if "(senateur)" in str(messages[0].get("content", ""))[:20000]:
            self._signes.setdefault("senateur", set()).add(cle)
        deja = self.reponses.get(cle, [])
        if len(deja) >= rang:
            return dict(deja[rang - 1])
        try:
            r = self._d(messages, **k)
        except Exception as e:
            self.pannes += 1
            self.coupee = self.coupee or "budget de la nuit" in str(e) or "plafond de requêtes" in str(e)
            raise
        self.reponses.setdefault(cle, []).append({c: r.get(c) for c in ("texte", "moteur", "modele", "famille", "jetons")})
        self.nouvelles += 1
        return r

    def garder(self):
        self._ecrire({"le": date.today().isoformat(), "reponses": self.reponses, **({"point": self.point} if self.point else {})})

    def oublier(self, signature):
        """Réponses d'un agent à redemander vraiment (2026-12-29 : un sénateur à la citation introuvable rendait la même
        réponse chaque nuit, jusqu'à l'abandon)."""
        self.reponses = {c: r for c, r in self.reponses.items() if c not in self._signes.get(signature, ())}

    def vider(self):
        if self.fichier.exists():  # vidée, pas effacée : la branche « travail » ne retire jamais un fichier
            self._ecrire({})

    def _ecrire(self, d):
        self.fichier.parent.mkdir(parents=True, exist_ok=True)
        self.fichier.write_text(json.dumps(d, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def _hors_liste_ue(*noms):
    """Raison d'abandon si un des noms est sur la liste européenne des espèces interdites (outils/liste_ue.py)."""
    for n in noms:
        try:
            r = liste_ue.verifier(n)
        except (OSError, ValueError):
            continue  # liste illisible ou nom incomplet : legalite_par_script échouera, le Validateur refusera la fiche
        if r["etat"] != "absente":
            return (f"{n} : interdite dans l'Union européenne (règlement 1143/2014, « {r['entree']} », {r['etat']}) ; "
                    "le site ne promeut pas les espèces interdites")
    return None


def lancer(nom, fichier, modele, fiche_actuelle=None, outils=None, racine=RACINE):
    """Renvoie le rapport {"etat": "brouillon" | "abandon", "etape", "raisons", "fiche", …} et l'écrit dans etat/brouillons/."""
    o = {"api": _api, "lire": _lire, "photos": photos.candidates, "demander": None, **(outils or {})}
    memoire = o["demander"] = Memoire(o["demander"], racine, nom) if o["demander"] else None
    k = {"racine": racine, **({"demander": memoire} if memoire else {})}
    rapport = {"espece": nom, "fichier": fichier, "etapes": {}}

    precedent = _precedent(racine, nom)
    try:
        ancien = json.loads((Path(racine) / BROUILLONS / f"{validateur.slug(nom)}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        ancien = {}
    ancien = ancien.get("reprise_de") or ancien  # 2e essai coupé par le budget : il reste un 2e essai
    reprise = reprise_des_champs(ancien, fichier)
    # Une fiche reportée (quota) garde ce qu'elle avait : le report n'est pas un essai.
    rapport["essais"] = essais_faits(ancien)

    def fin(etat, etape, raisons):
        coupee = bool(memoire and memoire.coupee)
        if etat == "abandon" and coupee and etape not in ("legalite", "sources"):
            etat, raisons = "attente", ["budget de la nuit atteint : suite la nuit suivante"] + raisons  # pas un refus : l'essai n'est pas fini
        if etat == "attente" and coupee:
            rapport["coupures"] = (precedent.get("coupures") or 0) + 1
        if etat == "attente" and reprise:
            rapport["reprise_de"] = ancien
        if memoire and etat == "attente" and not memoire.pannes and any("quorum non atteint" in r for r in raisons):
            memoire.oublier("senateur")  # tous ont répondu mais un vote ne compte pas : la question est vraiment reposée
        if memoire:  # réponse inutilisable d'une IA : la question sera vraiment reposée
            memoire.garder() if etat == "attente" and etape != "réponse" else memoire.vider()
        if etat == "abandon":
            rapport["essais"] += 1
            rapport["essaye_le"] = date.today().isoformat()
        if etat == "attente":  # reports comptés : une fiche toujours reportée ne bloque pas la file (2026-12-28)
            avance = coupee and memoire.nouvelles >= 10 and rapport["coupures"] <= COUPURES_MAX  # elle avance : pas un report
            rapport["attentes"] = (precedent.get("attentes") or 0) + (0 if avance else 1)
            if rapport["attentes"] >= ATTENTES_MAX:
                etat, raisons = "abandon", raisons + [f"{rapport['attentes']} reports de suite : fiche abandonnée"]
        rapport.update({"etat": etat, "etape": etape, "raisons": raisons})
        journal_refus.fermer(rapport, racine)
        igph.greffer("chaîne des fiches", f"{etat} : {nom}", {"etape": etape, "raisons": raisons[:5]}, racine=racine)
        dossier = Path(racine) / BROUILLONS
        dossier.mkdir(parents=True, exist_ok=True)
        if etat == "abandon":  # journal des erreurs, lu par outils/anticipation.py avant chaque essai
            with (Path(racine) / "etat" / "erreurs-chaine.jsonl").open("a", encoding="utf-8", newline="\n") as j:
                j.write(json.dumps({"date": date.today().isoformat(), "espece": nom, "etape": etape, "raisons": raisons},
                                   ensure_ascii=False) + "\n")
        (dossier / f"{validateur.slug(nom)}.json").write_text(json.dumps(rapport, indent=1, ensure_ascii=False) + "\n",
                                                               encoding="utf-8", newline="\n")
        return rapport

    if igph.stop_actif(racine):
        return fin("abandon", "départ", ["STOP actif"])
    igph.greffer("chaîne des fiches", f"départ : {nom}", {"fichier": fichier}, racine=racine)

    def etape_photos():
        """7. HÉLIOS. Un échec met la fiche en attente : elle a passé tous les contrôles, seules les photos manquent."""
        try:
            gardees, _ = o["photos"](nom)
            ph = photographe.choisir(nom, gardees, lecteur=o.get("lecteur_images") or photographe.telecharger, **k)
        except Exception as e:  # noqa: BLE001 — banque d'images muette, moteur sans quota, choix refusé
            return fin("attente", "photos", [f"photos : {type(e).__name__} : {str(e)[:300]}"])
        rapport["photos"] = ph["photos"]
        rapport["etapes"]["HÉLIOS"] = {"moteur": ph["moteur"], "ecartees": len(ph["ecartees"])}
        return fin("brouillon", "fin", [])

    interdite = _hors_liste_ue(nom)  # avant toute requête d'IA
    if interdite:
        return fin("abandon", "legalite", [interdite])
    if reprenable_aux_photos(precedent, fichier):
        rapport.update({c: precedent[c] for c in ("etapes", "fiche", "controlee_le")})
        return etape_photos()
    try:
        # 1. ARGOS (2e essai : pages et faits déjà vérifiés, seule la rédaction est refaite)
        api = o["api"](nom)
        interdite = _hors_liste_ue(*[n for n in [((api or {}).get("gbif") or {}).get("nom_valide")] if n])
        if interdite:
            return fin("abandon", "legalite", [interdite])
        point = memoire.point if memoire else None
        if reprise or point:
            pages = []
            for pid, u in (point or reprise)["pages"].items():
                try:
                    pages.append({"id": pid, "url": u, "texte": o["lire"](u)[:TEXTE_PAGE_MAX]})
                except Exception:  # noqa: BLE001 — page momentanément muette : ses faits restent, le Sénat ne la verra pas
                    continue
            ex = {"acceptes": json.loads(json.dumps(point["faits"])) if point else reprise["faits"]}
            rapport["etapes"]["pages"] = {"lues": [p["url"] for p in pages], "illisibles": []}
            rapport["etapes"]["pages"]["ids"] = dict((point or reprise)["pages"])
            rapport["etapes"]["reprise"] = {"champs_gardes": sorted(reprise["valides"]) if reprise else [], "redaction_gardee": bool(point)}
        else:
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
            rapport["etapes"]["pages"] = {"lues": [p["url"] for p in pages], "illisibles": illisibles, "ids": {p["id"]: p["url"] for p in pages}}
            if len(pages) < 3:
                return fin("abandon", "sources", [f"{len(pages)} page(s) lisible(s), il en faut 3"])
            # 4. ARIANE
            ex = agents.extraire(nom, champs_voulus(modele) + ["anecdote"], pages, **k)  # anecdotes : accroche d'ÉCHO
            rapport["etapes"]["ARIANE"] = {"moteur": ex["moteur"], "acceptes": len(ex["acceptes"]), "rejetes": ex["rejetes"]}
            # 4 bis. ÉCHO : fidélité de la traduction des faits tirés de pages étrangères
            tr = agents.traduire(ex["acceptes"], ex.get("famille"), **k)
            rapport["etapes"]["ÉCHO"] = {"moteur": tr["moteur"], "corriges": tr["corriges"], "rejetes": tr["rejetes"]}
            # Rang de la source de chaque fait : en cas de désaccord, la source du meilleur rang l'emporte (fondateur, 2026-12-13)
            ex["acceptes"] = [{**f, "rang": web.rang_source(f.get("url") or "") or "C"} for f in tr["acceptes"]] + faits_fishbase(pages) + faits_fishipedia(pages) + faits_atlas(api)
            ex["acceptes"] += faits_recettes(pages, ex["acceptes"])
            rapport["etapes"]["ÉCHO"]["valeurs_rendues_a_l_extrait"] = [
                {"id": f["id"], "avant": f["valeur_ariane"]} for f in ex["acceptes"] if f.get("valeur_ariane")]
            rapport["etapes"]["conversions"] = agents.convertir_unites(ex["acceptes"])
        if len(ex["acceptes"]) < FAITS_MIN:
            return fin("abandon", "faits", [f"{len(ex['acceptes'])} fait(s) prouvé(s), il en faut {FAITS_MIN}"])
        # 5. CADMOS
        try:
            # Rédaction déjà acceptée la nuit précédente (2026-12-29) : une page web qui change d'un mot faisait tout relire
            # et tout réécrire. Sources, votes, contrôleurs et scripts repassent tous sur la fiche, comme la première fois.
            red = json.loads(json.dumps(point["red"])) if point else agents.rediger(nom, ex["acceptes"], modele, **k)
            if memoire and not point:
                memoire.point = json.loads(json.dumps({"pages": rapport["etapes"]["pages"]["ids"], "faits": ex["acceptes"], "red": red},
                                                      ensure_ascii=False, default=str))
        except ErreurAgent as e:
            # Aucun moteur de rédaction (Gemini, GLM) disponible : la fiche attend le retour du quota (2026-12-15),
            # au lieu d'être rédigée par un moteur de secours (essai n°18).
            if "aucun moteur disponible" in str(e):
                return fin("attente", "CADMOS", [f"aucun moteur de rédaction disponible ({', '.join(agents.MOTEURS_REDACTION)}) : {str(e)[:300]}"])
            raise
        fiche = red["sortie"]["fiche"]
        # Fiche telle que CADMOS l'a rendue, gardée dans le brouillon pour le diagnostic (essai n°19 : fiche coquille
        # impossible à expliquer sans sa réponse brute).
        fiche_brute = json.loads(json.dumps({c: v for c, v in fiche.items() if c not in ("sources", "preuves")}, ensure_ascii=False))
        # Champs de structure remplis par script (jamais devinés par l'IA) : règne, type, milieu du fichier ; famille et
        # genre selon GBIF.
        for c in ("regne", "type", "milieu"):
            if modele.get(c) and not fiche.get(c):
                fiche[c] = modele[c]
        g = ((api or {}).get("gbif") or {}).get("classification") or {}
        fiche["nomScientifique"] = nom
        # Nom scientifique prouvé par la source la plus fiable et la plus à jour : la base taxonomique GBIF (rang A,
        # mise à jour en continu depuis le Catalogue of Life) ; jamais par une page de Wikipédia (fondateur, 2026-12-13).
        gb = (api or {}).get("gbif") or {}
        red["sortie"]["appuis"] = [a for a in red["sortie"]["appuis"] if a.get("champ") != "nomScientifique"]
        if gb.get("nom_valide") and gb.get("nom_valide") != nom:
            rapport["etapes"]["nom_valide_gbif"] = f"GBIF donne « {gb['nom_valide']} » pour « {nom} » (synonyme ?)"
        if g.get("family") and not fiche.get("famille"):
            fiche["famille"] = g["family"]
        if not fiche.get("genre"):
            fiche["genre"] = g.get("genus") or nom.split()[0]
        if not validateur._texte(fiche.get("nom")) or fiche.get("nom") == fiche.get("nomScientifique"):
            # Nom commun français par script depuis l'API GBIF (rang A, sans IA, 2026-12-13) : ajouté comme un fait
            # ordinaire (source, preuve, appui), que les contrôleurs vérifient comme les autres.
            fr = ((((api or {}).get("gbif") or {}).get("noms_communs") or {}).get("fr") or [])
            cle = ((api or {}).get("gbif") or {}).get("cle_gbif")
            if fr and cle:
                lien = f"https://api.gbif.org/v1/species/{cle}/vernacularNames"
                fait = {"id": "G1", "champ": "nom", "valeur": fr[0], "extrait": f"vernacularName: {fr[0]} (language: fra)",
                        "url": lien, "rang": "A"}
                ex["acceptes"].append(fait)
                infos = fiche.setdefault("sources", {}).setdefault("informations", [])
                sid = f"src-{len(infos) + 1}"
                infos.append({"id": sid, "nomSite": "api.gbif.org", "lien": lien, "rang": "A"})
                fiche.setdefault("preuves", {})["nom"] = [sid]
                red["sortie"]["appuis"] = [a for a in red["sortie"]["appuis"] if a.get("champ") != "nom"] + \
                    [{"champ": "nom", "faits": ["G1"]}]
                fiche["nom"] = fr[0]
        else:
            # Nom commun donné par CADMOS et présent aussi dans les noms français de GBIF (rang A) : GBIF le prouve
            # en plus de la source de CADMOS (essai n°15 : un nom appuyé par une seule source B était refusé, I03).
            fr = ((((api or {}).get("gbif") or {}).get("noms_communs") or {}).get("fr") or [])
            cle = ((api or {}).get("gbif") or {}).get("cle_gbif")
            nom_fiche = (fiche.get("nom") or "").strip().casefold()
            if cle and nom_fiche and any(n.strip().casefold() == nom_fiche for n in fr):
                lien = f"https://api.gbif.org/v1/species/{cle}/vernacularNames"
                infos = fiche.setdefault("sources", {}).setdefault("informations", [])
                sid = next((x["id"] for x in infos if x.get("lien") == lien), None)
                if not sid:
                    sid = f"src-{len(infos) + 1}"
                    infos.append({"id": sid, "nomSite": "api.gbif.org", "lien": lien, "rang": "A"})
                preuves = fiche.setdefault("preuves", {})
                preuves["nom"] = list(dict.fromkeys((preuves.get("nom") or []) + [sid]))
        if not validateur._texte(fiche.get("nom")):
            fiche["nom"] = fiche["nomScientifique"]  # pas de nom commun sourcé : le nom scientifique, sans rien inventer
        # Champs obligatoires qu'aucune source ne donne : mention honnête par script, jamais une valeur devinée.
        sch = validateur.SCH["fichiers"].get(fichier) or {}
        for section, sous in (sch.get("sections") or {}).items():
            if isinstance(fiche.get(section), dict) or section not in fiche:
                bloc = fiche.setdefault(section, {})
                for s in sous:
                    if not validateur._texte(bloc.get(s)):
                        bloc[s] = controleurs.NON_PRECISE
        for c in sch.get("textes") or []:
            if not validateur._texte(fiche.get(c)):
                fiche[c] = controleurs.NON_PRECISE
        # Légalité : par script, depuis Species+ / Légifrance / EUR-Lex (jamais rédigée par l'IA).
        try:
            leg, srcs = legalite_par_script(nom, fichier, o.get("speciesplus"))
            fiche["legalite"] = leg
            infos = fiche.setdefault("sources", {}).setdefault("informations", [])
            ids = []
            for s in srcs:
                ids.append(f"src-{len(infos) + 1}")
                infos.append({"id": ids[-1], **s})
            fiche.setdefault("preuves", {})["legalite"] = ids
        except Exception as e:  # noqa: BLE001 — sans Species+, la légalité reste vide et le Validateur refuse
            rapport["etapes"]["legalite"] = {"erreur": str(e)[:200]}
        rapport["fiche"] = fiche
        rapport["etapes"]["CADMOS"] = {"moteur": red["moteur"], "manques": red["sortie"].get("manques", []),
                                       "tri": {"classes": len(red["sortie"].get("tri") or []), "ajouts": red.get("completes") or [],
                                               "contraires": red.get("contraires") or {}},
                                       "essais": red.get("essais"), "fiche_brute": fiche_brute}
        # 5 ter. Renfort de CADMOS : les nombres écrits doivent venir des faits cités (script)
        rapport["etapes"]["CADMOS"]["difficulte"] = difficulte_par_script(fiche, red["sortie"]["appuis"], ex["acceptes"])
        rapport["etapes"]["CADMOS"]["ecrits_par_script"] = ecrire_par_script(fiche, red["sortie"]["appuis"], ex["acceptes"])
        if reprise:
            rapport["etapes"]["reprise"]["champs_gardes"] = reposer_valides(fiche, red["sortie"]["appuis"], reprise["valides"], ex["acceptes"])
        rapport["etapes"]["CADMOS"]["faits_script"] = completer_appuis(red["sortie"]["appuis"], ex["acceptes"])
        rapport["etapes"]["CADMOS"]["nombres"] = verifier_nombres(fiche, red["sortie"]["appuis"], ex["acceptes"])
        retires = [a["champ"] for a in red["sortie"]["appuis"] if not a["faits"]]
        red["sortie"]["appuis"] = [a for a in red["sortie"]["appuis"] if a["faits"]]
        reconstruire_preuves(fiche, red["sortie"]["appuis"], ex["acceptes"], retires)
        rapport["etapes"]["nom_gbif"] = poser_preuve_nom(fiche, gb, nom)
        # 5 bis. Champs sans appui suffisant (1 A, 2 B ou 3 C) : « Non précisé », noté pour le conseil des idées
        doutes = []
        appuis, manques = affaiblir(fiche, fichier, red["sortie"]["appuis"], racine=racine, doutes=doutes)
        rapport["etapes"]["manques"] = manques
        # 5 ter bis. Champs juste sous le seuil : vote du Sénat (fondateur, 2026-12-14) ; sans quota = attente
        if doutes:
            detail = {}
            issues, en_attente = voter_doutes(fiche, fichier, appuis, ex["acceptes"], pages, doutes, red["famille"],
                                              detail=detail, **k)
            rapport["etapes"]["senat"] = issues
            rapport["etapes"]["senat_detail"] = detail
            if en_attente:
                return fin("attente", "senat", [f"Sénat : {x}" for x in en_attente])
            # Difficulté refusée par le Sénat (essai n°17 : restée sans appui → bloquée par ALÉTHEIA) : réécrite par
            # CADMOS avec tous les faits de difficulté, dans le vocabulaire, puis revérifiée ; sinon abandon motivé.
            if issues.get("niveauDifficulte") == "non":
                motif = f"Sénat : {(detail.get('niveauDifficulte') or {}).get('raison', 'non fiable')}"
                notes_d, ok_d, att = reecrire_vitaux(fiche, fichier, {"refus": ["niveauDifficulte"], "raisons": [motif]},
                                                     {"niveauDifficulte": fiche.get("niveauDifficulte")}, ex["acceptes"], appuis,
                                                     red["famille"], forcer=("niveauDifficulte",), **k)
                rapport["etapes"]["senat_difficulte"] = notes_d
                if att:
                    return fin("attente", "reecriture", [att])
                if not ok_d:
                    return fin("abandon", "senat", ["niveauDifficulte refusée par le Sénat et non réécrite : " + "; ".join(notes_d)])
            # Champ VITAL refusé par le Sénat (essai n°18 : sociabilité) : réécrit comme après un démenti des contrôleurs ;
            # s'il ne peut pas l'être, il reste « Non précisé » et le seuil minimal tranche ensuite.
            vit_non = [c for c, i in issues.items() if i == "non" and c in vitaux(fichier)]
            if vit_non:
                motifs_v = [f"Sénat : {(detail.get(c) or {}).get('raison', 'non fiable')}" for c in vit_non]
                notes_v, ok_v, att = reecrire_vitaux(fiche, fichier, {"refus": vit_non, "raisons": motifs_v}, {}, ex["acceptes"],
                                                     appuis, red["famille"], **k)
                rapport["etapes"]["senat_vitaux"] = notes_v
                if att:
                    return fin("attente", "reecriture", [att])
        # 5 quater. Accroche (fondateur, 2026-12-14) : écrite par ÉCHO avec les anecdotes d'ARIANE, sinon avec les champs
        # vérifiés ; doute sur ses sources = Sénat ; ÉCHO ou Sénat sans quota = fiche en attente (reprise ensuite).
        plume = ecrire_accroche(fiche, ex["acceptes"], appuis, **k)
        rapport["etapes"]["accroche"] = {"plume": plume}
        if not plume["mode"]:
            return fin("attente", "accroche", [plume["raison"]])
        acc = decider_accroche(fiche, fichier, appuis, ex["acceptes"], pages, red["famille"], **k)
        rapport["etapes"]["accroche"].update(acc)
        if acc["decision"] == "attente":
            return fin("attente", "accroche", [acc.get("raison") or "attente"])
        # 6. Contrôleurs (veto)
        # Faits et appuis gardés dans le brouillon : outils/anticipation.py rejoue la réparation sans IA
        rapport["etapes"]["faits"] = ex["acceptes"]
        rapport["etapes"]["appuis"] = appuis
        ctl = controleurs.controler(fiche, fichier, ex["acceptes"], appuis, red["famille"], contraires=red.get("contraires"), **k)
        rapport["etapes"]["controleurs"] = {k2: ctl[k2] for k2 in ("raisons", "verdicts", "anomalies", "alertes", "orphelins")}
        rapport["valides"] = champs_valides(fiche, ctl, appuis)
        journal_refus.debut(rapport, fiche, ex["acceptes"], appuis, ctl)  # observe seulement
        if ctl["bloque"]:
            # Réparer plutôt qu'abandonner : les champs démentis sont retirés, puis la fiche repasse les scripts.
            absents, reste_reparable = _separer(ctl)
            if absents and reste_reparable:  # un contrôleur sans quota n'a pas dit non : la fiche attend (2026-12-28)
                return fin("attente", "controleurs", ctl["raisons"])
            anciens = {c: validateur._valeur(fiche, c) for c in ctl.get("refus") or []}
            notes = reparer(fiche, fichier, ctl, appuis, ex["acceptes"])
            if notes is None:
                return fin("abandon", "controleurs", ctl["raisons"])
            rapport["etapes"]["reparations"] = {"refus": ctl["raisons"], "faites": notes}
            # Champ vital démenti : réécrit par CADMOS puis revérifié par ALÉTHEIA, au lieu d'être vidé (2026-12-15)
            # ainsi que la difficulté refusée et quelques champs non vitaux vidés (2026-12-28 : la fiche garde son contenu).
            libres = [c for c in dict.fromkeys(ctl["refus"]) if c not in vitaux(fichier) and c not in ("nom", "accroche", "niveauDifficulte")
                      and isinstance(validateur._valeur(fiche, c), str) and _vide(validateur._valeur(fiche, c))][:REECRITURES_LIBRES]
            forcer = tuple(libres) + (("niveauDifficulte",) if "niveauDifficulte" in ctl["refus"] else ())
            notes_v, reecrits, attente = reecrire_vitaux(fiche, fichier, ctl, anciens, ex["acceptes"], appuis, red["famille"],
                                                         forcer=forcer, **k)
            notes += notes_v
            journal_refus.suite(rapport, reecrits, notes)
            if attente:
                return fin("attente", "reecriture", [attente])
            if "niveauDifficulte" in forcer and "niveauDifficulte" not in reecrits:
                return fin("abandon", "controleurs", ctl["raisons"] + ["niveauDifficulte refusée et non réécrite"])
            if "accroche" in ctl["refus"]:
                # Accroche démentie : ÉCHO la réécrit avec les champs vérifiés restants (fondateur, 2026-12-14) ; le
                # gabarit de reparer() ne reste que pour le rejeu sans IA (anticipation.py). ÉCHO sans quota = attente.
                appuis = [a for a in appuis if a["champ"] not in ctl["refus"] or a["champ"] in reecrits]
                plume = ecrire_accroche(fiche, ex["acceptes"], appuis, modes=("fiche",), **k)
                notes.append(f"accroche réécrite par ÉCHO ({plume['mode']})" if plume["mode"] else plume["raison"])
                if not plume["mode"]:
                    return fin("attente", "accroche", [plume["raison"]])
                ok, pourquoi = controleurs.verifier_champ(fiche, "accroche", ex["acceptes"], appuis, red["famille"], **k)
                if ok is None:
                    return fin("attente", "accroche", [pourquoi])
                if not ok:
                    journal_refus.suite(rapport, notes=[f"accroche : réécriture refusée ({pourquoi[:200]})"])
                    return fin("abandon", "controleurs", ctl["raisons"] + [f"accroche réécrite par ÉCHO démentie : {pourquoi}"])
                journal_refus.suite(rapport, ["accroche"])
            appuis = [a for a in appuis if a["champ"] not in ctl["refus"] or a["champ"] in reecrits
                      or (a["champ"] == "accroche" and "accroche" in ctl["refus"])]

            def restes():
                return [f"LYNCÉE (Validateur) : {e.code} {e.message}" for e in validateur.valider(fiche, fichier, strict=True)
                        if e.gravite in ("critique", "erreur") and not controleurs._ecart_photo(e)] \
                    + [f"ASCLÉPIOS (script) : {a['champ']} : {a['detail']}" for a in controleurs.regles_gardien(fiche, fichier)]
            if restes():
                return fin("abandon", "controleurs", ctl["raisons"] + ["après réparation : " + r for r in restes()])
            # Fiche réparée relue par LYNCÉE et ASCLÉPIOS (2026-12-28). Une nouvelle alerte = le champ est retiré, sans
            # seconde réécriture ; accroche ou difficulté encore refusée, ou alerte sans champ = abandon.
            rel = controleurs.relire(fiche, fichier, ex["acceptes"], appuis, red["famille"], **k)
            rapport["etapes"]["relecture"] = {c: rel[c] for c in ("raisons", "anomalies", "alertes")}
            retires_2 = []
            if rel["bloque"]:
                absents, reste_reparable = _separer(rel)
                if absents and reste_reparable:
                    return fin("attente", "controleurs", rel["raisons"])
                avant = {c: validateur._valeur(fiche, c) for c in rel["refus"]}
                if {"accroche", "niveauDifficulte"} & set(rel["refus"]) or reparer(fiche, fichier, rel, appuis, ex["acceptes"]) is None:
                    return fin("abandon", "controleurs", ctl["raisons"] + ["à la relecture : " + r for r in rel["raisons"]])
                retires_2 = [c for c in dict.fromkeys(rel["refus"]) if not c.startswith("filtres:")]
                for c in retires_2:  # valeur reprise d'une base par script, mais identique à celle qui est refusée
                    if validateur._valeur(fiche, c) == avant[c]:
                        _retirer(fiche, c)
                notes += [f"{c} : refusé à la relecture → retiré" for c in retires_2]
                journal_refus.suite(rapport, notes=notes)
                if restes():
                    return fin("abandon", "controleurs", ctl["raisons"] + ["après relecture : " + r for r in restes()])
            motifs = {**dict(zip(ctl["refus"], ctl["raisons"])), **dict(zip(rel["refus"], rel["raisons"]))}
            retires_ctl = [{"champ": c, "organismes": [], "motif": f"refusé par les contrôleurs : à compléter avec une source sérieuse ({motifs[c][:200]})"}
                           for c in dict.fromkeys(ctl["refus"] + retires_2)
                           if not c.startswith("filtres:") and (c not in reecrits or c in retires_2)]
            noter_manques(fiche, fichier, retires_ctl, racine)
            rapport["etapes"]["manques"] = manques + retires_ctl
        # 6 bis. Seuil minimal de publication (script) : champs vitaux du groupe présents, pas trop de « Non précisé »
        manque_seuil = verifier_seuil(fiche, fichier)
        rapport["etapes"]["seuil"] = {"raisons": manque_seuil}
        if manque_seuil:
            return fin("abandon", "seuil", manque_seuil)
        rapport["controlee_le"] = date.today().isoformat()
    except ErreurAgent as e:
        # Aucun moteur disponible (quotas, pannes) : la fiche attend, elle n'est pas perdue (2026-12-28).
        if "réponse non conforme" in str(e):  # panne d'un modèle, pas un refus de la fiche : retentée (ATTENTES_MAX fois)
            return fin("attente", "réponse", [str(e)])
        return fin("attente" if re.search(r"aucun moteur|budget de la nuit", str(e), re.I) else "abandon", "agent", [str(e)])
    return etape_photos()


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
