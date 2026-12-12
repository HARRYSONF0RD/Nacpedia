// Diaporama « Comment ça marche ? » de fonctionnement.html : 12 diapos pour petits et grands (dès 8 ans).
// Tout au clic : clic / toucher n'importe où ou « Suivant » pour avancer, « Précédent », « Passer », flèches, Échap,
// points de progression, balayage gauche / droite au téléphone. Aucune ressource externe.
// Les textes reprennent ceux de la page (et de PLAN.md § 5 à 7), en mots simples : rien n'est ajouté.
// Test : fonctionnement.html?diapo=5 ouvre directement la 5e diapo.
(() => {
  'use strict';
  const bouton = document.getElementById('btn-diaporama');
  if (!bouton) return;

  // Icônes : celles de l'organigramme de la page (const I), sinon un simple rond.
  const ICONES = (typeof I === 'object' && I) || {};
  const icone = (nom) => `<svg viewBox="0 0 24 24" aria-hidden="true">${ICONES[nom] || '<circle cx="12" cy="12" r="6"/>'}</svg>`;

  // Les personnages : nom mythologique (comme un prénom) + métier en mots simples. machine = programme sans IA.
  const PERSOS = {
    ia:          { nom: 'LES IA',      metier: 'lisent et comparent',   c: 'var(--gouv)',  ic: 'livre' },
    une_ia:      { nom: 'UNE IA',      metier: 'essaie d\'ouvrir…',     c: 'var(--gouv)',  ic: 'code' },
    argos:       { nom: 'ARGOS',       metier: 'le chercheur',          c: 'var(--gouv)',  ic: 'loupe' },
    ariane:      { nom: 'ARIANE',      metier: 'trie les faits',        c: 'var(--gouv)',  ic: 'entonnoir' },
    cadmos:      { nom: 'CADMOS',      metier: 'l\'écrivain',           c: 'var(--gouv)',  ic: 'plume' },
    helios:      { nom: 'HÉLIOS',      metier: 'le photographe',        c: 'var(--gouv)',  ic: 'appareil' },
    aletheia:    { nom: 'ALÉTHEIA',    metier: 'vérifie les phrases',   c: 'var(--cour)',  ic: 'double_coche' },
    lyncee:      { nom: 'LYNCÉE',      metier: 'repère ce qui cloche',  c: 'var(--cour)',  ic: 'alerte' },
    asclepios:   { nom: 'ASCLÉPIOS',   metier: 'protège les animaux',   c: 'var(--cour)',  ic: 'coeur' },
    themis:      { nom: 'THÉMIS',      metier: 'pèse les sources',      c: 'var(--cour)',  ic: 'balance' },
    rhadamanthe: { nom: 'RHADAMANTHE', metier: 'vérifie la forme',      c: 'var(--admin)', ic: 'badge', machine: 1 },
    talos:       { nom: 'TALOS',       metier: 'teste chaque page',     c: 'var(--admin)', ic: 'fiole', machine: 1 },
    iris:        { nom: 'IRIS',        metier: 'publie',                c: 'var(--admin)', ic: 'envoi', machine: 1 },
    calliope:    { nom: 'CALLIOPE',    metier: 'idées de rubriques',    c: 'var(--idees)', ic: 'ampoule' },
    thalie:      { nom: 'THALIE',      metier: 'idées de quiz, jeux…',  c: 'var(--idees)', ic: 'formes' },
    uranie:      { nom: 'URANIE',      metier: 'repère ce qui plaît',   c: 'var(--idees)', ic: 'tendance' },
    momos:       { nom: 'MOMOS',       metier: 'cherche les défauts',   c: 'var(--senat)', ic: 'cornes' },
    zeus:        { nom: 'ZEUS',        metier: 'le président',          c: 'var(--senat)', ic: 'maillet' },
    gaia:        { nom: 'GAIA',        metier: 'veille sur tout',       c: 'var(--gaia)',  ic: 'globe' },
    hades:       { nom: 'HADES',       metier: 'range les archives',    c: 'var(--gaia)',  ic: 'sablier' },
  };
  const VISAGE_IA = '<circle class="oeil" cx="13" cy="15" r="3"/><circle class="oeil" cx="27" cy="15" r="3"/><path d="M13 24q7 6 14 0"/>';
  const VISAGE_MACHINE = '<rect class="visiere" x="7" y="10" width="26" height="10" rx="5"/><circle class="lumiere" cx="20" cy="15" r="3"/><path d="M14 26h12"/>';
  function P(id, i = 0, extra = '', classe = '') {
    const p = PERSOS[id];
    return `<div class="perso${p.machine ? ' robot' : ''}${classe ? ' ' + classe : ''}" style="--c:${p.c};--i:${i}">
      <div class="perso-corps"><svg class="perso-visage" viewBox="0 0 40 40" aria-hidden="true">${p.machine ? VISAGE_MACHINE : VISAGE_IA}</svg>
      <span class="perso-ic">${icone(p.ic)}</span>${extra}</div><b>${p.nom}</b><small>${p.metier}</small></div>`;
  }
  const bulle = (texte, d = .8) => `<span class="bulle" style="--d:${d}s">${texte}</span>`;

  // Chemin d'une fiche (diapos 3 à 7)
  const ETAPES = ['Chercher', 'Écrire', 'Contrôler', 'Vérifier', 'Publier'];
  const parcours = (n) => `<ol class="parcours" aria-hidden="true">${ETAPES.map((e, k) =>
    `<li class="${k < n ? 'fait' : k === n ? 'ici' : ''}">${e}</li>`).join('')}</ol>`;
  const paysage = '<svg viewBox="0 0 40 30" aria-hidden="true"><circle cx="31" cy="8" r="4" fill="var(--idees)"/><path d="M0 30 13 13l8 9 6-6 13 14z" fill="var(--gouv)"/></svg>';

  const DIAPOS = [
    { titre: 'Bienvenue dans l\'équipe Nacpedia !', c: 'var(--vert)',
      textes: ['Nacpedia est écrit par une équipe de robots : 26 IA.',
        'Chacun a son métier, comme dans la rédaction d\'un journal.',
        'Chacun porte aussi un nom tiré des mythes de l\'Antiquité.'],
      note: 'Les personnages carrés, avec une antenne, sont de simples programmes, sans IA.',
      astuce: 'Touche l\'écran, clique ou appuie sur la flèche → pour continuer.',
      scene: () => `<div class="scene sc-equipe">${P('argos', 0)}${P('cadmos', 1)}${P('aletheia', 2, bulle('Bonjour !', .9))}${P('talos', 3)}${P('iris', 4)}${P('zeus', 5)}</div>` },

    { titre: 'Les robots n\'inventent rien', c: 'var(--gouv)',
      textes: ['Tout ce qu\'on lit ici vient de textes écrits par des humains.',
        'Des scientifiques, des musées, des vétérinaires, des textes de loi.',
        'Les robots lisent, comparent et rangent : comme des documentalistes.'],
      scene: () => `<div class="scene"><div class="sources">
        ${[['globe', 'Muséums'], ['livre', 'Scientifiques'], ['coeur', 'Vétérinaires'], ['balance', 'Textes officiels']].map(([ic, t], k) =>
          `<span class="source" style="--i:${k}">${icone(ic)}${t}</span>`).join('')}</div>
        <div class="fleche"><i style="--i:0"></i><i style="--i:1"></i><i style="--i:2"></i></div>${P('ia', 2)}</div>` },

    { titre: 'ARGOS cherche, ARIANE trie', c: 'var(--gouv)', etape: 0,
      textes: ['ARGOS aux cent yeux cherche des pages sur des sites sérieux.',
        'Les forums anonymes et les sites de vente sont refusés.',
        'ARIANE garde un fait seulement si au moins 3 sites le disent.'],
      note: 'Elle recopie aussi la phrase exacte du site : c\'est la preuve. Un programme vérifie qu\'elle y est vraiment.',
      scene: () => `<div class="scene">${parcours(0)}${P('argos', 0)}<div class="pages">
        ${[['Muséum', 1], ['Forum anonyme', 0], ['Étude', 1], ['Site de vente', 0], ['Vétérinaire', 1]].map(([t, ok], k) =>
          `<span class="page${ok ? '' : ' non'}" style="--i:${k}"><span class="feuille"><span class="marque">${ok ? '✓' : '✗'}</span></span>${t}</span>`).join('')}
        </div><div class="fait-carte"><em>✓ ✓ ✓</em>Fait gardé<span>3 sites d'accord</span></div>${P('ariane', 2)}</div>` },

    { titre: 'CADMOS écrit, HÉLIOS choisit les photos', c: 'var(--gouv)', etape: 1,
      textes: ['CADMOS écrit la fiche, seulement avec les faits prouvés.',
        'HÉLIOS choisit 3 vraies photos qu\'on a le droit d\'utiliser.',
        'Jamais d\'image inventée par une IA à la place d\'une vraie photo.'],
      scene: () => `<div class="scene">${parcours(1)}${P('cadmos', 0)}<div class="grande-fiche"><div class="titre"></div>
        ${[0, 1, 2, 3].map(k => `<div class="ligne" style="--i:${k};width:${[92, 80, 96, 64][k]}%"></div>`).join('')}
        <div class="photos">${[0, 1, 2].map(k => `<span class="photo" style="--i:${k}">${paysage}<b>✓</b></span>`).join('')}</div></div>${P('helios', 1)}</div>` },

    { titre: 'Les juges de la Cour contrôlent tout', c: 'var(--cour)', etape: 2,
      textes: ['Avant d\'être publiée, la fiche passe devant plusieurs juges.',
        'Ce sont d\'autres IA, d\'une autre famille que celle qui a écrit.',
        'Un problème ? La fiche retourne chez CADMOS pour être corrigée.'],
      note: 'Deux essais au plus : ensuite, la fiche est abandonnée.',
      scene: () => `<div class="scene sc-tapis">${parcours(2)}<div class="juges">
        ${['themis', 'aletheia', 'lyncee', 'asclepios'].map((id, k) => `<div class="case">${P(id, k, '', 'mini')}<span class="tampon-ok" style="--i:${k}">✓</span></div>`).join('')}
        </div><div class="tapis"><div class="bande"></div><div class="mini-fiche"></div></div></div>` },

    { titre: 'Les gardiens sans IA', c: 'var(--admin)', etape: 3,
      textes: ['Ce sont de simples programmes, pas des IA : impossible de les convaincre.',
        'RHADAMANTHE vérifie la forme, les liens et les photos.',
        'TALOS essaie chaque page. Au moindre défaut, rien n\'est publié !'],
      scene: () => `<div class="scene sc-gardiens">${parcours(3)}${P('rhadamanthe', 0)}<div class="porte">
        <div class="grande-fiche"><div class="titre"></div>${[0, 1, 2].map(k => `<div class="ligne" style="--i:${k};width:${[90, 75, 85][k]}%"></div>`).join('')}
        <div class="photos">${[0, 1, 2].map(k => `<span class="photo" style="--i:${k}">${paysage}</span>`).join('')}</div><span class="scan"></span></div>
        <span class="verifie">VÉRIFIÉ</span>
        <div class="puces"><span class="puce" style="--i:0">Ordinateur</span><span class="puce" style="--i:1">Téléphone</span></div></div>${P('talos', 1)}</div>` },

    { titre: 'IRIS publie… avec un badge Bêta', c: 'var(--idees)', etape: 4,
      textes: ['Seule IRIS a le droit de mettre une fiche en ligne.',
        'Une nouveauté porte d\'abord le badge « Bêta » : elle est en observation.',
        'Après 4 semaines sans erreur, et un vote, elle devient publique.'],
      note: '8 semaines pour les fiches sur la santé et la loi.',
      scene: () => `<div class="scene">${parcours(4)}${P('iris', 0)}
        <svg class="arc" viewBox="0 0 240 110" aria-hidden="true">${['var(--cour)', 'var(--idees)', 'var(--gouv)', 'var(--senat)', 'var(--gaia)'].map((c, k) =>
          `<path style="--i:${k};stroke:${c}" d="M${10 + k * 9} 105 A${110 - k * 9} ${95 - k * 9} 0 0 1 ${230 - k * 9} 105"/>`).join('')}</svg>
        <div class="site-mini"><div class="barre"><i></i><i></i><i></i></div><div class="corps"><div class="mini-fiche"></div><span class="badge-beta">Bêta</span></div></div>
        <div class="etapes-beta"><span class="beta" style="--i:0">Bêta</span><i style="--i:0">→</i><span style="--i:1">4 semaines sans erreur + un vote</span><i style="--i:1">→</i><span class="public" style="--i:2">Publique</span></div></div>` },

    { titre: 'Les idées passent au vote', c: 'var(--senat)',
      textes: ['CALLIOPE, THALIE et URANIE inventent des idées nouvelles pour le site.',
        'MOMOS cherche le défaut de chaque idée : c\'est son métier !',
        'Les idées sont notées sur 40 : il faut au moins 25 pour gagner.'],
      note: 'En cas d\'égalité, ZEUS, le président, tranche. Vous aussi pouvez proposer une idée avec le bouton « Signaler / proposer une idée ».',
      scene: () => `<div class="scene sc-vote"><div class="rang">
        ${P('calliope', 0, bulle(icone('ampoule'), .6), 'mini')}${P('thalie', 1, bulle(icone('ampoule'), .8), 'mini')}${P('uranie', 2, bulle(icone('ampoule'), 1), 'mini')}
        ${P('momos', 3, bulle('Et si… ?', 1.4), 'mini')}${P('zeus', 4, bulle('Adopté !', 3.4), 'mini')}</div>
        <div class="note" aria-hidden="true"><div class="lignes"><span>Note d'une idée (exemple)</span><span class="score">31 / 40</span></div>
        <div class="jauge"><div class="rempli"></div><div class="seuil"><span>25 = minimum</span></div></div></div></div>` },

    { titre: 'Les 12 règles d\'or', c: 'var(--or)',
      textes: ['C\'est comme le règlement d\'une école, mais pour les robots.',
        'Aucun robot ne peut le changer, même pas GAIA ou HADES.',
        'Un cadenas que les robots ne peuvent pas ouvrir bloque toute tentative.'],
      note: 'Ce « cadenas » s\'appelle le Coffre-fort : un programme sans IA qui annule toute modification des règles.',
      scene: () => `<div class="scene"><div class="main-ia">${P('une_ia', 0, bulle('Impossible !', 2.1))}</div>
        <div class="livre"><span>Les</span><b>12 règles<br>d'or</b>
        <svg class="cadenas" viewBox="0 0 56 62" aria-hidden="true"><path d="M15 28V18a13 13 0 0 1 26 0v10"/><rect x="6" y="27" width="44" height="33" rx="7"/><circle cx="28" cy="42" r="5"/></svg></div>
        <div class="regles-ex">${['Ne rien inventer', 'Protéger les animaux', 'Citer ses sources', 'Ne rien dépenser'].map((t, k) => `<span style="--i:${k}">${t}</span>`).join('')}</div></div>` },

    { titre: 'GAIA veille, HADES range', c: 'var(--gaia)',
      textes: ['GAIA surveille tout le site, comme la Terre mère veille sur tout.',
        'Elle peut mettre en pause un robot qui fait des bêtises.',
        'HADES range aux archives ce qui ne sert plus, sans rien détruire.'],
      note: 'Frein d\'urgence : si un gros problème est prouvé et que tous les robots sont d\'accord, HADES peut tout réparer pendant 2 séances seulement. Des programmes sans IA le surveillent et peuvent l\'arrêter.',
      scene: () => `<div class="scene"><div class="gaia-zone"><span class="anneau" style="--i:0"></span><span class="anneau" style="--i:1"></span>
        ${P('gaia', 0, '', 'grand')}<div class="autour">${P('cadmos', 1, '', 'mini')}${P('argos', 2, '<span class="bulle-pause" style="--d:1.8s">❚❚</span>', 'mini')}</div></div>
        <div class="hades-zone">${P('hades', 3)}<div class="boite"><div class="mini-fiche"></div>Archives</div></div></div>` },

    { titre: 'Tout est public, et tu peux aider', c: 'var(--vert)',
      textes: ['Chaque changement est noté dans le journal des mises à jour.',
        'Chaque semaine, 10 faits sont revérifiés au hasard. Trop d\'erreurs ? Tout s\'arrête.',
        'Tu vois une erreur ? Clique sur « Signaler » : elle sera vérifiée.'],
      note: 'Au-delà de 10 % d\'erreurs, les publications s\'arrêtent. Voir le <a href="journal.html">journal des mises à jour</a>.',
      scene: () => `<div class="scene"><div class="journal"><b>Journal</b>
        ${['Nouvelle fiche', 'Règle modifiée', 'Résultat d\'un vote', 'Erreur corrigée'].map((t, k) => `<span style="--i:${k}">${t}</span>`).join('')}</div>
        <div class="cote"><div class="compteur"><svg viewBox="0 0 110 64" aria-hidden="true"><path class="fond-arc" d="M10 56a45 45 0 0 1 90 0"/>
        <path class="zone-ok" d="M10 56a45 45 0 0 1 23.6-39.6"/><line class="aiguille" x1="55" y1="56" x2="55" y2="20"/></svg>Erreurs mesurées<br>chaque semaine</div>
        <span class="faux-bouton">Signaler / proposer une idée</span></div></div>` },

    { titre: 'Le savais-tu ?', c: 'var(--idees)', quiz: true,
      textes: ['Touche une carte pour découvrir la réponse.'],
      scene: () => `<div class="quiz">${[
        ['Combien de sites doivent dire la même chose ?', 'Au moins 3 !'],
        ['Qui a le droit de publier une fiche ?', 'IRIS, et elle seule.'],
        ['Un robot peut-il changer les règles d\'or ?', 'Non, jamais : le cadenas l\'en empêche.'],
        ['Une fiche remplace-t-elle un vétérinaire ?', 'Non ! Pour la santé d\'un animal, on va chez le vétérinaire.'],
      ].map(([q, r], k) => `<button type="button" class="carte-quiz" style="--i:${k}" aria-pressed="false">
        <span class="int"><span class="face"><span>${q}</span><small>Touche pour voir</small></span>
        <span class="face dos" aria-hidden="true"><b>${r}</b></span></span></button>`).join('')}</div>` },
  ];

  // --- Construction de la fenêtre ---
  const fond = document.createElement('div');
  fond.className = 'dia-fond';
  fond.hidden = true;
  fond.innerHTML = `<div class="dia" role="dialog" aria-modal="true" aria-labelledby="dia-titre" aria-roledescription="diaporama" tabindex="-1">
    <div class="dia-haut"><p class="dia-sur" id="dia-compte"></p><button type="button" class="dia-btn petit" data-action="fermer">Passer ✕</button></div>
    <div class="dia-scene" id="dia-scene"></div>
    <div class="dia-texte" id="dia-texte" aria-live="polite"></div>
    <div class="dia-points" id="dia-points"></div>
    <div class="dia-bas"><button type="button" class="dia-btn" data-action="prec">← Précédent</button>
      <button type="button" class="dia-btn principal" data-action="suiv">Suivant →</button></div></div>`;
  document.body.appendChild(fond);
  const dia = fond.querySelector('.dia'), scene = fond.querySelector('#dia-scene'), texte = fond.querySelector('#dia-texte');
  const compte = fond.querySelector('#dia-compte'), points = fond.querySelector('#dia-points');
  const bPrec = fond.querySelector('[data-action=prec]'), bSuiv = fond.querySelector('[data-action=suiv]');
  points.innerHTML = DIAPOS.map((d, k) => `<button type="button" class="dia-point" data-n="${k}" aria-label="Diapo ${k + 1} : ${d.titre.replace(/"/g, '&quot;')}"></button>`).join('');

  // Typographie française : espace insécable avant : ; ! ? » et après « (pas de signe seul en début de ligne).
  const fr = (t) => t.replace(/ ([:;!?»])/g, '\u00a0$1').replace(/« /g, '«\u00a0');
  let n = 0, ouvert = false, rendus = [];
  const vues = new Set();

  function afficher(k, sens = 1) {
    n = Math.max(0, Math.min(DIAPOS.length - 1, k));
    const d = DIAPOS[n];
    vues.add(n);
    dia.style.setProperty('--c', d.c);
    compte.textContent = `Comment ça marche ? · ${n + 1} / ${DIAPOS.length}`;
    dia.classList.remove('dia-entre-d', 'dia-entre-g');
    void dia.offsetWidth; // relance l'animation d'entrée
    dia.classList.add(sens < 0 ? 'dia-entre-g' : 'dia-entre-d');
    scene.innerHTML = `<div class="dia-anim" style="width:100%;display:grid;place-items:center">${d.scene()}</div>`;
    scene.setAttribute('aria-hidden', d.quiz ? 'false' : 'true');
    texte.innerHTML = `<div class="dia-anim"><h2 id="dia-titre">${fr(d.titre)}</h2>${d.textes.map((t, i) => `<p style="--n:${i}">${fr(t)}</p>`).join('')}
      ${d.note ? `<p class="dia-note">${fr(d.note)}</p>` : ''}${d.astuce ? `<p class="dia-astuce">${fr(d.astuce)}</p>` : ''}
      ${n === DIAPOS.length - 1 ? '<div class="dia-fin"><button type="button" class="dia-btn" data-action="debut">↺ Revoir depuis le début</button></div>' : ''}</div>`;
    points.querySelectorAll('.dia-point').forEach((p, i) => {
      p.classList.toggle('vu', vues.has(i));
      if (i === n) p.setAttribute('aria-current', 'step'); else p.removeAttribute('aria-current');
    });
    bPrec.disabled = n === 0;
    bSuiv.textContent = n === DIAPOS.length - 1 ? 'Terminer ✓' : 'Suivant →';
    // Le bouton qui avait le focus a pu disparaître : on le garde dans la fenêtre.
    if (!dia.contains(document.activeElement) || document.activeElement === document.body) bSuiv.focus({ preventScroll: true });
  }
  const suivant = () => { if (n < DIAPOS.length - 1) afficher(n + 1, 1); else fermer(); };
  const precedent = () => { if (n > 0) afficher(n - 1, -1); };

  function ouvrir(k = 0) {
    if (ouvert) return;
    ouvert = true; vues.clear();
    // Le reste de la page devient inerte (ni clic, ni focus, ni lecteur d'écran) pendant le diaporama.
    rendus = [...document.body.children].filter(e => e !== fond && !e.inert);
    rendus.forEach(e => { e.inert = true; });
    document.documentElement.style.overflow = 'hidden';
    fond.hidden = false;
    afficher(k);
    bSuiv.focus({ preventScroll: true });
  }
  function fermer() {
    if (!ouvert) return;
    ouvert = false;
    fond.hidden = true;
    scene.innerHTML = ''; texte.innerHTML = '';
    rendus.forEach(e => { e.inert = false; });
    document.documentElement.style.overflow = '';
    bouton.focus();
  }

  bouton.addEventListener('click', (e) => { e.stopPropagation(); ouvrir(0); });

  // Clic : boutons, points, cartes du quiz, liens ; ailleurs = diapo suivante (sauf sur la dernière, pour ne pas fermer par mégarde).
  let ignorerClic = false;
  fond.addEventListener('click', (e) => {
    e.stopPropagation();
    if (ignorerClic) { ignorerClic = false; return; }
    const cible = e.target.closest('button, a');
    if (!cible) { if (n < DIAPOS.length - 1) suivant(); return; }
    if (cible.classList.contains('carte-quiz')) {
      const r = cible.getAttribute('aria-pressed') !== 'true';
      cible.setAttribute('aria-pressed', String(r));
      cible.querySelector('.dos').setAttribute('aria-hidden', String(!r));
      cible.querySelector('.face:not(.dos)').setAttribute('aria-hidden', String(r));
      return;
    }
    if (cible.dataset.n) return afficher(Number(cible.dataset.n), Number(cible.dataset.n) < n ? -1 : 1);
    const a = cible.dataset.action;
    if (a === 'suiv') suivant();
    else if (a === 'prec') precedent();
    else if (a === 'fermer') fermer();
    else if (a === 'debut') { vues.clear(); afficher(0, -1); }
  });

  // Balayage gauche / droite (téléphone)
  let x0 = null, y0 = 0;
  fond.addEventListener('pointerdown', (e) => { if (e.pointerType !== 'mouse') { x0 = e.clientX; y0 = e.clientY; } });
  fond.addEventListener('pointerup', (e) => {
    if (x0 === null) return;
    const dx = e.clientX - x0, dy = e.clientY - y0;
    x0 = null;
    if (Math.abs(dx) > 50 && Math.abs(dx) > Math.abs(dy) * 1.3) {
      ignorerClic = true; setTimeout(() => { ignorerClic = false; }, 400);
      if (dx < 0) suivant(); else precedent();
    }
  });
  fond.addEventListener('pointercancel', () => { x0 = null; });

  // Clavier : flèches, Début / Fin, Échap ; Tab reste dans la fenêtre.
  document.addEventListener('keydown', (e) => {
    if (!ouvert) return;
    if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); fermer(); }
    else if (e.key === 'ArrowRight' || e.key === 'PageDown') { e.preventDefault(); suivant(); }
    else if (e.key === 'ArrowLeft' || e.key === 'PageUp') { e.preventDefault(); precedent(); }
    else if (e.key === 'Home') { e.preventDefault(); afficher(0, -1); }
    else if (e.key === 'End') { e.preventDefault(); afficher(DIAPOS.length - 1, 1); }
    else if (e.key === 'Tab') {
      const f = [...dia.querySelectorAll('button:not([disabled]), a[href]')].filter(el => el.offsetParent !== null);
      if (!f.length) return;
      const premier = f[0], dernier = f[f.length - 1];
      if (e.shiftKey && (document.activeElement === premier || !dia.contains(document.activeElement))) { e.preventDefault(); dernier.focus(); }
      else if (!e.shiftKey && (document.activeElement === dernier || !dia.contains(document.activeElement))) { e.preventDefault(); premier.focus(); }
    }
  }, true);

  const demande = new URLSearchParams(location.search).get('diapo');
  if (demande) ouvrir(Math.max(1, Number(demande) || 1) - 1);
})();
