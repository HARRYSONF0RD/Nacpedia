"""Pages lisibles sans JavaScript, pour les moteurs de recherche, les aperçus de liens et les IA qui lisent le web.

Appelé par scripts/construire.py après la copie du site dans public/ :
- public/fiches/<nom-scientifique>.html : une vraie page par fiche (texte déjà dans le HTML, même mise en page que
  la fiche du wiki, titre et description propres, aperçu de lien Open Graph, données structurées schema.org) ;
- public/fiches/index.html : toutes les fiches, classées par wiki ;
- public/journal.html : versions et historique de la charte écrits dans la page (le JavaScript les réaffiche pareil) ;
- public/sitemap.xml : toutes les pages, à donner à Google Search Console.
Le rendu reprend celui de site/app.js (mêmes classes CSS) : une modification de l'affichage des fiches dans app.js
doit être reportée ici (le Testeur ouvre les deux).
"""
import html
import json
import urllib.parse
import os
import re
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fiches import slug  # noqa: E402

ADRESSE = os.environ.get("NACPEDIA_URL", "https://harrysonf0rd.github.io/Nacpedia/")

# Fichier de données -> (page du wiki, nom affiché, thème de transition)
WIKIS = {
    "poisson": ("wiki-eau-douce.html", "Wiki Eau douce", "aquariophilie"),
    "plantes": ("wiki-eau-douce.html", "Wiki Eau douce", "aquariophilie"),
    "terrarium": ("wiki-reptiles.html", "Wiki Reptiles", "terrariophilie"),
    "invertebres": ("wiki-invertebres.html", "Wiki Invertébrés", "terrariophilie"),
    "amphibiens": ("wiki-amphibiens.html", "Wiki Amphibiens", "terrariophilie"),
    "mammiferes": ("wiki-mammiferes.html", "Wiki Petits mammifères", "mammiferes"),
    "oiseaux": ("wiki-oiseaux.html", "Wiki Oiseaux", "oiseaux"),
}
PAGES_SITE = ["index.html", "wiki-eau-douce.html", "wiki-reptiles.html", "wiki-invertebres.html", "wiki-amphibiens.html",
              "wiki-mammiferes.html", "wiki-oiseaux.html", "fonctionnement.html", "architecture.html", "journal.html", "bilan-nuit.html", "fiches/index.html"]

e = lambda t: html.escape(str(t if t is not None else ""), quote=True)  # noqa: E731

# Icônes des titres de section (copie de ICONES dans site/app.js)
_svg = lambda d: f'<svg class="ico" viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">{d}</svg>'  # noqa: E731
ICONES = {
    "🌍": _svg('<circle cx="12" cy="12" r="10"/><path d="M2 12h20"/><path d="M12 2a15 15 0 0 1 0 20 15 15 0 0 1 0-20z"/>'),
    "🤝": _svg('<path d="M17 21v-2a4 4 0 0 0-4-4H7a4 4 0 0 0-4 4v2"/><circle cx="10" cy="7" r="4"/><path d="M21 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/>'),
    "📏": _svg('<path d="M21.3 15.3 8.7 2.7a1 1 0 0 0-1.4 0L2.7 7.3a1 1 0 0 0 0 1.4l12.6 12.6a1 1 0 0 0 1.4 0l4.6-4.6a1 1 0 0 0 0-1.4z"/><path d="m7.5 10.5 2 2"/><path d="m10.5 7.5 2 2"/><path d="m13.5 4.5 2 2"/><path d="m4.5 13.5 2 2"/>'),
    "🚰": _svg('<path d="M12 22a7 7 0 0 0 7-7c0-2-1-3.9-3-5.5s-3.5-4-4-6.5c-.5 2.5-2 4.9-4 6.5C6 11.1 5 13 5 15a7 7 0 0 0 7 7z"/>'),
    "🪴": _svg('<path d="M11 20A7 7 0 0 1 9.8 6.1C15.5 5 17 4.48 19 2c1 2 2 4.18 2 8 0 5.5-4.78 10-10 10z"/><path d="M2 21c0-3 1.85-5.36 5.08-6C9.5 14.52 12 13 13 12"/>'),
    "🌡️": _svg('<path d="M14 4v10.54a4 4 0 1 1-4 0V4a2 2 0 0 1 4 0z"/>'),
    "🏠": _svg('<path d="m3 9 9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><path d="M9 22V12h6v10"/>'),
    "📚": _svg('<path d="M4 19.5v-15A2.5 2.5 0 0 1 6.5 2H20v20H6.5a2.5 2.5 0 0 1 0-5H20"/>'),
    "⚠️": _svg('<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3z"/><path d="M12 9v4"/><path d="M12 17h.01"/>'),
}


