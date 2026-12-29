// Testeur du site (script sans IA, PLAN.md section 5) : il peut interrompre toute publication.
//
//   python scripts/construire.py            (construit public/)
//   node outils/testeur.mjs [public]        (code 1 si un défaut est trouvé)
//
// Sert public/ sous /Nacpedia/ comme GitHub Pages, puis ouvre Chrome sans écran (CHROME = chemin du navigateur si besoin) :
//  - chaque page .html : aucune erreur JavaScript, aucune ressource du site en échec, transition.js chargé
//    (regles-nacpedia § 6 bis), pas de débordement horizontal sur téléphone (390 px), clair et sombre ;
//  - chaque wiki : autant de cartes que de fiches, puis CHAQUE fiche ouverte : bon titre, 3 photos chargées, retour à la liste.
// Les animations sont coupées (« réduire les animations ») pour aller vite ; un rapport est écrit dans rapports/testeur.json si demandé (--rapport <fichier>).
import { spawn } from 'node:child_process';
import { createServer } from 'node:http';
import { readFile, readdir, writeFile, mkdir, rm } from 'node:fs/promises';
import { existsSync } from 'node:fs';
import { join, extname, resolve, dirname } from 'node:path';
import { tmpdir } from 'node:os';

const args = process.argv.slice(2);
const RAC = resolve(args.find(a => !a.startsWith('--') && args[args.indexOf(a) - 1] !== '--rapport') || 'public');
const RAPPORT = args.includes('--rapport') ? args[args.indexOf('--rapport') + 1] : null;
const PREFIXE = '/Nacpedia/';
const PORT = 8790 + Math.floor(Math.random() * 100), PORT_CDP = 9400 + Math.floor(Math.random() * 100);
const TYPES = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.css': 'text/css', '.json': 'application/json',
  '.woff2': 'font/woff2', '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.avif': 'image/avif', '.webp': 'image/webp',
  '.svg': 'image/svg+xml', '.webmanifest': 'application/manifest+json', '.ico': 'image/x-icon' };
const defauts = [];
const defaut = (ou, quoi) => { defauts.push({ ou, quoi }); console.log(`  ✗ ${ou} : ${quoi}`); };
const pause = (ms) => new Promise(r => setTimeout(r, ms));

if (!existsSync(join(RAC, 'index.html'))) { console.error(`Pas de site construit dans ${RAC} (lancer python scripts/construire.py)`); process.exit(2); }

// --- Serveur statique, comme GitHub Pages (sous-chemin /Nacpedia/) ---
const serveur = createServer(async (req, res) => {
  let p = decodeURIComponent(new URL(req.url, 'http://x').pathname);
  if (!p.startsWith(PREFIXE)) { res.writeHead(404); return res.end(); }
  p = p.slice(PREFIXE.length) || 'index.html';
  if (p.endsWith('/')) p += 'index.html';
  const chemin = resolve(RAC, p);
  if (!chemin.startsWith(RAC)) { res.writeHead(403); return res.end(); }
  try {
    const corps = await readFile(existsSync(chemin) ? chemin : chemin + '.html');
    res.writeHead(200, { 'content-type': TYPES[extname(chemin)] || (existsSync(chemin) ? 'application/octet-stream' : TYPES['.html']) });
    res.end(corps);
  } catch { res.writeHead(404); res.end(); }
}).listen(PORT);
const BASE = `http://localhost:${PORT}${PREFIXE}`;

