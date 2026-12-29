// Données et dessin de la table du conseil, partagés par fonctionnement.html et bilan-nuit.html (2026-12-13).
// Icônes (24×24, trait) — une par siège
const I = {
  globe:'<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/>',
  livre:'<path d="M3 5h6a3 3 0 0 1 3 3v12a2 2 0 0 0-2-2H3z"/><path d="M21 5h-6a3 3 0 0 0-3 3v12a2 2 0 0 1 2-2h7z"/>',
  patte:'<circle cx="7" cy="9" r="1.6"/><circle cx="11" cy="6" r="1.6"/><circle cx="15" cy="6.5" r="1.6"/><circle cx="18" cy="10" r="1.6"/><path d="M8.5 17c0-2.8 1.8-5 4-5s4 2.2 4 5c0 1.6-1.4 2.5-4 2.5s-4-.9-4-2.5z"/>',
  feuille:'<path d="M5 19c0-8 5-14 15-14 0 10-6 15-13 15"/><path d="M5 19 13 11"/>',
  trident:'<path d="M12 21V6M7 4v4a5 5 0 0 0 10 0V4M12 3v3M7 4l-1 2M17 4l1 2M9 21h6"/>',
  soleil:'<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M2 12h2M20 12h2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
  marteau:'<path d="M14 6 9 11l3 3 5-5z"/><path d="M15 5l2-2 4 4-2 2"/><path d="M10.5 12.5 4 19l1 1 6.5-6.5"/>',
  bouclier:'<path d="M12 3 5 6v5c0 5 3 8.5 7 10 4-1.5 7-5 7-10V6z"/><path d="m9 12 2 2 4-4"/>',
  etoile:'<path d="M12 3c.8 4.6 2.4 6.2 7 7-4.6.8-6.2 2.4-7 7-.8-4.6-2.4-6.2-7-7 4.6-.8 6.2-2.4 7-7z"/><path d="M19 15c.3 1.6.9 2.2 2.5 2.5-1.6.3-2.2.9-2.5 2.5-.3-1.6-.9-2.2-2.5-2.5 1.6-.3 2.2-.9 2.5-2.5z"/>',
  sablier:'<path d="M6 3h12M6 21h12M7 3c0 5 10 5 10 9s-10 4-10 9M17 3c0 5-10 5-10 9s10 4 10 9"/>',
  maillet:'<path d="m13 4 7 7M10 7l7 7M11.5 5.5l7 7"/><path d="m13 11-8 8"/><path d="M3 21h8"/>',
  barres:'<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>',
  cible:'<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1.5"/>',
  cornes:'<circle cx="12" cy="14" r="6"/><path d="M7.5 10C6 8 5.5 5.5 6 3c1.5 1.5 3 3 4 4.6M16.5 10c1.5-2 2-4.5 1.5-7-1.5 1.5-3 3-4 4.6"/><path d="M10 15.5c1 .8 3 .8 4 0"/>',
  porte_voix:'<path d="M3 10v4h3l8 5V5L6 10z"/><path d="M18 9a4 4 0 0 1 0 6M6 14l1 5h3l-1-4"/>',
  coeur:'<path d="M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10z"/><path d="M9 11h2l1-2 1 4 1-2h1"/>',
  ampoule:'<path d="M9 18h6M10 21h4"/><path d="M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2V16h5v-.1c0-.8.4-1.5 1-2A6 6 0 0 0 12 3z"/>',
  formes:'<rect x="3" y="3" width="8" height="8" rx="1"/><circle cx="17" cy="7" r="4"/><path d="M7 14l4 7H3z"/><path d="M14 14h7v7h-7z"/>',
  tendance:'<path d="M3 17l6-6 4 4 8-8"/><path d="M15 7h6v6"/>',
  calendrier:'<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/><path d="M8 14h2M14 14h2M8 17h2"/>',
  loupe:'<circle cx="10.5" cy="10.5" r="6.5"/><path d="m20 20-4.8-4.8"/>',
  entonnoir:'<path d="M3 4h18l-7 8v6l-4 2v-8z"/>',
  plume:'<path d="M20 4c-8 0-13 5-14 14"/><path d="M20 4c0 7-4 11-10 11"/><path d="M4 20l2-2"/>',
  appareil:'<path d="M4 7h3l2-3h6l2 3h3a1 1 0 0 1 1 1v11a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V8a1 1 0 0 1 1-1z"/><circle cx="12" cy="13" r="4"/>',
  code:'<path d="m8 7-5 5 5 5M16 7l5 5-5 5M14 4l-4 16"/>',
  compas:'<circle cx="12" cy="5" r="2"/><path d="M11 7 6 21M13 7l5 14M8 15h8"/>',
  palette:'<path d="M12 3a9 9 0 0 0 0 18c1.5 0 2-1 2-2s-1-1.5-1-2.5S14 15 15 15h2a4 4 0 0 0 4-4c0-4.4-4-8-9-8z"/><circle cx="7.5" cy="11" r="1"/><circle cx="10" cy="7" r="1"/><circle cx="15" cy="7.5" r="1"/>',
  onde:'<path d="M2 12c2-4 4-4 6 0s4 4 6 0 4-4 6 0"/><path d="M2 17c2-4 4-4 6 0M16 7c2-4 4-4 6 0"/>',
  eclair:'<path d="M13 2 4 14h7l-1 8 9-12h-7z"/>',
  double_coche:'<path d="m2 13 4 4 9-10M10 15l2 2 10-11"/>',
  alerte:'<path d="M12 3 2 20h20z"/><path d="M12 10v4M12 17h.01"/>',
  balance:'<path d="M12 3v18M7 21h10M5 7h14"/><path d="M5 7l-3 6a3 3 0 0 0 6 0zM19 7l-3 6a3 3 0 0 0 6 0z"/>',
  jauge:'<path d="M4 18a8 8 0 1 1 16 0"/><path d="m12 18 4-6"/><path d="M8 18h8"/>',
  badge:'<path d="M12 2l2.4 2.6 3.5-.4.4 3.5L21 10l-2.6 2.4.4 3.5-3.5.4L12 19l-2.4-2.6-3.5-.4-.4-3.5L3 10l2.6-2.4-.4-3.5 3.5-.4z"/><path d="m9 10.5 2 2 4-4"/>',
  fiole:'<path d="M9 3h6M10 3v6L4.5 19a1.5 1.5 0 0 0 1.3 2h12.4a1.5 1.5 0 0 0 1.3-2L14 9V3"/><path d="M7 15h10"/>',
  envoi:'<path d="M7 18a5 5 0 1 1 1-9.9A6 6 0 0 1 19.5 10 4 4 0 0 1 18 18"/><path d="M12 12v9M9 15l3-3 3 3"/>',
  aiguillage:'<path d="M4 4h4l8 16h4M4 20h4l3-6M16 4h4M17 7l3-3-3-3M17 23l3-3-3-3"/>',
  cloche:'<path d="M6 16V11a6 6 0 0 1 12 0v5l2 2H4z"/><path d="M10 21h4"/>',
  etoile_police:'<path d="M12 2 9.5 8 3 8.5 8 13l-1.5 6.5L12 16l5.5 3.5L16 13l5-4.5L14.5 8z"/>',
  retour:'<path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5"/>',
};

