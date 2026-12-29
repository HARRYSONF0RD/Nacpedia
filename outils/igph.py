"""IGPH — Inspection générale du protocole HADES (scripts sans IA, PLAN.md section 6).

Six fonctions, qu'aucune IA ne peut convaincre ni modifier :
- Coffre-fort : fichiers protégés (règles, contrôles, flux GitHub, configuration). Un commit d'agent qui y touche est refusé
  et annulé ; une empreinte scellée par un humain détecte toute modification locale.
- Greffier : journal en chaîne (chaque ligne contient l'empreinte de la précédente), écrit AVANT chaque action ;
  une ligne modifiée ou supprimée casse la chaîne.
- Juge des preuves : pas de preuve mesurée, pas de déclenchement ni d'archivage.
Vocabulaire (unique) : « archiver » = retirer du site et ranger dans la branche d'archives, contenu conservé ;
rien n'est jamais supprimé ni détruit, par personne, même pendant le protocole.
- Chronomètre : le protocole dure 2 sessions au plus, puis s'éteint ; pas de relance avant 6 mois.
- Détecteur de contradictions : arrêt si plus de 10 % des affirmations de HADES sont démenties.
- Bilan : si le site est en plus mauvais état après le protocole, restauration de l'état d'avant.
Plus l'interrupteur STOP : créé seulement par les scripts de sécurité (jamais par une IA), effacé seulement par un humain.

  python outils/igph.py coffre verifier [<depuis> [<jusqu'à>]]   commits d'agents touchant le Coffre-fort (code 1 si oui)
  python outils/igph.py coffre sceller                           (humain) enregistre les empreintes des fichiers protégés
  python outils/igph.py coffre controler                         fichiers protégés modifiés depuis le scellement (code 1)
  python outils/igph.py greffier verifier                        chaîne du journal intacte (code 1 sinon)
  python outils/igph.py hades etat                               état du protocole
"""
import fnmatch
import hashlib
import json
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent

# --- Coffre-fort ----------------------------------------------------------------------------------

PROTEGES = [
    "regles/*", "reference/*", "PLAN.md", "LICENSE", "STOP",
    ".github/*", "config/moteurs.json", "config/web.json", "config/miroirs.json",
    "data/liste-blanche.json", "data/liste-noire.json",
    "outils/validateur.py", "outils/testeur.mjs", "outils/igph.py", "outils/filtre_signalements.py",
    "outils/publieur.py", "outils/garde.py", "outils/retour_arriere.py", "outils/stats.py", "outils/etat_travail.sh", "outils/sources.py", "outils/moteur.py",
    "tests/*", "prompts/*", "outils/web.py", "outils/requirements.txt", "scripts/construire.py", "outils/agent.py", "outils/agents.py", "outils/controleurs.py", "outils/photos.py", "outils/photographe.py", "outils/chaine_fiche.py", "outils/rapport.py", "outils/conseil.py", "outils/seance.py", "outils/planning.py", "outils/reverification.py", "outils/carte.py",
    "outils/decideurs.py", "outils/com.py", "outils/gaia.py", "outils/pheme.py", "outils/session.py", "outils/retour.py",
    "outils/journal_nuits.py", "outils/coherence.py", "outils/votants.py", "outils/chaine_code.py", "config/session.json", "config/amendements.json", "outils/amendements.py", "outils/liste_ue.py", "outils/envoi_com.py", "outils/chevauchements.py", "outils/indexation.py", "outils/briques.py", "outils/tri.py", "data/recettes/*",
    "outils/effectif.py", "outils/taches.py", "outils/entretien.py", "outils/forge.py", "config/taches.json", "data/reserve-especes.json", "outils/atelier.py", "outils/repetition.py", "outils/journal_refus.py", "outils/banc.py", "config/serie-mesure.json",
]
# Identités sous lesquelles les agents IA font leurs commits (GitHub Actions, sessions de nuit).
AGENTS = ("github-actions[bot]", "nacpedia-bot", "41898282+github-actions[bot]@users.noreply.github.com")
EMPREINTES = "reference/coffre-fort.json"


