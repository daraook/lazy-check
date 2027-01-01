#!/usr/bin/env python3
"""Bot Telegram : un lien partagé -> des fiches en réponse. Ne répond qu'à son propriétaire.

La file est sur disque : un lien reçu n'est pas perdu si le PC s'éteint. Telegram garde 24 h
les messages envoyés pendant que le PC est éteint.
"""
import hashlib, html, json, os, re, sys, threading, time
import urllib.error, urllib.request
from datetime import datetime, timedelta, timezone
import atelier
import recherche
import veille as v

FILE = v.DONNEES / "file_attente.json"
N8N_VOULU = v.DONNEES / ".n8n_voulu"  # drapeau lu par n8n/a_la_demande.py : le bot n'a aucun droit sur Docker
VERROU = threading.Lock()
REPRISES = (120, 600, 1800, 10800, 43200)  # secondes avant chaque nouvel essai
AIDE = ("Partage-moi un lien TikTok, YouTube, Instagram, Facebook, X, LinkedIn... : je te renvoie les fiches.\n\n"
        "Écris un ou plusieurs mots, sans lien, et je cherche dans tes fiches. Par exemple : osint, ou montage vidéo.\n\n"
        "/sujets : tes sujets les plus fournis\n/file : liens en attente\n\nCompte 1 à 3 minutes par vidéo, plus si le réseau est lent.")


def api(methode, delai=20, **p):
    r = v.http_json(f"https://api.telegram.org/bot{JETON}/{methode}", json.dumps(p).encode(), {"Content-Type": "application/json"}, delai)
    return r.get("result")


def envoyer(texte, repondre_a=None, boutons=None):
    p = dict(chat_id=MOI, text=texte, parse_mode="HTML", link_preview_options=dict(is_disabled=True))
    if boutons:
        p["reply_markup"] = dict(inline_keyboard=boutons)
    if repondre_a:
        p["reply_parameters"] = dict(message_id=repondre_a, allow_sending_without_reply=True)
    for essai in range(4):
        try:
            return api("sendMessage", **p)
        except urllib.error.HTTPError as e:
            print("envoi refusé : HTTP", e.code, flush=True)
            if e.code != 429 and e.code < 500:
                return None
        except OSError as e:
            print("envoi : réseau", type(e).__name__, flush=True)
        time.sleep(5 * (essai + 1))


# ---------- file ----------
def file_lire():
    return v.lire(FILE) or []


def file_modifier(f):
    with VERROU:
        q = f(file_lire()); v.ecrire(FILE, q)
        return q


def liens_du_message(m):
    t = m.get("text") or m.get("caption") or ""
    L = re.findall(r"https://[^\s<>\"]+", t) + [e["url"] for e in (m.get("entities") or []) + (m.get("caption_entities") or []) if e.get("url")]
    return list(dict.fromkeys(l.rstrip(").,;") for l in L))


def autorise(m):
    return str((m.get("chat") or {}).get("id")) == MOI and str((m.get("from") or {}).get("id")) == MOI


def recevoir(m):
    if not autorise(m):
        return
    t, n = (m.get("text") or "").strip(), m["message_id"]
    if t.startswith("/file"):
        q = file_lire()
        envoyer("\n".join(f"• {html.escape(x['lien'])}" for x in q)[:3900] or "Rien en attente.", n); return
    L = liens_du_message(m)
    if t and not L and demande(t, n):
        return
    bons = [l for l in L if v.lien_autorise(l)]
    refuses = [l for l in L if l not in bons]
    print(f"message reçu : {len(bons)} lien(s) accepté(s), {len(refuses)} refusé(s)", flush=True)
    if refuses:  # gardés, pour pouvoir les reprendre si le site est ajouté plus tard
        v.ecrire(v.DONNEES / "liens_refuses.json", (v.lire(v.DONNEES / "liens_refuses.json") or []) + [dict(lien=l, message=n) for l in refuses])
    if not bons:
        envoyer("Je ne sais pas lire de vidéo sur ce site. Lien gardé de côté." if L else AIDE, n); return
    q = file_modifier(lambda q: q + [dict(lien=l, message=n, essais=0, apres=0) for l in bons if l not in {x["lien"] for x in q}])
    envoyer(f"Reçu. {len(q)} lien{'s' if len(q) > 1 else ''} en file.", n)


# ---------- recherche ----------
PAR_PAGE = 5
ICONES = dict(outil="🛠", ressource="🎓", astuce="💡", tuto="📋", presentation="🎤", cites="🔖", rien="🗑")


