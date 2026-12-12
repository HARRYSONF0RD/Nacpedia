// Barre en haut à droite : Installer / Mettre à jour / Historique (logique dans pwa.js), Signaler (ouvre un ticket GitHub) et Charte.
// Chargé sur le portail et les wikis (styles : #beta-barre dans style.css). Aucun serveur : site statique.
(function () {
  const barre = document.createElement('div');
  barre.id = 'beta-barre';
  document.body.appendChild(barre);

  const ic = (d) => `<svg class="ico" viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">${d}</svg>`;
  const IC = {
    user: ic('<circle cx="12" cy="8" r="4"/><path d="M4 21v-1a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v1"/>'),
    refresh: ic('<path d="M21 12a9 9 0 1 1-3-6.7"/><path d="M21 3v6h-6"/>'),
    histo: ic('<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>'),
    download: ic('<path d="M12 3v12"/><path d="m7 10 5 5 5-5"/><path d="M5 21h14"/>'),
    flag: ic('<path d="M4 22V4"/><path d="M4 4h13l-2 4 2 4H4"/>')
  };
  const $ = (id) => document.getElementById(id);


  // --- Charte d'utilisation & avertissement (bouton à côté de « Membre Bêta ») ---
  const TEXTE_CHARTE = `
    <p class="charte-intro">Nacpedia est un projet de passionnés, fait pour <strong>découvrir</strong> les animaux et les plantes de compagnie et comprendre leurs conditions de maintenance. Merci de lire ces quelques points : ils posent le cadre d'utilisation du site.</p>
    <h3>1. Des fiches pour découvrir, pas pour tout dire</h3>
    <p>Les fiches des wikis n'ont pas vocation à être exhaustives. Elles donnent une <strong>vision globale</strong> d'une espèce et une première approche de ses conditions de maintenance (origine, paramètres, alimentation, cohabitation…). Les besoins réels varient selon l'individu, son origine, son élevage et son environnement : une fiche ne remplace ni l'observation de vos animaux ni la recherche approfondie avant un achat.</p>
    <h3>2. Exactitude des informations</h3>
    <p>Nous faisons le maximum pour que les informations soient exactes et à jour, en nous appuyant sur des sources citées en bas de chaque fiche. Malgré ce soin, <strong>des erreurs, des omissions ou des informations dépassées peuvent exister</strong> : la connaissance de ces espèces, la classification scientifique et la réglementation évoluent régulièrement. Si vous repérez une erreur, signalez-la avec le bouton « Signaler » (il ouvre un ticket sur GitHub) : elle sera vérifiée et corrigée.</p>
    <h3>3. Ce n'est pas un avis professionnel</h3>
    <p>Le contenu du site ne remplace pas l'avis d'un vétérinaire, d'un éleveur ou d'un professionnel. En cas de maladie, de comportement inquiétant ou de doute sur la santé d'un animal, consultez sans attendre un vétérinaire compétent pour l'espèce concernée.</p>
    <h3>4. Responsabilité</h3>
    <p>Les informations sont fournies « en l'état », à titre indicatif. Vous les utilisez sous votre propre responsabilité. Dans les limites permises par la loi, Nacpedia et ses contributeurs ne sauraient être tenus responsables des dommages (perte d'animaux ou de plantes, dégâts matériels, préjudices de toute nature) résultant d'une information inexacte, incomplète ou obsolète, ou de l'usage qui en est fait.</p>
    <h3>5. Réglementation</h3>
    <p>L'acquisition, la détention, le transport et la vente de certaines espèces sont encadrés (espèces interdites dans l'Union européenne, espèces exotiques envahissantes, espèces protégées, certificats ou autorisations requis…). Ces règles varient selon les pays et changent dans le temps. Les mentions comme « Interdit en UE » sont <strong>indicatives</strong> : <strong>Les mentions légales et les statuts affichés sur chaque fiche (bandeau « Statut légal en Europe », « Interdit en UE », CITES…) ne concernent que l'Union européenne</strong> : hors UE, la réglementation peut être différente (interdictions, autorisations, espèces protégées). Il vous appartient de vérifier la réglementation en vigueur dans votre pays avant toute acquisition. Ne relâchez jamais un animal ou une plante dans la nature.</p>
    <p><strong>Statuts de conservation</strong> (espèce menacée ou protégée, catégorie de la Liste rouge de l'UICN, annexes CITES) : ils sont affichés uniquement dans un but d'<strong>information et de sensibilisation</strong>, et pour aider chacun à rester dans le cadre légal (préférer les animaux nés en élevage, vérifier les documents, ne jamais acheter un animal capturé dans la nature). Nacpedia est un site web éducatif, gratuit, sans publicité ni usage commercial ; il se consulte dans un navigateur, et l'installer sur l'écran d'accueil ne fait que l'ouvrir dans sa propre fenêtre : ce n'est pas une application distribuée dans une boutique d'applications. Les données de la Liste rouge sont citées ainsi : « UICN. Liste rouge UICN des espèces menacées. www.iucnredlist.org ».</p>
    <h3>6. Bien-être animal</h3>
    <p>Adopter un animal est un engagement sur toute sa durée de vie. Les volumes, dimensions et conditions indiqués sont des <strong>minimums</strong> : faites toujours au mieux pour vos animaux, et renseignez-vous sur leurs besoins avant de les accueillir.</p>
    <h3>7. Photos, sources et liens externes</h3>
    <p>Les photographies proviennent majoritairement de Wikimedia Commons ; l'auteur et la licence sont indiqués sur chaque fiche. Les liens vers des sites tiers sont fournis pour information : Nacpedia n'est pas responsable de leur contenu. Si vous êtes l'auteur d'une image ou d'un texte et souhaitez une correction ou un retrait, contactez l'administrateur du site.</p>
    <h3>8. Fiches « Bêta », données et stockage dans votre navigateur</h3>
    <p>Le badge « Bêta » signale une fiche dont la relecture n'est pas terminée : elle est lisible par tout le monde, mais peut encore contenir des erreurs. Nacpedia est un site statique : il n'a ni compte, ni cookie, ni base de données et ne collecte aucune donnée personnelle. Le bouton « Signaler » ouvre un ticket sur GitHub, soumis aux règles de ce service ; rien n'est envoyé sans votre action.</p>
    <p>Le site mémorise <strong>uniquement dans votre navigateur</strong>, sans jamais l'envoyer ailleurs, la liste des fiches que vous avez ouvertes (pastille « Vu / Non vu »). Votre appareil garde aussi une copie des <strong>fichiers de l'interface</strong> (pages, styles, polices) pour afficher le site plus vite ; les fiches et les photos sont lues sur internet, une connexion est donc nécessaire. Vous pouvez tout effacer à tout moment en supprimant les données du site dans les réglages de votre navigateur ou en désinstallant l'application.</p>
    <h3>9. Évolution de cette charte</h3>
    <p>Cette charte peut être modifiée à tout moment. En utilisant Nacpedia, vous reconnaissez en avoir pris connaissance.</p>
    <p class="charte-date">Dernière mise à jour : 12 décembre 2026.</p>`;

  const charte = document.createElement('div');
  charte.id = 'charte-modale';
  charte.className = 'modale-nac';
  charte.setAttribute('role', 'dialog');
  charte.setAttribute('aria-modal', 'true');
  charte.setAttribute('aria-labelledby', 'charte-titre');
  charte.innerHTML = `<div class="charte-boite">
      <button type="button" class="charte-x" aria-label="Fermer la charte">${ic('<path d="M18 6 6 18"/><path d="m6 6 12 12"/>')}</button>
      <h2 id="charte-titre">Charte d'utilisation &amp; avertissement</h2>
      <div class="charte-corps">${TEXTE_CHARTE}</div>
      <button type="button" class="charte-ok">J'ai compris</button>
    </div>`;
  document.body.appendChild(charte);
  let avantCharte = null;
  function ouvrirCharte() {
    avantCharte = document.activeElement;
    charte.classList.add('ouverte');
    document.documentElement.style.overflow = 'hidden';
    charte.querySelector('.charte-x').focus();
  }
  function fermerCharte() {
    charte.classList.remove('ouverte');
    document.documentElement.style.overflow = '';
    if (avantCharte && avantCharte.focus) avantCharte.focus();
  }
  charte.addEventListener('click', (e) => { if (e.target === charte || e.target.closest('.charte-x') || e.target.closest('.charte-ok')) fermerCharte(); });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && charte.classList.contains('ouverte')) fermerCharte(); });
  // Piège à focus simple : Tab reste dans la boîte.
  charte.addEventListener('keydown', (e) => {
    if (e.key !== 'Tab') return;
    const f = [...charte.querySelectorAll('button')];
    const premier = f[0], dernier = f[f.length - 1];
    if (e.shiftKey && document.activeElement === premier) { e.preventDefault(); dernier.focus(); }
    else if (!e.shiftKey && document.activeElement === dernier) { e.preventDefault(); premier.focus(); }
  });
  const BOUTON_CHARTE = `<button type="button" id="beta-charte" aria-label="Charte d'utilisation et avertissement" title="Charte d'utilisation">${ic('<path d="M12 3v18"/><path d="M5 7h14"/><path d="m5 7-3 8a4 4 0 0 0 6 0z"/><path d="m19 7-3 8a4 4 0 0 0 6 0z"/><path d="M8 21h8"/>')}<span class="libelle">Charte</span></button>`;
  const brancherCharte = () => { const b = document.getElementById('beta-charte'); if (b) b.onclick = ouvrirCharte; };

  // --- Signalement d'erreur : ouvre un ticket GitHub prérempli (page et fiche concernées) ---
  const URL_TICKET = 'https://github.com/HARRYSONF0RD/Nacpedia/issues/new';
  function signaler() {
    const titre = document.querySelector('#vue-detail h1');
    const fiche = titre && titre.offsetParent ? titre.textContent.trim() : '';
    const sujet = fiche ? 'Signalement : ' + fiche : 'Signalement : ' + (document.title || 'Nacpedia');
    const texte = `**Page :** ${location.href}\n${fiche ? `**Fiche :** ${fiche}\n` : ''}\n**Que faut-il corriger ?**\n\n(décris l'erreur, la source à l'appui si possible)\n`;
    window.open(`${URL_TICKET}?title=${encodeURIComponent(sujet)}&body=${encodeURIComponent(texte)}`, '_blank', 'noopener');
  }
  // « Installer » (navigateur seulement) et « Mettre à jour » (navigateur et application installée) : logique dans pwa.js.
  const EN_APP = matchMedia('(display-mode: standalone)').matches || navigator.standalone === true;
  const BOUTON_APP = (EN_APP ? '' : `<button type="button" id="beta-app" aria-label="Installer l'application" title="Installer l'application">${IC.download}<span class="libelle">Installer</span></button>`)
    + `<button type="button" id="beta-maj" aria-label="Mettre à jour le site" title="Chercher une nouvelle version et voir les nouveautés">${IC.refresh}<span class="libelle">Mettre à jour</span></button>`
    + `<button type="button" id="beta-histo" aria-label="Historique des mises à jour" title="Historique des mises à jour">${IC.histo}<span class="libelle">Historique</span></button>`;
  const BOUTON_SIGNALER = `<button type="button" id="beta-signaler" aria-label="Signaler un problème" title="Signaler un problème">${IC.flag}<span class="libelle">Signaler</span></button>`;
  const brancherSignal = () => { const b = document.getElementById('beta-signaler'); if (b) b.onclick = signaler; };

  barre.innerHTML = `${BOUTON_APP}${BOUTON_SIGNALER}${BOUTON_CHARTE}`;
  brancherCharte();
  brancherSignal();

  // Hors ligne : « Signaler » (ouverture de GitHub impossible) rouge et non cliquable.
  function majHorsLigne() {
    const b = document.getElementById('beta-signaler');
    if (!b) return;
    const hors = !navigator.onLine;
    b.disabled = hors;
    b.title = hors ? 'Hors ligne : le signalement nécessite internet' : 'Signaler un problème';
    for (const [k, v] of [['background', '#b3261e'], ['border-color', '#b3261e'], ['color', '#fff'], ['cursor', 'not-allowed'], ['opacity', '.9']]) {
      if (hors) b.style.setProperty(k, v, 'important'); else b.style.removeProperty(k);
    }
  }
  window.addEventListener('offline', majHorsLigne);
  window.addEventListener('online', majHorsLigne);
  majHorsLigne();
})();
