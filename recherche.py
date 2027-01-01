"""Recherche dans les fiches, par mot-clé ou par sujet. Tout se passe sur ce PC : ni IA, ni réseau, ni base."""
import collections, difflib, hashlib, math, re, unicodedata
import veille as v

POIDS = dict(nom=10, categorie=6, type=3, utilite=4, dit_par_la_video=3, description_officielle=3, etapes=2, limites=1, createur=2)
GENRES = dict(outil="outil logiciel application", ressource="ressource cours formation", astuce="astuce conseil", tuto="tuto tutoriel", presentation="presentation", cites="cite")
CACHES = ("etapes", "dit_par_la_video", "limites", "utilite")  # pas toujours visibles dans un résultat court : on montre la ligne qui correspond
VIDES = set("a au aux avec c ce ces cet cette comment d dans de des du en est et faire fait il j je l la le les leur m ma me mes mon n ne on ou par pas plus pour qu que quel quelle qui s sa se ses "
            "son sur t ta te tes ton tu un une y cherche trouve trouver veux the of to for and in with".split())
MEMES = [{"ia", "ai"}, {"mdp", "passe", "password"}, {"faille", "vulnerabilite"}]  # mots différents, même recherche


def plier(t):
    """Minuscules, sans accent, mots séparés par une espace."""
    t = unicodedata.normalize("NFKD", str(t or "").replace("œ", "oe").replace("Œ", "oe")).encode("ascii", "ignore").decode().lower()
    return " ".join(re.findall(r"[a-z0-9]+", t))


def racine(m):
    return m[:-1] if len(m) > 3 and m[-1] in "sx" else m  # pluriels


def decouper(t):
    return [racine(m) for m in plier(t).split()]


def colle(t):
    return plier(t).replace(" ", "")


def parente(q, m):
    """De 0 (rien à voir) à 1 (même mot). Le début commun rapproche aussi français et anglais : sécurité, security."""
    if q == m or any(q in g and m in g for g in MEMES):
        return 1
    if len(q) < 3:  # « ia » ne doit pas trouver « social », ni « iaas »
        return 0
    if m.startswith(q):
        return 0.8
    if len(m) >= 4 and q.startswith(m) and len(q) - len(m) <= 3:  # scanner, scan
        return 0.5
    return 0.5 if min(len(q), len(m)) >= 6 and q[:6] == m[:6] else 0


def charger():
    """Toutes les fiches utiles, les plus récentes d'abord. Un fichier abîmé est ignoré, pas les autres.
    Un même outil vu dans plusieurs vidéos = un seul résultat, qui garde toutes ses fiches dans « variantes »."""
    L = []
    for p in v.DONNEES.glob("*/fiches.json"):
        try:
            date, fiches = p.stat().st_mtime, v.lire(p)
            L += [(date, p.parent.name, f) for f in fiches if f["type"] in GENRES]
        except (OSError, ValueError, LookupError, TypeError) as e:
            print("recherche : fiches illisibles", p.parent.name, type(e).__name__, flush=True)
    vues, uniques = {}, []
    for _, dossier, f in sorted(L, key=lambda x: -x[0]):
        # même nom mais autre lien : peut-être un homonyme, on garde les deux
        c = (dossier if f["type"] == "cites" else colle(f.get("nom")) or dossier, f.get("lien"), tuple(f.get("candidats") or []))
        f = dict(f, ref=f"{dossier}:{hashlib.sha256(str(f.get('nom')).encode()).hexdigest()[:8]}")
        if c not in vues:
            vues[c] = dict(f, variantes=[])
            uniques.append(vues[c])
        vues[c]["variantes"].append(f)
    return uniques


def champs(f):
    """Lignes de la fiche et de ses variantes : (champ, texte, mots)."""
    L = []
    for x in f["variantes"]:
        L += [(c, GENRES[x["type"]] if c == "type" else x.get(c)) for c in POIDS if c != "etapes"] + [("etapes", e) for e in x.get("etapes") or []]
    return [(c, str(t), set(decouper(t))) for c, t in L if t]


def noter(f, lignes, Q, entier):
    """Pour chaque mot cherché : (note, champ, texte) du meilleur endroit, ou None."""
    if len(entier) >= 5 and entier in colle(f.get("nom")):  # « payloads all the things » = PayloadsAllTheThings
        return [(POIDS["nom"] * (2 if entier == colle(f["nom"]) else 1), "nom", f["nom"])] * len(Q)
    notes = []
    for q in Q:
        n = [(POIDS[c] * max((parente(q, m) for m in mots), default=0), c, t) for c, t, mots in lignes]
        meilleur = max(n, key=lambda x: x[0], default=(0,))
        notes.append(meilleur if meilleur[0] else None)
    return notes


