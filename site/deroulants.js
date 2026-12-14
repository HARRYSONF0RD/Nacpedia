/* Transitions localisées (règle de design du fondateur, 2026-12-13 ; prompts/competences/visuel.md, section 4).
   Tout menu déroulant, panneau, accordéon ou fenêtre s'ouvre et se ferme avec une transition limitée à l'élément
   (fondu + déploiement, 200 ms), sans animer le reste de la page. Chargé par theme.js sur toutes les pages.
   Pris en charge sans rien changer aux pages :
   - <details> (accordéons, groupes de filtres) ;
   - panneaux montrés/cachés par l'attribut hidden et pilotés par un bouton aria-controls (filtres, règles…) ;
   - listes dépliées par la classe « ouvert » (portail) et fenêtres « .modale-nac.ouverte ».
   Un élément qui a sa propre animation porte data-anim-propre (ou son clic fait preventDefault) : on n'y touche pas.
   prefers-reduced-motion : aucune animation. */
(function () {
  if (window.nacDeroulants) return;
  window.nacDeroulants = true;
  var DUREE = 200, COURBE = 'cubic-bezier(.2,.7,.2,1)';
  var calme = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (calme || !Element.prototype.animate) return;

  function ouvrir(el) {
    var h = el.scrollHeight;
    el.animate([{ opacity: 0, transform: 'translateY(-6px)', maxHeight: '0px', overflow: 'hidden' },
                { opacity: 1, transform: 'none', maxHeight: h + 'px', overflow: 'hidden' }],
               { duration: DUREE, easing: COURBE });
  }
  function fermer(el, fin) {
    var h = el.scrollHeight;
    var a = el.animate([{ opacity: 1, transform: 'none', maxHeight: h + 'px', overflow: 'hidden' },
                        { opacity: 0, transform: 'translateY(-6px)', maxHeight: '0px', overflow: 'hidden' }],
                       { duration: DUREE, easing: COURBE });
    a.onfinish = a.oncancel = fin;
  }

  // 1. <details> : on intercepte le clic sur <summary> pour animer le contenu.
  document.addEventListener('click', function (e) {
    var s = e.target.closest && e.target.closest('summary');
    var d = s && s.parentElement;
    // Une page qui anime déjà ses propres accordéons (preventDefault, ou data-anim-propre) garde la main : sinon les deux
    // animations se battent et le menu se referme aussitôt (bug du 2026-12-14, questions-réponses de fonctionnement.html).
    if (!d || d.tagName !== 'DETAILS' || d.dataset.nacAnim || e.defaultPrevented || d.hasAttribute('data-anim-propre')) return;
    e.preventDefault();
    var corps = Array.prototype.filter.call(d.children, function (c) { return c !== s; });
    if (!d.open) {
      d.open = true;
      corps.forEach(ouvrir);
    } else {
      d.dataset.nacAnim = '1';
      var reste = corps.length || 1;
      var finir = function () { if (--reste <= 0) { d.open = false; delete d.dataset.nacAnim; } };
      if (!corps.length) finir();
      corps.forEach(function (c) { fermer(c, finir); });
    }
  });

  // 2. Panneaux à attribut hidden, pilotés par un bouton aria-controls : apparition et disparition animées.
  var ignorer = new WeakSet();
  function surveiller(el) {
    if (!el || el.dataset.nacSurveille || el.hasAttribute('data-anim-propre')) return;  // animation propre à la page
    el.dataset.nacSurveille = '1';
    new MutationObserver(function (ms) {
      ms.forEach(function (m) {
        if (m.attributeName !== 'hidden' || ignorer.has(el)) return;
        var avant = m.oldValue !== null, maintenant = el.hidden;
        if (avant && !maintenant) ouvrir(el);
        else if (!avant && maintenant) {
          ignorer.add(el);
          el.hidden = false;
          fermer(el, function () { el.hidden = true; setTimeout(function () { ignorer.delete(el); }, 0); });
        }
      });
    }).observe(el, { attributes: true, attributeFilter: ['hidden'], attributeOldValue: true });
  }
  function brancher() {
    document.querySelectorAll('[aria-controls]').forEach(function (b) {
      (b.getAttribute('aria-controls') || '').split(/\s+/).forEach(function (id) { surveiller(document.getElementById(id)); });
    });
  }

  // 3. Classe « ouvert » (portail) et fenêtres « .modale-nac » : ouverture animée, fermeture retardée le temps de l'animation.
  var style = document.createElement('style');
  style.textContent = '.item-type-ligne.nac-fermeture>.sous-liste-familles{display:flex}' +
    '.modale-nac.nac-fermeture{display:flex}' +
    '@keyframes nac-fondu{from{opacity:0}to{opacity:1}}.modale-nac.ouverte{animation:nac-fondu ' + DUREE + 'ms ' + COURBE + '}';
  document.head.appendChild(style);
  new MutationObserver(function (ms) {
    ms.forEach(function (m) {
      var el = m.target;
      if (m.attributeName !== 'class' || el.classList.contains('nac-fermeture')) return;
      var avant = (m.oldValue || '').split(/\s+/);
      if (el.classList.contains('item-type-ligne')) {
        var sous = el.querySelector(':scope > .sous-liste-familles');
        if (!sous) return;
        if (el.classList.contains('ouvert') && avant.indexOf('ouvert') < 0) ouvrir(sous);
        else if (!el.classList.contains('ouvert') && avant.indexOf('ouvert') >= 0) {
          el.classList.add('nac-fermeture');
          fermer(sous, function () { el.classList.remove('nac-fermeture'); });
        }
      } else if (el.classList.contains('modale-nac') && !el.classList.contains('ouverte') && avant.indexOf('ouverte') >= 0) {
        el.classList.add('nac-fermeture');
        el.animate([{ opacity: 1 }, { opacity: 0 }], { duration: DUREE, easing: COURBE })
          .onfinish = function () { el.classList.remove('nac-fermeture'); };
      }
    });
  }).observe(document.documentElement, { attributes: true, attributeFilter: ['class'], attributeOldValue: true, subtree: true });

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', brancher);
  else brancher();
  // Contenus ajoutés plus tard (fiches, filtres générés par app.js) : on rebranche.
  var prevu = false;
  new MutationObserver(function () {
    if (prevu) return;
    prevu = true;
    requestAnimationFrame(function () { prevu = false; brancher(); });
  }).observe(document.documentElement, { childList: true, subtree: true });
})();
