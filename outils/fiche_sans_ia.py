"""Fiche de poisson SANS IA : lit les cases rangées de FishBase, Fishipedia et SeriouslyFish, compare, puis écrit par phrases modèles.
Chaque valeur garde la phrase exacte et l'adresse d'où elle vient. Dans le doute : case vide."""
import json, re, sys
N = r"(\d+(?:[.,]\d+)?)"
f = lambda x: float(x.replace(",", "."))
maj = lambda s: s[:1].upper() + s[1:]
g = lambda x: f"{x:g}".replace(".", ",")

def lire(pages):
    """-> [{champ, v, extrait, site, url, cadre}] ; cadre = nature ou aquarium."""
    F = []
    def a(c, v, m, p, site, cadre="aquarium"): F.append(dict(champ=c, v=v, extrait=re.sub(r"\s+", " ", m if isinstance(m, str) else m[0]).strip()[:260], site=site, url=p["url"], cadre=cadre))
    for p in pages:
        t, u = p.get("texte", ""), p["url"]
        if not t: continue
        if "fishbase" in u:
            S = "FishBase"; bloc = t[:t.find("Internet sources")] if "Internet sources" in t else t
            if m := re.search(rf"pH range:\s*{N}\s*-\s*{N}", bloc): a("ph", (f(m[1]), f(m[2])), m, p, S, "nature")
            if m := re.search(rf"dH range:\s*{N}\s*-\s*{N}", bloc): a("gh", (f(m[1]), f(m[2])), m, p, S, "nature")
            if m := re.search(rf"{N}\s*°C\s*-\s*{N}\s*°C", bloc): a("temperature", (f(m[1]), f(m[2])), m, p, S, "nature")
            if m := re.search(rf"Max length\s*:\s*{N}\s*cm\s*(SL|TL)?", bloc): a("taille", f(m[1]), m, p, S)
            if m := re.search(r"(?:[Ff]eeds?\s*(?:mainly |largely |mostly )?on|[Ff]ood consists of|consuming)\s[^.]{3,220}", bloc): a("regime", regime(m[0]), m, p, S)
            if m := re.search(r"\n\s*((?:Asia|Africa|South America|North America|Central America|Europe|Oceania|Eurasia|North and South America)[^\n]*:[^\n]{5,400})", bloc): a("region", m[1].strip(), m[1], p, S)
            if m := re.search(r"in groups of (\d+) or more", bloc): a("groupe", int(m[1]), m, p, S)
            if m := re.search(r"minimum aquarium size (\d+) cm", bloc): a("facade", int(m[1]), m, p, S)
            if m := re.search(rf"live on average {N} years", bloc): a("longevite", (f(m[1]), f(m[1])), m, p, S)
            if m := re.search(rf"max\. reported age:\s*{N}\s*years", bloc): a("longevite", (f(m[1]), f(m[1])), m, p, S)
            if m := re.search(r"([^\n>]*)\n", t.strip()): 
                if x := re.search(r"> (\w+idae)", t[:600]): a("famille", x[1], x[0], p, S)
        elif "fishipedia" in u:
            S = "Fishipedia"; i = t.find("Recommandations générales"); nat, aq = (t[:i], t[i:]) if i > 0 else (t, "")
            for bloc, cadre in ((aq, "aquarium"), (nat, "nature")):
                if m := re.search(rf"Température\s*{N}\s*-\s*{N}\s*°C", bloc): a("temperature", (f(m[1]), f(m[2])), m, p, S, cadre)
                if m := re.search(rf"pH \(acidité\)\s*{N}\s*-\s*{N}", bloc): a("ph", (f(m[1]), f(m[2])), m, p, S, cadre)
                if m := re.search(rf"gh \(dureté\)\s*{N}\s*-\s*{N}", bloc): a("gh", (f(m[1]), f(m[2])), m, p, S, cadre)
            if m := re.search(r"Volume min\s*(\d+) litres", t): a("volume", int(m[1]), m, p, S)
            if m := re.search(r"Population min\s*(\d+)", t): a("groupe", int(m[1]), m, p, S)
            if m := re.search(rf"Taille maximale\s*{N}\s*cm", t): a("taille", f(m[1]), m, p, S)
            if m := re.search(rf"Longévité\s*{N}\s*ans", t): a("longevite", (f(m[1]), f(m[1])), m, p, S)
            if m := re.search(r"régime\s*((?:carnivore|omnivore|herbivore|planctonivore|insectivore)[^\n]*)", t): a("regime", m[1].split()[0], m, p, S)
            if m := re.search(r"Sociabilité\s*([a-zé][^\n]*)", t): a("social", "banc" if "banc" in m[1] else "couple" if "couple" in m[1] else "groupe" if "groupe" in m[1] else "seul" if "solitaire" in m[1] else None, m, p, S)
            if m := re.search(r"Comportement\s*(pacifique|peu agressif|agressif|très agressif|territorial)", t): a("caractere", {"pacifique": "paisible"}.get(m[1], m[1]), m, p, S)
            if m := re.search(r"territorialité\s*Oui", t): a("territorial", True, m, p, S)
            if m := re.search(r"Difficulté d'élevage\s*(très facile|facile|modéré|difficile|très difficile)", t): a("difficulte", {"très facile": "Débutant", "facile": "Débutant", "modéré": "Intermédiaire"}.get(m[1], "Expert"), m, p, S)
            if m := re.search(r"Mode de reproduction\s*(ovipare[^\n]*|vivipare[^\n]*|ovovivipare[^\n]*)", t): a("reproduction", m[1].strip(), m, p, S)
            if m := re.search(r"Différences entre mâles et femelles\s*\n\s*([^\n]{15,260})", t): a("dimorphisme", True, m[1], p, S)
            if (m := re.match(r"\s*([^\n]{4,60})\n\s*-?\s*([A-Z][a-z]+ [a-z]+)\s*\n", t)) and m[1].strip()[0].islower(): a("nom", maj(m[1].strip()), m, p, S)
            if m := re.search(r"Famille \| (\w+idae)", t): a("famille", m[1], m, p, S)
        elif "seriouslyfish" in u:
            S = "SeriouslyFish"
            if m := re.search(rf"(?:^|\n)Temperature\s*:[^\n]*", t):
                l = [x for x in re.finditer(rf"{N}\s*[–-]\s*{N}\s*°C", m[0])]
                if l: a("temperature", (f(l[-1][1]), f(l[-1][2])), l[-1], p, S)      # la dernière plage est le conseil d'aquarium
            if m := re.search(rf"(?:^|\n)pH\s*:\s*{N}\s*[–-]\s*{N}", t): a("ph", (f(m[1]), f(m[2])), m, p, S)
            for m in re.finditer(r"[^.\n]*?(?:group|shoal|school|specimens?)[^.\n]*", t):
                if x := re.search(r"at least\s*(\d+)(?:\s*[–-]\s*\d+)?", m[0]):
                    if 2 <= int(x[1]) <= 20: a("groupe", int(x[1]), m, p, S); break
            for m in re.finditer(r"[^\n]*?(\d+)\s*[∗x×]\s*(\d+)(?:\s*[∗x×]\s*(\d+))?\s*cm[^\n]*", t):
                if re.search(r"base|tank|aquarium", m[0], re.I) and not re.search(r"spawn|breed|fry|rais", m[0], re.I): a("bac", (int(m[1]), int(m[2]), int(m[3]) if m[3] else None), m[0][max(0, m.start(1)-m.start()-90):], p, S); break
            q = t[t.find("Quick facts"):][:700]
            if m := re.search(r"Rated (easy|moderate|hard|difficult|expert)", q): a("difficulte", {"easy": "Débutant", "moderate": "Intermédiaire"}.get(m[1], "Expert"), m, p, S)
            for s in re.split(r"(?<=[.!?])\s+|\n+", t):   # « Omnivorous and easy to feed. » : seulement une phrase qui parle de ce poisson
                if (x := re.search(r"\b(omni|carni|herbi)vorous\b|\b(omni|carni|herbi)vore\b", s, re.I)) and len(s) < 260 and not re.search(r"\b(?:most|other|some|many|not|genus|family|tank ?mates|species that)\b", s[:x.end()], re.I):
                    a("regime", (x[1] or x[2]).lower() + "vore", s, p, S); break
            if m := re.search(r"Social\s*\n\s*([^\n]+)", q): a("social", "banc" if "in a group" in m[1] else "couple" if "pair" in m[1] else "seul" if "alone" in m[1] else None, m, p, S)
            if m := re.search(r"Temperament\s*\n\s*(peaceful|territorial|aggressive|semi-aggressive)", q): a("caractere", {"peaceful": "paisible", "aggressive": "agressif", "semi-aggressive": "peu agressif"}.get(m[1], m[1]), m, p, S)
        elif "wikipedia" in u:
            S = "Wikipédia"
            for r in (rf"(?:length|grow[s]?|reach(?:es)?|size)[^.\d\n]{{0,50}}{N}(?:\s*(?:to|–|-)\s*{N})?\s*(?:cm|centimet)", rf"(?:mesure|taille|atteint|longueur)[^.\d\n]{{0,50}}{N}(?:\s*(?:à|et|-|–)\s*{N})?\s*(?:cm|centim)", rf"(?:Länge|groß|lang|Größe)[^.\d\n]{{0,50}}{N}(?:\s*(?:bis|-|–)\s*{N})?\s*(?:cm|Zentim)"):
                m = next((m for m in re.finditer(r, t) if not re.search(r"aquarium|tank|bac\b|Becken", t[max(0, m.start()-60):m.end()], re.I)), None)
                if m: a("taille", f(m[2] or m[1]), m, p, S); break
            for r in (rf"(?:lifespan|live[sd]?|life expectancy)[^.\d\n]{{0,60}}{N}(?:\s*(?:to|–|-|or)\s*{N})?\s*years", rf"(?:espérance de vie|vi[ts]|vivre|longévité)[^.\d\n]{{0,50}}{N}(?:\s*(?:à|-|–)\s*{N})?\s*ans"):
                if m := re.search(r, t):
                    if c := re.search(rf"captivité[^.\d]{{0,60}}{N}\s*(?:à|et|-)\s*{N}\s*ans|captivity[^.\d]{{0,60}}{N}\s*(?:to|-|–)\s*{N}\s*years", t[m.start():m.end()+160]):
                        z = [x for x in c.groups() if x]; a("longevite", (f(z[0]), f(z[1])), c, p, S)
                    else: a("longevite", (f(m[1]), f(m[2] or m[1])), m, p, S)
                    break
        elif "aquaristatlas" in u:
            # seulement ses données propres (sa taille et ses paramètres d'eau sont recopiés de FishBase)
            S = "Aquarist Atlas"
            if m := re.search(r"Diet: ([^\n]+)", t): a("regime", regime_dit(m[1]), m, p, S)
            if m := re.search(r"groups of (\d+) or more", t): a("groupe", int(m[1]), m, p, S)
    return [x for x in F if x["v"] is not None]

