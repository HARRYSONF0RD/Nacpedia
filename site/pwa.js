// Application installable (PWA) : enregistre le service worker, gère l'installation (PC, Android, iPhone)
// et la mise à jour. Boutons de la barre (créés par beta.js) : #beta-app « Installer » (navigateur seulement)
// et #beta-maj « Mettre à jour » (navigateur et application installée). Un clic sur « Mettre à jour » ouvre une fenêtre
// de confirmation avec le numéro de la nouvelle version et ses nouveautés (donnees/versions.json, nouveautés publiques seulement).
// Site statique : toutes les adresses sont relatives (le site est servi sous un sous-chemin sur GitHub Pages).
// Détection AVIF (une seule fois, partagée avec app.js via window.nacAvif) : AVIF si le navigateur le décode, JPEG sinon.
window.nacAvif = new Promise((res) => {
  const i = new Image();
  i.onload = () => res(i.width > 0); i.onerror = () => res(false);
  i.src = 'data:image/avif;base64,AAAAIGZ0eXBhdmlmAAAAAGF2aWZtaWYxbWlhZk1BMUIAAADrbWV0YQAAAAAAAAAhaGRscgAAAAAAAAAAcGljdAAAAAAAAAAAAAAAAAAAAAAOcGl0bQAAAAAAAQAAAB5pbG9jAAAAAEQAAAEAAQAAAAEAAAETAAAAKAAAAChpaW5mAAAAAAABAAAAGmluZmUCAAAAAAEAAGF2MDFDb2xvcgAAAABqaXBycAAAAEtpcGNvAAAAFGlzcGUAAAAAAAAAAQAAAAEAAAAQcGl4aQAAAAADCAgIAAAADGF2MUOBAAwAAAAAE2NvbHJuY2x4AAEADQAGgAAAABdpcG1hAAAAAAAAAAEAAQQBAoMEAAAAMG1kYXQSAAoIGAAGiAhoNCAyGhlHh4Yhh5555oAAAJBAyRxhSytNj1FFTqSg';
});
(function () {
  if (!('serviceWorker' in navigator)) return;
  const $ = (id) => document.getElementById(id);
  const PERIODE_VERIF = 10 * 60 * 1000; // vérification d'un nouveau déploiement toutes les 10 min (+ au retour sur la page)

  let reg = null, invite = null, demandee = false;
  const enApp = matchMedia('(display-mode: standalone)').matches || navigator.standalone === true;
  const ios = /iphone|ipad|ipod/i.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
  const echapper = (t) => String(t).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

  // --- Styles (autonomes : pas de dépendance aux feuilles de style des pages) ---
  const css = document.createElement('style');
  css.textContent = `
    #app-maj, #app-msg { position: fixed; left: 50%; bottom: max(16px, env(safe-area-inset-bottom)); transform: translateX(-50%); z-index: 80; display: none; align-items: center; gap: 12px; max-width: calc(100vw - 24px); padding: 10px 12px 10px 16px; background: #2b4435; color: #f4efe6; border-radius: 4px; box-shadow: 0 6px 24px rgba(0,0,0,.35); font: 600 .88rem system-ui, sans-serif; }
    #app-maj.visible, #app-msg.visible { display: flex; }
    #app-msg { padding-right: 16px; }
    #app-maj button { font: inherit; cursor: pointer; border: 0; border-radius: 3px; padding: 7px 14px; background: #f4efe6; color: #1d1a15; }
    .app-actions { display: flex; flex-wrap: wrap; gap: 8px; margin: 12px 0 6px; }
    .app-btn { font: inherit; font-weight: 700; font-size: .9rem; cursor: pointer; border: 1px solid #3f5f4a; border-radius: 3px; padding: 9px 16px; background: #3f5f4a; color: #fff; text-decoration: none; display: inline-block; }
    .app-btn.secondaire { background: transparent; color: inherit; border-color: currentColor; }
    .app-copie { font-size: .85rem; margin: 6px 0 0; }
    .app-notes h3 { margin: 14px 0 4px; font-size: .95rem; }
    .app-notes h3 small { font-weight: 400; opacity: .7; }
    .app-notes ul { margin: 0 0 6px; padding-left: 20px; }
    #app-barre { position: fixed; left: 0; right: 0; bottom: 0; height: 7px; z-index: 10000; background: rgba(43,68,53,.25); display: none; }
    #app-barre.visible { display: block; }
    #app-barre i { display: block; height: 100%; width: 100%; background: linear-gradient(90deg, #3f5f4a, #7fb08a); transform-origin: left; transform: scaleX(0); box-shadow: 0 0 8px rgba(127,176,138,.8); }
    .app-restreint { font-style: italic; opacity: .85; margin: 4px 0 0; }
  `;
  document.head.appendChild(css);

  // --- Barre de chargement (bas de l'écran) : fluide, visible au moins 2 s, suit le téléchargement réel quand il dure plus longtemps ---
  const MIN_BARRE = 2000;
  const barreEl = document.createElement('div');
  barreEl.id = 'app-barre';
  barreEl.setAttribute('role', 'progressbar');
  barreEl.setAttribute('aria-label', 'Mise à jour en cours');
  barreEl.innerHTML = '<i></i>';
  document.body.appendChild(barreEl);
  function chargement() {
    const t0 = performance.now(), remplissage = barreEl.firstChild;
    let reel = 0, montre = 0, termine = null;
    remplissage.style.transform = 'scaleX(0)';
    barreEl.classList.add('visible');
    let precedent = t0;
    const boucle = () => {
      const maintenant = performance.now(), dt = maintenant - precedent;
      precedent = maintenant;
      const cible = Math.min(reel, (maintenant - t0) / MIN_BARRE); // jamais plus vite que 2 s, jamais plus loin que le téléchargement réel
      montre += (cible - montre) * (1 - Math.exp(-dt / 180)); // lissage indépendant de la fréquence d'image
      if (cible >= 1 && cible - montre < 0.004) montre = 1;
      remplissage.style.transform = 'scaleX(' + montre + ')';
      barreEl.setAttribute('aria-valuenow', Math.round(montre * 100));
      if (montre >= 1) { setTimeout(() => barreEl.classList.remove('visible'), 300); if (termine) termine(); return; }
      requestAnimationFrame(boucle);
    };
    requestAnimationFrame(boucle);
    return {
      set: (x) => { reel = Math.max(reel, Math.min(x, 0.97)); },
      // Fenêtre réduite ou cachée = animation en pause : on n'attend jamais la barre plus de 2,5 s.
      fin: () => new Promise((res) => {
        reel = 1;
        const minuterie = setTimeout(() => { barreEl.classList.remove('visible'); res(); }, Math.max(0, MIN_BARRE - (performance.now() - t0)) + 2500);
        termine = () => { clearTimeout(minuterie); res(); };
      })
    };
  }

  // --- Message court ---
  const msg = document.createElement('div');
  msg.id = 'app-msg';
  msg.setAttribute('role', 'status');
  document.body.appendChild(msg);
  let minuteur = null;
  function message(texte, duree) {
    msg.textContent = texte; msg.classList.add('visible');
    clearTimeout(minuteur);
    if (duree) minuteur = setTimeout(() => msg.classList.remove('visible'), duree);
  }

  // --- Fenêtre unique (même habillage que la charte et le signalement) : installation ou mise à jour ---
  const modale = document.createElement('div');
  modale.id = 'app-modale';
  modale.className = 'modale-nac';
  modale.setAttribute('role', 'dialog');
  modale.setAttribute('aria-modal', 'true');
  modale.setAttribute('aria-labelledby', 'app-titre');
  modale.innerHTML = `<div class="charte-boite">
      <button type="button" class="charte-x" aria-label="Fermer"><svg class="ico" viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M18 6 6 18"/><path d="m6 6 12 12"/></svg></button>
      <h2 id="app-titre"></h2>
      <div class="charte-corps" id="app-aide"></div></div>`;
  document.body.appendChild(modale);
  let avant = null;
  const ouvrir = (titre, html) => {
    $('app-titre').textContent = titre; $('app-aide').innerHTML = html;
    if (!modale.classList.contains('ouverte')) { avant = document.activeElement; modale.classList.add('ouverte'); document.documentElement.style.overflow = 'hidden'; }
  };
  let rechargerAFermeture = false;
  const fermer = () => {
    modale.classList.remove('ouverte'); document.documentElement.style.overflow = ''; if (avant && avant.focus) avant.focus();
    if (rechargerAFermeture) location.reload();
  };
  modale.addEventListener('click', (e) => { if (e.target === modale || e.target.closest('.charte-x')) fermer(); });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && modale.classList.contains('ouverte')) fermer(); });

  // --- Installation (navigateur) ---
  // Chrome / Edge / Android : l'installation se lance d'un clic. Sinon : explications + lien vers un navigateur qui le permet.
  window.addEventListener('beforeinstallprompt', (e) => { e.preventDefault(); invite = e; });
  // Installer l'appli = accepter le stockage hors ligne : le contenu public est téléchargé tout de suite (même stockage que l'appli sur Chrome/Edge/Android).
  window.addEventListener('appinstalled', async () => {
    invite = null; message('Application installée !', 4000);
    if (!window.caches || lireHash()) return;
    const barre = chargement();
    try { await synchroniser(await json('donnees/hors-ligne.json'), barre.set); } catch (e) { /* l'appli proposera le téléchargement à son ouverture */ }
    barre.fin();
  });

  async function installer() {
    if (!invite && performance.now() < 5000) await new Promise((r) => setTimeout(r, 1500)); // page tout juste chargée : le navigateur n'a pas encore proposé l'installation
    if (invite) {
      const demande = invite; invite = null;
      demande.prompt();
      await demande.userChoice.catch(() => {});
      return;
    }
    const ua = navigator.userAgent, adresse = new URL('./', location.href).href;
    const inconnu = /DuckDuckGo|Firefox|FxiOS|OPR\/|OPiOS|SamsungBrowser|UCBrowser/i.test(ua); // navigateurs qui n'installent pas les applications web
    let texte, actions = '';
    if (ios) {
      texte = `<p>Sur iPhone et iPad, l'installation se fait depuis <strong>Safari</strong> : touche le bouton <strong>Partager</strong> (le carré avec une flèche vers le haut), puis <strong>« Sur l'écran d'accueil »</strong>.</p><p>Tu n'es pas dans Safari ? Copie le lien et colle-le dans Safari.</p>`;
      actions = '<button type="button" class="app-btn" id="app-copier">Copier le lien</button>';
    } else {
      texte = inconnu
        ? `<p>Ce navigateur ne permet pas d'installer l'application.</p>`
        : `<p>Si l'application est déjà installée sur cet appareil, ouvre-la depuis le menu Démarrer, le bureau ou l'écran d'accueil (un navigateur ne propose pas d'installer une application déjà installée).</p>`;
      texte += `<p><strong>Si elle n'est pas installée, clique sur ce lien</strong> pour ouvrir le site dans un navigateur qui permet l'installation :</p>`;
      if (/android/i.test(ua)) actions = `<a class="app-btn" href="intent://${location.host}/#Intent;scheme=https;package=com.android.chrome;S.browser_fallback_url=${encodeURIComponent('https://play.google.com/store/apps/details?id=com.android.chrome')};end">Ouvrir dans Chrome</a>`;
      else if (/windows/i.test(ua)) actions = `<a class="app-btn" href="microsoft-edge:${adresse}">Ouvrir dans Edge</a>`;
      actions += '<button type="button" class="app-btn" id="app-copier">Copier le lien</button>';
    }
    ouvrir('Installer Nacpedia', texte + `<div class="app-actions">${actions}</div><p class="app-copie" id="app-copie" role="status"></p>`);
    $('app-copier').onclick = async () => {
      try { await navigator.clipboard.writeText(adresse); $('app-copie').textContent = 'Lien copié : colle-le dans la barre d\'adresse du navigateur de ton choix.'; }
      catch (e) { prompt('Copie ce lien :', adresse); }
    };
  }

  // --- Mise à jour ---
  const bandeau = document.createElement('div');
  bandeau.id = 'app-maj';
  bandeau.setAttribute('role', 'status');
  bandeau.innerHTML = '<span>Une nouvelle version du site est disponible.</span><button type="button" class="voir">Mettre à jour</button>';
  document.body.appendChild(bandeau);
  bandeau.querySelector('.voir').onclick = () => { bandeau.classList.remove('visible'); mettreAJour(); };

  const annoncer = () => {
    const code = reg && reg.waiting && navigator.serviceWorker.controller;
    if (!code && !contenuDispo) return;
    bandeau.querySelector('span').textContent = code ? 'Une nouvelle version du site est disponible.' : 'Du nouveau contenu est disponible.';
    bandeau.classList.add('visible');
  };

  // La nouvelle version prend la main puis la page se recharge (controllerchange). Si le navigateur tarde à basculer
  // (requête encore en cours dans l'ancienne version, fenêtre en arrière-plan…), on recharge quand même au bout de 4 s :
  // le rechargement libère l'ancienne version et la nouvelle s'active. Plus jamais d'appli bloquée sur « Mise à jour… ».
  function appliquer() {
    demandee = true;
    if (reg && reg.waiting) {
      reg.waiting.postMessage({ type: 'SKIP_WAITING' });
      setTimeout(() => location.reload(), 4000);
    } else location.reload();
  }

  // --- Contenu stocké sur l'appareil (application installée uniquement) ---
  // donnees/hors-ligne.json liste les fiches et les photos du site (tout est public). Un « hash » global change dès que l'un de ces
  // fichiers change : l'application le compare à celui qu'elle a mémorisé et propose alors une mise à jour (confirmée par l'utilisateur).
  // Le service worker lit ce stockage d'abord : fiches et photos sans requête réseau, et hors connexion.
  const STORE = 'nac-public', CLE_HASH = 'nac-contenu-hash3';
  // Numéro de version installé sur l'appareil.
  const CLE_VERSION = 'nac-version';
  const nombres = (v) => String(v).split('.').map((n) => parseInt(n, 10) || 0);
  const plusGrande = (a, b) => { const x = nombres(a), y = nombres(b); for (let i = 0; i < 3; i++) if ((x[i] || 0) !== (y[i] || 0)) return (x[i] || 0) > (y[i] || 0); return false; };
  const lireVersion = () => { try { return localStorage.getItem(CLE_VERSION); } catch (e) { return null; } };
  const ecrireVersion = (v) => { try { if (v) localStorage.setItem(CLE_VERSION, v); } catch (e) { /* stockage indisponible */ } };
  const lireHash = () => { try { return localStorage.getItem(CLE_HASH); } catch (e) { return null; } };
  const ecrireHash = (h) => { try { localStorage.setItem(CLE_HASH, h); } catch (e) { /* stockage indisponible */ } };
  const json = (url) => fetch(url, { cache: 'no-store' }).then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); });
  const urlStock = (chemin) => new URL(chemin, location.href).href;
  // Photo sans sa version (x.v<empreinte>.jpg -> x.jpg) : une photo modifiée change d'adresse, l'ancienne copie est alors remplacée.
  const sansVersion = (u) => u.split('?')[0].replace(/\.v[0-9a-f]{8}(\.(jpg|avif))$/i, '$1');
  // Photos stockées en AVIF (≈ 33 % plus légères) si l'appareil sait les afficher, en JPEG sinon.
  const adresseImage = (p, avif) => (avif ? p.replace(/\.jpg$/, '.avif') : p);
  let contenuDispo = null; // { idx, premiere } : le contenu du site diffère de celui de l'appareil

  // Notes de version publiques (donnees/versions.json) : { actuelle, releases: [{ version, date, items }] }, plus récentes d'abord.
  async function lireVersions(depuis, tout) {
    const d = await json('donnees/versions.json');
    const releases = d.releases.filter((r) => plusGrande(r.version, depuis)).slice(0, tout ? 100 : 10);
    return { actuelle: d.actuelle, niveau: 0, releases };
  }

  // Retire de l'appareil les photos qui ne sont plus au catalogue (avec complet = true, aussi les anciennes versions des photos remplacées ;
  // sinon elles restent utilisables hors connexion jusqu'à la fin du téléchargement).
  async function purger(idx, avif, complet) {
    const store = await caches.open(STORE);
    const exactes = new Set(idx.images.map((p) => urlStock(adresseImage(p, avif))));
    const garder = new Set([...exactes].map(sansVersion));
    for (const req of await store.keys()) {
      if (!/\/(photos|vignettes)\//.test(req.url)) continue;
      if (!garder.has(sansVersion(req.url)) || (complet && !exactes.has(req.url))) await store.delete(req);
    }
  }

  // Télécharge les fiches et les photos manquantes, puis retire ce qui n'est plus au catalogue.
  async function synchroniser(idx, progres) {
    const store = await caches.open(STORE);
    const avif = (await window.nacAvif) === true;
    if (navigator.storage && navigator.storage.persist) navigator.storage.persist().catch(() => {});
    for (const d of idx.donnees) { const r = await fetch(urlStock(d), { cache: 'no-store' }); if (!r.ok) throw new Error(r.status); await store.put(urlStock(d), r); }
    let versionRecue = null;
    lireVersions('0', true).then((d) => { garderHisto(d); versionRecue = d && d.actuelle; }).catch(() => {}); // historique lisible hors ligne
    const aFaire = [];
    for (const p of idx.images) { const u = urlStock(adresseImage(p, avif)); if (!(await store.match(u, { ignoreVary: true }))) aFaire.push(u); }
    const total = aFaire.length;
    let fait = 0, echecs = 0;
    const travailleur = async () => {
      while (aFaire.length) {
        const u = aFaire.shift();
        // 30 s maximum par photo : un téléchargement qui cale compte comme manquant (nouvel essai plus tard) au lieu de tout bloquer.
        const arret = new AbortController(), delai = setTimeout(() => arret.abort(), 30000);
        try { const r = await fetch(u, { signal: arret.signal }); if (r.ok) await store.put(u, r); else echecs++; } catch (e) { echecs++; }
        clearTimeout(delai);
        message('Téléchargement du contenu : ' + (++fait) + ' / ' + total);
        if (progres) progres(0.05 + 0.9 * fait / total);
      }
    };
    if (total) await Promise.all([travailleur(), travailleur(), travailleur(), travailleur(), travailleur(), travailleur()]);
    await purger(idx, avif, echecs === 0);
    if (echecs === 0) { ecrireHash(idx.hash); ecrireVersion(versionRecue); contenuDispo = null; message('Contenu stocké sur l\'appareil.', 4000); }
    else message('Téléchargement incomplet (' + echecs + ' fichier(s) manquant(s)) : nouvel essai plus tard.', 5000);
  }

  async function verifierContenu() {
    if (!enApp || !window.caches) return;
    try {
      const { hash } = await json('donnees/hors-ligne-hash.json');
      const local = lireHash();
      if (local === hash) { contenuDispo = null; return; }
      if (contenuDispo && contenuDispo.idx.hash === hash) return; // déjà détecté
      const idx = await json('donnees/hors-ligne.json');
      // Jamais de téléchargement silencieux : l'utilisateur confirme (première fois, ou fiches / photos modifiées).
      contenuDispo = { idx, premiere: !local };
      annoncer();
    } catch (e) { /* hors ligne : on réessaiera à la prochaine vérification */ }
  }

  function rendreContenu() {
    if (contenuDispo.premiere) return `<h3 style="margin:14px 0 0;font-size:1rem">Contenu hors ligne</h3><p>Toutes les fiches et leurs photos (quelques dizaines de Mo) seront stockées sur l'appareil pour fonctionner sans internet. Une connexion Wi-Fi est conseillée.</p>`;
    return `<h3 style="margin:14px 0 0;font-size:1rem">Contenu stocké sur l'appareil</h3><ul><li>Les fiches et photos modifiées ou ajoutées sont mises à jour.</li></ul>`;
  }

  // Numéro de version d'un service worker ({ v: horodatage, num }) ; ancien service worker sans numéro : « 0 ».
  const infoSw = (w) => new Promise((res) => {
    if (!w) return res({ num: '0' });
    const fin = setTimeout(() => res({ num: '0' }), 1500);
    const canal = new MessageChannel();
    canal.port1.onmessage = (e) => { clearTimeout(fin); res(e.data && e.data.num ? e.data : { num: '0' }); };
    w.postMessage({ type: 'INFO' }, [canal.port2]);
  });

  // Attend que la nouvelle version soit prête (installée) ; vrai si une mise à jour attend.
  async function nouvelleVersionPrete() {
    if (reg.waiting) return true;
    const w = reg.installing;
    if (!w) return false;
    return await new Promise((res) => {
      const fin = setTimeout(() => res(!!reg.waiting), 20000);
      w.addEventListener('statechange', () => { if (w.state === 'installed' || w.state === 'redundant') { clearTimeout(fin); res(w.state === 'installed' && !!reg.waiting); } });
    });
  }

  function rendreNotes(donnees) {
    if (!donnees) return '<p class="app-restreint">Les nouveautés ne peuvent pas être affichées pour le moment.</p>';
    const parties = (donnees.releases || []).map((r) => {
      const liste = r.items.length ? `<ul>${r.items.map((t) => `<li>${echapper(t)}</li>`).join('')}</ul>` : '';
      return `<h3>Version ${echapper(r.version)} <small>${echapper(r.date || '')}</small></h3>${liste}`;
    });
    return parties.length ? `<div class="app-notes">${parties.join('')}</div>` : '<p>Cette mise à jour apporte des améliorations techniques et des corrections.</p>';
  }

  async function mettreAJour() {
    if (!reg) { location.reload(); return; }
    ouvrir('Mise à jour', '<p>Recherche d’une nouvelle version…</p>');
    try {
      await reg.update();
      const code = await nouvelleVersionPrete();
      await verifierContenu();
      const actif = await infoSw(reg.active);
      const local = lireVersion() && plusGrande(lireVersion(), actif.num) ? lireVersion() : actif.num;
      const donnees = await lireVersions(local, false).catch(() => null);
      const actuelle = donnees && donnees.actuelle;
      if (!code && !contenuDispo) {
        if (actuelle) ecrireVersion(actuelle);
        const num = actuelle || (actif.num !== '0' ? actif.num : '');
        ouvrir('Mise à jour', `<p>Tu as déjà la dernière version${num ? ' (' + echapper(num) + ')' : ''}.</p><div class="app-actions"><button type="button" class="app-btn" id="app-ok">Fermer</button></div>`);
        $('app-ok').onclick = fermer;
        return;
      }
      const premiere = contenuDispo && contenuDispo.premiere;
      let titre = 'Télécharger le contenu hors ligne ?', notes = '';
      if (!premiere) {
        const nouveau = code ? await infoSw(reg.waiting) : { num: '0' };
        const numero = actuelle && (nouveau.num === '0' || !plusGrande(nouveau.num, actuelle)) ? actuelle : (nouveau.num !== '0' ? nouveau.num : actuelle || '');
        titre = numero ? `Mettre à jour vers la version ${numero} ?` : 'Mettre à jour ?';
        notes = `<h3 style="margin:14px 0 0;font-size:1rem">Nouveautés</h3>${rendreNotes(donnees)}`;
      }
      ouvrir(titre,
        `<p><strong>Voulez-vous vraiment mettre à jour ?</strong>${code ? ' La page se rechargera.' : ''}</p>${notes}${contenuDispo ? rendreContenu() : ''}
         <div class="app-actions"><button type="button" class="app-btn" id="app-confirmer">Mettre à jour</button><button type="button" class="app-btn secondaire" id="app-annuler">Plus tard</button></div>`);
      $('app-confirmer').onclick = async () => {
        const bouton = $('app-confirmer'); bouton.disabled = true; bouton.textContent = 'Mise à jour…';
        const barre = chargement();
        if (contenuDispo) await synchroniser(contenuDispo.idx, barre.set);
        if (actuelle) ecrireVersion(actuelle);
        await barre.fin();
        if (code) appliquer(); else { fermer(); location.reload(); }
      };
      $('app-annuler').onclick = fermer;
    } catch (e) {
      ouvrir('Mise à jour', '<p>Vérification impossible (hors ligne ?). Réessaie plus tard.</p>');
    }
  }

  // --- Historique des mises à jour (bouton de la barre) : toutes les versions publiques ---
  // Hors ligne : copie mémorisée.
  const CLE_HISTO = 'nac-historique-public';
  const lireHisto = () => { try { return JSON.parse(localStorage.getItem(CLE_HISTO)); } catch (e) { return null; } };
  const garderHisto = (d) => { try { if (d) localStorage.setItem(CLE_HISTO, JSON.stringify(d)); } catch (e) { /* stockage indisponible */ } };
  async function historique() {
    ouvrir('Historique des mises à jour', '<p>Chargement…</p>');
    let donnees = null;
    try { donnees = await lireVersions('0', true); garderHisto(donnees); } catch (e) { donnees = lireHisto(); }
    ouvrir('Historique des mises à jour', rendreNotes(donnees) + '<div class="app-actions"><button type="button" class="app-btn" id="app-ok">Fermer</button></div>');
    $('app-ok').onclick = fermer;
  }

  // --- Hors ligne : information (une fois par période hors ligne) ---
  const CLE_MSG = 'nac-msg-hors-ligne';
  const msgVu = () => { try { return sessionStorage.getItem(CLE_MSG) === '1'; } catch (e) { return false; } };
  const noterMsg = (v) => { try { v ? sessionStorage.setItem(CLE_MSG, '1') : sessionStorage.removeItem(CLE_MSG); } catch (e) { /* stockage indisponible */ } };
  function passageHorsLigne() {
    if (msgVu()) return;
    noterMsg(true);
    const contenu = !!lireHash();
    const li = (t) => `<li>${t}</li>`;
    ouvrir('Vous êtes hors ligne',
      `<p><strong>Vous êtes désormais hors ligne.</strong></p>`
      + `<h3 style="margin:14px 0 0;font-size:1rem">Disponible hors ligne</h3><ul>`
      + li('Le portail et les wikis (Aquariophilie, Terrariophilie, Petits mammifères, Oiseaux)')
      + li(contenu ? 'Toutes les fiches, avec leurs photos, la recherche et les filtres' : 'Les pages du site (les fiches ne sont pas encore téléchargées : faites « Mettre à jour » une fois en ligne)')
      + li('Les pastilles « Vu / Non vu », la charte et l’historique des mises à jour') + `</ul>`
      + `<h3 style="margin:14px 0 0;font-size:1rem">Indisponible hors ligne</h3><ul>`
      + li('Le signalement d’un problème')
      + li('La mise à jour du site et du contenu') + `</ul>`
      + `<div class="app-actions"><button type="button" class="app-btn" id="app-ok">OK</button></div>`);
    $('app-ok').onclick = fermer;
  }
  window.addEventListener('offline', passageHorsLigne);
  window.addEventListener('online', () => noterMsg(false));
  if (!navigator.onLine) navigator.serviceWorker.ready.then(() => setTimeout(passageHorsLigne, 1500));

  document.addEventListener('click', (e) => {
    if (e.target.closest('#beta-histo')) historique();
    else if (e.target.closest('#beta-maj')) mettreAJour();
    else if (e.target.closest('#beta-app')) installer();
  });

  // La nouvelle version a pris la main après la confirmation de l'utilisateur : on recharge une seule fois.
  navigator.serviceWorker.addEventListener('controllerchange', () => { if (demandee) location.reload(); });

  navigator.serviceWorker.register('sw.js').then((r) => {
    reg = r;
    annoncer();
    r.addEventListener('updatefound', () => {
      const w = r.installing;
      if (w) w.addEventListener('statechange', () => { if (w.state === 'installed') annoncer(); });
    });
    const verifier = () => { r.update().catch(() => {}); verifierContenu(); };
    setInterval(() => { if (!document.hidden) verifier(); }, PERIODE_VERIF);
    document.addEventListener('visibilitychange', () => { if (!document.hidden) verifier(); });
    verifier();
  }).catch(() => {});
})();
