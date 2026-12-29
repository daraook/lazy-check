#!/usr/bin/env python3
"""Allume n8n quand le bot en a besoin, puis l'éteint après quelques minutes sans lien.

Lancé par veille-n8n.path dès que donnees/.n8n_voulu apparaît. Il tourne hors du bot, qui n'a donc
aucun droit sur Docker. Un n8n lancé à la main n'est jamais éteint.
"""
import signal, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import veille as v

DRAPEAU = v.DONNEES / ".n8n_voulu"
ALLUME = v.DONNEES / ".n8n_allume"  # heure de démarrage du n8n allumé par ce script
NOM = "veille-n8n"


def docker(*a):
    return subprocess.run(["docker", *a], capture_output=True, text=True, timeout=120, check=False)


def demarrage():
    """Heure de démarrage du conteneur, ou None s'il est éteint."""
    r = docker("inspect", "--format", "{{.State.Running}} {{.State.StartedAt}}", NOM)
    return r.stdout.split()[1] if r.stdout.startswith("true ") else None


def a_nous(debut):
    return bool(debut) and ALLUME.exists() and ALLUME.read_text() == debut


def main(pause=10):
    limite = float(v.REGLAGES.get("n8n_arret_min") or 15) * 60
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))  # extinction du PC : le drapeau est retiré quand même
    if not DRAPEAU.exists() or time.time() - DRAPEAU.stat().st_mtime > limite:  # oublié par une coupure de courant
        DRAPEAU.unlink(missing_ok=True)
        return 0
    try:
        DRAPEAU.write_text("pris")  # accusé de réception pour le bot
        if demarrage():
            print("n8n tourne déjà", flush=True)
        else:
            r = docker("start", NOM)
            debut = demarrage()
            if r.returncode or not debut:
                print("n8n ne démarre pas :", r.stderr.strip()[:300], flush=True)
                return 1
            ALLUME.write_text(debut)
            print("n8n allumé", flush=True)
        while DRAPEAU.exists() and time.time() - DRAPEAU.stat().st_mtime < limite:
            time.sleep(pause)
    finally:
        DRAPEAU.unlink(missing_ok=True)  # avant l'arrêt : un lien reçu maintenant relancera ce script
    if a_nous(demarrage()):
        docker("stop", NOM); ALLUME.unlink(missing_ok=True)
        print(f"n8n éteint après {limite / 60:g} min sans lien", flush=True)
    else:
        print("n8n lancé à la main ou déjà éteint : rien à faire", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
