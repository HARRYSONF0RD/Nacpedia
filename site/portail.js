// --- Catalogues : feuille de route de la structure du site ---
// Structure : milieu (colonne) → règne → type → sous-catégories. Les catégories sans fiche
// apparaissent grisées « bientôt » ; les comptes ne sont JAMAIS codés en dur, toujours
// recalculés depuis les données.
//  - sousCategories: 'familles' → familles calculées depuis les données (tri alphabétique,
//    le tri « scientifique »), chacune dépliable en genres.
//  - sousCategories: [...] → liste anticipée, dans un ordre voulu (non re-triée).
//  - sansType / libelle → une seule entrée pour tout le règne (ex. « Toutes les plantes »,
//    classées par famille botanique puis genre) ; enfants → sous-types imbriqués.
const CATALOGUE_AQUARIOPHILIE = {
  'Eau douce': {
    'Animaux': {
      'Animaux': { sansType: true, libelle: 'Tous les animaux', enfants: {
        'Poisson': { sousCategories: 'familles' },
        'Crustacé': { sousCategories: 'familles' },
        'Mollusques': { sousCategories: 'familles' }
      } }
    },
    'Plantes': {
      'Plantes': { sousCategories: 'familles', sansType: true, libelle: 'Toutes les plantes' }
    }
  },
  'Eau salée': {
    'Animaux': {
      'Poisson': { sousCategories: ['Poisson-clown', 'Poisson-chirurgien', 'Labridés', 'Poisson-ange'] },
      'Crustacés': { sousCategories: ['Crevettes de récif', 'Crabes'] },
      'Coraux': { sousCategories: ['Coraux durs (SPS/LPS)', 'Coraux mous'] }
    },
    'Plantes': {
      'Macro-algues': { sousCategories: null }
    }
  }
};

// Terrariophilie : "milieu" = climat du terrarium (désertique / tropical / tempéré).
const CATALOGUE_TERRARIOPHILIE = {
  // Une grande catégorie = un wiki ; le climat du terrarium (désertique / tropical / tempéré) est un filtre du wiki.
  // Chaque catégorie a deux sous-catégories : Animaux et Plantes (les plantes viendront plus tard).
  'Reptiles': {
    'Animaux': {
      'Gecko': { sousCategories: 'familles' },
      'Lézard': { sousCategories: 'familles' },
      'Caméléon': { sousCategories: 'familles' },
      'Serpent': { sousCategories: 'familles' },
      'Tortue': { sousCategories: 'familles' }
    },
    'Plantes': { 'Plantes de terrarium': { sousCategories: null } }
  },
  'Amphibiens': {
    'Animaux': {
      'Grenouille': { sousCategories: 'familles' },
      'Salamandre': { sousCategories: 'familles' },
      'Triton': { sousCategories: 'familles' }
    },
    'Plantes': { 'Plantes de terrarium': { sousCategories: null } }
  },
  'Invertébrés': {
    'Animaux': {
      'Phasme': { sousCategories: 'familles' },
      'Mante': { sousCategories: 'familles' },
      'Blatte': { sousCategories: 'familles' },
      'Coléoptère': { sousCategories: 'familles' },
      'Fourmi': { sousCategories: 'familles' }
    },
    'Plantes': { 'Plantes de terrarium': { sousCategories: null } }
  }
};

// Mammifères / Oiseaux : "milieu" = grand groupe d'animaux, "regne" = classe, "type" = espèce courante.
const CATALOGUE_MAMMIFERES = {
  'Rongeurs': {
    'Mammifères': {
      'Hamster': { sousCategories: 'familles' },
      'Gerbille': { sousCategories: 'familles' },
      'Souris': { sousCategories: 'familles' },
      'Rat': { sousCategories: 'familles' },
      'Cochon d\'Inde': { sousCategories: 'familles' },
      'Chinchilla': { sousCategories: 'familles' },
      'Dègue du Chili': { sousCategories: 'familles' },
      'Écureuil de Corée': { sousCategories: 'familles' }
    }
  },
  'Lagomorphes': {
    'Mammifères': {
      'Lapin nain': { sousCategories: 'familles' }
    }
  },
  'Autres petits mammifères': {
    'Mammifères': {
      'Furet': { sousCategories: 'familles' },
      'Hérisson pygmée africain': { sousCategories: 'familles' },
      'Phalanger volant': { sousCategories: 'familles' }
    }
  }
};