def demande(t, n):
    """Message sans lien : une recherche. Faux si ce n'en est pas une. Une erreur ici ne doit jamais rendre le bot sourd."""
    commande, _, reste = t.partition(" ")
    commande = commande.split("@")[0].lower() if t.startswith("/") else None
    try:
        if commande == "/sujets":
            envoyer(*liste_sujets(n))
        elif commande in ("/cherche", "/chercher", "/recherche"):
            envoyer(*page(reste, 0, n)) if reste.strip() else envoyer("Écris les mots après la commande. Par exemple : /cherche osint", n)
        elif commande:
            return False
        elif re.search(r"(?:^|\s)(?:http://\S|(?:[\w-]+\.)+[a-z]{2,}/\S)", t, re.I):
            envoyer("Pour une vidéo, envoie le lien complet : il commence par https://", n)
        else:
            envoyer(*page(t, 0, n))
    except Exception as e:
        print("recherche ratée :", type(e).__name__, str(e)[:200], flush=True)
        envoyer("La recherche a échoué. Le détail est dans le journal du bot.", n)
    return True


def bouton(texte, donnees):
    """Telegram refuse plus de 64 octets par bouton."""
    return [dict(text=texte, callback_data=donnees)] if len(donnees.encode()) <= 64 else []


def page(question, debut=0, n=None, sujet=False):
    """Une page de résultats, par mots ou par sujet : (texte, message auquel répondre, boutons)."""
    question = " ".join(question.split())[:200]
    L, mode = (recherche.par_sujet(question), "tous") if sujet else recherche.chercher(question)
    dite = html.escape(question)
    textes = []
    if not sujet and not debut and (mode != "tous" or len(L) <= PAR_PAGE):
        vus = {x["ref"].split(":")[0] for f in L for x in f["variantes"]} if mode == "tous" else ()
        textes = [f"📼 <i>{html.escape(t if len(t) <= 200 else t[:199] + '…')}</i>\n🎬 {html.escape(u)}" for _, u, t in recherche.dans_les_textes(question, vus)[:3]]
    if textes:
        textes.insert(0, f"Dit ou écrit dans {'une vidéo' if len(textes) == 1 else 'ces vidéos'}, sans fiche à part :")
    if not L and textes:
        return "\n\n".join([f"🔎 <b>{dite}</b>", *textes]), n, None
    if not L:
        return f"Rien trouvé pour « {dite} ».\nEssaie un seul mot, ou /sujets pour voir ce que tu as.", n, None
    if len(L) == 1 and mode == "tous":
        blocs = en_entier(L[0])
        if len(blocs) == 1 and sum(map(len, textes)) + len(blocs[0]) < 3900:
            blocs[0] = "\n\n".join(blocs + textes)
        return blocs[0], n, [bouton("Voir en entier", "f:" + L[0]["ref"])] if len(blocs) > 1 else None
    debut = debut if 0 <= debut < len(L) else 0
    titre = f"🔎 <b>{dite}</b> · {len(L)} fiche{'s' if len(L) > 1 else ''}"
    if mode == "partiel":
        titre += "\nAucune ne réunit tous ces mots. Les plus proches :"
    elif mode != "tous":
        titre += f"\nRien d'exact. Résultats pour « {html.escape(mode)} » :"
    vues = L[debut:debut + PAR_PAGE]
    q = question if len(question.encode()) <= 54 else recherche.plier(question)  # les accents prennent deux octets
    genre = "c" if sujet else "s"
    fleches = (bouton("◀", f"{genre}:{debut - PAR_PAGE}:{q}") if debut else []) + (bouton("▶", f"{genre}:{debut + PAR_PAGE}:{q}") if debut + PAR_PAGE < len(L) else [])
    if len(L) > PAR_PAGE:
        titre += f" · {debut + 1} à {debut + len(vues)}" if mode == "tous" else ""
    lignes = [titre] + [resultat(i, f) for i, f in enumerate(vues, debut + 1)]
    lignes[1:1] = textes if mode != "tous" else []  # ces mots exacts valent mieux que des fiches proches
    if mode == "tous":
        lignes += textes
    lignes.append("Touche un numéro pour ouvrir la fiche." if fleches or len(L) <= PAR_PAGE else "Ajoute un mot pour réduire la liste.")
    return "\n\n".join(lignes), n, [r for r in ([b for i, f in enumerate(vues, debut + 1) for b in bouton(str(i), "f:" + f["ref"])], fleches) if r]


