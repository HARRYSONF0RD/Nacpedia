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

# Copie de secours sur un autre disque (E:), demande du fondateur 2026-12-15 : lancée détachée (le hook ne bloque pas) ;
# le script lui-même ne copie qu'une fois toutes les 10 minutes. Voir outils/sauvegarde_disque.ps1.
try:
    subprocess.Popen(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-ExecutionPolicy", "Bypass",
                      "-File", str(R / "outils" / "sauvegarde_disque.ps1")],
                     cwd=R, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0)
                     | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
except OSError:
    pass