def chercher(question, fiches=None):
    """Renvoie (fiches trouvées, mode). Mode : "tous" les mots, "partiel", ou la question corrigée si elle avait une faute."""
    fiches = charger() if fiches is None else fiches
    tous = decouper(question)
    Q = list(dict.fromkeys(m for m in tous if m not in VIDES)) or list(dict.fromkeys(tous))
    if not Q:
        return [], "tous"
    index = [(f, champs(f)) for f in fiches]
    L = classer(index, Q, colle(question))
    if L[0]:
        return L
    # aucun mot connu : sans doute une faute de frappe dans un nom ou un sujet
    connus = {m for f in fiches for c in ("nom", "categorie") for m in [*decouper(f.get(c)), colle(f.get(c))] if len(m) >= 4}
    corrige = [(difflib.get_close_matches(q, connus, 1, 0.8) or [""])[0] if len(q) >= 4 else "" for q in Q]
    corrige = " ".join(c for c in corrige if c) or (difflib.get_close_matches(colle(question), connus, 1, 0.8) or [""])[0]
    return (classer(index, decouper(corrige), colle(corrige))[0], corrige) if corrige else ([], "tous")


def classer(index, Q, entier):
    notes = [(f, noter(f, lignes, Q, entier)) for f, lignes in index]
    rarete = [math.log(1 + len(index) / (1 + sum(bool(n[i]) for _, n in notes))) for i in range(len(Q))]  # un mot rare compte plus
    complets, mode = [(f, n) for f, n in notes if all(n)], "tous"
    if not complets:  # le genre seul (« outil ») ne suffit pas à faire un résultat proche
        utiles = [(f, [x if x and x[1] != "type" else None for x in n]) for f, n in notes]
        plus = max((sum(map(bool, n)) for _, n in utiles), default=0)
        complets, mode = [(f, n) for f, n in utiles if plus and sum(map(bool, n)) == plus], "partiel"
    complets.sort(key=lambda x: -sum(r * n[0] for r, n in zip(rarete, x[1]) if n))  # tri stable : à égalité, la plus récente
    return [dict(f, extrait=next((n[2] for n in N if n and n[1] in CACHES and n[2] != f.get("utilite")), None)) for f, N in complets], mode


def dans_les_textes(question, sauf=()):
    """Dernier filet, sans IA : les vidéos où tous ces mots ont été dits, écrits ou lus à l'écran, même si aucune fiche n'en parle.
    Renvoie [(dossier, adresse, extrait)], les plus récentes d'abord."""
    tous = decouper(question); Q = [m for m in dict.fromkeys(tous) if m not in VIDES]
    entier, L = colle(question), []
    if not Q:
        return []
    for p in v.DONNEES.glob("*/meta.json"):
        d = p.parent
        if d.name in sauf:
            continue
        try:
            meta = v.lire(p)
            lignes = (meta.get("texte") or "").splitlines() + re.split(r"(?<=[.!?])\s+", v.lire(d / "voix.json") or "") + [" | ".join(e["lignes"]) for e in v.lire(d / "ecran.json") or []]
            notes = [({q for q in Q if any(parente(q, m) >= 0.8 for m in mots)} if len(entier) < 6 or entier not in colle(l) else set(Q), l) for l in lignes for mots in [set(decouper(l))]]
            if set().union(*(n for n, _ in notes)) == set(Q):
                L.append((p.stat().st_mtime, d.name, meta["url"], max(notes, key=lambda x: len(x[0]))[1]))
        except (OSError, ValueError, LookupError, TypeError, AttributeError) as e:
            print("recherche : textes illisibles", d.name, type(e).__name__, flush=True)
    return [x[1:] for x in sorted(L, reverse=True)]


def retrouver(ref):
    return next((f for f in charger() if ref in [x["ref"] for x in f["variantes"]]), None)


def sujets_de(f):
    """{sujet réuni: écriture d'origine}"""
    return {" ".join(decouper(x["categorie"])): x["categorie"] for x in reversed(f["variantes"]) if x.get("categorie")}


def par_sujet(nom):
    return [dict(f, extrait=None) for f in charger() if " ".join(decouper(nom)) in sujets_de(f)]


def sujets(n=20, mini=2):
    """Les sujets les plus fournis : [(nom, nombre de fiches)]. L'IA les écrit librement, on réunit casse, accents et pluriels."""
    G = collections.defaultdict(collections.Counter)
    for f in charger():
        for s, ecrit in sujets_de(f).items():
            G[s][ecrit] += 1
    L = sorted(((c.most_common(1)[0][0], sum(c.values())) for c in G.values()), key=lambda x: (-x[1], plier(x[0])))
    return [x for x in L if x[1] >= mini][:n] or L[:n]
