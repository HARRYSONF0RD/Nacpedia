// Page « La carte du site » (2026-12-14) : affiche site/architecture.json, écrit par outils/carte.py (sans IA) à chaque
// publication. Tout s'ouvre au clic (jamais au survol) ; aucune donnée personnelle.
(() => {
  const COULEUR = { page: 'var(--page)', script: 'var(--script)', style: 'var(--style)', module: 'var(--module)', flux: 'var(--flux)' };
  const TYPE = { page: 'Page du site', script: 'Script du site', style: 'Feuille de style', module: 'Module du gouvernement d\'IA', flux: 'Flux automatique (GitHub)' };
  const $ = (id) => document.getElementById(id);
  const nomCourt = (id) => id.split('/').pop();
  const esc = (t) => String(t ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  let carte = null;
  let choisi = null;

  function impact(id) { // le fichier + tout ce qui en dépend, de proche en proche
    const vus = new Set(); const a = [id];
    while (a.length) { const f = a.pop(); if (vus.has(f) || !carte.noeuds[f]) continue; vus.add(f); a.push(...(carte.noeuds[f].utilise_par || [])); }
    return vus;
  }

  function puce(id) {
    const n = carte.noeuds[id];
    const b = document.createElement('button');
    b.type = 'button'; b.className = 'puce' + (n && n.a_revoir ? ' revoir' : '');
    b.dataset.id = id; b.style.setProperty('--c', COULEUR[n ? n.type : 'script']);
    b.textContent = nomCourt(id); b.title = n ? (n.description || n.role || '') : id;
    b.setAttribute('aria-pressed', 'false');
    return b;
  }

  function liste(ids) {
    if (!ids || !ids.length) return '<span class="vide">aucun</span>';
    return ids.map((i) => (carte.noeuds[i] ? puce(i).outerHTML : `<span>${esc(i)}</span>`)).join('');
  }

  function montrer(id) {
    const n = carte.noeuds[id]; if (!n) return;
    choisi = id;
    const touches = impact(id);
    document.querySelectorAll('.puce').forEach((p) => {
      p.setAttribute('aria-pressed', String(p.dataset.id === id));
      p.classList.toggle('lie', p.dataset.id !== id && (n.depend_de.includes(p.dataset.id) || n.utilise_par.includes(p.dataset.id)));
    });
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
      </dl>`;
    d.hidden = false;
    $('fermer').addEventListener('click', () => { d.hidden = true; choisi = null; document.querySelectorAll('.puce').forEach((p) => { p.setAttribute('aria-pressed', 'false'); p.classList.remove('lie'); }); });
  }

  function dessiner() {
    const noeuds = Object.values(carte.noeuds);
    const liens = noeuds.reduce((s, n) => s + n.depend_de.filter((d) => carte.noeuds[d]).length, 0);
    const decrits = noeuds.filter((n) => n.description).length;
    const date = new Date(carte.genere_le).toLocaleString('fr-FR', { dateStyle: 'long', timeStyle: 'short' });
    $('chiffres').innerHTML = `<li><b>${noeuds.length}</b> fichiers</li><li><b>${liens}</b> liens</li><li><b>${Object.keys(carte.blocs).length}</b> blocs</li>`
      + `<li><b>${decrits}</b> décrits par DÉDALE</li><li>lue dans le code le ${esc(date)}</li>`;
    const blocs = $('blocs'); blocs.innerHTML = '';
    for (const [nom, ids] of Object.entries(carte.blocs)) {
      const s = document.createElement('section'); s.className = 'bloc';
      s.innerHTML = `<h2>${esc(nom)}</h2><p class="nb">${ids.length} fichier(s)</p>`;
      const p = document.createElement('div'); p.className = 'puces';
      ids.forEach((i) => p.appendChild(puce(i)));
      s.appendChild(p); blocs.appendChild(s);
    }
    const compte = {};
    for (const n of noeuds) for (const d of n.depend_de) {
      const m = carte.noeuds[d]; if (!m || m.bloc === n.bloc) continue;
      const cle = `${n.bloc} → ${m.bloc}`; compte[cle] = (compte[cle] || 0) + 1;
    }
    $('liens').innerHTML = Object.entries(compte).sort((a, b) => b[1] - a[1])
      .map(([c, v]) => `<li><span>${esc(c)}</span><b>${v}</b></li>`).join('') || '<li class="vide">aucun</li>';
  }

  document.addEventListener('click', (e) => {
    const p = e.target.closest && e.target.closest('.puce');
    if (p) montrer(p.dataset.id);
  });
  $('recherche').addEventListener('input', (e) => {
    const q = e.target.value.trim().toLowerCase();
    document.querySelectorAll('#blocs .puce').forEach((p) => {
      const n = carte.noeuds[p.dataset.id];
      const texte = [p.dataset.id, n.role, n.description, (n.agents || []).join(' ')].join(' ').toLowerCase();
      p.classList.toggle('cache', q.length > 1 && !texte.includes(q));
    });
  });

  fetch('architecture.json', { cache: 'no-cache' }).then((r) => r.json()).then((c) => { carte = c; dessiner(); })
    .catch(() => { $('blocs').innerHTML = '<p class="vide">La carte n\'a pas pu être chargée.</p>'; });
})();