def regime_dit(s):
    """Mot employé par la source en premier ; sinon déduit des aliments. Mots contradictoires (« carnivore-omnivore ») = rien."""
    l = {x.lower() for x in re.findall(r"omnivor|carnivor|insectivor|herbivor|invertivor|algivor", s[:60], re.I)}
    l = {{"insectivor": "carnivor", "invertivor": "carnivor", "algivor": "herbivor"}.get(x, x) for x in l}
    return l.pop() + "e" if len(l) == 1 else None if l else regime(s)

def regime(s):
    a = bool(re.search(r"worm|crustac|insect|zooplank|fish|invertebr|larva|snail|mollus", s, re.I)); v = bool(re.search(r"plant|alga|macrophyt|phyto|fruit|seed|periphyt", s, re.I))
    return "omnivore" if a and v else "carnivore" if a else "herbivore" if v else None

PAYS = dict(zip("South America|North America|Central America|Asia|Africa|Europe|Oceania|Eurasia|Brazil|Peru|Colombia|Venezuela|Ecuador|Bolivia|Paraguay|Uruguay|Argentina|Guyana|French Guiana|Suriname|Panama|Costa Rica|Nicaragua|Honduras|Guatemala|Belize|Mexico|USA|Cuba|Haiti|India|Pakistan|Nepal|Bangladesh|Sri Lanka|Bhutan|Myanmar|Thailand|Laos|Cambodia|Viet Nam|Vietnam|Malaysia|Singapore|Indonesia|Philippines|China|Japan|Taiwan|Korea|Borneo|Sumatra|Java|Australia|Papua New Guinea|New Guinea|Nigeria|Cameroon|Gabon|Democratic Republic of the Congo|Congo|Angola|Zambia|Tanzania|Malawi|Mozambique|Madagascar|Guinea|Sierra Leone|Liberia|Ghana|Togo|Benin|Senegal|Mali|Niger|Chad|Egypt|Kenya|Uganda|Burundi|Lake Tanganyika|Lake Malawi|Lake Victoria|Turkey|Syria|Iraq|Iran|Jordan|Israel|Afghanistan|Amazon|Orinoco|Negro|Paraguay River|Mekong|Chao Phraya".split("|"),
 "Amérique du Sud|Amérique du Nord|Amérique centrale|Asie|Afrique|Europe|Océanie|Eurasie|Brésil|Pérou|Colombie|Venezuela|Équateur|Bolivie|Paraguay|Uruguay|Argentine|Guyana|Guyane française|Suriname|Panama|Costa Rica|Nicaragua|Honduras|Guatemala|Belize|Mexique|États-Unis|Cuba|Haïti|Inde|Pakistan|Népal|Bangladesh|Sri Lanka|Bhoutan|Birmanie|Thaïlande|Laos|Cambodge|Vietnam|Vietnam|Malaisie|Singapour|Indonésie|Philippines|Chine|Japon|Taïwan|Corée|Bornéo|Sumatra|Java|Australie|Papouasie-Nouvelle-Guinée|Nouvelle-Guinée|Nigeria|Cameroun|Gabon|République démocratique du Congo|Congo|Angola|Zambie|Tanzanie|Malawi|Mozambique|Madagascar|Guinée|Sierra Leone|Liberia|Ghana|Togo|Bénin|Sénégal|Mali|Niger|Tchad|Égypte|Kenya|Ouganda|Burundi|lac Tanganyika|lac Malawi|lac Victoria|Turquie|Syrie|Irak|Iran|Jordanie|Israël|Afghanistan|Amazone|Orénoque|Rio Negro|fleuve Paraguay|Mékong|Chao Phraya".split("|")))
