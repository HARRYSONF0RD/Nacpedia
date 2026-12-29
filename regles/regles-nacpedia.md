# Règles héritées de Nacpedia (format des fiches, sources, rédaction, présentation)

> Rassemblées le 2026-12-12 à partir de `notes/` (schémas, conventions de sourcing, règles de versions) et des décisions de l'utilisateur.
> Elles **restent en vigueur** et s'ajoutent aux règles d'or (`regles/regles-or.md`). **En cas de différence, la plus stricte s'applique** (voir la table de fusion en fin de fichier).
> Le **format exact** de chaque type de fiche est décrit dans `notes/schema-poisson-json.md`, `notes/schema-plantes-json.md`, `notes/schema-terrarium-json.md`, `notes/schema-mammiferes-oiseaux-json.md` : chaque agent rédacteur reçoit le schéma de la fiche qu'il écrit. Ce fichier ne les remplace pas.

## 1. Périmètre
1. Nacpedia couvre uniquement les **NAC et l'aquarium d'ornement** : espèces réellement détenues et vendues pour l'aquariophilie, la terrariophilie, les petits mammifères et les oiseaux de compagnie.
2. Interdit : espèces sauvages seules (rivière, mare), plantes de bassin ou de marais, espèces **interdites dans l'UE** (règlement 1143/2014) présentées comme à détenir, espèces protégées non détenues en captivité.
3. Les espèces protégées mais légalement détenues/vendues portent un champ `statutLegal` (bandeau rouge).
4. **Eau salée : jamais mélangée à l'eau douce** (fichier et wiki séparés le jour où elle est créée).

## 2. Format des fiches (inchangé)
1. Une fiche = un objet JSON au format actuel (champs `nom`, `nomScientifique`, `famille`, `genre`, `milieu`, `regne`, `type`, `image`, `niveauDifficulte`, `accroche`, `filtres`, sections propres au règne, `sources`, `photosSecondaires`, `legalite`, `acces`…). **On n'enlève et on ne renomme aucun champ** : le site (`app.js`, `portail.js`, `src/worker.js`) en dépend.
2. `nomScientifique` : nom valide récent d'abord, ancien nom ensuite : « Hoplisoma paleatum (anciennement Corydoras paleatus) » ; `genre` et `famille` mis à jour en même temps et écrits **strictement à l'identique** pour toutes les fiches d'un même groupe (sinon doublon dans les filtres).
3. **`accroche` obligatoire** : 3 phrases, dans cet ordre : (a) ce qui rend l'espèce reconnaissable, (b) une anecdote concrète et vérifiable de son milieu naturel, (c) taille/tempérament + à qui elle s'adresse. Ton chaleureux, non technique, rédigée uniquement à partir des faits déjà sourcés de la fiche. **Relecture orthographe et accords obligatoire** (champ très visible).
4. **`filtres` obligatoire**, vocabulaire fermé (jamais de variante) :
   - Animaux aquatiques : comportement `Banc` / `Grégaire` / `Solitaire` / `Couple` / `Territorial` ; zone `Surface` / `Pleine eau` / `Fond` / `Terrestre` ; régime `Carnivore` / `Omnivore` / `Herbivore / Algivore` / `Détritivore` / `Filtreur`. Ne tagger que ce que la fiche affirme (« non territoriale » ≠ `Territorial`).
   - Plantes : position (`Premier plan` / `Plan intermédiaire` / `Arrière-plan` / `Flottante` / `Sur support`), lumière (`Lumière faible` / `modérée` / `forte`), CO2 (`Sans CO2` / `CO2 recommandé` / `CO2 indispensable`).
   - Terrarium : champ `climat` (« Terrarium désertique | tropical | tempéré ») ; mammifères/oiseaux/reptiles : activité.
   - `Interdit en UE` est déduit de `alerteUE` (inutile de le répéter).