def habiller(h):
    return re.sub(r"<h3>(🌍|🤝|📏|🚰|🪴|🌡️|🏠|📚) ", lambda m: "<h3>" + ICONES[m.group(1)], h)


# --- Gabarits (mêmes que app.js) ------------------------------------------------------------------

def ligne(label, valeur):
    return f"<p><strong>{e(label)} :</strong> {e(valeur)}</p>"


def grille(paires):
    items = "".join(f'<div class="info-item"><span class="label">{e(l)}</span><span class="value">{e(v)}</span></div>' for l, v in paires if v)
    return f'<div class="info-grid">{items}</div>'


MENTION_RENFORCE = "<p><em>Appui partiel, validé par vote renforcé.</em></p>"


def vote_renforce(f, champ):
    """Champ sans source de rang A, validé par le Sénat renforcé (règle d'or 1) : la mention est publique."""
    infos = (f.get("sources") or {}).get("informations") or []
    return any(d.get("champ") == champ and d.get("renforce") for s in infos for d in s.get("senat") or [])


def texte_libre(titre, valeur, renforce=False):
    return f"<h3>{titre}</h3><p>{e(valeur)}</p>" + (MENTION_RENFORCE if renforce else "") if valeur else ""


def origine(f):
    o = f.get("origine") or {}
    return f"<h3>🌍 Origine &amp; biotope</h3>{ligne('Région d’origine', o.get('region'))}{ligne('Biotope naturel', o.get('biotope'))}"


def comportement(c, libelle):
    c = c or {}
    return f"<h3>🤝 Comportement &amp; cohabitation</h3>{ligne('Sociabilité', c.get('sociabilite'))}{ligne(libelle, c.get('tailleGroupe'))}{ligne('Cohabitation', c.get('cohabitation'))}"