// Les tables. preside = siège d'honneur (en haut). p = pouvoirs, ctrl = qui il peut interrompre/contrôler.
const SALLES = [
 {id:'gaia', nom:'Le Conseil de GAIA', mythe:'Gaïa, la Terre mère, d\'où tout est né : elle veille sur l\'ensemble.', sous:'État · relit tout le site · 1er mardi du mois', c:'var(--gaia)', plateau:'Conseil de GAIA', puissance:'Judiciaire',
  role:'GAIA juge et peut suspendre n\'importe quel agent ; ses 6 fonctions auditent chacune un domaine. HADES archive ce qui est mort, sous contrôle.',
  sieges:[
   {id:'gaia', nom:'GAIA', ic:'globe', p:'J', preside:1, role:'IA centrale : supervise tout le système, arbitre entre les fonctions, peut suspendre un agent qui dérive, peut renvoyer une fiche ou une section en bêta. Ne vote pas, ne rédige pas.', ctrl:'*'},
   {id:'artemis', nom:'ARTEMIS', fn:'Experte terrestre', mythe:'Artémis, protectrice des animaux sauvages : elle veille sur les fiches de faune.', ic:'patte', p:'J', role:'Sait ce qui compte pour adopter un reptile, un amphibien, un invertébré, un petit mammifère ou un oiseau : espace, chaleur, humidité, lumière, compagnie. Dit ce qui manque dans les fiches et note les idées ; audite ces fiches chaque mois.'},
   {id:'demeter', nom:'DEMETER', fn:'Experte des plantes', mythe:'Déméter, déesse des plantes et des cultures : elle veille sur la flore.', ic:'feuille', p:'J', role:'Sait ce qui compte pour réussir une plante d\'aquarium ou de terrarium : lumière, sol, croissance. Dit ce qui manque dans les fiches et note les idées ; audite la flore chaque mois.'},
   {id:'poseidon', nom:'POSEIDON', fn:'Expert aquatique', mythe:'Poséidon, dieu des eaux : il veille sur les espèces aquatiques.', ic:'trident', p:'J', role:'Sait quels paramètres comptent pour qui veut adopter un poisson ou un crustacé : volume, température, pH, groupe. Dit ce qui manque dans les fiches et note les idées ; audite les fiches aquatiques chaque mois. Eau douce et eau salée jamais mélangées.'},
   {id:'dedale-g', ref:'architecte', nom:'DÉDALE', fn:'Audit du code', mythe:'Dédale, architecte du Labyrinthe : il connaît chaque recoin du code.', ic:'compas', p:'J', role:'Siège aussi au Gouvernement. Chaque mois, audite la santé du code et des outils, le travail de PROMÉTHÉE et d\'APHRODITE.'},
   {id:'themis-g', ref:'evaluateur', nom:'THÉMIS', fn:'Audit des sources et de la sécurité', mythe:'Thémis et sa balance pèsent ce qui est juste.', ic:'balance', p:'J', role:'Siège aussi à la Cour. Chaque mois, audite les sources, les sauvegardes et la sécurité : pages piégées, liens malveillants, accès.'},
   {id:'calliope-g', ref:'ideateur-contenu', nom:'CALLIOPE', fn:'Audit des projets', mythe:'Calliope, première des Muses, inspire les grandes œuvres.', ic:'ampoule', p:'J', role:'Siège aussi à l\'Assemblée des idées. Chaque mois, fait le point sur les nouvelles sections et les grands projets.'},
   {id:'hades', nom:'HADES', mythe:'Hadès, gardien du royaume des morts : il archive ce qui n\'a plus de vie, sans rien détruire.', ic:'sablier', p:'E', pNote:'Exécutif (Législatif + Exécutif + Judiciaire pendant le Protocole HADES, sous le contrôle de l\'IGPH)', role:'Archive ce qui est mort (accord unanime de GAIA, du Régulateur, de la fonction du domaine et de l\'Avocat du diable ; 5 par mois au plus). En cas de dérive prouvée : Protocole HADES, 2 sessions de pleins pouvoirs sous le contrôle de l\'IGPH.'},
  ]},
 {id:'senat', nom:'Le Sénat', sous:'Législatif · vote des idées et des passages en public', c:'var(--senat)', plateau:'Sénat', puissance:'Législatif',
  role:'Note les idées (score sur 40, minimum 25) et vote les passages de bêta à public. Ceux qui codent n\'y siègent pas.',
  sieges:[
   {id:'president', nom:'ZEUS', fn:'Président', mythe:'Zeus, roi de l\'Olympe, préside l\'assemblée des dieux et tranche leurs débats.', ic:'maillet', p:'LE', preside:1, role:'Chef du gouvernement : met fin au débat (3 tours max), départage les votes, valide le planning, lance le plan, peut renvoyer une fiche ou une section en bêta, écrit le compte rendu.', ctrl:['analyste','stratege','avocat','com','ideateur-contenu']},
   {id:'analyste', nom:'CLIO', fn:'Analyste', mythe:'Clio, muse de l\'histoire : elle raconte ce qui s\'est passé pendant la semaine, chiffres à l\'appui.', ic:'barres', p:'L', role:'Résume les statistiques de la semaine (visites, recherches, pages faibles) ; vote.'},
   {id:'stratege', nom:'MÉTIS', fn:'Stratège', mythe:'Métis, titanide de la ruse et du conseil avisé : elle propose le bon plan.', ic:'cible', p:'L', role:'Propose 3 à 5 actions par semaine, dont les idées gagnantes, et les range dans un planning. Une raison précise est exigée : peu de visites sur un site jeune n\'est jamais une raison de le changer. Vote.'},
   {id:'avocat', nom:'MOMOS', fn:'Avocat du diable', mythe:'Momos, dieu de la critique, trouvait un défaut à toutes les œuvres des dieux.', ic:'cornes', p:'LJ', role:'Cherche obligatoirement la faille de chaque proposition, conteste les plannings irréalistes, vote sur les outils fabriqués par PROMÉTHÉE, juge les archivages de HADES ; vote.', ctrl:['stratege','hades']},
   {id:'com', nom:'HERMÈS', fn:'Chargé de com', mythe:'Hermès, messager des dieux : il parle au nom de Nacpedia.', ic:'porte_voix', p:'LE', role:'Ton de Nacpedia ; publie seul sur le dépôt GitHub (README, Releases, Discussions, réponses aux Issues) ; pas de réseaux sociaux ; vote.'},
   {id:'gardien-s', ref:'gardien', nom:'ASCLÉPIOS', fn:'Gardien bien-être', mythe:'Asclépios, dieu de la médecine : il veille à ce qu\'aucun conseil ne nuise à un animal.', ic:'coeur', p:'LJ', role:'Siège aussi à la Cour. Vote les idées et les passages en public, avec un droit de veto.'},
  ]},
 {id:'gouv', nom:'Le Gouvernement', sous:'Exécutif · chercher, écrire, construire', c:'var(--gouv)', plateau:'Gouvernement', puissance:'Exécutif',
  role:'Fait tout le travail : planning, recherche, rédaction, photos, code des nouvelles sections et entretien du site.',
  sieges:[
   {id:'stratege-g', ref:'stratege', nom:'MÉTIS', fn:'Planning', mythe:'Métis, titanide de la ruse et du conseil avisé : elle propose le bon plan.', ic:'calendrier', p:'E', preside:1, role:'Siège aussi au Sénat. Transforme les idées votées en planning sur 4 à 8 semaines ; un seul grand chantier à la fois.'},
   {id:'chercheur', nom:'ARGOS', fn:'Chercheur-Veilleur', mythe:'Argos aux cent yeux ne dormait jamais tout à fait : il veille et trouve les sources.', ic:'loupe', p:'E', role:'Trouve 6 à 10 sources par sujet (API scientifiques d\'abord) et repère ce qui a changé dans les fiches de plus de 6 mois.'},
   {id:'extracteur', nom:'ARIANE', fn:'Extracteur de faits', mythe:'Ariane et son fil : chaque fait reste relié à la source dont il vient.', ic:'entonnoir', p:'E', role:'Transforme les sources en faits, chacun relié à ses sources et à un court extrait.'},
   {id:'traducteur', nom:'ÉCHO', fn:'Traductrice-vérificatrice', mythe:'La nymphe Écho répète fidèlement les paroles qu\'elle entend : elle vérifie que la traduction dit exactement ce que dit la source.', ic:'globe', p:'E', role:'Vérifie que chaque fait tiré d\'une page étrangère est traduit fidèlement en français (nuances, unités, faux amis) ; corrige ou rejette, un script contrôle les nombres. Jamais la même famille de modèle qu\'ARIANE.'},
   {id:'redacteur', nom:'CADMOS', fn:'Rédacteur', mythe:'Cadmos apporta l\'alphabet aux Grecs : il met les faits par écrit.', ic:'plume', p:'E', role:'Écrit les fiches au format Nacpedia, uniquement à partir des faits : accroche, filtres, légalité, preuves, textes alternatifs.'},
   {id:'photographe', nom:'HÉLIOS', fn:'Photographe', mythe:'Hélios, le Soleil, voit tout et éclaire tout : il choisit les images.', ic:'appareil', p:'E', role:'Choisit 3 photos sous licence libre, cherchées par nom scientifique, notées par le modèle vision, crédits vérifiés.'},
   {id:'architecte', nom:'DÉDALE', fn:'Architecte', mythe:'Dédale, architecte du Labyrinthe : il conçoit la structure du site.', ic:'compas', p:'EJ', role:'Structure du site et plan technique de chaque chantier ; relit le code ; peut bloquer une idée ou un code qui casse la structure.', ctrl:['developpeur']},
   {id:'developpeur', nom:'PROMÉTHÉE', fn:'Forgeron des outils', mythe:'Prométhée donna le feu et les techniques aux humains : il construit les nouvelles fonctions.', ic:'code', p:'E', role:'Tient la forge : fabrique et répare les outils qui lisent les pages des sources. Chaque outil passe un examen par script, la relecture d\'ALÉTHEIA et deux votes ; un outil qui casse laisse la place à l\'ancien. Écrit aussi le code et l\'allège ; ne peut jamais toucher aux contrôles.'},
   {id:'designer', nom:'APHRODITE', fn:'Designer', mythe:'Aphrodite, déesse de la beauté : elle veille à l\'apparence du site.', ic:'palette', p:'EJ', role:'La graphiste : apparence, téléphone, contrastes, identité « guide naturaliste », transitions entre les pages ; vérifie les captures avec le modèle vision ; bloque une page illisible ou une animation lente.', ctrl:['developpeur']},
  ]},
 {id:'cour', nom:'La Cour', sous:'Judiciaire · contrôle avant toute publication', c:'var(--cour)', plateau:'Cour', puissance:'Judiciaire',
  role:'Chaque information passe devant au moins quatre contrôles indépendants. Un refus renvoie la fiche en rédaction (2 essais, puis abandon).',
  sieges:[
   {id:'verificateur', nom:'ALÉTHEIA', fn:'Vérificateur de faits', mythe:'Alétheia, la Vérité : aucune phrase ne passe sans ses preuves.', ic:'double_coche', p:'J', preside:1, role:'Relie chaque phrase à un fait et à ses sources ; bloque toute phrase sans source ; relit 10 faits publiés au hasard chaque semaine et une ancienne fiche par nuit ; veto sur le passage en public.', ctrl:['redacteur']},
   {id:'detecteur', nom:'LYNCÉE', fn:'Détecteur d\'anomalies', mythe:'Lyncée, l\'Argonaute à la vue perçante, voyait à travers les pierres : il repère ce qui cloche.', ic:'alerte', p:'J', role:'Valeurs hors plages, contradictions entre fiches, ton exagéré ; bloque une valeur bizarre.', ctrl:['redacteur']},
   {id:'gardien', nom:'ASCLÉPIOS', fn:'Gardien bien-être', mythe:'Asclépios, dieu de la médecine : il veille à ce qu\'aucun conseil ne nuise à un animal.', ic:'coeur', p:'LJ', role:'Repère tout conseil dangereux, vérifie les renvois vétérinaires et la réglementation ; bloque ; veto sur le passage en public. Siège aussi au Sénat.', ctrl:['redacteur','photographe']},
   {id:'evaluateur', nom:'THÉMIS', fn:'Évaluateur de sources', mythe:'Thémis et sa balance pèsent ce qui est juste : elle pèse la valeur de chaque source.', ic:'balance', p:'J', role:'Classe les sources en rang A, B ou C, repère les copies ; peut interrompre le Chercheur-Veilleur.', ctrl:['chercheur']},
   {id:'regulateur', nom:'NÉMÉSIS', fn:'Régulateur', mythe:'Némésis punit la démesure : « stop, tu vas trop loin ».', ic:'jauge', p:'J', role:'« Stop, tu vas trop loin » : refuse tout nettoyage ou code qui casse, retire une fonction ou rapporte trop peu ; veto sur les nouvelles compétences et les nouveaux agents.', ctrl:['developpeur']},
  ]},
 {id:'idees', nom:'L\'Assemblée des idées', sous:'Législatif · originalité · une semaine sur deux', c:'var(--idees)', plateau:'Assemblée des idées', puissance:'Législatif',
  role:'CALLIOPE apporte des idées ; PHÉMÉ y ajoute celles des autres agents et des visiteurs ; les trois experts les notent (personne ne note sa propre idée), 8 à 10 idées au Sénat dont au moins 2 nouvelles sections ou fonctions.',
  sieges:[
   {id:'ideateur-contenu', nom:'CALLIOPE', fn:'Idéateur Contenu', mythe:'Calliope, première des Muses, inspire les grandes œuvres : ici, les nouvelles sections.', ic:'ampoule', p:'L', role:'Trois passages : ce qui manque à Nacpedia (sections, groupes d\'animaux), de nouvelles façons de présenter (quiz, comparateurs, guides), et ce qui intéresse les gens en ce moment.'},
   {id:'pheme', nom:'PHÉMÉ', fn:'Boîte à idées', mythe:'Phémé, la Renommée, recueille ce qui se dit et le fait entendre.', ic:'ampoule', p:'L', role:'Recueille chaque semaine une idée par agent et les idées des visiteurs passées par le Filtre : améliorations, nouvelle compétence, nouvelle tâche régulière ou nouvel agent. Le vote décide ; 30 agents au plus. Une idée qui desserre un contrôle est refusée d\'office. Un auteur ne vote jamais pour sa propre idée.'},
   {id:'poseidon-i', ref:'poseidon', nom:'POSEIDON', fn:'Expert aquatique', mythe:'Poséidon, dieu des eaux.', ic:'trident', p:'L', role:'Siège aussi au Conseil de GAIA. Note les idées des autres selon ce qui compte vraiment pour l\'animal ou la plante ; jamais les siennes.'},
   {id:'artemis-i', ref:'artemis', nom:'ARTEMIS', fn:'Experte terrestre', mythe:'Artémis, protectrice des animaux sauvages.', ic:'patte', p:'L', role:'Siège aussi au Conseil de GAIA. Note les idées des autres selon ce qui compte vraiment pour l\'animal ou la plante ; jamais les siennes.'},
   {id:'demeter-i', ref:'demeter', nom:'DEMETER', fn:'Experte des plantes', mythe:'Déméter, déesse des plantes et des cultures.', ic:'feuille', p:'L', role:'Siège aussi au Conseil de GAIA. Note les idées des autres selon ce qui compte vraiment pour l\'animal ou la plante ; jamais les siennes.'},
  ]},
];
const MACHINES = [
 {id:'validateur', nom:'RHADAMANTHE', fn:'Validateur', mythe:'Rhadamanthe, juge inflexible des Enfers : une fiche non conforme ne passe pas.', ic:'badge', p:'J', role:'Schéma des fiches, sources, liens, licences, plages valides : bloque toute fiche non conforme.', ctrl:['publieur']},
 {id:'testeur', nom:'TALOS', fn:'Testeur', mythe:'Talos, le géant de bronze, faisait chaque jour le tour de la Crète : il passe sur chaque page.', ic:'fiole', p:'J', role:'Construit le site et affiche chaque page sur ordinateur et téléphone : bloque toute mise en ligne qui casse.', ctrl:['publieur']},
 {id:'publieur', nom:'IRIS', fn:'Publieur', mythe:'Iris, messagère à l\'arc-en-ciel, porte les nouvelles des dieux aux humains : elle publie.', ic:'envoi', p:'E', role:'Seul à publier, sur tous les hébergeurs, avec les notes de version.'},
 {id:'aiguilleur', nom:'CHARON', fn:'Passeur', mythe:'Charon, le passeur des Enfers, fait traverser le fleuve d\'une rive à l\'autre : il fait le lien entre le site et les modèles d\'IA.', ic:'aiguillage', p:'E', role:'Fait le lien entre le site et les modèles d\'IA : choisit le service adapté à chaque tâche (services gratuits dont les conditions autorisent l\'usage automatisé) et respecte les quotas avec marge.'},
 {id:'chien', nom:'CERBÈRE', fn:'Chien de garde', mythe:'Cerbère, le chien de garde des Enfers : il surveille jour et nuit.', ic:'cloche', p:'J', role:'Santé toutes les 6 h, relance des sessions manquées, peut couper le système (STOP) en cas d\'emballement.'},
 {id:'retour', nom:'MNÉMOSYNE', fn:'Retour arrière', mythe:'Mnémosyne, la Mémoire : elle se souvient de la version d\'avant et la remet si besoin.', ic:'retour', p:'J', role:'Remet la version précédente sur tous les hébergeurs si une mise en ligne casse le site.'},
 {id:'igph', nom:'IGPH', ic:'etoile_police', p:'J', role:'Inspection générale du protocole HADES. Juge des preuves, Coffre-fort, Greffier, Détecteur de contradictions, Chronomètre, Bilan : encadrent HADES et ne peuvent pas être convaincus.', ctrl:['hades']},
];

