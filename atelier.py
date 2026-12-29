"""Petite API locale : une adresse par étape, appelée par les blocs du workflow n8n.

Écoute seulement sur 127.0.0.1, exige un jeton, et n'accepte que les étapes de la liste.
"""
import hmac, json, re, secrets, subprocess, sys, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import veille as v

PORT = 8787
JETON = v.DONNEES / ".jeton_atelier"
VERROU = threading.RLock()  # une seule étape à la fois : la transcription prend 2 Go de mémoire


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


def resume(d):
    b = v.lire(d / "brut.json") or {}
    return dict(id=d.name, modele=b.get("modele"), provisoire=b.get("provisoire", False), fiches=[f["nom"] for f in b.get("fiches", [])])


def etape(nom, p, envoyer):
    """Exécute une étape et renvoie ce que n8n affichera."""
    with VERROU:
        if nom == "recuperer":
            d = v.recuperer(str(p.get("lien"))); m = v.lire(d / "meta.json")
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


def chaine(lien, message, envoyer):
    """Le même parcours, sans n8n."""
    d = v.DONNEES / etape("recuperer", dict(lien=lien), envoyer)["id"]
    for nom in ("voix", "ecran"):
        etape(nom, dict(id=d.name), envoyer)
    with VERROU:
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
