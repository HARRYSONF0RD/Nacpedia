/* Choix du thème : Système (réglage de l'appareil), Clair ou Sombre. Mémorisé sur l'appareil (localStorage).
   Les styles sombres du site sont écrits en @media (prefers-color-scheme: dark) : ce script ne les réécrit pas,
   il change seulement la condition de ces blocs (toujours vraie en Sombre, jamais en Clair, d'origine en Système).
   Un bouton rond en bas à gauche fait défiler les trois choix, au clic (jamais au survol). */
(function () {
  // Mobile : pas de rectangle bleu au toucher (surlignage par défaut des navigateurs) ; le contour clavier
  // (:focus-visible) reste. Mis ici car ce script est chargé sur toutes les pages.
  // Transitions localisées des menus déroulants, panneaux et fenêtres (site/deroulants.js), sur toutes les pages.
  var cur = document.currentScript;
  if (cur && cur.src) {
    var d = document.createElement('script');
    d.src = cur.src.replace(/theme\.js(\?.*)?$/, 'deroulants.js');
    d.defer = true;
    document.head.appendChild(d);
  }
  var tactile = document.createElement('style');
  tactile.textContent = '*{-webkit-tap-highlight-color:transparent}';
  document.head.appendChild(tactile);
  var CLE = 'nac-theme', ORDRE = ['systeme', 'clair', 'sombre'];
  var NOMS = { systeme: 'Thème : comme l’appareil', clair: 'Thème : clair', sombre: 'Thème : sombre' };
  var ICONES = {
    systeme: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="8" fill="none" stroke="currentColor" stroke-width="2"/><path d="M12 4a8 8 0 0 1 0 16z" fill="currentColor"/></svg>',
    clair: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4.5" fill="currentColor"/><g stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M12 2v2.5M12 19.5V22M2 12h2.5M19.5 12H22M4.9 4.9l1.8 1.8M17.3 17.3l1.8 1.8M4.9 19.1l1.8-1.8M17.3 6.7l1.8-1.8"/></g></svg>',
    sombre: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z" fill="currentColor"/></svg>'
  };
  function lire() { try { var v = localStorage.getItem(CLE); return ORDRE.indexOf(v) >= 0 ? v : 'systeme'; } catch (e) { return 'systeme'; } }
  function regles(liste, choix) {
    for (var i = 0; i < liste.length; i++) {
      var r = liste[i];
      if (r.media && r.cssRules) {
        if (r.__nacOrigine === undefined) r.__nacOrigine = r.media.mediaText;
        var o = r.__nacOrigine;
        if (/prefers-color-scheme\s*:\s*dark/i.test(o)) {
          var reste = o.replace(/\(\s*prefers-color-scheme\s*:\s*dark\s*\)/ig, '').replace(/^\s*and\s+|\s+and\s*$/ig, '').trim();
          r.media.mediaText = choix === 'systeme' ? o : choix === 'sombre' ? (reste || 'all') : 'not all';
        }
        regles(r.cssRules, choix);
      }
    }
  }
  function appliquer(choix) {
    for (var i = 0; i < document.styleSheets.length; i++) {
      try { regles(document.styleSheets[i].cssRules, choix); } catch (e) { /* feuille d'un autre site : ignorée */ }
    }
    var html = document.documentElement;
    html.style.colorScheme = choix === 'systeme' ? 'light dark' : choix === 'sombre' ? 'dark' : 'light';
    html.setAttribute('data-theme-choisi', choix);
    var b = document.getElementById('nac-bouton-theme');
    if (b) { b.innerHTML = ICONES[choix]; b.setAttribute('aria-label', NOMS[choix] + ' (cliquer pour changer)'); b.title = NOMS[choix]; }
  }
  function bouton() {
    if (document.getElementById('nac-bouton-theme')) return;
    var s = document.createElement('style');
    // En haut avec les autres boutons, jamais fixé en bas : sur téléphone, un bouton fixé en bas bougeait quand la barre
    // du navigateur apparaît ou disparaît au défilement (demande du fondateur du 2026-12-13).
    s.textContent = '#nac-bouton-theme{position:absolute;left:14px;top:14px;z-index:40;width:40px;height:40px;border-radius:50%;flex:0 0 auto;' +
      'border:1px solid rgba(127,127,127,.45);background:rgba(250,246,238,.92);color:#2b2620;cursor:pointer;display:grid;place-items:center;' +
      'box-shadow:0 2px 10px rgba(0,0,0,.18);padding:0}#nac-bouton-theme svg{width:22px;height:22px}' +
      '#nac-bouton-theme:focus-visible{outline:3px solid #7fae92;outline-offset:2px}' +
      'html[data-theme-choisi=sombre] #nac-bouton-theme{background:rgba(29,26,22,.92);color:#efe9dd}' +
      '@media (prefers-color-scheme: dark){html[data-theme-choisi=systeme] #nac-bouton-theme{background:rgba(29,26,22,.92);color:#efe9dd}}' +
      // Icône centrée : le style général des boutons de la barre (inline-flex sans centrage, min-width) ne doit pas s'appliquer.
      '#beta-barre #nac-bouton-theme,.nav-droite #nac-bouton-theme{position:static;box-shadow:none;padding:0!important;display:grid;place-items:center;justify-content:center;min-width:0;gap:0;line-height:0}' +
      '#beta-barre #nac-bouton-theme{width:40px;height:40px;min-height:40px;align-self:center}.nav-droite #nac-bouton-theme{width:34px;height:34px}' +
      '#nac-bouton-theme svg{display:block;margin:0}' +
      '#beta-barre #nac-bouton-theme svg,.nav-droite #nac-bouton-theme svg{width:18px;height:18px}' +
      '@media print{#nac-bouton-theme{display:none}}' +
      // Bouton en haut avec les autres (v1.14.1) : il reste visible pendant les transitions (décision du fondateur
      // du 2026-12-13) ; seul le diaporama plein écran le masque.
      'html:has(.dia-fond:not([hidden])) #nac-bouton-theme{visibility:hidden}';
    document.head.appendChild(s);
    var b = document.createElement('button');
    b.id = 'nac-bouton-theme'; b.type = 'button';
    b.addEventListener('click', function () {
      var suivant = ORDRE[(ORDRE.indexOf(lire()) + 1) % ORDRE.length];
      try { localStorage.setItem(CLE, suivant); } catch (e) { /* stockage refusé : le choix vaut pour cette page */ }
      appliquer(suivant);
    });
    var barre = document.getElementById('beta-barre') || document.querySelector('.nav-droite');
    if (barre) barre.insertBefore(b, barre.firstChild); else document.body.appendChild(b);
  }
  // Le plus tôt possible (évite un flash), puis quand toutes les feuilles sont là.
  appliquer(lire());
  document.addEventListener('DOMContentLoaded', function () { bouton(); appliquer(lire()); });
  window.addEventListener('load', function () { appliquer(lire()); });
  window.addEventListener('storage', function (e) { if (e.key === CLE) appliquer(lire()); });
})();
