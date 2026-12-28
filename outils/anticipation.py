"""Anticiper les erreurs de la chaîne d'une fiche à partir des erreurs passées (fondateur, 2026-12-13).

À lancer AVANT chaque nouvel essai :
  python outils/anticipation.py [dossier_des_brouillons]   (défaut : etat/brouillons)

1. Journal : chaque abandon est ajouté par la chaîne dans etat/erreurs-chaine.jsonl (date, espèce, étape, raisons).
2. Classement : les raisons passées (journal + brouillons) sont rangées par type, avec leur fréquence.
3. Simulation : pour chaque brouillon abandonné aux contrôleurs, la réparation (chaine_fiche.reparer) puis le
   Validateur sont rejoués sur la fiche, sans IA ; tout ce qui bloquerait encore est signalé « NON RÉPARABLE ».
4. Aiguillage (2026-12-14) : pour chaque agent, les moteurs qui le prendraient maintenant (quotas, pauses, santé,
   familles interdites, taille des paquets) : `--quotas etat.json --cles A,B` pour rejouer l'état de la branche travail.
Code de sortie 1 s'il reste un blocage non réparable : il faut le corriger avant de relancer.
"""
import copy
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import chaine_fiche  # noqa: E402
import controleurs  # noqa: E402
import validateur  # noqa: E402

RACINE = Path(__file__).resolve().parent.parent
JOURNAL = "etat/erreurs-chaine.jsonl"

# (type, motif) : le premier qui correspond l'emporte.
TYPES = [
    ("sources illisibles", re.compile(r"page\(s\) lisible|il en faut 3")),
    ("faits trop peu nombreux", re.compile(r"fait\(s\) prouvé")),
    ("aucun moteur pour un agent (quota, famille, requête trop longue)", re.compile(r"aucun moteur disponible|requête trop longue|aucun lot vérifié")),
    ("contrôleur indisponible", re.compile(r"indisponible|contre-expertise (muette|indisponible)")),
    ("preuve insuffisante (I03)", re.compile(r"\bI03\b")),
    ("rang A manquant (I04)", re.compile(r"\bI04\b")),
    ("champ obligatoire absent ou invalide (B0x)", re.compile(r"\bB0\d\b")),
    ("autre règle du Validateur", re.compile(r"Validateur\)")),
    ("champ sans fait (orphelin)", re.compile(r"champ sans fait")),
    ("démenti par ALÉTHEIA", re.compile(r"ALÉTHEIA : \S+ (démentie|invérifiable|non vérifié)")),
    ("anomalie LYNCÉE", re.compile(r"^LYNCÉE :")),
    ("alerte ASCLÉPIOS", re.compile(r"ASCLÉPIOS")),
    ("agent en échec", re.compile(r"schéma|JSON|ErreurAgent|réponse")),
]


def type_de(raison):
    return next((t for t, m in TYPES if m.search(raison)), "autre")


def champs_refuses(raisons, fiche=None):
    """Mêmes champs « réparables » que ceux que les contrôleurs renvoient (refus) ; None si une raison ne l'est pas.
    fiche : pour retrouver les tags contestés par LYNCÉE sur les filtres (« filtres:Tag »)."""
    refus = []
    for r in raisons:
        t = re.match(r"LYNCÉE : filtres \(", r) and controleurs.tags_contestes((fiche or {}).get("filtres"), r)
        if t:
            refus.append("filtres:" + "|".join(t))
            continue
        m = (re.search(r"ALÉTHEIA : (\S+) (?:démentie|invérifiable|non vérifié)", r)
             or re.search(r"champ sans fait à l'appui : (\S+)", r)
             or re.search(r"\bI03 preuves\.([\w.]+)", r)
             or re.search(r"\bI04 preuves : aucune entrée pour « (alimentation) »", r))
        a = re.match(r"(?:LYNCÉE|ASCLÉPIOS) : (\S+) \(", r) or re.match(r"ASCLÉPIOS \(script\) : (\S+) : ", r)
        if not m and a and controleurs.localiser(fiche or {}, a.group(1)):
            m = a  # alerte prouvée sur un champ de la fiche : réparable depuis le 2026-12-28
        if not m:
            return None, r
        refus.append(m.group(1))
    return refus, None


def simuler(brouillon):
    """Rejoue réparation + Validateur sur la fiche d'un brouillon abandonné aux contrôleurs. Renvoie les blocages."""
    raisons = brouillon.get("raisons") or []
    refus, bloquante = champs_refuses(raisons, brouillon.get("fiche"))
    if refus is None:
        return [f"NON RÉPARABLE ({type_de(bloquante)}) : {bloquante[:200]}"]
    fiche = copy.deepcopy(brouillon.get("fiche") or {})
    notes = chaine_fiche.reparer(fiche, brouillon.get("fichier") or "poisson", {"raisons": raisons, "refus": refus},
                                  (brouillon.get("etapes") or {}).get("appuis") or [],
                                  (brouillon.get("etapes") or {}).get("faits") or [])
    if notes is None:
        return [f"NON RÉPARABLE : un des champs {sorted(set(refus))} ne se répare pas (ni section, ni texte, ni accroche)"]
    restes = [f"{e.code} {e.message}" for e in validateur.valider(fiche, brouillon.get("fichier") or "poisson", strict=True)
              if e.gravite in ("critique", "erreur") and not controleurs._ecart_photo(e)]
    return [f"BLOQUERAIT APRÈS RÉPARATION : {r}" for r in restes]