def contenu(f):
    c = f.get("caracteristiques") or {}
    r = f.get("regne")
    if r == "Plantes":
        eau, p = f.get("parametresEau") or {}, f.get("entretienEtPlantation") or {}
        return (origine(f)
                + f"<h3>📏 Caractéristiques</h3>{grille([('Taille en bac', c.get('tailleAdulte')), ('Vitesse de croissance', c.get('vitesseCroissance')), ('Position dans le bac', c.get('positionBac'))])}{ligne('Mode de croissance', c.get('modeDeCroissance'))}"
                + f"<h3>🚰 Paramètres d'eau &amp; lumière</h3>{grille([('Température', eau.get('temperature')), ('pH', eau.get('pH')), ('Dureté (GH)', eau.get('gh')), ('Dureté carbonatée (KH)', eau.get('kh')), ('Lumière', eau.get('lumiere')), ('CO2', eau.get('co2'))])}"
                + f"<h3>🪴 Entretien &amp; plantation</h3>{ligne('Substrat', p.get('substrat'))}{ligne('Fixation', p.get('fixation'))}{ligne('Taille', p.get('taille'))}"
                + texte_libre("🤝 Compatibilité", f.get("compatibilite")) + texte_libre("🌱 Fertilisation", f.get("fertilisation")) + texte_libre("🌿 Multiplication", f.get("multiplication")))
    if r in ("Reptiles", "Invertébrés", "Amphibiens"):
        t = f.get("parametresTerrarium") or {}
        if r == "Reptiles":
            params = [("Dimensions minimum", t.get("dimensionsTerrariumMin")), ("Température (zone chaude)", t.get("temperatureJourChaud")),
                      ("Température (zone froide)", t.get("temperatureJourFroid")), ("Température (nuit)", t.get("temperatureNuit")),
                      ("Hygrométrie", t.get("hygrometrie")), ("Besoin en UVB", t.get("uvb"))]
        elif r == "Invertébrés":
            params = [("Dimensions minimum", t.get("dimensionsTerrariumMin")), ("Température", t.get("temperature")), ("Hygrométrie", t.get("hygrometrie")), ("Lumière", t.get("lumiere"))]
        else:
            params = [("Dimensions minimum", t.get("dimensionsTerrariumMin")), ("Température", t.get("temperature")), ("Hygrométrie", t.get("hygrometrie")), ("Besoin en UVB", t.get("uvb"))]
        h = (origine(f)
             + f"<h3>📏 Caractéristiques</h3>{grille([('Taille adulte', c.get('tailleAdulte')), ('Espérance de vie', c.get('esperanceDeVie')), ('Activité', c.get('activite'))])}{ligne('Dimorphisme sexuel', c.get('dimorphismeSexuel'))}"
             + f"<h3>🌡️ Paramètres du terrarium</h3>{grille(params)}{ligne('Substrat', t.get('substrat'))}")
        if r == "Amphibiens":
            eau = f.get("parametresEau") or {}
            h += f"<h3>🚰 Paramètres de l'eau</h3>{grille([('Part aquatique', eau.get('partAquatique')), ('Température de l’eau', eau.get('temperature')), ('pH', eau.get('pH')), ('Qualité de l’eau', eau.get('qualite'))])}"
        return (h + comportement(f.get("comportement"), "Taille du groupe")
                + texte_libre("🌿 Aménagement du terrarium", f.get("amenagement")) + texte_libre("🦗 Alimentation", f.get("alimentation"), vote_renforce(f, "alimentation")) + texte_libre("🥚 Reproduction", f.get("reproduction")))
    if r in ("Mammifères", "Oiseaux"):
        hab = f.get("parametresHabitat") or {}
        return (origine(f)
                + f"<h3>📏 Caractéristiques</h3>{grille([('Taille adulte', c.get('tailleAdulte')), ('Poids', c.get('poids')), ('Espérance de vie', c.get('esperanceDeVie')), ('Activité', c.get('activite'))])}{ligne('Dimorphisme sexuel', c.get('dimorphismeSexuel'))}"
                + f"<h3>🏠 Logement &amp; environnement</h3>{grille([('Logement minimum', hab.get('logement')), ('Température', hab.get('temperature')), ('Éclairage', hab.get('eclairage'))])}{ligne('Litière / fond', hab.get('substrat'))}{ligne('Équipement', hab.get('equipement'))}"
                + comportement(f.get("comportement"), "Effectif conseillé")
                + texte_libre("🧩 Aménagement &amp; enrichissement", f.get("amenagement")) + texte_libre("🍽️ Alimentation", f.get("alimentation"), vote_renforce(f, "alimentation")) + texte_libre("🥚 Reproduction", f.get("reproduction")))
    eau = f.get("parametresEau") or {}
    return (origine(f)
            + f"<h3>📏 Caractéristiques</h3>{grille([('Taille adulte', c.get('tailleAdulte')), ('Espérance de vie', c.get('esperanceDeVie')), ('Zone de nage', c.get('zoneDeNage'))])}{ligne('Dimorphisme sexuel', c.get('dimorphismeSexuel'))}"
            + f"<h3>🚰 Paramètres d'eau</h3>{grille([('Volume minimum', eau.get('volumeMinimum')), ('Dimensions du bac', eau.get('dimensionsBacMin')), ('Température', eau.get('temperature')), ('pH', eau.get('pH')), ('Dureté (GH)', eau.get('gh')), ('Dureté carbonatée (KH)', eau.get('kh'))])}"
            + comportement(f.get("comportement"), "Taille du groupe")
            + texte_libre("🌿 Aménagement du bac", f.get("amenagement")) + texte_libre("🍃 Alimentation", f.get("alimentation"), vote_renforce(f, "alimentation")) + texte_libre("🐣 Reproduction", f.get("reproduction")))