PAYS |= {"upper Paraguay": "haut bassin du fleuve Paraguay", "Upper Paraguay": "haut bassin du fleuve Paraguay", "Paraguay basin": "fleuve Paraguay", "upper Amazon": "haute Amazone", "Upper Amazon": "haute Amazone", "Central Amazon": "Amazone centrale", "central Amazon": "Amazone centrale"}
DOUTE = re.compile(r"vraisemblablement|douteu\w+|erron\w+|par erreur|à confirmer|non confirmé\w*|doubtful|erroneous\w*|unconfirmed|questionable|dubious|in error|misidentif\w+|mentionnée? par certaines", re.I)
def lieux_douteux(pages):
    """Pays qu'une page dit douteux (« Sa présence au Suriname, encore mentionnée par certaines bases… ») : jamais écrits."""
    d = set()
    for p in pages:
        for s in re.split(r"(?<=[.!?])\s+|\n+", p.get("texte") or ""):
            if DOUTE.search(s) and re.search(r"présence|répartition|occurr|record|range|distribut|presence|signal", s, re.I):
                d |= {fr for en, fr in PAYS.items() if re.search(rf"\b(?:{re.escape(en)}|{re.escape(fr)})\b", s)}
    return d - {"Amérique du Sud", "Amérique du Nord", "Amérique centrale", "Asie", "Afrique", "Europe", "Océanie", "Eurasie"}

