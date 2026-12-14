## Compétence : code propre (lecture du repérage par script)

Le `reperage` vient de `outils/reperage_code.py` (script, sans IA) : ce sont des **suspects**, pas des certitudes.
- `doublons` : le plus sûr à traiter. Deux feuilles de style qui répètent les mêmes variables ou règles : garder une seule copie, à l'endroit chargé par toutes les pages concernées (vérifie les `<link>` de chaque page avant de déplacer quoi que ce soit).
- `selecteurs_css_inutilises` : à retirer seulement si le nom n'apparaît nulle part dans `site/` (cherche aussi sans le point ou le dièse, et dans les textes construits par morceaux). Les restes de l'ancien système de comptes (accès, vérification, modale bêta) sont de bons candidats.
- `selecteurs_peut_etre_dynamiques` : **jamais** retirés (noms construits par le code, comme `badge-${niveau}`).
- `fonctions_jamais_appelees` : vérifie qu'aucune page ne l'appelle (attribut `onclick`, autre script) avant de la retirer.
- `images_orphelines` : signale-les dans ton résumé, ne les supprime pas (aucun fichier supprimé).
Un chantier = un seul thème (par exemple : les doublons de CSS), petit et vérifiable, plutôt que tout à la fois.
