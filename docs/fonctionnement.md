# Fonctionnement

[← Retour au README](../README.md)

## Les étapes

1. **Télécharger.** `yt-dlp` pour les vidéos, `gallery-dl` pour les publications en images.
2. **Écouter.** `ffmpeg` extrait le son, Silero VAD repère les passages parlés, Parakeet TDT 0.6B v3 les transcrit.
3. **Lire l'écran.** Une image par seconde, sans les quasi-doublons : les 30 qui changent le plus d'abord, les autres à l'étape 7. RapidOCR en extrait le texte.
4. **Rédiger.** L'IA reçoit les textes et, si elle les accepte, jusqu'à 6 images choisies. Elle répond en JSON.
5. **Contrôler.** Le programme cherche et vérifie les liens lui-même.
6. **Livrer.** Envoi sur Telegram et mise à jour de `fiches.md`.
7. **Relire.** L'IA oublie parfois des noms, et jamais les mêmes. Une fois les fiches envoyées, le bot lit les images restantes, puis demande à l'IA ce qui manque. Les oublis deviennent des fiches, les noms cités en passant vont dans « Aussi cités ». Rien de ce qui existe n'est retiré. En cas de panne, il réessaie jusqu'à y arriver.

La relecture coûte une requête d'IA de plus par vidéo. Ce qui n'a été ni bien entendu, ni affiché lisiblement peut encore manquer : le lien de la vidéo est toujours gardé. Pour relire les vidéos traitées avant cette version, 10 par jour : `.venv/bin/python veille.py --relire-anciennes`.

Chaque étape est gardée dans `donnees/<id>/`. Relancer un lien reprend là où il s'était arrêté.

## Le contrôle des liens

Une IA peut inventer une adresse. Elle propose un nom, et le programme cherche dans cet ordre :

| | Outil | Ressource | Chaîne YouTube |
|---|---|---|---|
| 1 | GitHub | adresse écrite dans la vidéo | YouTube |
| 2 | adresse écrite dans la vidéo | GitHub | adresse écrite dans la vidéo |
| 3 | recherche web | recherche web | recherche web |

| Dans Telegram | Signification |
|---|---|
| ✅ | dépôt lu dans la vidéo et qui existe sur GitHub |
| 🔗 donné par la vidéo | adresse écrite mot pour mot dans la description |
| 🔗 lu à l'écran | adresse écrite mot pour mot à l'image |
| 🔎 probable | trouvé par recherche sur GitHub ou YouTube |
| 🌐 probable, trouvé sur le web | même site en tête de deux recherches |
| ❓ À toi de choisir | plusieurs candidats, le programme ne tranche pas |
| ❓ Lien introuvable | rien de fiable |

Quelques garde-fous :

- un dépôt de moins de 100 étoiles n'est jamais proposé comme candidat : c'est souvent l'imitation d'un logiciel connu ;
- si un homonyme est beaucoup plus populaire que le dépôt lu à l'écran, tu choisis ;
- réseaux sociaux, annuaires et portails de téléchargement ne sont jamais retenus comme site officiel.

⚠️ Seuls GitHub et YouTube sont consultés. **Les autres sites ne sont pas visités.** Un nom de domaine ne prouve pas qu'il s'agit du site officiel.

## Pannes et reprises

| Problème | Réaction |
|---|---|
| Une IA est saturée ou sans clé | passage à la suivante |
| Toutes les IA sont en panne | fiche provisoire, puis nouvelles tentatives par le bot |
| n8n ne répond pas | le bot fait tout lui-même |
| Réseau coupé | nouvel essai après 2 min, 10 min, 30 min, 3 h, puis 12 h |
| PC éteint pendant un traitement | la file est sur disque, le travail reprend au redémarrage |

## Sécurité

**Ce qui sort de ta machine**

| Destination | Données envoyées |
|---|---|
| Plateforme vidéo | l'adresse de la vidéo |
| IA utilisée | description, transcription, texte à l'écran, images choisies |
| GitHub, YouTube, DuckDuckGo | le nom cherché, parfois sa catégorie ou un court résumé |
| Telegram | tes liens et tes fiches |

