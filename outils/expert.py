"""Programme expert : lit les nuances d'une fiche (caractère, cohabitation, décor, zone, repas, reproduction, sexes, milieu) SANS IA.
1. chaque page est coupée en phrases, puis en propositions (« paisible, MAIS territorial en période de frai ») ;
2. un dictionnaire anglais + français reconnaît des IDÉES (clés), pas des mots : la même clé quelle que soit la langue ;
3. négation, exception et certitude sont lues à part ;
4. la fiche est écrite en français par phrases modèles ; chaque idée garde la phrase exacte et son adresse.
Une phrase du sujet dont aucune idée n'est reconnue va dans « pas compris » : elle sert à trouver la règle qui manque."""
import json
import re
from pathlib import Path

I = re.I
ABREV = re.compile(r"\b(?:e\.g|i\.e|approx|spp|sp|cf|var|env|max|min|ca|[A-Z])\.$")


def phrases(t):
    sortie, debut = [], 0
    for m in re.finditer(r"(?<=[.!?])\s+(?=[A-ZÀÉÈÊÎÔÇ«\"(])|\n+", t):
        if m[0].strip(" ") and "\n" not in m[0] or ABREV.search(t[debut:m.start()][-8:]) and "\n" not in m[0]:
            continue
        s = t[debut:m.start()].strip(); debut = m.end()
        if s: sortie.append(s)
    if t[debut:].strip(): sortie.append(t[debut:].strip())
    return sortie


COUPE = re.compile(r"\s*(?:;|,?\s+\b(?:but|however|although|though|whereas|while|yet|mais|cependant|toutefois|tandis que|alors que|bien que|sauf|except)\b)\s*", I)
NON = re.compile(r"\b(?:non|not|never|avoid|avoided|unsuitable|isn't|don't|doesn't|won't|shouldn't|cannot|without|nor|no need|unwise|poor choice|risky|éviter|évitez|évitera|déconseillé\w*|jamais|sans|pas|ni|incompatibles?|instead of|rather than|au lieu)\b", I)
PEUT = re.compile(r"\b(?:may|might|can|could|sometimes|occasionally|somewhat|peut|peuvent|parfois|pourrait)\b", I)
FRAI = re.compile(r"\b(?:spawn\w*|breed\w*|fry|eggs?|courtship|brood\w*|hatch\w*|rais(?:e|ing)|frai|pontes?|pondre|reproduct\w*|alevins?|œufs?|couvaison|parade)\b", I)
BAC = re.compile(r"\b(?:tanks?|aquari\w+|set-?ups?|d[eé]cor\w*|substrate|filtration|filter\w*|lighting|provid\w+|add(?:ed|ing|ition\w*)?|furnish\w*|natural feel|handfuls?|arrangement|choice|bacs?|cuve|prévoir|prévoyez|aménag\w*|éclairage|maintenance|mainten\w+)\b", I)
NATURE = re.compile(r"\b(?:inhabit\w*|occurs?|found in|native|rivers?|streams?|tributar\w+|habitats?|wild|nature|naturel\w*|biotope|fréquente|rivières?|ruisseaux?|cours d'eau|vit dans)\b", I)

