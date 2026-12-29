# Choisir son IA

[← Retour au README](../README.md)

L'IA fait une seule chose : lire les textes tirés de la vidéo et les ranger en fiches. N'importe quel modèle capable de **répondre en JSON** convient. S'il lit aussi les images, c'est mieux : les noms affichés à l'écran sont souvent mal prononcés.

Les IA sont essayées dans cet ordre, jusqu'à ce que l'une réponde :

| Ordre | IA | Ce qu'il faut |
|---|---|---|
| 1 | la tienne : `api_perso`, puis `agent` | un réglage, voir plus bas |
| 2 | [OpenRouter](https://openrouter.ai) | `OPENROUTER_API_KEY` |
| 3 | [OpenCode](https://opencode.ai), modèles gratuits (expérimental) | le programme installé |
| 4 | [Google AI Studio](https://aistudio.google.com) | `GOOGLE_API_KEY` |
| 5 | aucune | rien : fiche provisoire, refaite plus tard par le bot |

Une seule suffit. En avoir deux ou trois évite les pannes, car les offres gratuites sont souvent saturées.

Tous les exemples vont dans `reglages.local.json`, à créer à la racine du projet.

## Une API compatible OpenAI

La plupart des fournisseurs en proposent une. Donne l'adresse **complète**, jusqu'à `/chat/completions` :

```json
{
  "api_perso": {
    "url": "https://api.exemple.com/v1/chat/completions",
    "modele": "nom-du-modele",
    "cle": "MA_CLE_API",
    "images": true
  }
}
```

`cle` est le **nom** de la ligne à lire dans `.env`, pas la clé elle-même. Mets `images` à `false` si le modèle ne lit pas les images.

## Un modèle local

Même réglage, sans clé. Par exemple avec Ollama :

```json
{
  "api_perso": {
    "url": "http://localhost:11434/v1/chat/completions",
    "modele": "nom-du-modele",
    "cle": "",
    "images": false
  }
}
```

Rien ne part vers une IA en ligne, sauf si ton modèle échoue et qu'un secours est configuré. Pour l'interdire, ajoute :

```json
"couper": ["openrouter", "opencode", "google"]
```

Le HTTP simple n'est accepté que vers ta propre machine. Prévois la mémoire du modèle **en plus** des 2,5 Go du traitement, et un contexte assez long : une vidéo bavarde peut dépasser 10 000 jetons.

## L'agent que tu utilises déjà

Toute commande qui lit une demande sur son entrée standard et affiche la réponse convient. Avec Claude Code :

```json
{
  "agent": ["~/.local/bin/claude", "-p", "--tools", "", "--safe-mode",
            "--strict-mcp-config", "--no-session-persistence"]
}
```

⚠️ **Retire toujours ses outils à l'agent.** Le texte vient de vidéos d'inconnus : l'une d'elles pourrait contenir une instruction piégée. Dans cet exemple, `--tools ""` lui interdit de lire tes fichiers ou de lancer une commande.

À savoir :

- l'agent reçoit le texte, pas les images ;
- il doit déjà être connecté à ton compte : une clé d'API exportée dans ton terminal ne lui est pas transmise ;
- chaque vidéo consomme ton abonnement ou ton crédit ;
- le service systemd masque ton dossier personnel, donc aussi l'agent. Pour l'y autoriser, lance `systemctl --user edit veille-bot`, puis adapte ces lignes à ton agent :

```ini
[Service]
BindReadOnlyPaths=%h/.local/bin %h/.local/share/claude
BindPaths=%h/.claude %h/.claude.json
```

Le bot aura alors accès aux identifiants de cet agent. L'exemple Claude Code a été testé en ligne de commande, pas dans le service.

## Changer les modèles gratuits

Ils apparaissent et disparaissent souvent. Pour remplacer la liste d'OpenRouter :

```json
{
  "modeles": ["fournisseur/modele-prefere:free", "fournisseur/modele-de-secours:free"]
}
```

Choisis des modèles qui acceptent les images : elles sont toujours jointes aux demandes OpenRouter et Google.

## Ne pas utiliser une IA

```json
{
  "couper": ["opencode"]
}
```

Valeurs possibles : `perso`, `openrouter`, `opencode`, `google`. Une IA sans clé est simplement ignorée, inutile de la couper.