def lire_journal(racine=RACINE):
    chemin = Path(racine) / JOURNAL
    if not chemin.exists():
        return []
    return [json.loads(x) for x in chemin.read_text(encoding="utf-8").splitlines() if x.strip()]


def rapport(dossier, racine=RACINE):
    brouillons = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(Path(dossier).glob("*.json"))]
    passees = [r for e in lire_journal(racine) for r in e.get("raisons", [])] + \
              [r for b in brouillons for r in b.get("raisons") or []]
    lignes = ["Erreurs passées par type (journal + brouillons) :"]
    lignes += [f"  {n:3d} × {t}" for t, n in Counter(type_de(r) for r in passees).most_common()] or ["  aucune"]
    bloque = False
    for b in brouillons:
        if b.get("etat") != "abandon":
            continue
        if b.get("etape") != "controleurs":
            lignes.append(f"- {b.get('espece')} : abandon à l'étape « {b.get('etape')} » (hors contrôleurs, à corriger dans la chaîne)")
            bloque = True
            continue
        restes = simuler(b)
        bloque |= bool(restes)
        lignes.append(f"- {b.get('espece')} : " + ("toutes les raisons seraient réparées automatiquement" if not restes else ""))
        lignes += [f"    {r}" for r in restes]
    return "\n".join(lignes), bloque


# --- Simulation de l'Aiguilleur (2026-12-14, après l'essai n°11 : ÉCHO envoyée sur un moteur qui rendait du vide) ---
# Pour chaque agent de la chaîne : quels moteurs le prendraient MAINTENANT (quotas, pauses, santé, familles interdites,
# taille des paquets), dans quel ordre. Aucun appel d'IA.
SCENARIO = [  # (agent, critique, sujet, exclure la famille de, vision)
    ("ARGOS (sources)", False, None, None, False),
    ("THÉMIS (rang des sources)", True, None, None, False),
    ("ARIANE (faits)", False, None, None, False),
    ("ÉCHO (traduction)", True, None, "ARIANE", False),
    ("CADMOS (rédaction)", False, None, None, False),
    ("ÉCHO (accroche)", True, None, "CADMOS", False),
    ("ALÉTHEIA (vérification)", True, None, "CADMOS", False),
    ("LYNCÉE (anomalies)", True, None, "CADMOS", False),
    ("ASCLÉPIOS (bien-être)", True, "sante", "CADMOS", False),
    ("CADMOS (réécriture d'un champ vital démenti)", False, None, None, False),
    ("HÉLIOS (photos)", False, None, None, True),
]


def simuler_aiguillage(quotas=None, cles=()):
    """Renvoie (lignes, bloque). quotas : état des quotas à utiliser (sinon celui du disque) ; cles : variables de clés
    supposées présentes (secrets du dépôt)."""
    import os
    import moteur
    if quotas is not None:
        moteur.charger_quotas = lambda q=quotas: q
    for c in cles:
        os.environ.setdefault(c, "simulation")
    cfg = moteur.charger_config()
    marges, q = cfg["marges"], moteur.charger_quotas()
    familles, lignes, bloque = {}, ["Aiguillage simulé (moteurs qui prendraient chaque agent maintenant, dans l'ordre) :"], False
    for nom, critique, sujet, apres, vision in SCENARIO:
        exclure = (familles[apres],) if apres and familles.get(apres) else ()
        budget = moteur.budget_jetons(sujet, critique, exclure, vision)
        ordre = moteur.trier_par_sante([m for m in cfg["moteurs"] if not m.get("dernier_recours")], q)
        ok, refus = [], []
        for m in ordre:
            s = moteur.etat(q, m["nom"])
            r = moteur.disponible(m, marges, s, sujet, critique, exclure, vision, moteur.estimation_moteur(s, budget))
            if r:
                refus.append(f"{m['nom']} ({r[:60]})")
            else:
                n = len(moteur.echecs_recents(s))
                ok.append(m["nom"] + (" [secours]" if m.get("secours") else "") + (f" [{n} panne(s) récente(s)]" if n else ""))
        cle = nom.split(" ")[0]
        if ok:
            familles.setdefault(cle, next(m.get("famille") for m in ordre if m["nom"] == ok[0].split(" ")[0]))
        if not ok:
            bloque = True
            lignes.append(f"- {nom} : BLOCAGE, aucun moteur (paquets de {budget} jetons) ; écartés : " + "; ".join(refus))
        else:
            alerte = "  ⚠ seulement des moteurs de secours" if all("[secours]" in x for x in ok) else ""
            lignes.append(f"- {nom} : paquets ≤ {budget} jetons → " + ", ".join(ok[:4]) + alerte)
    return lignes, bloque


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    quotas, cles = None, ()
    if "--quotas" in argv:  # état des quotas de la branche travail (git show origin/travail:etat/quotas.json > …)
        i = argv.index("--quotas")
        quotas = json.loads(Path(argv[i + 1]).read_text(encoding="utf-8"))
        argv = argv[:i] + argv[i + 2:]
    if "--cles" in argv:  # clés présentes dans les secrets du dépôt (gh secret list), séparées par des virgules
        i = argv.index("--cles")
        cles = tuple(c for c in argv[i + 1].split(",") if c)
        argv = argv[:i] + argv[i + 2:]
    dossier = argv[0] if argv else RACINE / "etat" / "brouillons"
    texte, bloque = rapport(dossier)
    print(texte)
    lignes, bloque_moteurs = simuler_aiguillage(quotas, cles)
    print("\n" + "\n".join(lignes))
    return 1 if bloque or bloque_moteurs else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