# idée -> (motif, texte français)
DECOR = {
    "sol sombre": (r"dark(?:er|-colou?red)?\s+(?:substrates?|gravel|sand|base|bottom)|(?:substrat|sol|sable|gravier)\s+(?:sombre|foncé|noir)", "un sol sombre"),
    "sable": (r"(?:fine|soft|smooth)[\w\s,-]{0,18}\bsand|sand(?:y)? substrate|substrate of (?:fine |soft |smooth |river )*sand|sable\b|(?:sol|substrat) sableux", "un sol de sable"),
    "plantes": (r"(?:heavily|densely|well|thickly)[- ]?planted|dense(?:ly)?[\w\s]{0,14}(?:plant\w*|vegetation)|plant(?:ing|s)?[\w\s]{0,30}(?:densely|thickets?)|(?:densément|richement|bien|très|abondamment)\s+planté\w*|(?:végétation|plantation)s?\s+(?:dense|abondante|touffue)s?|plantes denses", "de nombreuses plantes"),
    "plantes flottantes": (r"floating\s+(?:plants?|vegetation|cover)|surface (?:cover|vegetation)|(?:plantes|végétation)\s+flottantes?", "des plantes flottantes"),
    "racines": (r"drift ?wood|bog ?wood|\bwood(?:en)?\b|(?:tree )?roots|branches|racines?|bois flotté|\bbois\b", "des racines ou des branches"),
    "roches": (r"\brocks?\b|rock ?work|rocky|boulders|\bstones\b|roches?|rochers?|rocailles?|pierres?|empilements?", "des roches"),
    "cachettes": (r"\bcaves?\b|hiding[- ](?:places?|spots?)|\bretreats?\b|shelters?|hideaways?|crevices|refuges?|cachettes?|grottes?|abris?\b|anfractuosités", "des cachettes"),
    "feuilles mortes": (r"leaf[- ]litter|(?:dried|dead|almond|fallen)[\w\s]{0,12}leaves|feuilles (?:mortes|sèches|de catappa|de badamier)|litière de feuilles", "des feuilles mortes"),
    "lumière douce": (r"\bdim(?:ly|mer)?\b|subdued|(?:low|gentle|diffuse)[- ]light\w*|not? (?:too )?bright|(?:lumière|éclairage|luminosité)[\w\s]{0,10}(?:tamisée?|douce?|doux|faible|modérée?|réduite?)", "un éclairage doux"),
    "courant faible": (r"(?:gentle|slow|little|minimal|low|weak|sluggish)[\w\s-]{0,22}(?:filtration|flow|current|movement|filter)|air[- ](?:powered|driven)|sponge filter|(?:courant|filtration|brassage)[\w\s]{0,8}(?:faible|doux|douce|léger|légère|modérée?)|faible courant|peu de courant", "un courant faible"),
    "eau brassée": (r"(?:strong|brisk|good|high|moderate|fast)[\w\s-]{0,22}(?:flow|current|water movement|oxygen\w*)|(?:well|highly)[- ]oxygenated|(?:courant|brassage)[\w\s]{0,6}(?:fort|soutenu|puissant)|bien oxygénée|fortement oxygénée", "une eau brassée et bien oxygénée"),
    "couvercle": (r"(?:tight|well|securely|close)[- ]?(?:ly[- ])?fitt\w+[\w\s]{0,10}(?:cover|lid|hood)|\bjump\w*|\bcouvercle|\bcouvert\b|bien fermé|\bsaute\w*", "un couvercle bien fermé, car il peut sauter"),
    "espace de nage": (r"open[\w\s-]{0,12}(?:space|areas?|swimming|water)|swimming (?:space|room)|room to swim|(?:espaces?|zones?)[\w\s]{0,8}(?:libres?|dégagée?s?|de nage)|nage libre", "un espace libre pour nager"),
}
CIBLES = {
    "agressifs": (r"\baggressive|agressi(?:f|ve)s?", "les espèces agressives"),
    "vifs": (r"vigorous|boisterous|hyperactive|very active|more active|fast[- ]moving|energetic|remuants?|turbulents?|trop vi(?:fs|ves)|vifs|agités", "les espèces très vives"),
    "grands": (r"any(?:thing|one) (?:much |very |a lot |significantly )*(?:larger?|bigger|big)\b|(?:much |very )?larger?\b(?:[\s,-]+\w+)?[\s,-]+(?:fish(?:es)?|species|tank ?mates|cichlids)|grand(?:e)?s (?:poissons|espèces)|plus gros|gros poissons", "les poissons beaucoup plus grands"),
    "petits": (r"(?:much |very )?small(?:er)?\b(?:[\s,-]+\w+)?[\s,-]+(?:fish(?:es)?|species|tank ?mates)|petits poissons|petites espèces", "les très petits poissons"),
    "crevettes": (r"\bshrimps?\b(?! (?:nauplii|pellets))|invertebrates|crevettes?|invertébrés", "les crevettes"),
    "longues nageoires": (r"long[- ]finned|trailing fins|slow[- ]moving (?:fish|species|tank ?mates)|(?:longues nageoires|voiles)|poissons lents", "les poissons lents ou à longues nageoires"),
    "timides": (r"\b(?:timid|shy|delicate) (?:species|fish|tank ?mates)|(?:espèces|poissons) (?:timides|craintifs|craintives)", "les espèces timides"),
    "territoriaux": (r"territorial (?:species|fish|tank ?mates)|espèces territoriales|poissons territoriaux", "les espèces territoriales"),
}
AMIS = {
    "tétras": (r"\btetras?\b|small(?:er)? characins|tétras?", "des tétras"), "rasboras": (r"rasboras?", "des rasboras"), "danios": (r"\bdanios?\b", "des danios"),
    "barbus": (r"\bbarbs?\b|barbus", "des barbus paisibles"), "vivipares": (r"livebearers?|(?:poissons )?vivipares", "des poissons vivipares"),
    "arc-en-ciel": (r"rainbow ?fish(?:es)?|arc-en-ciel", "des poissons arc-en-ciel"), "loches": (r"\bloaches|loches?", "des loches"),
    "corydoras": (r"corydora\w*|\bcorys?\b|callichthyid\w*", "des Corydoras"), "petits cichlidés": (r"(?:dwarf|small(?:er)?)[\w\s,-]{0,12}cichlids|(?:petits cichlidés|cichlidés nains)|apistogramma", "de petits cichlidés"),
    "gouramis": (r"gouram[iy]s?|anabantoids?|gouramis?", "des gouramis"), "loricariidés": (r"loricariids?|ancistrus|plecos?|loricaires?|loricariidés", "de petits Loricariidés"),
    "poissons-crayons": (r"pencil ?fish(?:es)?|nannostomus|poissons?-crayons?", "des poissons-crayons"), "poissons-hachettes": (r"hatchet ?fish(?:es)?|poissons?-hachettes?", "des poissons-hachettes"),
}
REPAS = {
    "vivants": (r"\blive\b(?! ?bearer)|\bvivante?s?\b", "vivants"), "surgelés": (r"\bfrozen\b|surgelée?s?|congelée?s?", "surgelés"),
    "secs": (r"\bdried\b|\bdry\b|prepared|\bflakes?\b|pellets?|granul\w+|paillettes?|flocons?|aliments? secs?|nourriture sèche|\bsèches?\b", "secs"),
}
PROIES = {
    "vers de vase": (r"blood ?worms?|chironomid\w*|vers de vase", "vers de vase"), "daphnies": (r"daphni\w+", "daphnies"), "artémias": (r"artemia|brine shrimp|artémias?", "artémias"),
    "végétaux": (r"\bvegetables?\b|spirulina|algae wafers?|blanched|courgettes?|spiruline|légumes?|végétaux", "végétaux (légumes, spiruline)"),
}
MODE = {
    "collés": (r"(?:adhesive|sticky)[^.]{0,20}eggs|eggs[^.]{0,45}(?:attach|adher|stick|stuck|glued|adhesive|sticky)\w*|attach\w*[^.]{0,25}eggs|(?:œufs)[^.]{0,30}(?:collants?|collés|adhésifs)|coller (?:sur|aux?)|collent (?:les|leurs|ses) œufs", "Ovipare : les œufs collants sont fixés sur un support (plante, pierre ou vitre)."),
    "nid de bulles": (r"bubble[- ]?nest\w*|nids? de bulles", "Ovipare : le mâle construit un nid de bulles."),
    "incubation buccale": (r"mouth ?brood\w*|incubat\w+ buccale?", "Ovipare : les œufs ou les alevins sont gardés dans la bouche."),
    "vivipare": (r"\blive ?bear\w*|gives? birth|ovovivipare|\bvivipare", "Vivipare : la femelle donne naissance à des petits déjà formés."),
    "grotte": (r"cave[- ]spawn\w*|spawns? in caves|(?:pond|ponte)[\w\s]{0,20}(?:caché|cavité|grotte)", "Ovipare : la ponte se fait dans une cachette."),
    "substrat": (r"substrate[- ](?:spawn|brood)\w*|open[- ]spawn\w*|pond sur substrat découvert", "Ovipare : les œufs sont pondus sur un support."),
    "dispersion": (r"(?:egg[- ])?scatter\w*|free[- ]spawn\w*|pond en eau libre|dispers\w+ (?:ses|leurs|les) œufs", "Ovipare : les œufs sont dispersés dans l'eau ou parmi les plantes."),
    "plantes": (r"(?:eggs?|spawn\w*)[^.]{0,60}(?:among|amongst|in|on)[^.]{0,20}(?:plants?|vegetation|moss|leaves)|dans la végétation|parmi les plantes", "Ovipare : les œufs sont déposés parmi les plantes."),
}
MILIEU = {
    "eaux lentes": (r"slow(?:er)?[- ](?:moving|flowing)|sluggish|eaux? (?:lentes?|calmes?)|faible courant|courant (?:lent|faible)", "eaux à courant lent"),
    "eaux stagnantes": (r"\bstill\b|stagnant\w*|standing water|eaux? stagnantes?", "eaux stagnantes"), "courant": (r"fast[- ](?:moving|flowing)|rapids|riffles|torrents?|courant (?:rapide|fort)|eaux vives", "eaux à courant rapide"),
    "ruisseaux": (r"\b(?:streams?|creeks?|brooks?|ruisseaux?)\b", "ruisseaux"), "rivières": (r"\b(?:rivers?|rivières?|fleuves?)\b", "rivières"), "lacs": (r"\blakes?\b|\blagoons?\b|\blacs?\b|\blagunes?\b", "lacs"),
    "marais": (r"swamps?|marsh\w*|marécages?|marais", "marécages"), "plaines inondables": (r"flood ?plains?|flooded|plaines? inondables?|zones? inondées?", "zones inondables"),
    "rizières": (r"rice (?:paddies|paddy|fields?)|paddy|rizières?", "rizières"), "fossés": (r"\bditches?|canals?\b|fossés?|canaux", "fossés et canaux"),
    "eaux noires": (r"black ?water|tannins?|eaux? noires?|tanins?", "eaux noires, riches en tanins"), "végétation": (r"(?:vegetation|vegetated|plants?|weedy|végétation|végétalisée?s?)", "végétation dense"),
    "forêt": (r"(?:rain)?forest\w*|forêts?|forestiers?", "zones de forêt"), "saumâtre": (r"brackish|saumâtres?", "eaux parfois légèrement saumâtres"),
}
ZONE = {
    "Fond": r"bottom[- ]?dwell\w*|\bbenthic\b|\bdemersal\b|\bcatfish\b|\bcory\b|on the (?:bottom|substrate|river ?bed)|près du fond|vit (?:au|sur le) fond|au fond (?:de|du)|espèce benthique|poisson de fond|\bloach\b",
    "Surface": r"surface[- ]?dwell\w*|(?:near|at|close to|just below|upper)[\w\s]{0,10}(?:surface\b|water column)|poisson de surface|près de la surface|sous la surface|zone supérieure",
    "Pleine eau": r"\bmid-?water|\bbenthopelagic\b|\bpelagic\b|middle (?:layers?|levels?|of the water)|open water|pleine eau|milieu de (?:la colonne|l'aquarium)|mi-hauteur|zone médiane",
}
CARACTERE = {
    "paisible": (r"\bpeaceful\w*|\bplacid|\bpaisibles?|\bpacifiques?|(?:nature|naturel) calme", "paisible"), "timide": (r"\bshy\b|\btimid\b|skittish|(?:less|more|very|become|remain) nervous\b|\btimides?\b|craintifs?|craintives?|peureu\w+", "timide"),
    "agressif": (r"\b(?:very |highly |extremely )?aggressive\b|belligerent|pugnacious|(?<!peu )(?<!pas )(?<!non )\bagressi(?:f|ve)\b|bagarreu\w+", "agressif"), "territorial": (r"\bterritorial(?!it)\w*|\bterritoriality\b|\bterritoires?\b|territorialité\W*Oui", "territorial"),
    "mordille": (r"fin[- ]nipp\w*|\bnip(?:s|ping)?\b|mordill\w+", "mordille les nageoires"),
}
SEXE = {  # (motif, texte) après « mâle » ou « femelle »
    "plus coloré": (r"more (?:colou?rful|intense\w*|brightly|vivid\w*)|bright(?:er|ly)|colou?red more|plus (?:coloré|vif|vive|brillant)e?s?|couleurs? plus (?:vives?|intenses?|soutenues?)", ("plus coloré", "plus colorée")),
    "plus grand": (r"(?:grow |are |is |much |slightly |a little |somewhat )?(?:larger|bigger)\b|plus (?:grand|gros)(?:e|se)?s?\b(?! nombre)", ("plus grand", "plus grande")),
    "plus petit": (r"\bsmaller\b(?! fin)|plus petite?s?\b", ("plus petit", "plus petite")),
    "plus mince": (r"\bslimmer|more slender|slender|plus (?:mince|élancé|svelte|fin)e?s?\b", ("plus élancé", "plus élancée")),
    "plus rond": (r"rounder|round(?:ed)?[- ]?(?:bell\w+|bod\w+)|deeper[- ]bodied|deeper in the body|heavy[- ]bodied|fuller|plumper|thicker[- ]?(?:bodied|set)|heavier|stockier|(?:ventre|abdomen|corps)[\w\s]{0,16}(?:rond|rebondi|gonflé|arrondi|large)|plus (?:ronde?s?|trapue?s?|rebondie?s?|épaisse?s?|dodue?s?)", ("au ventre plus rond", "au ventre plus rond")),
    "nageoires plus longues": (r"(?:longer|extended|elongated|more pointed|larger|more developed|filamentous)[\w\s,/-]{0,24}(?:fins?|finnage|rays?|dorsal|anal)|fins?[\w\s,]{0,24}(?:longer|extended|elongated|pointed|more developed)|nageoires?[^.]{0,40}(?:plus (?:longues?|développées?|pointues?|grandes?|effilées?)|allongées?)", ("aux nageoires plus développées", "aux nageoires plus développées")),
    "gonopode": (r"gonopod\w*", ("reconnaissable à son gonopode", "")),
}
_mot = lambda x: re.compile(r"(?<!\w)(?:" + x + ")", I)   # jamais au milieu d'un mot (« responSABLE »)
_c = lambda d: {k: (_mot(v[0]), v[1]) if isinstance(v, tuple) else _mot(v) for k, v in d.items()}
DECOR, CIBLES, AMIS, REPAS, PROIES, MODE, MILIEU, ZONE, CARACTERE, SEXE = map(_c, (DECOR, CIBLES, AMIS, REPAS, PROIES, MODE, MILIEU, ZONE, CARACTERE, SEXE))
AVEC = re.compile(r"tank ?mates?|\bwith\b|companions?|communit\w+|\bcohabit\w*|compagn\w+|\bavec\b|communautaire", I)
MANGE = re.compile(r"small enough to|\b(?:will|may|can|might)\b[\w\s]{0,20}\b(?:eat|prey|predate|consume|devour)\b[^.]{0,30}\b(?:small\w*|tiny|shrimps?|fish(?:es)?)\b|mouth[- ]?sized|\bmany[\w\s]{0,25}species will eat them|(?:mange|dévore|avale|consomme|prédat)\w*[^.]{0,40}(?:petits poissons|crevettes)|assez petits? pour", I)
COMMU_OUI = re.compile(r"(?:good|ideal|excellent|great|well[- ]suited|suit\w*|perfect|fine)[^.]{0,40}communit|community (?:fish|tank|aquarium) (?:resident|favou?rite)|(?:idéal|adapté|convient|parfait)[^.]{0,40}communautaire", I)
COMMU_NON = re.compile(r"(?:not|poor|unsuit\w*|isn't)[^.]{0,45}communit|(?:pas|peu|déconseillé)[^.]{0,40}communautaire|species[- ](?:only|specific)|(?:bac|aquarium) spécifique", I)
MANGER = re.compile(r"\b(?:foods?|feed\w*|diet\w*|eat\w*|accept\w*|offer\w*|omnivor\w*|carnivor\w*|nourri\w*|aliment\w*|mange\w*|régime|repas|proies?)\b", I)
OEUFS_MANGES = re.compile(r"(?:adults?|parents?|they|fish)[^.]{0,50}(?:will |may |can |)(?:eat|consume|predate)\w*[^.]{0,20}(?:eggs|fry|spawn)|no (?:further )?parental care|(?:adultes?|parents)[^.]{0,30}(?:mange|dévor|consomm)\w*[^.]{0,20}(?:œufs|alevins)|cannibal\w*", I)
ECLOSION = re.compile(r"hatch\w*[^.\d]{0,45}(\d+)(?:\s*(?:-|–|to|or)\s*(\d+))?\s*(hours|days)|éclo\w+[^.\d]{0,45}(\d+)(?:\s*(?:-|–|à)\s*(\d+))?\s*(heures|jours)", I)


