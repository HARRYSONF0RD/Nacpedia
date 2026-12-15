// Page « La carte du site » (2026-12-14 ; en étages le 2026-12-15) : affiche site/architecture.json, écrit par
// outils/carte.py (sans IA) à chaque publication. Blocs, fichiers et liens viennent tous de ce fichier : un bloc créé
// par DÉDALE (site/architecture-descriptions.json) se range seul dans l'étage des ateliers.
// Tout s'ouvre au clic (jamais au survol), dans le panneau à côté de la carte : l'écran ne défile jamais tout seul.
(() => {
  const COULEUR = { page: 'var(--page)', script: 'var(--script)', style: 'var(--style)', module: 'var(--module)', flux: 'var(--flux)' };
  const TYPE = { page: 'Page du site', script: 'Script du site', style: 'Feuille de style', module: 'Module du gouvernement d\'IA', flux: 'Flux automatique (GitHub)' };
  // Étages lus de haut en bas : qui réveille, qui décide, qui fabrique, ce qui en sort.
  const ETAGES = [
    { titre: 'Les réveils', sous: 'GitHub lance les séances, la nuit et à chaque envoi', blocs: ['Flux automatiques (GitHub)', 'Autres outils'] },
    { titre: 'Les décideurs', sous: 'le conseil des IA, le choix des moteurs, les garde-fous', blocs: ['Gouvernement et décisions', "Aiguilleur (moteurs d'IA)", 'Sécurité et garde-fous'] },
    { titre: 'Les ateliers', sous: 'là où les fiches et le code sont fabriqués et vérifiés', blocs: ['Chaîne des fiches', 'Chaîne du code'] },
    { titre: 'Ce que vous voyez', sous: 'la mise en ligne et le site lui-même', blocs: ['Publication et suivi', 'Site public'] },
  ];
  const INFO = {
    'Flux automatiques (GitHub)': { icone: '⏰', c: 'var(--b7)', resume: 'Les réveils : GitHub lance les séances de nuit, publie le site et surveille sa santé.' },
    'Autres outils': { icone: '🧩', c: 'var(--b9)', resume: 'Petits outils qui ne rentrent dans aucun grand bloc.' },
    'Gouvernement et décisions': { icone: '🏛️', c: 'var(--b5)', resume: 'Le conseil des IA : programme des séances, idées votées, décisions et comptes rendus.' },
    "Aiguilleur (moteurs d'IA)": { icone: '🔀', c: 'var(--b2)', resume: 'Choisit quel modèle d\'IA répond à chaque agent, selon les quotas et la santé des moteurs.' },
    'Sécurité et garde-fous': { icone: '🛡️', c: 'var(--b4)', resume: 'Coffre-fort, retour en arrière, filtres : rien ne passe sans contrôle.' },
    'Chaîne des fiches': { icone: '🐟', c: 'var(--b1)', resume: 'De la recherche des sources à la fiche vérifiée : chercher, extraire, rédiger, contrôler, illustrer.' },
    'Chaîne du code': { icone: '🧰', c: 'var(--b3)', resume: 'Les IA qui proposent, mesurent et vérifient les changements du code du site.' },
    'Publication et suivi': { icone: '📣', c: 'var(--b6)', resume: 'Mise en ligne, tests, statistiques, rapports et journal public des nuits.' },
    'Site public': { icone: '🌐', c: 'var(--b8)', resume: 'Les pages, scripts et styles que vous voyez dans votre navigateur.' },
  };
  const W = 236; const H = 96; const HAUT_ETAGE = 158; const PAS = 300;
  // Le trait s'arrête à la base de la pointe (refX 1) et la pointe (13 de long) finit juste avant le bord de la tuile.
  const ECART = 15;
  const $ = (id) => document.getElementById(id);
  const SVG = 'http://www.w3.org/2000/svg';
  const nomCourt = (id) => id.split('/').pop();
  const esc = (t) => String(t ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  let carte = null; let place = {}; let blocChoisi = null; let fichierChoisi = null;

  function el(nom, attrs = {}, parent = null) {
    const e = document.createElementNS(SVG, nom);
    for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
    if (parent) parent.appendChild(e);
    return e;
  }
  function impact(id) {
    const vus = new Set(); const a = [id];
    while (a.length) { const f = a.pop(); if (vus.has(f) || !carte.noeuds[f]) continue; vus.add(f); a.push(...(carte.noeuds[f].utilise_par || [])); }
    return vus;
  }
  const info = (nom) => INFO[nom] || { icone: '✨', c: 'var(--b9)', resume: 'Bloc créé par DÉDALE, l\'Architecte IA.' };

  function placer() {
    const connus = new Set(ETAGES.flatMap((e) => e.blocs));
    const inconnus = Object.keys(carte.blocs).filter((b) => !connus.has(b));
    place = {};
    ETAGES.forEach((e, i) => {
      const blocs = e.blocs.filter((b) => carte.blocs[b]).concat(i === 2 ? inconnus : []);
      const pas = Math.min(PAS, 880 / Math.max(blocs.length, 1));
      blocs.forEach((b, k) => { place[b] = { x: 545 + (k - (blocs.length - 1) / 2) * pas, y: 30 + i * HAUT_ETAGE + 84, etage: i }; });
    });
  }

  function liensBlocs() {
    const compte = {};
    for (const n of Object.values(carte.noeuds)) for (const d of n.depend_de) {
      const m = carte.noeuds[d]; if (!m || m.bloc === n.bloc) continue;
      const cle = `${n.bloc}\u0000${m.bloc}`; compte[cle] = (compte[cle] || 0) + 1;
    }
    return Object.entries(compte).map(([k, v]) => { const [de, vers] = k.split('\u0000'); return { de, vers, n: v }; });
  }

  function chemin(a, b, decal) {
    if (a.etage === b.etage) { // même étage : de côté à côté, en arc par-dessus
      const s = Math.sign(b.x - a.x) || 1;
      if (Math.abs(b.x - a.x) > PAS * 1.5) { // pas voisines : en arc sous les tuiles, sans traverser celle du milieu
        const y = a.y + H / 2; const sx = a.x + s * 30 + decal; const ex = b.x - s * 30 + decal;
        return [sx, y, sx, y + 34, ex, y + 34, ex, y + ECART];
      }
      const sx = a.x + s * W / 2; const ex = b.x - s * (W / 2 + ECART); const y = a.y + decal * 1.6;
      return [sx, y, sx + s * 10, y, ex - s * 10, y, ex, y];
    }
    const bas = b.y > a.y;
    // décalage borné : la pointe tombe dans le tiers du milieu de la tuile, jamais dans un coin (2026-12-15)
    const borne = (v) => Math.max(-48, Math.min(48, v));
    const sx = a.x + borne((b.x - a.x) * 0.3 + decal);
    const ex = b.x + borne((a.x - b.x) * 0.3 + decal);
    const sy = a.y + (bas ? H / 2 : -H / 2); const ey = b.y + (bas ? -H / 2 - ECART : H / 2 + ECART);
    const m = (ey - sy) / 2;
    return [sx, sy, sx, sy + m, ex, ey - m, ex, ey];
  }

  function dessinerPlan() {
    const svg = $('carte'); svg.innerHTML = '';
    const defs = el('defs', {}, svg);
    const mk = el('marker', { id: 'tete', viewBox: '0 0 10 10', refX: '1', refY: '5', markerUnits: 'userSpaceOnUse', markerWidth: '13', markerHeight: '13', orient: 'auto-start-reverse' }, defs);
    el('path', { d: 'M0,0 L10,5 L0,10 z', class: 'fleche-tete' }, mk);
    ETAGES.forEach((e, i) => {
      el('rect', { x: 8, y: 30 + i * HAUT_ETAGE, width: 984, height: HAUT_ETAGE - 12, rx: 16, class: 'fond-etage' }, svg);
    });
    const gl = el('g', {}, svg);
    const titres = el('g', { class: 'etage' }, svg);
    ETAGES.forEach((e, i) => {
      const tx = el('text', { x: 26, y: 30 + i * HAUT_ETAGE + 21 }, titres);
      el('tspan', {}, tx).textContent = `${i + 1} · ${e.titre}`;
      el('tspan', { class: 'sous', dx: '10' }, tx).textContent = `— ${e.sous}`;
    });
    for (const l of liensBlocs().sort((a, b) => a.n - b.n)) {
      const a = place[l.de]; const b = place[l.vers]; if (!a || !b) continue;
      const decal = l.de < l.vers ? -7 : 7; // un aller et un retour ne se superposent pas
      const [sx, sy, c1x, c1y, c2x, c2y, ex, ey] = chemin(a, b, decal);
      const g = el('g', { class: 'fleche' + (l.n < 3 ? ' fin' : '') }, gl); g.dataset.de = l.de; g.dataset.vers = l.vers;
      const p = el('path', { d: `M${sx},${sy} C${c1x},${c1y} ${c2x},${c2y} ${ex},${ey}`, 'stroke-width': String(Math.min(4.5, 1.4 + l.n * 0.45)), 'marker-end': 'url(#tete)' }, g);
      p.style.setProperty('--long', String(Math.ceil(Math.hypot(ex - sx, ey - sy) * 1.4)));
      {
        const mx = (sx + 3 * c1x + 3 * c2x + ex) / 8; const my = (sy + 3 * c1y + 3 * c2y + ey) / 8;
        el('rect', { x: mx - 12, y: my - 9, width: 24, height: 18, rx: 9 }, g);
        el('text', { x: mx, y: my }, g).textContent = l.n;
      }
      el('title', {}, g).textContent = `${l.n} fichier(s) de « ${l.de} » s'appuient sur « ${l.vers} »`;
    }
    let k = 0;
    for (const [nom, ids] of Object.entries(carte.blocs)) {
      const p = place[nom]; if (!p) continue; const inf = info(nom);
      const g = el('g', { class: 'tuile', tabindex: '0', role: 'button', 'aria-label': `${nom} : ${ids.length} fichier(s). ${inf.resume}` }, svg);
      g.dataset.bloc = nom; g.style.setProperty('--c', inf.c); g.style.setProperty('--retard', `${k * 0.05}s`); k += 1;
      const x0 = p.x - W / 2; const y0 = p.y - H / 2;
      el('rect', { class: 'fond', x: x0, y: y0, width: W, height: H, rx: 14 }, g);
      el('rect', { class: 'bande', x: x0, y: y0 + 12, width: 5, height: H - 24, rx: 2.5 }, g);
      el('circle', { class: 'pastille', cx: x0 + 36, cy: y0 + 36, r: 21 }, g);
      el('text', { class: 'icone', x: x0 + 36, y: y0 + 37 }, g).textContent = inf.icone;
      const [l1, l2] = nom.includes(' (') ? [nom.split(' (')[0], `(${nom.split(' (')[1]}`] : [nom, ''];
      el('text', { class: 'nom', x: x0 + 66, y: y0 + 32 }, g).textContent = l1;
      el('text', { class: 'nb', x: x0 + 66, y: y0 + 51 }, g).textContent = `${ids.length} fichier${ids.length > 1 ? 's' : ''}${l2 ? ` · ${l2.slice(1, -1)}` : ''}`;
      const pas = Math.min(8.5, (W - 40) / ids.length);
      ids.forEach((id, i) => {
        const n = carte.noeuds[id];
        el('circle', { class: 'point', cx: x0 + 22 + i * pas, cy: y0 + H - 16, r: 3, fill: COULEUR[n ? n.type : 'script'] }, g);
      });
      const revoir = ids.filter((i) => carte.noeuds[i] && carte.noeuds[i].a_revoir).length;
      if (revoir) {
        el('circle', { class: 'badge', cx: x0 + W - 14, cy: y0 + 14, r: 10 }, g);
        el('text', { class: 'badge-t', x: x0 + W - 14, y: y0 + 14 }, g).textContent = revoir;
        el('title', {}, g).textContent = `${revoir} description(s) à revoir par DÉDALE`;
      }
    }
  }

  function etatPlan() {
    const n = fichierChoisi && carte.noeuds[fichierChoisi];
    const sur = new Set(n ? n.depend_de.map((d) => carte.noeuds[d] && carte.noeuds[d].bloc).filter(Boolean) : []);
    const par = new Set(n ? n.utilise_par.map((d) => carte.noeuds[d] && carte.noeuds[d].bloc).filter(Boolean) : []);
    document.querySelectorAll('.tuile').forEach((t) => {
      const nom = t.dataset.bloc;
      t.classList.toggle('actif', nom === blocChoisi);
      t.classList.toggle('lie-sur', !!n && sur.has(nom) && nom !== n.bloc);
      t.classList.toggle('lie-par', !!n && par.has(nom) && nom !== n.bloc);
    });
    document.querySelectorAll('.fleche').forEach((f) => {
      const actif = n ? (f.dataset.de === n.bloc && sur.has(f.dataset.vers)) || (f.dataset.vers === n.bloc && par.has(f.dataset.de))
        : blocChoisi && (f.dataset.de === blocChoisi || f.dataset.vers === blocChoisi);
      f.classList.toggle('actif', !!actif);
      f.classList.toggle('terne', !!(n || blocChoisi) && !actif);
    });
  }

  function remplir(html, couleur) {
    const p = $('panneau'); p.style.setProperty('--c', couleur || 'var(--vert)');
    p.classList.remove('replie'); $('poignee').setAttribute('aria-expanded', 'true'); $('poignee').textContent = '▾ réduire';
    const corps = $('corps'); corps.classList.remove('fondu'); void corps.offsetWidth;
    corps.innerHTML = html; corps.classList.add('fondu'); p.scrollTop = 0;
  }

  function ligneFichier(id) {
    const n = carte.noeuds[id];
    return `<li><button type="button" class="fichier${n.a_revoir ? ' revoir' : ''}" data-id="${esc(id)}" style="--c:${COULEUR[n.type]}">
      <span class="t">${esc(nomCourt(id))}</span><span class="m">${n.depend_de.length} ↗ · ${n.utilise_par.length} ↙</span>
      <span class="d">${esc(n.description || n.role || 'Pas encore décrit.')}</span></button></li>`;
  }

  function accueil() {
    blocChoisi = null; fichierChoisi = null; etatPlan();
    remplir(`<h2><span class="ico" aria-hidden="true">🗺️</span>Bienvenue dans les coulisses</h2>
      <p class="chapo">Nacpedia est fabriqué par une équipe d'IA encadrée par des programmes de contrôle. Cette carte montre qui fait quoi, étage par étage.</p>
      <ol class="etapes"><li><b>1</b><span>Cliquez sur une <strong>tuile</strong> de la carte : ses fichiers s'affichent ici.</span></li>
      <li><b>2</b><span>Cliquez sur un <strong>fichier</strong> pour lire son rôle, écrit par DÉDALE.</span></li>
      <li><b>3</b><span>Les traits relient les blocs (plus le trait est épais, plus il y a de fichiers liés). Ses liens s'éclairent sur la carte : tuile en <strong>pointillés dorés</strong> = il s'en sert ; <strong>contour doré</strong> = elle se sert de lui.</span></li></ol>
      <div class="legende"><span style="--c:var(--page)">page</span><span style="--c:var(--script)">script</span><span style="--c:var(--style)">style</span><span style="--c:var(--module)">module d'IA</span><span style="--c:var(--flux)">flux GitHub</span></div>`);
    if (window.matchMedia('(max-width: 980px)').matches) { // téléphone : la carte d'abord, le panneau s'ouvre au clic
      $('panneau').classList.add('replie'); $('poignee').textContent = '▴ ouvrir le panneau'; $('poignee').setAttribute('aria-expanded', 'false');
    }
  }

  function choisirBloc(nom) {
    blocChoisi = nom; fichierChoisi = null; etatPlan();
    const inf = info(nom); const ids = carte.blocs[nom];
    remplir(`<button type="button" class="retour" data-action="accueil">← Accueil de la carte</button>
      <h2><span class="ico" aria-hidden="true">${inf.icone}</span>${esc(nom)}</h2>
      <p class="chapo">${esc(inf.resume)} · ${ids.length} fichier(s)</p>
      <ul class="fichiers">${ids.map(ligneFichier).join('')}</ul>`, inf.c);
  }

  const puce = (id) => (carte.noeuds[id]
    ? `<button type="button" class="puce" data-id="${esc(id)}" style="--c:${COULEUR[carte.noeuds[id].type]}">${esc(nomCourt(id))}</button>` : `<span>${esc(id)}</span>`);
  const liste = (ids) => (ids && ids.length ? ids.map(puce).join('') : '<span class="vide">aucun</span>');

  function montrer(id) {
    const n = carte.noeuds[id]; if (!n) return;
    blocChoisi = n.bloc; fichierChoisi = id; etatPlan();
    remplir(`<button type="button" class="retour" data-action="bloc" data-bloc="${esc(n.bloc)}">← ${esc(n.bloc)}</button>
      <div class="detail"><h2>${esc(nomCourt(id))}</h2>
      <p class="type">${TYPE[n.type]} · ${esc(id)} · ${n.lignes} lignes</p>
      ${n.role ? `<p><strong>D'après le code :</strong> ${esc(n.role)}</p>` : ''}
      ${n.description ? `<p class="desc"><strong>${esc(n.decrit_par || 'DÉDALE')}</strong>${n.decrit_le ? ` (${esc(n.decrit_le)})` : ''} : ${esc(n.description)}</p>`
        : (n.type !== 'flux' ? '<p class="desc vide">Pas encore décrit par DÉDALE.</p>' : '')}
      ${n.a_revoir ? '<p class="revoir">⟳ Ce fichier a changé depuis sa description : DÉDALE doit la revoir.</p>' : ''}
      <dl><dt>S'appuie sur</dt><dd>${liste(n.depend_de)}</dd><dt>Utilisé par</dt><dd>${liste(n.utilise_par)}</dd>
        ${n.agents && n.agents.length ? `<dt>Agents IA</dt><dd>${n.agents.map(esc).join(', ')}</dd>` : ''}
        ${n.lit && n.lit.length ? `<dt>Données lues</dt><dd>${n.lit.map(esc).join(', ')}</dd>` : ''}
        ${n.tests && n.tests.length ? `<dt>Tests</dt><dd>${n.tests.map((t) => esc(nomCourt(t))).join(', ')}</dd>` : ''}
        <dt>Si on le modifie</dt><dd>${impact(id).size - 1} autre(s) fichier(s) concerné(s)</dd></dl></div>`, COULEUR[n.type]);
  }

  function chercher(q) {
    const tuiles = document.querySelectorAll('.tuile');
    if (q.length < 2) { tuiles.forEach((t) => t.classList.remove('terne')); if (blocChoisi) choisirBloc(blocChoisi); else accueil(); return; }
    const ids = Object.keys(carte.noeuds).filter((id) => {
      const n = carte.noeuds[id];
      return [id, n.role, n.description, (n.agents || []).join(' ')].join(' ').toLowerCase().includes(q);
    });
    const blocs = new Set(ids.map((i) => carte.noeuds[i].bloc));
    tuiles.forEach((t) => t.classList.toggle('terne', !blocs.has(t.dataset.bloc)));
    remplir(`<h2><span class="ico" aria-hidden="true">🔎</span>« ${esc(q)} »</h2>
      <p class="chapo">${ids.length} fichier(s), dans ${blocs.size} tuile(s) éclairée(s) sur la carte</p>
      <ul class="fichiers">${ids.map(ligneFichier).join('') || '<li class="vide">Rien trouvé.</li>'}</ul>`, 'var(--or)');
  }

  function dessiner() {
    const noeuds = Object.values(carte.noeuds);
    const liens = noeuds.reduce((s, n) => s + n.depend_de.filter((d) => carte.noeuds[d]).length, 0);
    const decrits = noeuds.filter((n) => n.description).length;
    const date = new Date(carte.genere_le).toLocaleString('fr-FR', { dateStyle: 'long', timeStyle: 'short' });
    $('chiffres').innerHTML = `<li><b>${noeuds.length}</b> fichiers</li><li><b>${liens}</b> liens</li><li><b>${Object.keys(carte.blocs).length}</b> blocs</li>`
      + `<li><b>${decrits}</b> décrits par DÉDALE</li><li>lue dans le code le ${esc(date)}</li>`;
    placer(); dessinerPlan(); accueil();
    $('liens').innerHTML = liensBlocs().sort((a, b) => b.n - a.n)
      .map((l) => `<li><span>${esc(l.de)} → ${esc(l.vers)}</span><b>${l.n}</b></li>`).join('') || '<li class="vide">aucun</li>';
  }

  document.addEventListener('click', (e) => {
    const t = e.target && e.target.closest ? e.target : null; if (!t) return;
    const f = t.closest('.fichier, .puce'); if (f) { montrer(f.dataset.id); return; }
    const r = t.closest('.retour'); if (r) { if (r.dataset.action === 'bloc') choisirBloc(r.dataset.bloc); else accueil(); return; }
    const b = t.closest('.tuile'); if (b) { choisirBloc(b.dataset.bloc); return; }
    if (t.closest('#poignee')) {
      const p = $('panneau'); const replie = p.classList.toggle('replie');
      $('poignee').textContent = replie ? '▴ ouvrir le panneau' : '▾ réduire'; $('poignee').setAttribute('aria-expanded', String(!replie));
    }
  });
  document.addEventListener('keydown', (e) => {
    const b = e.target.closest && e.target.closest('.tuile');
    if (b && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); choisirBloc(b.dataset.bloc); }
  });
  $('recherche').addEventListener('input', (e) => chercher(e.target.value.trim().toLowerCase()));

  // « Tous les liens entre les blocs » : ouverture et fermeture en douceur (hauteur + fondu), au clic (2026-12-15).
  (function deroulant() {
    const d = document.querySelector('.liens-blocs'); if (!d) return;
    const resume = d.querySelector('summary'); const corps = d.querySelector('ul');
    const calme = window.matchMedia('(prefers-reduced-motion: reduce)');
    let anim = null;
    resume.addEventListener('click', (e) => {
      if (calme.matches || !corps.animate) return; // mouvement réduit : ouverture directe
      e.preventDefault();
      const ouvrir = !d.open || d.classList.contains('ferme');
      if (anim) anim.cancel();
      d.classList.remove('ferme');
      if (ouvrir) d.open = true; else d.classList.add('ferme');
      const h = corps.scrollHeight;
      anim = corps.animate(ouvrir
        ? [{ height: '0px', opacity: 0 }, { height: h + 'px', opacity: 1 }]
        : [{ height: h + 'px', opacity: 1 }, { height: '0px', opacity: 0 }],
      { duration: Math.min(520, 220 + h * 0.4), easing: 'cubic-bezier(.2,.7,.2,1)' });
      corps.style.overflow = 'hidden';
      anim.onfinish = () => { corps.style.overflow = ''; anim = null; if (!ouvrir) { d.open = false; d.classList.remove('ferme'); } };
    });
  })();

  fetch('architecture.json', { cache: 'no-cache' }).then((r) => r.json()).then((c) => { carte = c; dessiner(); })
    .catch(() => { $('carte').innerHTML = '<text x="500" y="330" text-anchor="middle" fill="currentColor">La carte n\'a pas pu être chargée.</text>'; });
})();
