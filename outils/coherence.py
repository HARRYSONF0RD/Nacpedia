"""Session de cohérence des propos (décision du fondateur du 2026-12-13) : éviter que le site se contredise.

Chaque semaine (samedi, après le conseil) :
  1. Script sans IA : repère les contradictions possibles
     - entre fiches d'un même genre : fourchettes de température ou de pH sans aucun recouvrement ;
     - dans une fiche : « débutant / facile » dans le texte alors que la difficulté est élevée (ou l'inverse) ;
     - entre les pages qui expliquent le site (fonctionnement.html, index.html) et les règles en vigueur (regles/).
  2. LYNCÉE (Détecteur) examine au plus EXAMENS_PAR_NUIT cas, en citant mot pour mot les passages en cause (citation
     revérifiée par script) : contradiction réelle ou non, et ce qu'il faut revoir.
  3. Les contradictions confirmées vont au registre public etat/coherence.json (« a_revoir ») et deviennent l'idée de
     la semaine de LYNCÉE dans la boîte de PHÉMÉ (correction votée puis planifiée : fiche relancée ou texte corrigé
     par la chaîne du code). Un cas déjà examiné n'est réexaminé qu'après REEXAMEN_JOURS jours.
"""
import hashlib
import json
import re
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import validateur  # noqa: E402

RACINE = Path(__file__).resolve().parent.parent
REGISTRE = "etat/coherence.json"
EXAMENS_PAR_NUIT = 6
REEXAMEN_JOURS = 56
PAGES_SITE = ("site/fonctionnement.html", "site/index.html")
FACILE = re.compile(r"\b(d[ée]butants?|facile|sans difficult[ée]|robuste)\b", re.I)
DIFFICILE = re.compile(r"\b(expert|confirm[ée]|exigeant|difficile|d[ée]licat)\b", re.I)


def _plage(texte):
    n = validateur._nombres(texte)
    return (min(n), max(n)) if n else None


def _texte(fiche):
    return " ".join(str(fiche.get(c) or "") for c in ("accroche", "description", "comportement", "amenagement"))


def _cle(*morceaux):
    return hashlib.sha256("|".join(morceaux).encode("utf-8")).hexdigest()[:16]


def candidats(racine=RACINE, fiches=None):
    """Contradictions possibles, trouvées par script. [{"cle", "type", "fiches", "extraits", "question"}]."""
    fiches = list(fiches if fiches is not None else validateur.toutes_les_fiches())
    sortie, par_genre = [], {}
    for fichier, chemin, f in fiches:
        if not isinstance(f, dict):
            continue
        nom = f.get("nomScientifique") or Path(chemin).stem
        par_genre.setdefault((fichier, f.get("genre")), []).append((nom, f))
        niveau = str(f.get("niveauDifficulte") or "")
        texte = _texte(f)
        if FACILE.search(texte) and DIFFICILE.search(niveau) or DIFFICILE.search(texte) and FACILE.search(niveau):
            sortie.append({"cle": _cle("niveau", nom), "type": "dans une fiche", "fiches": [nom],
                           "extraits": {nom: {"niveauDifficulte": niveau, "texte": texte[:1200]}},
                           "question": "Le texte et le niveau de difficulté se contredisent-ils ?"})
    for (fichier, genre), membres in par_genre.items():
        if not genre or len(membres) < 2:
            continue
        for champ in ("temperature", "pH"):
            plages = [(nom, (f.get("parametresEau") or {}).get(champ)) for nom, f in membres]
            plages = [(nom, v, _plage(v)) for nom, v in plages if _plage(v)]
            for i, (n1, v1, p1) in enumerate(plages):
                for n2, v2, p2 in plages[i + 1:]:
                    if p1[1] < p2[0] or p2[1] < p1[0]:
                        sortie.append({"cle": _cle(champ, *sorted((n1, n2))), "type": "entre fiches du même genre",
                                       "fiches": [n1, n2], "extraits": {n1: {champ: v1}, n2: {champ: v2}},
                                       "question": f"Ces deux espèces du genre {genre} ont des valeurs de {champ} sans "
                                                   "aucun recouvrement : est-ce plausible, ou l'une des fiches se trompe-t-elle ?"})
    regles = "\n".join((Path(racine) / "regles" / n).read_text(encoding="utf-8")[:6000]
                       for n in ("regles-or.md",) if (Path(racine) / "regles" / n).exists())
    for page in PAGES_SITE:
        f = Path(racine) / page
        if f.exists() and regles:
            texte = re.sub(r"<[^>]+>", " ", f.read_text(encoding="utf-8"))
            texte = re.sub(r"\s+", " ", texte)
            sortie.append({"cle": _cle("page", page, hashlib.sha256((texte + regles).encode()).hexdigest()),
                           "type": "page du site / règles", "fiches": [page],
                           "extraits": {page: texte[:8000], "regles/regles-or.md": regles},
                           "question": "Cette page décrit-elle une règle autrement que les règles en vigueur ?"})
    return sortie


