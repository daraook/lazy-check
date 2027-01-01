#!/bin/sh
# Installe lazy-check. Deux façons de le lancer :
#   - depuis le dossier du projet : clic droit, « Exécuter comme un programme », ou ./installer.sh
#   - seul : il télécharge alors le projet dans ~/lazy-check
# Il ne demande aucun droit administrateur : seule l'étape ffmpeg en a besoin, et elle le dit.
set -eu

ARCHIVE="https://github.com/daraook/lazy-check/archive/refs/heads/main.tar.gz"

fin() {
  printf '\n%s\n' "$1" >&2
  # Lancé par un clic, la fenêtre se fermerait avant qu'on ait pu lire.
  if [ -t 0 ]; then printf '\nAppuie sur Entrée pour fermer. ' >&2; read -r _ || true; fi
  exit 1
}

[ "$(id -u)" -ne 0 ] || fin "Lance l'installateur avec ton compte habituel, sans sudo : il demandera le mot de passe au bon moment."

case "$HOME" in
  *[!A-Za-z0-9/._-]*) fin "Ton dossier personnel ($HOME) contient un espace ou un accent : le démarrage automatique ne le supporte pas encore." ;;
esac

ici=""
case "$0" in
  */*) ici=$(CDPATH='' cd "$(dirname "$0")" 2>/dev/null && pwd -P) || ici="" ;;
  *) [ -f "./installer.sh" ] && ici=$(pwd -P) ;;
esac
[ -n "$ici" ] && [ -f "$ici/installateur/installer.py" ] || ici=""
cible="$HOME/lazy-check"

if [ -z "$ici" ]; then
  if [ -f "$cible/installateur/installer.py" ]; then
    echo "lazy-check est déjà dans $cible : je reprends là."
  elif [ -e "$cible" ]; then
    fin "$cible existe déjà et ne contient pas l'installateur. Renomme ce dossier, puis recommence."
  else
    echo "Téléchargement de lazy-check dans $cible"
    tmp=$(mktemp -d "$HOME/.lazy-check.XXXXXX")
    trap 'rm -rf "$tmp"' EXIT
    if command -v curl >/dev/null 2>&1; then curl -fL --retry 3 --progress-bar -o "$tmp/projet.tar.gz" "$ARCHIVE" || fin "Téléchargement impossible. Vérifie ta connexion, puis recommence."
    elif command -v wget >/dev/null 2>&1; then wget -q -O "$tmp/projet.tar.gz" "$ARCHIVE" || fin "Téléchargement impossible. Vérifie ta connexion, puis recommence."
    else fin "Il manque curl ou wget pour télécharger lazy-check."
    fi
    mkdir "$tmp/projet"
    tar -xzf "$tmp/projet.tar.gz" -C "$tmp/projet" --strip-components=1 || fin "L'archive reçue est abîmée. Recommence."
    [ -f "$tmp/projet/installateur/installer.py" ] || fin "L'archive reçue est incomplète. Recommence."
    mv "$tmp/projet" "$cible"
    rm -rf "$tmp"; trap - EXIT
  fi
  ici=$cible
else
  case "$ici" in
    *[!A-Za-z0-9/._-]*)  # ~/Téléchargements, par exemple
      if [ -e "$cible" ] && [ ! -f "$cible/installateur/installer.py" ]; then
        fin "Ce dossier contient un espace ou un accent, et $cible est déjà pris. Renomme l'un des deux, puis recommence."
      fi
      if [ ! -e "$cible" ]; then
        echo "Le chemin « $ici » contient un espace ou un accent, que le démarrage automatique ne supporte pas."
        echo "Je copie lazy-check dans $cible. L'original n'est pas modifié."
        cp -R "$ici" "$cible.copie" && mv "$cible.copie" "$cible"
      else
        echo "Je continue avec le lazy-check déjà présent dans $cible."
      fi
      ici=$cible ;;
  esac
fi

command -v python3 >/dev/null 2>&1 || fin "Il manque Python 3. Installe le paquet « python3 » depuis ta logithèque, puis recommence."
python3 -c 'import sys; sys.exit(sys.version_info < (3, 8))' || fin "Ta version de Python 3 est trop ancienne : il faut au moins la 3.8 pour lancer l'installateur."

cd "$ici"
# « curl … | sh » occupe l'entrée : le mode terminal a besoin du clavier.
if [ ! -t 0 ] && (: </dev/tty) 2>/dev/null; then exec python3 installateur/installer.py "$@" </dev/tty; fi
exec python3 installateur/installer.py "$@"