const CATALOGUE_OISEAUX = {
  'Oiseaux de cage et de volière': {
    'Oiseaux': {
      'Canari': { sousCategories: 'familles' },
      'Diamant mandarin': { sousCategories: 'familles' },
      'Moineau du Japon': { sousCategories: 'familles' },
      'Pinson': { sousCategories: 'familles' }
    }
  },
  'Perruches et perroquets': {
    'Oiseaux': {
      'Perruche ondulée': { sousCategories: 'familles' },
      'Inséparable': { sousCategories: 'familles' },
      'Calopsitte élégante': { sousCategories: 'familles' },
      'Perruche à collier': { sousCategories: 'familles' },
      'Perroquet gris du Gabon': { sousCategories: 'familles' },
      'Perruche de Bourke': { sousCategories: 'familles' },
      'Perruche omnicolore': { sousCategories: 'familles' },
      'Perruche turquoisine': { sousCategories: 'familles' },
      'Conure à joues vertes': { sousCategories: 'familles' },
      'Perroquet youyou': { sousCategories: 'familles' }
    }
  },
  'Autres oiseaux': {
    'Oiseaux': {
      'Colombe': { sousCategories: 'familles' },
      'Caille de Chine': { sousCategories: 'familles' },
      'Poule naine': { sousCategories: 'familles' }
    }
  }
};
// --- Configuration par hobby : quel catalogue, quelles données, quelle page wiki ---
const CONFIG_HOBBIES = {
  aquariophilie: {
    catalogue: CATALOGUE_AQUARIOPHILIE,
    fichiersDonnees: ['donnees/poisson.json', 'donnees/plantes.json'],
    pageWiki: 'wiki-eau-douce.html'
  },
  terrariophilie: {
    catalogue: CATALOGUE_TERRARIOPHILIE,
    fichiersDonnees: ['donnees/terrarium.json', 'donnees/invertebres.json', 'donnees/amphibiens.json'],
    pageWiki: 'wiki-reptiles.html',
        pagesMilieu: { 'Reptiles': 'wiki-reptiles.html', 'Amphibiens': 'wiki-amphibiens.html', 'Invertébrés': 'wiki-invertebres.html' },
    // Bloc « Animaux » = fiches dont le règne porte le nom de la catégorie ; bloc « Plantes » = règne Plantes
    regneDeBloc: (milieu, bloc) => bloc === 'Animaux' ? milieu : bloc
  },
  mammiferes: { catalogue: CATALOGUE_MAMMIFERES, fichiersDonnees: ['donnees/mammiferes.json'], pageWiki: 'wiki-mammiferes.html' },
  oiseaux: { catalogue: CATALOGUE_OISEAUX, fichiersDonnees: ['donnees/oiseaux.json'], pageWiki: 'wiki-oiseaux.html' }
};

const HOBBIES = [
  {
    id: 'aquariophilie',
    image: 'images/Apistogramma-cacatuoides-couple.jpg',
    nom: 'Aquariophilie',
    description: 'Poissons, crustacés et plantes d\'aquarium',
    disponible: true
  },
  {
    id: 'terrariophilie',
    image: 'images/terrario-portail.jpg',
    nom: 'Terrariophilie',
    description: 'Reptiles, amphibiens et invertébrés de terrarium',
    disponible: true,
    sansBadgeBeta: true // décision du fondateur (2026-12-14) : plus de badge « Bêta » sur la section ; les fiches bêta gardent le leur
  },
  {
    id: 'mammiferes',
    image: 'images/portail-mammiferes.jpg',
    nom: 'Petits mammifères',
    description: 'Hamsters, lapins, cochons d\'Inde et autres compagnons',
    disponible: true
  },
  {
    id: 'oiseaux',
    image: 'images/portail-oiseaux.jpg',
    nom: 'Oiseaux',
    description: 'Perruches, canaris, diamants mandarins et autres oiseaux de compagnie',
    disponible: true
  }
];

const vueAccueil = document.getElementById('vue-accueil');
const vueHobby = document.getElementById('vue-hobby');
const grilleHobbies = document.getElementById('grille-hobbies');
const colonnesMilieux = document.getElementById('colonnes-milieux');
const hobbyEyebrow = document.getElementById('hobby-eyebrow');
const hobbyTitre = document.getElementById('hobby-titre');
const hobbySoustitre = document.getElementById('hobby-soustitre');
const btnRetourAccueil = document.getElementById('btn-retour-accueil');

// 1. Rendu des grandes catégories (accueil)
// Toutes les sections sont ouvertes à tous ; une section dont toutes les fiches sont en version bêta porte un badge « Bêta ».
const accessible = (h) => h.disponible;

function rendreHobbies() {
  grilleHobbies.innerHTML = HOBBIES.map(h => `
    <div class="carte-hobby${accessible(h) ? '' : ' desactivee'}" data-id="${h.id}" role="button" tabindex="${accessible(h) ? 0 : -1}" aria-label="${h.nom}"${accessible(h) ? '' : ' aria-disabled="true"'}>
      ${accessible(h) ? (h.tousBeta ? '<span class="badge-bientot badge-beta-carte">Bêta</span>' : '') : '<span class="badge-bientot">Bientôt</span>'}
      <img class="icone-photo" src="${h.image}" alt="${h.nom}" loading="lazy" decoding="async">
      <h2>${h.nom}</h2>
      <p>${h.description}</p>
    </div>
  `).join('');
}