def resultat(i, f):
    c = lambda s, k: html.escape(s if len(s) <= k else s[:k - 1].rstrip() + "…")
    L = [f"{i}. {ICONES[f['type']]} <b>{c(f.get('nom') or 'Sans titre', 100)}</b>" + (f" · {c(f['categorie'], 40)}" if f.get("categorie") else ""), c(f.get("utilite") or "", 180)]
    if f.get("extrait"):
        L.append(f"<i>↳ {c(f['extrait'], 160)}</i>")
    if f.get("lien") and len(f["lien"]) <= 200:
        L.append(html.escape(f["lien"]))
    return "\n".join(x for x in L if x)


def en_entier(f):
    """La fiche complète, avec ce que disent les autres vidéos sur le même sujet. Coupée entre deux lignes si elle dépasse la limite de Telegram."""
    V = f["variantes"]
    sans_double = lambda c: list(dict.fromkeys(x[c] for x in V if x.get(c)))
    f = dict(f, etapes=list(dict.fromkeys(e for x in V for e in x.get("etapes") or [])), limites=" / ".join(sans_double("limites")))
    plus = [f"➕ {x.get('categorie') or 'Autre vidéo'} : {x.get('utilite')}" for x in V[1:] if (x.get("categorie"), x.get("utilite")) != (f.get("categorie"), f.get("utilite"))]
    plus += ["🗣 La vidéo dit : " + t for t in sans_double("dit_par_la_video")] + ["🎬 " + s for s in sans_double("source") if s != f.get("source")]
    return couper("\n".join([fiche_html(f), *(html.escape(" ".join(p.split())) for p in plus)]))


def liste_sujets(n=None):
    S = recherche.sujets()
    if not S:
        return "Aucune fiche pour l'instant. Partage-moi un lien.", n, None
    B = [b for nom, k in S for b in bouton(f"{nom} ({k})", "c:0:" + nom)]
    return "🗂 <b>Tes sujets les plus fournis</b>\nTouche un sujet, ou écris un mot.", n, [B[i:i + 2] for i in range(0, len(B), 2)]


def toucher(c):
    """Un bouton a été touché. L'auteur du message est le bot : c'est la personne qui touche qu'on contrôle."""
    m = c.get("message") or {}
    if str((c.get("from") or {}).get("id")) != MOI or str((m.get("chat") or {}).get("id")) != MOI:
        return
    try:
        genre, _, reste = (c.get("data") or "").partition(":")
        try:
            api("answerCallbackQuery", callback_query_id=c["id"])  # éteint le sablier du bouton
        except OSError as e:  # touché pendant que le PC était éteint : trop tard pour répondre, pas pour agir
            print("bouton :", type(e).__name__, flush=True)
        if genre == "f":
            f = recherche.retrouver(reste)
            for b in en_entier(f) if f else ["Cette fiche a changé depuis. Relance la recherche."]:
                envoyer(b, m.get("message_id"))
        elif genre in ("s", "c"):
            debut, _, question = reste.partition(":")
            texte, _, boutons = page(question, int(debut), sujet=genre == "c")
            if (m.get("text") or "").startswith("🔎"):  # tourner la page sans empiler les messages
                modifier(m["message_id"], texte, boutons)
            else:
                envoyer(texte, m.get("message_id"), boutons)
    except Exception as e:
        print("bouton raté :", type(e).__name__, str(e)[:200], flush=True)
        envoyer("Ça n'a pas marché. Relance la recherche.", m.get("message_id"))


def annoncer_commandes():
    """Remplit le menu « / » de Telegram. Sans gravité si ça échoue."""
    try:
        api("setMyCommands", commands=[dict(command=c, description=d) for c, d in (("cherche", "Chercher dans mes fiches"), ("sujets", "Voir mes sujets"), ("file", "Liens en attente"))])
    except (OSError, ValueError) as e:
        print("menu des commandes :", type(e).__name__, flush=True)


def ecouter():
    suite = 0
    while True:
        try:
            for u in api("getUpdates", 70, offset=suite, timeout=50, allowed_updates=["message", "callback_query"]) or []:
                if "message" in u:
                    recevoir(u["message"])
                elif "callback_query" in u:
                    toucher(u["callback_query"])
                suite = u["update_id"] + 1
        except urllib.error.HTTPError as e:
            print("Telegram : HTTP", e.code, "(un autre programme utilise ce bot)" if e.code == 409 else "", flush=True); time.sleep(20)
        except (OSError, ValueError) as e:
            print("Telegram : réseau", type(e).__name__, flush=True); time.sleep(10)


