// Page « La carte du site » (2026-12-14 ; carte dessinée le 2026-12-15) : affiche site/architecture.json, écrit par
// outils/carte.py (sans IA) à chaque publication. Les blocs, les fichiers et les liens viennent tous de ce fichier :
// un bloc créé par DÉDALE (via site/architecture-descriptions.json) apparaît seul sur un emplacement libre.
// Tout s'ouvre au clic (jamais au survol) ; aucune donnée personnelle.
(() => {
  const COULEUR = { page: 'var(--page)', script: 'var(--script)', style: 'var(--style)', module: 'var(--module)', flux: 'var(--flux)' };
  const TYPE = { page: 'Page du site', script: 'Script du site', style: 'Feuille de style', module: 'Module du gouvernement d\'IA', flux: 'Flux automatique (GitHub)' };
  const TYPE_COURT = { page: 'page', script: 'script', style: 'style', module: 'module', flux: 'flux' };
  // Présentation des blocs connus (place sur le plan, icône, phrase pour le public). Un bloc inconnu reçoit une place libre.
  const BLOCS = {
    'Flux automatiques (GitHub)': { x: 500, y: 95, icone: '⏰', c: 'var(--b7)', resume: 'Les réveils : GitHub lance les séances de nuit, publie le site et surveille sa santé.' },
    'Gouvernement et décisions': { x: 265, y: 250, icone: '🏛️', c: 'var(--b5)', resume: 'Le conseil des IA : programme des séances, idées votées, décisions et comptes rendus.' },
    "Aiguilleur (moteurs d'IA)": { x: 770, y: 250, icone: '🔀', c: 'var(--b2)', resume: 'Choisit quel modèle d\'IA répond à chaque agent, selon les quotas et la santé des moteurs.' },
    'Sécurité et garde-fous': { x: 115, y: 590, icone: '🛡️', c: 'var(--b4)', resume: 'Coffre-fort, retour en arrière, filtres : rien ne passe sans contrôle.' },
    'Chaîne des fiches': { x: 345, y: 455, icone: '🐟', c: 'var(--b1)', resume: 'De la recherche des sources à la fiche vérifiée : chercher, extraire, rédiger, contrôler, illustrer.' },
    'Chaîne du code': { x: 690, y: 455, icone: '🧰', c: 'var(--b3)', resume: 'Les IA qui proposent, mesurent et vérifient les changements du code du site.' },
    'Publication et suivi': { x: 520, y: 610, icone: '📣', c: 'var(--b6)', resume: 'Mise en ligne, tests, statistiques, rapports et journal public des nuits.' },
    'Site public': { x: 880, y: 600, icone: '🌐', c: 'var(--b8)', resume: 'Les pages, scripts et styles que vous voyez dans votre navigateur.' },
    'Autres outils': { x: 115, y: 95, icone: '🧩', c: 'var(--b9)', resume: 'Petits outils qui ne rentrent dans aucun grand bloc.' },
  };
  const LIBRES = [[885, 95], [115, 360], [500, 290], [885, 400], [300, 640]];
  const ICONES_LIBRES = ['✨', '📦', '🔭', '🧪', '🗂️'];
  const $ = (id) => document.getElementById(id);
  const SVG = 'http://www.w3.org/2000/svg';
  const nomCourt = (id) => id.split('/').pop();
  const esc = (t) => String(t ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  let carte = null;
  let place = {};
  let blocChoisi = null;
  let fichierChoisi = null;

  function el(nom, attrs = {}, parent = null) {
    const e = document.createElementNS(SVG, nom);
    for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
    if (parent) parent.appendChild(e);
    return e;
  }

  function impact(id) { // le fichier + tout ce qui en dépend, de proche en proche
    const vus = new Set(); const a = [id];
    while (a.length) { const f = a.pop(); if (vus.has(f) || !carte.noeuds[f]) continue; vus.add(f); a.push(...(carte.noeuds[f].utilise_par || [])); }
    return vus;
  }

  const rayon = (n) => 32 + 5.6 * Math.sqrt(n);

  function placer() {
    place = {}; let i = 0;
    for (const nom of Object.keys(carte.blocs)) {
      const p = BLOCS[nom] || { x: LIBRES[i % LIBRES.length][0], y: LIBRES[i % LIBRES.length][1], icone: ICONES_LIBRES[i % ICONES_LIBRES.length],
        c: `var(--b${(i % 9) + 1})`, resume: 'Bloc créé par DÉDALE, l\'Architecte IA.' };
      if (!BLOCS[nom]) i += 1;
      place[nom] = { ...p, r: rayon(carte.blocs[nom].length) };
    }
  }

  function liensBlocs() {
    const compte = {};
    for (const n of Object.values(carte.noeuds)) for (const d of n.depend_de) {
      const m = carte.noeuds[d]; if (!m || m.bloc === n.bloc) continue;
      const cle = `${n.bloc}\u0000${m.bloc}`; compte[cle] = (compte[cle] || 0) + 1;
    }
    return Object.entries(compte).map(([k, v]) => { const [de, vers] = k.split('\u0000'); return { de, vers, n: v }; });
  }

  function dessinerPlan() {
    const svg = $('carte'); svg.innerHTML = '';
    const defs = el('defs', {}, svg);
    const m = el('marker', { id: 'tete', viewBox: '0 0 10 10', refX: '8', refY: '5', markerUnits: 'userSpaceOnUse', markerWidth: '14', markerHeight: '14', orient: 'auto-start-reverse' }, defs);
    el('path', { d: 'M0,0 L10,5 L0,10 z', class: 'fleche-tete' }, m);
    const gl = el('g', {}, svg);
    for (const l of liensBlocs().sort((a, b) => a.n - b.n)) {
      const a = place[l.de]; const b = place[l.vers]; if (!a || !b) continue;
      const dx = b.x - a.x; const dy = b.y - a.y; const d = Math.hypot(dx, dy) || 1;
      const ux = dx / d; const uy = dy / d;
      const courbe = Math.min(70, d * 0.18); // courbe vers la droite du trajet : les allers et retours ne se superposent pas
      const cx = (a.x + b.x) / 2 - uy * courbe; const cy = (a.y + b.y) / 2 + ux * courbe;
      const sx = a.x + ux * (a.r + 4); const sy = a.y + uy * (a.r + 4);
      const ex = b.x - ux * (b.r + 9); const ey = b.y - uy * (b.r + 9);
      const g = el('g', { class: 'fleche' + (l.n === 1 ? ' fin' : '') }, gl); g.dataset.de = l.de; g.dataset.vers = l.vers;
      const p = el('path', { d: `M${sx},${sy} Q${cx},${cy} ${ex},${ey}`, 'stroke-width': String(1.6 + l.n * 0.55), 'marker-end': 'url(#tete)' }, g);
      p.style.setProperty('--long', String(Math.ceil(d * 1.2)));
      const mx = 0.25 * sx + 0.5 * cx + 0.25 * ex; const my = 0.25 * sy + 0.5 * cy + 0.25 * ey;
      if (l.n > 1) { // un lien à un seul fichier reste un trait fin, sans pastille : la carte reste lisible
        el('rect', { x: mx - 13, y: my - 10, width: 26, height: 20, rx: 10 }, g);
        el('text', { x: mx, y: my }, g).textContent = l.n;
      }
      el('title', {}, g).textContent = `${l.n} fichier(s) de « ${l.de} » s'appuient sur « ${l.vers} »`;
    }
    let k = 0;
    for (const [nom, ids] of Object.entries(carte.blocs)) {
      const p = place[nom];
      const g = el('g', { class: 'bulle', tabindex: '0', role: 'button', 'aria-label': `${nom} : ${ids.length} fichier(s). ${p.resume}` }, svg);
      g.dataset.bloc = nom; g.style.setProperty('--c', p.c); g.style.setProperty('--retard', `${k * 0.06}s`); k += 1;
      el('circle', { class: 'halo', cx: p.x, cy: p.y, r: p.r + 12 }, g);
      el('circle', { class: 'fond', cx: p.x, cy: p.y, r: p.r }, g);
      ids.forEach((id, i) => { // un point par fichier, sur l'anneau intérieur, à la couleur de son type
        const ang = -Math.PI / 2 + (2 * Math.PI * i) / ids.length;
        const n = carte.noeuds[id];
        el('circle', { class: 'point', cx: p.x + Math.cos(ang) * (p.r - 9), cy: p.y + Math.sin(ang) * (p.r - 9), r: ids.length > 20 ? 3.4 : 4.2, fill: COULEUR[n ? n.type : 'script'] }, g);
      });
      el('text', { class: 'icone', x: p.x, y: p.y - 6 }, g).textContent = p.icone;
      el('text', { class: 'nb', x: p.x, y: p.y + 24 }, g).textContent = ids.length;
      const [l1, l2] = nom.includes(' (') ? [nom.split(' (')[0], `(${nom.split(' (')[1]}`] : [nom, ''];
      el('text', { class: 'nom', x: p.x, y: p.y + p.r + 24 }, g).textContent = l1;
      if (l2) el('text', { class: 'nom2', x: p.x, y: p.y + p.r + 42 }, g).textContent = l2;
      const revoir = ids.filter((i) => carte.noeuds[i] && carte.noeuds[i].a_revoir).length;
      if (revoir) {
        el('circle', { class: 'badge', cx: p.x + p.r * 0.72, cy: p.y - p.r * 0.72, r: 11 }, g);
        el('text', { class: 'badge-t', x: p.x + p.r * 0.72, y: p.y - p.r * 0.72 }, g).textContent = '⟳';
        el('title', {}, g).textContent = `${revoir} description(s) à revoir par DÉDALE`;
      }
    }
  }

  function carteFichier(id) {
    const n = carte.noeuds[id];
    const b = document.createElement('button');
    b.type = 'button'; b.className = 'fichier' + (n.a_revoir ? ' revoir' : '');
    b.dataset.id = id; b.style.setProperty('--c', COULEUR[n.type]);
    b.setAttribute('aria-pressed', String(id === fichierChoisi));
    const texte = n.description || n.role || 'Pas encore décrit.';
    b.innerHTML = `<span class="t"><span>${esc(nomCourt(id))}</span><small>${TYPE_COURT[n.type]}</small></span>
      <span class="d">${esc(texte)}</span>
      <span class="m">s'appuie sur ${n.depend_de.length} · utilisé par ${n.utilise_par.length}${n.agents && n.agents.length ? ` · ${n.agents.length} agent(s) IA` : ''}</span>`;
    return b;
  }

  function puce(id) {
    const n = carte.noeuds[id];
    if (!n) return `<span>${esc(id)}</span>`;
    return `<button type="button" class="puce" data-id="${esc(id)}" style="--c:${COULEUR[n.type]}">${esc(nomCourt(id))}</button>`;
  }
  const liste = (ids) => (ids && ids.length ? ids.map(puce).join('') : '<span class="vide">aucun</span>');

  function montrerZone(ids, titre, sousTitre, icone, couleur) {
    const z = $('zone');
    z.innerHTML = `<div class="zone-tete" style="--c:${couleur}"><span class="ico" aria-hidden="true">${icone}</span><div><h2>${esc(titre)}</h2><p>${esc(sousTitre)}</p></div></div>`;
    const grille = document.createElement('div'); grille.className = 'fichiers';
    ids.forEach((id, i) => { const c = carteFichier(id); c.style.animationDelay = `${Math.min(i, 20) * 0.025}s`; grille.appendChild(c); });
    if (!ids.length) grille.innerHTML = '<p class="vide">Aucun fichier.</p>';
    z.appendChild(grille);
  }

  function choisirBloc(nom, defiler = true) {
    blocChoisi = nom; const p = place[nom];
    montrerZone(carte.blocs[nom], nom, `${p.resume} · ${carte.blocs[nom].length} fichier(s)`, p.icone, p.c);
    etatPlan();
    if (defiler) $('zone').scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  function etatPlan() {
    const n = fichierChoisi && carte.noeuds[fichierChoisi];
    const sur = new Set(n ? n.depend_de.map((d) => carte.noeuds[d] && carte.noeuds[d].bloc).filter(Boolean) : []);
    const par = new Set(n ? n.utilise_par.map((d) => carte.noeuds[d] && carte.noeuds[d].bloc).filter(Boolean) : []);
    document.querySelectorAll('.bulle').forEach((b) => {
      const nom = b.dataset.bloc;
      b.classList.toggle('actif', nom === blocChoisi);
      b.classList.toggle('lie-sur', !!n && sur.has(nom) && nom !== n.bloc);
      b.classList.toggle('lie-par', !!n && par.has(nom) && nom !== n.bloc);
    });
    document.querySelectorAll('.fleche').forEach((f) => {
      const actif = n ? (f.dataset.de === n.bloc && sur.has(f.dataset.vers)) || (f.dataset.vers === n.bloc && par.has(f.dataset.de))
        : blocChoisi && (f.dataset.de === blocChoisi || f.dataset.vers === blocChoisi);
      f.classList.toggle('actif', !!actif);
      f.classList.toggle('terne', !!(n || blocChoisi) && !actif);
    });
  }

  function montrer(id) {
    const n = carte.noeuds[id]; if (!n) return;
    fichierChoisi = id;
    if (blocChoisi !== n.bloc && !$('recherche').value.trim()) choisirBloc(n.bloc, false);
    document.querySelectorAll('.fichier').forEach((f) => f.setAttribute('aria-pressed', String(f.dataset.id === id)));
    etatPlan();
    const touches = impact(id);
    const d = $('detail');
    d.style.setProperty('--c', COULEUR[n.type]);
    d.innerHTML = `<h3><span>${esc(nomCourt(id))}</span><button type="button" id="fermer">Fermer</button></h3>
      <p class="type">${TYPE[n.type]} · ${esc(id)} · ${n.lignes} lignes · bloc « ${esc(n.bloc)} »</p>
      ${n.role ? `<p><strong>D'après le code :</strong> ${esc(n.role)}</p>` : ''}
      ${n.description ? `<p class="desc"><strong>Description de ${esc(n.decrit_par || 'DÉDALE')}</strong>${n.decrit_le ? ` (${esc(n.decrit_le)})` : ''} : ${esc(n.description)}</p>`
        : (n.type !== 'flux' ? '<p class="desc vide">Pas encore décrit par DÉDALE.</p>' : '')}
      ${n.a_revoir ? '<p class="revoir">⟳ Ce fichier a changé depuis sa description : DÉDALE doit la revoir.</p>' : ''}
      <dl>
        <dt>S'appuie sur</dt><dd>${liste(n.depend_de)}</dd>
        <dt>Utilisé par</dt><dd>${liste(n.utilise_par)}</dd>
        ${n.agents && n.agents.length ? `<dt>Agents IA</dt><dd>${n.agents.map(esc).join(', ')}</dd>` : ''}
        ${n.lit && n.lit.length ? `<dt>Données lues</dt><dd>${n.lit.map(esc).join(', ')}</dd>` : ''}
        ${n.tests && n.tests.length ? `<dt>Tests</dt><dd>${n.tests.map((t) => esc(nomCourt(t))).join(', ')}</dd>` : ''}
        <dt>Si on le modifie</dt><dd>${touches.size - 1} autre(s) fichier(s) concerné(s)</dd>
        <dt>Sur la carte</dt><dd>bulle en pointillés = il s'appuie sur ce bloc ; bulle éclairée = ce bloc l'utilise</dd>
      </dl>`;
    d.hidden = false;
    $('fermer').addEventListener('click', () => {
      d.hidden = true; fichierChoisi = null;
      document.querySelectorAll('.fichier').forEach((f) => f.setAttribute('aria-pressed', 'false'));
      etatPlan();
    });
  }

  function chercher(q) {
    const bulles = document.querySelectorAll('.bulle');
    if (q.length < 2) {
      bulles.forEach((b) => b.classList.remove('terne'));
      if (blocChoisi) choisirBloc(blocChoisi, false); else accueil();
      return;
    }
    const ids = Object.keys(carte.noeuds).filter((id) => {
      const n = carte.noeuds[id];
      return [id, n.role, n.description, (n.agents || []).join(' ')].join(' ').toLowerCase().includes(q);
    });
    const blocs = new Set(ids.map((i) => carte.noeuds[i].bloc));
    bulles.forEach((b) => b.classList.toggle('terne', !blocs.has(b.dataset.bloc)));
    montrerZone(ids, `Recherche « ${q} »`, `${ids.length} fichier(s) trouvé(s), dans ${blocs.size} bloc(s) éclairé(s) sur la carte`, '🔎', 'var(--or)');
  }

  function accueil() {
    $('zone').innerHTML = '<p class="vide">Cliquez sur une bulle de la carte pour voir ses fichiers.</p>';
  }

  function dessiner() {
    const noeuds = Object.values(carte.noeuds);
    const liens = noeuds.reduce((s, n) => s + n.depend_de.filter((d) => carte.noeuds[d]).length, 0);
    const decrits = noeuds.filter((n) => n.description).length;
    const date = new Date(carte.genere_le).toLocaleString('fr-FR', { dateStyle: 'long', timeStyle: 'short' });
    $('chiffres').innerHTML = `<li><b>${noeuds.length}</b> fichiers</li><li><b>${liens}</b> liens</li><li><b>${Object.keys(carte.blocs).length}</b> blocs</li>`
      + `<li><b>${decrits}</b> décrits par DÉDALE</li><li>lue dans le code le ${esc(date)}</li>`;
    placer();
    dessinerPlan();
    accueil();
    $('liens').innerHTML = liensBlocs().sort((a, b) => b.n - a.n)
      .map((l) => `<li><span>${esc(l.de)} → ${esc(l.vers)}</span><b>${l.n}</b></li>`).join('') || '<li class="vide">aucun</li>';
  }

  document.addEventListener('click', (e) => {
    const f = e.target.closest && e.target.closest('.fichier, .puce');
    if (f) { montrer(f.dataset.id); return; }
    const b = e.target.closest && e.target.closest('.bulle');
    if (b) choisirBloc(b.dataset.bloc);
  });
  document.addEventListener('keydown', (e) => {
    const b = e.target.closest && e.target.closest('.bulle');
    if (b && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); choisirBloc(b.dataset.bloc); }
  });
  $('recherche').addEventListener('input', (e) => chercher(e.target.value.trim().toLowerCase()));

  fetch('architecture.json', { cache: 'no-cache' }).then((r) => r.json()).then((c) => { carte = c; dessiner(); })
    .catch(() => { $('carte').innerHTML = '<text x="500" y="350" text-anchor="middle" fill="currentColor">La carte n\'a pas pu être chargée.</text>'; });
})();