try:
    GENERIQUES = set(json.loads((Path(__file__).resolve().parent / "phrases_generiques.json").read_text(encoding="utf-8")))
except OSError:
    GENERIQUES = set()
_cle = lambda s: re.sub(r"\W+", " ", s.lower()).strip()


def generique(s):
    """Phrase identique sur les pages de plusieurs espèces : elle ne dit rien de celle-ci."""
    return _cle(s) in GENERIQUES


def apprendre_generiques(lots, part=.2):
    """Une phrase présente sur au moins 20 % des pages d'un site est un texte général du site. Une phrase reprise sur quelques
    espèces proches reste un vrai conseil (SeriouslyFish réutilise ses conseils de décor)."""
    vues, total = {}, {}
    for pages in lots:
        for p in pages:
            site = p["url"].split("/")[2]
            if not p.get("texte"): continue
            total[site] = total.get(site, 0) + 1
            for c in {_cle(x) for x in phrases(p["texte"]) if len(x) > 25 and not re.match(r"(?:Mode de repro|Le mâle|La femelle|Les (?:mâles|femelles))", x)}:
                vues[(site, c)] = vues.get((site, c), 0) + 1
    return sorted({c for (site, c), n in vues.items() if n >= max(5, part * total[site])})


def lire(pages):
    """-> (idées [{case, cle, sens, extrait, url, …}], phrases pas comprises)."""
    F, perdues = [], []

    def a(case, cle, s, url, **k):
        F.append(dict(case=case, cle=cle, extrait=re.sub(r"\s+", " ", s).strip(), url=url, **k))

    for p in pages:
        t, u = p.get("texte") or "", p["url"]
        if not t or "aquaristatlas" in u or "animaldiversity" in u or "de.wikipedia" in u:
            continue
        if "fishbase" in u:
            if m := re.search(r"[^\n]*\b(?:benthopelagic|demersal|pelagic)\b[^\n]*", t[:3000]):
                for z, r in ZONE.items():
                    if x := r.search(m[0]): a("zone", z, m[0][max(0, x.start() - 40):x.end() + 40], u); break
            for s in phrases(t[:9000]):
                if len(s) < 500 and FRAI.search(s):
                    for c, (r, _) in MODE.items():
                        x = r.search(s)
                        if x and not NON.search(s[max(0, x.start() - 18):x.start()]): a("reproduction", c, s, u); break
            continue
        soin = "seriouslyfish" in u or "fishipedia" in u
        if m := re.search(r"Temperament\s*\n\s*(territorial|aggressive|semi-aggressive)[^\n]*", t[:900]):
            a("caractere", "territorial" if m[1] == "territorial" else "agressif", m[0], u, quand="", entre="", peut=m[1].startswith("semi"), fort=True)
        if m := re.search(r"Comportement\s*(pacifique|peu agressif|moyennement agressif|très agressif|agressif)", t):
            a("caractere", "paisible" if m[1] in ("pacifique", "peu agressif") else "agressif", t[max(0, m.start() - 12):m.end()], u, quand="", entre="", peut=m[1].startswith("moyen"), fort=True)
        for s in phrases(re.split(r"How the name has changed|Species images|\nReferences|Références", t)[0]):
            if not 14 <= len(s) <= 700:
                continue
            if generique(s): continue
            avant, frai, nature, bac = len(F), bool(FRAI.search(s)), bool(NATURE.search(s)), bool(BAC.search(s))
            props = [x for x in COUPE.split(s) if x and len(x) > 3]
            if soin and re.search(r"(?:aquatic )?plants?\b[^.]{0,30}\b(?:not a feature|are absent|not (?:usually |normally )?found|not (?:necessary|needed|essential|required))|(?:no|without|few) aquatic plants|plantes?[^.]{0,30}(?:absentes?|pas nécessaires?)", s, I): a("decor", "sans plantes", s, u)
            if soin and bac and not frai:
                for c, (r, _) in DECOR.items():
                    for q in props:
                        if (x := r.search(q)) and not (NON.search(q[max(0, x.start() - 28):x.start()]) and c not in ("lumière douce", "courant faible")):
                            if c == "espace de nage" and re.search(r"\b(?:exceptions?|most \w+|spend|genus|some species|certaines espèces|la plupart)\b", s, I): continue
                            if c == "eau brassée" and re.search(r"slow|still|gentle|little|low|not", q[max(0, x.start() - 25):x.end()], I): continue
                            a("decor", c, s, u); break
            if soin and AVEC.search(s) and not frai:
                if COMMU_NON.search(s): a("cohabitation", "communautaire non", s, u)
                elif COMMU_OUI.search(s): a("cohabitation", "communautaire oui", s, u)
                evite = False
                for q in props:
                    evite = bool(NON.search(q)) or bool(re.search(r"\\brisk|vulnerable|intimidat|outcompet", q, I))
                    if evite:
                        for c, (r, _) in CIBLES.items():
                            if r.search(q): a("cohabitation", "éviter " + c, s, u)
                    else:
                        if re.search(r"similar(?:ly)?[- ]?(?:sized|size)|of (?:a )?similar|taille similaire|même taille|gabarit (?:similaire|comparable)", q, I): a("cohabitation", "même taille", s, u)
                        for c, (r, _) in AMIS.items():
                            if r.search(q) and not re.search(r"\brelated\b|\bdiffer|apparenté|\bfamily [A-Z]|famille des|classified|formerly|resembl", s, I) and re.search(r"with|include|such as|like|tank ?mates|companions|choices?|avec|comme", s, I): a("cohabitation", "avec " + c, s, u)
            if soin and MANGE.search(s) and not re.search(r"\b(?:fry|eggs|œufs|alevins)\b", s, I) and not NON.search(s[:max(0, MANGE.search(s).start())][-14:]):
                a("cohabitation", "éviter grands" if re.search(r"be (?:eaten|predated|consumed|seen as)|get eaten|species will eat them|être mangé|servir de (?:proie|repas)", s, I) else "mange petits", s, u, peut=bool(PEUT.search(s)))
            if soin and not re.search(r"chaque espèce|propre territoire|territoire dans le sable|central nervous", s, I):
                evite = re.search(r"\b(?:avoid\w*|omit\w*|éviter|évitez|research your|choos\w+|tank ?mates?)\b", s, I)
                isole = re.search(r"kept (?:singly|alone)|on (?:its|their) own|only a pair|too few|small(?:er)? numbers|insufficient numbers|isolé|trop petit nombre|en sous-nombre", s, I)
                for q in props:
                    for c, (r, _) in CARACTERE.items():
                        x = r.search(q)
                        if not x: continue
                        av, ap = q[:x.start()], q[x.end():]
                        if re.search(r"\bsome\b|from the family|certaines espèces|voisins?|coexist\w*|autres (?:espèces|poissons)|d'ordinaire|compagnons|(?:deux|des|les|other|two) (?:espèces|poissons|species|fish)\b|(?:companion|tank ?mates?) for", av[-60:], I): continue
                        if re.match(r"\W*(?:\w+[\s,]+){0,2}(?:fishes|species are|species\b(?=[^a-z]*$)|tank ?mates|cichlids|companions|anabantoids|characi\w+|cyprinids|tetras|bottom)", ap, I) and (evite or AVEC.search(q) or "groups of" in av.lower()): continue
                        nie = NON.search(av[-42:]) and not re.search(r"only|seulement|less nervous", av[-42:], I)
                        if nie:
                            if c == "agressif": a("caractere", "paisible", s, u, quand="", entre="", peut=False)
                            continue
                        if c in ("agressif", "territorial") and re.search(r"\b(?:peu|less|rarely|rarement)\s*(?:\w+\s*)?$", av, I):
                            if c == "agressif": a("caractere", "paisible", s, u, quand="", entre="", peut=False)
                            continue
                        entre = re.search(r"each other|one another|rival|conspecific|(?:its|their) own (?:kind|species)|congénère|même espèce|between males|entre (?:eux|mâles)|autres mâles|\bmales (?:are|can|may|will|become|do become|frequently)|les mâles", s, I) if c in ("agressif", "territorial") else None
                        frai_ici = re.search(FRAI.pattern + r"|\bnest|\bnids?\b", q, I) if len(props) > 1 else frai or re.search(r"\bnest|\bnids?\b", q, I)
                        a("caractere", c, s, u, quand="isolé" if isole and c in ("agressif", "territorial", "timide") else "frai" if frai_ici else "", entre="mâles" if entre and re.search(r"males|mâles", s, I) else "congénères" if entre else "",
                          peut=bool(PEUT.search(q)) or bool(re.search(r"(?:légèrement|slightly|mildly|a little|somewhat)\s*$", av, I)))
            if soin and MANGER.search(s) and not frai:
                for c, (r, _) in {**REPAS, **PROIES}.items():
                    x = r.search(s)
                    if x and not NON.search(s[max(0, x.start() - 25):x.start()]) and not (nature and not re.search(r"aquari|captiv|accept|offer|bac", s, I)): a("repas", c, s, u)
                if re.search(r"(?:pellets?|tablets?|flakes?|dried|dry|wafers?)[^.]{0,40}\b(?:staple|main|basis)|\b(?:staple|basis)[^.]{0,40}(?:pellets?|tablets?|flakes?|dried|dry)|(?:base|essentiel)[^.]{0,40}(?:granulés|paillettes|pastilles|aliments? secs?)|(?:granulés|paillettes|pastilles)[^.]{0,40}\b(?:base|quotidien)", s, I) and not NON.search(s): a("repas", "base sèche", s, u)
                if re.search(r"\bsinking\b|coulants?|pastilles de fond", s, I): a("repas", "coulants", s, u)
                if re.search(r"(?:refuse|reluctant|difficult|unwilling|rarely accept|only accept)[^.]{0,40}(?:dried|flake|prepared|dry|live)|refuse\w*[^.]{0,30}(?:sec|paillettes|granulés)", s, I): a("repas", "secs difficiles", s, u)
            if frai and not re.search(r"\bhosts?\b|parasit", s, I):
                for c, (r, _) in MODE.items():
                    x = r.search(s)
                    if x and not NON.search(s[max(0, x.start() - 18):x.start()]) and not (c == "vivipare" and re.search(r"with|unlike|tank ?mates", s[:x.start()], I)): a("reproduction", c, s, u); break
                if OEUFS_MANGES.search(s): a("reproduction", "mange ses œufs", s, u)
                if (m := ECLOSION.search(s)): a("reproduction", "éclosion", s, u, v=tuple(x for x in m.groups() if x))
            if re.search(r"\b(?:fe)?males?\b|\bmâles?\b|\bfemelles?\b", s, I) and len(s) < 420:
                qui = None
                if re.search(r"after (?:the event|spawning)|après la ponte", s, I): continue
                for q in re.split(r"[;,]|\b(?:while|whereas|but|and the|and(?= (?:adult |mature )?(?:fe)?males)|tandis que|alors que|et la|et(?= les (?:femelles|mâles)))\b", s, flags=I):
                    m = next((m for m in re.finditer(r"\b(females?|femelles?|males?|mâles?)\b", q, I) if not re.search(r"\b(?:than|que|to|des|du|de la|from|unlike)\b[\w\s]{0,22}$|\b(?:que|than) (?:celles?|ceux|those|the)[\w\s]{0,14}$", q[:m.start()], I)), None)
                    if not m and re.match(r"\s*(?:dont|whose|which|qui)\b", q, I) and (z := re.findall(r"\b(females?|femelles?|males?|mâles?)\b", s[:s.find(q)], I)):
                        qui = "femelle" if z[-1].lower().startswith("fem") else "mâle"   # « …que celui des femelles, dont l'abdomen est rebondi »
                    if m: qui = "femelle" if m[1].lower().startswith("fem") else "mâle"
                    if not qui: continue
                    if not m and re.search(r"\\b(?:both|les deux|sexes)\\b", q, I): qui = None; continue
                    fin = m.end() if m else 0
                    for c, (r, _) in SEXE.items():
                        x = r.search(q, fin)
                        if not x or NON.search(q[fin:x.start()]) or re.search(r"\b(?:than|que)\b", q[fin:x.start()], I): continue
                        if c in ("plus grand", "plus petit") and re.search(r"\b(?:hump|bosse|fins?|eyes?|nageoires?|spots?|mouth|head)\b[\w\s]{0,20}$", q[:x.start()], I): continue
                        if c == "plus grand" and re.search(r"fins?|nageoires?|eyes?|tank|group|number|spot", q[x.start():x.end() + 14], I): continue
                        a("sexes", f"{qui} {c}", s, u)
            if nature and not bac and not frai:
                for c, (r, _) in MILIEU.items():
                    x = r.search(s)
                    if x and not NON.search(s[max(0, x.start() - 14):x.start()]): a("milieu", c, s, u)
            for z, r in ZONE.items():
                x = r.search(s)
                if x and soin and not frai and not AVEC.search(s) and not re.search(r"feed|flake|floating|respir|breath|oxyg|air\b", s, I) and not (z == "Fond" and re.search(r"\b(?:with|avec|loaches)\b", s[max(0, x.start() - 40):x.start()], I)) and not re.search(r"(?:catfish|loach|cory)$", x[0], I): a("zone", z, s, u)
            if soin and len(F) == avant and (bac or AVEC.search(s) or MANGER.search(s) or re.search(r"male|mâle|femelle", s, I)):
                perdues.append({"phrase": s[:300], "url": u})
    return F, perdues