# ---------- réponse ----------
def fiche_html(f):
    e = lambda s: html.escape(str(s or ""))
    icone = ICONES[f["type"]]
    if f["type"] == "cites":
        return "\n".join([f"{icone} <b>Aussi cités dans cette vidéo</b>"] + ["• " + e(" ".join(x.split())) for x in f["etapes"]] + ["🎬 " + e(f["source"])])
    L = [f"{icone} <b>{e(f['nom'] or 'Rien d’utile')}</b>" + (f" · {e(f['categorie'])}" if f["categorie"] else ""), e(f["utilite"])]
    if f.get("lien"):
        etoiles = f" · ⭐ {f['etoiles'] / 1000:.1f}k" if (f.get("etoiles") or 0) >= 1000 else f" · ⭐ {f['etoiles']}" if f.get("etoiles") is not None else ""
        L.append({"vérifié": "✅ ", "écrit dans la description": "🔗 donné par la vidéo : ", "lu à l'écran": "🔗 lu à l'écran : ", "trouvé sur le web": "🌐 probable, trouvé sur le web : "}.get(f["statut_lien"], "🔎 probable : ") + e(f["lien"]) + etoiles)
        if f.get("archive"):
            L.append("⚠️ Projet archivé")
    elif f.get("candidats"):
        L.append("❓ À toi de choisir :\n" + "\n".join(e(c) for c in f["candidats"]))
    elif f.get("statut_lien"):
        L.append("❓ Lien " + e(f["statut_lien"]))
    L += [f"{i}. {e(x)}" for i, x in enumerate(f["etapes"], 1)]
    if f["limites"]:
        L.append(f"<i>Réserves : {e(f['limites'])}</i>")
    L.append("🎬 " + e(f["source"]))
    return "\n".join(L)


def couper(texte, limite=3900):
    """Coupe entre deux lignes. Chaque balise s'ouvre et se ferme sur une même ligne."""
    blocs = [""]
    for l in texte.split("\n"):
        if blocs[-1] and len(blocs[-1]) + len(l) + 1 > limite:
            blocs.append("")
        blocs[-1] += ("\n" if blocs[-1] else "") + l
    return blocs


def messages(fiches):
    """Regroupe les fiches en messages de moins de 4096 caractères (limite Telegram)."""
    blocs, cour = [], ""
    for f in fiches:
        *pleins, b = couper(fiche_html(f), 3800)  # toujours complète : ni étape ni réserve ne disparaît
        if pleins:
            blocs += ([cour] if cour else []) + pleins; cour = ""
        if cour and len(cour) + len(b) > 3800:
            blocs.append(cour); cour = ""
        cour += ("\n\n" if cour else "") + b
    return blocs + [cour] if cour else blocs


def construire(fiches):
    """Les messages d'un lien, avec les mentions « provisoire » ou « secours »."""
    blocs = messages(fiches)
    if fiches[0].get("provisoire"):
        blocs[0] = "⏳ <b>Fiche provisoire</b> : les modèles gratuits sont indisponibles. Je t'envoie la vraie dès que possible.\n\n" + blocs[0]
    elif fiches[0].get("secours"):
        blocs[-1] += f"\n\n⚙️ Modèle de secours : {html.escape(fiches[0]['modele'])}"
    return blocs


def empreinte(fiches):
    """Change quand le contenu des fiches change, pas quand leur présentation change."""
    return hashlib.sha256(json.dumps(fiches, sort_keys=True).encode()).hexdigest()[:16]


def envoyer_fiches(d, message):
    """Envoie les fiches une seule fois par message reçu (n8n et le mode direct peuvent se croiser)."""
    fiches = v.lire(d / "fiches.json")
    etat = "provisoire" if fiches[0].get("provisoire") else "final"
    recus = v.lire(d / "envois.json") or {}
    cle = str(message or "local")  # sans message : ligne de commande, ou essai lancé à la main dans n8n
    if recus.get(cle) in (etat, "final"):
        return True
    reponses = [envoyer(b, message or None) for b in construire(fiches)]
    if not all(reponses):
        raise RuntimeError("Telegram injoignable")
    # de quoi retrouver ces messages si les fiches changent un jour
    v.ecrire(d / "messages.json", {**(v.lire(d / "messages.json") or {}), cle: dict(ids=[r["message_id"] for r in reponses if isinstance(r, dict)], empreinte=empreinte(fiches))})
    v.ecrire(d / "envois.json", {**recus, cle: etat})
    return True


