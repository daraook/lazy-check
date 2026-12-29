# Installer le bot Telegram

[← Retour au README](../README.md)

Fais d'abord le [démarrage rapide](../README.md#démarrage-rapide) : si la ligne de commande marche, le reste suivra.

## 1. Crée ton bot

1. Dans Telegram, écris à `@BotFather`, envoie `/newbot` et suis les étapes.
2. Copie le jeton dans `.env`, à la ligne `TELEGRAM_BOT_TOKEN`.
3. Trouve ton identifiant Telegram. C'est un **nombre**, pas ton @pseudo : un bot comme `@userinfobot` te le donne. Mets-le dans `ID_TELEGRAM`.

Prends un bot réservé à ce projet. Il n'obéira qu'à cet identifiant, en conversation privée.

## 2. Lance-le

```bash
.venv/bin/python -u bot.py
```

Envoie `/start` à ton bot, puis partage-lui une vidéo. `/file` affiche les liens en attente.

## 3. Démarrage automatique (facultatif)

Avec systemd, le bot démarre tout seul, sans droits administrateur, et reste isolé du reste de ton dossier personnel :

```bash
./services/installer.sh
systemctl --user enable --now veille-bot
```

Le script écrit les bons chemins pour toi. Le dossier du projet ne doit contenir ni espace ni accent.

Pour qu'il tourne même sans session ouverte :

```bash
loginctl enable-linger "$USER"
```

| Besoin | Commande |
|---|---|
| Voir ce qu'il fait | `journalctl --user -u veille-bot -f` |
| Relancer après un changement de réglage | `systemctl --user restart veille-bot` |
| L'arrêter pour de bon | `systemctl --user disable --now veille-bot` |

**Mémoire** : environ 15 Mo au repos. Pendant un traitement, compte jusqu'à 2,5 Go, rendus à la fin.

**PC éteint** : Telegram garde tes messages 24 h au maximum. Au-delà, renvoie le lien.

## Réglages

`reglages.json` contient les valeurs par défaut. Pour les tiens, crée `reglages.local.json` avec **seulement ce que tu changes** : il est prioritaire, ignoré par git, et ne gênera pas tes mises à jour.

```json
{
  "garder_medias_jours": 3,
  "duree_max_s": 600
}
```

| Réglage | Rôle | Par défaut |
|---|---|---|
| `fichier_cles` | fichier de clés, dans le projet ou ailleurs | `.env` |
| `fichier_cookies` | cookies pour les [sites qui demandent un compte](#sites-qui-demandent-un-compte) | aucun |
| `api_perso`, `agent` | ton IA, voir [ia.md](ia.md) | aucune |
| `modeles` | modèles OpenRouter, par préférence | 4 modèles gratuits |
| `google_modeles`, `cle_google` | modèles Google, et nom de la clé | 3 modèles, `GOOGLE_API_KEY` |
| `opencode`, `opencode_preferes`, `opencode_vision` | emplacement et modèles d'OpenCode | `~/.opencode/bin/opencode` |
| `couper` | IA à ne pas utiliser | aucune |
| `n8n`, `n8n_arret_min` | voir [n8n.md](n8n.md) | sans n8n |
| `garder_medias_jours` | jours avant suppression des vidéos, sons et images ; `null` pour tout garder | 7 |
| `duree_max_s` | durée maximale d'une vidéo, en secondes | 1800 |
| `images_ocr_max` | images lues par vidéo | 30 |
| `images_ia_max` | images envoyées à l'IA | 6 |

La variable d'environnement `GITHUB_TOKEN`, facultative, augmente la limite de recherches GitHub.

## Sites qui demandent un compte

Reddit et Vimeo refusent les visiteurs sans compte, et YouTube le fait par moments. Tu peux fournir les cookies d'une session connectée, au format Netscape, en suivant [le guide de yt-dlp](https://github.com/yt-dlp/yt-dlp/wiki/FAQ#how-do-i-pass-cookies-to-yt-dlp). Range le fichier dans le dossier du projet :

```json
{
  "fichier_cookies": "cookies.txt"
}
```

⚠️ **Ce fichier vaut un mot de passe** : il donne accès à ta session. Fais `chmod 600 cookies.txt`, ne le partage jamais, et utilise de préférence un **compte secondaire**, car la plateforme peut suspendre un compte qui télécharge automatiquement. Les fichiers `cookies*.txt` sont ignorés par git.

Cette option n'a pas encore été essayée avec un vrai compte.

## Espace disque

Compte environ 5 Mo par vidéo. Une fois par jour, le bot supprime les vidéos, sons et images dont les fiches ont été envoyées depuis plus de 7 jours. **Les textes et les fiches restent.** Une vidéo sans fiche définitive n'est pas touchée.

Pour faire de la place toi-même :

```bash
.venv/bin/python veille.py --nettoyer 0    # tout ce qui est terminé
.venv/bin/python veille.py --nettoyer 3    # seulement ce qui a plus de 3 jours
```

Ne supprime pas un dossier `donnees/<id>/` entier : ses fiches disparaîtraient aussi.

## Traiter une liste de liens

```bash
.venv/bin/python veille.py LIEN1 LIEN2 LIEN3
.venv/bin/python veille.py --fichier liens.txt    # un lien par ligne
```
