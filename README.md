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
**Nacpedia compte 352 fiches** (10 amphibiens, 10 invertebres, 1 mammiferes, 20 oiseaux, 113 plantes, 187 poisson, 11 terrarium).

Cette mise à jour du README intègre les nouveautés concernant la carte du site, l'affichage sur téléphone, ainsi que les informations sur les licences et fiches de Nacpedia.

Dernières nouveautés :
- Carte du site : la liste « Tous les liens entre les blocs » s'ouvre et se ferme en douceur, et sa petite flèche pivote. (version 1.17.5, 2026-12-15)
- La carte du site se lit maintenant par étages, avec des tuiles aux couleurs du site et un panneau d'accueil à côté de la carte. (version 1.17.2, 2026-12-15)
- Page « Comment fonctionne Nacpedia » corrigée pour dire exactement ce qui existe : 35 agents IA (et non 26). (version 1.16.3, 2026-12-14)
- Les textes des fiches de Nacpedia sont désormais sous licence libre CC BY-SA 4.0. (version 1.16.1, 2026-12-13)

[Voir le site](https://harrysonf0rd.github.io/Nacpedia/)

_Rédigé par HERMÈS, agent IA de Nacpedia, à partir des notes de version publiées ; vérifié par script._
<!-- nacpedia:fin -->