# ---------- synchro : tout ce qui entre dans fiches.md arrive aussi sur Telegram ----------
RATES = {}  # dossier -> heure du prochain essai
AVANCE = None  # préparation du lien suivant


def jamais_envoyes():
    return [f.parent for f in sorted(v.DONNEES.glob("*/fiches.json"), key=lambda f: f.stat().st_mtime) if not (f.parent / "envois.json").exists()]


def preparer_synchro():
    """Au tout premier lancement, écarte les fiches déjà là : pas de rafale d'anciennes fiches sur Telegram."""
    if (v.DONNEES / ".synchro").exists():
        return
    anciens = jamais_envoyes()
    for d in anciens:
        date = (d / "fiches.json").stat().st_mtime
        v.ecrire(d / "envois.json", {"ignore": "final"})
        os.utime(d / "envois.json", (date, date))  # sinon le nettoyage des médias serait repoussé
    (v.DONNEES / ".synchro").touch()
    print(f"synchro : {len(anciens)} ancienne(s) vidéo(s) laissée(s) de côté", flush=True)


def a_envoyer():
    """Fiches définitives créées hors du bot. Rien tant qu'un lien est en file : il enverra lui-même ses fiches."""
    if file_lire():
        return []
    t, prets = time.time(), []
    for d in jamais_envoyes():
        if t - (d / "fiches.json").stat().st_mtime < 120 or RATES.get(d.name, 0) > t:  # peut-être encore en cours d'écriture
            continue
        try:
            if not v.lire(d / "fiches.json")[0].get("provisoire"):
                prets.append(d)
        except (ValueError, LookupError, AttributeError) as e:
            RATES[d.name] = t + 3600
            print("synchro : fiches illisibles", d.name, type(e).__name__, flush=True)
    return prets


def modifier(numero, texte, boutons=None):
    """Remplace le texte d'un message déjà envoyé, sans notification."""
    try:
        api("editMessageText", chat_id=MOI, message_id=numero, text=texte, parse_mode="HTML", link_preview_options=dict(is_disabled=True), **(dict(reply_markup=dict(inline_keyboard=boutons)) if boutons else {}))
    except urllib.error.HTTPError as e:
        raison = e.read(500).decode(errors="replace")
        if e.code != 400:
            raise
        if "not modified" not in raison:  # message effacé par l'utilisateur : inutile d'insister
            print("message non modifiable :", numero, raison[:150], flush=True)
    time.sleep(1)  # limite de Telegram


def a_modifier():
    """Fiches changées depuis leur envoi."""
    if file_lire():
        return []
    t, L = time.time(), []
    for p in sorted(v.DONNEES.glob("*/messages.json")):
        d = p.parent; f = d / "fiches.json"
        try:
            if RATES.get(d.name, 0) > t or not f.exists() or t - f.stat().st_mtime < 120:  # absent : fiches en train d'être refaites
                continue
            fiches, recus = v.lire(f), v.lire(d / "envois.json") or {}
            # une fiche provisoire n'est pas modifiée : la vraie arrive dans un nouveau message, qui notifie
            if not fiches[0].get("provisoire") and any(recus.get(c) == "final" and m["ids"] and m["empreinte"] != empreinte(fiches) for c, m in v.lire(p).items()):
                L.append(d)
        except (ValueError, LookupError, AttributeError, TypeError) as e:
            RATES[d.name] = t + 3600
            print("synchro : suivi illisible", d.name, type(e).__name__, flush=True)
    return L


def mettre_a_jour(d):
    fiches, recus, M = v.lire(d / "fiches.json"), v.lire(d / "envois.json"), v.lire(d / "messages.json")
    blocs = construire(fiches)
    for c, m in M.items():
        if recus.get(c) != "final" or m["empreinte"] == empreinte(fiches) or not m["ids"]:
            continue
        for numero, b in zip(m["ids"], blocs):
            modifier(numero, b)
        for numero in m["ids"][len(blocs):]:
            modifier(numero, "↑ Fiches regroupées dans le message précédent.")
        for b in blocs[len(m["ids"]):]:
            r = envoyer(b, int(c) if c.isdigit() else None)
            if not r:
                raise RuntimeError("Telegram injoignable")
            m["ids"].append(r["message_id"]); v.ecrire(d / "messages.json", M)  # noté tout de suite : pas de doublon après une panne
        m["empreinte"] = empreinte(fiches); v.ecrire(d / "messages.json", M)


