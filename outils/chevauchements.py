"""Contrôle d'affichage sans IA (2026-12-13) : aucun bouton ni lien ne doit en recouvrir un autre, sur téléphone,
tablette et ordinateur. Une IA ne voit pas l'écran : c'est ce script qui « regarde » à sa place.

Il ouvre chaque page de public/ dans un navigateur invisible (Playwright, Chromium), attend la fin des animations,
puis mesure :
  1. les paires d'éléments cliquables visibles (a, button, input, select, [role=button], [onclick]) qui se recouvrent ;
  2. les éléments fixes ou collants (position fixed/sticky) qui masquent un élément cliquable ;
  3. une page plus large que l'écran (défilement horizontal).
Chaque problème est écrit dans le rapport ; s'il y en a, le script se termine en erreur (la modification est bloquée).

Usage : python outils/chevauchements.py [--racine public] [--rapport etat/chevauchements.json]
"""
import argparse
import functools
import http.server
import json
import sys
import threading
from pathlib import Path

ECRANS = {"telephone": (390, 844), "tablette": (768, 1024), "ordinateur": (1366, 768)}
PAGES = ["index.html", "wiki-eau-douce.html", "wiki-terrariophilie.html", "wiki-mammiferes.html", "wiki-oiseaux.html",
         "journal.html", "fonctionnement.html"]
TOLERANCE = 2  # pixels : deux éléments qui se touchent seulement ne sont pas un chevauchement

MESURE = """(tol) => {
  const cliquable = 'a[href],button,input:not([type=hidden]),select,textarea,[role=button],[onclick],summary';
  const visible = e => { const s = getComputedStyle(e), r = e.getBoundingClientRect();
    return s.visibility !== 'hidden' && s.display !== 'none' && +s.opacity > 0.05 && r.width > 4 && r.height > 4
      && r.bottom > 0 && r.right > 0 && r.top < innerHeight && r.left < innerWidth; };
  const nom = e => (e.id ? '#' + e.id : e.tagName.toLowerCase() + (e.className && typeof e.className === 'string' ? '.' + e.className.trim().split(/\\s+/)[0] : ''))
    + (e.textContent ? ' « ' + e.textContent.trim().slice(0, 25) + ' »' : '');
  const inter = (a, b) => Math.min(a.right, b.right) - Math.max(a.left, b.left) > tol && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > tol;
  const els = [...document.querySelectorAll(cliquable)].filter(visible);
  const pb = [];
  for (let i = 0; i < els.length; i++) for (let j = i + 1; j < els.length; j++) {
    const a = els[i], b = els[j];
    if (a.contains(b) || b.contains(a)) continue;
    if (inter(a.getBoundingClientRect(), b.getBoundingClientRect())) pb.push(['recouvrement', nom(a), nom(b)]);
  }
  for (const f of document.querySelectorAll('body *')) {
    const s = getComputedStyle(f);
    if (!['fixed', 'sticky'].includes(s.position) || !visible(f)) continue;
    for (const e of els) if (!f.contains(e) && !e.contains(f) && inter(f.getBoundingClientRect(), e.getBoundingClientRect())) {
      // masqué seulement si l'élément fixe est vraiment au-dessus au centre de la zone commune
      const r = e.getBoundingClientRect(), q = f.getBoundingClientRect();
      const x = (Math.max(r.left, q.left) + Math.min(r.right, q.right)) / 2, y = (Math.max(r.top, q.top) + Math.min(r.bottom, q.bottom)) / 2;
      const dessus = document.elementFromPoint(x, y);
      if (dessus && f.contains(dessus) && !e.contains(dessus)) pb.push(['masqué par un élément fixe', nom(f), nom(e)]);
    }
  }
  if (document.documentElement.scrollWidth > innerWidth + tol) pb.push(['page plus large que l\\'écran', document.documentElement.scrollWidth + ' px', innerWidth + ' px']);
  return [...new Set(pb.map(JSON.stringify))].map(JSON.parse);
}"""


def serveur(racine):
    gest = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(racine))
    gest.log_message = lambda *a: None
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), gest)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


def controler(racine="public", pages=PAGES):
    from playwright.sync_api import sync_playwright
    s = serveur(racine)
    base = f"http://127.0.0.1:{s.server_address[1]}/"
    problemes = []
    with sync_playwright() as p:
        nav = p.chromium.launch()
        for ecran, (l, h) in ECRANS.items():
            ctx = nav.new_context(viewport={"width": l, "height": h}, is_mobile=ecran == "telephone",
                                  has_touch=ecran != "ordinateur", reduced_motion="reduce", service_workers="block")
            page = ctx.new_page()
            for nom in pages:
                if not (Path(racine) / nom).exists():
                    continue
                page.goto(base + nom, wait_until="networkidle")
                page.wait_for_timeout(1500)  # fin des animations d'arrivée
                for haut in (0, 1):  # en haut de page, puis au milieu
                    if haut:
                        page.evaluate("scrollTo(0, document.body.scrollHeight / 2)")
                        page.wait_for_timeout(400)
                    for genre, a, b in page.evaluate(MESURE, TOLERANCE):
                        problemes.append({"page": nom, "ecran": ecran, "position": "milieu" if haut else "haut",
                                          "probleme": genre, "element": a, "autre": b})
            ctx.close()
        nav.close()
    s.shutdown()
    return problemes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--racine", default="public")
    ap.add_argument("--rapport", default="etat/chevauchements.json")
    a = ap.parse_args()
    pb = controler(a.racine)
    Path(a.rapport).parent.mkdir(parents=True, exist_ok=True)
    Path(a.rapport).write_text(json.dumps(pb, ensure_ascii=False, indent=1), encoding="utf-8")
    for x in pb[:60]:
        print(f"{x['page']} [{x['ecran']}, {x['position']}] {x['probleme']} : {x['element']} / {x['autre']}")
    print(f"{len(pb)} problème(s) d'affichage" if pb else "Affichage correct : aucun chevauchement")
    sys.exit(1 if pb else 0)


if __name__ == "__main__":
    main()
