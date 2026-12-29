#!/usr/bin/env bash
# Installe les services de l'utilisateur avec les bons chemins. Aucun droit administrateur, rien n'est démarré.
set -euo pipefail
dossier=$(cd "$(dirname "$0")/.." && pwd)
cles=$(cd "$dossier" && .venv/bin/python -c 'import veille as v; from pathlib import Path; print(v.ICI / Path(v.REGLAGES["fichier_cles"]).expanduser())')
case "$dossier$cles" in
  *[!A-Za-z0-9/._-]*) echo "Chemin avec espace ou caractère spécial : déplace le projet ou le fichier de clés." >&2; exit 1 ;;
esac
cible="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
mkdir -p "$cible" "$dossier/donnees"
for f in veille-bot.service veille-n8n.path veille-n8n.service; do
  sed -e "s#@DOSSIER@#$dossier#g" -e "s#@CLES@#$cles#g" "$dossier/services/$f" > "$cible/$f"
  echo "installé : $cible/$f"
done
systemctl --user daemon-reload
echo "Bot :             systemctl --user enable --now veille-bot"
echo "n8n à la demande : systemctl --user enable --now veille-n8n.path"