def synchroniser():
    with atelier.SUITE:
        for d, action, fait in [(d, lambda d: envoyer_fiches(d, None), "envoyé") for d in a_envoyer()] + [(d, mettre_a_jour, "mis à jour") for d in a_modifier()]:
            try:
                action(d)
                print("synchro :", fait, d.name, flush=True)
            except Exception as e:  # le bot doit survivre ; on espace pour ne pas renvoyer sans fin les premiers messages
                RATES[d.name] = time.time() + 3600
                print("synchro ratée :", d.name, type(e).__name__, str(e)[:200], flush=True)


# ---------- relecture : rattrape ce que l'IA a oublié, une fois les fiches envoyées ----------
RELECTEUR = None
ANCIENNES_PAR_JOUR = 10  # une requête d'IA chacune : il en faut pour les nouveaux liens


def preparer_relecture():
    """Au tout premier lancement, les anciennes vidéos ne sont pas relues : cela viderait le quota gratuit du jour."""
    if not (v.DONNEES / ".relecture").exists():
        for p in v.DONNEES.glob("*/fiches.json"):
            v.ecrire(p.parent / "relecture.json", dict(etat="ignore"))
        (v.DONNEES / ".relecture").touch()


def lien_pret():
    return any(x["apres"] <= time.time() for x in file_lire())


def quota_anciennes(prendre=False):
    """Reste-t-il de la place aujourd'hui pour relire une ancienne vidéo ?"""
    p, jour = v.DONNEES / "relectures_du_jour.json", time.strftime("%F")
    n = (v.lire(p) or {}).get(jour, 0)
    if prendre:
        v.ecrire(p, {jour: n + 1})
    return n < ANCIENNES_PAR_JOUR


def a_relire():
    """La vidéo la plus récente, déjà envoyée, dont la relecture reste à faire."""
    for p in sorted(v.DONNEES.glob("*/fiches.json"), key=lambda p: -p.stat().st_mtime):
        d = p.parent
        try:
            if (d / "envois.json").exists() and (d / "brut.json").exists() and not v.relu(d) and (v.lire(d / "relecture.json") or {}).get("apres", 0) <= time.time() and not v.lire(p)[0].get("provisoire"):
                return d
        except (OSError, ValueError, LookupError, AttributeError, TypeError) as e:
            print("relecture : dossier illisible", d.name, type(e).__name__, flush=True)
    return None


def relire(d):
    p = d / "relecture.json"; e = v.lire(p) or {}
    try:
        while not e.get("images_lues") and atelier.suite(d):
            if lien_pret():
                return  # reprise plus tard, là où on en est
        if not e.get("images_lues"):
            e["images_lues"] = True; v.ecrire(p, e)
        if e.get("ancienne") and not e.get("etat"):
            if not quota_anciennes():
                v.ecrire(p, dict(e, apres=prochain_quota())); return
            quota_anciennes(prendre=True)
        if e.get("etat") != "ajoute" or p.stat().st_mtime < (d / "brut.json").stat().st_mtime:
            trouves = v.relire(d, insister=e.get("essais", 0) >= 4)  # long, et sans verrou : un nouveau lien n'attend pas
            with atelier.SUITE:
                neuves = v.ajouter(d, trouves); v.rendu()
            e = dict(e, etat="ajoute", noms=[f["nom"] for f in neuves]); v.ecrire(p, e)
        annoncer_oublis(d, e["noms"])
        v.ecrire(p, dict(e, etat="fait"))
        print("relecture", d.name, len(e["noms"]), "fiche(s) ajoutée(s)", flush=True)
    except Exception as x:  # jamais abandonnée : on espace, au plus toutes les 12 h
        n = e.get("essais", 0)
        if n >= 2:
            e["images_lues"] = True  # une vidéo illisible ne doit pas empêcher la relecture du reste
        v.ecrire(p, dict(e, essais=n + 1, apres=time.time() + REPRISES[min(n, len(REPRISES) - 1)]))
        print("relecture ratée", d.name, type(x).__name__, str(x)[:200], flush=True)


