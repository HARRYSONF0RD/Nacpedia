#!/bin/bash
# Sauvegarde automatique du travail en cours, sans toucher à la branche ni à l'index :
# instantané de tous les fichiers (suivis et nouveaux, hors .gitignore) rangé dans
# refs/sauvegardes/auto, avec historique. Ne pousse rien.
# Copié de l'outil du projet « gp car » le 2026-12-28, avec deux ajouts pour Nacpedia :
# - en boucle, la copie sur le disque E: est aussi lancée (notes/ est hors de git, donc absent des instantanés) ;
# - en boucle, une sauvegarde ratée n'arrête pas les suivantes.
#
# Usage :
#   outils/sauvegarde.sh            une sauvegarde maintenant
#   outils/sauvegarde.sh boucle 10  une sauvegarde toutes les 10 minutes (Ctrl+C pour arrêter)
# Lister   : git log --oneline refs/sauvegardes/auto
# Récupérer un fichier : git show refs/sauvegardes/auto:chemin/du/fichier > fichier
# Tout restaurer dans un dossier : git worktree add ../reprise refs/sauvegardes/auto
set -e
cd "$(dirname "$0")/.."

sauver() {
	local tmp
	tmp=$(mktemp)
	cp "$(git rev-parse --git-path index)" "$tmp"
	GIT_INDEX_FILE="$tmp" git add -A
	local tree
	tree=$(GIT_INDEX_FILE="$tmp" git write-tree)
	rm -f "$tmp"
	local prev
	prev=$(git rev-parse -q --verify refs/sauvegardes/auto || true)
	if [ -n "$prev" ] && [ "$(git rev-parse "$prev^{tree}")" = "$tree" ]; then
		echo "$(date +%H:%M) rien de nouveau"
		return
	fi
	local parents="-p HEAD"
	[ -n "$prev" ] && parents="-p $prev -p HEAD"
	local commit
	commit=$(git commit-tree "$tree" $parents -m "Sauvegarde auto $(date '+%Y-%m-%d %H:%M')")
	git update-ref refs/sauvegardes/auto "$commit"
	echo "$(date +%H:%M) sauvegarde ${commit:0:8}"
}

if [ "$1" = "boucle" ]; then
	minutes=${2:-10}
	while true; do
		bash outils/sauvegarde.sh || echo "$(date +%H:%M) échec, nouvel essai au prochain tour"
		powershell.exe -NoProfile -ExecutionPolicy Bypass -File outils/sauvegarde_disque.ps1 || true
		sleep $((minutes * 60))
	done
else
	sauver
fi