grilleHobbies.addEventListener('keydown', (evenement) => {
  if ((evenement.key === 'Enter' || evenement.key === ' ') && evenement.target.classList.contains('carte-hobby')) {
    evenement.preventDefault();
    evenement.target.click();
  }
});

// Transition thématique (transition.js) si le thème en a une ; sinon changement direct.
const avecTransition = (theme, action) => {
  if (window.NacTransition && window.NacTransition.theme(theme) && !window.NacTransition.occupe()) window.NacTransition.jouer(theme, action); else action();
};

grilleHobbies.addEventListener('click', (evenement) => {
  const carte = evenement.target.closest('.carte-hobby');
  if (!carte) return;
  const hobby = HOBBIES.find(h => h.id === carte.dataset.id);
  if (!hobby || !accessible(hobby)) return; // "Bientôt disponible" : pas encore cliquable
  avecTransition(hobby.id, () => afficherHobby(hobby));
});

// Données d'un hobby : téléchargées une seule fois, dès le survol (ou le focus) de sa carte,
// pour que le clic affiche les catégories sans attendre.
const donneesHobby = {};
function chargerHobby(id) {
  return donneesHobby[id] || (donneesHobby[id] = Promise.all(CONFIG_HOBBIES[id].fichiersDonnees.map(f => fetch(f).then(r => r.json())))
    .then(jeux => jeux.flat())
    .catch(e => { delete donneesHobby[id]; throw e; }));
}
['pointerover', 'focusin'].forEach(type => grilleHobbies.addEventListener(type, (evenement) => {
  const carte = evenement.target.closest('.carte-hobby:not(.desactivee)');
  if (carte) chargerHobby(carte.dataset.id).catch(() => {});
}));

