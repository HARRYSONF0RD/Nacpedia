"""Traitement des images de Nacpedia (appelé par construire.py) : vignettes JPEG, photos et vignettes AVIF.

AVIF : environ 33 % plus léger que le JPEG pour une fidélité équivalente (SSIM 0,988). Les JPEG sont gardés pour les
navigateurs qui ne décodent pas l'AVIF (le site choisit côté navigateur). Un cache (.cache-images/) évite de tout réencoder :
seules les photos nouvelles ou modifiées sont retraitées.
"""
import hashlib
import os
from concurrent.futures import ProcessPoolExecutor
from PIL import Image, ImageOps

QUALITE_PHOTO, QUALITE_VIGNETTE = 70, 62
QUALITE_JPEG = 80
MAX_PHOTO = 1600            # côté long maximal d'une photo AVIF (affichée ≤ 520 px de haut)
VIGNETTE = (600, 900)       # cadre des vignettes des cartes (largeur, hauteur maximales)


def _empreinte(source, reglages):
    """Empreinte du contenu de la photo + réglages : ne dépend pas des dates de fichier
    (sur GitHub Actions, le checkout rend toutes les sources « plus récentes » que le cache)."""
    h = hashlib.sha1(repr(reglages).encode())
    with open(source, 'rb') as f:
        h.update(f.read())
    return h.hexdigest()


def _a_jour(cible, source, empreinte):
    if not os.path.exists(cible):
        return False
    fichier = cible + '.empreinte'
    try:
        with open(fichier, encoding='ascii') as f:
            return f.read().strip() == empreinte
    except OSError:
        # Ancien cache sans empreinte : on se fie à la date une dernière fois, puis on note l'empreinte.
        if os.path.getmtime(cible) >= os.path.getmtime(source):
            with open(fichier, 'w', encoding='ascii') as f:
                f.write(empreinte)
            return True
        return False


def _encoder(tache):
    """(source, cible, boite, format, qualité) : réduit sans jamais agrandir et enregistre dans le cache."""
    source, cible, boite, fmt, qualite = tache
    empreinte = _empreinte(source, (boite, fmt, qualite))
    if _a_jour(cible, source, empreinte):
        return cible
    with Image.open(source) as im:
        im = ImageOps.exif_transpose(im).convert('RGB')
        im.thumbnail(boite, Image.LANCZOS)
        temp = cible + '.tmp'
        if fmt == 'AVIF':
            im.save(temp, 'AVIF', quality=qualite, speed=4)
        else:
            im.save(temp, 'JPEG', quality=qualite, optimize=True)
        os.replace(temp, cible)
    with open(cible + '.empreinte', 'w', encoding='ascii') as f:
        f.write(empreinte)
    return cible


def traiter(dossier_source, cache, photos, principales, portail):
    """Remplit le cache et renvoie les chemins de cache.

    photos / principales : noms de fichiers (x.jpg) des photos de fiches / des photos principales (vignettes) ;
    portail : (noms, côté maximal) des photos réduites du portail.
    Retourne un dict { 'avif-photos' | 'avif-vignettes' | 'vignettes' | 'portail' : dossier de cache }.
    """
    dossiers = {k: os.path.join(cache, k) for k in ('avif-photos', 'avif-vignettes', 'vignettes', 'portail')}
    for d in dossiers.values():
        os.makedirs(d, exist_ok=True)
    src = lambda nom: os.path.join(dossier_source, nom)
    base = lambda nom: os.path.splitext(nom)[0]
    taches = []
    for nom in photos:
        taches.append((src(nom), os.path.join(dossiers['avif-photos'], base(nom) + '.avif'), (MAX_PHOTO, MAX_PHOTO), 'AVIF', QUALITE_PHOTO))
    for nom in principales:
        # vignettes : réduites depuis la photo d'origine (pas depuis un JPEG déjà recompressé)
        taches.append((src(nom), os.path.join(dossiers['vignettes'], nom), VIGNETTE, 'JPEG', QUALITE_JPEG))
        taches.append((src(nom), os.path.join(dossiers['avif-vignettes'], base(nom) + '.avif'), VIGNETTE, 'AVIF', QUALITE_VIGNETTE))
    noms_portail, cote = portail
    for nom in noms_portail:
        taches.append((src(nom), os.path.join(dossiers['portail'], nom), (cote, cote), 'JPEG', QUALITE_JPEG))
    with ProcessPoolExecutor() as ex:
        list(ex.map(_encoder, taches, chunksize=8))
    return dossiers
