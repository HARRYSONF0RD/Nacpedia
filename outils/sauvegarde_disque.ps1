# Copie de secours de Nacpedia sur un AUTRE disque physique (demande du fondateur, 2026-12-15).
# Projet : D:\ (Samsung HD103UJ, disque 1) -> copie : E:\ (Hitachi 2 To, disque 2).
# Lancée en arrière-plan par outils/sauvegarde_auto.py (hooks Claude Code : début de session, fin de réponse,
# fin de session, avant /compact), au plus une fois toutes les 10 minutes (-Force pour forcer).
# Rien n'est jamais effacé sur E: (robocopy /E, pas /MIR) : un fichier supprimé par erreur sur D: reste sauvegardé.
param([switch]$Force, [int]$IntervalleMin = 10)

$cible  = "E:\Sauvegarde Nacpedia"
$projet = "D:\programation ia\wiki"
$memoire = "$env:USERPROFILE\.claude\projects\d--programation-ia-wiki\memory"
$marque = Join-Path $cible "derniere-sauvegarde.txt"
$verrou = Join-Path $cible "sauvegarde-en-cours.txt"

if (-not (Test-Path "E:\")) { exit 0 }                 # disque de secours absent : rien à faire
if (-not (Test-Path $projet)) { exit 0 }               # source absente (disque D en panne ?) : surtout ne rien toucher
New-Item -ItemType Directory -Force -Path $cible | Out-Null

if (-not $Force -and (Test-Path $marque)) {
    $age = ((Get-Date) - (Get-Item $marque).LastWriteTime).TotalMinutes
    if ($age -lt $IntervalleMin) { exit 0 }
}
if ((Test-Path $verrou) -and ((Get-Date) - (Get-Item $verrou).LastWriteTime).TotalMinutes -lt 60) { exit 0 }  # une copie tourne déjà
Set-Content -Path $verrou -Value (Get-Date -Format "yyyy-MM-dd HH:mm:ss") -Encoding UTF8

$journal = Join-Path $cible "journal-sauvegarde.txt"
$commun = @("/E", "/R:1", "/W:1", "/MT:8", "/NP", "/NFL", "/NDL", "/NJH")
try {
    # 1. Le projet entier (code, données, notes, .git = tout l'historique), sans les dossiers régénérables
    robocopy $projet (Join-Path $cible "wiki") @commun /XD dist public .wrangler .cache-images node_modules __pycache__ /XF "*.tmp" /LOG:$journal | Out-Null
    $code = $LASTEXITCODE
    # 2. La mémoire de Claude pour ce projet
    if (Test-Path $memoire) { robocopy $memoire (Join-Path $cible "memoire-claude") @commun /LOG+:$journal | Out-Null }
    # 3. Les scripts du PC (veille, réveils, démarrage de Claude, séance du matin)
    $pc = Join-Path $cible "scripts-pc"
    robocopy $env:USERPROFILE $pc *.ps1 *.vbs *.cmd objectif-matin.txt /R:1 /W:1 /NP /NFL /NDL /NJH /LOG+:$journal | Out-Null
    $demarrage = [Environment]::GetFolderPath('Startup')
    robocopy $demarrage (Join-Path $pc "Demarrage") *.cmd /R:1 /W:1 /NP /NFL /NDL /NJH /LOG+:$journal | Out-Null
    # robocopy : 0 à 7 = réussite (8 et plus = échec)
    $etat = if ($code -lt 8) { "OK" } else { "ÉCHEC (code robocopy $code, voir journal-sauvegarde.txt)" }
    Set-Content -Path $marque -Value "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') $etat" -Encoding UTF8
} finally {
    Remove-Item $verrou -ErrorAction SilentlyContinue
}
