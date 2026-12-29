// --- Wiki (commun à toutes les pages wiki-*.html) ---
// Chaque page déclare ses sources via `window.SOURCES_DONNEES` avant de charger app.js
// (défaut : poisson + plantes, wiki eau douce). Les fichiers d'une même page sont fusionnés ;
// le rendu de la fiche détail dépend du champ "regne" (voir RENDUS plus bas).

// --- Recherche tolérante aux fautes de frappe ---
const normaliser = (texte) => String(texte || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().trim();
const toleranceAcceptee = (longueur) => longueur <= 3 ? 0 : longueur <= 5 ? 1 : longueur <= 9 ? 2 : 3;

// Distance de Levenshtein bornée : renvoie vrai si distance(a, b) <= max (deux lignes seulement, arrêt anticipé).
function procheDe(a, b, max) {
  if (Math.abs(a.length - b.length) > max) return false;
  let prec = Array.from({ length: b.length + 1 }, (_, j) => j);
  for (let i = 1; i <= a.length; i++) {
    const cour = [i];
    let minLigne = i;
    for (let j = 1; j <= b.length; j++) {
      cour[j] = Math.min(prec[j] + 1, cour[j - 1] + 1, prec[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
      if (cour[j] < minLigne) minLigne = cour[j];
    }
    if (minLigne > max) return false;
    prec = cour;
  }
  return prec[b.length] <= max;
}

// --- Petits gabarits HTML partagés par les fiches détail ---
const ligne = (label, valeur) => `<p><strong>${label} :</strong> ${valeur}</p>`;
const grille = (paires) => `<div class="info-grid">${paires.map(([label, valeur]) =>
  `<div class="info-item"><span class="label">${label}</span><span class="value">${valeur}</span></div>`).join('')}</div>`;
const lienExterne = (lien) => lien ? ` — <a href="${lien}" target="_blank" rel="noopener noreferrer">${lien}</a>` : '';
// --- Icônes SVG (trait 2px, style Lucide) : remplacent les emojis des titres de section ---
const svg = (d) => `<svg class="ico" viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">${d}</svg>`;
const ICONES = {
  '🌍': svg('<circle cx="12" cy="12" r="10"/><path d="M2 12h20"/><path d="M12 2a15 15 0 0 1 0 20 15 15 0 0 1 0-20z"/>'),
  '🤝': svg('<path d="M17 21v-2a4 4 0 0 0-4-4H7a4 4 0 0 0-4 4v2"/><circle cx="10" cy="7" r="4"/><path d="M21 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/>'),
  '📏': svg('<path d="M21.3 15.3 8.7 2.7a1 1 0 0 0-1.4 0L2.7 7.3a1 1 0 0 0 0 1.4l12.6 12.6a1 1 0 0 0 1.4 0l4.6-4.6a1 1 0 0 0 0-1.4z"/><path d="m7.5 10.5 2 2"/><path d="m10.5 7.5 2 2"/><path d="m13.5 4.5 2 2"/><path d="m4.5 13.5 2 2"/>'),
  '🚰': svg('<path d="M12 22a7 7 0 0 0 7-7c0-2-1-3.9-3-5.5s-3.5-4-4-6.5c-.5 2.5-2 4.9-4 6.5C6 11.1 5 13 5 15a7 7 0 0 0 7 7z"/>'),
  '🪴': svg('<path d="M11 20A7 7 0 0 1 9.8 6.1C15.5 5 17 4.48 19 2c1 2 2 4.18 2 8 0 5.5-4.78 10-10 10z"/><path d="M2 21c0-3 1.85-5.36 5.08-6C9.5 14.52 12 13 13 12"/>'),
  '🌡️': svg('<path d="M14 4v10.54a4 4 0 1 1-4 0V4a2 2 0 0 1 4 0z"/>'),
  '🏠': svg('<path d="m3 9 9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><path d="M9 22V12h6v10"/>'),
  '📚': svg('<path d="M4 19.5v-15A2.5 2.5 0 0 1 6.5 2H20v20H6.5a2.5 2.5 0 0 1 0-5H20"/>'),
  '⚠️': svg('<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3z"/><path d="M12 9v4"/><path d="M12 17h.01"/>')
};
const habiller = (html) => html.replace(/<h3>(🌍|🤝|📏|🚰|🪴|🌡️|🏠|📚) /g, (m, e) => `<h3>${ICONES[e]}`);

const origine = (f) => `<h3>🌍 Origine &amp; biotope</h3>${ligne('Région d\'origine', f.origine.region)}${ligne('Biotope naturel', f.origine.biotope)}`;
const comportement = (c, libelleGroupe) => `<h3>🤝 Comportement &amp; cohabitation</h3>${ligne('Sociabilité', c.sociabilite)}${ligne(libelleGroupe, c.tailleGroupe)}${ligne('Cohabitation', c.cohabitation)}`;
const texteLibre = (titre, valeur, renforce) => `<h3>${titre}</h3><p>${valeur}</p>` + (renforce ? '<p><em>Appui partiel, validé par vote renforcé.</em></p>' : '');
// Champ sans source de rang A, validé par le Sénat renforcé (règle d'or 1) : la mention est publique.
const voteRenforce = (f, champ) => ((f.sources || {}).informations || []).some(s => (s.senat || []).some(d => d.champ === champ && d.renforce));
// Photos : adresses relatives du JSON (photos/x.v<hash>.jpg). AVIF (≈ 33 % plus léger) si le navigateur le décode (détection dans pwa.js), JPEG sinon.
let avifOk = false;
const photo = (u) => (avifOk ? u.replace(/\.jpg$/, '.avif') : u);
const vignetteJpg = (image) => image.replace('photos/', 'vignettes/');
const vignette = (image) => photo(vignetteJpg(image));
// Si une version AVIF est introuvable, on retombe sur le JPEG.
const SECOURS = (jpg) => `onerror="this.onerror=null;this.src='${jpg}'"`;

function rendrePhotoSecondaire(bloc, classePosition) {
  if (!bloc) return '';
  return `<div class="photo-bloc ${classePosition}">
      <img src="${photo(bloc.image)}" ${SECOURS(bloc.image)} alt="${bloc.legende}" decoding="async">
      <p class="photo-legende">${bloc.legende}</p>
      <p class="photo-credit">${bloc.auteur}${bloc.licence ? `, ${bloc.licence}` : ''}</p>
    </div>`;
}

// Bandeau « Statut légal en Europe » : interdictions par pays, puis « légal » ailleurs et règles de capture.
function rendreLegalite(fiche) {
  const l = fiche.legalite;
  if (!l) return '';
  const lien = (s) => s && s.lien ? ` <a href="${s.lien}" target="_blank" rel="noopener noreferrer">${s.nom}</a>` : '';
  const restr = (l.restrictions || []).map(r => `<li class="legal-interdit"><strong>${r.pays} :</strong> ${r.interdit.length ? 'interdits — ' + r.interdit.join(', ') + '. ' : ''}${r.precision}${lien(r.source)}</li>`).join('');
  return `<div class="legalite" role="note"><h2 class="legalite-titre">⚖️ Statut légal en Europe</h2><ul>${restr}<li class="legal-ok"><strong>Légal :</strong> ${l.ailleurs}</li><li class="legal-capture"><strong>Capture :</strong> ${l.capture}</li></ul><p class="legalite-avert">${l.avertissement}</p></div>`;
}

// Statut de conservation dans la nature (Liste rouge UICN), ajouté à la construction par scripts/statut_uicn.py.
function rendreUICN(fiche) {
  const s = fiche.statutUICN;
  if (!s) return '';
  return `<p class="statut-uicn uicn-${s.code.toLowerCase()}"><strong>Statut UICN dans la nature :</strong> ${s.libelle} (${s.code}) <a href="${s.lien}" target="_blank" rel="noopener noreferrer">Liste rouge UICN</a></p>`;
}

// Bas de fiche : crédits des 3 photos (principale, gauche, droite) puis les sources d'informations.
function rendreSources(fiche) {
  const { photo, informations = [] } = fiche.sources || {};
  const { gauche, droite } = fiche.photosSecondaires || {};
  const photos = [['Photo principale', photo], [gauche && 'Photo : ' + gauche.legende, gauche], [droite && 'Photo : ' + droite.legende, droite]].filter(([, p]) => p);
  if (photos.length === 0 && informations.length === 0) return '';
  const items = photos.map(([titre, p]) => `<li><span class="tag-source">${titre}</span>${p.auteur}${p.licence ? `, licence ${p.licence}` : ''}${lienExterne(p.lien)}</li>`).join('')
    + informations.map(src => `<li><span class="tag-source">Info</span>${src.nomSite}${lienExterne(src.lien)}</li>`).join('');
  return `<div class="sources-box"><h3>📚 Sources</h3><ul class="sources-list">${items}</ul></div>` + rendreCredits(informations);
}

// Crédits et licences (2026-12-13) : pour chaque site cité par la fiche, sa licence et la mention qu'il demande.
// Les informations sont des faits reformulés par Nacpedia (les faits ne sont pas protégés) ; les textes des sites
// cités restent à leurs auteurs. Clé = domaine (ou fin de domaine) de la source.
const LICENCES_SOURCES = [
  ['wikipedia.org', 'Wikipédia', 'textes sous licence CC BY-SA 4.0', 'Contributeurs de Wikipédia, article cité en lien'],
  ['fishbase.', 'FishBase', 'licence CC BY-NC 4.0', 'Froese, R. et D. Pauly (éd.), FishBase, www.fishbase.org'],
  ['api.gbif.org', 'GBIF', 'GBIF Backbone Taxonomy, licence CC BY 4.0', 'GBIF Secretariat, GBIF Backbone Taxonomy, doi.org/10.15468/39omei, consulté via GBIF.org'],
  ['gbif.org', 'GBIF', 'licence CC BY 4.0 (taxonomie) ; jeux de données sous leur propre licence', 'GBIF.org'],
  ['speciesplus.net', 'Species+', 'usage non commercial, avec citation', 'UNEP, The Species+ Website, compilé par UNEP-WCMC, Cambridge, www.speciesplus.net'],
  ['legifrance.gouv.fr', 'Légifrance', 'Licence Ouverte (Etalab 2.0)', 'Légifrance, www.legifrance.gouv.fr'],
  ['eur-lex.europa.eu', 'EUR-Lex', 'réutilisation autorisée avec mention de la source', '© Union européenne, eur-lex.europa.eu'],
  ['wikidata.org', 'Wikidata', 'données sous licence CC0 (domaine public)', ''],
  ['inaturalist.org', 'iNaturalist', 'observations sous licences choisies par leurs auteurs', 'iNaturalist, www.inaturalist.org'],
  ['aquaristatlas.com', 'Aquarist Atlas', 'faits réutilisables avec citation et lien', 'Source : Aquarist Atlas, lien de la fiche citée'],
];
function rendreCredits(informations) {
  const vus = new Map();
  for (const src of informations) {
    let hote = '';
    try { hote = new URL(src.lien).hostname.replace(/^www\./, ''); } catch { continue; }
    const connu = LICENCES_SOURCES.find(([d]) => d.endsWith('.') ? hote.includes(d) : (hote === d || hote.endsWith('.' + d)));
    const cle = connu ? connu[1] : hote;
    if (!vus.has(cle)) vus.set(cle, connu
      ? `<li><span class="tag-source">${connu[1]}</span>${connu[2]}${connu[3] ? ` — ${connu[3]}` : ''}</li>`
      : `<li><span class="tag-source">${hote}</span>tous droits réservés à son éditeur ; faits repris et reformulés, avec lien vers la page</li>`);
  }
  if (vus.size === 0) return '';
  return `<div class="sources-box credits-box"><h3>⚖️ Crédits et licences</h3><ul class="sources-list">${[...vus.values()].join('')}`
    + `<li><span class="tag-source">Nacpedia</span>textes de la fiche sous licence <a href="https://creativecommons.org/licenses/by-sa/4.0/deed.fr" target="_blank" rel="noopener noreferrer">CC BY-SA 4.0</a> (réutilisation libre en citant Nacpedia avec un lien, et en partageant à l'identique) ; informations reformulées à partir des sources ci-dessus, dont les textes, données et photos restent à leurs auteurs, sous les licences indiquées.</li></ul></div>`;
}

// --- Contenu de la fiche détail selon le règne ---
function rendreContenuAnimal(f) {
  const c = f.caracteristiques, e = f.parametresEau;
  return origine(f)
    + `<h3>📏 Caractéristiques</h3>${grille([['Taille adulte', c.tailleAdulte], ['Espérance de vie', c.esperanceDeVie], ['Zone de nage', c.zoneDeNage]])}${ligne('Dimorphisme sexuel', c.dimorphismeSexuel)}`
    + `<h3>🚰 Paramètres d'eau</h3>${grille([['Volume minimum', e.volumeMinimum], ['Dimensions du bac', e.dimensionsBacMin], ['Température', e.temperature], ['pH', e.pH], ['Dureté (GH)', e.gh], ['Dureté carbonatée (KH)', e.kh]])}`
    + comportement(f.comportement, 'Taille du groupe')
    + texteLibre('🌿 Aménagement du bac', f.amenagement) + texteLibre('🍃 Alimentation', f.alimentation, voteRenforce(f, 'alimentation')) + texteLibre('🐣 Reproduction', f.reproduction);
}

function rendreContenuPlante(f) {
  const c = f.caracteristiques, e = f.parametresEau, p = f.entretienEtPlantation;
  return origine(f)
    + `<h3>📏 Caractéristiques</h3>${grille([['Taille en bac', c.tailleAdulte], ['Vitesse de croissance', c.vitesseCroissance], ['Position dans le bac', c.positionBac]])}${ligne('Mode de croissance', c.modeDeCroissance)}`
    + `<h3>🚰 Paramètres d'eau &amp; lumière</h3>${grille([['Température', e.temperature], ['pH', e.pH], ['Dureté (GH)', e.gh], ['Dureté carbonatée (KH)', e.kh], ['Lumière', e.lumiere], ['CO2', e.co2]])}`
    + `<h3>🪴 Entretien &amp; plantation</h3>${ligne('Substrat', p.substrat)}${ligne('Fixation', p.fixation)}${ligne('Taille', p.taille)}`
    + texteLibre('🤝 Compatibilité', f.compatibilite) + texteLibre('🌱 Fertilisation', f.fertilisation) + texteLibre('🌿 Multiplication', f.multiplication);
}

function rendreContenuReptile(f) {
  const c = f.caracteristiques, t = f.parametresTerrarium;
  return origine(f)
    + `<h3>📏 Caractéristiques</h3>${grille([['Taille adulte', c.tailleAdulte], ['Espérance de vie', c.esperanceDeVie], ['Activité', c.activite]])}${ligne('Dimorphisme sexuel', c.dimorphismeSexuel)}`
    + `<h3>🌡️ Paramètres du terrarium</h3>${grille([['Dimensions minimum', t.dimensionsTerrariumMin], ['Température (zone chaude)', t.temperatureJourChaud], ['Température (zone froide)', t.temperatureJourFroid], ['Température (nuit)', t.temperatureNuit], ['Hygrométrie', t.hygrometrie], ['Besoin en UVB', t.uvb]])}${ligne('Substrat', t.substrat)}`
    + comportement(f.comportement, 'Taille du groupe')
    + texteLibre('🌿 Aménagement du terrarium', f.amenagement) + texteLibre('🦗 Alimentation', f.alimentation, voteRenforce(f, 'alimentation')) + texteLibre('🥚 Reproduction', f.reproduction);
}

// Invertébrés de terrarium (insectes ; arachnides exclus) : mêmes sections que les reptiles, avec des paramètres adaptés (température et hygrométrie générales).
function rendreContenuInvertebre(f) {
  const c = f.caracteristiques, t = f.parametresTerrarium;
  const ok = (paires) => paires.filter(([, v]) => v);
  return origine(f)
    + `<h3>📏 Caractéristiques</h3>${grille(ok([['Taille adulte', c.tailleAdulte], ['Espérance de vie', c.esperanceDeVie], ['Activité', c.activite]]))}${ligne('Dimorphisme sexuel', c.dimorphismeSexuel)}`
    + `<h3>🌡️ Paramètres du terrarium</h3>${grille(ok([['Dimensions minimum', t.dimensionsTerrariumMin], ['Température', t.temperature], ['Hygrométrie', t.hygrometrie], ['Lumière', t.lumiere]]))}${ligne('Substrat', t.substrat)}`
    + comportement(f.comportement, 'Taille du groupe')
    + texteLibre('🌿 Aménagement du terrarium', f.amenagement) + texteLibre('🦗 Alimentation', f.alimentation, voteRenforce(f, 'alimentation')) + texteLibre('🥚 Reproduction', f.reproduction);
}

// Amphibiens : paramètres du terrarium + paramètres de l'eau (page wiki-amphibiens.html).
function rendreContenuAmphibien(f) {
  const c = f.caracteristiques, t = f.parametresTerrarium, e = f.parametresEau;
  const ok = (paires) => paires.filter(([, v]) => v);
  return origine(f)
    + `<h3>📏 Caractéristiques</h3>${grille(ok([['Taille adulte', c.tailleAdulte], ['Espérance de vie', c.esperanceDeVie], ['Activité', c.activite]]))}${ligne('Dimorphisme sexuel', c.dimorphismeSexuel)}`
    + `<h3>🌡️ Paramètres du terrarium</h3>${grille(ok([['Dimensions minimum', t.dimensionsTerrariumMin], ['Température', t.temperature], ['Hygrométrie', t.hygrometrie], ['Besoin en UVB', t.uvb]]))}${ligne('Substrat', t.substrat)}`
    + `<h3>🚰 Paramètres de l'eau</h3>${grille(ok([['Part aquatique', e.partAquatique], ["Température de l'eau", e.temperature], ['pH', e.pH], ["Qualité de l'eau", e.qualite]]))}`
    + comportement(f.comportement, 'Taille du groupe')
    + texteLibre('🌿 Aménagement du terrarium', f.amenagement) + texteLibre('🦗 Alimentation', f.alimentation, voteRenforce(f, 'alimentation')) + texteLibre('🥚 Reproduction', f.reproduction);
}

function rendreContenuCompagnon(f) {
  const c = f.caracteristiques, h = f.parametresHabitat;
  return origine(f)
    + `<h3>📏 Caractéristiques</h3>${grille([['Taille adulte', c.tailleAdulte], ['Poids', c.poids], ['Espérance de vie', c.esperanceDeVie], ['Activité', c.activite]])}${ligne('Dimorphisme sexuel', c.dimorphismeSexuel)}`
    + `<h3>🏠 Logement &amp; environnement</h3>${grille([['Logement minimum', h.logement], ['Température', h.temperature], ['Éclairage', h.eclairage]])}${ligne('Litière / fond', h.substrat)}${ligne('Équipement', h.equipement)}`
    + comportement(f.comportement, 'Effectif conseillé')
    + texteLibre('🧩 Aménagement &amp; enrichissement', f.amenagement) + texteLibre('🍽️ Alimentation', f.alimentation, voteRenforce(f, 'alimentation')) + texteLibre('🥚 Reproduction', f.reproduction);
}

const RENDUS = { Plantes: rendreContenuPlante, Reptiles: rendreContenuReptile, Invertébrés: rendreContenuInvertebre, Amphibiens: rendreContenuAmphibien, Mammifères: rendreContenuCompagnon, Oiseaux: rendreContenuCompagnon };

// Pastille « Vu / Non vu » : mémorisée dans le navigateur (localStorage) uniquement, jamais envoyée au serveur.
const CLE_VUES = 'nac-fiches-vues';
const lireVues = () => { try { return new Set(JSON.parse(localStorage.getItem(CLE_VUES)) || []); } catch (e) { return new Set(); } };
const ecrireVues = (vues) => { try { localStorage.setItem(CLE_VUES, JSON.stringify([...vues])); } catch (e) { /* stockage indisponible : on ignore */ } };
// --- Filtres à cases à cocher, combinables ---
// OU à l'intérieur d'un même groupe (Banc OU Grégaire), ET entre groupes (Banc ET Débutant ET Fond).
//  - "champ" : valeur lue directement dans la fiche (type, niveauDifficulte, famille...)
//  - "tags"  : étiquettes du tableau "filtres" de la fiche (+ "Interdit en UE" déduit de alerteUE)
// Seules les options présentes dans les données s'affichent ; un groupe sans option disparaît.
// regnes / sauf : grandes catégories pour lesquelles le groupe s'applique / ne s'applique pas.
const GROUPES_FILTRE = [
  { id: 'milieu', label: 'Milieu', champ: 'milieu' },
  { id: 'climat', label: 'Climat du terrarium', champ: 'climat', regnes: ['Reptiles', 'Amphibiens', 'Invertébrés'] },
  { id: 'regne', label: 'Grande catégorie', champ: 'regne', exclusif: true },
  { id: 'type', label: 'Catégorie', champ: 'type', sauf: ['Plantes'] },
  { id: 'groupe', label: 'Groupe', champ: 'groupe', regnes: ['Animaux'] },
  { id: 'niveauDifficulte', label: 'Niveau de difficulté', champ: 'niveauDifficulte', ordre: ['Débutant', 'Intermédiaire', 'Expert'], libelles: { Débutant: 'Facile', Expert: 'Difficile' } },
  { id: 'comportement', regnes: ['Animaux', 'Mammifères', 'Oiseaux', 'Reptiles', 'Invertébrés', 'Amphibiens'], label: 'Comportement social', tags: ['Banc', 'Grégaire', 'Solitaire', 'Couple', 'Territorial'], libelles: { Banc: 'Poisson de banc' } },
  { id: 'zone', regnes: ['Animaux'], label: 'Zone de nage', tags: ['Surface', 'Pleine eau', 'Fond', 'Terrestre'] },
  { id: 'activite', regnes: ['Mammifères', 'Oiseaux', 'Reptiles', 'Invertébrés', 'Amphibiens'], label: 'Activité', tags: ['Nocturne', 'Diurne', 'Crépusculaire'] },
  { id: 'regime', regnes: ['Animaux', 'Mammifères', 'Oiseaux', 'Reptiles', 'Invertébrés', 'Amphibiens'], label: 'Régime alimentaire', tags: ['Carnivore', 'Insectivore', 'Omnivore', 'Herbivore / Algivore', 'Folivore', 'Granivore', 'Détritivore', 'Filtreur'] },
  { id: 'positionBac', regnes: ['Plantes'], label: 'Position dans le bac', tags: ['Premier plan', 'Plan intermédiaire', 'Arrière-plan', 'Flottante', 'Sur support'] },
  { id: 'eclairage', regnes: ['Plantes'], label: 'Éclairage', tags: ['Lumière faible', 'Lumière modérée', 'Lumière forte'] },
  { id: 'co2', regnes: ['Plantes'], label: 'CO2', tags: ['Sans CO2', 'CO2 recommandé', 'CO2 indispensable'] },
  { id: 'reglementation', label: 'Réglementation', tags: ['Interdit en UE'], libelles: { 'Interdit en UE': 'Interdit en UE' } },
  { id: 'famille', label: 'Famille', champ: 'famille', replie: true },
  { id: 'genre', label: 'Genre', champ: 'genre', replie: true }
];
const libelleOption = (groupe, valeur) => (groupe.libelles && groupe.libelles[valeur]) || valeur;

Promise.all([...(window.SOURCES_DONNEES || ['donnees/poisson.json', 'donnees/plantes.json']).map(source => fetch(source).then(r => r.json())), window.nacAvif || false])
  .then((resultats) => {
    avifOk = resultats.pop() === true;
    const data = resultats.flat();
    const $ = (id) => document.getElementById(id);
    const vueListe = $('vue-liste'), vueDetail = $('vue-detail'), container = $('poissons-container'), detailContent = $('poisson-detail-content');
    const barreRecherche = $('barre-recherche'), rechercheInfo = $('recherche-info'), btnFiltres = $('btn-filtres'), panneauFiltres = $('panneau-filtres');
    const filtreActifLigne = $('filtre-actif-ligne'), filtreActifTexte = $('filtre-actif-texte'), filtreActifReset = $('filtre-actif-reset');

    // Index calculé une seule fois : valeurs de chaque groupe de filtre + textes normalisés pour la recherche.
    const index = data.map(fiche => {
      const tags = new Set(fiche.filtres || []);
      if (fiche.alerteUE) tags.add('Interdit en UE');
      const valeurs = {};
      for (const g of GROUPES_FILTRE) valeurs[g.id] = g.champ ? (fiche[g.champ] ? [fiche[g.champ]] : []) : g.tags.filter(t => tags.has(t));
      const textes = [fiche.nom, fiche.nomScientifique, fiche.famille].map(normaliser);
      return { fiche, valeurs, textes, mots: textes.flatMap(t => t.split(/\s+/)) };
    });

    const selection = {}; // idGroupe -> Set de valeurs cochées
    const actifs = () => GROUPES_FILTRE.filter(g => selection[g.id] && selection[g.id].size > 0);
    const nombreFiltresActifs = () => Object.values(selection).reduce((total, valeurs) => total + valeurs.size, 0);
    const regneChoisi = () => selection.regne && selection.regne.size > 0 ? [...selection.regne][0] : null;

    function groupeApplicable(groupe) {
      const regne = regneChoisi();
      if (groupe.sauf && groupe.sauf.includes(regne)) return false;
      return !groupe.regnes || groupe.regnes.includes(regne);
    }

    function optionsDuGroupe(groupe) {
      const regne = regneChoisi();
      const valeurs = new Set();
      for (const e of index) if (!regne || groupe.id === 'regne' || e.fiche.regne === regne) e.valeurs[groupe.id].forEach(v => valeurs.add(v));
      const liste = [...valeurs];
      if (groupe.ordre) return liste.sort((a, b) => groupe.ordre.indexOf(a) - groupe.ordre.indexOf(b));
      if (groupe.tags) return liste.sort((a, b) => groupe.tags.indexOf(a) - groupe.tags.indexOf(b));
      return liste.sort((a, b) => a.localeCompare(b, 'fr'));
    }

    // --- Panneau de filtres ---
    let chips = []; // { input, label, em } des options affichées, pour mettre à jour les compteurs sans re-parcourir le DOM

    function construirePanneauFiltres() {
      panneauFiltres.innerHTML = GROUPES_FILTRE.map(groupe => {
        if (!groupeApplicable(groupe)) return '';
        const options = optionsDuGroupe(groupe);
        if (options.length < (groupe.tags || groupe.exclusif ? 1 : 2)) return '';
        const cochees = selection[groupe.id] || new Set();
        const type = groupe.exclusif ? 'radio' : 'checkbox';
        const nom = groupe.exclusif ? `name="${groupe.id}"` : '';
        const tous = groupe.exclusif
          ? `<label class="filtre-chip"><input type="radio" ${nom} data-groupe="${groupe.id}" value="" ${cochees.size === 0 ? 'checked' : ''}><span>Tous</span></label>`
          : '';
        const html = tous + options.map(valeur => `<label class="filtre-chip"><input type="${type}" ${nom} data-groupe="${groupe.id}" value="${valeur.replace(/"/g, '&quot;')}" ${cochees.has(valeur) ? 'checked' : ''}><span>${libelleOption(groupe, valeur)} <em></em></span></label>`).join('');
        const ouvert = !groupe.replie || regneChoisi() === 'Plantes' || cochees.size > 0;
        return `<details class="filtre-groupe" ${ouvert ? 'open' : ''}><summary>${groupe.label}</summary><div class="filtre-options">${html}</div></details>`;
      }).join('');
      chips = [...panneauFiltres.querySelectorAll('input[data-groupe]')].filter(i => i.value)
        .map(input => ({ input, label: input.closest('.filtre-chip'), em: input.parentNode.querySelector('em') }));
    }

    // Une seule passe sur les fiches : pour chacune, quels groupes actifs elle ne satisfait pas.
    // 0 échec = fiche retenue ; compteur d'une option = fiches qui la portent et satisfont tous les AUTRES groupes.
    function evaluerFiltres() {
      const groupesActifs = actifs();
      const retenues = new Set();
      const comptes = {};
      for (const e of index) {
        let echec = null, nEchecs = 0;
        for (const g of groupesActifs) {
          if (!e.valeurs[g.id].some(v => selection[g.id].has(v))) { echec = g.id; if (++nEchecs > 1) break; }
        }
        if (nEchecs > 1) continue;
        if (nEchecs === 0) retenues.add(e);
        for (const g of GROUPES_FILTRE) {
          if (nEchecs === 1 && echec !== g.id) continue;
          const m = comptes[g.id] || (comptes[g.id] = new Map());
          for (const v of e.valeurs[g.id]) m.set(v, (m.get(v) || 0) + 1);
        }
      }
      for (const { input, label, em } of chips) {
        const compte = (comptes[input.dataset.groupe] && comptes[input.dataset.groupe].get(input.value)) || 0;
        em.textContent = compte;
        label.classList.toggle('vide', compte === 0 && !input.checked);
      }
      return retenues;
    }

    // Après un changement de grande catégorie : retire les sous-filtres devenus incohérents
    function purgerSelectionIncoherente() {
      for (const groupe of GROUPES_FILTRE) {
        if (groupe.id === 'regne' || !selection[groupe.id]) continue;
        if (!groupeApplicable(groupe)) { delete selection[groupe.id]; continue; }
        const valides = new Set(optionsDuGroupe(groupe));
        selection[groupe.id] = new Set([...selection[groupe.id]].filter(v => valides.has(v)));
      }
    }

    function afficherFiltreActif() {
      const total = nombreFiltresActifs();
      btnFiltres.querySelector('.compteur-filtres').textContent = total > 0 ? total : '';
      filtreActifLigne.style.display = total === 0 ? 'none' : 'flex';
      if (total === 0) return;
      filtreActifTexte.textContent = '📂 ' + actifs().map(g => `${g.label} : ${[...selection[g.id]].map(v => libelleOption(g, v)).join(' ou ')}`).join('  +  ');
    }

    // --- Cartes : créées une seule fois, puis simplement masquées/affichées (pas de re-création des images) ---
    container.innerHTML = data.map((f, i) => `
      <div class="poisson-card" data-index="${i}" role="button" tabindex="0" aria-label="${f.nom}">
        <div class="card-img-wrap">
          ${f.image ? `<img ${i < 12 ? 'src' : 'data-src'}="${vignette(f.image)}"${i < 6 ? ' fetchpriority="high"' : ''} ${SECOURS(vignetteJpg(f.image))} alt="${f.nom}">` : ''}
          ${f.acces === 'beta' ? '<span class="badge-beta" title="Fiche en version bêta">Bêta</span>' : ''}
          ${f.alerteUE ? `<span class="badge-alerte-ue" title="Interdite dans l'Union européenne" role="img" aria-label="Interdite dans l'Union européenne">${ICONES['⚠️']}</span>` : ((f.legalite && f.legalite.restrictions.length) ? `<span class="badge-alerte-ue" title="Espèce protégée : voir le statut légal dans la fiche" role="img" aria-label="Espèce protégée">${ICONES['⚠️']}</span>` : '')}
        </div>
        <div class="card-body">
          <span class="badge badge-${f.niveauDifficulte}">${f.niveauDifficulte}</span><span class="pastille-vu" hidden></span>
          <h2>${f.nom}</h2>
          <p class="nom-sci">${f.nomScientifique}</p>
          <p class="famille">${f.famille}</p>
        </div>
      </div>`).join('');
    const cartes = [...container.children];

    // Vignettes : les 12 premières tout de suite, puis toutes les autres en arrière-plan (ordre de la page, 6 à la fois), et en priorité
    // celles qui approchent de l'écran : en descendant, les photos sont déjà là (≈ 14 Ko chacune, gardées 30 jours).
    // Mode « économie de données » du téléphone : seulement celles qui approchent de l'écran.
    const enAttente = [...container.querySelectorAll('img[data-src]')];
    const chargerVignette = (img) => { if (img.dataset.src) { img.src = img.dataset.src; delete img.dataset.src; } return img; };
    const proche = new IntersectionObserver((entrees) => entrees.forEach((e) => {
      if (e.isIntersecting) { chargerVignette(e.target); proche.unobserve(e.target); }
    }), { rootMargin: '2500px 0px' });
    enAttente.forEach((img) => proche.observe(img));
    if (!(navigator.connection && navigator.connection.saveData)) {
      let suivante = 0;
      const pompe = () => {
        while (suivante < enAttente.length && !enAttente[suivante].dataset.src) suivante++;
        if (suivante >= enAttente.length) return;
        const img = chargerVignette(enAttente[suivante++]);
        if (img.complete) { pompe(); return; }
        let fini = false;
        const suite = () => { if (!fini) { fini = true; pompe(); } };
        img.addEventListener('load', suite, { once: true });
        img.addEventListener('error', suite, { once: true });
      };
      const lancer = () => { for (let k = 0; k < 6; k++) pompe(); };
      if (document.readyState === 'complete') setTimeout(lancer, 150); else window.addEventListener('load', lancer, { once: true });
    }

    const vues = lireVues();
    function peindreVues() {
      cartes.forEach((carte, i) => {
        const p = carte.querySelector('.pastille-vu');
        if (!p) return;
        const vue = vues.has(data[i].nomScientifique);
        p.className = 'pastille-vu ' + (vue ? 'vue' : 'non-vue');
        p.textContent = vue ? 'Vu' : 'Non vu';
        p.hidden = false;
      });
    }
    peindreVues();

    let retenues = new Set(index);

    function afficherResultats() {
      const requete = normaliser(barreRecherche.value);
      const tolerance = toleranceAcceptee(requete.length);
      let n = 0;
      index.forEach((e, i) => {
        const visible = retenues.has(e) && (!requete || e.textes.some(t => t.includes(requete)) || e.mots.some(m => procheDe(requete, m, tolerance)));
        cartes[i].hidden = !visible;
        if (visible) n++;
      });
      rechercheInfo.textContent = n === 0
        ? 'Aucune espèce ne correspond à votre recherche ou à vos filtres.'
        : nombreFiltresActifs() > 0 ? `${n} espèce${n > 1 ? 's' : ''} correspondante${n > 1 ? 's' : ''}` : '';
    }

    function actualiserFiltres() {
      retenues = evaluerFiltres();
      afficherFiltreActif();
      afficherResultats();
    }

    panneauFiltres.addEventListener('change', (evenement) => {
      const input = evenement.target.closest('input[data-groupe]');
      if (!input) return;
      const id = input.dataset.groupe;
      if (input.type === 'radio') {
        selection[id] = input.value ? new Set([input.value]) : new Set();
        purgerSelectionIncoherente();
        construirePanneauFiltres();
      } else {
        if (!selection[id]) selection[id] = new Set();
        if (input.checked) selection[id].add(input.value); else selection[id].delete(input.value);
      }
      actualiserFiltres();
    });

    btnFiltres.addEventListener('click', () => {
      const ouvrir = panneauFiltres.hidden;
      panneauFiltres.hidden = !ouvrir;
      btnFiltres.setAttribute('aria-expanded', String(ouvrir));
    });

    filtreActifReset.addEventListener('click', () => {
      Object.keys(selection).forEach(id => delete selection[id]);
      construirePanneauFiltres();
      actualiserFiltres();
    });

    barreRecherche.addEventListener('input', afficherResultats);

    // --- Arrivée depuis le portail (index.html) : ?filtre=cle:valeur et/ou ?q=texte ---
    const params = new URLSearchParams(window.location.search);
    if (params.get('q')) barreRecherche.value = params.get('q');
    const filtreParam = params.get('filtre');
    if (filtreParam && filtreParam.includes(':')) {
      const [cle, ...reste] = filtreParam.split(':');
      const valeur = reste.join(':');
      const groupe = GROUPES_FILTRE.find(g => g.champ === cle || g.id === cle);
      const concernees = groupe ? index.filter(e => e.valeurs[groupe.id].includes(valeur)) : [];
      if (concernees.length > 0) {
        selection[groupe.id] = new Set([valeur]);
        const regnes = new Set(concernees.map(e => e.fiche.regne));
        if (groupe.id !== 'regne' && regnes.size === 1) selection.regne = regnes;
      }
    }

    construirePanneauFiltres();
    actualiserFiltres();

    // --- Fiche détail ---
    // Le bouton « précédent » du navigateur/téléphone ramène à la liste (au lieu de quitter le wiki),
    // et la liste revient à la position où on l'avait laissée.
    let positionListe = 0;
    if (history.state && history.state.fiche != null) history.replaceState(null, ''); // page rechargée depuis une fiche : on repart de la liste

    function afficherDetail(i) {
      const fiche = data[i];
      const photosSec = fiche.photosSecondaires || {};
      detailContent.innerHTML = habiller(`
        <div class="fiche-entete">
          ${fiche.alerteUE ? `<p class="alerte-ue" role="alert">${ICONES['⚠️']}<span><strong>Statut légal — Union européenne :</strong> ${fiche.alerteUE}</span></p>` : ''}
          ${rendreLegalite(fiche)}
          ${rendreUICN(fiche)}
          ${fiche.acces === 'beta' ? '<span class="badge-beta badge-beta-fiche" title="Fiche en version bêta">Bêta</span> ' : ''}<span class="badge badge-${fiche.niveauDifficulte}">${fiche.niveauDifficulte}</span>
          <h1>${fiche.nom}</h1>
          <p class="nom-sci-detail">${fiche.nomScientifique} — ${fiche.famille}</p>
          ${fiche.accroche ? `<p class="fiche-accroche">${fiche.accroche}</p>` : ''}
        </div>
        <div class="fiche-galerie">
          ${rendrePhotoSecondaire(photosSec.gauche, 'photo-gauche')}
          <div class="photo-bloc photo-principale"><img src="${photo(fiche.image)}" ${SECOURS(fiche.image)} alt="${fiche.nom}" fetchpriority="high" decoding="async" style="background:url('${vignette(fiche.image)}') center / contain no-repeat var(--color-surface-alt)"></div>
          ${rendrePhotoSecondaire(photosSec.droite, 'photo-droite')}
        </div>
        <div class="fiche-contenu">
          ${(RENDUS[fiche.regne] || rendreContenuAnimal)(fiche)}
          ${rendreSources(fiche)}
        </div>`);
      vues.add(fiche.nomScientifique); ecrireVues(vues); peindreVues();
      vueListe.style.display = 'none';
      vueDetail.style.display = 'block';
      window.scrollTo(0, 0);
    }

    function afficherListe() {
      vueDetail.style.display = 'none';
      vueListe.style.display = 'block';
      window.scrollTo(0, positionListe);
    }

    // Préchargement des 3 photos de la fiche dès le survol / toucher de sa carte : au clic, elles sont déjà en cache
    // et s'affichent ensemble (une seule fois par fiche).
    const prechargees = new Set();
    function precharger(evenement) {
      const carte = evenement.target.closest && evenement.target.closest('.poisson-card');
      if (!carte || prechargees.has(carte)) return;
      prechargees.add(carte);
      const f = data[carte.dataset.index];
      const s = f.photosSecondaires || {};
      for (const src of [f.image, s.gauche && s.gauche.image, s.droite && s.droite.image]) if (src) new Image().src = photo(src);
    }
    container.addEventListener('pointerover', precharger);
    container.addEventListener('touchstart', precharger, { passive: true });
    container.addEventListener('focusin', precharger);

    container.addEventListener('click', (evenement) => {
      const carte = evenement.target.closest('.poisson-card');
      if (!carte) return;
      if (window.NacTransition && window.NacTransition.occupe()) return; // clic répété pendant une transition
      const numero = Number(carte.dataset.index);
      const ouvrir = () => {
        positionListe = window.scrollY;
        history.pushState({ fiche: numero }, '');
        afficherDetail(numero);
      };
      // Transition thématique (transition.js) si le thème du wiki en a une ; sinon ouverture directe.
      const theme = document.body.dataset.theme;
      if (window.NacTransition && window.NacTransition.theme(theme)) window.NacTransition.jouer(theme, ouvrir); else ouvrir();
    });

    container.addEventListener('keydown', (evenement) => {
      if ((evenement.key === 'Enter' || evenement.key === ' ') && evenement.target.classList.contains('poisson-card')) {
        evenement.preventDefault();
        evenement.target.click();
      }
    });

    $('btn-retour').addEventListener('click', () => {
      if (history.state && history.state.fiche != null) history.back(); else afficherListe();
    });

    window.addEventListener('popstate', (evenement) => {
      const etat = evenement.state;
      const changer = () => { if (etat && etat.fiche != null && data[etat.fiche]) afficherDetail(etat.fiche); else afficherListe(); };
      // Entrée ET sortie d'une fiche (bouton « Retour » ou précédent du navigateur) : même transition.
      const theme = document.body.dataset.theme;
      if (window.NacTransition && window.NacTransition.theme(theme) && !window.NacTransition.occupe()) window.NacTransition.jouer(theme, changer); else changer();
    });
  })
  .catch(error => console.error('Erreur lors du chargement des fiches :', error));
