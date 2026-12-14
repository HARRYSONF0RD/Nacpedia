---
name: reprise
description: Reprise de séance et diagnostic d'un essai de la chaîne Nacpedia à moindre coût. À utiliser quand l'utilisateur dit « on reprend », demande où on en est, ou demande pourquoi un essai / une session de nuit / une fiche a échoué.
---

# Reprise économe (Nacpedia)

Les informations sont filtrées par script (0 token) : ne pas relire les notes en entier.

1. **« On reprend » / où en est-on** : lancer `python outils/reprise.py` (tâches ouvertes, git, dernier essai, brouillons, quotas en ~50 lignes). Ne PAS lire `a-faire-demain.md`, `prochaines-etapes.md`, `historique.md` ni `etat/quotas.json` en plus, sauf si une ligne du résumé demande un détail précis : alors Grep ciblé dans le fichier.
2. **Résultat ou échec d'un essai** : `python outils/reprise.py essai [numéro_du_run]` (statut du run, journal d'échec filtré, chaque brouillon avec ses étapes, moteurs, rejets, raisons). Ouvrir un brouillon complet (`git show origin/travail:etat/brouillons/<espece>.json`) seulement pour un champ précis, avec `python -c` qui n'en affiche que ce champ.
3. **Code** : graphify d'abord (`python -m graphify query "..."`), puis lecture par plages ; jamais un fichier entier de plus de 300 lignes.
4. **Tests** : lancer d'abord seulement le module lié au fichier modifié (`python -m unittest tests.test_<module>`), la suite complète (~2 min) une seule fois avant de pousser, en arrière-plan.
5. **Fin de séance** : si `notes/historique.md` dépasse ~30 Ko, `python outils/reprise.py archiver` (lignes de plus de 7 jours vers `notes/archive/historique-complet.md`).
