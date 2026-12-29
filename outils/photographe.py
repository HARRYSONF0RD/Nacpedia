"""HÉLIOS, le Photographe (étape 7) : choisit 3 photos parmi les candidates filtrées par outils/photos.py.

Script d'abord : aperçus téléchargés (640 px), doublons écartés par dHash (entre elles et avec les photos déjà sur le
site). Puis l'agent (modèle vision) note et choisit. Script ensuite : le choix doit désigner 3 candidates différentes,
notées au moins 3, espèce non douteuse, sans texte incrusté ; une légende ne décrit jamais le cadrage. Le Gardien relit ensuite la fiche.
"""
import base64
import re
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "outils"))
from agent import Agent, ErreurAgent  # noqa: E402
import photos  # noqa: E402
import web  # noqa: E402

MAX_IMAGES = 12
NOTE_MIN = 3
CADRAGE = re.compile(r"gros plan|vue (de|du) (côté|dessus|dessous|face)|plan (large|serré)|cadrage|zoom|macro", re.I)
ID = {"type": "string", "minLength": 1}

PHOTOGRAPHE = Agent("photographe", "HÉLIOS", {
    "type": "object", "required": ["notes", "choix", "legendes"], "additionalProperties": False,
    "properties": {
        "notes": {"type": "array", "items": {"type": "object", "required": ["id", "note", "vue", "texte_incruste"],
                  "properties": {"id": ID, "note": {"type": "integer", "minimum": 1, "maximum": 5},
                                 "vue": {"enum": ["entier", "profil", "detail", "groupe", "milieu", "autre"]},
                                 "defauts": {"type": "array", "items": {"type": "string"}},
                                 "texte_incruste": {"type": "boolean"},
                                 "espece_douteuse": {"type": "boolean"}}}},
        "choix": {"type": "object", "required": ["principale", "gauche", "droite"],
                  "properties": {"principale": ID, "gauche": ID, "droite": ID}},
        "legendes": {"type": "object"}}}, max_jetons=3000,
    # Choix refusé par script = réponse renvoyée à HÉLIOS avec les refus, au lieu de perdre la fiche (2026-12-28)
    valider=lambda s, e: verifier_choix(s, {c["id"] for c in e["candidates"]}))


def telecharger(url):
    code, _, entetes, octets = web.requete(url, max_octets=5 * 1024 * 1024)
    if code != 200:
        raise web.ErreurWeb(f"HTTP {code}")
    return octets, (entetes.get("Content-Type") or "image/jpeg").split(";")[0]


def preparer(candidates, empreintes_site=(), lecteur=telecharger):
    """Télécharge les aperçus, calcule les dHash, écarte les doublons. Renvoie (prêtes, écartées)."""
    pretes, ecartees = [], []
    for i, c in enumerate(candidates):
        try:
            octets, type_mime = lecteur(c.get("apercu") or c["url"])
            pretes.append({**c, "id": c.get("id") or f"p{i + 1}", "dhash": photos.dhash(octets),
                           "_image": f"data:{type_mime};base64," + base64.b64encode(octets).decode()})
        except Exception as e:  # noqa: BLE001 — une image illisible est écartée, jamais bloquante
            ecartees.append({**c, "motif": f"aperçu illisible : {str(e)[:80]}"})
    pretes, doublons = photos.sans_doublons(pretes, empreintes_site)
    return pretes[:MAX_IMAGES], ecartees + doublons


def verifier_choix(sortie, ids):
    """Règles par script sur la réponse d'HÉLIOS. Renvoie la liste des refus."""
    refus = []
    notes = {n["id"]: n for n in sortie["notes"]}
    choix = [sortie["choix"][k] for k in ("principale", "gauche", "droite")]
    if len(set(choix)) < 3:
        refus.append("les 3 photos choisies ne sont pas différentes")
    for c in choix:
        if c not in ids:
            refus.append(f"photo choisie inconnue : {c}")
        elif notes.get(c, {}).get("note", 0) < NOTE_MIN:
            refus.append(f"photo {c} notée moins de {NOTE_MIN}")
        elif notes[c].get("espece_douteuse"):
            refus.append(f"photo {c} : espèce douteuse")
        elif notes[c].get("texte_incruste"):  # marque d'appareil, signature, date (Badis badis, 2026-12-29)
            refus.append(f"photo {c} : texte ou marque incrusté dans l'image")
        leg = str((sortie.get("legendes") or {}).get(c) or "")
        if not leg.strip():
            refus.append(f"photo {c} sans légende")
        elif CADRAGE.search(leg):
            refus.append(f"légende de {c} décrit le cadrage : « {leg} »")
    return refus


def choisir(nom, candidates, empreintes_site=(), lecteur=telecharger, **k):
    """Renvoie {"photos": [principale, gauche, droite] avec crédits et légende, "notes", "ecartees"} ou ErreurAgent."""
    pretes, ecartees = preparer(candidates, empreintes_site, lecteur)
    if len(pretes) < 3:
        raise ErreurAgent(f"HÉLIOS : {len(pretes)} photo(s) utilisable(s), il en faut 3 (espèce à remplacer ou à reporter)")
    entree = {"espece": nom, "candidates": [{"id": p["id"], "banque": p["banque"], "auteur": p["auteur"], "licence": p["licence"]}
                                            for p in pretes]}
    r = PHOTOGRAPHE.lancer(entree, images=[(p["id"], p["_image"]) for p in pretes], **k)
    refus = verifier_choix(r["sortie"], {p["id"] for p in pretes})
    if refus:
        raise ErreurAgent("HÉLIOS : " + " ; ".join(refus))
    par_id = {p["id"]: p for p in pretes}
    choisies = []
    for role in ("principale", "gauche", "droite"):
        p = par_id[r["sortie"]["choix"][role]]
        choisies.append({"role": role, "url": p["url"], "lien": p["lien"], "auteur": p["auteur"], "licence": p["licence"],
                         "banque": p["banque"], "dhash": f"{p['dhash']:016x}", "legende": r["sortie"]["legendes"][p["id"]]})
    return {"photos": choisies, "notes": r["sortie"]["notes"], "ecartees": ecartees, "moteur": r["moteur"]}