// --- Chrome sans écran + protocole DevTools ---
const CHROMES = [process.env.CHROME, 'C:/Program Files/Google/Chrome/Application/chrome.exe', 'C:/Program Files (x86)/Google/Chrome/Application/chrome.exe',
  '/usr/bin/google-chrome', '/usr/bin/google-chrome-stable', '/usr/bin/chromium', '/usr/bin/chromium-browser',
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'].filter(Boolean);
const binaire = CHROMES.find(c => existsSync(c));
if (!binaire) { console.error('Chrome introuvable (variable CHROME)'); serveur.close(); process.exit(2); }
const profil = join(tmpdir(), 'nacpedia-testeur-' + Date.now());
const chrome = spawn(binaire, ['--headless=new', `--remote-debugging-port=${PORT_CDP}`, `--user-data-dir=${profil}`, '--no-first-run',
  '--no-default-browser-check', '--disable-gpu', '--no-sandbox', '--window-size=1280,900', 'about:blank'], { stdio: 'ignore' });
let cibles;
for (let i = 0; i < 80 && !cibles; i++) { try { cibles = await (await fetch(`http://127.0.0.1:${PORT_CDP}/json`)).json(); } catch { await pause(250); } }
const ws = new WebSocket(cibles.find(t => t.type === 'page').webSocketDebuggerUrl);
await new Promise(r => ws.onopen = r);
let numero = 0, ici = '';
const attentes = new Map();
ws.onmessage = (m) => {
  const d = JSON.parse(m.data);
  if (d.id && attentes.has(d.id)) { attentes.get(d.id)(d); attentes.delete(d.id); return; }
  if (d.method === 'Runtime.exceptionThrown') {
    const x = d.params.exceptionDetails; defaut(ici, 'erreur JavaScript : ' + ((x.exception && x.exception.description) || x.text).split('\n')[0]);
  } else if (d.method === 'Runtime.consoleAPICalled' && String(d.params.args[0]?.value || '').startsWith('[testeur]')) {
    console.log('   ' + d.params.args[0].value.slice(10));
  } else if (d.method === 'Runtime.consoleAPICalled' && d.params.type === 'error') {
    defaut(ici, 'console.error : ' + d.params.args.map(a => a.value ?? a.description ?? '').join(' ').slice(0, 200));
  } else if (d.method === 'Network.responseReceived') {
    const r = d.params.response;
    if (r.url.startsWith(BASE) && r.status >= 400) defaut(ici, `ressource en échec (${r.status}) : ${r.url.slice(BASE.length)}`);
  } else if (d.method === 'Network.loadingFailed' && !d.params.canceled && d.params.type !== 'Ping') {
    defaut(ici, `chargement en échec (${d.params.errorText}) : requête ${d.params.requestId}`);
  }
};
// Chaque commande a un délai maximal : une page qui ne répond plus devient un défaut au lieu de tout bloquer.
const cdp = (method, params = {}, delai = 20000) => new Promise(r => {
  const i = ++numero;
  const minuterie = setTimeout(() => { attentes.delete(i); r({ delaiDepasse: true, result: {} }); }, delai);
  attentes.set(i, (d) => { clearTimeout(minuterie); r(d); });
  ws.send(JSON.stringify({ id: i, method, params }));
});
const evaluer = async (expression) => {
  const r = await cdp('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true }, expression.includes('cartes') ? 900000 : 20000);
  if (r.delaiDepasse) throw new Error('la page ne répond plus (délai dépassé)');
  if (r.result.exceptionDetails) throw new Error(r.result.exceptionDetails.exception?.description || r.result.exceptionDetails.text);
  return r.result.result.value;
};
const ecran = (largeur, mobile) => cdp('Emulation.setDeviceMetricsOverride', { width: largeur, height: mobile ? 844 : 900, deviceScaleFactor: 1, mobile });
const theme = (sombre) => cdp('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'reduce' }, { name: 'prefers-color-scheme', value: sombre ? 'dark' : 'light' }] });
async function ouvrir(page) {
  await cdp('Page.navigate', { url: BASE + page });
  for (let i = 0; i < 60; i++) { await pause(100); if (await evaluer('document.readyState') === 'complete') break; }
  await pause(800);
}

await cdp('Page.enable'); await cdp('Runtime.enable'); await cdp('Network.enable');
await cdp('Network.setCacheDisabled', { cacheDisabled: false });
await theme(false);

const SEULEMENT_STATIQUES = args.includes('--statiques');  // diagnostic : seulement les pages fiches/*.html
const pages = (await readdir(RAC)).filter(f => f.endsWith('.html')).sort();
let fichesTestees = 0;
if (!SEULEMENT_STATIQUES) {
// --- 1. Chaque page, ordinateur + téléphone, clair + sombre ---
console.log(`Testeur : ${pages.length} pages dans ${RAC}`);
for (const page of pages) {
  for (const [nom, largeur, mobile, sombre] of [['ordinateur', 1280, false, false], ['téléphone sombre', 390, true, true]]) {
    ici = `${page} (${nom})`;
    await ecran(largeur, mobile); await theme(sombre);
    await ouvrir(page);
    const e = await evaluer(`({ titre: document.title, transition: !!window.NacTransition,
      deborde: document.documentElement.scrollWidth - innerWidth, h: document.body.scrollHeight })`);
    if (!e.titre) defaut(ici, 'page sans titre');
    if (!e.transition) defaut(ici, 'transition.js non chargé (règle 6 bis : toute page a une transition)');
    if (e.deborde > 2) defaut(ici, `la page déborde de ${e.deborde} px en largeur`);
    if (e.h < 200) defaut(ici, 'page presque vide');
  }
}

// --- 2. Chaque fiche de chaque wiki ---
await ecran(1280, false); await theme(false);
for (const page of pages) {
  ici = page;
  await ouvrir(page);
  if (!await evaluer(`!!document.getElementById('poissons-container')`)) continue;
  // Attend les cartes, puis compare au nombre de fiches des fichiers de données de la page.
  let n = 0;
  for (let i = 0; i < 50 && !n; i++) { await pause(200); n = await evaluer(`document.querySelectorAll('.poisson-card').length`); }
  const attendu = await evaluer(`Promise.all((window.SOURCES_DONNEES || ['donnees/poisson.json', 'donnees/plantes.json']).map(s => fetch(s).then(r => r.json()))).then(t => t.flat().length)`);
  if (n !== attendu) defaut(page, `${n} cartes affichées pour ${attendu} fiches`);
  console.log(`${page} : ${n} fiches`);
  const resultat = await evaluer(`(async () => {
    const att = (ms) => new Promise(r => setTimeout(r, ms));
    const vueDetail = document.getElementById('vue-detail'), vueListe = document.getElementById('vue-liste');
    const donnees = (await Promise.all((window.SOURCES_DONNEES || ['donnees/poisson.json', 'donnees/plantes.json']).map(s => fetch(s).then(r => r.json())))).flat();
    const fautes = [];
    const cartes = [...document.querySelectorAll('.poisson-card')];
    for (const carte of cartes) {
      const f = donnees[Number(carte.dataset.index)] || {};
      const nom = f.nom || ('carte ' + carte.dataset.index);
      // Attend la fin d'une transition en cours (un clic pendant une transition est ignoré par le wiki).
      for (let i = 0; i < 100 && window.NacTransition && window.NacTransition.occupe(); i++) await att(30);
      const t0 = performance.now();
      carte.click();
      let ok = false;
      for (let i = 0; i < 60 && !ok; i++) { await att(50); ok = vueDetail.style.display === 'block' && !!vueDetail.querySelector('h1'); }
      if (!ok) { fautes.push(nom + ' : la fiche ne s\\'ouvre pas'); continue; }
      const titre = vueDetail.querySelector('h1').textContent.trim();
      if (titre !== String(f.nom).trim()) fautes.push(nom + ' : titre affiché « ' + titre + ' »');
      const imgs = [...vueDetail.querySelectorAll('.fiche-galerie img')];
      if (imgs.length !== 3) fautes.push(nom + ' : ' + imgs.length + ' photo(s) au lieu de 3');
      for (let i = 0; i < 80 && !imgs.every(im => im.complete); i++) await att(50);
      const cassees = imgs.filter(im => !(im.complete && im.naturalWidth > 0)).map(im => im.getAttribute('src'));
      if (cassees.length) fautes.push(nom + ' : photo(s) non chargée(s) ' + cassees.join(', '));
      if (!vueDetail.querySelector('.fiche-contenu') || vueDetail.querySelector('.fiche-contenu').textContent.trim().length < 200) fautes.push(nom + ' : contenu de fiche vide ou presque');
      history.back();
      let retour = false;
      for (let i = 0; i < 60 && !retour; i++) { await att(50); retour = vueListe.style.display !== 'none' && vueDetail.style.display === 'none'; }
      if (!retour) { fautes.push(nom + ' : le retour à la liste ne marche pas'); vueDetail.style.display = 'none'; vueListe.style.display = 'block'; }
      const num = cartes.indexOf(carte) + 1;
      if (num % 50 === 0 || num === cartes.length) console.log('[testeur] ' + num + '/' + cartes.length + ' (' + Math.round(performance.now() - t0) + ' ms la dernière)');
    }
    return { fautes, n: cartes.length };
  })()`);
  fichesTestees += resultat.n;
  for (const f of resultat.fautes) defaut(page, f);
}

}

// --- 3. Pages statiques des fiches (fiches/*.html : lisibles sans JavaScript, pour les moteurs de recherche) ---
const dossierFiches = join(RAC, 'fiches');
let pagesFiches = existsSync(dossierFiches) ? (await readdir(dossierFiches)).filter(f => f.endsWith('.html')).sort() : [];
if (!pagesFiches.length) defaut('fiches/', 'aucune page statique de fiche (scripts/pages_statiques.py)');
const nbFichesJson = await (async () => { let n = 0; for (const f of ['poisson', 'plantes', 'terrarium', 'invertebres', 'amphibiens', 'mammiferes', 'oiseaux']) { try { n += JSON.parse(await readFile(join(RAC, 'donnees', f + '.json'), 'utf8')).length; } catch {} } return n; })();
if (pagesFiches.length && pagesFiches.length - 1 !== nbFichesJson) defaut('fiches/', `${pagesFiches.length - 1} pages pour ${nbFichesJson} fiches`);
try {
  const plan = await readFile(join(RAC, 'sitemap.xml'), 'utf8');
  const n = (plan.match(/<loc>/g) || []).length;
  if (n < nbFichesJson) defaut('sitemap.xml', `${n} adresses seulement`);
} catch { defaut('sitemap.xml', 'absent'); }
console.log(`fiches/ : ${pagesFiches.length} pages statiques`);
const debutFiches = Date.now();
for (const [k, page] of pagesFiches.entries()) {
  if (k && k % 100 === 0) console.log(`   ${k}/${pagesFiches.length} pages de fiches (${Math.round((Date.now() - debutFiches) / k)} ms chacune)`);
  ici = 'fiches/' + page;
  try {
  await cdp('Page.navigate', { url: BASE + 'fiches/' + page });
  for (let i = 0; i < 50; i++) { await pause(60); if (await evaluer('document.readyState') === 'complete') break; }
  const lire = () => evaluer(`({ titre: document.title, desc: (document.querySelector('meta[name=description]') || {}).content || '',
    h1: (document.querySelector('h1') || {}).textContent || '', transition: !!window.NacTransition,
    imgs: [...document.querySelectorAll('img')].map(i => i.complete && i.naturalWidth > 0 ? '' : i.getAttribute('src')).filter(Boolean),
    texte: document.body.innerText.length })`);
  let r = await lire();
  // Script ou photo encore en route (2026-12-29 : une page sur 354, au hasard) : relu pendant 3 s, puis c'est un vrai défaut.
  for (let i = 0; i < 6 && (!r.transition || r.imgs.length); i++) { await pause(500); r = await lire(); }
  if (!/Nacpedia/.test(r.titre)) defaut(ici, `titre sans « Nacpedia » : ${r.titre}`);
  if (r.desc.length < 50) defaut(ici, 'description absente ou trop courte');
  if (!r.h1.trim()) defaut(ici, 'pas de titre h1');
  if (!r.transition) defaut(ici, 'transition.js non chargé');
  if (page !== 'index.html' && r.texte < 800) defaut(ici, 'page presque vide');
  if (r.imgs.length) defaut(ici, 'photo(s) non chargée(s) : ' + r.imgs.join(', '));
  } catch (err) { defaut(ici, err.message); }
}

ws.close(); chrome.kill(); serveur.close();
await pause(300);
await rm(profil, { recursive: true, force: true }).catch(() => {});
if (RAPPORT) {
  await mkdir(dirname(resolve(RAPPORT)), { recursive: true });
  await writeFile(RAPPORT, JSON.stringify({ date: new Date().toISOString(), pages: pages.length, fiches: fichesTestees, defauts }, null, 2));
}
console.log(`\n${pages.length} pages, ${fichesTestees} fiches ouvertes : ${defauts.length ? defauts.length + ' défaut(s) — PUBLICATION BLOQUÉE' : 'aucun défaut'}`);
process.exit(defauts.length ? 1 : 0);
