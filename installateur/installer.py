#!/usr/bin/env python3
"""Installateur de lazy-check : vérifie, explique, installe, puis demande les clés.

Lancé par installer.sh. Ouvre une page dans le navigateur, servie par ce programme et visible de ce PC seulement.
Sans écran (ou avec --terminal), les mêmes étapes se suivent dans le terminal.

N'utilise que la bibliothèque standard, et une syntaxe lisible par Python 3.8 : il tourne AVANT que le reste soit installé.
"""
import argparse, getpass, hashlib, hmac, json, os, platform, re, secrets, shutil, subprocess, sys, threading, time
import urllib.error, urllib.parse, urllib.request, webbrowser, zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ICI = Path(__file__).resolve().parent
PROJET = ICI.parent
ATELIER = PROJET / ".installation"  # outils et téléchargements temporaires
PY = PROJET / ".venv/bin/python"
UNITE = "veille-bot"
SITE = "https://github.com/daraook/lazy-check"

TELEGRAM = "https://api.telegram.org"
OPENROUTER = "https://openrouter.ai/api/v1"
GOOGLE = "https://generativelanguage.googleapis.com/v1beta"

# Chaque fichier téléchargé est comparé à son empreinte : un fichier abîmé ou remplacé est refusé.
_PYPI = "https://files.pythonhosted.org/packages/"
UV = {
    "x86_64": (_PYPI + "82/2e/71128f4d8235d7d82560f0c9ab305f26880a2122e4402f464dff7aae14f1/uv-0.14.0-py3-none-manylinux2014_x86_64.manylinux_2_17_x86_64.whl",
               17846710, "db600d1278ae358b79cad74f956e1e147a9d234303dbf67c2749bb9f0446bb66"),
    "aarch64": (_PYPI + "c3/9c/539451da25a0501c0512317f41678d73a97601e29693ea0737a4b3967c24/uv-0.14.0-py3-none-manylinux2014_aarch64.manylinux_2_17_aarch64.musllinux_1_1_aarch64.whl",
                18352234, "8e0f49f43a6b8dffa1101e53543e751f8ef2b89e2554b820dfd556bc4a4ae3c3"),
}
_VOIX = "https://huggingface.co/istupakov/parakeet-tdt-0.6b-v3-onnx/resolve/14bad591109f9512ad41f964d38c55b3c5d4a67e/"
_SILENCE = "https://huggingface.co/istupakov/silero-vad-onnx/resolve/4eb445749f1adca3812a6a971e870c7d344d733d/"
MODELES = [
    (_VOIX + "config.json", "parakeet-v3/config.json", 221, "eaab520009b972fb278a2ecdadb80661031aac7d14cda8b23b6a89eefe1ddd1c"),
    (_VOIX + "vocab.txt", "parakeet-v3/vocab.txt", 93939, "d58544679ea4bc6ac563d1f545eb7d474bd6cfa467f0a6e2c1dc1c7d37e3c35d"),
    (_VOIX + "decoder_joint-model.int8.onnx", "parakeet-v3/decoder_joint-model.int8.onnx", 23543873, "4a4a463225c6fb65618ce2d26b4a38e825a372a170b7dcbc1cd23a3e6d6dc5b0"),
    (_SILENCE + "config.json", "silero/config.json", 30, "1094039d370c82889582ba739a3d1caac5754c8b3a17a66a534200c9f72086e2"),
    (_SILENCE + "silero_vad.onnx", "silero/silero_vad.onnx", 2204103, "f6f4407b41e05e277e7f5cfd9b9ae957b1dfe763c6076a934734c0b448e09b31"),
    (_VOIX + "encoder-model.int8.onnx", "parakeet-v3/encoder-model.int8.onnx", 636386400, "9aae7296cc0207f48dab8f983a8a359ec21cf7bdc224d0e70af1a817681cc441"),
]
PAQUETS = {  # gestionnaire -> commande administrateur
    "apt-get": "apt-get update; DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends ffmpeg",
    "dnf": "dnf install -y ffmpeg-free || dnf install -y ffmpeg",
    "pacman": "pacman -S --noconfirm --needed ffmpeg",
    "zypper": "zypper --non-interactive install ffmpeg",
}


class Souci(Exception):
    """Un problème expliqué avec des mots simples, à montrer tel quel."""


# ---------- outils ----------
def mo(octets):
    return "{:.0f} Mo".format(octets / 1e6) if octets < 1e9 else "{:.1f} Go".format(octets / 1e9).replace(".", ",")


def sortie(commande, delai=30, **k):
    """Lance une commande courte. Renvoie (code, texte) ; un programme absent donne le code 127."""
    try:
        r = subprocess.run(commande, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, timeout=delai, check=False, **k)
        return r.returncode, r.stdout.decode("utf-8", "replace").strip()
    except FileNotFoundError:
        return 127, ""
    except subprocess.TimeoutExpired:
        return 124, "délai dépassé"


def dire_lignes(commande, journal, **k):
    """Lance une commande longue et recopie ce qu'elle dit dans les détails techniques. Renvoie son code."""
    journal("$ " + " ".join(commande))
    try:
        p = subprocess.Popen(commande, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, **k)
    except FileNotFoundError:
        return 127
    with p.stdout:
        for ligne in p.stdout:
            if ligne.strip():
                journal(ligne.decode("utf-8", "replace").strip())
    return p.wait()