def annoncer_oublis(d, noms):
    """Le message d'origine est complété par la synchro. Une ancienne vidéo n'a pas de message connu : ses ajouts sont envoyés à part."""
    suivis = [(c, m) for c, m in (v.lire(d / "messages.json") or {}).items() if m.get("ids")]
    if suivis:
        if noms and not envoyer(f"➕ À la relecture, {len(noms)} de plus : " + html.escape(", ".join(noms)[:3000]) + ".\nLes fiches arrivent dans le message d'origine, ou juste après.", suivis[-1][1]["ids"][0]):
            raise RuntimeError("Telegram injoignable")
        return
    ajouts = [f for f in v.lire(d / "fiches.json") if f["nom"] in noms or f["type"] == "cites"]
    for i, b in enumerate(messages(ajouts)):
        if not envoyer(("🔁 <b>Oublis retrouvés dans une vidéo déjà traitée</b>\n\n" if not i else "") + b):
            raise RuntimeError("Telegram injoignable")


def relire_si_libre():
    global RELECTEUR
    if (RELECTEUR and RELECTEUR.is_alive()) or lien_pret():
        return
    d = a_relire()
    if d:
        RELECTEUR = threading.Thread(target=relire, args=(d,), daemon=True); RELECTEUR.start()


def n8n_pret():
    """Sans jeton, n8n répond 403 quand le workflow est actif et 404 sinon. Rien n'est exécuté."""
    try:
        urllib.request.urlopen(urllib.request.Request(v.REGLAGES["n8n"], b"{}", {"Content-Type": "application/json"}), timeout=5).close()  # nosec B310 - adresse locale des réglages
    except urllib.error.HTTPError as e:
        return e.code == 403
    except OSError:
        return False
    return False


def reveiller_n8n(attente=300, prise=30):
    """Demande l'allumage de n8n et attend qu'il soit prêt. Faux s'il ne vient pas : le bot fera sans lui."""
    N8N_VOULU.touch()
    debut = time.time()
    while time.time() - debut < attente:
        if n8n_pret():
            print(f"n8n prêt en {time.time() - debut:.0f}s", flush=True)
            return True
        try:
            os.utime(N8N_VOULU)
            pris = N8N_VOULU.read_text() == "pris"
        except FileNotFoundError:  # retiré par a_la_demande.py : n8n n'a pas pu démarrer
            break
        if not pris and time.time() - debut > prise:  # personne n'écoute : unité veille-n8n.path absente
            N8N_VOULU.unlink(missing_ok=True)
            break
        time.sleep(2)
    print("n8n ne démarre pas -> mode direct", flush=True)
    return False


def garder_n8n(fini):
    """Tant qu'un lien est traité, rappelle que n8n sert encore."""
    while not fini.wait(20):
        N8N_VOULU.touch()


def par_n8n(x):
    """Confie le lien au workflow n8n et attend la fin. Faux si n8n est éteint ou en erreur."""
    r = urllib.request.Request(v.REGLAGES["n8n"], json.dumps(dict(lien=x["lien"], message=x["message"])).encode(),
                               {"Content-Type": "application/json", "X-Veille": atelier.jeton()})
    try:
        with urllib.request.urlopen(r, timeout=2700) as f:  # nosec B310 - adresse locale des réglages
            return json.load(f).get("envoye") is True
    except (OSError, ValueError, AttributeError) as e:
        print("n8n indisponible ->", type(e).__name__, getattr(e, "code", ""), "-> mode direct", flush=True)
        return False


def ia_sur_ce_pc():
    return bool(v.REGLAGES.get("agent")) or ((v.REGLAGES.get("api_perso") or {}).get("url") or "").startswith("http://")


def preparer_suivant(x):
    """Prépare le lien suivant pendant que l'IA rédige celui-ci. Un seul d'avance ; pas si l'IA tourne ici, faute de mémoire."""
    global AVANCE
    y = next((y for y in file_lire() if y["apres"] <= time.time() and y["lien"] != x["lien"]), None)
    if not y or ia_sur_ce_pc() or (AVANCE and AVANCE.is_alive()):
        return

    def un():
        try:
            atelier.preparer(y["lien"])
            print("préparé d'avance", y["lien"], flush=True)
        except Exception as e:  # il sera retenté, et l'erreur annoncée, quand son tour viendra
            print("préparation d'avance ratée", y["lien"], type(e).__name__, flush=True)
    AVANCE = threading.Thread(target=un, daemon=True)
    AVANCE.start()


