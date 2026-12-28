// Service worker de Nacpedia (site statique GitHub Pages, servi sous un sous-chemin : tout est relatif à ce fichier).
// La version est remplacée à chaque construction (scripts/construire.py) : un nouveau déploiement change ce fichier,
// le navigateur le détecte et pwa.js propose la mise à jour.
const VERSION = '__VERSION__'; // horodatage du déploiement : change à chaque construction (détection de mise à jour)
const NUM = '__NUM__'; // numéro de version affiché (première entrée de versions.json)
const CACHE = 'nac-coque-' + VERSION;
// Ancien stockage hors ligne (fiches + photos), retiré le 2026-12-12 : supprimé de l'appareil à l'activation.
const ANCIEN_STORE = 'nac-public';

// Racine du site (ex. https://compte.github.io/Nacpedia/) : déduite de l'adresse de ce fichier.
const RACINE = new URL('./', self.location).pathname;
const rel = (p) => p.startsWith(RACINE) ? p.slice(RACINE.length) : null;
const COQUE = /\.(html|js|css|webmanifest|png|svg|woff2)$|^$|^images\//;
const FICHE = /^donnees\/(poisson|plantes|terrarium|invertebres|amphibiens|mammiferes|oiseaux)\.json$/;
const PHOTO = /^(photos|vignettes)\//;
// Pages vivantes (journal « Qui a fait quoi », bilan de la nuit) et leurs fichiers propres : réseau d'abord, copie de
// l'appareil seulement hors ligne. Sans cela, un téléphone gardait l'ancienne mise en page jusqu'au clic sur
// « Mettre à jour » alors que les données, elles, étaient récentes (2026-12-14).
const VIVANT = /^(journal|bilan-nuit|architecture)(\.html)?$|^(conseil|coulisses)\.(js|css)$|^architecture\.(js|json)$/;

// Coque complète du site (toutes les pages et leurs scripts / styles) stockée dès l'installation de cette version :
// sans cela seules les pages déjà visitées s'ouvriraient hors connexion.
// Liste à tenir à jour si une page / un script / une feuille de style est ajouté.
const COQUE_COMPLETE = ['./', 'theme.js', 'deroulants.js', 'index.html', 'wiki-eau-douce.html', 'wiki-reptiles.html',
  'wiki-amphibiens.html', 'wiki-invertebres.html', 'wiki-mammiferes.html', 'wiki-oiseaux.html', 'fonctionnement.html', 'journal.html', 'bilan-nuit.html', 'architecture.html', 'architecture.js', 'architecture.json', 'journal-charte.json', 'journal-actions.json', 'journal-flux.json', 'journal-nuits.json', 'conseil.js', 'conseil.css', 'coulisses.js', 'coulisses.css', 'app.js', 'beta.js', 'portail.js', 'transition.js', 'pwa.js', 'diaporama.js', 'diaporama.css',
  'style.css', 'style-portail.css', 'portail.css', 'habillage-wiki.css', 'manifest.webmanifest', 'pwa/apple-touch-icon.png', 'pwa/favicon-32.png',
  'pwa/icon-192.png', 'pwa/icon-512.png', 'polices/inter-latin.woff2', 'polices/inter-latin-ext.woff2', 'polices/newsreader-latin.woff2',
  'polices/newsreader-latin-ext.woff2', 'images/Apistogramma-cacatuoides-couple.jpg', 'images/terrario-portail.jpg', 'images/portail-mammiferes.jpg',
  'images/portail-oiseaux.jpg'];
// pas de skipWaiting : la mise à jour est appliquée quand l'utilisateur clique
self.addEventListener('install', (e) => {
  e.waitUntil((async () => {
    const c = await caches.open(CACHE);
    await Promise.allSettled(COQUE_COMPLETE.map(async (u) => { const r = await fetch(u, { cache: 'no-cache' }); if (r.ok) await c.put(new URL(u, self.location).href, r); }));
  })());
});

self.addEventListener('activate', (e) => {
  e.waitUntil((async () => {
    for (const k of await caches.keys()) if ((k !== CACHE && k.startsWith('nac-coque-')) || k === ANCIEN_STORE) await caches.delete(k);
    await self.clients.claim();
  })());
});

self.addEventListener('message', (e) => {
  if (e.data && e.data.type === 'SKIP_WAITING') self.skipWaiting();
  if (e.data && e.data.type === 'INFO' && e.ports[0]) e.ports[0].postMessage({ v: VERSION, num: NUM });
});

// Coque du site (pages, scripts, styles, polices) : la version installée avec ce service worker est servie directement depuis
// l'appareil. Une nouvelle version du site = un nouveau service worker, appliqué au clic sur « Mettre à jour » (pwa.js).
// Le site accepte des adresses sans « .html » (…/wiki-reptiles) : on retrouve la page quelle que soit l'écriture du lien.
async function vivant(req, chemin) {
  const c = await caches.open(CACHE);
  try {
    const r = await fetch(req, { cache: 'no-cache' });
    if (r.ok && r.type === 'basic' && !r.redirected) c.put(req, r.clone()).catch(() => {});
    return r;
  } catch (err) {
    const cle = chemin.replace(/\.html$/, '');
    const rep = await c.match(req, { ignoreSearch: true, ignoreVary: true })
      || await c.match(new URL(/\.(js|css)$/.test(cle) ? cle : cle + '.html', self.location).href, { ignoreVary: true });
    return rep || coque(req, null, chemin);
  }
}

async function coque(req, url, chemin) {
  const c = await caches.open(CACHE);
  let rep = await c.match(req, { ignoreSearch: true, ignoreVary: true });
  if (!rep) {
    const cle = chemin.replace(/\.html$/, '').replace(/^index$/, '');
    rep = await c.match(new URL(cle === '' ? './' : cle + '.html', self.location).href, { ignoreVary: true });
  }
  if (rep) return rep;
  try {
    const r = await fetch(req, { cache: 'no-cache' });
    if (r.ok && r.type === 'basic' && !r.redirected) { const copie = r.clone(); c.put(req, copie).catch(() => {}); }
    return r;
  } catch (err) {
    if (req.mode === 'navigate') {
      return new Response('<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Hors ligne</title><body style="font:16px system-ui;padding:2rem;text-align:center"><h1>Hors ligne</h1><p>Cette page n’est pas encore stockée sur l’appareil. Reconnecte-toi puis recharge la page.</p>',
        { status: 503, headers: { 'Content-Type': 'text/html; charset=utf-8' } });
    }
    return Response.error();
  }
}

self.addEventListener('fetch', (e) => {
  const req = e.request, url = new URL(req.url);
  if (url.origin !== location.origin || req.method !== 'GET') return;
  const chemin = rel(url.pathname);
  if (chemin === null || chemin === 'sw.js') return;
  if (FICHE.test(chemin) || PHOTO.test(chemin)) return; // fiches et photos : réseau + cache normal du navigateur
  if (chemin.startsWith('fiches/') || chemin === 'sitemap.xml') return; // pages statiques des fiches (moteurs de recherche, liens partagés) : réseau
  if (req.mode !== 'navigate' && !COQUE.test(chemin)) return;
  if (VIVANT.test(chemin)) { e.respondWith(vivant(req, chemin)); return; }
  e.respondWith(coque(req, url, chemin));
});