Une copie de chaque envoi à Google est gardée dans `donnees/<id>/envoye_a_google.json`.

**Protections**

- le bot ignore tout message qui ne vient pas de `ID_TELEGRAM` ;
- seuls les liens HTTPS d'un site connu de yt-dlp sont acceptés ; les adresses IP et le réseau local sont refusés ;
- l'API locale et n8n n'écoutent que sur `127.0.0.1`, et l'API exige un jeton ;
- le contenu des vidéos est traité comme non fiable : l'IA a pour consigne de n'obéir à aucune instruction qu'il contient ;
- OpenCode est lancé sans outil, sans clé et dans un dossier vide ;
- le service systemd masque ton dossier personnel, sauf les chemins nécessaires, et bloque l'accès à Docker.

**Limites de ces protections**

- La liste des serveurs autorisés est dans le code, ce n'est pas un pare-feu : `yt-dlp`, `gallery-dl`, OpenCode, ton agent et la recherche web n'y passent pas.
- Le bot lit tout le fichier de clés : n'y mets que les clés de ce projet.
- Sans systemd, le bot n'est pas isolé du reste de ton dossier personnel.

## Organisation du code

```
veille.py              les étapes : télécharger, écouter, lire, rédiger, contrôler
bot.py                 Telegram, file d'attente, reprises, envoi, affichage des recherches
recherche.py           recherche dans les fiches, sur ta machine
atelier.py             API locale appelée par n8n, et enchaînement sans n8n
reglages.json          réglages par défaut, sans aucune clé
.env.example           modèle du fichier de clés
installer.sh           lance l'installateur, ou télécharge d'abord le projet
installateur/          étapes de l'installateur et sa page locale
services/              démarrage automatique et n8n à la demande (systemd)
n8n/                   parcours n8n, son générateur, Docker et allumage à la demande
tests/                 tests unitaires
```

Créés à l'usage et ignorés par git :

```
.env                   tes clés
reglages.local.json    tes réglages
modeles/               modèle vocal
.venv/, .python/       Python et les bibliothèques de lazy-check
fiches.md              toutes tes fiches réunies
donnees/<id>/          une vidéo
  media/, images/      fichiers lourds, supprimés après 7 jours par le bot
  meta.json            auteur, description, durée
  voix.json            transcription
  ecran.json           texte lu à l'écran
  brut.json            réponse de l'IA
  fiches.json          fiches après contrôle des liens
  envois.json          suivi des envois Telegram
  messages.json        numéros des messages, pour les modifier si les fiches changent
```

**`fiches.md` et Telegram restent alignés.** Si tu traites une vidéo en ligne de commande, le bot envoie ses fiches définitives dans les minutes qui suivent, quand sa file est vide. Au premier lancement, les fiches déjà présentes sont laissées de côté (`"ignore"` dans `envois.json`) : renvoie le lien au bot pour les recevoir.

Si des fiches déjà envoyées changent ensuite, le bot modifie le message d'origine, sans notification. Les messages envoyés avant cette version ne sont pas modifiables : leur numéro n'avait pas été gardé.

Pour refaire une étape, supprime son fichier et ceux des étapes suivantes : par exemple `brut.json` et `fiches.json` pour refaire la rédaction. Une fois les fichiers lourds supprimés, la rédaction se refait sans images, et refaire `voix.json` ou `ecran.json` retélécharge la vidéo. Si le contenu des fiches change, le bot modifie ses messages Telegram.

## Contrôles de sécurité du code

```bash
gitleaks git .
bandit -ll *.py n8n/*.py
semgrep scan --metrics off --config p/python --config p/security-audit .
osv-scanner scan source -L requirements.txt
```

`semgrep` signale des appels `urllib` à adresse variable. Ils ont été examinés : l'adresse est contrôlée avant l'appel ou vient des réglages. `osv-scanner` signale une faille moyenne dans `pillow` 13.0.0 (GHSA-rr9w-vmjp-9cg9), sans correctif fin décembre 2026.
