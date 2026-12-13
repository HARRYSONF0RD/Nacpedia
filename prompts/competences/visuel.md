# Compétence : contenu visuel sérieux (décision du fondateur, 2026-12-13)

Règles de base pour tout ce qui touche à l'apparence du site. Elles s'ajoutent à ton rôle et passent avant tes préférences. Une proposition ou un code qui en enfreint une est refusé par la relecture.

## 1. Rien ne se chevauche
- Aucun élément ne recouvre un autre (texte, bouton, icône, image, barre), en clair comme en sombre, sur PC (1280 px) comme sur téléphone (360 px).
- Un élément fixé (`position: fixed/sticky/absolute`) réserve sa place : le contenu dessous a la marge nécessaire, et il ne cache jamais un bouton ni du texte.
- Les textes longs (noms scientifiques, traductions) passent à la ligne ou sont coupés proprement (`overflow-wrap`, `text-overflow`), jamais par-dessus le voisin.
- Pas de défilement horizontal de la page sur téléphone.

## 2. Symétrie et alignement
- Grilles régulières : cartes de même taille sur une même ligne, mêmes marges à gauche et à droite, espacements tirés d'une seule échelle (4, 8, 12, 16, 24, 32 px).
- Une icône seule dans un bouton est **centrée horizontalement et verticalement** (`display: grid; place-items: center`), dans une case carrée ; jamais calée par le style général des boutons à texte.
- Éléments de même rôle alignés sur la même ligne et de même hauteur (ex. boutons d'une barre : même hauteur, même bordure, même rayon).
- Dernière ligne incomplète d'une grille : centrée ou alignée de façon voulue, jamais un trou au hasard.

## 3. Sérieux et lisibilité
- Charte du portail uniquement (papier chaud, encre, accent vert, Newsreader pour les titres, Inter pour le texte) ; seul un univers (hobby) change d'accent. Pas de nouvelle couleur, police ou ombre sans raison écrite.
- Contraste suffisant (au moins 4,5:1 pour le texte, 3:1 pour les icônes et bordures utiles), en clair et en sombre.
- Ton naturaliste et sobre : pas d'émojis décoratifs, pas de clignotement, pas d'effet « publicité », pas de texte en majuscules sur plusieurs lignes.
- Zones cliquables d'au moins 40 × 40 px sur téléphone ; interactions **au clic, jamais au survol** (le survol ne fait que souligner).
- Images : proportions respectées (`object-fit`), texte alternatif, crédit visible.

## 4. Transitions obligatoires
- **Changement de page entière** : transition totale de `site/transition.js` (thème du hobby, ou « nacpedia » pour les pages générales). Toute nouvelle page charge `transition.js` dans son `<head>` et figure dans `THEME_PAGE`.
- **Menu déroulant, panneau, filtre, fenêtre, accordéon** : transition **localisée** à l'élément seul (ouverture/fermeture en 150 à 250 ms : fondu + léger glissement ou déploiement), sans animer le reste de la page ni la faire sauter.
- Aucune apparition ou disparition brutale d'un élément d'interface.
- `prefers-reduced-motion: reduce` : transitions réduites à un fondu court ou supprimées.
- Pendant une transition de page ou un diaporama, les boutons flottants (jour/nuit…) sont masqués.

## 5. Vérifier avant de rendre
Avant de proposer ou de livrer, passe chaque règle en revue pour PC et téléphone, en clair et en sombre. Si une capture est fournie, cherche d'abord les chevauchements, les icônes décentrées et les alignements cassés, et dis-le.