function lienOuIndisponible(classe, libelle, chemin, count, pageWiki) {
  if (count > 0) {
    const url = `${pageWiki}?filtre=${encodeURIComponent(chemin)}`;
    return `<a class="${classe}" href="${url}">${libelle} <span class="mini-compte">(${count})</span></a>`;
  }
  return `<span class="${classe} indisponible">${libelle} <span class="mini-compte">bientôt</span></span>`;
}
// Rend la liste des familles (calculées ou anticipées) sous un type, repliée par défaut ;
// chaque famille se déplie à son tour en genres.
const triFr = (a, b) => a.localeCompare(b, 'fr');
function rendreSousCategories(data, milieu, regne, type, config, pageWiki) {
  const dansType = data.filter(p => p.milieu === milieu && p.regne === regne && (config.sansType || p.type === type));
  const noms = config.sousCategories === 'familles' ? [...new Set(dansType.map(p => p.famille))].sort(triFr)
    : Array.isArray(config.sousCategories) ? config.sousCategories // ordre voulu, non re-trié
    : [];
  if (noms.length === 0) return '';

  const items = noms.map(nom => {
    const fiches = dansType.filter(p => p.famille === nom);
    const lien = lienOuIndisponible('item-famille', nom, `famille:${nom}`, fiches.filter(p => !p.verrouille).length, pageWiki);
    const genres = [...new Set(fiches.map(p => p.genre).filter(Boolean))].sort(triFr);
    if (genres.length === 0) return `<li>${lien}</li>`;
    const itemsGenres = genres.map(g => {
      const n = fiches.filter(p => p.genre === g && !p.verrouille).length;
      return `<li>${lienOuIndisponible('item-famille', g, `genre:${g}`, n, pageWiki)}</li>`;
    }).join('');
    return `<li class="item-type-ligne depliable">
      <div class="item-type-entete"><button type="button" class="bouton-depli" aria-label="Voir les genres" title="Voir les genres" aria-expanded="false"><svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="m9 6 6 6-6 6"/></svg></button>${lien}</div>
      <ul class="sous-liste-familles">${itemsGenres}</ul>
    </li>`;
  }).join('');

  return `<ul class="sous-liste-familles">${items}</ul>`;
}
// Rend une ligne de catégorie : lien + (si besoin) sous-liste dépliable.
// `enfants` = sous-types (ex: "Tous les animaux" → Poisson / Crustacé / Mollusques),
// chacun rendu récursivement avec ses propres familles puis genres.
function rendreItemType(data, milieu, regne, type, sousConfig, pageWiki) {
  const dansRegne = p => p.milieu === milieu && p.regne === regne;
  const count = data.filter(p => dansRegne(p) && !p.verrouille && (sousConfig.sansType || p.type === type)).length;
  const libelle = sousConfig.sansType
    ? lienOuIndisponible('item-type', sousConfig.libelle || type, `regne:${regne}`, count, pageWiki)
    : lienOuIndisponible('item-type', type, `type:${type}`, count, pageWiki);

  let sousListe;
  if (sousConfig.enfants) {
    const enfants = Object.entries(sousConfig.enfants)
      .map(([t, c]) => rendreItemType(data, milieu, regne, t, c, pageWiki)).join('');
    sousListe = `<ul class="sous-liste-familles">${enfants}</ul>`;
  } else {
    sousListe = rendreSousCategories(data, milieu, regne, type, sousConfig, pageWiki);
  }
  const aSousListe = sousListe !== '';

  return `
    <li class="item-type-ligne${aSousListe ? ' depliable' : ''}">
      <div class="item-type-entete">
        ${aSousListe ? '<button type="button" class="bouton-depli" aria-label="Voir le détail" title="Voir le détail" aria-expanded="false"><svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="m9 6 6 6-6 6"/></svg></button>' : ''}
        ${libelle}
      </div>
      ${sousListe}
    </li>
  `;
}
// 2. Rendu de la vue détail d'un hobby (colonnes par milieu)
function afficherHobby(hobby) {
  document.body.dataset.theme = hobby.id;
  hobbyEyebrow.textContent = hobby.nom;
  hobbyTitre.textContent = hobby.nom;
  hobbySoustitre.textContent = 'Choisis un milieu, puis affine par catégorie (clique sur la flèche à gauche de chaque catégorie pour déplier ses sous-catégories).';

  const config = CONFIG_HOBBIES[hobby.id];
  const pageWiki = config.pageWiki;

  chargerHobby(hobby.id)
    .then(data => {
      colonnesMilieux.innerHTML = Object.entries(config.catalogue).map(([milieu, regnes]) => {
        const totalMilieu = data.filter(p => p.milieu === milieu).length;

        const blocsRegne = Object.entries(regnes).map(([regne, types]) => {
          const pageRegne = (config.pagesMilieu && config.pagesMilieu[milieu]) || pageWiki;
          const regneDonnees = config.regneDeBloc ? config.regneDeBloc(milieu, regne) : regne;
          const items = Object.entries(types).map(([type, sousConfig]) => rendreItemType(data, milieu, regneDonnees, type, sousConfig, pageRegne)).join('');
          return `
            <div class="bloc-regne">
              <h3>${regne}</h3>
              <ul class="liste-types">${items}</ul>
            </div>
          `;
        }).join('');

        // Milieu qui contient toute la collection : lien vers le wiki sans filtre ; sinon wiki filtré sur ce milieu.
        const pageColonne = (config.pagesMilieu && config.pagesMilieu[milieu]) || pageWiki;
        const urlMilieu = totalMilieu === 0 ? null
          : pageColonne !== pageWiki || totalMilieu === data.length ? pageColonne : `${pageWiki}?filtre=${encodeURIComponent('milieu:' + milieu)}`;

        return `
          <div class="colonne-milieu${totalMilieu === 0 ? ' vide' : ''}">
            ${urlMilieu
              ? `<a class="titre-milieu" href="${urlMilieu}"><span>${milieu}</span><span class="mini-compte">${totalMilieu}</span></a>`
              : `<button type="button" class="titre-milieu" disabled><span>${milieu}</span><span class="mini-compte">bientôt</span></button>`
            }
            ${blocsRegne}
          </div>
        `;
      }).join('');

      vueAccueil.style.display = 'none';
      vueHobby.style.display = 'block';
      window.scrollTo(0, 0);
    })
    .catch(e => console.error('Chargement du hobby impossible :', e));
}

// Déplie/replie la liste des familles sous un type au clic sur ▸
colonnesMilieux.addEventListener('click', (evenement) => {
  const bouton = evenement.target.closest('.bouton-depli');
  if (!bouton) return;
  const ligne = bouton.closest('.item-type-ligne');
  ligne.classList.toggle('ouvert');
  bouton.setAttribute('aria-expanded', ligne.classList.contains('ouvert'));
});

btnRetourAccueil.addEventListener('click', () => {
  avecTransition(document.body.dataset.theme, () => {
    delete document.body.dataset.theme;
    vueHobby.style.display = 'none';
    vueAccueil.style.display = 'block';
  });
});

// Démarrage : résumé léger par hobby (nombre de fiches, fiches bêta) au lieu de télécharger toutes les fiches.
fetch('donnees/resume.json').then(r => r.json()).catch(() => ({})).then((resume) => {
  for (const h of HOBBIES) {
    const r = resume[h.id] || { total: 0, tousBeta: false };
    h.tousBeta = !!r.tousBeta && !h.sansBadgeBeta;
  }
  rendreHobbies();
});