def legalite(f):
    l = f.get("legalite")
    if not l:
        return ""
    lien = lambda s: f' <a href="{e(s["lien"])}" target="_blank" rel="noopener noreferrer">{e(s.get("nom"))}</a>' if s and s.get("lien") else ""  # noqa: E731
    restr = "".join(f'<li class="legal-interdit"><strong>{e(r.get("pays"))} :</strong> {("interdits — " + e(", ".join(r.get("interdit") or [])) + ". ") if r.get("interdit") else ""}{e(r.get("precision"))}{lien(r.get("source"))}</li>'
                    for r in l.get("restrictions") or [])
    return (f'<div class="legalite" role="note"><h2 class="legalite-titre">⚖️ Statut légal en Europe</h2><ul>{restr}'
            f'<li class="legal-ok"><strong>Légal :</strong> {e(l.get("ailleurs"))}</li><li class="legal-capture"><strong>Capture :</strong> {e(l.get("capture"))}</li></ul>'
            f'<p class="legalite-avert">{e(l.get("avertissement"))}</p></div>')


def uicn(f):
    s = f.get("statutUICN")
    if not s:
        return ""
    return (f'<p class="statut-uicn uicn-{e(s["code"].lower())}"><strong>Statut UICN dans la nature :</strong> {e(s["libelle"])} ({e(s["code"])}) '
            f'<a href="{e(s["lien"])}" target="_blank" rel="noopener noreferrer">Liste rouge UICN</a></p>')


def image(chemin, alt, priorite=False):
    jpg = "../" + urllib.parse.quote(chemin)
    avif = jpg[:-4] + ".avif"
    extra = ' fetchpriority="high"' if priorite else ''
    return f'<picture><source srcset="{e(avif)}" type="image/avif"><img src="{e(jpg)}" alt="{e(alt)}"{extra} decoding="async"></picture>'


def photo_secondaire(bloc, classe):
    if not bloc:
        return ""
    return (f'<div class="photo-bloc {classe}">{image(bloc["image"], bloc.get("alt") or bloc.get("legende"))}'
            f'<p class="photo-legende">{e(bloc.get("legende"))}</p><p class="photo-credit">{e(bloc.get("auteur"))}{", " + e(bloc["licence"]) if bloc.get("licence") else ""}</p></div>')


def sources(f):
    s = f.get("sources") or {}
    sec = f.get("photosSecondaires") or {}
    lien = lambda l: f' — <a href="{e(l)}" target="_blank" rel="noopener noreferrer">{e(l)}</a>' if l else ""  # noqa: E731
    photos = [("Photo principale", s.get("photo"))] + [("Photo : " + (sec[c].get("legende") or ""), sec[c]) for c in ("gauche", "droite") if sec.get(c)]
    items = "".join(f'<li><span class="tag-source">{e(t)}</span>{e(p.get("auteur"))}{", licence " + e(p["licence"]) if p.get("licence") else ""}{lien(p.get("lien"))}</li>' for t, p in photos if p)
    items += "".join(f'<li><span class="tag-source">Info</span>{e(i.get("nomSite"))}{lien(i.get("lien"))}</li>' for i in s.get("informations") or [])
    return f'<div class="sources-box"><h3>📚 Sources</h3><ul class="sources-list">{items}</ul></div>' if items else ""


