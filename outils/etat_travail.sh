#!/usr/bin/env bash
# État du système (etat/ : santé, greffier, verrou, quotas) rangé sur la branche « travail », jamais sur main
# (sinon chaque vérification relancerait la publication du site).
#   bash outils/etat_travail.sh charger                 copie etat/ de la branche travail dans le dossier courant
#   bash outils/etat_travail.sh enregistrer "message"   envoie etat/ sur la branche travail (la crée au besoin)
# Les flux qui l'utilisent partagent le groupe de concurrence « etat-travail » : jamais deux écritures en même temps.
set -euo pipefail
ARBRE="$(mktemp -d)/travail"
ROBOT_NOM="github-actions[bot]"
ROBOT_MEL="41898282+github-actions[bot]@users.noreply.github.com"

ouvrir() {
  if git fetch -q origin travail 2>/dev/null; then
    git worktree add -q --detach "$ARBRE" FETCH_HEAD
  else
    git worktree add -q --orphan -b travail-nouvelle "$ARBRE"
  fi
}

case "${1:-}" in
  charger)
    ouvrir
    mkdir -p etat
    if [ -d "$ARBRE/etat" ]; then cp -r "$ARBRE/etat/." etat/; fi
    git worktree remove --force "$ARBRE"
    echo "État chargé : $(ls etat | wc -l) fichier(s)"
    ;;
  enregistrer)
    [ -d etat ] || { echo "Aucun dossier etat/ : rien à enregistrer"; exit 0; }
    for essai in 1 2 3; do
      ouvrir
      mkdir -p "$ARBRE/etat"
      cp -r etat/. "$ARBRE/etat/"
      git -C "$ARBRE" add -A etat
      if git -C "$ARBRE" diff --cached --quiet; then echo "État inchangé"; git worktree remove --force "$ARBRE"; exit 0; fi
      git -C "$ARBRE" -c user.name="$ROBOT_NOM" -c user.email="$ROBOT_MEL" commit -q -m "${2:-État du système}"
      if git -C "$ARBRE" push -q origin HEAD:refs/heads/travail; then
        git worktree remove --force "$ARBRE"; git branch -D travail-nouvelle 2>/dev/null || true
        echo "État enregistré sur la branche travail"; exit 0
      fi
      git worktree remove --force "$ARBRE"; git branch -D travail-nouvelle 2>/dev/null || true
      sleep $((essai * 5))
    done
    echo "Impossible d'enregistrer l'état après 3 essais" >&2; exit 1
    ;;
  *) sed -n '2,6p' "$0"; exit 2 ;;
esac