def origine(t, douteux=()):
    """« Asia: Thailand and Laos » -> « Asie : Thaïlande, Laos ». Les lieux introduits ne comptent pas."""
    t = re.split(r"[Ii]ntroduced|[Ww]idely transported|[Dd]istributed to|[Aa]ppearance in|[Rr]eported from", t)[0]
    l = [m[0] for m in re.finditer("|".join(sorted(map(re.escape, PAYS), key=len, reverse=True)), t)]
    l = [x for x in dict.fromkeys(PAYS[x] for x in l) if x not in douteux]
    cont = [x for x in l if x in ("Amérique du Sud", "Amérique du Nord", "Amérique centrale", "Asie", "Afrique", "Europe", "Océanie", "Eurasie")]
    l = [" et ".join(cont)] + [x for x in l if x not in cont] if cont and cont[0] == l[0] else l
    return f"{l[0]} : {', '.join(l[1:])}." if len(l) > 1 else l[0] + "." if l else None

LARGEUR = {"temperature": 2, "ph": .4, "gh": 2}
def comparer(F):
    """Source la plus fiable, plage commune si elles diffèrent ; pour le confort de l'animal (volume, groupe) la plus exigeante."""
    R, notes = {}, []
    par = lambda c: [x for x in F if x["champ"] == c]
    def garde(c, v, src, com=""): R[c] = dict(v=v, sources=src, com=com)
    for c in ("temperature", "ph", "gh"):
        l = par(c); 
        if not l: continue
        if any(x["v"][1] > x["v"][0] for x in l): l = [x for x in l if x["v"][1] > x["v"][0]]   # « pH 6 - 6 » : un seul relevé, pas une plage
        lo, hi = max(x["v"][0] for x in l), min(x["v"][1] for x in l)
        if hi - lo >= LARGEUR[c]:
            # La plage la plus serrée ÉCRITE par une source (une plage calculée n'est attestée nulle part : démentie, essai n° 3) ;
            # si ce n'est pas celle de FishBase, la plage naturelle de FishBase est écrite à côté.
            v = min((x["v"] for x in l), key=lambda v: (round(v[1] - v[0], 2), [x["v"] for x in l].index(v)))
            fb = [x["v"] for x in l if x["site"] == "FishBase"]
            if c == "temperature" and v[1] - v[0] > 12: notes.append("temperature : plage trop large pour un conseil, case vide"); continue
            garde(c, v, l, "la plus serrée des plages écrites" if len({x["v"] for x in l}) > 1 else "")
            if fb and fb[0] != v: R[c]["nature"] = fb[0]
            continue
        fiable = [x for x in l if x["site"] == "FishBase"]
        if c == "temperature" and hi < lo - 2: notes.append("temperature : sources trop éloignées, case vide")
        elif len(l) > 1 and fiable and fiable[0]["v"][1] - fiable[0]["v"][0] >= LARGEUR[c] / 2: garde(c, fiable[0]["v"], fiable, "source la plus fiable (les autres diffèrent)")
        elif len(l) == 1 and l[0]["v"][1] - l[0]["v"][0] >= LARGEUR[c] / 2: garde(c, l[0]["v"], l)
        else: notes.append(f"{c} : sources en désaccord ou plage trop étroite, case vide")
    l = par("taille")
    if l:
        v = max(x["v"] for x in l)
        autres = sorted(x["v"] for x in l)
        if len(autres) >= 3 and v > 2 * autres[-2]: v = autres[-2]; notes.append("taille : une source isolée, deux fois plus grande que les autres, est écartée")
        fb = [x["v"] for x in l if x["site"] == "FishBase"]
        if fb and v > 2.2 * fb[0]: v = fb[0]; notes.append("taille : une source très éloignée de FishBase est écartée")
        elif min(x["v"] for x in l) < v * .7: notes.append("taille : les sources diffèrent, la plus grande est gardée")
        garde("taille", fb[0] if fb else v, l, "source du meilleur rang" if fb else "maximum")
        if fb and v > 1.1 * fb[0]: R["taille"]["autres"] = v
        T = v   # les contrôles de bon sens (volume, groupe) gardent la plus grande taille
    else: T = 0
    # FishBase donne souvent « 5 individus, 60 cm » par défaut : jamais seul pour un poisson de plus de 8 cm
    l = [x for x in par("groupe") if x["site"] != "FishBase"] or [x for x in par("groupe") if T and T <= 8]
    soc = {x["v"] for x in par("social")}
    if l:
        v = max(x["v"] for x in l)
        if v <= 2 and "banc" in soc: notes.append("groupe : chiffre trop petit pour un poisson de banc, case vide")
        elif v >= 5 and "seul" in soc: notes.append("groupe : sources en désaccord (seul / groupe), case vide")
        else:
            garde("groupe", v, l, "la plus exigeante")
            fb = [x for x in par("groupe") if x["site"] == "FishBase" and x["v"] != v]
            if fb: R["groupe"]["fishbase"] = fb[0]["v"]; R["groupe"]["sources"] = l + fb
    v, src = 0, []
    for x in par("volume"): v = max(v, x["v"]); src.append(x)
    for x in par("bac"):
        L, P, H = x["v"]; vol = round(L*P*(H or max(30, P))/1000 / 5) * 5   # hauteur non donnée : au moins 30 cm
        garde("bac", (L, P), [x]); src.append(x); v = max(v, vol)
    if v:
        # contrôle de bon sens : façade d'au moins 5 fois la taille du poisson
        if T and (v < T * T * .35): notes.append(f"volume : {v} L paraît trop petit pour {g(T)} cm, case vide")
        else: garde("volume", v, src, "la plus exigeante" + (", calculé depuis les dimensions" if v not in [x["v"] for x in par("volume")] else ""))
    if "bac" in R and "volume" in R and R["volume"]["v"] > 1.4 * R["bac"]["v"][0] * R["bac"]["v"][1] * max(30, R["bac"]["v"][1]) / 1000:
        del R["bac"]; notes.append("dimensions du bac : trop petites pour le volume retenu, case vide")
    l = par("longevite")
    if l: garde("longevite", (min(x["v"][0] for x in l), max(x["v"][1] for x in l)), l)
    for c in ("regime", "social", "caractere", "difficulte"):
        l = par(c); vs = {x["v"] for x in l}
        if not l: continue
        if len(vs) == 1: garde(c, l[0]["v"], l)
        elif c == "regime" and vs == {"omnivore", "carnivore"}: garde(c, "omnivore", l, "surtout des proies animales")
        elif c == "difficulte": garde(c, max(vs, key=["Débutant", "Intermédiaire", "Expert"].index), l, "la plus prudente")
        elif c == "social" and vs <= {"banc", "groupe"}: garde(c, "banc", l)
        else: notes.append(f"{c} : sources en désaccord ({', '.join(sorted(map(str, vs)))}), case vide")
    if T >= 20 and R.get("difficulte", {}).get("v") == "Débutant": del R["difficulte"]; notes.append("difficulte : « facile » pour un grand poisson, case vide")
    if par("territorial"):
        if R.get("caractere", {}).get("v") == "paisible": R["caractere"]["com"] = "mais territorial"
        elif "caractere" not in R: garde("caractere", "territorial", par("territorial"))
    for c in ("region", "reproduction", "famille", "dimorphisme"):
        if par(c): garde(c, par(c)[0]["v"], par(c)[:1])
    return R, notes

