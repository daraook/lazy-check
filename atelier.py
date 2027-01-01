"""Petite API locale : une adresse par étape, appelée par les blocs du workflow n8n.

Écoute seulement sur 127.0.0.1, exige un jeton, et n'accepte que les étapes de la liste.
"""
import contextlib, hmac, json, re, secrets, subprocess, sys, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import veille as v

PORT = 8787
JETON = v.DONNEES / ".jeton_atelier"
# Deux verrous, pour préparer un lien pendant que l'IA rédige le précédent. Qui a besoin des deux prend SUITE d'abord.
LOCAL = v.LOURD  # télécharger, transcrire, lire l'écran : la transcription prend 2 Go de mémoire
SUITE = threading.RLock()  # rédiger, vérifier, envoyer
PRETS = {}  # lien -> dossier, une fois tout préparé


def jeton():
    if not JETON.exists():
        v.DONNEES.mkdir(exist_ok=True); JETON.touch(0o600); JETON.write_text(secrets.token_urlsafe(32))
    return JETON.read_text().strip()


def lourde(nom, d):
    if (d / f"{nom}.json").exists():
        return
    r = subprocess.run([sys.executable, str(v.ICI / "veille.py"), "--etape", nom, d.name], capture_output=True, text=True, timeout=1200, check=False)
    if r.returncode or not (d / f"{nom}.json").exists():
        raise RuntimeError(f"{nom} : " + (r.stderr.strip().splitlines() or ["échec"])[-1][:200])


def suite(d):
    """Lit un petit lot d'images en priorité basse. Le verrou est rendu entre deux lots : un nouveau lien passe devant."""
    with LOCAL:
        r = subprocess.run(["nice", "-n", "15", sys.executable, str(v.ICI / "veille.py"), "--etape", "suite", d.name], capture_output=True, text=True, timeout=1200, check=False)
    if r.returncode:
        raise RuntimeError("lecture des images : " + (r.stderr.strip().splitlines() or ["échec"])[-1][:200])
    return int(r.stdout.split()[-1])


def resume(d):
    b = v.lire(d / "brut.json") or {}
    return dict(id=d.name, modele=b.get("modele"), provisoire=b.get("provisoire", False), fiches=[f["nom"] for f in b.get("fiches", [])])


def pret(lien):
    d = PRETS.get(lien)
    return d if d and all((d / f"{n}.json").exists() for n in ("meta", "voix", "ecran")) else None


def verrou(nom, p):
    """Une étape déjà faite n'attend pas derrière la préparation du lien suivant."""
    if nom not in ("recuperer", "voix", "ecran"):
        return SUITE
    fait = pret(p.get("lien")) if nom == "recuperer" else (v.DONNEES / str(p.get("id")) in PRETS.values())
    return contextlib.nullcontext() if fait else LOCAL


def etape(nom, p, envoyer):
    """Exécute une étape et renvoie ce que n8n affichera."""
    with verrou(nom, p):
        if nom == "recuperer":
            d = pret(p.get("lien")) or v.recuperer(str(p.get("lien"))); m = v.lire(d / "meta.json")
            return dict(id=d.name, url=m["url"], createur=m["auteur"], description=(m["texte"] or "")[:300], duree=m["duree"])
        i = str(p.get("id"))
        d = v.DONNEES / i
        if not re.fullmatch(r"[\w-]{5,40}", i) or not (d / "meta.json").exists():
            raise ValueError("identifiant inconnu")
        if nom == "voix":
            lourde("voix", d); return dict(id=i, transcription=v.lire(d / "voix.json"))
        if nom == "ecran":
            lourde("ecran", d); return dict(id=i, texte_ecran=[" | ".join(e["lignes"]) for e in v.lire(d / "ecran.json") if e["lignes"]])
        if nom in ("perso", "openrouter", "opencode", "google", "brute"):
            getattr(v, nom)(d); return resume(d)
        if nom == "verifier":
            v.verifier(d); v.rendu()
            return dict(id=i, liens=[dict(nom=f["nom"], statut=f.get("statut_lien"), lien=f.get("lien")) for f in v.lire(d / "fiches.json")])
        if nom == "envoyer":
            return dict(id=i, envoye=envoyer(d, int(p.get("message") or 0)))
        raise ValueError("étape inconnue")


def preparer(lien):
    """Tout ce qui se fait sur ce PC : télécharger, transcrire, lire l'écran."""
    i = etape("recuperer", dict(lien=lien), None)["id"]
    for nom in ("voix", "ecran"):
        etape(nom, dict(id=i), None)
    if len(PRETS) > 200:
        PRETS.clear()
    PRETS[lien] = v.DONNEES / i
    return PRETS[lien]


def chaine(lien, message, envoyer):
    """Le même parcours, sans n8n."""
    d = preparer(lien)
    with SUITE:
        v.rediger(d)
    etape("verifier", dict(id=d.name), envoyer)
    etape("envoyer", dict(id=d.name, message=message), envoyer)
    return d


def servir(envoyer):
    attendu = jeton()

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            code, r = 200, None
            n = self.path.removeprefix("/etape/")
            if not hmac.compare_digest(self.headers.get("X-Veille", "").encode(), attendu.encode()):
                code, r = 403, dict(erreur="jeton refusé")
            else:
                try:
                    p = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 20000)))
                    r = etape(n, p, envoyer)
                except ValueError as e:
                    code, r = 400, dict(erreur=str(e)[:300])
                except Exception as e:  # l'erreur s'affiche dans n8n, qui passe au secours
                    code, r = 502, dict(erreur=f"{type(e).__name__}: {str(e)[:300]}")
            print("étape", n if code != 403 else "?", code, (r or {}).get("erreur", ""), flush=True)
            b = json.dumps(r, ensure_ascii=False).encode()
            self.send_response(code); self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

        def log_message(self, *a):
            pass

    threading.Thread(target=ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever, daemon=True).start()