def description(f, n=158):
    t = re.sub(r"\s+", " ", f.get("accroche") or f"{f.get('nom')} ({f.get('nomScientifique')}) : origine, maintenance, alimentation et reproduction.").strip()
    if len(t) <= n:
        return t
    coupe = t[:n].rsplit(" ", 1)[0].rstrip(",;:")
    return coupe + "…"


def nom_court(f):
    return (f.get("nomScientifique") or "").split("(")[0].strip()


def titre(f):
    genre = "fiche de culture" if f.get("regne") == "Plantes" else "fiche d'élevage"
    return f"{f.get('nom')} ({nom_court(f)}) : {genre} — Nacpedia"


# --- Pages ----------------------------------------------------------------------------------------

def tete(titre_page, desc, adresse, image_abs=None, type_og="website", profondeur="", json_ld=None):
    img = f'<meta property="og:image" content="{e(image_abs)}">\n<meta name="twitter:card" content="summary_large_image">' if image_abs else '<meta name="twitter:card" content="summary">'
    ld = ""
    if json_ld:
        ld_txt = json.dumps(json_ld, ensure_ascii=False).replace("</", "<\\/")
        ld = '\n<script type="application/ld+json">' + ld_txt + "</script>"
    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta name="color-scheme" content="light dark">
