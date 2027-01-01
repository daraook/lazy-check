# Dépannage

[← Retour au README](../README.md)

Commence par lire le journal : `journalctl --user -u veille-bot -n 50`, ou le terminal si tu lances le bot à la main.

| Message ou symptôme | Cause probable et solution |
|---|---|
| `fichier de clés introuvable` | crée `.env`, ou corrige `fichier_cles` |
| `TELEGRAM_BOT_TOKEN absent de ...` | ligne vide ou manquante dans le fichier de clés |
| Le bot ne répond pas | `ID_TELEGRAM` incorrect, ou bot arrêté |
| `Telegram : HTTP 409` | un autre programme utilise le même bot |
| Fiche « provisoire » | aucune IA n'a répondu : clé absente ou quotas épuisés. Le bot réessaie tout seul |
| `HTTP 429` | quota ou saturation : l'IA suivante prend le relais |
| `perso indisponible -> ...` | ton API ou ton agent a échoué, la raison suit |
| `adresse non autorisée` | `api_perso` en HTTP vers une autre machine : utilise HTTPS |
| Erreur Hugging Face à la transcription | modèle Silero absent : relance `./installer.sh`, ou refais l'étape 2 de [l'installation à la main](installation.md#installer-à-la-main) |
| Le service ne démarre pas | projet déplacé : relance `./installer.sh` |
| L'installateur ne s'ouvre pas | copie l'adresse affichée dans sa fenêtre, ou lance `./installer.sh --terminal` |
| ffmpeg « sans H.265 » | version réduite de ta distribution : installe la version complète (RPM Fusion sur Fedora, Packman sur openSUSE) |
| « ce site demande un compte » | publication réservée aux connectés : voir [les cookies](installation.md#sites-qui-demandent-un-compte) |
| « Je ne sais pas lire de vidéo sur ce site » | site inconnu de yt-dlp, ou lien vers un profil au lieu d'une publication |
| « YouTube bloque les téléchargements » | blocage temporaire : renvoie le lien plus tard |
| `n8n ne démarre pas -> mode direct` | regarde `journalctl --user -u veille-n8n`. Vérifie que `veille-n8n.path` est actif et que `docker start veille-n8n` marche |
| `n8n indisponible -> ... 404` | parcours non publié, ou n8n pas redémarré ensuite |
| `n8n indisponible -> ... 403` | jeton absent de n8n, ou différent : refais l'étape 2 de [n8n.md](n8n.md) |

Toujours bloqué ? [Ouvre une issue](https://github.com/daraook/lazy-check/issues) avec le message d'erreur, **sans tes clés ni ton jeton Telegram**.