def http_json(url, entetes=None, corps=None, delai=25):
    """Appelle une API. Renvoie (code, réponse). Les messages d'erreur ne citent jamais l'adresse : elle peut contenir un jeton."""
    r = urllib.request.Request(url, json.dumps(corps).encode() if corps is not None else None,
                               dict({"Content-Type": "application/json", "User-Agent": "lazy-check"}, **(entetes or {})))
    try:
        with urllib.request.urlopen(r, timeout=delai) as f:  # nosec B310 - adresses fixes, en https
            return f.status, json.loads(f.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except ValueError:
            return e.code, {}
    except (OSError, ValueError):
        raise Souci("Pas de réponse d'Internet. Vérifie ta connexion, puis réessaie.") from None


def empreinte(fichier):
    h = hashlib.sha256()
    with open(str(fichier), "rb") as f:
        for bloc in iter(lambda: f.read(1 << 20), b""):
            h.update(bloc)
    return h.hexdigest()


def telecharger(url, cible, taille, attendue, avance=lambda octets: None, patience=8):
    """Télécharge en reprenant là où ça s'est arrêté. Abandonne après plusieurs essais sans un seul octet reçu."""
    cible.parent.mkdir(parents=True, exist_ok=True)
    partiel = cible.with_name(cible.name + ".part")
    vides = 0
    while True:
        deja = partiel.stat().st_size if partiel.exists() else 0
        if deja > taille:
            partiel.unlink(); deja = 0
        if deja == taille:
            break
        recu = 0
        try:
            r = urllib.request.Request(url, headers={"User-Agent": "lazy-check", "Range": "bytes={}-".format(deja)})
            with urllib.request.urlopen(r, timeout=60) as f:  # nosec B310 - adresses fixes, en https
                if f.status != 206:
                    deja = 0  # le serveur renvoie tout depuis le début
                with open(str(partiel), "ab" if deja else "wb") as s:
                    while deja + recu <= taille:
                        bloc = f.read1(1 << 16)
                        if not bloc:
                            break
                        s.write(bloc); recu += len(bloc); avance(deja + recu)
        except urllib.error.HTTPError as e:
            if e.code in (403, 404, 410):
                raise Souci("Un fichier n'est plus disponible (HTTP {}). Signale-le sur {}/issues".format(e.code, SITE)) from None
        except OSError:
            pass
        vides = 0 if recu else vides + 1
        if vides >= patience:
            raise Souci("Le téléchargement n'avance plus. Ce qui est déjà reçu est gardé : vérifie ta connexion, puis reprends.")
        if vides:
            time.sleep(min(2 * vides, 10))
    if empreinte(partiel) != attendue:
        partiel.unlink()
        raise Souci("Le fichier reçu n'est pas celui attendu : je l'ai supprimé par sécurité. Réessaie.")
    os.replace(str(partiel), str(cible))


# ---------- réglages et clés ----------
def reglages():
    r = json.loads((PROJET / "reglages.json").read_text(encoding="utf-8"))
    local = PROJET / "reglages.local.json"
    if local.exists():
        r.update(json.loads(local.read_text(encoding="utf-8")))
    return r


def fichier_cles():
    return PROJET / Path(reglages()["fichier_cles"]).expanduser()


LIGNE = re.compile(r"\s*(?:export\s+)?(\w+)\s*=\s*(.*)$")


def lire_cle(nom):
    p = fichier_cles()
    if not p.is_file():
        return ""
    v = [m.group(2).strip().strip("'\"") for m in map(LIGNE.match, p.read_text(encoding="utf-8").splitlines()) if m and m.group(1) == nom]
    return v[-1] if v else ""


def ecrire_cle(nom, valeur):
    """Change une seule ligne du fichier de clés. Le reste est gardé tel quel, et toi seul peux le lire."""
    if not re.match(r"[\x21-\x7e]{1,400}\Z", valeur) or re.search(r"[\"'#\\]", valeur):
        raise Souci("Cette valeur contient un caractère inattendu. Recopie-la sans espace ni guillemet.")
    p = Path(os.path.realpath(str(fichier_cles())))
    source = p if p.is_file() else PROJET / ".env.example"
    lignes = source.read_text(encoding="utf-8").splitlines()
    ou = [i for i, l in enumerate(lignes) if (LIGNE.match(l) or [None, None])[1] == nom]
    if ou:
        lignes[ou[-1]] = "{}={}".format(nom, valeur)  # clé en double : la dernière ligne l'emporte
    else:
        lignes.append("{}={}".format(nom, valeur))
    tmp = p.with_name(p.name + ".tmp")
    if tmp.exists():
        tmp.unlink()
    with os.fdopen(os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
        f.write("\n".join(lignes) + "\n")
    os.replace(str(tmp), str(p))


def telegram(jeton, methode, **p):
    code, r = http_json("{}/bot{}/{}".format(TELEGRAM, jeton, methode), corps=p)
    return code, r.get("result")


# ---------- étapes ----------
class Etape:
    """Une étape : ce qu'elle est, pourquoi, ce qu'elle change sur le PC ; puis verifier() et faire()."""
    id = titre = pourquoi = action = bouton = ""
    change = ()       # lignes « ce qui va se passer »
    admin = False
    champs = ()       # valeurs demandées à la personne
    facultatif = ""   # texte du bouton pour passer, si c'est permis

    def __init__(self):
        self.etat, self.message, self.avance, self.journal, self.extra = "attente", "", None, [], {}

    def noter(self, ligne):
        self.journal.append(str(ligne)[:400])
        del self.journal[:-200]

    def verifier(self):
        """Renvoie (prêt ?, message)."""
        raise NotImplementedError

    def faire(self, valeurs):
        raise NotImplementedError

    def garde(self):
        """Y a-t-il déjà quelque chose à revérifier ou à garder ?"""
        return True

    def fiche(self):
        return dict(id=self.id, titre=self.titre, pourquoi=self.pourquoi, change=list(self.change), admin=self.admin, bouton=self.bouton,
                    champs=[dict(c) for c in self.champs], facultatif=self.facultatif, etat=self.etat, message=self.message,
                    garde=self.garde(), avance=self.avance, journal=self.journal[-60:], extra=self.extra)


class Ordinateur(Etape):
    id, titre, bouton = "pc", "Ton ordinateur", "Vérifier à nouveau"
    pourquoi = "Je regarde si lazy-check peut tourner ici. Cette étape ne change rien sur ton PC."

    def verifier(self):
        if sys.platform != "linux" or platform.machine() not in UV:
            raise Souci("lazy-check demande Linux sur un processeur 64 bits Intel, AMD ou ARM. Ici : {} {}.".format(platform.system(), platform.machine()))
        if platform.libc_ver()[0] != "glibc":
            raise Souci("Ta distribution n'utilise pas glibc (Alpine, par exemple) : les bibliothèques nécessaires n'existent pas pour elle.")
        with open("/proc/meminfo", encoding="ascii") as f:
            ram = int(re.search(r"MemTotal:\s+(\d+)", f.read()).group(1)) * 1024
        manque = (0 if PY.exists() else 1.1e9) + (0 if modeles_presents() else 0.7e9) + (0 if shutil.which("ffmpeg") else 0.6e9)
        libre = shutil.disk_usage(str(PROJET)).free
        if libre < manque + 0.3e9:
            raise Souci("Il reste {} sur le disque, il en faut {}. Libère de la place, puis vérifie à nouveau.".format(mo(libre), mo(manque + 0.3e9)))
        m = "Linux 64 bits, {} de mémoire, {} libres sur le disque.".format(mo(ram), mo(libre))
        if ram < 5.5e9:
            m += " C'est peu de mémoire : ferme les gros programmes pendant qu'une vidéo est traitée."
        return True, m

    def faire(self, valeurs):
        pass


class Ffmpeg(Etape):
    id, titre, bouton, admin = "ffmpeg", "ffmpeg, pour ouvrir les vidéos", "Installer ffmpeg", True
    pourquoi = "ffmpeg sépare le son et les images d'une vidéo. C'est un logiciel libre très répandu, fourni par ta distribution."
    change = ("Ton système va demander ton mot de passe : lazy-check ne le voit pas.",
              "Le paquet ffmpeg est installé pour tout le PC, comme depuis la logithèque.",
              "Taille : de 10 à 600 Mo sur le disque, selon ce que tu as déjà.")
    terminal = False

    def gestionnaire(self):
        return next((g for g in PAQUETS if shutil.which(g)), None)

    def a_la_main(self):
        g = self.gestionnaire()
        return "sudo sh -c '{}'".format(PAQUETS[g]) if g else ""

    def verifier(self):
        self.extra = {"commande": self.a_la_main()}
        if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
            return False, "ffmpeg n'est pas installé."
        _, t = sortie(["ffmpeg", "-hide_banner", "-decoders"])
        absents = [n for n, motif in (("H.264", r"\s(lib\w*)?h264\s"), ("H.265", r"\shevc\s"), ("AAC", r"\saac\s")) if not re.search(motif, t)]
        if absents:
            self.extra["commande"] = ""
            return False, ("ffmpeg est là, mais sans {} : beaucoup de vidéos resteraient illisibles. Ta distribution le fournit en version réduite. "
                           "Installe la version complète (sur Fedora, dépôt RPM Fusion ; sur openSUSE, dépôt Packman), puis vérifie à nouveau.").format(" ni ".join(absents))
        return True, "ffmpeg est installé et lit les formats courants."

    def faire(self, valeurs):
        g = self.gestionnaire()
        if not g:
            raise Souci("Je ne connais pas l'outil d'installation de ta distribution. Installe « ffmpeg » depuis ta logithèque, puis vérifie à nouveau.")
        if self.terminal:  # mot de passe demandé dans le terminal
            code = subprocess.run(["sudo", "sh", "-c", PAQUETS[g]], check=False).returncode
        else:
            self.message = "Regarde ton écran : une fenêtre du système demande ton mot de passe."
            code = dire_lignes(["pkexec", "sh", "-c", PAQUETS[g]], self.noter)
        if code == 126:
            raise Souci("Tu as fermé la demande de mot de passe : rien n'a été installé.")
        if code:
            raise Souci("L'installation n'a pas abouti. Tu peux copier la commande ci-dessous dans un terminal, puis vérifier à nouveau.")


def environnement():
    e = dict(os.environ, UV_PYTHON_INSTALL_DIR=str(PROJET / ".python"), UV_CACHE_DIR=str(ATELIER / "cache"), UV_NO_CONFIG="1", UV_HTTP_TIMEOUT="300", NO_COLOR="1")
    for k in ("VIRTUAL_ENV", "PYTHONHOME", "PYTHONPATH"):
        e.pop(k, None)
    return e


class Python(Etape):
    id, titre, bouton = "python", "Python, réservé à lazy-check", "Installer Python"
    pourquoi = "lazy-check est écrit en Python. Il reçoit sa propre copie, pour ne jamais toucher à celle de ton système."
    change = ("Téléchargement d'environ 50 Mo : l'outil uv (Astral), puis Python 3.13.",
              "Tout est rangé dans le dossier de lazy-check, rien ailleurs.")

    def verifier(self):
        code, t = sortie([str(PY), "-c", "import sys; print('%d.%d.%d' % sys.version_info[:3]); sys.exit(sys.version_info < (3, 12))"])
        return code == 0, "Python {} est prêt.".format(t) if code == 0 else "Python 3.12 ou plus manque dans le dossier de lazy-check."

    def faire(self, valeurs):
        uv = obtenir_uv(self)
        self.message = "Téléchargement de Python…"
        if dire_lignes([str(uv), "python", "install", "3.13", "--no-bin"], self.noter, env=environnement()):
            raise Souci("Python n'a pas pu être téléchargé. Vérifie ta connexion, puis réessaie.")
        if dire_lignes([str(uv), "venv", "--clear", "--managed-python", "--python", "3.13", str(PROJET / ".venv")], self.noter, env=environnement()):
            raise Souci("Python est téléchargé, mais n'a pas pu être préparé. Les détails techniques disent pourquoi.")


def obtenir_uv(etape):
    """uv installe Python et les bibliothèques. Il reste dans .installation/, effacé à la fin."""
    uv = ATELIER / "uv"
    if uv.exists():
        return uv
    url, taille, attendue = UV[platform.machine()]
    etape.message = "Téléchargement de l'outil uv…"

    def avance(octets):
        etape.avance = octets / taille
    telecharger(url, ATELIER / "uv.whl", taille, attendue, avance)
    etape.avance = None
    with zipfile.ZipFile(str(ATELIER / "uv.whl")) as z:
        nom = next(n for n in z.namelist() if n.endswith(".data/scripts/uv"))
        tmp = ATELIER / "uv.tmp"
        tmp.write_bytes(z.read(nom))
    tmp.chmod(0o700)
    os.replace(str(tmp), str(uv))
    (ATELIER / "uv.whl").unlink()
    return uv


CONTROLE = """
import sys
from importlib.metadata import version, PackageNotFoundError
for l in open(sys.argv[1]):
    if "==" not in l: continue
    n, v = l.strip().split("==")
    try:
        if version(n) != v: sys.exit(n + " est en version " + version(n) + " au lieu de " + v)
    except PackageNotFoundError: sys.exit(n + " manque")
import cv2, curl_cffi, lxml, onnx_asr, onnxruntime, rapidocr, scrapling, yt_dlp
"""


class Bibliotheques(Etape):
    id, titre, bouton = "libs", "Les bibliothèques", "Installer les bibliothèques"
    pourquoi = "Ce sont les briques qui téléchargent la vidéo, écoutent la voix et lisent le texte à l'écran. Toutes sont libres et gratuites."
    change = ("Téléchargement d'environ 250 Mo depuis PyPI, le dépôt officiel de Python.",
              "Tout est rangé dans le dossier de lazy-check : environ 500 Mo une fois installé.",
              "Si la connexion coupe, ce qui est déjà reçu est gardé.")

    def verifier(self):
        if not PY.exists():
            return False, "À installer après Python."
        code, t = sortie([str(PY), "-c", CONTROLE, str(PROJET / "requirements.txt")], delai=180)
        if code:
            self.noter(t)
        return code == 0, "Toutes les bibliothèques répondent." if code == 0 else "Des bibliothèques manquent ou ne sont pas à la bonne version."

    def faire(self, valeurs):
        uv = obtenir_uv(self)
        self.message = "Téléchargement des bibliothèques. Sur une connexion lente, cela peut prendre un long moment."
        for essai in range(4):
            if essai:
                self.noter("Connexion coupée : nouvel essai ({}/4)".format(essai + 1)); time.sleep(3)
            if not dire_lignes([str(uv), "pip", "install", "--python", str(PY), "--only-binary", ":all:", "-r", str(PROJET / "requirements.txt")], self.noter, env=environnement()):
                break
        else:
            raise Souci("Les bibliothèques ne sont pas toutes arrivées. Ce qui est reçu est gardé : vérifie ta connexion, puis réessaie.")
        shutil.rmtree(str(ATELIER / "cache"), ignore_errors=True)  # copies de téléchargement, devenues inutiles


def modeles_presents():
    d = PROJET / "modeles"
    return all((d / nom).is_file() and (d / nom).stat().st_size == taille for _, nom, taille, _ in MODELES)


class Modeles(Etape):
    id, titre, bouton = "modeles", "Le modèle qui écoute la voix", "Télécharger le modèle"
    pourquoi = "Il transforme la parole en texte, directement sur ton PC : le son de tes vidéos ne part nulle part."
    change = ("Téléchargement de 662 Mo depuis Hugging Face, une seule fois. C'est l'étape la plus longue.",
              "Rangé dans le dossier « modeles » de lazy-check.",
              "Chaque fichier est comparé à son empreinte officielle. Si la connexion coupe, le téléchargement reprend où il en était.")

    def verifier(self):
        return (True, "Le modèle est présent.") if modeles_presents() else (False, "Le modèle manque ou est incomplet.")

    def faire(self, valeurs):
        total = sum(t for _, _, t, _ in MODELES)
        fait, debut, depart = 0, time.time(), None
        for url, nom, taille, attendue in MODELES:
            cible = PROJET / "modeles" / nom
            if not (cible.is_file() and cible.stat().st_size == taille and empreinte(cible) == attendue):
                self.noter("Téléchargement de " + nom)

                def avance(octets, base=fait):
                    nonlocal depart
                    recu = base + octets
                    if depart is None:
                        depart = recu
                    self.avance = recu / total
                    vitesse = (recu - depart) / max(time.time() - debut, 1)
                    reste = (total - recu) / vitesse / 60 if vitesse > 1000 else None
                    self.message = "{} sur {}{}".format(mo(recu), mo(total), "" if reste is None or time.time() - debut < 5 else
                                                        ", encore moins d'une minute" if reste < 1 else ", encore {:.0f} min environ".format(reste))
                telecharger(url, cible, taille, attendue, avance)
            fait += taille
        self.avance = None


class Jeton(Etape):
    id, titre, bouton = "bot", "Ton bot Telegram", "Vérifier ce jeton"
    pourquoi = "C'est à lui que tu enverras tes liens, et c'est lui qui te répondra. Telegram te le crée gratuitement, en une minute."
    change = ("Dans Telegram, ouvre @BotFather et envoie-lui /newbot.",
              "Choisis un nom, puis un identifiant qui finit par « bot ».",
              "BotFather te donne un jeton, du type 123456789:AAH… : copie-le ici.",
              "Le jeton est vérifié auprès de Telegram, puis rangé sur ton PC dans un fichier que toi seul peux lire.")
    champs = (dict(nom="jeton", libelle="Jeton du bot", secret=True),)
    extra_lien = {"lien": "https://t.me/BotFather", "texte_lien": "Ouvrir BotFather"}

    def verifier(self):
        self.extra = dict(self.extra_lien)
        j = lire_cle("TELEGRAM_BOT_TOKEN")
        if not j:
            return False, ""
        return True, "Bot relié : @" + self.nom(j)

    def garde(self):
        return bool(lire_cle("TELEGRAM_BOT_TOKEN"))

    def nom(self, jeton):
        code, r = telegram(jeton, "getMe")
        if code in (401, 404):
            raise Souci("Telegram ne reconnaît pas ce jeton. Recopie-le en entier depuis BotFather.")
        if code != 200 or not r:
            raise Souci("Telegram répond mal (HTTP {}). Réessaie dans un instant.".format(code))
        return r["username"]

    def faire(self, valeurs):
        j = (valeurs.get("jeton") or "").strip()
        if not re.match(r"\d{5,}:[\w-]{30,}\Z", j, re.ASCII):
            raise Souci("Ce n'est pas un jeton de bot. Il commence par des chiffres, puis deux-points, puis une longue suite de lettres.")
        self.nom(j)
        if j != lire_cle("TELEGRAM_BOT_TOKEN"):
            ecrire_cle("TELEGRAM_BOT_TOKEN", j)


class Compte(Etape):
    id, titre, bouton = "compte", "Ton compte Telegram", "Trouver mon compte"
    pourquoi = "Le bot n'obéira qu'à toi. Pour te reconnaître, il lui faut ton identifiant Telegram : un nombre, que je trouve tout seul."
    change = ("Je te donne un code à usage unique, à envoyer à ton bot depuis ton téléphone ou ce PC.",
              "Je lis ton message, je te montre le nom du compte, et tu confirmes que c'est bien toi.",
              "Seul le numéro du compte est gardé, sur ton PC.")
    attente_max = 600

    def __init__(self):
        super().__init__()
        self.stop = threading.Event()

    def garde(self):
        return bool(lire_cle("ID_TELEGRAM"))

    def verifier(self):
        i = lire_cle("ID_TELEGRAM")
        if not i:
            return False, ""
        if not re.match(r"\d{3,}\Z", i, re.ASCII):
            return False, "L'identifiant déjà enregistré n'est pas un nombre : refaisons cette étape."
        return True, "Le bot n'obéit qu'au compte {}.".format(i)

    def faire(self, valeurs):
        if valeurs.get("confirme"):
            trouve = self.extra.get("trouve")
            if not trouve:
                raise Souci("Le code a expiré : recommence cette étape.")
            ecrire_cle("ID_TELEGRAM", str(trouve["id"]))
            self.extra = {}
            return
        self.stop.clear()
        jeton = lire_cle("TELEGRAM_BOT_TOKEN")
        if not jeton:
            raise Souci("Relie d'abord ton bot, à l'étape précédente.")
        code, moi = telegram(jeton, "getMe")
        if code != 200 or not moi:
            raise Souci("Telegram ne répond pas pour ce bot. Reviens à l'étape précédente.")
        if service_ici() and sortie(["systemctl", "--user", "is-active", UNITE])[1] == "active":
            self.noter("Le bot est arrêté le temps de trouver ton compte. Il sera relancé à l'étape « Démarrage ».")
            sortie(["systemctl", "--user", "stop", UNITE], delai=60)
        secret = "{:08d}".format(secrets.randbelow(10 ** 8))
        self.extra = {"code": secret, "bot": moi["username"], "lien": "https://t.me/{}?start={}".format(moi["username"], secret), "texte_lien": "Ouvrir mon bot"}
        self.message = "J'attends ton message…"
        suite, fin = None, time.time() + self.attente_max
        while time.time() < fin and not self.stop.is_set():
            p = {"allowed_updates": ["message"]}
            if suite:
                p["offset"] = suite
            try:
                code, recus = telegram(jeton, "getUpdates", **p)
            except Souci:
                self.message = "Connexion coupée, je réessaie…"; self.stop.wait(4); continue
            if code == 409:
                raise Souci("Un autre programme utilise déjà ce bot. Crée un bot réservé à lazy-check avec BotFather, puis reviens à l'étape précédente.")
            self.message = "J'attends ton message…"
            for u in recus or []:
                m = u.get("message") or {}
                qui, ou = m.get("from") or {}, m.get("chat") or {}
                if ou.get("type") == "private" and ou.get("id") == qui.get("id") and (m.get("text") or "").split()[-1:] == [secret]:
                    try:
                        telegram(jeton, "getUpdates", offset=u["update_id"] + 1)  # lu : le bot n'aura pas à le traiter
                    except Souci:
                        pass
                    self.extra = {"trouve": {"id": qui["id"], "nom": " ".join(filter(None, (qui.get("first_name"), qui.get("last_name")))), "pseudo": qui.get("username") or ""}}
                    return
            if len(recus or []) >= 100:
                suite = recus[-1]["update_id"] + 1  # de vieux messages cachent les nouveaux
            self.stop.wait(2)
        self.extra = {}
        raise Souci("Je n'ai pas reçu le code. Recommence quand tu veux.")


class Ia(Etape):
    id, titre, bouton = "ia", "L'IA qui rédige tes fiches", "Vérifier cette clé"
    pourquoi = "Elle lit le texte de la vidéo et rédige la fiche. Une seule clé suffit, et les deux services proposent une offre gratuite."
    change = ("Choisis un service, ouvre sa page, crée un compte et une clé, puis colle-la ici.",
              "La clé est essayée avec une question d'une ligne, puis rangée sur ton PC dans un fichier que toi seul peux lire.",
              "L'IA recevra le texte de tes vidéos et jusqu'à 6 images. Une offre gratuite peut conserver ce qu'elle reçoit.")
    champs = (dict(nom="service", libelle="Service", choix=[["openrouter", "OpenRouter (conseillé)"], ["google", "Google Gemini"]]),
              dict(nom="cle", libelle="Clé d'API", secret=True))
    facultatif = "Passer : je réglerai mon IA moi-même"
    extra_liens = {"liens": {"openrouter": "https://openrouter.ai/settings/keys", "google": "https://aistudio.google.com/apikey"}}

    def garde(self):
        return bool(lire_cle("OPENROUTER_API_KEY") or lire_cle(self.nom_google()))

    def nom_google(self):
        return reglages().get("cle_google") or "GOOGLE_API_KEY"

    def verifier(self):
        self.extra = dict(self.extra_liens)
        r = reglages()
        if (r.get("api_perso") or {}).get("url") or r.get("agent"):
            return True, "Tu as réglé ta propre IA dans reglages.local.json."
        souci = None
        for service, nom in (("openrouter", "OPENROUTER_API_KEY"), ("google", self.nom_google())):
            c = lire_cle(nom)
            if c:
                try:
                    self.valide(service, c)
                    return True, "La clé {} est acceptée.".format("OpenRouter" if service == "openrouter" else "Google")
                except Souci as x:  # une vieille clé morte ne doit pas bloquer une bonne clé
                    souci = souci or x
        if souci:
            raise souci
        return False, ""

    def valide(self, service, cle):
        if service == "openrouter":
            code, r = http_json(OPENROUTER + "/key", {"Authorization": "Bearer " + cle})
        else:
            code, r = http_json(GOOGLE + "/models?pageSize=1", {"x-goog-api-key": cle})
        if code in (400, 401, 403):
            raise Souci("Ce service refuse la clé. Vérifie que tu l'as copiée en entier et que tu as choisi le bon service.")
        if code != 200:
            raise Souci("Le service répond mal (HTTP {}). Réessaie dans un instant.".format(code))

    def essai(self, service, cle):
        """Une vraie question, très courte. Renvoie une remarque si l'IA n'a pas répondu, sinon rien."""
        r = reglages()
        try:
            if service == "openrouter":
                code, d = http_json(OPENROUTER + "/chat/completions", {"Authorization": "Bearer " + cle},
                                    dict(model=r["modeles"][0], messages=[dict(role="user", content="Réponds seulement : ok")], max_tokens=200), delai=90)
            else:
                code, d = http_json("{}/models/{}:generateContent".format(GOOGLE, r["google_modeles"][0]), {"x-goog-api-key": cle},
                                    dict(contents=[dict(parts=[dict(text="Réponds seulement : ok")])]), delai=90)
        except Souci:
            return "L'IA n'a pas répondu à temps cette fois. Le bot réessaiera tout seul."
        if code == 200 and not d.get("error"):
            return ""
        erreur = d.get("error") or {}
        detail = str(erreur.get("message") or "")[:200] if isinstance(erreur, dict) else ""
        self.noter("Essai de l'IA : HTTP {} {}".format(code, detail))
        if code == 404 and "polic" in detail.lower():
            raise Souci("Ta clé est bonne, mais ton compte OpenRouter refuse les modèles gratuits. Autorise-les sur openrouter.ai/settings/privacy, puis réessaie.")
        if code == 429:
            return "L'IA gratuite est saturée en ce moment. C'est courant : le bot réessaiera tout seul."
        return "L'IA a répondu par une erreur (HTTP {}). Le premier essai dira si cela dure.".format(code)

    def faire(self, valeurs):
        service, cle = valeurs.get("service"), (valeurs.get("cle") or "").strip()
        if service not in ("openrouter", "google"):
            raise Souci("Choisis d'abord un service.")
        if len(cle) < 20:
            raise Souci("Cette clé est trop courte. Copie-la en entier.")
        self.message = "Je vérifie la clé, puis je pose une question d'une ligne à l'IA…"
        self.valide(service, cle)
        remarque = self.essai(service, cle)
        ecrire_cle("OPENROUTER_API_KEY" if service == "openrouter" else self.nom_google(), cle)
        self.extra = dict(self.extra_liens, remarque=remarque)

    def passer(self):
        self.message = "Sans IA réglée, le bot enverra des fiches brutes. Le guide est dans docs/ia.md."


def unite():
    return Path(os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")) / "systemd/user" / (UNITE + ".service")


def service_ailleurs():
    """Dossier d'un autre lazy-check déjà installé comme service, sinon rien."""
    if not unite().is_file():
        return ""
    m = re.search(r"^WorkingDirectory=(.+)$", unite().read_text(encoding="utf-8"), re.M)
    return m.group(1) if m and Path(m.group(1)).resolve() != PROJET else ""


def service_ici():
    return unite().is_file() and not service_ailleurs()


class Demarrage(Etape):
    id, titre, bouton = "service", "Le démarrage automatique", "Démarrer le bot"
    pourquoi = "Le bot se lance avec ta session et attend tes liens en arrière-plan. Au repos, il prend environ 15 Mo de mémoire."
    change = ("Un petit fichier est ajouté dans ~/.config/systemd/user : c'est le démarrage automatique de Linux, pour ton compte seulement.",
              "Le bot tourne isolé : il ne voit pas le reste de ton dossier personnel.",
              "Il t'écrit un premier message sur Telegram.")
    champs = (dict(nom="permanent", libelle="Le garder actif même quand ma session est fermée", case=True),)
    observation = 20
    relance = False  # une clé vient de changer : le bot doit repartir pour la lire

    def verifier(self):
        ailleurs = service_ailleurs()
        self.extra = {"avertissement": "Un lazy-check est déjà installé dans {}. Si tu continues, c'est celui-ci qui démarrera à sa place. L'autre dossier n'est pas effacé.".format(ailleurs)} if ailleurs else {}
        if sortie(["systemctl", "--user", "show", "-p", "Version"])[0]:
            self.extra["commande"] = "cd {} && .venv/bin/python -u bot.py".format(PROJET)
            return False, "Ton système n'utilise pas systemd, ou ta session ne le permet pas. Tu peux lancer le bot à la main avec la commande ci-dessous."
        if ailleurs or not unite().is_file():
            return False, ""
        if self.relance:
            return False, "Un réglage a changé : il faut relancer le bot."
        actif = sortie(["systemctl", "--user", "is-active", UNITE])[1] == "active"
        return actif, "Le bot tourne." if actif else "Le bot est installé, mais arrêté."

    def relances(self):
        t = sortie(["systemctl", "--user", "show", UNITE, "-p", "NRestarts", "--value"])[1]
        return int(t) if t.isdigit() else 0

    def faire(self, valeurs):
        for n in ("TELEGRAM_BOT_TOKEN", "ID_TELEGRAM"):
            if not lire_cle(n):
                raise Souci("Il manque une étape : relie d'abord ton bot et ton compte Telegram.")
        if dire_lignes(["bash", str(PROJET / "services/installer.sh")], self.noter):
            raise Souci("Le démarrage automatique n'a pas pu être écrit. Les détails techniques disent pourquoi.")
        for c in (["enable", UNITE], ["restart", UNITE]):
            if dire_lignes(["systemctl", "--user"] + c, self.noter):
                raise Souci("Le bot n'a pas pu démarrer. Les détails techniques disent pourquoi.")
        if valeurs.get("permanent") and dire_lignes(["loginctl", "enable-linger"], self.noter):
            self.extra["remarque"] = "Ton système a refusé de garder le bot actif session fermée. Il démarrera avec ta session."
        avant = self.relances()
        for s in range(self.observation):  # un bot qui plante est relancé toutes les 15 s : on regarde assez longtemps
            self.message = "Le bot démarre. Je vérifie qu'il reste debout…"; self.avance = s / self.observation
            time.sleep(1)
        self.avance = None
        if self.relances() > avant or sortie(["systemctl", "--user", "is-active", UNITE])[1] != "active":
            self.noter(sortie(["journalctl", "--user", "-u", UNITE, "-n", "12", "--no-pager", "-o", "cat"], delai=40)[1])
            raise Souci("Le bot démarre puis s'arrête. Les détails techniques montrent son dernier message.")
        code, _ = telegram(lire_cle("TELEGRAM_BOT_TOKEN"), "sendMessage", chat_id=int(lire_cle("ID_TELEGRAM")),
                           text="✅ lazy-check est installé.\n\nPartage-moi le lien d'une vidéo courte : je te renvoie les fiches. La première prend quelques minutes.")
        if code != 200:
            raise Souci("Le bot tourne, mais ne peut pas t'écrire (HTTP {}). Ouvre-le dans Telegram, appuie sur Démarrer, puis réessaie.".format(code))
        self.relance = False


CLES = ("bot", "compte", "ia")


class Moteur:
    """Enchaîne les étapes : une seule à la fois, toujours vérifiée avant et après."""
    def __init__(self, etapes=None):
        self.etapes = etapes or [c() for c in (Ordinateur, Ffmpeg, Python, Bibliotheques, Modeles, Jeton, Compte, Ia, Demarrage)]
        self.verrou = threading.Lock()
        self.occupe, self.vu = False, time.time()

    def trouver(self, ident):
        return next((e for e in self.etapes if e.id == ident), None)

    def courante(self):
        return next((e for e in self.etapes if e.etat not in ("ok", "passee")), None)

    def controler(self, e):
        e.etat = "verification"
        try:
            pret, message = e.verifier()
        except Souci as x:
            pret, message = False, str(x)
            e.etat, e.message = "erreur", message
            return False
        except Exception as x:  # une vérification ratée ne doit pas figer la page
            e.noter("{}: {}".format(type(x).__name__, x)); e.etat, e.message = "erreur", "Cette vérification a échoué. Les détails techniques disent pourquoi."
            return False
        e.etat, e.message = ("ok" if pret else "manque"), message
        return pret

    def avancer(self):
        """Vérifie les étapes dans l'ordre et s'arrête à la première qui demande quelque chose."""
        for e in self.etapes:
            if e.etat not in ("ok", "passee") and not self.controler(e):
                return

    def executer(self, e, valeurs):
        e.etat, e.message, e.avance = "encours", "", None
        try:
            e.faire(valeurs)
        except Souci as x:
            e.etat, e.message, e.avance = "erreur", str(x), None
            return
        except Exception as x:
            e.noter("{}: {}".format(type(x).__name__, x))
            e.etat, e.message, e.avance = "erreur", "Quelque chose d'imprévu s'est produit. Les détails techniques disent quoi.", None
            return
        e.avance = None
        if e.extra.get("trouve"):
            e.etat, e.message = "confirmer", ""
            return
        remarque = e.extra.get("remarque")
        if self.controler(e):
            if remarque:
                e.message += " " + remarque
            if e.id in CLES:
                self.trouver("service").relance = True
                self.trouver("service").etat = "attente"
            self.avancer()
        elif e.etat == "manque":
            e.etat, e.message = "erreur", e.message or "L'étape est finie, mais le contrôle n'est pas bon. Réessaie."

    def lancer(self, f, *a):
        """Démarre une action en arrière-plan. Faux si une autre est déjà en cours."""
        with self.verrou:
            if self.occupe:
                return False
            self.occupe = True

        def un():
            try:
                f(*a)
            finally:
                self.occupe = False
        threading.Thread(target=un, daemon=True).start()
        return True

    def demander(self, action, ident, valeurs):
        """Une demande venue de la page : seuls ces mots sont compris, jamais une commande."""
        e = self.trouver(ident)
        if not e:
            return False
        possible = e is self.courante()
        if action == "faire" and possible:
            return self.lancer(self.executer, e, valeurs)
        if action == "verifier" and possible:
            return self.lancer(self.avancer)
        if action == "passer" and possible and e.facultatif:
            def passer():
                e.passer(); e.etat = "passee"; self.avancer()
            return self.lancer(passer)
        if action == "annuler" and e.id == "compte" and e.etat in ("encours", "confirmer"):
            e.stop.set()
            if e.etat == "confirmer":
                e.extra, e.etat, e.message = {}, "manque", ""
            return True
        if action == "changer" and e.id in CLES and e.etat in ("ok", "passee") and not self.occupe:
            i = self.etapes.index(e)
            for x in self.etapes[i:]:
                x.etat = "attente"
            e.etat, e.message = "manque", ""
            return True
        return False

    def image(self):
        c = self.courante()
        return dict(etapes=[e.fiche() for e in self.etapes], courante=c.id if c else None, occupe=self.occupe, dossier=str(PROJET), cles=str(fichier_cles()))


# ---------- page ----------
def serveur(moteur, port=0):
    """Page visible de ce PC seulement. Le jeton de l'adresse est exigé pour chaque demande."""
    jeton = secrets.token_urlsafe(24)
    fini = threading.Event()

    class Page(BaseHTTPRequestHandler):
        server_version, sys_version = "lazy-check", ""

        def log_message(self, *a):
            pass

        def repondre(self, code, corps=b"", genre="application/json", **entetes):
            self.send_response(code)
            self.send_header("Content-Type", genre + "; charset=utf-8")
            self.send_header("Content-Length", str(len(corps)))
            for k, v in dict({"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY"}, **entetes).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(corps)

        def permis(self):
            ici = "127.0.0.1:{}".format(self.server.server_address[1])
            if self.headers.get("Host") != ici or self.headers.get("Origin", "http://" + ici) != "http://" + ici:
                return False  # un autre site essaie de parler à cette page
            return hmac.compare_digest((self.headers.get("X-Jeton") or "").encode(), jeton.encode())

        def do_GET(self):
            if self.path == "/":
                if self.headers.get("Host") != "127.0.0.1:{}".format(self.server.server_address[1]):
                    return self.repondre(403)
                unique = secrets.token_urlsafe(16)
                h = (ICI / "page.html").read_text(encoding="utf-8").replace("@UNIQUE@", unique).encode()
                return self.repondre(200, h, "text/html", **{"Content-Security-Policy":
                                     "default-src 'none'; connect-src 'self'; img-src data:; style-src 'nonce-{0}'; script-src 'nonce-{0}'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'".format(unique)})
            if self.path != "/etat":
                return self.repondre(404)
            if not self.permis():
                return self.repondre(403)
            moteur.vu = time.time()
            self.repondre(200, json.dumps(moteur.image()).encode())

        def do_POST(self):
            if not self.permis():
                return self.repondre(403)
            try:
                n = int(self.headers.get("Content-Length") or 0)
                d = json.loads(self.rfile.read(n)) if 0 < n < 5000 else None
                valeurs = {str(k): v for k, v in (d.get("valeurs") or {}).items() if isinstance(v, (str, bool))}
                action, etape = str(d.get("action")), str(d.get("etape"))
            except (ValueError, AttributeError):
                return self.repondre(400)
            if action == "fin":
                self.repondre(200, b"{}")
                return fini.set()
            self.repondre(200 if moteur.demander(action, etape, valeurs) else 409, b"{}")

    s = ThreadingHTTPServer(("127.0.0.1", port), Page)
    s.daemon_threads = True
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s, "http://127.0.0.1:{}/#{}".format(s.server_address[1], jeton), fini


def par_page():
    moteur = Moteur()
    s, adresse, fini = serveur(moteur)
    moteur.lancer(moteur.avancer)
    print("\nL'installateur s'ouvre dans ton navigateur.\nS'il ne s'ouvre pas, copie cette adresse, sans la partager :\n\n  {}\n\nLaisse cette fenêtre ouverte jusqu'à la fin.".format(adresse), flush=True)
    threading.Thread(target=webbrowser.open, args=(adresse,), daemon=True).start()
    try:
        while not fini.wait(5):
            if time.time() - moteur.vu > 1800 and not moteur.occupe:
                print("Page fermée depuis 30 minutes : l'installateur s'arrête. Relance-le quand tu veux, il reprendra où il en était.")
                break
    except KeyboardInterrupt:
        print("\nArrêté. Relance l'installateur quand tu veux : il reprendra où il en était.")
    time.sleep(0.3)  # laisse partir la dernière réponse
    s.shutdown()
    bilan(moteur)


# ---------- terminal ----------
def demander(question, secret=False):
    try:
        return (getpass.getpass if secret else input)(question).strip()
    except EOFError:
        raise KeyboardInterrupt from None


def suivre(moteur, e, valeurs):
    """Exécute une étape en affichant son avancement."""
    dernier = ""
    moteur.lancer(moteur.executer, e, valeurs)
    while moteur.occupe:
        code = e.extra.get("code")
        m = "Envoie ce code à @{} : {}   (ou ouvre {})".format(e.extra.get("bot"), code, e.extra.get("lien")) if code else e.message
        if m and m != dernier and not (e.avance and dernier and int(time.time()) % 5):
            print("  " + m, flush=True); dernier = m
        time.sleep(0.5)


def par_terminal():
    Ffmpeg.terminal = True
    moteur = Moteur()
    print("\nInstallation de lazy-check\nRien n'est installé sans ton accord. Ctrl+C pour arrêter : tu pourras reprendre.\n")
    vues = set()
    moteur.avancer()
    while True:
        for e in moteur.etapes:
            if e.etat in ("ok", "passee") and e.id not in vues:
                vues.add(e.id); print("✓ {} : {}".format(e.titre, e.message))
        e = moteur.courante()
        if not e:
            break
        if e.etat == "confirmer":
            t = e.extra["trouve"]
            oui = demander("  Compte trouvé : {} {}. C'est bien toi ? [o/N] ".format(t["nom"], "@" + t["pseudo"] if t["pseudo"] else "")).lower().startswith("o")
            if oui:
                suivre(moteur, e, {"confirme": True})
            else:
                moteur.demander("annuler", e.id, {})
            continue
        print("\n→ {}\n  {}".format(e.titre, e.pourquoi))
        for l in e.change:
            print("  • " + l)
        for m in (e.etat != "erreur" and e.message, e.extra.get("avertissement"), e.extra.get("commande") and "Commande : " + e.extra["commande"], e.extra.get("lien")):
            if m:
                print("  " + m)
        valeurs = {}
        for c in e.champs:
            if c.get("case"):
                valeurs[c["nom"]] = demander("  {} ? [o/N] ".format(c["libelle"])).lower().startswith("o")
            elif c.get("choix"):
                for i, (_, texte) in enumerate(c["choix"], 1):
                    print("  {}. {}".format(i, texte))
                n = demander("  {} (1 à {}{}) : ".format(c["libelle"], len(c["choix"]), ", vide pour passer" if e.facultatif else ""))
                if not n and e.facultatif:
                    valeurs = None
                    break
                valeurs[c["nom"]] = c["choix"][int(n) - 1][0] if n in [str(i) for i in range(1, len(c["choix"]) + 1)] else ""
                print("  Page du service : " + e.extra.get("liens", {}).get(valeurs[c["nom"]], "-"))
            else:
                valeurs[c["nom"]] = demander("  {} (rien ne s'affiche pendant la saisie) : ".format(c["libelle"]), c.get("secret"))
        if valeurs is None:
            moteur.demander("passer", e.id, {})
            while moteur.occupe:
                time.sleep(0.1)
            continue
        if not [c for c in e.champs if not c.get("case")] and demander("  {} ? [O/n] ".format(e.bouton)).lower().startswith("n"):
            break
        suivre(moteur, e, valeurs)
        if e.etat == "erreur":
            print("  ✗ " + e.message)
            for l in e.journal[-5:]:
                print("    " + l)
    bilan(moteur)


def bilan(moteur):
    if moteur.courante() is None:
        shutil.rmtree(str(ATELIER), ignore_errors=True)  # outil d'installation, devenu inutile
        print("\nlazy-check est prêt. Partage une vidéo à ton bot.\nDossier : {}\nClés : {}".format(PROJET, fichier_cles()))


def main():
    a = argparse.ArgumentParser(description="Installe lazy-check pas à pas.")
    a.add_argument("--terminal", action="store_true", help="suivre les étapes dans le terminal, sans navigateur")
    o = a.parse_args()
    if os.geteuid() == 0:
        sys.exit("Lance l'installateur avec ton compte habituel, pas en administrateur : il demandera le mot de passe au bon moment.")
    if re.search(r"[^A-Za-z0-9/._-]", str(PROJET)):
        sys.exit("Le dossier « {} » contient un espace ou un accent. Lance plutôt installer.sh : il s'en occupe.".format(PROJET))
    try:
        if o.terminal or not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
            par_terminal()
        else:
            par_page()
    except KeyboardInterrupt:
        print("\nArrêté. Relance l'installateur quand tu veux : il reprendra où il en était.")


if __name__ == "__main__":
    main()