5. **`legalite` obligatoire** : `restrictions` [{pays, interdit[], precision, source{nom, lien}}], `ailleurs` (« Légale… »), `capture`, `avertissement`. Interdiction de détention = UE seulement (liste du règlement 1143/2014) ; ne citer que les pays où l'espèce est interdite/protégée, avec source ; sinon « Légale » + règle de capture. **Toujours dire la limite de la vérification.**
6. **3 photos exactement** : `image` (principale) + `photosSecondaires.gauche` + `photosSecondaires.droite`, chacune avec auteur, licence et lien exact.
7. **Légende des photos secondaires** : seulement `"Variété X"`, `"Mâle"` / `"Femelle"` (sexe **vérifié visuellement**, sinon légende neutre), ou le nom scientifique. **Jamais** le cadrage (« Gros plan », « En banc »…). Plantes : jamais mâle/femelle.
8. **Accès** : une fiche écrite par le conseil d'IA est publique dès qu'elle a passé tous les contrôles (décision du fondateur, 2026-12-12) ; le **statut bêta** est décidé par le conseil (PLAN.md, « Statut bêta ») ; `"acces": "beta"` marque une fiche en bêta (public si absent). Les règles d'accès en base D1 (fiche > genre > famille > groupe > type > règne > hobby) **écrasent** ce champ : après ajout, vérifier `/api/resume` (champ `verrouilles`). Les règles D1 de portée « fiche » sont indexées par `nomScientifique` : un renommage leur fait perdre leur règle.
9. Nouveau fichier de données = l'ajouter à `FICHIERS_DONNEES` (`src/worker.js`), à `build.ps1` et au `CONFIG_HOBBIES` de `portail.js`, + une page wiki.