def traiter(x):
    n8n, a_la_demande, pret = v.REGLAGES.get("n8n"), v.REGLAGES.get("n8n_arret_min"), []
    if n8n and a_la_demande:  # n8n met une minute à démarrer : on n'attend pas pour commencer
        reveil = threading.Thread(target=lambda: pret.append(reveiller_n8n()), daemon=True)
        reveil.start()
    atelier.preparer(x["lien"])
    preparer_suivant(x)
    if n8n:
        if not a_la_demande:  # n8n toujours allumé, ou géré à la main
            par_n8n(x)
            return finir(x)
        reveil.join()
        if pret == [True]:
            fini = threading.Event()
            threading.Thread(target=garder_n8n, args=(fini,), daemon=True).start()
            try:
                par_n8n(x)
            finally:
                fini.set()
    return finir(x)


def finir(x):
    """Si n8n a tout fait, le cache rend cet appel instantané et rien n'est renvoyé."""
    d = atelier.chaine(x["lien"], x["message"], envoyer_fiches)
    return bool(v.lire(d / "fiches.json")[0].get("provisoire"))


def prochain_quota():
    """Peu après minuit UTC, quand OpenRouter remet son compteur à zéro."""
    m = datetime.now(timezone.utc)
    return (m.replace(hour=0, minute=10, second=0, microsecond=0) + timedelta(days=1)).timestamp()


def replanifier(x, **k):
    file_modifier(lambda q: [dict(y, **k) if y["lien"] == x["lien"] else y for y in q])


def nettoyage_quotidien(dernier):
    """Une fois par jour, supprime les médias trop vieux. Renvoie l'heure du dernier passage."""
    jours = v.REGLAGES.get("garder_medias_jours")
    if jours is None or time.time() - dernier < 86400:
        return dernier
    try:
        with atelier.SUITE, atelier.LOCAL:  # jamais pendant une étape
            n, octets = v.nettoyer(jours)
        print(f"nettoyage : {n} vidéo(s), {octets / 1e6:.1f} Mo libérés", flush=True)
    except Exception as e:  # le bot doit survivre à un nettoyage raté
        print("nettoyage raté :", type(e).__name__, str(e)[:200], flush=True)
    return time.time()


def travailler():
    nettoye = synchro = 0
    while True:
        nettoye = nettoyage_quotidien(nettoye)
        if time.time() - synchro > 60:
            synchroniser(); relire_si_libre(); synchro = time.time()
        x = next((x for x in file_lire() if x["apres"] <= time.time()), None)
        if not x:
            time.sleep(3); continue
        print("début", x["lien"], flush=True); t = time.time()
        definitif, erreur, provisoire = False, None, False
        try:
            provisoire = traiter(x)
        except ValueError as e:
            definitif, erreur = True, str(e)
        except Exception as e:  # le bot doit survivre à une vidéo en échec
            erreur = f"{type(e).__name__}: {str(e)[:200]}"
        print("fin", x["lien"], erreur or ("provisoire" if provisoire else "ok"), f"{time.time() - t:.0f}s", flush=True)
        n = x["essais"]
        if provisoire and x.get("ameliorations", 0) < 5:
            # quelques heures plus tard, ou juste après la remise à zéro du quota
            k = x.get("ameliorations", 0)
            replanifier(x, essais=0, ameliorations=k + 1, apres=min(time.time() + 3600 * (k + 1), prochain_quota()))
            continue
        if erreur and not definitif and n < len(REPRISES):
            replanifier(x, essais=n + 1, apres=time.time() + REPRISES[n])
            if n == 0:
                envoyer("Ça coince (réseau ou site). Je réessaie tout seul.", x["message"] or None)
            continue
        file_modifier(lambda q: [y for y in q if y["lien"] != x["lien"]])
        if erreur:
            v.ecrire(v.DONNEES / "liens_abandonnes.json", (v.lire(v.DONNEES / "liens_abandonnes.json") or []) + [dict(lien=x["lien"], date=time.strftime("%F %T"), raison=erreur[:300])])
            yt = "youtu" in x["lien"]
            envoyer("❌ Abandon : " + ("YouTube bloque les téléchargements depuis ce PC." if yt and not definitif else html.escape(erreur[:300])) + "\nRenvoie le lien plus tard pour reprendre.", x["message"] or None)


if __name__ == "__main__":
    try:
        JETON, MOI = v.cle("TELEGRAM_BOT_TOKEN"), v.cle("ID_TELEGRAM")
    except v.CleAbsente as e:
        sys.exit(str(e))
    v.DONNEES.mkdir(exist_ok=True)
    preparer_synchro()
    preparer_relecture()
    atelier.servir(envoyer_fiches)
    threading.Thread(target=ecouter, daemon=True).start()
    threading.Thread(target=annoncer_commandes, daemon=True).start()
    print("bot démarré", flush=True)
    travailler()
