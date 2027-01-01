# Installation

[← Retour au README](../README.md)

## Avec l'installateur

C'est le chemin conseillé : voir le [démarrage rapide](../README.md#démarrage-rapide). Il fait ce que décrit cette page, dans cet ordre :

| Étape | Ce qu'elle change sur ton PC |
|---|---|
| Ton ordinateur | rien, elle regarde seulement |
| ffmpeg | un paquet du système ; c'est la seule étape qui demande ton mot de passe |
| Python | une copie réservée à lazy-check, dans `.python/` et `.venv/` |
| Bibliothèques | environ 500 Mo dans `.venv/` |
| Modèle de voix | 662 Mo dans `modeles/` |
| Bot, compte Telegram, clé d'IA | trois lignes dans `.env`, que toi seul peux lire |
| Démarrage automatique | `~/.config/systemd/user/veille-bot.service` (et deux fichiers pour n8n, inactifs) |

Ton identifiant Telegram est trouvé tout seul : tu envoies à ton bot un code à usage unique, puis tu confirmes que c'est bien toi.

**Sans écran**, sur un serveur par exemple, les mêmes étapes se suivent dans le terminal :

```bash
./installer.sh --terminal
```

**Pour changer une clé ou réparer une installation**, relance `./installer.sh` : ce qui est déjà bon est gardé.

**Pour tout retirer**, arrête le bot puis supprime le dossier. Tes fiches partent avec lui :

```bash
systemctl --user disable --now veille-bot
rm ~/.config/systemd/user/veille-bot.service ~/.config/systemd/user/veille-n8n.*
```

La page de l'installateur n'est visible que de ton PC, et elle s'éteint à la fin. Python, son outil d'installation et le modèle de voix sont comparés à une empreinte connue avant d'être utilisés.

## Installer à la main

Il te faut Python 3.12 ou plus, `git` et `ffmpeg`.

**1. Récupère le projet**

```bash
git clone https://github.com/daraook/lazy-check.git
cd lazy-check
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

**2. Télécharge les modèles vocaux** (une seule fois, environ 660 Mo)

```bash
.venv/bin/hf download istupakov/parakeet-tdt-0.6b-v3-onnx \
  config.json vocab.txt encoder-model.int8.onnx decoder_joint-model.int8.onnx \
  --local-dir modeles/parakeet-v3
.venv/bin/hf download istupakov/silero-vad-onnx config.json silero_vad.onnx --local-dir modeles/silero
```

**3. Ajoute une clé d'IA**

```bash
cp .env.example .env && chmod 600 .env
```

Ouvre `.env` et remplis `OPENROUTER_API_KEY` ou `GOOGLE_API_KEY`. Les deux ont une offre gratuite. Tu préfères un modèle local ou ton agent ? Va voir [ia.md](ia.md).

**4. Essaie**

```bash
.venv/bin/python veille.py "https://www.tiktok.com/@compte/video/123"
```

Tes fiches sont dans `fiches.md`. Ça marche ? Passe au bot Telegram.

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

### Retrouver une fiche

Écris un ou plusieurs mots **sans lien** : le bot cherche dans toutes tes fiches, même les anciennes.

| Tu écris | Tu obtiens |
|---|---|
| `osint` | les fiches sur ce sujet, 5 par page |
| `astuce seo` | seulement les astuces sur le SEO |
| `hubspot` | aussi les fiches où la vidéo ne fait que citer ce nom |
| `/sujets` | tes sujets les plus fournis |

Touche un numéro pour ouvrir la fiche complète, ◀ ▶ pour tourner les pages. Accents, majuscules et pluriels ne comptent pas, et une petite faute de frappe est rattrapée. L'IA choisit le sujet de chaque fiche : elle reprend un de tes sujets s'il convient, sinon elle en crée un. La recherche compare des mots, pas des idées : si tu ne trouves pas, essaie un synonyme ou un seul mot. Si un nom n'a pas de fiche mais a été dit ou affiché dans une vidéo, le bot te montre le passage et le lien. `/cherche osint` fait la même chose.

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
| `images_ocr_max` | images lues avant l'envoi ; les autres le sont juste après | 30 |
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