<title>{e(titre_page)}</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{e(adresse)}">
<meta property="og:site_name" content="Nacpedia">
<meta property="og:locale" content="fr_FR">
<meta property="og:type" content="{type_og}">
<meta property="og:title" content="{e(titre_page)}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{e(adresse)}">
{img}
<link rel="preload" href="{profondeur}polices/inter-latin.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="{profondeur}polices/newsreader-latin.woff2" as="font" type="font/woff2" crossorigin>
<script src="{profondeur}transition.js"></script>
<script src="{profondeur}theme.js"></script>
<link rel="stylesheet" href="{profondeur}style.css?v=verif4">
<link rel="stylesheet" href="{profondeur}habillage-wiki.css">
<link rel="icon" type="image/png" sizes="32x32" href="{profondeur}pwa/favicon-32.png">
<link rel="apple-touch-icon" href="{profondeur}pwa/apple-touch-icon.png">
<meta name="theme-color" content="#3f5f4a">
<style>picture{{display:contents}} .fiche-page-nav{{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-bottom:18px}} .fiche-maj{{color:var(--color-text-muted,#5e564a);font-size:.85rem;margin-top:24px}} .liste-fiches{{columns:3 260px;column-gap:32px;padding-left:18px}} .liste-fiches li{{break-inside:avoid;margin:3px 0}} .liste-fiches em{{color:var(--color-text-muted,#5e564a)}}</style>{ld}
</head>"""


def page_fiche(f, fichier):
    wiki, nom_wiki, theme = WIKIS[fichier]
    s = slug(f["nomScientifique"])
    adresse = f"{ADRESSE}fiches/{s}.html"
    desc = description(f)
    image_abs = ADRESSE + urllib.parse.quote(f["image"]) if f.get("image") else None
    sec = f.get("photosSecondaires") or {}
    credit = (f.get("sources") or {}).get("photo") or {}
    ld = {"@context": "https://schema.org", "@type": "Article", "headline": titre(f)[:110], "description": desc, "inLanguage": "fr",
          "image": image_abs, "url": adresse, "about": {"@type": "Taxon", "name": nom_court(f), "alternateName": f.get("nom")},
          "isPartOf": {"@type": "WebSite", "name": "Nacpedia", "url": ADRESSE}}
    if f.get("miseAJour"):
        ld["dateModified"] = f["miseAJour"]
    alerte = f'<p class="alerte-ue" role="alert">{ICONES["⚠️"]}<span><strong>Statut légal — Union européenne :</strong> {e(f["alerteUE"])}</span></p>' if f.get("alerteUE") else ""
    beta = '<span class="badge-beta badge-beta-fiche" title="Fiche en version bêta">Bêta</span> ' if f.get("acces") == "beta" else ""
    niveau = e(f.get("niveauDifficulte"))
    maj = f'<p class="fiche-maj">Mise à jour : <time datetime="{e(f["miseAJour"])}">{e(f["miseAJour"])}</time>{" · rédigée par le conseil d’IA" if f.get("redigePar") == "conseil-ia" else ""}</p>' if f.get("miseAJour") else ""
    q = html.escape(nom_court(f), quote=True).replace(" ", "+")
    corps = habiller(f"""
<body data-theme="{theme}" class="page-fiche">
<div id="vue-detail" style="display:block">
  <nav class="fiche-page-nav" aria-label="Navigation">
    <a id="btn-retour" href="../{wiki}?q={q}">← {e(nom_wiki)}</a>
    <a href="index.html">Toutes les fiches</a>
    <a href="../index.html">Portail Nacpedia</a>
  </nav>
  <article id="poisson-detail-content">
    <div class="fiche-entete">
      {alerte}
      {legalite(f)}
      {uicn(f)}
      {beta}<span class="badge badge-{niveau}">{niveau}</span>
      <h1>{e(f.get("nom"))}</h1>
      <p class="nom-sci-detail">{e(f.get("nomScientifique"))} — {e(f.get("famille"))}</p>
      {f'<p class="fiche-accroche">{e(f["accroche"])}</p>' if f.get("accroche") else ""}
    </div>
    <div class="fiche-galerie">
      {photo_secondaire(sec.get("gauche"), "photo-gauche")}
      <div class="photo-bloc photo-principale">{image(f["image"], credit.get("alt") or f.get("nom"), priorite=True)}</div>
      {photo_secondaire(sec.get("droite"), "photo-droite")}
    </div>
    <div class="fiche-contenu">
      {contenu(f)}
      {sources(f)}
      {maj}
      <p class="fiche-maj">Les informations de cette fiche viennent des sources écrites par des humains citées ci-dessus ; des agents IA les recoupent et les mettent en forme, des programmes sans IA les contrôlent (<a href="../fonctionnement.html">comment ça marche</a>). Pour la santé d’un animal, consultez un vétérinaire NAC.</p>
    </div>
  </article>
</div>
</body>
</html>
""")
    return s, tete(titre(f), desc, adresse, image_abs, "article", "../", ld) + corps


def page_index(par_wiki):
    adresse = f"{ADRESSE}fiches/"
    total = sum(len(v) for v in par_wiki.values())
    blocs = []
    for (wiki, nom_wiki), liste in par_wiki.items():
        items = "".join(f'<li><a href="{s}.html">{e(f.get("nom"))}</a> <em>{e(nom_court(f))}</em></li>'
                        for s, f in sorted(liste, key=lambda x: str(x[1].get("nom")).lower()))
        blocs.append(f'<h2><a href="../{wiki}">{e(nom_wiki)}</a> <small>({len(liste)} fiches)</small></h2><ul class="liste-fiches">{items}</ul>')
    desc = f"Les {total} fiches de Nacpedia : poissons, crustacés, plantes d'aquarium, reptiles, amphibiens, insectes, petits mammifères et oiseaux de compagnie."
    corps = f"""
<body data-theme="nacpedia" class="page-fiche">
<div id="vue-detail" style="display:block">
  <nav class="fiche-page-nav" aria-label="Navigation"><a id="btn-retour" href="../index.html">← Portail Nacpedia</a></nav>
  <header class="fiche-entete"><h1>Toutes les fiches</h1><p class="fiche-accroche">{e(desc)}</p></header>
  {''.join(blocs)}
</div>
</body>
</html>
"""
    return tete("Toutes les fiches — Nacpedia", desc, adresse, None, "website", "../") + corps


def journal(public, versions, charte):
    """Écrit versions et charte dans journal.html (le JavaScript les réaffiche à l'identique)."""
    p = public / "journal.html"
    t = p.read_text(encoding="utf-8")
    mois = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]

    def date_fr(d):
        try:
            x = date.fromisoformat(d)
            return f"{x.day} {mois[x.month - 1]} {x.year}"
        except (TypeError, ValueError):
            return e(d)
    v = "".join(f'<article class="version"><h3>Version {e(r["version"])} <time datetime="{e(r.get("date"))}">{date_fr(r.get("date"))}</time></h3><ul>{"".join(f"<li>{e(i)}</li>" for i in r["items"])}</ul></article>'
                for r in versions) or '<p class="vide">Aucune version publiée pour l\'instant.</p>'
    c = "".join(f'<article class="version"><h3>{e(x.get("regle"))} <time datetime="{e(x.get("date"))}">{date_fr(x.get("date"))} · version {e(x.get("version"))}</time></h3>'
                f'<p class="avant"><strong>Avant :</strong> {e(x.get("avant"))}</p><p class="avant"><strong>Après :</strong> {e(x.get("apres"))}</p>'
                f'<p class="avant"><strong>Vote :</strong> {e(x.get("vote"))} · <strong>Raison :</strong> {e(x.get("raison"))}</p></article>' for x in charte) \
        or "<p class=\"vide\">Aucune modification de la charte depuis la mise en place du gouvernement autonome. Les 12 règles d'or, elles, ne changent jamais.</p>"
    for ident, contenu_html in (("versions", v), ("charte", c)):
        motif = f'<div id="{ident}" aria-labelledby="t-{ident}"><p class="vide">Chargement…</p></div>'
        if motif not in t:
            raise SystemExit(f"journal.html : emplacement #{ident} introuvable")
        t = t.replace(motif, f'<div id="{ident}" aria-labelledby="t-{ident}">{contenu_html}</div>')
    p.write_text(t, encoding="utf-8", newline="\n")


def sitemap(public, fiches_pages):
    urls = [(ADRESSE + ("" if p == "index.html" else p.replace("index.html", "")), None) for p in PAGES_SITE]
    urls += [(f"{ADRESSE}fiches/{s}.html", f.get("miseAJour")) for s, f in fiches_pages]
    lignes = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for u, maj in urls:
        lignes.append(f"  <url><loc>{e(u)}</loc>{f'<lastmod>{e(maj)}</lastmod>' if maj else ''}</url>")
    lignes.append("</urlset>")
    (public / "sitemap.xml").write_text("\n".join(lignes) + "\n", encoding="utf-8", newline="\n")
    return len(urls)


def fonctionnement_texte(public):
    """L'organigramme de fonctionnement.html est dessiné par le JavaScript : les robots d'indexation ne voyaient que
    l'introduction (2026-12-13). On écrit dans la page une version texte de chaque agent, tirée des mêmes données."""
    page = public / "fonctionnement.html"
    if not page.exists():
        return 0
    h = page.read_text(encoding="utf-8")
    donnees = public / "conseil.js"  # les sièges sont dans conseil.js depuis le 2026-12-13 (partagé avec bilan-nuit.html)
    source = donnees.read_text(encoding="utf-8") if donnees.exists() else h
    agents = []
    for bloc in re.findall(r"\{id:'[^\n]*?\}", source):
        champs = dict(re.findall(r"(\w+):'((?:[^'\\]|\\.)*)'", bloc))
        if champs.get("nom") and champs.get("role"):
            agents.append({k: v.replace("\\'", "'") for k, v in champs.items()})
    if not agents or "</main>" not in h:
        return 0
    items = "".join(f"<li><strong>{html.escape(a['nom'])}</strong> — {html.escape(a.get('fn', ''))} : {html.escape(a['role'])}"
                    + (f" <em>{html.escape(a['mythe'])}</em>" if a.get("mythe") else "") + "</li>" for a in agents)
    bloc = ('<section class="agents-texte" aria-labelledby="t-agents-texte"><h2 id="t-agents-texte">Les agents, en texte</h2>'
            f'<details><summary>Voir le rôle de chacun des {len(agents)} sièges</summary><ul>{items}</ul></details></section>\n')
    page.write_text(h.replace("</main>", bloc + "</main>", 1), encoding="utf-8", newline="\n")
    return len(agents)


STYLE_LIENS = ('<style>.liens-texte{max-width:960px;margin:32px auto 90px;padding:0 18px 0 70px;font-size:.9rem;color:var(--doux,#555)}'
               '.liens-texte summary{cursor:pointer}.liens-texte ul{columns:2 220px;padding-left:18px}</style>')


def liens_texte(public, par_wiki):
    """Portail et wikis : leurs listes sont dessinées par le JavaScript. Pour les robots d'indexation (et les visiteurs
    sans JavaScript), on ajoute en bas de page une liste de liens en texte vers chaque fiche (2026-12-13)."""
    def inserer(nom, bloc):
        page = public / nom
        if page.exists() and "</body>" in (h := page.read_text(encoding="utf-8")):
            page.write_text(h.replace("</body>", STYLE_LIENS + bloc + "</body>", 1), encoding="utf-8", newline="\n")
    for (wiki, nom_wiki), liste in par_wiki.items():
        items = "".join(f'<li><a href="fiches/{s}.html">{html.escape(nom_court(f))}</a></li>'
                        for s, f in sorted(liste, key=lambda x: nom_court(x[1]).lower()))
        inserer(wiki, f'<section class="liens-texte"><details><summary>Toutes les fiches du {html.escape(nom_wiki)} en liste '
                      f'({len(liste)})</summary><ul>{items}</ul></details></section>')
    wikis = sorted({(w, n, len(l)) for (w, n), l in par_wiki.items()})
    items = "".join(f'<li><a href="{w}">{html.escape(n)}</a> : {k} fiches</li>' for w, n, k in wikis)
    inserer("index.html", '<section class="liens-texte"><details><summary>Plan du site</summary><p>Nacpedia est une '
            'encyclopédie gratuite des nouveaux animaux de compagnie et des plantes d\'aquarium et de terrarium : chaque '
            'fiche cite ses sources et sa légalité.</p><ul>' + items + '<li><a href="fiches/index.html">Toutes les fiches</a>'
            '</li><li><a href="fonctionnement.html">Comment ça marche</a></li><li><a href="bilan-nuit.html">Le travail des IA</a></li><li><a href="journal.html">'
            'Nouveautés</a></li><li><a href="architecture.html">La carte du site</a></li></ul></details></section>')


def robots(public):
    (public / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {ADRESSE}sitemap.xml\n", encoding="utf-8", newline="\n")


def construire(public, fiches_par_fichier, versions_publiques):
    """fiches_par_fichier : {fichier: [fiches avec adresses de photos versionnées]}."""
    dossier = public / "fiches"
    dossier.mkdir(parents=True, exist_ok=True)
    par_wiki, toutes = {}, []
    for fichier, liste in fiches_par_fichier.items():
        wiki, nom_wiki, _ = WIKIS[fichier]
        for f in liste:
            s, contenu_html = page_fiche(f, fichier)
            if (dossier / f"{s}.html").exists():
                raise SystemExit(f"Deux fiches donnent la même page : fiches/{s}.html")
            (dossier / f"{s}.html").write_text(contenu_html, encoding="utf-8", newline="\n")
            par_wiki.setdefault((wiki, nom_wiki), []).append((s, f))
            toutes.append((s, f))
    (dossier / "index.html").write_text(page_index(par_wiki), encoding="utf-8", newline="\n")
    charte_chemin = public / "journal-charte.json"
    charte = json.loads(charte_chemin.read_text(encoding="utf-8")) if charte_chemin.exists() else []
    journal(public, versions_publiques, charte)
    fonctionnement_texte(public)
    liens_texte(public, par_wiki)
    robots(public)
    n = sitemap(public, toutes)
    return len(toutes), n