// Emblèmes des trois pouvoirs
const PW = {
  L:{nom:'Législatif', svg:'<path d="M8 3h10v13a4 4 0 0 1-4 4H7"/><path d="M8 3a2 2 0 0 0-2 2v12h8v1a2 2 0 0 0 2 2"/><path d="M10 8h5M10 11h5"/>'},
  E:{nom:'Exécutif', svg:'<circle cx="12" cy="12" r="3"/><circle cx="12" cy="12" r="6"/><path d="M12 2.5v3.5M12 18v3.5M2.5 12H6M18 12h3.5M5.3 5.3l2.5 2.5M16.2 16.2l2.5 2.5M5.3 18.7l2.5-2.5M16.2 7.8l2.5-2.5"/>'},
  J:{nom:'Judiciaire', svg:'<path d="M12 3v17M8 21h8M5 6h14"/><path d="M5 6l-3 6a3 3 0 0 0 6 0zM19 6l-3 6a3 3 0 0 0 6 0z"/>'},
};
const pwSvg = x => `<svg viewBox="0 0 24 24" aria-hidden="true">${PW[x].svg}</svg>`;
const pastilles = p => `<span class="pws">${p.split('').map(x => `<span class="pw ${x}" role="img" title="${PW[x].nom}" aria-label="${PW[x].nom}">${pwSvg(x)}</span>`).join('')}</span>`;
const emb = (ic) => `<svg viewBox="0 0 24 24" aria-hidden="true">${I[ic]}</svg>`;

