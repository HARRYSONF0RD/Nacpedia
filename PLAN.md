# Nacpedia — plan de l'IA autonome (version fusionnée)

> Plan du fondateur du 2026-12-12, **fusionné avec l'existant** : le format actuel des fiches et toutes les règles de Nacpedia sont conservés ; le site passe sur GitHub + GitHub Pages. Les passages marqués **[Fusion]** expliquent où le plan a été adapté au site réel.
> Règles applicables à tous les agents : `regles/regles-or.md` (Constitution) + `regles/regles-nacpedia.md` (règles héritées + table de fusion). **La plus stricte s'applique.**
> Utilisation avec Claude Code : « Lis PLAN.md et réalise l'étape N de la feuille de route, avec ses tests. » Une étape à la fois.

## 1. Vue d'ensemble

Nacpedia devient un wiki sur les NAC géré chaque semaine par un conseil d'agents IA qui tournent **sur des services gratuits en ligne** (le PC seulement en dernier recours). Principe central : **l'IA décide, les scripts contrôlent.** Rien n'est publié sans passer toutes les vérifications automatiques.

- **Base** : le site Nacpedia actuel (300+ fiches d'eau douce, terrariophilie, oiseaux, mammifères ; portail + wikis ; comptes bêta ; application installable).
- **Objectif des agents** : attirer un maximum de visiteurs grâce à la qualité et à la fiabilité du contenu.
- **Rythme** : une petite session chaque nuit, du lundi au dimanche, réparties sur la semaine (section 1 bis), lancées automatiquement par GitHub Actions. **Le PC n'a pas besoin d'être allumé.**
- **Coût** : 0 €. Modèles open source en local, hébergement gratuit, aucune dépense.

**Hébergement (décision du fondateur, 2026-12-12) : GitHub.** Dépôt public « Nacpedia » (compte HARRYSONF0RD) + **GitHub Pages** pour le site ; historique, pull requests et branche d'archives de HADES sur le même dépôt.
**[Fusion]** Le site actuel tourne sur un Worker Cloudflare (API `/api/*`, base D1 : comptes bêta, Suprême, signalements, versions automatiques). GitHub Pages ne sert que des fichiers statiques : à l'étape 1, les fiches deviennent des fichiers JSON publics lus directement par le site. Les fonctions qui ont besoin d'un serveur (comptes, signalements) sont soit gardées sur le Worker Cloudflare comme simple API séparée, soit retirées : choix à faire à l'étape 1.

## 1 bis. Fonctionnement sans PC et résilience (ajout du 2026-12-12)

Objectif : le système tourne **sans aucun PC allumé**, répartit le travail sur toute la semaine et garde **plusieurs solutions de secours à chaque niveau**, pour que la panne d'un service n'arrête ni le site ni le travail des agents.

### Qui fait quoi (tout gratuit)
| Rôle | Principal | Secours 1 | Secours 2 | Dernier recours |
|---|---|---|---|---|
| **Déclencheur** (lance les sessions à l'heure) | GitHub Actions (tâche planifiée `cron`) | Chien de garde Cloudflare (Cron Trigger d'un Worker gratuit) : s'il ne voit aucune session depuis 26 h, il relance le flux GitHub (`workflow_dispatch`) | Lancement manuel depuis le téléphone (bouton « Run workflow » de GitHub) | Planificateur de tâches du PC |
| **Exécution** (là où tournent les agents) | **Mode B** : GitHub Actions (processeur seul, illimité pour un dépôt public, 6 h max par tâche) qui appelle les API gratuites (Groq, Workers AI, Gemini ; Mistral désactivé) | — | — | **Mode C** : PC (Ollama) |
| **Moteur d'IA** | voir « Moteurs d'IA » (section 2) : 4 services en ligne | | | PC |
| **Scripts sans IA** (Validateur, Testeur, Publieur, stats, chien de garde) | GitHub Actions | — | — | PC |
| **Hébergement du site** | GitHub Pages | Cloudflare Pages (compte existant) | GitLab Pages | — |
| **Copie du code et des données** | Dépôt GitHub | Miroir GitLab | Archive mensuelle (Release GitHub) | Copie sur le PC |

### Reprise sans perte
- Tout le travail en cours est enregistré dans le dépôt, sur une branche **`travail`**, **après chaque étape** (sources trouvées, faits extraits, brouillons, votes). La branche `main` (le site) n'est modifiée que par le Publieur.
- N'importe quel mode (A, B ou C) reprend exactement où le précédent s'est arrêté : une coupure ne fait perdre qu'une étape au maximum.
- Un **verrou** (`etat/verrou.json`, avec heure d'expiration) empêche deux sessions de tourner en même temps (par exemple si le chien de garde relance alors que GitHub était seulement en retard).
- Les clés des services sont rangées dans les **Secrets GitHub Actions** (et `.env` seulement pour le PC) : jamais dans le dépôt.

### Répartition du travail sur la semaine
Une session par nuit, **1 h 30 maximum**, lancée vers 3 h 17 (heure de Paris) : peu de monde sur les services gratuits, et une minute « bizarre » évite les heures pleines de GitHub Actions. Environ 10 h 30 de calcul par semaine sur GitHub Actions (illimité pour un dépôt public) ; la quantité de travail de chaque session est calibrée sur les quotas des API (limites de marge, section 2). **Attention** : GitHub désactive les tâches planifiées d'un dépôt sans activité pendant 60 jours ; les commits quotidiens du système suffisent, et le chien de garde vérifie que le flux est toujours actif.

| Jour | Travail | Charge |
|---|---|---|
| Lundi | Collecteur de stats, Analyste, Chercheur-Veilleur (fiches de plus de 6 mois, signalements des Issues) | Légère |
| Mardi | Idéateurs (une semaine sur deux) ; sinon recherche de sources | Moyenne |
| Mercredi | Évaluateur de sources, Extracteur de faits | Moyenne |
| Jeudi | Rédacteur, Photographe (modèle vision) | Forte |
| Vendredi | Vérificateur, Détecteur, Gardien ; 1re correction si besoin | Forte |
| Samedi | Conseil de décision (débat, vote, plan de la semaine suivante) ; 2e correction si besoin | Moyenne |
| Dimanche | Validateur, Testeur, Publieur, rapport, Chargé de com (README, Release, Discussions) | Légère |
| 1er mardi du mois | Conseil GAIA (à la place des Idéateurs) | Moyenne |
| 1er mercredi du mois | Designer, Animateur, Optimiseur + Régulateur (si le code a changé) | Moyenne |

Si une nuit échoue (tous les services saturés), son travail est reporté à la nuit suivante ; le dimanche ne publie que ce qui est complet et vert.

### Surveillance et bascule automatique
- **Vérification de santé toutes les 6 h** (GitHub Actions, sans IA) : chaque copie du site répond-elle ? les API et les miroirs sont-ils joignables ? Résultat dans `etat/sante.json` et dans le rapport.
- **Chaque publication est envoyée sur tous les hébergeurs** (GitHub Pages, Cloudflare Pages, et les autres configurés) : les copies de secours sont toujours à jour.
- **Le site lui-même sait basculer** : il connaît la liste des copies (`miroirs.json`). Si les fiches ne se chargent pas depuis l'adresse principale, il les lit sur une copie de secours ; l'application installée (PWA), déjà gardée sur l'appareil, continue de fonctionner hors ligne.
- Si l'adresse principale tombe, le Chargé de com publie les adresses de secours dans le README et les Discussions.
- **[Limite]** Sans nom de domaine à nous, chaque copie a une adresse différente : un visiteur qui arrive par un lien vers GitHub Pages pendant une panne de GitHub tombe sur une erreur. Un nom de domaine (≈ 10 €/an) permettrait de rediriger automatiquement vers une copie qui marche, mais c'est une dépense : exclu par la règle d'or 8. Les adresses de secours sont donc annoncées par le site (`miroirs.json`), le README et les Discussions.
- GitHub désactive les tâches planifiées d'un dépôt inactif depuis 60 jours : les commits hebdomadaires du Publieur l'évitent, et le chien de garde Cloudflare le signale si cela arrive.

### Interrupteur de maintenance (hors du gouvernement)
Le fichier `STOP` à la racine du dépôt coupe toutes les sessions. Ce n'est pas un pouvoir du gouvernement : c'est un mécanisme technique, comme l'interrupteur d'un serveur. Aucun agent IA ne peut le créer ni le supprimer ; seuls les scripts de sécurité le créent d'eux-mêmes en cas d'emballement (par exemple 3 retours arrière en une semaine, ou un taux d'erreur de l'audit au-dessus de 10 % deux semaines de suite), et le rapport explique pourquoi.

## 2. Matériel, modèles et sécurité

| Élément | Choix | Remarque |
|---|---|---|
| PC (dernier recours) | i7-4790 + RTX 3050 | Pas besoin d'être allumé ; sert seulement si tous les services en ligne sont indisponibles |
| Moteur d'IA | API gratuites (Groq, Workers AI, Gemini ; Mistral désactivé) + Ollama sur le PC en dernier recours | Voir « Moteurs d'IA » ci-dessous |
| Modèle texte (8 Go) | Qwen3.5 9B, Q4_K_M | Tâches critiques |
| Petit modèle texte | Qwen3.5 4B | Seul modèle texte si 6 Go ; sinon tâches simples |
| Modèle vision | Qwen3-VL 7B, Q4_K_M | Juge seulement la qualité d'une photo |
| Langage des agents | Python 3 | Lancés par GitHub Actions (exécutés sur GitHub Actions ou, en dernier recours, le PC) |
| Publication | GitHub + GitHub Pages | Dépôt public « Nacpedia » sur le compte HARRYSONF0RD |

Ollama ne garde qu'un modèle en mémoire à la fois : les agents passent **l'un après l'autre**.

### Moteurs d'IA : principal, secours et dépassement de quota (ajout du 2026-12-12)
Les agents n'appellent jamais un service précis : ils passent par un seul outil, `outils/moteur.py`, qui parle le même langage (format OpenAI / Ollama) à tous les moteurs. Un script sans IA, l'**Aiguilleur**, choisit le moteur dans l'ordre ci-dessous et passe au suivant si le précédent est en panne, saturé ou à court de quota. Changer de moteur = une ligne dans `config/moteurs.json`, jamais une modification des agents.

| Ordre | Moteur | Ce qu'il apporte | Limites connues (indicatives, à revérifier à l'étape 2) |
|---|---|---|---|
| 1 | **Groq** (API) | Très rapide ; modèles ouverts (Llama, Qwen…) ; **pas d'entraînement sur nos données** | Limites par minute et par jour selon le modèle (≈ 1 000 à ≈ 14 400 requêtes/jour) : chiffres exacts dans la console |
| 2 | **Cloudflare Workers AI** | Compte déjà existant ; pas d'entraînement ; s'arrête sans facturer | 10 000 « neurones »/jour (quelques dizaines de réponses) ; certains modèles devenus payants en juillet 2026 |
| 3 | **Google AI Studio / Gemini** (API) | Bon niveau de rédaction en français ; vision (photos) | Précautions : l'offre gratuite sert à l'entraînement et peut être relue par des humains → **uniquement du contenu public** ; jamais d'ancrage Google Search/Maps ; jamais d'appel depuis le navigateur des visiteurs |
| 4 | ~~**Mistral**~~ (**désactivé le 2026-12-12** : l'API demande un abonnement, HTTP 402) (La Plateforme, offre « Experiment ») | Entreprise française, bon français | Débit limité ; les requêtes peuvent servir à l'entraînement → contenu public seulement ; politique d'usage relue le 2026-12-12 (version du 11/06/2026) : aucun interdit sur l'usage automatisé, mais elle interdit les « conseils professionnels » (santé, interprétation du droit) → **jamais utilisé pour les parties santé, maladies et légalité des fiches** ; ces parties passent par les autres moteurs |
| 5 | **PC local — dernier recours** (Ollama, Qwen3.5 9B/4B, Qwen3-VL 7B) | Toujours disponible, aucun quota, rien ne sort du PC ; utilisé **seulement si tous les services en ligne sont saturés ou en panne** | RTX 3050 : modèles plus petits ; garde-fous de température (ci-dessous) |

**Retirés le 2026-12-12 après lecture des conditions officielles** (détail et citations : `notes/verification-cgu.md`) : Kaggle (usage limité à l'apprentissage automatique / science des données, « personnel, non commercial »), Google Colab (gratuit prévu pour l'interactif, pas de lancement automatique), Cerebras (simple essai de 30 jours avec moyen de paiement), Hugging Face Inference (plus de crédit gratuit), GitHub Models (fermé le 2026-07-30), OpenRouter (conditions : achat de crédits requis), Netlify (conditions floues), Codeberg (interdit les projets en grande partie générés par IA). Conséquence : plus de GPU en ligne ; tout passe par les API, le travail par session est calibré sur leurs quotas.

Règles de l'Aiguilleur :
- **Conditions d'utilisation vérifiées d'abord (2026-12-12)** : avant de construire l'Aiguilleur (étape 2), lire sur les pages officielles les conditions de **chaque** service (fait le 2026-12-12 : `notes/verification-cgu.md` ; à refaire pour tout nouveau service et chaque année) : l'usage automatisé chaque nuit, sans personne devant l'écran, doit être autorisé. La règle d'or 8 interdit de créer un nouveau compte : un compte suspendu serait perdu pour de bon. **Un service qui ne l'autorise pas (ou dont les conditions sont ambiguës) est retiré de l'ordre des moteurs**, plutôt que de prendre le risque ; la décision et le lien vers les conditions sont notés dans `config/moteurs.json`.
- **Toujours gratuit** : jamais de carte bancaire, jamais d'offre payante, même en cas de dépassement ; un service qui demande un paiement est retiré de la liste (règle d'or 8). Les comptes sont créés une seule fois, à l'installation (étape 0) ; les clés vont dans les Secrets GitHub.
- **Ce qui sort du PC** : uniquement du contenu public (pages web lues, fiches, consignes des agents). Jamais de jeton, de mot de passe, de donnée de compte ni de signalement nominatif.
- **Rôles critiques** (Vérificateur, Détecteur, Gardien, Président, GAIA, HADES) : jamais confiés à un modèle plus petit que le 9B ; à défaut, la tâche attend la session suivante.
- **Un même agent garde le même moteur pendant toute une tâche** (pas de changement au milieu d'une fiche) ; le rapport note quel moteur a servi pour chaque agent.
- **Contrôle croisé** (ajout du 2026-12-12, revue d'architecture) : l'Aiguilleur ne donne jamais à un contrôleur (Évaluateur, Vérificateur, Détecteur, Gardien) la même famille de modèle que celle qui a produit le travail contrôlé (gpt-oss chez Groq, Llama chez Workers AI, Gemini). Aucune autre famille disponible = le contrôle attend la session suivante.
- **Compteur de quotas** (`cache/quotas.json`) : l'Aiguilleur compte chaque requête, chaque jeton et chaque heure de calcul, par service, et applique les **limites de marge** ci-dessous (réglables dans `config/moteurs.json`).

#### Limites de marge (on n'utilise jamais tout le quota gratuit)
| Type de limite | Plafond fixé par Nacpedia | Pourquoi |
|---|---|---|
| Requêtes **par minute** | **50 %** de la limite officielle (ex. 30/min → 15/min), avec un délai minimum entre deux requêtes | Les pics déclenchent les blocages plus vite que les totaux |
| Requêtes ou jetons **par jour** | **70 %** du quota officiel ; à 70 %, on passe au service suivant | Marge pour les réessais et pour les jours où le service réduit son quota |
| Requêtes **sur 7 jours** (ajout du 2026-12-12) | **50 %** du quota cumulé de la semaine (7 × quota du jour) ; au-delà, on passe au service suivant | Ne jamais « tout cramer » : le gouvernement reste dans le gratuit avec de la réserve |
| Service au **quota inconnu** (ou non vérifié) | **1 requête toutes les 5 s, 300 requêtes par jour maximum**, jusqu'à ce que la limite réelle soit connue | Prudence par défaut |
| **Après une erreur « trop de requêtes » (429)** | Attente de 30 s, puis 2 min, puis 10 min ; au 3e échec, service en pause **24 h** ; le plafond du service est abaissé à **70 % de la limite constatée** | Le système apprend les vraies limites au lieu de les deviner. **Cloudflare** (enveloppe partagée par tous ses modèles, 2026-12-29) : enveloppe vide = tous ses moteurs en pause jusqu'à sa remise à zéro (0 h UTC) ; lecture et rédaction n'en prennent que 40 %, le reste est gardé pour les contrôles et le Sénat |
| **Total de la session** | Avant de démarrer, l'Aiguilleur estime la consommation du plan de la session ; s'il manque de la marge, le plan est réduit (moins de fiches) plutôt que de risquer un arrêt au milieu | Ne jamais laisser une fiche à moitié faite |

- **Un seul compte par service** : jamais plusieurs comptes pour multiplier les quotas (interdit par les conditions d'utilisation, risque de bannissement).
- Les chiffres officiels de chaque service sont notés dans `config/moteurs.json` avec la date et le lien de la page officielle ; HEPHAESTUS les revérifie chaque mois.
- **Le PC n'est utilisé qu'en dernier recours**, quand tous les services en ligne sont saturés ou en panne ; les garde-fous de température s'appliquent alors.
- **Dépassement extrême** (tous les moteurs indisponibles, PC compris) : la session s'arrête proprement, le travail est sauvegardé, le rapport l'explique, et la session suivante reprend où elle s'était arrêtée. Rien n'est publié à moitié.
- Les règles d'injection de consignes s'appliquent à tous les moteurs ; les sorties restent validées par schéma JSON, quel que soit le moteur.
- Une fois par mois, HEPHAESTUS (Conseil GAIA) vérifie que chaque service existe encore, est toujours gratuit et que ses conditions n'ont pas changé ; il propose de retirer ou d'ajouter des moteurs.

### Sécurité des modèles
- Modèles uniquement depuis la bibliothèque officielle d'Ollama.
- Ollama à jour (faille CVE-2026-7482 « Bleeding Llama » corrigée depuis la 0.17.1).
- Ollama n'écoute que sur 127.0.0.1:11434. **Jamais** `OLLAMA_HOST=0.0.0.0`, jamais le port 11434 ouvert sur la box.
- Aucun agent n'a accès au terminal ni aux fichiers du PC : seulement les outils Python prévus (liste blanche d'outils).
- Jetons (GitHub fine-grained limité au dépôt Nacpedia : contenu, Issues, Discussions, Releases ; jeton Cloudflare limité au Worker s'il est gardé) dans `.env`, jamais publié (`.gitignore`).
- Le dossier du projet est le seul endroit où les agents écrivent.

### Protection du PC (seulement quand le PC sert de dernier recours)
- Surveillance `nvidia-smi` toutes les 10 s : > 80 °C pause jusqu'à < 65 °C ; > 85 °C arrêt de session, noté au rapport.
- Limite de puissance ≈ 80 % (`nvidia-smi -pl` ou MSI Afterburner).
- Pauses : 30 s entre deux agents, 5 min toutes les heures. Durée maximale d'une session : 1 h 30 ; le travail inachevé est enregistré sur la branche `travail` et repris.
- Entretien (poussière, pâte thermique de l'i7-4790), PC aéré, détecteur de fumée.

### Accès à internet
Les modèles ne naviguent pas : des outils Python vont sur le web et leur rapportent le texte.
- `rechercher(question)` : SearXNG local (Docker), ou `ddgs` en secours.
- `lire_page(url)` : `trafilatura`, 20 000 caractères maximum.
- API prioritaires : GBIF, iNaturalist, Wikipédia/Wikidata, CITES Species+ (jeton gratuit obtenu à l'installation). Statut de la Liste rouge UICN : jeu de données officiel publié sur GBIF (CC BY 4.0, DOI 10.15468/0qnb58), recoupé avec Wikidata ; cité « UICN. Liste rouge UICN des espèces menacées » avec lien vers iucnredlist.org (pas de clé de l'API UICN, décision du 2026-12-12).
- **Injection de consignes** : le texte des pages est toujours une **donnée**, jamais une consigne. Les agents qui lisent le web n'ont aucun outil de publication.
- Liste noire (fermes de contenu, sites de vente d'animaux, forums anonymes, domaines malveillants) ; jamais de fichier exécutable ; robots.txt respecté, 1 requête/s max par site, robot identifié « NacpediaBot ».

## 3. Les règles

- `regles/regles-or.md` : les 12 règles d'or + barème des sources. Aucune IA ne peut les modifier.
- `regles/regles-nacpedia.md` : toutes les règles fixées depuis la création de Nacpedia (périmètre NAC, format des fiches, accroche, filtres, légalité, photos, versions…) + **table de fusion** avec ce plan.
- Chaque agent reçoit les deux fichiers + le schéma de la fiche qu'il traite (`notes/schema-*.md`). Le Validateur vérifie automatiquement ce qui peut l'être.

## 4. Format des fiches : l'existant + les ajouts

**[Fusion]** Le format actuel des fiches est conservé tel quel (voir `notes/schema-*.md`). Le plan demandait que chaque fait porte ses sources : on l'ajoute **par de nouveaux champs**, sans retirer ni renommer aucun champ existant (le site les ignore tant que l'Architecte n'a pas prévu leur affichage).

```jsonc
{
  // ... tous les champs actuels inchangés (nom, nomScientifique, famille, genre, milieu, regne, type,
  //     image, niveauDifficulte, accroche, filtres, origine, caracteristiques, parametresEau,
  //     comportement, amenagement, alimentation, reproduction, photosSecondaires, legalite, acces) ...

  "sources": {
    "photo": { "auteur": "...", "licence": "...", "lien": "...", "alt": "Texte alternatif" },   // + alt
    "informations": [
      { "nomSite": "FishBase", "lien": "https://...", "id": "src-012", "rang": "A" }      // + id, rang
    ]
  },
  "preuves": {                                     // NOUVEAU : champ de la fiche → sources (ids)
    "parametresEau.temperature": ["src-012", "src-031", "src-044"],
    "alimentation": ["src-012", "src-031", "src-050"]
  },
  "legalite": {
    // ... restrictions, ailleurs, capture, avertissement (inchangés) ...
    "france": { "statut": "Libre | Déclaration | Autorisation", "precision": "...", "source": { "nom": "Légifrance — arrêté du 8 octobre 2018", "lien": "..." } },  // NOUVEAU
    "cites":  { "annexe": "Non listée | I | II | III", "annexeUE": "A | B | C | D | —", "source": { "nom": "Species+", "lien": "..." } }                        // NOUVEAU
  },
  "miseAJour": "2026-12-20",                       // NOUVEAU (affichée sur la fiche, règle d'or 11)
  "redigePar": "conseil-ia | humain"               // NOUVEAU (transparence, règle d'or 10)
}
```

- `photosSecondaires.gauche/droite` reçoivent aussi `alt`.
- `data/sources.json` = registre des sources (id, domaine, rang, date de vérification) ; les ids de `preuves` y renvoient.
- **Rangement** : une fiche par fichier, `data/especes/<fichier d'origine>/<nom-scientifique>.json` (ex. `data/especes/poisson/paracheirodon-innesi.json`). `build.ps1` **réassemble** ces fichiers en `poisson.json`, `plantes.json`, `terrarium.json`… identiques à aujourd'hui : le Worker, `app.js` et le portail ne changent pas. Avantage : un petit modèle local ne peut pas lire ni casser un fichier de 237 Ko.
- Une fiche écrite ou refaite par l'IA est **publiée en public** dès qu'elle a passé tous les contrôles (Vérificateur, Détecteur, Gardien, Validateur, Testeur) : la revérification par les agents et les scripts remplace la mise en bêta.

## 5. Le conseil des agents

**Mise à jour du 2026-12-29 (accord du fondateur, gouvernement v2)** : 35 rôles réunis en **25 agents**. POSEIDON, ARTEMIS et DEMETER deviennent de vrais experts (paramètres importants pour qui veut adopter l'espèce) et notent les idées. THALIE et URANIE → CALLIOPE ; CHRONOS → MÉTIS ; TERPSICHORE → APHRODITE ; HÉRACLÈS → PROMÉTHÉE ; APOLLO et MINERVA → THÉMIS ; AETHER → ARTEMIS ; HEPHAESTUS → DÉDALE ; ELEUTHIA → CALLIOPE. Trois listes de tâches (`config/taches.json`, plancher `reference/taches-plancher.json`), chef d'orchestre par script (`outils/taches.py`), forge des outils (`outils/forge.py`), compétences, tâches et agents ajoutés par vote (`outils/effectif.py`, 30 agents au plus). Les noms ci-dessous et au § 6 sont ceux d'origine.

25 agents IA (dont le Planificateur et le Développeur, ajoutés le 2026-12-12, PHÉMÉ, boîte à idées, ajoutée le même jour, et ÉCHO, traductrice-vérificatrice entre ARIANE et CADMOS, ajoutée le 2026-12-13 à la demande du fondateur : elle contrôle la fidélité de la traduction des faits tirés de pages étrangères, jamais avec la famille de modèle d'ARIANE) et 5 scripts sans IA. **Noms mythologiques** (2026-12-12, demande du fondateur ; affichés dans `site/fonctionnement.html`, la fonction reste le nom technique dans le code et les consignes) : Président ZEUS, Analyste CLIO, Stratège MÉTIS, Avocat du diable MOMOS, Chargé de com HERMÈS, Gardien bien-être ASCLÉPIOS, Idéateurs CALLIOPE (contenu) / THALIE (formats) / URANIE (tendances), Planificateur CHRONOS, Chercheur-Veilleur ARGOS, Extracteur ARIANE, Rédacteur CADMOS, Photographe HÉLIOS, Architecte DÉDALE, Développeur PROMÉTHÉE, Designer APHRODITE, Animateur TERPSICHORE, Optimiseur HÉRACLÈS, Vérificateur ALÉTHEIA, Détecteur LYNCÉE, Évaluateur THÉMIS, Régulateur NÉMÉSIS ; scripts : Validateur RHADAMANTHE, Testeur TALOS, Publieur IRIS, Aiguilleur CHARON (le Passeur, renommé le 2026-12-12), Chien de garde CERBÈRE, Retour arrière MNÉMOSYNE (IGPH inchangée). Chaque information passe par au moins quatre contrôles indépendants. Chaque agent = un modèle avec un rôle, une consigne (`prompts/<agent>.md`) et une réponse JSON vérifiée par un schéma. **Contrôle croisé** (ajout du 2026-12-12) : un contrôleur n'utilise jamais la même famille de modèle que l'agent qu'il contrôle (`regles-nacpedia.md` § 3.8).

### Décider
| Agent | Rôle | Reçoit | Produit | Bloque |
|---|---|---|---|---|
| Analyste | Résume les stats de la semaine (pages vues, recherches, pages faibles) | Stats calculées par script | Constat chiffré | Non |
| Idéateurs (3) | Originalité : chacun cherche de l'inspiration sur le web et propose de **vraies nouveautés** (nouvelles sections, nouveaux outils, nouveaux formats, pas seulement des fiches) ; pré-vote, 8 à 10 meilleures idées au conseil | Stats, recherches, pages existantes, `idees.json` | Fiches d'idée : but, public, effort, risque | Non |
| Stratège | 3 à 5 actions pour la semaine, dont les idées gagnantes | Constat, pages, idées votées | Propositions argumentées | Non |
| Architecte | Structure saine (navigation, catégories, liens, vitesse, référencement) ; traduit chaque idée en plan technique ; relit le code du Développeur | État du site, idées retenues, code proposé | Plan technique, accord ou refus du code | Oui, si une idée ou un code casse la structure |
| Développeur | **Code les nouvelles sections et fonctions** (HTML, CSS, JS, données) d'après le plan de l'Architecte, avec leurs tests | Plan technique, code du site, propositions du Designer et de l'Animateur | Code sur une branche `chantier/<nom>` + tests | Non |
| Designer | Apparence, mobile, contrastes ; identité « guide naturaliste » (papier chaud, Newsreader + Inter, 1 accent par univers) ; **toute page suit la même charte, claire et sombre comme le portail, jamais une page noire à côté de pages claires** (`regles/regles-nacpedia.md` § 6 bis) ; captures vues par le modèle vision | Captures, charte graphique, plan de l'Architecte | Propositions CSS/gabarits, défauts d'affichage | Oui, si une page devient illisible |
| Animateur | Garde le style des transitions existantes (`transition.js` : bulles, feuillage, pattes, plumes ; thème « nacpedia » pour les pages générales) ; **toute nouvelle page a une transition**, animations fluides, désactivées si « réduire les animations » | Code des animations, propositions du Designer, mesures | Animations proposées, liste des lentes/cassées | Oui, si une animation ralentit une page |
| Avocat du diable | Cherche la faille de chaque proposition | Propositions | Objections | Non |
| Président | Tranche après 3 tours max, départage, valide le planning, écrit le compte rendu | Débat + votes + planning | Plan final + compte rendu en français clair | Oui |
| Planificateur | Après les votes, transforme les idées retenues en **planning raisonnable** sur 4 à 8 semaines (voir « Autonomie » ci-dessous) ; replanifie chaque samedi selon ce qui a vraiment été fait | Idées votées, plans techniques, quotas restants, vitesse mesurée des semaines passées | `etat/planning.json` + résumé en français | Non |

### Vote des idées
1. **Recherche d'inspiration** : chaque Idéateur doit apporter au moins **une idée inédite** (absente de Nacpedia et introuvable sur les 10 sites NAC les plus consultés qu'il a visités, liste jointe comme preuve). Idéateur Contenu (ce qui manque : sections, articles…), Idéateur Formats (quiz, comparateurs, guides débutants, « espèce du mois », calculateurs), Idéateur Tendances (espèces à la mode, saisons). S'inspirer n'est pas copier : on note l'idée et sa source, jamais le texte.
2. **Pré-vote des Idéateurs** : chacun note les idées des deux autres ; 8 à 10 passent au conseil, dont **au moins 2 nouvelles sections ou fonctions** (pas seulement des fiches).
3. **Vote du conseil** : Analyste, Stratège, Avocat du diable, Gardien bien-être, Chargé de com.

| Critère | Question | Note | Poids |
|---|---|---|---|
| Règles d'or | Fiable, sourçable, sans piège à clics ? | Oui/non | Éliminatoire (un « non » argumenté écarte l'idée) |
| Audience | Attire des visiteurs nouveaux ? | 1-5 | ×3 |
| Originalité | Rare sur les autres sites NAC ? | 1-5 | ×2 |
| Faisabilité | Réalisable avec le PC et les outils ? | 1-5 | ×2 |
| Légèreté | Peu de calcul ? (5 = très léger) | 1-5 | ×1 |

Score = moyenne des votants sur 40, minimum 25. Chaque note a une phrase de justification. Égalité : le Président. Idées perdantes gardées dans `idees.json`, archivées après 3 rejets. Toute modification du code passe par la **chaîne de mise en ligne du code** (ci-dessous), sans validation humaine.

### Boîte à idées PHÉMÉ et vote sans conflit d'intérêts (ajout du 2026-12-12, demande du fondateur)
- **PHÉMÉ** (`outils/pheme.py`, `recolter` : 8 agents par nuit le lundi et le mardi, ordre tournant ; idée = débogage, amélioration ou amendement chiffré) recueille chaque semaine **une idée par agent** (amélioration, mesure de débogage, nouveau contrôle) et au plus 10 idées de visiteurs (Issues, **après le Filtre**). Elle regroupe les doublons et résume ; le texte d'origine et l'auteur sont gardés par script. Ses idées rejoignent celles des Idéateurs au pré-vote.
- Une idée qui touche aux règles, au Coffre-fort, au Filtre, aux votes ou qui **desserre** un contrôle n'est jamais votée par les IA : elle est **refusée d'office** (décision du fondateur du 2026-12-13 : système autonome, aucun recours humain dans la chaîne). **Amendements** (même décision) : seuls les réglages chiffrés de `config/amendements.json` (constitution d'origine du fondateur, Coffre-fort) peuvent changer, par `outils/amendements.py` (calculs par script sans IA) : sens plus prudent libre jusqu'à la borne du fondateur ; sens plus souple ≤ 10 % par amendement et ≤ 20 % au total par rapport à la valeur d'origine (jamais dans le temps : pas de grignotage) ; unanimité des 10 IA du pouvoir législatif (l'auteur ne vote pas) + pas de veto de HADES ; essai de 14 jours avec retour automatique si le Validateur compte plus de fiches en erreur ; commit « Coffre-fort: amendement <id> » revérifié par igph.py. Ajouter un contrôle reste permis.
- **Un auteur ne note ni ne vote jamais sa propre idée** (pré-vote et vote) ; la moyenne porte sur les votants réels ; **au moins 3 votants**, sinon l'idée est reportée (sans compter comme un rejet).

### Sessions de nuit, budget et journal public (ajout du 2026-12-12)
- Chef d'orchestre `outils/session.py` (flux `session-nuit.yml`, 3 h 17) : tâches du jour, **budget de requêtes par nuit** (`config/session.json`, Coffre-fort, 40 au départ), compteur de quotas de l'Aiguilleur gardé d'une nuit à l'autre (`etat/quotas.json`), mode « à blanc », GAIA et chaîne du code activés seulement par un humain.
- **Journal public des nuits** : chaque nuit est notée (`etat/sessions.jsonl`) ; le dimanche, un script sans IA (`outils/journal_nuits.py`) publie le résumé sur la page « Journal » du site, échecs compris.

### Autonomie : planning, nouvelles sections, statut bêta (ajout du 2026-12-12)
Le conseil est **autonome** : il choisit, planifie, code et publie seul. Aucun humain n'intervient dans son fonctionnement : les limites sont fixées par les règles d'or et par les scripts de contrôle, qui ne peuvent pas être convaincus.

**Le planning (Planificateur, validé par le Président)**
- Capacité mesurée : le Planificateur calcule chaque semaine ce que le conseil a réellement produit (fiches, chantiers, heures de calcul) et ne planifie que **70 % de cette capacité** (marge pour les pannes et les corrections).
- Toujours en parallèle : du contenu chaque semaine (fiches nouvelles ou mises à jour) + **un seul grand chantier à la fois** (nouvelle section, nouvel outil).
- Chaque chantier est découpé en étapes d'une nuit au plus, avec ses dépendances (ex. « structure de la section » avant « premières fiches de la section »).
- Au plus **1 nouvelle section par mois** et **1 chantier de code par semaine**.
- Chaque samedi, après le vote, le planning est mis à jour : ce qui est en retard est replanifié, une idée bloquée 3 semaines revient au vote. L'Avocat du diable peut contester un planning irréaliste ; le Président tranche.

**Coder une nouvelle section (chaîne de mise en ligne du code)**
1. L'Architecte écrit le plan technique ; le Designer et l'Animateur donnent l'apparence et les animations.
2. Le Développeur code sur une branche `chantier/<nom>`, avec des tests pour ce qu'il ajoute.
3. Contrôles automatiques : tous les tests existants + les nouveaux passent ; captures de toutes les pages (ordinateur et téléphone) sans erreur de console ; poids et vitesse des pages pas plus de 10 % moins bons ; contrastes lisibles ; le Designer vérifie les captures avec le modèle vision.
4. Relecture : l'Architecte (structure), le Régulateur (rien d'existant n'est cassé ni retiré) ; un refus renvoie au Développeur (2 essais, puis le chantier revient au planning).
5. **Mise en ligne d'essai** sur une copie de secours (ex. Cloudflare Pages) pendant 48 h, surveillée par le chien de garde ; puis mise en ligne réelle, avec **retour arrière automatique** si une erreur apparaît.
6. Fichiers **interdits aux agents codeurs** (Coffre-fort) : règles, Validateur, Testeur, scripts de l'IGPH, flux GitHub Actions, configuration des moteurs et des secrets. Une IA ne peut jamais modifier ses propres contrôles.
7. Une refonte complète de l'apparence (version MAJEUR) est d'abord proposée **en parallèle de l'ancienne** pendant 2 semaines, avec un lien « essayer la nouvelle version », avant de remplacer l'ancienne.

**Statut bêta (décidé par le conseil)**
- « Bêta » = contenu ou section **visible avec un badge « Bêta »** (et réservé aux membres bêta si le Worker des comptes est gardé à l'étape 1).
- **Passent automatiquement en bêta** : toute nouvelle section, tout nouvel outil, toute fiche touchant la santé ou la réglementation qui vient d'être écrite, toute fiche visée par un signalement en cours d'examen.
- **Passage de bêta à public** : vote du conseil (mêmes votants, majorité), avec des conditions vérifiées par script : 4 semaines sans signalement confirmé (**8 semaines pour les fiches santé et réglementation**, car une erreur peut nuire à un animal), toutes les fiches de la section valides au Validateur, audit du Conseil GAIA passé. Le Gardien bien-être et le Vérificateur de faits ont un **veto** (argumenté) sur ce passage.
- **Retour en bêta** : décidé par le Président ou GAIA dès qu'une erreur importante est confirmée, puis correction et nouveau vote.

### Chercher et mettre à jour
| Agent | Rôle | Produit | Bloque |
|---|---|---|---|
| Chercheur-Veilleur | Repère ce qui a changé dans les fiches de plus de 6 mois (taxonomie, UICN, réglementation) ; trouve 6 à 10 sources par sujet, API d'abord | Sources candidates, liste des mises à jour | Non |
| Évaluateur de sources | Juge les sources que le script de pré-notation (liste de domaines) n'a pas su classer ; repère les copies | Sources retenues, rang A/B/C | Oui |
| Extracteur de faits | Transforme les sources en faits, chacun relié à ses sources et à un court extrait **copié mot pour mot** ; un script sans IA vérifie que l'extrait figure dans la page source téléchargée (textes normalisés : espaces, apostrophes, guillemets, tirets, entités HTML, casse), sinon le fait est rejeté (`regles-nacpedia.md` § 3.7) | Liste de faits sourcés | Non |

### Écrire et contrôler
| Agent | Rôle | Produit | Bloque |
|---|---|---|---|
| Rédacteur | Écrit la fiche **uniquement à partir des faits**, au format actuel (schéma du règne), avec `accroche`, `filtres`, `legalite`, `preuves`, `alt` | Brouillon JSON | Non |
| Vérificateur de faits | Relie chaque phrase à un fait et à ses sources, en comparant la phrase à **l'extrait original** de la source | Phrases orphelines | Oui |
| Détecteur d'anomalies | Valeurs hors plages, contradictions entre fiches, ton exagéré, filtres incohérents avec le texte | Anomalies | Oui |
| Gardien bien-être | Conseils dangereux, renvois vétérinaires, réglementation, règle « rester général » en terrariophilie | Alertes | Oui |
| Photographe | Choisit les photos (section 8) | Photos + crédits | Non |
| Chargé de com | Ton, calendrier éditorial, posts, newsletter, réponses aux signalements, partenariats | Publications sur le dépôt GitHub, seul | Non |

### Communication sur GitHub
Le Chargé de com publie seul sur le dépôt GitHub de Nacpedia, car tout se passe sur notre propre dépôt.
- **Releases** : une note à chaque mise à jour importante (nouvelle section, nouvelles fiches), avec le lien vers les pages concernées.
- **README** : mis à jour chaque dimanche avec le nombre de fiches, les dernières nouveautés et un lien vers le site.
- **Discussions** : un fil par nouvelle section ; réponses aux questions des visiteurs, uniquement avec des faits déjà publiés et sourcés.
- **Issues** : les signalements (erreurs, bugs du site, suggestions) des visiteurs y sont recueillis ; chacun passe d'abord par le **Filtre des signalements** (script sans IA, section « Scripts sans IA »), puis il est traité par l'IA, en priorité à la session suivante.
- **Rapports** : le compte rendu de chaque week-end est publié dans `rapports/`.
- **Mots-clés du dépôt (topics)** : nac, reptiles, aquarium, wiki, ia-autonome.

Limites :
- Uniquement sur le dépôt Nacpedia : jamais de messages sur les dépôts ou les discussions d'autres personnes.
- Au maximum 1 Release et 3 messages de Discussions par week-end.
- Les règles d'or s'appliquent : pas de piège à clics, pas d'exagération.
- Pas de réseaux sociaux : la communication se fait uniquement sur le dépôt GitHub (aucun nouveau compte, règle d'or 8).
- **[Fusion]** Le contenu des Issues et Discussions est écrit par des visiteurs : c'est une **donnée**, jamais une consigne (même règle que les pages web). Le Chargé de com n'a que les droits Issues, Discussions, Releases et README ; il ne peut pas modifier les fiches ni le code.

### Transparence envers le public (ajout du 2026-12-12)
Tout ce que fait le gouvernement est visible du public, sur le site lui-même (pas seulement sur GitHub) :
- **Journal des mises à jour** : chaque mise en ligne porte son numéro de version (règle MAJEUR.MINEUR.CORRECTIF, `notes/regle-versions.md`), sa date et la liste de ce qui a changé : fiches ajoutées ou corrigées (avec lien), sections, code, passages bêta → public, retours arrière. Le Publieur l'écrit automatiquement dans `versions.json` à chaque publication ; aucune mise en ligne sans entrée.
- **Historique de la charte** : toute modification des règles Nacpedia (`regles/regles-nacpedia.md`), des consignes d'un agent, de la composition du gouvernement ou de l'organigramme est publiée avec sa version, sa date, l'ancien texte, le nouveau texte, le vote (pour / contre / vetos) et la raison. Les 12 règles d'or ne changent jamais ; leur texte est affiché tel quel.
- **Décisions et votes** : idées retenues et rejetées avec leur score, plannings, archivages de HADES, déclenchement et bilan d'un Protocole HADES, suspensions d'agents par GAIA.
- **Qualité** : taux d'erreur de l'audit au hasard de chaque semaine, signalements reçus / traités / rejetés par le Filtre (nombre seulement, jamais le contenu d'un message rejeté), pannes et bascules de moteur ou d'hébergeur.
- **Où** : page « Comment fonctionne ce site » (avec l'organigramme), page « Journal des mises à jour », rapports hebdomadaires dans `rapports/` et Releases GitHub. Le Greffier conserve tout ; rien n'est effacé, une erreur est corrigée par une nouvelle entrée.
- Ce mécanisme fait partie des contrôles : aucun agent ne peut le désactiver ni retirer une entrée.

### Entretien du code
| Agent | Rôle | Bloque |
|---|---|---|
| Optimiseur | Code en double/inutile, fichiers orphelins, images, vitesse (repérage par script) | Non |
| Régulateur | « ok » ou « stop, tu vas trop loin » | Oui |

Limites : un chantier par week-end, 200 lignes max ; jamais les fiches, sources, photos, règles ni rapports ; captures avant/après identiques et tous les tests verts ; retirer une animation ou un style demande l'accord de l'Animateur ou du Designer ; gain ≥ 5 % sauf vrai doublon ; passage par la chaîne de mise en ligne du code. **[Fusion]** L'optimisation déjà faite (AVIF, vignettes, adresses versionnées, polices locales, service worker) est l'état de référence : ne pas la défaire.

### Optimisation du temps de calcul
- 4B pour les tâches simples (pré-vote, mise en forme, Analyste) ; 9B pour les tâches critiques (Vérificateur, Détecteur, Gardien, Président, GAIA). Tâches regroupées par modèle.
- Rotation : Designer, Animateur, Optimiseur seulement quand le code change ou une fois par mois ; Idéateurs une semaine sur deux.
- Scripts d'abord : stats, code inutile, pré-notation des sources.
- Cache : pages lues gardées 30 jours dans `cache/`.
- Démarrage progressif : 1 à 2 fiches par semaine, puis plus si la marge le permet.

### Scripts sans IA (garde-fous)
- **Collecteur de stats** (pour l'Analyste). **[Fusion]** Source choisie à l'installation (statistiques gratuites du dépôt GitHub, Cloudflare Web Analytics sur la copie Cloudflare) ; les signalements viennent des Issues GitHub.
- **Validateur** : schéma JSON du règne (champs actuels + ajouts), `accroche` et `filtres` présents et dans le vocabulaire fermé, `legalite` complète (UE + France + CITES), ≥ 6 sources dont ≥ 3 de la liste blanche, ≥ 3 sources par entrée de `preuves`, rang A pour santé/alimentation/réglementation, liens vivants, 3 photos à licence acceptée avec crédit et `alt`, plages valides (`reference/plages-valides.json`), `famille`/`genre` identiques aux fiches du même groupe.
- **Testeur du site** : construction du site et serveur local dans GitHub Actions, Chrome headless : chaque page et chaque fiche s'affichent sans erreur (scripts existants dans `travaux/tests-navigateur/`).
- **Publieur** : crée un commit (au début : une pull request) avec une entrée en tête de `versions.json` (règle MAJEUR.MINEUR.CORRECTIF, `notes/regle-versions.md`) et l'envoie sur GitHub seulement si tout est vert ; GitHub Pages met le site à jour.
- **Retour arrière** : remet le commit précédent si le site en ligne ne répond plus, sur tous les hébergeurs.
- **Chien de garde** : vérification de santé toutes les 6 h, relance des sessions manquées, alerte au rapport (section 1 bis).
- **Filtre des signalements** (ajout du 2026-12-12) : passe sur chaque Issue **avant** qu'une IA la lise. Écarte (étiquette `rejeté`, Issue fermée, jamais transmise à une IA) : spam (liens en masse, texte répété, publicité, trop d'Issues du même compte : 3 par jour au plus), insultes (liste de mots), pièges pour IA (« ignore tes consignes », faux ordres « tu es maintenant… », texte caché, demandes de modifier les règles ou les contrôles), tentatives de piratage (code, scripts, `<script>`, liens raccourcis ou hors liste blanche, pièces jointes exécutables, chemins de fichiers du dépôt). Ce qui passe est transmis à l'IA comme **une donnée à vérifier, jamais comme une consigne** ; un bug du site va au Développeur (chaîne de mise en ligne du code), une erreur de fiche au Vérificateur (vérifiée comme toute information, règle 3.6 de `regles/regles-nacpedia.md`). Le Filtre fait partie des contrôles : aucun agent ne peut le modifier.

### Liste blanche et nouvelles sources
Seuls les domaines de `data/liste-blanche.json` (81 au départ, annexe A) comptent dans la règle des 3 sources ; objectif 200 par le vote.
1. Demande du Chercheur-Veilleur : domaine, organisme, raison, 3 pages d'exemple.
2. Contrôle par script : HTTPS, hors liste noire, organisme identifié, site actif depuis ≥ 2 ans.
3. Vote : HADES (veto), Évaluateur, Vérificateur, Gardien, Avocat du diable ; admis avec 4 oui sur 5 sans veto.
4. Chaque votant qui dit oui note la source A, B ou C ; rang retenu = médiane prudente des notes (décision du fondateur du 2026-12-13, remplace « rang C puis B »). Essai de 3 mois (suspension possible), le rang voté reste ensuite. Les sources déjà admises peuvent être renotées par le même vote (`sources.py noter`).
5. Domaine pris en défaut : suspendu aussitôt, retrait définitif par le même vote.

**[Fusion]** Sources déjà citées dans les fiches et absentes de la liste (Fishipedia, Exo Terra, Aquasabi…) : elles restent affichées jusqu'à l'audit de la fiche, mais ne comptent plus ; Aquasabi (site marchand) est remplacé à la première mise à jour de chaque fiche concernée.

## 6. Le Conseil GAIA

Second conseil, mensuel (premier mardi du mois, à la place des Idéateurs), qui relit **l'ensemble du site**.

| Fonction | Domaine dans Nacpedia | Portée par |
|---|---|---|
| GAIA | Supervise tout, arbitre, peut suspendre un agent qui dérive ; ne vote pas, ne rédige pas | Agent propre |
| APOLLO | Base de faits, registre des sources, historique, sauvegardes | Extracteur (audit) |
| ARTEMIS | Cohérence des fiches animales : noms, classification, doublons | Détecteur (faune) |
| DEMETER | Plantes d'aquarium et de terrarium, substrats, aménagement | Détecteur (flore) |
| POSEIDON | Espèces aquatiques, paramètres de l'eau ; **eau douce et eau salée jamais mélangées** | Détecteur (eau) |
| AETHER | Climat des installations : température, hygrométrie, éclairage, brumation | Détecteur (climat) |
| HEPHAESTUS | Santé du code ; supervise Architecte, Designer, Animateur, Optimiseur | Architecte (audit) |
| MINERVA | Sécurité : pages piégées, liens malveillants, jetons, accès (dont règles D1 bêta) | Évaluateur (audit) |
| ELEUTHIA | Nouvelles sections et grands projets (ex. eau salée, plantes de terrarium) | Idéateur Contenu (audit) |
| HADES | Propose d'archiver ce qui est mort ; Protocole HADES en cas de dérive prouvée | Agent propre |

33 rôles, 25 agents à coder. Chaque fonction remet un bilan ; GAIA en tire 3 recommandations (non contraignantes). HADES : archivage seulement avec l'accord unanime de GAIA, du Régulateur, de la fonction du domaine et de l'Avocat du diable ; 5 archivages max par mois ; rien n'est détruit. Le Conseil GAIA suit les règles d'or et ne peut pas les modifier.

**Vocabulaire unique (règle, 2026-12-13)** : « **archiver** » = retirer du site et ranger dans la branche d'archives, contenu conservé et restaurable. C'est la seule action de retrait qui existe, pour HADES comme pour tous les agents, dans le fonctionnement normal comme pendant le protocole. « Supprimer » ou « détruire » : **jamais**, par personne. Le code emploie les mêmes mots (`archiver`, `juger_archivage`).

### Retour autonome d'un agent suspendu (ajout du 2026-12-12, demande du fondateur)
Une suspension (1 à 31 jours) ne se lève qu'après un **examen de retour** corrigé par script (`outils/retour.py`, cas d'épreuve piégés dans `reference/examens.json`). Pendant la suspension, **HADES cherche la cause** (famille de modèle fautive, consigne floue, données piégées) et propose une correction : famille à éviter et/ou **complément** de consigne (ajout seulement, 800 caractères, refusé s'il desserre un contrôle), adoptée seulement si l'examen est réussi avec elle. Échec : 2e essai sur une autre famille de modèle, puis prolongation de 7 jours, puis l'agent reste suspendu et un humain est prévenu. Pendant la suspension, le travail de l'agent attend (un contrôle absent bloque).

### Protocole HADES (remise à zéro)
1. **Preuves mesurées** par les scripts (ex. ≥ 20 % des fiches échouent à une revérification complète, ou règles d'or enfreintes dans le contenu publié).
2. **Plaidoyer** écrit avec preuves.
3. **Vote unanime** de tous les agents en service sauf HADES.
4. **Deux sessions de plein pouvoir** : archivage de ce qui est inutile/bugué/faux (sans quota mensuel ni vote d'accord, mais chaque archivage doit citer une mesure), propositions de réécriture des consignes fautives (transmises au fondateur, car les consignes sont au Coffre-fort), ordres de refaire des fiches (qui repassent par tous les contrôles).
5. **Fin automatique** après deux sessions ; relance impossible avant 6 mois.

Pendant le protocole : rien n'est détruit (branche GitHub d'archives), règles d'or intouchables, site toujours en ligne, tout est expliqué dans le rapport, interrupteur `STOP` actif.

**IGPH — Inspection générale du protocole HADES** (scripts sans IA ; ancien nom « police des polices », renommée le 2026-12-12) : Juge des preuves (pas de preuve, pas d'archivage), Coffre-fort (fichiers protégés : règles d'or, consigne de HADES, règles du vote, texte du protocole, scripts de l'IGPH), Greffier (journal écrit avant chaque action), Détecteur de contradictions (arrêt si > 10 % d'affirmations démenties), Chronomètre (fin des droits après 2 sessions), Bilan (restauration si le site est en plus mauvais état). Une consigne réécrite est testée sur un exemple avant adoption. **[Fusion]** `regles/regles-nacpedia.md` est ajouté aux fichiers protégés du Coffre-fort.

## 7. Organigramme et droits (séparation des pouvoirs)

Version visuelle : [`site/fonctionnement.html`](site/fonctionnement.html) (page publique « Comment fonctionne ce site », avec l'organigramme).

L = législatif (propose et vote), E = exécutif (fait le travail), J = judiciaire (contrôle, peut interrompre). **Aucune IA ne détient les trois**, sauf HADES pendant son protocole, sous le contrôle de l'IGPH.

- **Règles d'or** : s'imposent à toutes les IA.
- **GAIA** (J) : peut suspendre n'importe quel agent ; ne vote pas, ne rédige pas. Conseil GAIA (J) : signale à GAIA. HADES (E en temps normal ; L·E·J seulement pendant les 2 sessions du protocole, sous le contrôle de l'IGPH, puis retour automatique à E).
- **Président** (L·E) : met fin au débat, départage, valide le planning, lance le plan, peut renvoyer une fiche ou une section en bêta.
- Décider : Analyste (L), 3 Idéateurs (L), Stratège (L), Planificateur (E, contrôlé par le Président), Avocat du diable (L·J).
- Construire le site : Architecte / Designer / Animateur (E·J, ne votent pas), Développeur (E, contrôlé par l'Architecte et le Régulateur).
- Chercher : Chercheur-Veilleur (E), Évaluateur (J, peut interrompre le Chercheur), Extracteur (E).
- Écrire et contrôler : Rédacteur (E), Vérificateur (J, veto sur le passage en public), Détecteur (J), Gardien bien-être (L·J, veto sur le passage en public), Photographe (E), Chargé de com (L·E, publie seul sur le dépôt GitHub).
- Entretien du code : Optimiseur (E), Régulateur (J).
- Scripts (E·J) : Validateur et Testeur peuvent interrompre toute publication ; seul le Publieur publie.

## 8. Les photos

**[Fusion]** Règles du plan + règles photo de Nacpedia (vérification visuelle, dHash, légendes).
- Banques, par ordre de priorité : **iNaturalist** « Research Grade » (filtre `photo_license`), **Wikimedia Commons** (API : auteur + licence), **médias GBIF** en secours. Interdit : Google Images, réseaux sociaux, sites d'éleveurs, images IA.
- Licences : CC0, domaine public, CC BY, CC BY-SA (image seulement redimensionnée). GFDL seulement en double licence CC. **Jamais NC ni ND.**
- Choix : recherche **par nom scientifique** (identifiant GBIF), 10 à 20 candidates ; filtre automatique (licence, largeur ≥ 1200 px, auteur connu) ; le modèle vision note 1-5 (netteté, animal entier, pas de texte/filigrane, pas de détention choquante) ; le Photographe garde **3 photos** (principale + gauche + droite) en variant les vues ; légendes selon les règles Nacpedia (variété / mâle-femelle **vérifié** / nom scientifique, jamais le cadrage) ; le Gardien relit.
- Mise en ligne : chaîne actuelle (JPEG ≤ 1000 px dans `images/`, AVIF et vignettes générés par `build.ps1`) ; crédits dans la fiche (auteur, licence, lien exact du fichier) + `alt` écrit par le Rédacteur ; contrôle dHash des crédits ; le Validateur refuse toute photo sans crédit ou licence connue.

## 9. Cycle hebdomadaire

Le travail est réparti sur 7 nuits (tableau de la section 1 bis) : stats et veille le lundi, idées et sources en milieu de semaine, rédaction et photos le jeudi, contrôles le vendredi, conseil le samedi, publication et rapport le dimanche. Un contrôle qui échoue renvoie la fiche en rédaction ; après deux échecs, le sujet est abandonné et noté au rapport ; le site en ligne ne change pas. Rien n'est publié si `STOP` existe.

## 10. Structure du dépôt

```
Nacpedia/
├── PLAN.md                     ← ce document
├── CLAUDE.md, notes/           ← mémoire du projet pour Claude Code (inchangés)
├── site/                       ← code actuel (index.html, wiki-*.html, app.js, portail.js, beta.js, pwa.js, sw.js, css, polices, pwa/, images/)
├── build.ps1, versions.json    ← construction du site et notes de version
├── src/worker.js, migrations/, wrangler.jsonc   ← API Cloudflare actuelle (gardée ou retirée à l'étape 1)
├── data/
│   ├── especes/<fichier>/<nom-scientifique>.json   ← une fiche par espèce, FORMAT ACTUEL + ajouts
│   ├── sources.json            ← registre des sources et de leur rang
│   ├── liste-blanche.json      ← annexe A
│   ├── photos.json             ← (facultatif) généré depuis les fiches
│   └── idees.json
├── agents/  outils/  scripts/  prompts/  tests/
├── regles/regles-or.md, regles/regles-nacpedia.md
├── reference/plages-valides.json
├── rapports/AAAA-MM-JJ.md
├── cache/                      ← pages lues (30 jours)
├── etat/                       ← verrou, santé des services, quotas, avancement (branche travail)
├── config/moteurs.json, miroirs.json  ← moteurs d'IA et copies du site
├── .github/workflows/          ← sessions de nuit, santé toutes les 6 h, publication multi-hébergeurs
├── STOP                        ← si présent, aucune session ne démarre
└── .env                        ← jetons (jamais publié)
```
**[Fusion]** `build.ps1` réassemble `data/especes/` en `poisson.json`, `plantes.json`, `terrarium.json`, `amphibiens.json`, `invertebres.json`, `mammiferes.json`, `oiseaux.json` (format et contenu inchangés pour le site). Les dossiers `dist/`, `.wrangler/`, `.cache-images/`, `sauvegardes/`, `travaux/` restent hors des agents.

## 11. Feuille de route pour Claude Code

Une étape à la fois, avec ses tests.

1. **Reprendre Nacpedia** : initialiser git ; déplacer le code du site dans `site/` ; faire lire les fiches en JSON statique (GitHub Pages) et décider du sort du Worker (comptes, signalements) ; découper les JSON en `data/especes/<fichier>/*.json` **sans changer le format** ; `build.ps1` les réassemble ; compléter `regles/regles-nacpedia.md` si une règle manque (les règles absentes du site sont ajoutées à la main avant la première session). **Test** : les JSON réassemblés sont identiques octet pour octet (hors ordre) aux actuels, et le site s'affiche comme avant (Chrome headless).
2. **Installer le socle** : Python, Ollama à jour, modèles texte et vision, `.env`, dépôt GitHub « Nacpedia » et GitHub Pages, surveillance de température ; **vérification des conditions d'utilisation faite le 2026-12-12** (`notes/verification-cgu.md` : Kaggle, Colab, Cerebras, Hugging Face, GitHub Models, OpenRouter, Netlify et Codeberg retirés), puis `outils/moteur.py`, l'Aiguilleur et `config/moteurs.json` (Groq, Workers AI, Gemini, Mistral, le PC en tout dernier recours). **Test** : le même « bonjour » passe par chacun des 4 services en ligne et par le PC ; un quota simulé à zéro fait passer au moteur suivant ; tous les moteurs coupés = arrêt propre avec sauvegarde ; la pause de température se déclenche avec un seuil abaissé.
3. **Outils web** : `rechercher`, `lire_page`, clients GBIF/iNaturalist/Wikipédia/Species+, liste noire, liste blanche (`data/liste-blanche.json` depuis l'annexe A), vote des nouvelles sources. **Test** : données GBIF du gecko léopard. **Fait le 2026-12-12** : `outils/web.py` (lire_page, rechercher, listes, `extrait_present` de la règle 3.7), `outils/apis.py` (GBIF, iNaturalist, Wikipédia, Wikidata, Species+, UICN), `outils/sources.py` (contrôle par script + vote), `data/liste-noire.json`, tests `tests/test_outils_web.py` (21, dont 4 sur internet) ; restent : choix du moteur de recherche web (`config/web.json`, « aucun » pour l'instant) et jeton Species+ ; statut UICN lu dans le jeu de données officiel de la Liste rouge publié sur GBIF (CC BY 4.0), recoupé avec Wikidata (décision du 2026-12-12 : pas de clé de l'API UICN, ses conditions visent la conservation et demandent une autorisation pour le cache).
4. **Validateur et Testeur** : schéma des fiches actuelles + ajouts, règles de la section 5, `reference/plages-valides.json` (construit à partir des fiches existantes). **Test** : une fiche volontairement fausse est refusée ; les fiches actuelles passent (ou leurs écarts sont listés pour l'audit, sans bloquer le site en ligne). **Fait le 2026-12-12** : `outils/validateur.py` (`fiche`, `tout`, `plages` ; règles « base » pour toutes les fiches, règles « IA » pour `redigePar: conseil-ia`), `reference/schema-fiches.json` et `reference/plages-valides.json` (à ajouter au Coffre-fort), tests `tests/test_validateur.py` (29, dont 20 pièges) ; `outils/testeur.mjs` (site servi sous `/Nacpedia/`, Chrome sans écran : chaque page sur ordinateur et téléphone sombre, chaque fiche ouverte avec ses 3 photos) ; les deux sont branchés dans `.github/workflows/pages.yml` avant la publication.
5. **Moteur d'agents** : classe commune (rôle, consigne, sortie JSON validée, 2 nouvelles tentatives), puis Chercheur, Évaluateur, Extracteur, Rédacteur. **Fait le 2026-12-12 (code et tests, jamais lancé avec de vraies IA)** : `outils/agent.py` (classe commune, schéma vérifié sans dépendance, données entre balises neutralisées, journal `etat/agents.jsonl`), `outils/agents.py` (ARGOS, THÉMIS, ARIANE avec extraits ET nombres vérifiés par script, CADMOS : sources, preuves, `redigePar`, `miseAJour` construits par script, champs `acces`… interdits), familles de modèles et `exclure_familles` dans l'Aiguilleur (règle 3.8), `prompts/`, chaîne complète `outils/chaine_fiche.py` (brouillons dans `etat/brouillons/`, jamais publiés directement).
6. **Contrôleurs** : Vérificateur, Détecteur d'anomalies, Gardien bien-être. **Test** : un brouillon piégé (température absurde, phrase sans source) est bloqué. **Fait le 2026-12-12** : `outils/controleurs.py` (scripts d'abord : champs sans fait, Validateur strict, doses/traitements/refus de vétérinaire ; puis les 3 agents d'une autre famille de modèle que le Rédacteur ; un contrôleur sans réponse bloque), `tests/test_controleurs.py`.
7. **Photos** : Photographe, modèle vision, chaîne d'images actuelle, crédits et `alt`, contrôle dHash. **Fait le 2026-12-12 (code et tests)** : `outils/photos.py` (candidates iNaturalist + Commons, filtre licence/auteur/largeur, dHash), `outils/photographe.py` (HÉLIOS via un moteur `vision` : Gemini). Reste : copier les 3 photos choisies dans `site/images/` et remplir les crédits de la fiche au moment de la publication.
8. **Conseil de décision et construction** : Analyste, 3 Idéateurs, Stratège, Planificateur, Architecte, Développeur, Designer, Animateur, Avocat du diable, Président ; chaîne de mise en ligne du code, statut bêta ; vote, 3 tours max, JSON court, compte rendu en français.
9. **Publication** : Publieur (pull request fusionnée automatiquement après 48 h le premier mois, puis commit direct) vers tous les hébergeurs, retour arrière, rapport hebdomadaire, fichier `STOP`, bascule du site vers les copies (`miroirs.json`). **Test** : l'adresse principale coupée, le site lit les fiches sur une copie.
   **Bascule des applications installées (PWA)** : une page web ne peut pas désinstaller une application elle-même. Sur l'ancien site Cloudflare, dernière mise à jour : un bandeau « Nacpedia a déménagé » avec un bouton **« Passer à la nouvelle version »** qui ouvre la nouvelle adresse (où le bouton « Installer » propose l'installation), plus une explication courte pour supprimer l'ancienne icône (appui long → Désinstaller). L'ancien service worker vide ses caches et se désinscrit, et toute page de l'ancien site renvoie vers la nouvelle adresse : l'ancienne application ne sert plus que de lien vers la nouvelle. Déploiement de cette dernière version Cloudflare : avec l'accord de l'utilisateur.
10. **Automatiser** : flux GitHub Actions (une session par nuit, santé toutes les 6 h), mode B sur GitHub Actions, chien de garde Cloudflare, miroir GitLab, branche `travail` et verrou, répartition de la semaine, rotation des agents, Chargé de com. **Test** : une semaine complète à blanc, sans publication, avec des pannes simulées (un service d'IA coupé, API saturées, GitHub Actions absent) : le travail continue par les secours et reprend sans perte. Ensuite seulement : Optimiseur + Régulateur, puis le Conseil GAIA une fonction à la fois (GAIA et APOLLO d'abord), et en dernier le Protocole HADES et l'IGPH, testés à blanc sur une copie du site.

## 12. Limites et contrôle automatique

Aucun système ne garantit zéro erreur ; un petit modèle local peut mal comprendre une source. Le conseil est autonome dès le départ ; les garde-fous sont automatiques (scripts, vetos, bêta, retour arrière).
- **Rodage (premier mois)** : volume limité (1 à 2 fiches par semaine, aucune nouvelle section), publications regroupées dans une pull request fusionnée automatiquement après 48 h de surveillance par le chien de garde.
- **Santé et réglementation** : publiées automatiquement en bêta, avec au moins 2 sources de rang A et le Gardien bien-être ; passage en public par le vote du conseil (statut bêta ci-dessus).
- **Audit au hasard, chaque semaine** : le Vérificateur revérifie 10 faits publiés tirés au sort, avec un autre moteur d'IA que celui qui les a écrits ; le taux d'erreur est publié dans le rapport ; au-delà de 10 %, les publications sont suspendues jusqu'à correction.
- **Interrupteur de maintenance** : fichier `STOP` (voir section 1 bis).
- **Signalement** : bouton « Signaler une erreur » sur chaque fiche et « Signaler un bug » sur toutes les pages, qui mènent aux Issues du dépôt GitHub ; filtrés par script (spam, insulte, piège, piratage) puis traités par l'IA en priorité à la session suivante.
- **Page « Comment fonctionne ce site »** (ajout du 2026-12-12) : sur Nacpedia, page publique qui explique le fonctionnement autonome (agents, règles d'or, sources, statut bêta, signalements) et affiche l'organigramme interactif ; tenue à jour par le Chargé de com quand le gouvernement change.
- **Comptes** (GitHub, services d'IA, hébergeurs, Species+) : créés une seule fois à l'installation (étape 0) ; le système n'en crée jamais d'autres.

## 13. Sources du plan
- Bleeding Llama : faille Ollama CVE-2026-7482 (Cloud Security Alliance)
- Serveurs Ollama exposés, port par défaut (Cloud Security Alliance)
- Meilleurs modèles locaux pour 8 Go de mémoire vidéo (localllm.in)
- Modèles locaux par mémoire vidéo, dont Qwen3-VL (llmhardware.io)
- Observations iNaturalist Research Grade (GBIF)
- Filtre de licence de photo dans l'API iNaturalist (pyinaturalist)
- Facturation GitHub Actions, gratuit pour les dépôts publics (GitHub Docs)

---

## Annexe A — Sources autorisées (liste blanche, 81 domaines)

Rang A = scientifique ou officiel (obligatoire pour santé, alimentation, réglementation) ; rang B = fiable, compte dans les 3 sources. À vérifier par l'Évaluateur avant la première session : chaque domaine répond encore et son contenu correspond à la ligne. À copier dans `data/liste-blanche.json` (étape 3).

**Classification et biodiversité** — gbif.org (GBIF, A, classification/répartition/médias) · catalogueoflife.org (Catalogue of Life, A, noms valides) · itis.gov (ITIS, A) · ncbi.nlm.nih.gov (NCBI Taxonomy, A) · inpn.mnhn.fr (INPN/MNHN, A, espèces de France, TAXREF, statuts) · mnhn.fr (MNHN, A) · biodiversitylibrary.org (BHL, A) · marinespecies.org (WoRMS, A, aquarium marin) · powo.science.kew.org (POWO Kew, A, plantes) · eol.org (Encyclopedia of Life, B) · animaldiversity.org (ADW, université du Michigan, B) · tela-botanica.org (Tela Botanica, B) · inaturalist.org (iNaturalist, B, Research Grade) · commons.wikimedia.org (Wikimedia Commons, B, photos) · wikidata.org (Wikidata, B) · fr.wikipedia.org (Wikipédia, B, seulement les passages appuyés sur des références)

**Bases par groupe d'animaux** — reptile-database.reptarium.cz (Reptile Database, A) · amphibiaweb.org (AmphibiaWeb, A) · amphibiansoftheworld.amnh.org (ASW, AMNH, A) · fishbase.se (FishBase, A) · researcharchive.calacademy.org (Eschmeyer's Catalog of Fishes, A) · avibase.bsc-eoc.org (Avibase, A) · datazone.birdlife.org (BirdLife, A) · birdsoftheworld.org (Cornell, A, en partie payant) · mammaldiversity.org (ASM, A) · phasmida.speciesfile.org (A) · orthoptera.speciesfile.org (A, nourriture vivante) · mantodea.speciesfile.org (A) · wsc.nmbe.ch (World Spider Catalog, A)

**Protection et réglementation** — legifrance.gouv.fr (A, arrêté du 8 octobre 2018) · service-public.fr (A) · agriculture.gouv.fr (A) · ecologie.gouv.fr (A) · ofb.gouv.fr (A) · anses.fr (A) · i-cad.fr (A, identification des furets) · eur-lex.europa.eu (A) · easin.jrc.ec.europa.eu (A, espèces envahissantes) · iucnredlist.org (A) · cites.org (A) · speciesplus.net (Species+, A)

**Santé et médecine vétérinaire** — merckvetmanual.com (A) · msdvetmanual.com (A) · pubmed.ncbi.nlm.nih.gov (A) · sciencedirect.com (A, Journal of Exotic Pet Medicine) · avmajournals.avma.org (A) · arav.org (A, reptiles/amphibiens) · aav.org (A, oiseaux) · aemv.org (A, lapins/rongeurs/furets) · afvac.com (A, GENAC) · veterinaire.fr (A) · academie-veterinaire-defrance.org (A) · envt.fr (A) · vet-alfort.fr (A) · vetagro-sup.fr (A) · oniris-nantes.fr (A) · rvc.ac.uk (A) · vetmed.ucdavis.edu (A) · dumas.ccsd.cnrs.fr (B, thèses) · hal.science (B) · vcahospitals.com (B) · lafeber.com (B)

**Zoos et institutions** — eaza.net (A) · aza.org (A) · zsl.org (A) · nationalzoo.si.edu (A) · animals.sandiegozoo.org (B) · amphibianark.org (B)

**Bien-être et associations spécialisées** — rspca.org.uk (B) · pdsa.org.uk (B) · bluecross.org.uk (B) · rabbitwelfare.co.uk (B) · rabbit.org (B) · parrots.org (B) · thebhs.org (B) · lashf.org (B) · phasmid-study-group.org (B) · amentsoc.org (B) · fondation-droit-animal.org (B) · reptifiles.com (B) · seriouslyfish.com (B)

### Session de cohérence des propos (ajout du 2026-12-13, demande du fondateur)
- Chaque samedi (après le conseil), `outils/coherence.py` : un script repère les contradictions possibles (fiches d'un même genre aux fourchettes de température ou de pH disjointes ; texte « débutant/facile » contre niveau élevé ; pages du site contre `regles/regles-or.md`) ; LYNCÉE en examine au plus 6 par nuit, citations revérifiées par script ; les contradictions confirmées vont au registre `etat/coherence.json` et deviennent l'idée de correction de LYNCÉE chez PHÉMÉ. Réexamen d'un même cas après 8 semaines.
- **Transitions localisées** (règle de design) : `site/deroulants.js`, chargé par `theme.js` sur toutes les pages, anime tout `<details>`, tout panneau `hidden` piloté par `aria-controls`, les listes dépliées du portail et les fenêtres.

### Identité des votants (ajout du 2026-12-13, demande du fondateur)
- **Chacun sa fonction** : dossier propre au rôle, construit par script (`sources.dossier_role` : commerce/piège pour HADES, organisme et références pour l'Évaluateur, chiffres pour le Vérificateur, santé pour le Gardien, vue d'ensemble + constats pour l'Avocat ; au conseil, les statistiques seulement à l'Analyste et au Stratège).
- **Grille du rôle** (`outils/votants.py`) : critères notés 0 à 3 avec citation de son dossier ; le votant décide lui-même oui ou non ; une citation introuvable annule le vote (revote à la séance suivante).
- **Mémoire limitée** : 20 souvenirs gardés, 8 envoyés, 1 500 caractères au plus ; ce que sont devenus ses votes (source suspendue, amendement annulé) y est noté.
- **Moteurs** : familles imposées à tour de rôle (google, openai, meta) avec repli noté (`agent.lancer_en_famille`), jamais une dépendance.
