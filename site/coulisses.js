// Outils communs aux pages « Le travail des IA » (bilan-nuit.html) et « Nouveautés » (journal.html), 2026-12-28.
const echap = t => String(t ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const dateFr = d => { const x = new Date(d + 'T12:00:00'); return isNaN(x) ? echap(d) : x.toLocaleDateString('fr-FR', {day:'numeric', month:'long', year:'numeric'}); };
async function lire(url) { const r = await fetch(url, {cache:'no-cache'}); if (!r.ok) throw new Error(r.status); return r.json(); }
// Seul le plus récent est affiché ; une flèche déroule tout l'historique (au clic, demande du fondateur du 2026-12-13).
function replier(el, n) {
  const elems = [...el.children].filter(x => x.tagName === 'ARTICLE' || x.tagName === 'LI');
  if (elems.length <= n) return;
  const caches = elems.slice(n); caches.forEach(x => { x.hidden = true; });
  const b = document.createElement('button'); b.type = 'button'; b.className = 'deroule'; b.setAttribute('aria-expanded', 'false');
  const texte = () => b.getAttribute('aria-expanded') === 'true' ? '▴ Réduire' : `▾ Voir tout l'historique (${caches.length} de plus)`;
  b.textContent = texte();
  b.addEventListener('click', () => {
    const ouvrir = b.getAttribute('aria-expanded') !== 'true';
    b.setAttribute('aria-expanded', String(ouvrir)); caches.forEach(x => { x.hidden = !ouvrir; }); b.textContent = texte();
  });
  (el.tagName === 'UL' ? el.parentNode : el).appendChild(b);
}