## 3. Sources d'information
1. **Minimum 3 sources fiables par fiche** ; **les lots de nouvelles fiches en comptent 6 à 8** (≥6), liens vérifiés automatiquement (HTTP 200).
2. Jamais de blog personnel, forum, site marchand sans autorité éditoriale, page sans auteur identifiable.
3. **Vérifier qu'une page existe réellement** avant de la citer (les URL « logiques » renvoient souvent 404).
4. **Pas de plagiat** : chaque section est rédigée en **croisant** les sources et reformulée ; jamais la traduction/copie d'une seule page. Si les sources se contredisent : le signaler ou retenir la valeur cohérente avec les autres.
5. **Corriger une fiche** : toute correction s'appuie sur une source fiable ajoutée à `sources.informations` si absente ; une source morte ou peu fiable est **remplacée**, pas seulement supprimée (rester ≥3).
6. Une correction proposée par un visiteur ou un éleveur (Issue GitHub) est vérifiée et sourcée comme toute autre information avant d'être appliquée ; elle est notée au rapport.
7. **Extrait vérifié mot pour mot** (ajout du 2026-12-12, revue d'architecture) : chaque fait porte un court extrait **copié tel quel** de sa source. Un script sans IA vérifie que l'extrait figure dans le texte de la page source téléchargée, après normalisation des deux textes (espaces et retours à la ligne multiples réduits à un espace, apostrophes et guillemets typographiques ramenés à leur forme simple, tirets unifiés, entités HTML décodées, casse ignorée). Extrait introuvable = fait rejeté, jamais transmis au Rédacteur. Le Vérificateur de faits compare la phrase de la fiche à **l'extrait original**, pas seulement au fait reformulé.
8. **Contrôle croisé par un autre modèle** (ajout du 2026-12-12, revue d'architecture) : un contrôleur (Évaluateur, Vérificateur, Détecteur, Gardien) n'utilise jamais la même famille de modèle que l'agent qui a produit ce qu'il contrôle (ex. rédaction sur gpt-oss → vérification sur Llama ou Gemini). Aucune autre famille disponible = le contrôle attend la session suivante ; il n'est jamais fait par le même modèle.

## 4. Photos
1. Banques autorisées : Wikimedia Commons, iNaturalist (observations « Research Grade »), médias GBIF en secours. Interdit : Google Images, réseaux sociaux, sites d'éleveurs, images générées par IA.
2. Toujours vérifier **licence + auteur** sur la page du fichier **avant** de télécharger ; le crédit pointe vers le **fichier exact** (jamais une page `Category:`).
3. **Vérification visuelle obligatoire** de chaque photo (bonne espèce, nette, bien cadrée, pas de crâne/dessin/coquille seule si une photo de l'animal existe, pas de conditions de détention choquantes). Ne jamais croire une identification de sexe donnée par un résumé automatique.
4. Contrôle des crédits par empreinte d'image (dHash 9×8, écart ≤ 12 = même image) après tout ajout.
5. Optimisation : côté long ≤ 1000 px, JPEG q≈82 (`notes/optimize-images.ps1`) ; vignettes et AVIF générés par `build.ps1` (ne pas les faire à la main).
6. Téléchargements espacés (2-3 s) et `User-Agent` identifié (Commons renvoie 429 sinon).

## 5. Rédaction par domaine
1. **Terrariophilie : rester général.** Pas de ratios, doses, fréquences exactes, nombres de pontes ni consignes d'équipement trop précises ; « température des zones stable et maîtrisée », suppléments « lorsque cela est nécessaire », reproduction « seulement si mâle et femelle sont mis en présence ». En cas de doute, rester général.
2. Espèces peu documentées : les valeurs d'entretien qui sont des fourchettes usuelles du hobby ou des estimations d'éleveurs sont **signalées comme telles** dans la fiche.

## 6. Publication et versions
1. Chaque déploiement visible ajoute une entrée **en tête de `versions.json`** (MAJEUR.MINEUR.CORRECTIF ; items `{pour: public|beta|supreme, texte}`), **après avoir lu la dernière version réelle** : `/api/versions?depuis=999` (des versions automatiques sont créées en D1 quand le Suprême change un accès). Détails : `notes/regle-versions.md`.
2. Lot de fiches = MINEUR ; correction = CORRECTIF ; refonte = MAJEUR.
3. Déploiement : `build.ps1` puis `npx wrangler deploy`, puis vérification en ligne (`sw.js` → `const NUM`). Retour arrière : `npx wrangler rollback`.
4. **Refonte visuelle radicale** : proposée en parallèle de l'ancienne version pendant 2 semaines avant de la remplacer (PLAN.md, « Autonomie ») ; toute modification de code passe par la chaîne de mise en ligne du code, avec retour arrière automatique.
5. Toute nouvelle page/JS/CSS doit être ajoutée à `COQUE_COMPLETE` (`sw.js`), adresses sans `.html`.
6. Rien de personnel ni de protégé (bêta/Suprême) en cache partagé ou hors ligne ; le hors-ligne ne contient que le contenu public.

## 6 bis. Charte graphique et transitions (ajout du 2026-12-12, demande du fondateur)
- **Compétence visuelle** (2026-12-13) : `prompts/competences/visuel.md` (anti-chevauchement, symétrie, icônes centrées, sérieux, transition totale entre pages et transition localisée pour menus/panneaux) est ajoutée automatiquement à la consigne de APHRODITE, PROMÉTHÉE, DÉDALE et NÉMÉSIS (`outils/agent.py`, `COMPETENCES`).
- **Toute page du site** (nouvelle ou ancienne) suit la même charte : identité « guide naturaliste » de `site/style-portail.css` (papier chaud `#f4efe6`, encre `#1d1a15`, accent vert `#3f5f4a`, polices Newsreader + Inter, mêmes boutons, cartes et filets), avec le même mode sombre (`prefers-color-scheme`). Jamais une page entièrement noire à côté de pages claires, ni l'inverse.
- **Seule exception : un univers** (aquariophilie, terrariophilie, petits mammifères, oiseaux…) peut avoir sa propre couleur d'accent et son propre motif. La forme (mise en page, typographie, composants) reste la même partout, et la palette reste voisine.
- **Toujours une transition** entre deux pages du site : `site/transition.js` (bulles, feuillage, pattes, plumes ; thème « nacpedia » = mélange des 4 pour les pages générales). Une nouvelle page charge `transition.js` dans son `<head>` et est ajoutée à `THEME_PAGE`. Animations désactivées si « réduire les animations ».
- Le Designer et l'Animateur font respecter cette règle ; le Testeur la contrôle sur les captures (ordinateur et téléphone, clair et sombre). Une page qui ne la respecte pas n'est pas mise en ligne.

## 7. Sécurité
1. Ne jamais saisir un domaine tiers dans Cloudflare.
2. Aucun jeton, mot de passe ou clé dans le dépôt ni dans les rapports (`.env`, jamais publié).

---

## Table de fusion avec le plan de l'IA autonome (la plus stricte s'applique)

| Sujet | Règle Nacpedia (ancienne) | Plan IA autonome | Règle fusionnée retenue |
|---|---|---|---|
| Nombre de sources | 3 min., lots ≥ 6 | 3 indépendantes par fait, liste blanche | **≥ 6 sources par nouvelle fiche, dont ≥ 3 de la liste blanche (rang A/B) indépendantes ; chaque fait vérifiable porte un appui pondéré par le rang : 1 A, ou 2 B, ou 3 C (fondateur, 2026-12-13) ; désaccord = le meilleur rang l'emporte ; information JUSTE sous ce seuil (une B, deux C, ou une B et une C : poids ≥ 1/2) = doute tranché par le Sénat (fondateur, 2026-12-14, `outils/senat.py`, champs d'une fiche votés ensemble par lots de 4) ; une seule C ou aucune source = refus sans vote ; réglementation sans rang A = jamais de vote ; santé et alimentation avec l'appui normal mais sans rang A = Sénat renforcé (5 votes sur 5, 2 experts, mention publique ; fondateur, 2026-12-14) ; champ refusé (par le Sénat ou faute de sources) = registre des infos manquantes, transmis au conseil des idées pour trouver de nouvelles sources : CADMOS plaide pour, MOMOS contre, 3 sénateurs de familles différentes lisent la page et jugent si le site est fiable sur ce point malgré son rang (2 oui sur 3, citations de la page vérifiées par script, vote écrit sur la source) ; non = ÉCHO la réécrit avec les seuls champs vérifiés ; sans quorum ni quota = fiche en attente. L'accroche est écrite par ÉCHO (agent du français) à partir des anecdotes extraites par ARIANE, sinon des champs vérifiés ; il met en forme sans rien ajouter (nombres vérifiés par script, ALÉTHEIA contrôle) ; ÉCHO sans quota = fiche en attente, jamais de gabarit (fondateur, 2026-12-14)** |
| Rang A | — | obligatoire pour santé, alimentation, réglementation | **Ajouté** : au moins 1 source de rang A sur ces trois sujets (santé et alimentation : ou vote renforcé unanime, règle d'or 1) |
| Sources préférées | Fishipedia, SeriouslyFish, Wikipédia, FishBase | liste blanche de 81 domaines | **Liste blanche seule pour compter** ; Fishipedia (mort/bloque les robots) et Exo Terra (fabricant) hors liste : candidats au vote, sinon rang C |
| Sites marchands | tolérés (Aquasabi) | refusés | **Refusés** : les liens Aquasabi existants seront remplacés (audit progressif) |
| Licences photo | CC0, DP, CC BY, CC BY-SA, GFDL ; jamais NC/ND | CC0, CC BY, CC BY-SA (redimensionnée) ; NC déconseillée | **CC0, domaine public, CC BY, CC BY-SA** ; GFDL seulement si double licence CC ; **jamais NC/ND** |
| Banques photo | Commons d'abord, iNaturalist en exception | iNaturalist RG d'abord, Commons, GBIF | **Les trois autorisées** (iNat : Research Grade uniquement), recherche **par nom scientifique** ; largeur source ≥ 1200 px ; vérification visuelle + dHash conservées |
| Nombre de photos | 3 exactement | 1 à 4 | **3 exactement** (format des fiches) |
| Format image | JPEG + AVIF/vignettes par `build.ps1` | WebP | **Chaîne actuelle conservée** (AVIF plus léger que WebP ; « rien ne change pour le visiteur ») |
| Crédits | dans la fiche | `data/photos.json` | **Dans la fiche** (source de vérité) ; `photos.json` peut être *généré* par script si utile |
| Texte alternatif | — | écrit par le Rédacteur | **Ajouté** : champ `alt` sur chaque photo |
| Réglementation | `legalite` : UE + pays où interdit | France (arrêté du 8/10/2018) + CITES | **UE + pays où interdit** (règle d'or 5, décision du fondateur du 2026-12-28), liste de l'Union contrôlée par script (`outils/liste_ue.py`) ; `france` et `cites` complétés par script pour les fiches des IA |
| Santé | — | renvoi vétérinaire NAC | **Ajouté** |
| Faits sourcés | sources en bas de fiche | chaque fait porte ses sources | **Ajouté sans casser le format** : champ `preuves` (champ → identifiants de sources) |
| Date | — | date de mise à jour affichée | **Ajouté** : `miseAJour`, `redigePar` |
| Accès des nouvelles fiches | lots en bêta | 1er mois : PR + validation humaine | **Publique après tous les contrôles** (la revérification par les agents remplace la bêta) ; rodage du premier mois automatique (volume limité) |
| Hébergement | Worker Cloudflare | GitHub + GitHub Pages | **GitHub + GitHub Pages** (décision du fondateur) |
| Code du site | refonte = accord humain | toute modif de code = Testeur + validation humaine | **Autonome** (décision du fondateur, 2026-12-12) : chaîne de mise en ligne du code (tests, captures, relecture Architecte + Régulateur, essai 48 h, retour arrière automatique) ; les agents ne peuvent pas modifier leurs propres contrôles |
| Statut bêta | décidé par le Suprême | — | **Décidé par le conseil** : nouvelles sections, outils et fiches santé/réglementation en bêta d'abord ; passage en public par vote + conditions scriptées (4 semaines sans signalement confirmé, 8 pour santé/réglementation), veto du Gardien et du Vérificateur |
| Rédaction terrarium | rester général | plages valides | **Les deux** : plages valides pour les valeurs, et pas de précision non nécessaire |

## Amendements (décision du fondateur du 2026-12-13)
- Les règles écrites, les contrôles, les votes et le Coffre-fort ne sont **jamais** amendables (seule exception : un ajout à la Constitution voté à l'unanimité, qui ne contredit aucun objectif du site ; rien n'est jamais retiré ni changé — fondateur, 2026-12-14). Seuls les réglages chiffrés listés dans `config/amendements.json` le sont, dans les bornes calculées par script par rapport à la constitution d'origine du fondateur (détail : PLAN.md, boîte à idées PHÉMÉ).
