"""Sauvegarde automatique sans IA (0 token) : lancée par Claude Code avant chaque /compact et en fin de session.
Écrit dans notes/sauvegarde-auto.md l'heure, le dernier commit et la liste des fichiers modifiés non publiés."""
import subprocess
from datetime import datetime
from pathlib import Path

R = Path(__file__).resolve().parent.parent


def git(*a):
    return subprocess.run(["git", *a], cwd=R, capture_output=True, text=True, encoding="utf-8", errors="replace").stdout.strip()


etat = git("status", "--short") or "(aucun fichier modifié : tout est publié)"
texte = (f"# Sauvegarde automatique (hook, 0 token)\n\nÉcrite le {datetime.now():%Y-%m-%d %H:%M}. "
         f"À lire si une session a été coupée : ces fichiers ne sont pas encore publiés.\n\n"
         f"Dernier commit : `{git('log', '-1', '--format=%h %s')}`\n\n```\n{etat}\n```\n")
(R / "notes" / "sauvegarde-auto.md").write_text(texte, encoding="utf-8")