def ecrire(R):
    p = lambda v, u: f"{g(v[0])} à {g(v[1])}{u}" if v[0] != v[1] else f"{g(v[0])}{u}"
    E = {}; V = lambda c: R[c]["v"] if c in R else None
    if V("temperature"): E["Température"] = p(V("temperature"), " °C")
    if V("ph"): E["pH"] = p(V("ph"), "")
    if V("gh"): E["GH"] = p(V("gh"), " °dGH")
    if V("volume"): E["Volume minimum"] = f"{V('volume')} litres"
    if V("bac"): E["Base du bac"] = f"{V('bac')[0]} × {V('bac')[1]} cm minimum"
    if V("taille"): E["Taille adulte"] = f"jusqu'à {g(V('taille'))} cm"
    if V("longevite"): E["Espérance de vie"] = p(V("longevite"), " ans")
    n, s = V("groupe"), V("social")
    if n and n > 2: E["Groupe"] = f"Il vit en {'banc' if s == 'banc' else 'groupe'} : au moins {n} individus."
    elif n == 2 or s == "couple": E["Groupe"] = "Il se maintient au moins à deux."
    elif s == "seul" or n == 1: E["Groupe"] = "Il peut vivre seul."
    if V("caractere"): E["Caractère"] = f"{V('caractere').capitalize()}{', ' + R['caractere']['com'] if R['caractere']['com'] else ''}."
    if V("regime"): E["Alimentation"] = {"omnivore": "Omnivore : il mange des proies animales et des végétaux.", "carnivore": "Carnivore : il mange de petites proies animales.", "herbivore": "Herbivore : il mange surtout des végétaux et des algues."}.get(V("regime"), V("regime").capitalize() + ".")
    if V("reproduction"): E["Reproduction"] = V("reproduction").capitalize() + "."
    if V("difficulte"): E["Difficulté"] = V("difficulte")
    if V("famille"): E["Famille"] = V("famille")
    if V("region") and origine(V("region")): E["Origine"] = origine(V("region"))
    return E