def liste(l):
    l = list(l); return l[0] if len(l) == 1 else ", ".join(l[:-1]) + " et " + l[-1]


maj = lambda s: s[:1].upper() + s[1:]


def raisonner(F, R=None, famille_zone=None):
    """Idées -> cases de la fiche. R = cases chiffrées déjà décidées par fiche_sans_ia (taille, groupe, vie sociale, régime).
    Renvoie {champ: {"texte", "idees"}}. Contradiction entre idées : la plus prudente pour l'animal, sinon rien."""
    R, S = R or {}, {}
    par = lambda c: [x for x in F if x["case"] == c]
    V = lambda c: (R.get(c) or {}).get("v")
    T = V("taille") or 0

    def pose(champ, texte, idees):
        if texte and idees: S[champ] = {"texte": texte, "idees": idees}

    def compter(c):
        d = {}
        for x in par(c): d.setdefault(x["cle"], []).append(x)
        return d
    # Zone : une seule, la mieux appuyée ; FishBase « benthopelagic » ne tranche pas contre une page de soins
    z = compter("zone"); pts = {k: sum(.5 if "fishbase" in x["url"] else 1.5 for x in {y["url"]: y for y in v}.values()) for k, v in z.items()}
    if pts:
        haut = sorted((k for k in pts if pts[k] >= 1), key=pts.get, reverse=True)
        if len(haut) == 1 or len(haut) > 1 and pts[haut[0]] > pts[haut[1]]:
            pose("caracteristiques.zoneDeNage", haut[0], [x for x in z[haut[0]] if "fishbase" not in x["url"]]); S["_zone"] = haut[0]
    if famille_zone: S["_zone"] = famille_zone if "_zone" not in S else S["_zone"]
    # Décor
    d = compter("decor")
    if d.pop("sans plantes", None): d.pop("plantes", None)   # une source dit que l'espèce vit sans plantes : on ne les conseille pas
    if "courant faible" in d and "eau brassée" in d: d.pop("courant faible" if len(d["eau brassée"]) > len(d["courant faible"]) else "eau brassée")
    if d:
        ordre = [c for c in DECOR if c in d and c not in ("couvercle",)][:6]
        t = f"Prévoir {liste([DECOR[c][1] for c in ordre])}." if ordre else ""
        if "couvercle" in d: t = (t + " " if t else "") + "Il faut " + DECOR["couvercle"][1] + "."
        pose("amenagement", t, [x for c in ordre + ["couvercle"] for x in d.get(c, [])[:2]])
    # Caractère : ce qui est vrai tout le temps, puis « mais… » pour chaque condition (frai, isolement, entre mâles, congénères)
    c, idees, base, plus = compter("caractere"), [], [], []
    net = lambda k: [x for x in c.get(k, []) if not x["quand"] and not x["entre"] and not x["peut"]]
    mou = lambda k: [x for x in c.get(k, []) if not x["quand"] and not x["entre"] and x["peut"]]
    cond = lambda k, champ, v: [x for x in c.get(k, []) if x[champ] == v]
    calme, dur = c.get("paisible", []), net("agressif")
    if len({x["extrait"] for x in dur}) >= 2 and len({x["extrait"] for x in dur}) > len({x["extrait"] for x in calme}): base.append("agressif"); idees += dur[:3]; calme = []   # le plus prudent pour les autres poissons
    elif calme and dur: base.append("généralement paisible"); plus.append("il peut se montrer agressif"); idees += calme[:2] + dur[:2]
    elif calme: base.append("paisible"); idees += calme[:2]
    elif len({x["extrait"] for x in dur}) >= 2 or any(x.get("fort") for x in dur): base.append("agressif"); idees += dur[:2]
    if mou("agressif") and not dur: plus.append("il peut se montrer agressif"); idees += mou("agressif")[:1]
    if [x for x in c.get("timide", []) if not x["quand"]]: base.append("timide"); idees += [x for x in c["timide"] if not x["quand"]][:1]
    if net("territorial") or mou("territorial"):
        (plus.append("il peut défendre un territoire") if calme or not net("territorial") else base.append("territorial")); idees += (net("territorial") + mou("territorial"))[:2]
    elif cond("territorial", "quand", "frai") or cond("agressif", "quand", "frai"):
        plus.append("il défend son territoire en période de reproduction"); idees += (cond("territorial", "quand", "frai") + cond("agressif", "quand", "frai"))[:2]
    m = [x for k in ("agressif", "territorial") for x in c.get(k, []) if x["entre"] and not x["quand"]]
    if m: plus.append("les mâles peuvent se disputer entre eux" if any(x["entre"] == "mâles" for x in m) else "il peut être agressif envers sa propre espèce"); idees += m[:1]
    m = [x for k in ("agressif", "timide") for x in cond(k, "quand", "isolé")]
    if m: plus.append("il devient craintif ou agressif s'il est isolé"); idees += m[:1]
    if c.get("mordille"): plus.append("il peut mordiller les nageoires des autres"); idees += c["mordille"][:1]
    vie = {"banc": "vit en banc", "groupe": "vit en groupe", "couple": "vit en couple", "seul": "vit plutôt seul"}.get(V("social"))
    t = maj(liste(base)) if base else ""
    if vie: t = f"{t} ; il {vie}" if t else f"Il {vie}"
    if t: pose("comportement.sociabilite", t + ("" if not plus else ", mais " + liste(plus)) + ".", idees or [{"social": 1}])
    # Cohabitation
    h = compter("cohabitation"); morceaux, idees = [], []
    if "communautaire non" in h: morceaux.append("Peu adapté à un aquarium communautaire classique."); idees += h["communautaire non"][:2]
    elif "communautaire oui" in h and "agressif" not in base: morceaux.append("Convient à un aquarium communautaire paisible."); idees += h["communautaire oui"][:2]
    amis = [k for k in h if k.startswith("avec ")]
    if amis and "communautaire non" not in h: morceaux.append(f"Possible avec {liste([AMIS[k[5:]][1] for k in amis[:5]])}."); idees += [h[k][0] for k in amis[:5]]
    if "même taille" in h: morceaux.append("Choisir des poissons de taille proche."); idees += h["même taille"][:1]
    ev = [k for k in h if k.startswith("éviter ")]
    if ev: morceaux.append(f"Éviter {liste([CIBLES[k[7:]][1] for k in ev])}."); idees += [h[k][0] for k in ev]
    if "mange petits" in h and T > 4.5: morceaux.append("Il peut manger les animaux assez petits pour sa bouche."); idees += h["mange petits"][:1]
    pose("comportement.cohabitation", " ".join(morceaux), idees)
    # Repas
    r = compter("repas"); reg = V("regime"); t, idees = [], []
    if reg: t.append({"omnivore": "Omnivore : proies animales et végétaux." if "végétaux" in r else "Omnivore.", "carnivore": "Carnivore : petites proies animales.", "herbivore": "Herbivore : surtout des algues et des végétaux."}[reg])
    formes = [k for k in REPAS if k in r]
    if "base sèche" in r and "secs difficiles" not in r:  # « granulés coulants en base, vivant en complément »
        t.append("Base : aliments secs" + (" qui coulent au fond" if "coulants" in r else "") + "."); idees += r["base sèche"][:1] + r.get("coulants", [])[:1]
        autres = [k for k in formes if k != "secs"]
        if autres: t.append(f"À compléter avec des aliments {liste([REPAS[k][1] for k in autres])}."); idees += [r[k][0] for k in autres]
    elif formes and "secs difficiles" not in r: t.append(f"Il accepte des aliments {liste([REPAS[k][1] for k in formes])}."); idees += [r[k][0] for k in formes]
    if "secs difficiles" in r: t.append("Il refuse souvent les aliments secs : prévoir du vivant ou du surgelé."); idees += r["secs difficiles"][:1]
    pr = [k for k in PROIES if k in r and not (k == "végétaux" and reg == "carnivore")]
    if pr: t.append(f"Exemples : {liste([PROIES[k][1] for k in pr])}."); idees += [r[k][0] for k in pr]
    if reg: S["alimentation"] = {"texte": " ".join(t), "idees": idees}
    # Reproduction : un seul mode, celui que le plus de sources donnent
    r = compter("reproduction")
    poids = lambda k: (sum(.5 if all(y["extrait"].startswith("Mode de reproduction") for y in r[k] if y["url"] == u) else 1 for u in {x["url"] for x in r[k]}), k == "collés", len(r[k]))
    if "collés" in r and "incubation buccale" not in r and not {"nid de bulles", "grotte", "vivipare", "substrat"} & set(r): r["collés"] += r.pop("plantes", [])
    modes = sorted((k for k in r if k in MODE), key=poids, reverse=True)
    if "incubation buccale" in modes and len(modes) > 1 and len({x["url"] for x in r["incubation buccale"]}) < 2: modes = []
    if modes:
        t, idees = MODE[modes[0]][1], r[modes[0]][:3]
        if "mange ses œufs" in r and modes[0] not in ("incubation buccale",): t += " Les adultes peuvent manger les œufs ou les petits."; idees = idees + r["mange ses œufs"][:1]
        if "éclosion" in r and modes[0] != "vivipare":
            v = r["éclosion"][0]["v"]; u = "heures" if v[-1].lower() in ("hours", "heures") else "jours"
            if (u == "heures" and 10 <= int(v[0]) <= 200) or (u == "jours" and 1 <= int(v[0]) <= 60): t += f" Éclosion en {' à '.join(v[:-1])} {u} environ."; idees = idees + r["éclosion"][:1]
        pose("reproduction", t, idees)
    # Sexes : une contradiction (« mâle plus grand » et « femelle plus grande ») retire les deux
    s = compter("sexes")
    for x, y in (("mâle plus grand", "femelle plus grand"), ("mâle plus grand", "mâle plus petit"), ("femelle plus grand", "femelle plus petit"), ("mâle plus rond", "femelle plus rond"), ("mâle plus mince", "femelle plus mince"), ("mâle plus mince", "mâle plus rond"), ("femelle plus mince", "femelle plus rond"), ("mâle plus coloré", "femelle plus coloré"), ("mâle nageoires plus longues", "femelle nageoires plus longues")):
        if x in s and y in s: s.pop(x); s.pop(y)
    t = [f"{'Le mâle' if q == 'mâle' else 'La femelle'} est {liste(l)}" for q in ("mâle", "femelle") if (l := [SEXE[k[len(q) + 1:]][1][q == "femelle"] for k in s if k.startswith(q + " ") and SEXE[k[len(q) + 1:]][1][q == "femelle"]][:3])]
    if t: pose("caracteristiques.dimorphismeSexuel", " ; ".join([t[0]] + [x[0].lower() + x[1:] for x in t[1:]]) + ".", [v[0] for v in s.values()])
    m = compter("milieu")
    if "courant" in m and {"eaux lentes", "eaux stagnantes"} & set(m): [m.pop(k) for k in (("courant",) if len(m["courant"]) <= len(m.get("eaux lentes", [])) else ("eaux lentes", "eaux stagnantes")) if k in m]
    if m:
        o = [k for k in MILIEU if k in m][:5]; pose("origine.biotope", maj(liste([MILIEU[k][1] for k in o])) + ".", [m[k][0] for k in o])
    return S


def filtres(S, R):
    V = lambda c: (R.get(c) or {}).get("v")
    l = [{"banc": "Banc", "groupe": "Grégaire", "couple": "Couple", "seul": "Solitaire"}.get(V("social"))]
    if "territorial" in (S.get("comportement.sociabilite") or {}).get("texte", "").split(",")[0].lower(): l.append("Territorial")
    l += [S.get("_zone"), {"omnivore": "Omnivore", "carnivore": "Carnivore", "herbivore": "Herbivore / Algivore"}.get(V("regime"))]
    return [x for x in l if x]
