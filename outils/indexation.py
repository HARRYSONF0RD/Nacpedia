"""Contrôle sans IA (2026-12-13) : chaque page du site est-elle lisible par les robots d'indexation (moteurs de recherche,
aperçus de liens) ? Les robots ne lancent pas toujours le JavaScript : ce script lit les pages de public/ comme eux.

Pour chaque page HTML de premier niveau et chaque adresse du plan du site (sitemap.xml) :
  - un <title> et une <meta name="description"> non vides ;
  - pas de « noindex » ;
  - au moins TEXTE_MIN caractères de texte visibles SANS JavaScript ;
  - la page figure dans sitemap.xml (sauf pages techniques).
Lancé par le flux « Contrôler l'affichage » à chaque changement du site (bloquant), et le dimanche par la session de nuit
pour le compte rendu de HERMÈS (chargé de communication).

Usage : python outils/indexation.py [--racine public] [--rapport etat/indexation.json]
"""
import argparse
import html
import json
import re
import sys
from pathlib import Path

TEXTE_MIN = 300
TECHNIQUES = {"404.html", "hors-ligne.html", "offline.html"}  # pages qui n'ont pas à être indexées


def texte_sans_js(h):
    h = re.sub(r"<(script|style|noscript|template)\b.*?</\1>", " ", h, flags=re.S | re.I)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h))).strip()


def controler_page(chemin, dans_sitemap):
    h = chemin.read_text(encoding="utf-8", errors="replace")
    pb = []
    titre = re.search(r"<title>(.*?)</title>", h, re.S | re.I)
    if not titre or not titre.group(1).strip():
        pb.append("pas de <title>")
    desc = re.search(r'<meta\s+name="description"\s+content="([^"]*)"', h, re.I)
    if not desc or len(desc.group(1).strip()) < 50:
        pb.append("description absente ou trop courte (50 caractères minimum)")
    if re.search(r'<meta\s+name="robots"\s+content="[^"]*noindex', h, re.I):
        pb.append("marquée « noindex »")
    n = len(texte_sans_js(h))
    if n < TEXTE_MIN:
        pb.append(f"seulement {n} caractères lisibles sans JavaScript (minimum {TEXTE_MIN})")
    if not dans_sitemap:
        pb.append("absente du plan du site (sitemap.xml)")
    return pb


def controler(racine="public"):
    racine = Path(racine)
    sitemap = (racine / "sitemap.xml").read_text(encoding="utf-8") if (racine / "sitemap.xml").exists() else ""
    adresses = re.findall(r"<loc>([^<]+)</loc>", sitemap)
    chemins = {a.split("/Nacpedia/", 1)[-1] or "index.html" for a in adresses}
    chemins = {c + "index.html" if c.endswith("/") else c for c in chemins}
    pages = sorted({p.name for p in racine.glob("*.html")} | chemins)
    problemes = []
    if not sitemap:
        problemes.append({"page": "sitemap.xml", "problemes": ["plan du site absent"]})
    for nom in pages:
        p = racine / nom
        if nom in TECHNIQUES or not p.exists():
            if not p.exists():
                problemes.append({"page": nom, "problemes": ["listée dans sitemap.xml mais introuvable"]})
            continue
        pb = controler_page(p, nom in chemins)
        if pb:
            problemes.append({"page": nom, "problemes": pb})
    return problemes, len(pages)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--racine", default="public")
    ap.add_argument("--rapport", default="etat/indexation.json")
    a = ap.parse_args()
    pb, n = controler(a.racine)
    Path(a.rapport).parent.mkdir(parents=True, exist_ok=True)
    Path(a.rapport).write_text(json.dumps({"pages": n, "problemes": pb}, ensure_ascii=False, indent=1), encoding="utf-8")
    for x in pb[:50]:
        print(f"{x['page']} : {' ; '.join(x['problemes'])}")
    print(f"{len(pb)} page(s) mal lisible(s) par les robots sur {n}" if pb else f"Indexation correcte : {n} pages lisibles par les robots")
    sys.exit(1 if pb else 0)


if __name__ == "__main__":
    main()
