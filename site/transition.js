/* ============================================================
   Nacpedia — transitions thématiques (partagé portail + wikis)
   Un motif par univers : bulles (aquariophilie), feuillage (terrariophilie),
   traces de pattes (petits mammifères), plumes (oiseaux).

   NacTransition.jouer(theme, auChangement) :
     1. phase « couverture » : l'effet recouvre l'écran (fond opaque + motif) ;
     2. auChangement() est appelé écran couvert (changement de vue) ;
     3. phase « retrait » : l'effet se retire en douceur.
   NacTransition.naviguer(theme, url) : même effet entre deux pages — couverture,
   puis navigation ; la page d'arrivée (qui charge ce script dans son <head>,
   sans defer) rejoue le retrait. Thème + graine mémorisés dans sessionStorage
   (mêmes motifs aux mêmes endroits : aucun saut visible entre les pages).
   Les liens portail <-> wiki sont interceptés automatiquement (voir plus bas).
   Ne bloque jamais : en cas d'échec, l'action (changement / navigation) a lieu quand même.
   ============================================================ */
(function () {
  const svgUri = (corps, vb) => `url("data:image/svg+xml,${encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="${vb}">${corps}</svg>`)}")`;
  const entre = (rnd, a, b) => a + rnd() * (b - a);

  // Élément de motif : positionné à son point de repos (transform inline) ; les animations le font venir / partir.
  // depart / sortie : { t: transform, o: opacité }.
  function sprite(couche, { image, l, h, x, y, repos, depart, sortie, dc, dr, fond }) {
    const b = document.createElement('div');
    b.style.cssText = `position:absolute;left:${x}px;top:${y}px;width:${l}px;height:${h}px;pointer-events:none;will-change:transform,opacity;`
      + (image ? `background:${image} center/contain no-repeat;` : '') + (fond || '') + `transform:${repos};`;
    couche.appendChild(b);
    return { b, repos, depart, sortie, dc, dr };
  }

  /* --- Aquariophilie : bulles qui montent du bas --- */
  function fabriquerBulles(couche, rnd) {
    const L = window.innerWidth, H = window.innerHeight;
    const n = L < 600 ? 32 : 52;
    const els = [];
    for (let i = 0; i < n; i++) {
      const d = 36 + rnd() * (L < 600 ? 110 : 180);
      const x = rnd() * (L - d / 2) - d / 4, y = rnd() * (H - d / 2) - d / 4;
      els.push(sprite(couche, {
        l: d, h: d, x, y, repos: 'translate3d(0,0,0) scale(1)',
        fond: 'border-radius:50%;background:radial-gradient(circle at 30% 28%,rgba(255,255,255,.85) 0 6%,rgba(255,255,255,.25) 7% 45%,rgba(190,235,245,.35) 70%,rgba(255,255,255,.55) 100%);box-shadow:inset 0 0 0 2px rgba(255,255,255,.55);',
        depart: { t: `translate3d(0,${H * 1.2}px,0) scale(.6)`, o: 0.95 },
        sortie: { t: `translate3d(0,${-H * 1.3}px,0) scale(1.1)`, o: 0.9 },
        dc: (1 - y / H) * 120, dr: (y / H) * 100
      }));
    }
    return els;
  }

  /* --- Terrariophilie : feuillage qui balaie l'écran en diagonale --- */
  function fabriquerFeuilles(couche, rnd) {
    const L = window.innerWidth, H = window.innerHeight;
    const n = L < 600 ? 30 : 48;
    const verts = ['#4f9a55', '#3a7d44', '#6dae5a', '#2f6b37'];
    const els = [];
    for (let i = 0; i < n; i++) {
      const d = 70 + rnd() * (L < 600 ? 100 : 150);
      const x = rnd() * (L - d / 2) - d / 4, y = rnd() * (H - d / 2) - d / 4;
      const r = Math.round(rnd() * 360);
      const vert = verts[Math.floor(rnd() * verts.length)];
      els.push(sprite(couche, {
        l: d, h: d, x, y,
        image: svgUri(`<path d="M4 96C4 40 40 4 96 4 96 60 60 96 4 96Z" fill="${vert}"/><path d="M4 96 74 26" stroke="#1f4a27" stroke-width="3" fill="none"/>`, '0 0 100 100'),
        repos: `translate3d(0,0,0) rotate(${r}deg) scale(1)`,
        depart: { t: `translate3d(${-L * 0.45}px,${H * 1.2}px,0) rotate(${r - 80}deg) scale(.5)`, o: 1 },
        sortie: { t: `translate3d(${L * 0.45}px,${-H * 1.3}px,0) rotate(${r + 80}deg) scale(1.05)`, o: 1 },
        dc: (1 - y / H) * 120, dr: (y / H) * 100
      }));
    }
    return els;
  }

  /* --- Petits mammifères : traces de pattes qui défilent de gauche à droite --- */
  function fabriquerPattes(couche, rnd) {
    const L = window.innerWidth, H = window.innerHeight;
    const cote = L < 600 ? 120 : 150;
    const cols = Math.ceil(L / cote) + 1, lignes = Math.ceil(H / cote) + 1;
    const patte = svgUri('<g fill="#f6e7d2"><ellipse cx="50" cy="68" rx="25" ry="20"/><ellipse cx="20" cy="44" rx="9" ry="13" transform="rotate(-22 20 44)"/><ellipse cx="40" cy="26" rx="9" ry="14"/><ellipse cx="60" cy="26" rx="9" ry="14"/><ellipse cx="80" cy="44" rx="9" ry="13" transform="rotate(22 80 44)"/></g>', '0 0 100 100');
    const els = [];
    for (let c = 0; c < cols; c++) {
      for (let k = 0; k < lignes; k++) {
        const d = entre(rnd, 84, 128);
        const x = c * cote + rnd() * (cote - d / 2) - d / 4 + (k % 2 ? cote / 3 : 0), y = k * cote + rnd() * 24 - 12;
        const r = (k % 2 ? 24 : -24) + Math.round(rnd() * 30 - 15); // pas alternés : gauche / droite
        els.push(sprite(couche, {
          l: d, h: d, x, y, image: patte,
          repos: `translate3d(0,0,0) rotate(${r}deg) scale(1)`,
          depart: { t: `translate3d(0,28px,0) rotate(${r}deg) scale(.2)`, o: 0 },
          sortie: { t: `translate3d(0,-28px,0) rotate(${r}deg) scale(.2)`, o: 0 },
          dc: Math.max(0, (x / L) * 250 + rnd() * 30), dr: Math.max(0, (x / L) * 200 + rnd() * 20)
        }));
      }
    }
    return els;
  }

  /* --- Oiseaux : plumes emportées par un souffle de droite à gauche --- */
  function fabriquerPlumes(couche, rnd) {
    const L = window.innerWidth, H = window.innerHeight;
    const n = L < 600 ? 20 : 34;
    const corps = (c1, c2) => `<path d="M50 295C48 200 40 120 50 5 78 60 88 160 50 295Z" fill="${c1}"/><path d="M50 295C48 200 40 120 50 5 22 70 14 170 50 295Z" fill="${c2}"/><path d="M50 296 50 14" stroke="#7f9cc0" stroke-width="3" fill="none"/>`;
    const teintes = [['#eef4fd', '#b9cfee'], ['#dce8f8', '#a8c3e8'], ['#f7faff', '#c4d8f1']];
    const els = [];
    for (let i = 0; i < n; i++) {
      const h = entre(rnd, 150, L < 600 ? 230 : 320), l = h * 0.34;
      const x = rnd() * (L - l), y = rnd() * (H - h / 2) - h / 4;
      const r = Math.round(entre(rnd, 25, 75)); // inclinées, pointe vers le haut-gauche
      const t = teintes[Math.floor(rnd() * teintes.length)];
      els.push(sprite(couche, {
        l, h, x, y, image: svgUri(corps(t[0], t[1]), '0 0 100 300'),
        repos: `translate3d(0,0,0) rotate(${r}deg)`,
        depart: { t: `translate3d(${L - x + 200}px,${H * 0.15}px,0) rotate(${r + 50}deg)`, o: 1 },
        sortie: { t: `translate3d(${-(x + 320)}px,${-H * 0.25}px,0) rotate(${r - 45}deg)`, o: 1 },
        dc: (1 - x / L) * 130, dr: (1 - x / L) * 110
      }));
    }
    return els;
  }

  /* --- Pages générales du site (fonctionnement, journal…) : un peu des 4 univers à la fois --- */
  function fabriquerMelange(couche, rnd) {
    const garder = (els, k) => els.filter((m, i) => (i % 4 === k) || (m.b.remove(), false));
    return [...garder(fabriquerBulles(couche, rnd), 0), ...garder(fabriquerFeuilles(couche, rnd), 1),
            ...garder(fabriquerPlumes(couche, rnd), 2), ...garder(fabriquerPattes(couche, rnd), 3)];
  }

  // axe : 'v' = le fond monte du bas ; 'hg' = arrive par la gauche ; 'hd' = arrive par la droite.
  const THEMES = {
    aquariophilie:  { fond: 'rgb(14, 90, 105)', axe: 'v', fabrique: fabriquerBulles },
    terrariophilie: { fond: 'rgb(42, 74, 38)',  axe: 'v', fabrique: fabriquerFeuilles, retardFond: 150 },
    mammiferes:     { fond: 'rgb(108, 64, 36)', axe: 'hg', fabrique: fabriquerPattes, dureeMotif: 240 },
    oiseaux:        { fond: 'rgb(36, 84, 140)', axe: 'hd', fabrique: fabriquerPlumes, retardFond: 150 },
    nacpedia:       { fond: 'rgb(63, 95, 74)', axe: 'v', fabrique: fabriquerMelange, retardFond: 100 }
  };

  let enCours = false;

  function reduit() {
    return window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  }

  // Générateur pseudo-aléatoire à graine : la page d'arrivée recrée EXACTEMENT les mêmes motifs
  // que la page de départ (sinon ils « sautent » au changement de page = clignotement).
  function aleatoire(graine) {
    let a = graine >>> 0;
    return () => {
      a = (a + 0x6D2B79F5) >>> 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  // Joue une animation WAAPI et renvoie une promesse (résolue aussi en cas d'annulation).
  // fill 'both' : pendant le délai, la 1re image s'applique (sinon le motif serait visible en position finale).
  function anim(el, frames, options) {
    return new Promise(resolve => {
      const a = el.animate(frames, Object.assign({ fill: 'both' }, options));
      a.onfinish = a.oncancel = () => resolve();
    });
  }

  const apresPeinture = () => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));

  // Transformations du fond (aplat OPAQUE qui glisse : on ne voit jamais la page à travers).
  function fondTransforms(def) {
    const L = window.innerWidth, H = window.innerHeight;
    if (def.axe === 'v') return { depart: `translate3d(0,${H + 100}px,0)`, sortie: `translate3d(0,${-(H + 100)}px,0)` };
    if (def.axe === 'hg') return { depart: `translate3d(${-(L + 100)}px,0,0)`, sortie: `translate3d(${L + 100}px,0,0)` };
    return { depart: `translate3d(${L + 100}px,0,0)`, sortie: `translate3d(${-(L + 100)}px,0,0)` };
  }
  const FORMES = {
    v: 'left:0;right:0;top:-80px;height:calc(100% + 80px);border-radius:50% 50% 0 0 / 80px 80px 0 0;',
    hg: 'top:0;bottom:0;left:-80px;width:calc(100% + 80px);border-radius:0 80px 80px 0 / 0 50% 50% 0;',
    hd: 'top:0;bottom:0;left:0;width:calc(100% + 80px);border-radius:80px 0 0 80px / 50% 0 0 50%;'
  };

  // Construit la couche (fond + motifs). `parent` = body, ou <html> à l'arrivée sur une page.
  function creerCouche(def, parent, fondOpaque, graine) {
    const couche = document.createElement('div');
    couche.setAttribute('aria-hidden', 'true');
    couche.className = 'nac-transition';
    couche.style.cssText = 'position:fixed;inset:0;z-index:9500;overflow:hidden;pointer-events:auto;';
    const fond = document.createElement('div');
    fond.style.cssText = `position:absolute;${FORMES[def.axe]}background:${def.fond};will-change:transform,opacity;`
      + (reduit() ? `opacity:${fondOpaque ? 1 : 0};` : `transform:${fondOpaque ? 'translate3d(0,0,0)' : fondTransforms(def).depart};`);
    couche.appendChild(fond);
    parent.appendChild(couche);
    const motifs = reduit() ? [] : def.fabrique(couche, aleatoire(graine));
    if (!fondOpaque) motifs.forEach(m => { m.b.style.opacity = 0; }); // cachés jusqu'au départ de leur animation
    return { couche, fond, motifs, def };
  }

  // Phase 1 : couverture (~0,5 s). Renvoie la couche pour la phase de retrait.
  async function couvrir(def, parent, graine) {
    const ctx = creerCouche(def, parent, false, graine);
    if (reduit()) { // simple fondu, sans motif
      await anim(ctx.fond, [{ opacity: 0 }, { opacity: 1 }], { duration: 160 });
      return ctx;
    }
    const ft = fondTransforms(def);
    const dur = def.dureeMotif || 400;
    await Promise.all([
      anim(ctx.fond, [{ transform: ft.depart }, { transform: 'translate3d(0,0,0)' }], { duration: 460, delay: def.retardFond || 0, easing: 'cubic-bezier(.3,.6,.3,1)' }), // le motif précède le fond
      ...ctx.motifs.map(m => anim(m.b,
        [{ transform: m.depart.t, opacity: m.depart.o }, { transform: m.repos, opacity: 1 }],
        { duration: dur, delay: m.dc, easing: 'cubic-bezier(.22,.7,.3,1)' }))
    ]);
    return ctx;
  }

  // Phase 2 : retrait (~0,6 s) puis suppression de la couche.
  async function retirer(ctx) {
    if (!ctx.motifs.length) {
      await anim(ctx.fond, [{ opacity: 1 }, { opacity: 0 }], { duration: 200 });
    } else {
      const ft = fondTransforms(ctx.def);
      const dur = ctx.def.dureeMotif ? ctx.def.dureeMotif + 40 : 480;
      await Promise.all([
        anim(ctx.fond, [{ transform: 'translate3d(0,0,0)' }, { transform: ft.sortie }], { duration: 520, delay: ctx.def.retardFond || 40, easing: 'cubic-bezier(.5,0,.3,1)' }),
        ...ctx.motifs.map(m => anim(m.b,
          [{ transform: m.repos, opacity: 1 }, { transform: m.sortie.t, opacity: m.sortie.o }],
          { duration: dur, delay: m.dr, easing: 'cubic-bezier(.45,0,.75,.35)' }))
      ]);
    }
    ctx.couche.remove();
  }

  // Transition dans une même page (ex. clic sur une fiche).
  async function jouer(theme, auChangement) {
    if (enCours) { auChangement(); return; } // par sécurité : l'action a toujours lieu
    enCours = true;
    let fait = false;
    const changer = () => { if (!fait) { fait = true; auChangement(); } };
    let ctx = null;
    // Filet de sécurité : quoi qu'il arrive, le changement a lieu et la couche disparaît.
    const filet = setTimeout(() => { changer(); document.querySelectorAll('.nac-transition').forEach(e => e.remove()); enCours = false; }, 3000);
    try {
      const def = THEMES[theme];
      if (!def || !document.body.animate) { changer(); return; }
      ctx = await couvrir(def, document.body, Math.floor(Math.random() * 2147483647));
      changer();
      await apresPeinture(); // laisse la nouvelle vue se peindre
      await retirer(ctx);
    } catch (e) {
      changer();
      if (ctx) ctx.couche.remove();
    } finally {
      clearTimeout(filet);
      enCours = false;
    }
  }

  // Transition entre deux pages : couverture, puis navigation ; le retrait est joué à l'arrivée.
  async function naviguer(theme, url) {
    const def = THEMES[theme];
    let parti = false;
    const partir = () => { if (!parti) { parti = true; location.href = url; } };
    if (enCours) return; // clics répétés ignorés
    if (!def || !document.body || !document.body.animate) { partir(); return; }
    enCours = true;
    const filet = setTimeout(partir, 2500); // jamais bloqué : on navigue quoi qu'il arrive
    try {
      const graine = Math.floor(Math.random() * 2147483647);
      try { sessionStorage.setItem('nac-transition', JSON.stringify({ theme, graine, t: Date.now() })); } catch (e) { /* stockage indisponible : pas de retrait animé, c'est tout */ }
      await couvrir(def, document.body, graine);
    } catch (e) { /* on navigue quand même */ }
    clearTimeout(filet);
    partir();
  }

  // Arrivée après naviguer() : on recouvre aussitôt (avant le 1er rendu), puis on retire l'effet.
  async function arrivee() {
    let etat = null;
    try { etat = JSON.parse(sessionStorage.getItem('nac-transition')); sessionStorage.removeItem('nac-transition'); } catch (e) { return; }
    const def = etat && THEMES[etat.theme];
    if (!def || Date.now() - etat.t > 15000) return;
    // Mêmes motifs, aux mêmes endroits, dès le premier rendu : aucun saut visible entre les deux pages.
    const ctx = creerCouche(def, document.documentElement, true, etat.graine);
    const secours = setTimeout(() => ctx.couche.remove(), 4000);
    try {
      if (document.readyState === 'loading') await new Promise(r => document.addEventListener('DOMContentLoaded', r, { once: true }));
      // Attend que le contenu (cartes du wiki / hobbies du portail) soit affiché, 1,5 s au plus.
      const debut = performance.now();
      while (!document.querySelector('#poissons-container > *, #grille-hobbies > *, [data-page-prete]') && performance.now() - debut < 1500) await apresPeinture();
      await apresPeinture();
      await retirer(ctx);
    } catch (e) {
      ctx.couche.remove();
    } finally {
      clearTimeout(secours);
    }
  }

  // Page restaurée depuis le cache du navigateur (bouton précédent) : ne jamais rester couvert.
  window.addEventListener('pageshow', (e) => {
    if (e.persisted) { enCours = false; document.querySelectorAll('.nac-transition').forEach(n => n.remove()); }
  });

  // Liens portail <-> wiki : thème de la page de destination (portail -> wiki) ou de départ (wiki -> portail).
  const THEME_PAGE = {
    'wiki-eau-douce': 'aquariophilie', 'wiki-eau-salee': 'aquariophilie',
    'wiki-reptiles': 'terrariophilie', 'wiki-invertebres': 'terrariophilie', 'wiki-amphibiens': 'terrariophilie', 'wiki-mammiferes': 'mammiferes', 'wiki-oiseaux': 'oiseaux',
    'fonctionnement': 'nacpedia', 'journal': 'nacpedia', 'bilan-nuit': 'nacpedia', 'architecture': 'nacpedia'
  };
  document.addEventListener('click', (e) => {
    if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    const a = e.target.closest && e.target.closest('a[href]');
    if (!a || a.target === '_blank' || a.hasAttribute('download')) return;
    let u;
    try { u = new URL(a.href, location.href); } catch (err) { return; }
    if (u.origin !== location.origin) return;
    const nom = (p) => (p.split('/').pop() || 'index').replace(/\.html$/, '');
    const fichier = nom(u.pathname);
    const depuis = nom(location.pathname);
    let theme = null;
    if (fichier !== depuis && THEME_PAGE[fichier]) theme = THEME_PAGE[fichier]; // vers une page à thème (wiki, pages du site)
    else if (fichier.startsWith('index') && THEME_PAGE[depuis]) theme = THEME_PAGE[depuis]; // retour au portail
    // Pages de fiches (fiches/*.html) : thème de la page en cours (celui du wiki), sinon le thème général.
    if (!theme && u.pathname !== location.pathname && (u.pathname.includes('/fiches/') || location.pathname.includes('/fiches/'))) {
      theme = THEMES[document.body.dataset.theme] ? document.body.dataset.theme : 'nacpedia';
    }
    if (!theme || !THEMES[theme]) return;
    e.preventDefault();
    naviguer(theme, u.href);
  });

  arrivee();

  window.NacTransition = { jouer, naviguer, occupe: () => enCours, theme: (t) => !!THEMES[t] };
})();