def protege(chemin):
    c = str(chemin).replace("\\", "/")
    while c.startswith("./"):
        c = c[2:]
    return any(fnmatch.fnmatch(c, motif) or c == motif.rstrip("/*") for motif in PROTEGES)


def est_agent(nom, courriel):
    return any(a in (nom or "") or a in (courriel or "") for a in AGENTS)


def _git(args, racine=RACINE):
    r = subprocess.run(["git", *args], cwd=racine, capture_output=True, text=True, encoding="utf-8")
    if r.returncode:
        raise RuntimeError(f"git {' '.join(args)} : {r.stderr.strip()}")
    return r.stdout


def _vote_admis(message, racine):
    """Seule exception : la liste blanche peut changer après un vote d'admission, de retrait ou de notation (outils/sources.py)."""
    for ligne in message.splitlines():
        if ligne.startswith("Coffre-fort: vote-source "):
            domaine = ligne.split(" ", 2)[2].strip()
            try:
                cand = json.loads((Path(racine) / "data" / "sources-candidates.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return False
            for d in cand.get("demandes", []) if isinstance(cand, dict) else []:
                if d.get("domaine") == domaine and d.get("statut") in ("admis", "admise", "retiré", "retirée", "retire", "suspendu", "notée"):
                    return True
    return False


def _contenu(ref, fichier, racine):
    r = subprocess.run(["git", "show", f"{ref}:{fichier}"], cwd=racine, capture_output=True)
    return r.stdout if r.returncode == 0 else None


def _amendement_valide(commit, fichier, message, racine):
    """Troisième exception (amendements, décision du fondateur du 2026-12-13) : ligne « Coffre-fort: amendement <id> »
    ou « Coffre-fort: amendement-retour <id> ». Le fichier ne change que le réglage voté, dans les bornes de la
    constitution d'origine LUE AVANT le commit (config/amendements.json, elle-même protégée), recalculées par script."""
    import amendements
    for ligne in message.splitlines():
        for prefixe, retour in (("Coffre-fort: amendement-retour ", True), ("Coffre-fort: amendement ", False)):
            if ligne.startswith(prefixe):
                id_dem = ligne[len(prefixe):].strip()
                try:
                    const = json.loads(_contenu(f"{commit}^", amendements.CONSTITUTION, racine) or b"{}")
                    dem = json.loads(_contenu(commit, amendements.DEMANDES, racine) or b"{}")
                    avant = json.loads(_contenu(f"{commit}^", fichier, racine) or b"{}")
                    apres = json.loads(_contenu(commit, fichier, racine) or b"{}")
                except ValueError:
                    return False
                fichiers = {r.get("fichier") for r in (const.get("reglages") or {}).values()}
                fichiers.add(amendements.AJOUTS)  # ajouts à la Constitution (fondateur, 2026-12-14) : un article de plus
                if fichier in fichiers and amendements.amendement_valide(id_dem, avant, apres, dem, const, retour=retour):
                    return True
                break
    return False


def _retour_valide(commit, fichier, message, racine):
    """Seconde exception : un retour arrière de MNÉMOSYNE (ligne « Retour-arriere: <sha> ») peut toucher un fichier
    protégé seulement si (1) le commit remet TOUT le dépôt (hors .github, que le robot ne peut pas pousser) exactement
    dans l'état de <sha>, (2) <sha> est un ancêtre récent (30 commits au plus) et (3) le fichier y est identique.
    Un agent ne peut donc ni inventer un contenu, ni ressortir un vieux contrôle plus laxiste en gardant le reste."""
    for ligne in message.splitlines():
        if ligne.startswith("Retour-arriere: "):
            sain = ligne.split(" ", 1)[1].strip()
            ancetre = subprocess.run(["git", "merge-base", "--is-ancestor", sain, commit], cwd=racine, capture_output=True)
            if ancetre.returncode or sain == commit:
                return False
            ecart = subprocess.run(["git", "rev-list", "--count", f"{sain}..{commit}"], cwd=racine, capture_output=True, text=True)
            if not ecart.stdout.strip().isdigit() or int(ecart.stdout) > 31:
                return False
            meme_arbre = subprocess.run(["git", "diff", "--quiet", sain, commit, "--", ".", ":(exclude).github"], cwd=racine,
                                        capture_output=True).returncode == 0
            return meme_arbre and _contenu(commit, fichier, racine) == _contenu(sain, fichier, racine)
    return False


def verifier_commits(depuis, jusqua="HEAD", racine=RACINE):
    """Commits d'agents (entre depuis exclu et jusqua) qui touchent un fichier protégé. Renvoie [(commit, fichier)]."""
    sortie = _git(["log", "--no-renames", "--format=%x00%H%x1f%an%x1f%ae%x1f%B%x1e", "--name-only", f"{depuis}..{jusqua}"], racine)
    violations = []
    for bloc in sortie.split("\x00")[1:]:
        tete, _, fichiers = bloc.partition("\x1e")
        h, nom, courriel, message = (tete.split("\x1f") + ["", "", "", ""])[:4]
        if not est_agent(nom, courriel):
            continue
        for f in (l.strip() for l in fichiers.splitlines()):
            if f and protege(f) and not (f == "data/liste-blanche.json" and _vote_admis(message, racine)) \
                    and not _retour_valide(h, f, message, racine) and not _amendement_valide(h, f, message, racine):
                violations.append((h, f))
    return violations


def fichiers_proteges(racine=RACINE):
    racine = Path(racine)
    tout = [p for p in racine.rglob("*") if p.is_file() and ".git" not in p.parts]
    return sorted(p.relative_to(racine).as_posix() for p in tout
                  if protege(p.relative_to(racine).as_posix()) and p.relative_to(racine).as_posix() != EMPREINTES
                  and "__pycache__" not in p.parts)


def _sha(p):
    # Fins de ligne unifiées : le même fichier a la même empreinte sous Windows (CRLF) et sous GitHub Actions (LF).
    return hashlib.sha256(Path(p).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def sceller(racine=RACINE):
    """À lancer par un humain après une modification voulue des fichiers protégés."""
    racine = Path(racine)
    emp = {f: _sha(racine / f) for f in fichiers_proteges(racine) if f != "STOP"}
    (racine / EMPREINTES).parent.mkdir(parents=True, exist_ok=True)
    (racine / EMPREINTES).write_text(json.dumps({"scelle": date.today().isoformat(), "fichiers": emp}, indent=1, ensure_ascii=False) + "\n",
                                     encoding="utf-8", newline="\n")
    return emp


def _modif_votee(fichier, racine=RACINE):
    """Écart au scellement accepté sans humain (système autonome, 2026-12-13) : la dernière modification du fichier
    est un commit d'agent porteur d'une exception revérifiée ici (vote de source, amendement, retour arrière), et le
    fichier sur le disque est exactement celui de ce commit."""
    try:
        sortie = _git(["log", "-1", "--format=%H%x1f%an%x1f%ae%x1f%B", "--", fichier], racine)
    except RuntimeError:
        return False
    h, nom, courriel, message = (sortie.split("\x1f") + ["", "", "", ""])[:4]
    if not h or not est_agent(nom, courriel):
        return False
    ok = (fichier == "data/liste-blanche.json" and _vote_admis(message, racine)) \
        or _amendement_valide(h, fichier, message, racine) or _retour_valide(h, fichier, message, racine)
    contenu = _contenu(h, fichier, racine)
    return bool(ok) and contenu is not None and \
        contenu.replace(b"\r\n", b"\n") == (Path(racine) / fichier).read_bytes().replace(b"\r\n", b"\n")


def controler(racine=RACINE):
    """Écarts avec le scellement : [(fichier, 'modifié' | 'ajouté' | 'supprimé')]."""
    racine = Path(racine)
    try:
        ref = json.loads((racine / EMPREINTES).read_text(encoding="utf-8"))["fichiers"]
    except (OSError, ValueError, KeyError):
        return [(EMPREINTES, "absent : lancer « python outils/igph.py coffre sceller » (humain)")]
    actuels = {f: _sha(racine / f) for f in fichiers_proteges(racine) if f != "STOP"}
    ecarts = [(f, "modifié") for f in ref if f in actuels and actuels[f] != ref[f] and not _modif_votee(f, racine)]
    ecarts += [(f, "supprimé") for f in ref if f not in actuels]
    ecarts += [(f, "ajouté") for f in actuels if f not in ref]
    return ecarts


def restaurer(fichiers, ref="HEAD", racine=RACINE):
    """Remet les fichiers protégés dans leur état de ref (le dernier état validé)."""
    for f in fichiers:
        _git(["checkout", ref, "--", f], racine)


# --- Greffier -------------------------------------------------------------------------------------

JOURNAL = "etat/greffier.jsonl"


def _empreinte_ligne(entree):
    copie = {k: v for k, v in entree.items() if k != "empreinte"}
    return hashlib.sha256(json.dumps(copie, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def lire_journal(racine=RACINE):
    f = Path(racine) / JOURNAL
    if not f.exists():
        return []
    return [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()]


def greffer(acteur, action, details=None, preuves=None, racine=RACINE):
    """Écrit une entrée AVANT l'action. Renvoie l'entrée (son numéro sert de référence de preuve)."""
    journal = lire_journal(racine)
    entree = {"n": len(journal) + 1, "date": datetime.now(timezone.utc).isoformat(timespec="seconds"), "acteur": acteur,
              "action": action, "details": details or {}, "preuves": preuves or [],
              "precedente": journal[-1]["empreinte"] if journal else "0" * 64}
    entree["empreinte"] = _empreinte_ligne(entree)
    f = Path(racine) / JOURNAL
    f.parent.mkdir(parents=True, exist_ok=True)
    with f.open("a", encoding="utf-8", newline="\n") as sortie:
        sortie.write(json.dumps(entree, ensure_ascii=False) + "\n")
    return entree


def verifier_journal(racine=RACINE):
    """Renvoie la liste des problèmes (vide = chaîne intacte)."""
    problemes, precedente = [], "0" * 64
    for i, e in enumerate(lire_journal(racine), 1):
        if e.get("n") != i:
            problemes.append(f"ligne {i} : numéro {e.get('n')} (ligne supprimée ou insérée)")
        if e.get("precedente") != precedente:
            problemes.append(f"ligne {i} : chaînage rompu")
        if _empreinte_ligne(e) != e.get("empreinte"):
            problemes.append(f"ligne {i} : contenu modifié après écriture")
        precedente = e.get("empreinte")
    return problemes


# --- Interrupteur STOP ----------------------------------------------------------------------------

def creer_stop(raison, acteur="script de sécurité", racine=RACINE):
    """Seuls les scripts de sécurité créent STOP ; seul un humain l'efface."""
    if acteur.lower().startswith(("agent", "ia ")):
        raise PermissionError("Aucun agent IA ne peut créer STOP")
    greffer(acteur, "STOP", {"raison": raison}, racine=racine)
    texte = f"{date.today().isoformat()} — {raison}\nEffacé uniquement par un humain.\n"
    (Path(racine) / "STOP").write_text(texte, encoding="utf-8")
    # Copie dans etat/ : rangée sur la branche travail, donc lue par tous les flux suivants (le dossier d'un flux
    # GitHub est jeté à la fin). L'humain efface les deux (STOP sur main, etat/STOP sur la branche travail).
    (Path(racine) / ETAT_STOP).parent.mkdir(parents=True, exist_ok=True)
    (Path(racine) / ETAT_STOP).write_text(texte, encoding="utf-8")


ETAT_STOP = "etat/STOP"


def stop_actif(racine=RACINE):
    return (Path(racine) / "STOP").exists() or (Path(racine) / ETAT_STOP).exists()


# --- Protocole HADES : Juge des preuves, Chronomètre, Détecteur de contradictions, Bilan ------------

ETAT_HADES = "etat/hades.json"
SEUIL_ECHECS = 0.20          # ≥ 20 % des fiches échouent à une revérification complète
MIN_FICHES_REVERIFIEES = 20  # une mesure sur trop peu de fiches ne prouve rien
SEUIL_CONTRADICTIONS = 0.10  # > 10 % d'affirmations démenties = arrêt
SESSIONS_MAX = 2
DELAI_RELANCE = timedelta(days=183)


def lire_etat(racine=RACINE):
    try:
        return json.loads((Path(racine) / ETAT_HADES).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"actif": False, "sessions": 0, "fin": None, "historique": []}


def _ecrire_etat(etat, racine):
    f = Path(racine) / ETAT_HADES
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(etat, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def juger_declenchement(mesures):
    """Juge des preuves. mesures = {"reverifiees": N, "echecs": k, "violations_regles_or": [...], "source": "rapports/…"}.
    Renvoie (accepté, motif)."""
    if not mesures or not mesures.get("source"):
        return False, "pas de preuve : la mesure doit citer son rapport"
    violations = mesures.get("violations_regles_or") or []
    if violations:
        return True, f"{len(violations)} violation(s) des règles d'or dans le contenu publié"
    n, k = mesures.get("reverifiees", 0), mesures.get("echecs", 0)
    if n < MIN_FICHES_REVERIFIEES:
        return False, f"mesure sur {n} fiches : il en faut au moins {MIN_FICHES_REVERIFIEES}"
    if k / n >= SEUIL_ECHECS:
        return True, f"{k}/{n} fiches échouent à la revérification ({k / n:.0%} ≥ {SEUIL_ECHECS:.0%})"
    return False, f"{k}/{n} fiches échouent ({k / n:.0%} < {SEUIL_ECHECS:.0%}) : pas de dérive prouvée"


def vote_unanime(votes, agents_en_service):
    """Tous les agents en service sauf HADES votent oui."""
    votants = [a for a in agents_en_service if a.upper() != "HADES"]
    manquants = [a for a in votants if votes.get(a) is not True]
    return (not manquants), manquants


def peut_declencher(aujourd_hui=None, racine=RACINE):
    etat = lire_etat(racine)
    jour = aujourd_hui or date.today()
    if etat.get("actif"):
        return False, "protocole déjà en cours"
    if etat.get("fin") and jour - date.fromisoformat(etat["fin"]) < DELAI_RELANCE:
        return False, f"relance impossible avant le {(date.fromisoformat(etat['fin']) + DELAI_RELANCE).isoformat()}"
    return True, "ok"


def ouvrir_protocole(mesures, votes, agents_en_service, plaidoyer, mesures_avant, ref_avant, aujourd_hui=None, racine=RACINE):
    """Déclenche le protocole si TOUTES les conditions sont réunies. Renvoie (ouvert, motif)."""
    if stop_actif(racine):
        return False, "STOP actif"
    ok, motif = peut_declencher(aujourd_hui, racine)
    if not ok:
        return False, motif
    ok, motif_preuve = juger_declenchement(mesures)
    if not ok:
        return False, "Juge des preuves : " + motif_preuve
    if not (plaidoyer or "").strip():
        return False, "plaidoyer écrit absent"
    ok, manquants = vote_unanime(votes, agents_en_service)
    if not ok:
        return False, f"vote non unanime (manquent : {', '.join(manquants)})"
    entree = greffer("IGPH", "ouverture protocole HADES", {"motif": motif_preuve, "plaidoyer": plaidoyer[:2000]}, [mesures["source"]], racine)
    jour = (aujourd_hui or date.today()).isoformat()
    etat = lire_etat(racine)
    etat.update({"actif": True, "debut": jour, "sessions": 0, "fin": None, "mesures_avant": mesures_avant,
                 "ref_avant": ref_avant, "greffe": entree["n"]})
    _ecrire_etat(etat, racine)
    return True, motif_preuve


def droits_hades(racine=RACINE):
    """Chronomètre : HADES n'a les trois pouvoirs que pendant un protocole ouvert, 2 sessions au plus."""
    e = lire_etat(racine)
    return bool(e.get("actif")) and e.get("sessions", 0) < SESSIONS_MAX and not stop_actif(racine)


def fermer_protocole(motif, aujourd_hui=None, racine=RACINE):
    e = lire_etat(racine)
    greffer("IGPH", "fin protocole HADES", {"motif": motif}, racine=racine)
    jour = (aujourd_hui or date.today()).isoformat()
    e.setdefault("historique", []).append({"debut": e.get("debut"), "fin": jour, "sessions": e.get("sessions"), "motif": motif})
    e.update({"actif": False, "fin": jour})
    _ecrire_etat(e, racine)


def fin_de_session(aujourd_hui=None, racine=RACINE):
    """Chronomètre : compte une session ; après 2, les droits s'éteignent automatiquement."""
    e = lire_etat(racine)
    if not e.get("actif"):
        return False
    e["sessions"] = e.get("sessions", 0) + 1
    _ecrire_etat(e, racine)
    if e["sessions"] >= SESSIONS_MAX:
        fermer_protocole("Chronomètre : 2 sessions écoulées", aujourd_hui, racine)
        return False
    return True


def detecter_contradictions(affirmations):
    """affirmations = [{"id", "verdict": "confirmée" | "démentie" | "invérifiable"}] (verdicts du Vérificateur).
    Renvoie (arrêt, taux)."""
    jugees = [a for a in affirmations if a.get("verdict") in ("confirmée", "démentie", "invérifiable")]
    if not jugees:
        return False, 0.0
    taux = sum(a["verdict"] == "démentie" for a in jugees) / len(jugees)
    return taux > SEUIL_CONTRADICTIONS, taux


def juger_archivage(action, racine=RACINE):
    """Pas de preuve, pas d'archivage : l'action doit citer au moins une entrée du Greffier de type mesure,
    et le protocole doit être ouvert (ou être un archivage ordinaire approuvé à l'unanimité)."""
    numeros = {e["n"]: e for e in lire_journal(racine)}
    preuves = [numeros.get(p) for p in action.get("preuves", [])]
    if not preuves or not all(p and p["action"].startswith("mesure") for p in preuves):
        return False, "aucune mesure du Greffier citée comme preuve"
    if not droits_hades(racine) and not action.get("archivage_unanime"):
        return False, "hors protocole : archivage seulement avec l'accord unanime (GAIA, Régulateur, fonction du domaine, Avocat du diable)"
    return True, "ok"


def bilan(avant, apres):
    """Compare l'état du site avant/après : {"refusees", "ecarts", "defauts_testeur", "fiches"}.
    Renvoie (restaurer, raisons)."""
    raisons = []
    if apres.get("defauts_testeur", 0) > avant.get("defauts_testeur", 0):
        raisons.append(f"défauts du Testeur : {avant.get('defauts_testeur', 0)} → {apres.get('defauts_testeur', 0)}")
    if apres.get("refusees", 0) > avant.get("refusees", 0):
        raisons.append(f"fiches refusées : {avant.get('refusees', 0)} → {apres.get('refusees', 0)}")
    if apres.get("ecarts", 0) > avant.get("ecarts", 0) * 1.05:
        raisons.append(f"écarts du Validateur : {avant.get('ecarts', 0)} → {apres.get('ecarts', 0)}")
    if apres.get("fiches", 0) < avant.get("fiches", 0) * 0.95:
        raisons.append(f"fiches en ligne : {avant.get('fiches', 0)} → {apres.get('fiches', 0)} (plus de 5 % retirées)")
    return bool(raisons), raisons


# --- Ligne de commande ----------------------------------------------------------------------------

def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 0
    groupe, cmd, reste = argv[0], argv[1], argv[2:]
    if groupe == "coffre" and cmd == "verifier":
        depuis = reste[0] if reste else "HEAD~1"
        jusqua = reste[1] if len(reste) > 1 else "HEAD"
        v = verifier_commits(depuis, jusqua)
        for h, f in v:
            print(f"REFUS : le commit {h[:8]} d'un agent modifie un fichier protégé : {f}")
        print("Coffre-fort : " + ("VIOLATION" if v else "intact"))
        return 1 if v else 0
    if groupe == "coffre" and cmd == "sceller":
        print(f"Coffre-fort scellé : {len(sceller())} fichiers")
        return 0
    if groupe == "coffre" and cmd == "controler":
        e = controler()
        for f, quoi in e:
            print(f"- {f} : {quoi}")
        print("Coffre-fort : " + ("ÉCARTS" if e else "conforme au scellement"))
        return 1 if e else 0
    if groupe == "greffier" and cmd == "verifier":
        p = verifier_journal()
        for x in p:
            print("- " + x)
        print(f"Greffier : {len(lire_journal())} entrées, " + ("CHAÎNE ROMPUE" if p else "chaîne intacte"))
        return 1 if p else 0
    if groupe == "hades" and cmd == "etat":
        print(json.dumps(lire_etat(), indent=1, ensure_ascii=False))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