SCHEMA = {"type": "object", "required": ["contradiction", "raison"], "additionalProperties": False, "properties": {
    "contradiction": {"type": "boolean"},
    "raison": {"type": "string", "minLength": 10, "maxLength": 600},
    "citations": {"type": "array", "maxItems": 4, "items": {"type": "string", "minLength": 3, "maxLength": 300}},
    "a_revoir": {"type": "string", "maxLength": 200}}}
CONSIGNE = """COHÉRENCE DES PROPOS. Tu reçois un cas repéré par un script : deux fiches, une fiche, ou une page du site et les
règles en vigueur. Dis si c'est une VRAIE contradiction (`contradiction`), pourquoi (`raison`), et ce qu'il faut revoir
(`a_revoir` : la fiche ou la page, et le champ). Pour une contradiction, recopie dans `citations` les passages exacts en
cause (quelques mots, caractère pour caractère) : un script les cherche dans les extraits, une citation introuvable
annule ton avis. Deux espèces différentes peuvent avoir des besoins différents : ne signale que ce qui est
incompatible ou faux. Une règle décrite de façon simplifiée mais juste n'est pas une contradiction."""


def _norm(t):
    return re.sub(r"\s+", " ", str(t)).strip().lower()


def examiner(cas, demander=None, racine=RACINE, maximum=EXAMENS_PAR_NUIT, aujourd_hui=None):
    """LYNCÉE examine les cas pas encore vus (ou vus il y a plus de REEXAMEN_JOURS jours). Met à jour le registre."""
    from agent import Agent, ErreurAgent
    jour = aujourd_hui or date.today()
    chemin = Path(racine) / REGISTRE
    try:
        reg = json.loads(chemin.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        reg = {"_lisez_moi": "Contradictions du site (outils/coherence.py) : examinées par LYNCÉE, confirmées par citation.",
               "examines": {}, "a_revoir": []}
    limite = (jour - timedelta(days=REEXAMEN_JOURS)).isoformat()
    a_voir = [c for c in cas if reg["examines"].get(c["cle"], "") < limite][:maximum]
    bilan = {"examines": 0, "confirmes": [], "ecartes": 0}
    for c in a_voir:
        k = {"racine": racine, **({"demander": demander} if demander else {})}
        try:
            v = Agent("detecteur", "LYNCÉE", SCHEMA, consigne=CONSIGNE, critique=True).lancer(
                {"type": c["type"], "question": c["question"], "extraits": c["extraits"]}, **k)["sortie"]
        except ErreurAgent:
            continue
        reg["examines"][c["cle"]] = jour.isoformat()
        bilan["examines"] += 1
        tout = _norm(json.dumps(c["extraits"], ensure_ascii=False))
        cite = v.get("citations") or []
        if v["contradiction"] and cite and all(_norm(x) in tout for x in cite):
            entree = {"cle": c["cle"], "type": c["type"], "fiches": c["fiches"], "raison": v["raison"],
                      "a_revoir": v.get("a_revoir") or ", ".join(c["fiches"]), "citations": cite, "date": jour.isoformat()}
            reg["a_revoir"] = [x for x in reg["a_revoir"] if x["cle"] != c["cle"]] + [entree]
            bilan["confirmes"].append(entree)
        else:
            bilan["ecartes"] += 1
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(json.dumps(reg, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return bilan


def deposer_idee(bilan, racine=RACINE, jour=None):
    """Contradictions confirmées -> idée de la semaine de LYNCÉE (Détecteur) chez PHÉMÉ, pour correction votée."""
    if not bilan["confirmes"]:
        return None
    import pheme
    liste = " ; ".join(f"{x['a_revoir']} ({x['raison'][:120]})" for x in bilan["confirmes"][:5])
    r = pheme.deposer("Détecteur", {"type": "correction",
                                    "titre": f"Corriger {len(bilan['confirmes'])} contradiction(s) du site",
                                    "but": f"La session de cohérence a confirmé, citations à l'appui : {liste}. "
                                           "Relancer les fiches en cause ou corriger les textes (registre de cohérence)."[:pheme.TEXTE_MAX]},
                      racine=racine, jour=jour)
    return r.get("etat")
