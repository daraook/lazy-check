# lazy-check

**Français** · [English](README.en.md)

**Partage une vidéo courte. Reçois l'outil, le lien et l'essentiel, sans jamais remplir ta galerie.**

lazy-check regarde les vidéos TikTok, Instagram, Facebook, X, YouTube [et d'autres](#sites-pris-en-charge) à ta place. Il écoute la voix, lit ce qui s'affiche à l'écran, retrouve les outils cités, contrôle leurs liens, puis t'envoie des fiches claires sur Telegram.

Le gros du travail se fait sur ta machine, **sans carte graphique**, et des offres d'IA gratuites suffisent.

![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white) ![Linux](https://img.shields.io/badge/Linux-systemd-FCC624?logo=linux&logoColor=black) ![Telegram](https://img.shields.io/badge/Telegram-bot-26A5E4?logo=telegram&logoColor=white) ![Sans GPU](https://img.shields.io/badge/GPU-inutile-success) [![Licence MIT](https://img.shields.io/badge/Licence-MIT-blue)](LICENSE)

[Le problème](#le-problème) · [Exemple](#un-exemple) · [Sites](#sites-pris-en-charge) · [Démarrage rapide](#démarrage-rapide) · [Choisir son IA](#branche-lia-que-tu-veux) · [Vie privée](#vie-privée-et-sécurité) · [Feuille de route](#feuille-de-route) · [Contribuer](#contribuer)

<p align="center">
  <img src="docs/images/demo.fr.gif" width="300" alt="Un lien TikTok est envoyé au bot Telegram. Cinq minutes plus tard, six outils et une ressource arrivent, chacun avec son lien.">
  <br>
  <sub>Filmé sur un vrai téléphone. L'attente, environ 5 minutes ici, est coupée et le défilement un peu accéléré.</sub>
</p>

## Le problème

Avec un fil bien réglé, on tombe chaque jour sur de vraies pépites : un dépôt GitHub, un outil de sécurité, une astuce réseau, un cours gratuit. Alors on fait une capture, on enregistre la vidéo, on se dit « je regarderai plus tard ».

Et puis :

- **la galerie se remplit** de vidéos et de captures qu'on ne rouvre jamais ;
- **le lien manque** : il est passé une seconde à l'écran, ou il faut commenter pour l'obtenir ;
- **on ne sait pas si ça vaut le coup** : projet solide, ou vidéo bien montée ?

## Ce que ça change

- 📱 **Rien à stocker sur le téléphone.** Tu partages le lien au bot, et tu continues à scroller.
- ⚡ **Un seul geste.** Plus de capture, de téléchargement ni de note à recopier.
- 🗂 **Ta propre base de ressources.** Chaque fiche arrive sur Telegram et reste aussi sur ta machine, avec le lien de la vidéo d'origine.
- 🔍 **Tout se retrouve.** Écris « osint » ou « montage vidéo » à ton bot : il cherche dans tes fiches, directement sur ta machine et sans IA.
- 🧺 **Une deuxième lecture.** L'IA oublie parfois des outils. Après l'envoi, le bot relit la vidéo et complète tes fiches.
- 🔎 **De quoi juger.** Lien retrouvé et contrôlé, étoiles GitHub, licence, date de mise à jour, projet archivé ou non, et réserves citées dans la vidéo.
- 🔌 **Ton IA, pas la nôtre.** Une API gratuite, payante, un modèle local ou l'agent que tu utilises déjà.

Le projet est surtout pensé pour **l'informatique, la cybersécurité et le réseau**, mais **tu peux l'adapter à tout domaine où les réseaux sociaux regorgent de ressources** : IA, trading, électronique, l'automobile… Tout dépend de ton besoin.

Il fonctionne déjà sur d'autres sujets, mais la recherche de liens y est moins précise, car elle s'appuie beaucoup sur GitHub. Ce n'est pas une fatalité : cette recherche peut être adaptée dans le code pour interroger les sources de ton domaine.

## Un exemple

Tu partages une vidéo « 5 ressources pour débuter en pentest ». Tu reçois :

```
🛠 SecLists · Pentest
Collection de listes utilisées pendant les tests de sécurité.
🔎 probable : https://github.com/danielmiessler/SecLists · ⭐ 75.6k
🎬 https://www.tiktok.com/@compte/video/123
```

Les fiches sont classées : 🛠 outil, 🎓 ressource, 💡 astuce, 📋 tuto, 🎤 présentation. Si la vidéo ne contient rien d'utile, il te le dit aussi. 🗑

## Comment ça marche

```mermaid
flowchart LR
    A[Lien partagé] --> B[Télécharger]
    B --> C[Écouter la voix]
    C --> D[Lire l'écran]
    D --> E[Rédiger les fiches]
    E --> F[Contrôler les liens]
    F --> G[Telegram et<br/>base locale]
    subgraph Sur ta machine
    B
    C
    D
    end
    subgraph Ton IA
    E
    end
```

L'IA rédige, mais **elle n'a jamais le dernier mot sur un lien** : le programme le cherche lui-même. S'il hésite entre plusieurs, il te laisse choisir au lieu d'inventer.

➡️ Le détail : [docs/fonctionnement.md](docs/fonctionnement.md)

## Sites pris en charge

lazy-check s'appuie sur [yt-dlp](https://github.com/yt-dlp/yt-dlp), qui connaît plus de 1 700 lecteurs de sites. Tous sont acceptés, mais **tous ne marchent pas sans compte**. Ce qu'on a constaté en décembre 2026 :

| Site | État |
|---|---|
| TikTok, Facebook | ✅ utilisés au quotidien |
| Instagram, X, Bluesky, Pinterest | ✅ essayés sur quelques publications publiques |
| YouTube | ⚠️ bloque par moments les téléchargements automatiques |
| LinkedIn | ⚠️ selon la publication |
| Twitch (clips), Loom, Streamable, Telegram (canaux publics) | 🔎 reconnus et lisibles, parcours complet pas encore essayé |
| Reddit, Vimeo | 🔒 demandent un compte, voir [les cookies](docs/installation.md#sites-qui-demandent-un-compte) |
| Threads | ❌ pas pris en charge par yt-dlp |
| Les autres | à essayer : dis-nous ce que ça donne |

Les publications en images marchent aussi sur TikTok, X, Bluesky et Pinterest. Une publication sans image ni vidéo n'est pas lue.

## Démarrage rapide

**Il te faut** : Linux avec systemd, environ 2,5 Go de disque et 3 Go de RAM libre pendant un traitement.

> L'installateur est tout neuf. Les composants ont été installés pour de vrai sur **Debian 12**. Ubuntu, Mint et Arch sont prévus mais pas encore essayés. Sur Fedora et openSUSE, il faudra sans doute d'abord la version complète de ffmpeg (RPM Fusion ou Packman). [Dis-nous](https://github.com/daraook/lazy-check/issues) ce que ça donne chez toi.

Un installateur s'occupe de tout. Il ouvre une page dans ton navigateur, vérifie ce que tu as déjà, **explique chaque étape avant de la faire**, puis t'aide à créer ton bot Telegram et ta clé d'IA gratuite.

**Dans un terminal**, une seule ligne :

```bash
curl -fsSL https://raw.githubusercontent.com/daraook/lazy-check/main/installer.sh | sh
```

**À la souris** :

1. En haut de cette page, clique sur **Code**, puis **Download ZIP**, et extrais l'archive.
2. Ouvre le dossier, fais un clic droit sur `installer.sh`, puis **Exécuter comme un programme**. Le nom change un peu selon les bureaux.

Rien n'est installé sans ton clic. Tout tient dans le dossier de lazy-check, sauf ffmpeg, installé par ton système, et le petit fichier de démarrage automatique. Si la connexion coupe, relance-le : il reprend où il en était.

Tu préfères tout faire toi-même ? Suis [l'installation à la main](docs/installation.md#installer-à-la-main).

## Trois façons de l'utiliser

| | Ligne de commande | Bot Telegram | Bot et n8n |
|---|---|---|---|
| Pour | essayer, traiter une liste | l'usage de tous les jours | voir et modifier le parcours |
| Mémoire au repos | aucune | environ 15 Mo | environ 15 Mo, n8n s'allume à la demande |
| Installation | [à la main](docs/installation.md#installer-à-la-main) | [l'installateur](#démarrage-rapide) | [docs/n8n.md](docs/n8n.md) |

Le bot Telegram seul suffit à la plupart des gens. [n8n](https://n8n.io) ajoute une vue graphique des étapes, pas de meilleures fiches.

## Branche l'IA que tu veux

| Tu as… | Ce que tu règles |
|---|---|
| une clé OpenRouter ou Google | la clé dans `.env`, rien d'autre |
| une autre API compatible OpenAI | son adresse, son modèle et sa clé |
| un modèle local (Ollama, llama.cpp, LM Studio…) | son adresse locale |
| un agent déjà installé (Claude Code…) | sa commande |
| OpenCode (expérimental) | rien : il est détecté s'il est installé |
| plusieurs de ces choix | si l'un tombe en panne, le suivant prend le relais |

➡️ Exemples prêts à copier : [docs/ia.md](docs/ia.md)

## Vie privée et sécurité

- **Restent chez toi** : la vidéo et le son.
- **Passent par Telegram** : tes liens et tes fiches, si tu utilises le bot. Une copie complète reste sur ta machine.
- **Partent vers l'IA choisie** : la description, le texte transcrit, le texte lu à l'écran, les noms des sujets que tu utilises déjà et, selon l'IA, jusqu'à 6 images. Avec un modèle local et sans secours en ligne, rien ne sort vers une IA.
- **Servent à chercher les liens** : le nom de l'outil et parfois quelques mots de contexte, envoyés à GitHub, YouTube ou DuckDuckGo.
- **Le bot n'obéit qu'à toi** : tout autre compte Telegram est ignoré.

Les offres gratuites peuvent conserver ce qu'elles reçoivent : lis leurs conditions. Le détail des protections et de leurs limites est dans [docs/fonctionnement.md](docs/fonctionnement.md#sécurité).

## Limites actuelles

- Les plateformes changent souvent leurs règles : un site qui marche aujourd'hui peut bloquer demain.
- Les vidéos privées ne sont pas prises en charge. Si une publication contient plusieurs vidéos, seule la première est lue.
- Compte 2 à 9 minutes par vidéo. C'est mesuré sur un processeur portable de 2017 (Intel Core i5-8250U, 8 threads, jusqu'à 3,4 GHz) : une machine plus récente devrait faire mieux.
- La transcription couvre 25 langues européennes. Cette limite vient du modèle utilisé ici, `parakeet-tdt-0.6b-v3`. Tu peux le remplacer dans le code par un autre, comme Whisper : les langues couvertes, la précision et la vitesse dépendront alors de ce modèle. Renseigne-toi avant de choisir.
- Les fiches sont rédigées en français. La langue est fixée dans la consigne donnée à l'IA, que tu peux aussi modifier.
- **Un lien contrôlé n'est pas un audit.** Vérifie l'adresse avant de télécharger ou d'installer quoi que ce soit.
- Certaines plateformes interdisent le téléchargement automatique. Respecte leurs règles et les droits des créateurs.

## Feuille de route

Ces fonctions **n'existent pas encore** :

- [ ] **Survendu ou pas ?** Comparer ce que promet la vidéo avec ce que fait vraiment le projet.
- [ ] **Selon ton profil.** Tu décris ton métier et ton niveau, l'IA te dit si l'outil te sera utile et pour quoi faire.
- [ ] **Trois suggestions par semaine** parmi les fiches que tu n'as pas encore essayées.
- [ ] Fiabiliser YouTube et valider davantage de sites.
- [ ] Lire les publications sans image ni vidéo.
- [ ] Fiches dans d'autres langues.

Une idée ou un besoin ? [Ouvre une issue](https://github.com/daraook/lazy-check/issues).

## Contribuer

Les retours sont bienvenus, même sans écrire de code : une vidéo mal comprise, un lien faux ou une étape d'installation confuse sont des signalements utiles.

Pour le code :

```bash
.venv/bin/python -m unittest discover -s tests   # ni clé ni réseau nécessaires
```

1. Crée une branche à partir de `main`.
2. Ajoute un test si tu changes un comportement.
3. Ouvre une pull request qui explique le problème réglé.

N'inclus jamais de clé, ni le contenu de `donnees/`. L'organisation du code est décrite dans [docs/fonctionnement.md](docs/fonctionnement.md#organisation-du-code).

## Documentation

| Guide | Contenu |
|---|---|
| [Installation](docs/installation.md) | installateur, installation à la main, bot Telegram, démarrage automatique, réglages, espace disque |
| [Choisir son IA](docs/ia.md) | API, modèle local, agent, ordre de secours |
| [n8n](docs/n8n.md) | vue graphique, démarrage à la demande |
| [Fonctionnement](docs/fonctionnement.md) | étapes, contrôle des liens, sécurité, organisation du code |
| [Dépannage](docs/depannage.md) | messages d'erreur et solutions |

## Licence

[MIT](LICENSE) : tu peux utiliser, modifier et redistribuer ce projet, même à des fins commerciales, en conservant la mention de licence.

---

Si lazy-check t'évite une capture d'écran de plus, une ⭐ aide d'autres personnes à le trouver.
