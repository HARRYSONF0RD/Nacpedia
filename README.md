# Nacpedia

**Le wiki francophone des NAC et de l'aquariophilie d'ornement.**

👉 **Consulter le site : https://harrysonf0rd.github.io/Nacpedia/**

Nacpedia rassemble des fiches d'espèces claires et sourcées pour les passionnés d'animaux de compagnie : poissons et plantes d'aquarium, reptiles, amphibiens, invertébrés, petits mammifères et oiseaux.

## Ce que propose le site

- **Plus de 350 fiches d'espèces**, réparties en 4 hobbies :
  - **Aquariophilie** (eau douce) : poissons, crustacés, mollusques et plantes ;
  - **Terrariophilie** : reptiles, amphibiens, invertébrés *(bêta)* ;
  - **Petits mammifères** *(bêta)* ;
  - **Oiseaux** *(bêta)*.
- **Des fiches vérifiables** : chaque fiche cite au moins 3 sources et montre 3 photos sous licence libre (Wikimedia Commons), avec leurs auteurs.
- **La légalité indiquée** : chaque fiche précise si l'espèce peut être détenue (règlement européen sur les espèces invasives, protections nationales citées avec leur source).
- **Recherche tolérante aux fautes** et **filtres à cocher** (taille, difficulté, comportement…).
- **Installable** comme une application sur téléphone ou PC (une connexion internet reste nécessaire).

Le site ne parle que d'espèces détenues en aquarium, terrarium ou cage. Il ne présente pas d'espèces sauvages seules et ne fait pas la promotion d'espèces interdites dans l'Union européenne.

## Bêta

Les sections marquées **bêta** sont encore en cours de relecture : elles sont visibles par tous, mais leurs informations peuvent contenir des erreurs. Vérifiez-les avant de vous y fier.

## Signaler une erreur

Une information fausse, une photo mal identifiée, un bug ?
➡️ [Ouvrir un signalement](https://github.com/HARRYSONF0RD/Nacpedia/issues/new) (un compte GitHub gratuit suffit), ou utiliser le lien « Signaler un bug » en bas des pages du site.

Indiquez si possible la fiche concernée et une source pour la correction.

## Comment c'est fait

- Site **100 % statique** (HTML, CSS et JavaScript, sans framework), hébergé sur **GitHub Pages**.
- Une fiche = un fichier JSON : `data/especes/<groupe>/<nom-scientifique>.json`.
- Code du site : `site/`. Construction : `python scripts/construire.py` (génère `public/`, publié automatiquement à chaque envoi sur `main`).
- La page « Comment fonctionne ce site », accessible depuis le site, explique le fonctionnement en détail.

### Lancer le site en local

```bash
python scripts/construire.py
python -m http.server 8000 --directory public
```

Puis ouvrir http://localhost:8000.

## Licence, photos et sources

- **Code** : sous [licence MIT](LICENSE).
- **Photos** : elles viennent de **Wikimedia Commons** et restent la propriété de leurs auteurs, sous la licence indiquée sur chaque fiche. La licence MIT ne s'applique pas à elles.
- **Textes des fiches** : ils résument les sources citées en bas de chaque fiche.

<!-- nacpedia:debut (bloc écrit par outils/com.py) -->

Le site Nacpedia a bénéficié de nombreuses améliorations pour faciliter la navigation et renforcer la transparence de son fonctionnement. La page « Journal » centralise désormais toutes les mises à jour et propose une nouvelle section « Qui a fait quoi » détaillant les tâches et votes des IA. La sécurité a été renforcée pour empêcher l'injection de code dans les fiches et limiter les accès internes des agents. L'interface a été optimisée avec un sélecteur de thème, une meilleure lisibilité sur mobile et une organisation hiérarchisée de l'organigramme. Enfin, la documentation sur le fonctionnement du site et le rôle des IA a été clarifiée.

Dernières nouveautés :
- Centralisation des mises à jour sur la page Journal. (version 1.11.2, 2026-12-13)
- Ajout d'une section détaillée sur les tâches et votes des IA. (version 1.12.0, 2026-12-13)
- Renforcement de la sécurité contre l'injection de code. (version 1.12.0, 2026-12-13)
- Intégration d'un sélecteur de thème clair ou sombre. (version 1.11.1, 2026-12-12)
- Chaque fiche dispose désormais de sa propre page dédiée. (version 1.10.0, 2026-12-12)

[Voir le site](https://harrysonf0rd.github.io/Nacpedia/)

_Rédigé par HERMÈS, agent IA de Nacpedia, à partir des notes de version publiées ; vérifié par script._
<!-- nacpedia:fin -->