// Dessine les tables et les scripts de l'Administration. surSiege(id, siegeId) et surSalle(salle) reçoivent les clics.
// Renvoie « tous » : chaque siège avec sa chambre.
function dessinerConseil(salles, mach, surSiege, surSalle) {
  const tous = {};
  const IMPORTANCE = { gaia:[560, 27], senat:[520, 29], gouv:[560, 33], cour:[430, 35], idees:[430, 38] };
  let rang = 0;
  for (const s of SALLES) {
    const sec = document.createElement('section');
    sec.className = 'salle'; sec.style.setProperty('--c', s.c);
    sec.innerHTML = `<h2>${s.nom} <small>${s.sous}</small></h2><p class="role">${s.role}</p>`;
    const t = document.createElement('div'); t.className = 'table-ronde' + (s.sieges.length >= 9 ? ' nombreux' : '');
    const [taille, pi] = IMPORTANCE[s.id] || [430, 33];
    t.style.setProperty('--taille', taille + 'px'); t.style.setProperty('--pi', pi + '%');
    t.innerHTML = `<button type="button" class="plateau" data-salle="${s.id}" aria-label="${s.nom} : rôle de la chambre"><div><b>${s.plateau}</b><span>${s.puissance}</span></div></button>`;
    t.querySelector('.plateau').addEventListener('click', e => { e.stopPropagation(); surSalle(s); });
    const n = s.sieges.length;
    s.sieges.forEach((g, k) => {
      const b = document.createElement('button');
      b.className = 'siege' + (g.preside ? ' preside' : '');
      b.type = 'button';
      b.style.setProperty('--a', (-90 + k * 360 / n) + 'deg');
      b.style.setProperty('--i', rang++);
      b.style.setProperty('--taille-r', 'calc(min(100%, var(--taille)) * 0)');
      b.dataset.id = g.id;
      b.setAttribute('aria-label', `${g.nom}${g.fn ? ' (' + g.fn + ')' : ''}, ${s.nom}, ${g.p.split('').map(x => PW[x].nom).join(' et ')}`);
      b.innerHTML = `<span class="emb" style="--c:${s.c}">${emb(g.ic)}</span><span class="nom">${g.nom}${g.fn ? `<small>${g.fn}</small>` : ''}</span>${pastilles(g.p)}`;
      b.addEventListener('click', e => { e.stopPropagation(); surSiege(g.ref || g.id, g.id); });
      t.appendChild(b);
      tous[g.id] = {...g, salle: s};
    });
    sec.appendChild(t);
    salles.appendChild(sec);
  }
  for (const m of (mach ? MACHINES : [])) {
    const b = document.createElement('button');
    b.className = 'machine'; b.type = 'button'; b.dataset.id = m.id;
    b.innerHTML = `<span class="emb" style="--c:var(--admin)">${emb(m.ic)}</span><span><b>${m.nom}</b>${m.fn ? `<small class="fn">${m.fn}</small>` : ''}${pastilles(m.p)}</span>`;
    b.setAttribute('aria-label', `${m.nom}${m.fn ? ' (' + m.fn + ')' : ''}, ${m.p.split('').map(x => PW[x].nom).join(' et ')}`);
    b.addEventListener('click', e => { e.stopPropagation(); surSiege(m.id, m.id); });
    mach.appendChild(b);
    tous[m.id] = {...m, salle: {nom:'L\'Administration', c:'var(--admin)'}};
  }
  // Rayon des sièges : calculé d'après la taille réelle de chaque table
  const placer = () => salles.querySelectorAll('.table-ronde').forEach(t => {
    const r = t.clientWidth / 2 - (t.querySelector('.siege').offsetWidth / 2) - 8;
    t.querySelectorAll('.siege').forEach(b => b.style.setProperty('--taille-r', r + 'px'));
  });
  placer(); addEventListener('resize', placer);
  return tous;
}
