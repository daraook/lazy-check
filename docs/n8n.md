# Ajouter n8n

[← Retour au README](../README.md)

n8n affiche chaque étape sous forme de blocs. Tu vois passer tes liens, ce qui entre et ce qui sort, et tu peux modifier le parcours. **Il ne remplace pas Python** : il appelle ses étapes une par une.

```mermaid
flowchart LR
    T[Telegram] --> B[bot.py]
    B -->|chemin normal| N[n8n]
    N -->|une requête par étape| P[atelier.py<br/>127.0.0.1:8787]
    B -.->|n8n absent ou en erreur| P
    P --> V[veille.py]
```

Si n8n tombe en panne, le bot continue sans lui.

**Il te faut** : le [bot Telegram](installation.md) qui fonctionne, Docker avec Compose, et jusqu'à 900 Mo de RAM pendant que n8n tourne.

## Installation

**1. Démarre n8n** et attends que http://localhost:5678 réponde. La première fois peut prendre plusieurs minutes.

```bash
docker compose -f n8n/docker-compose.yml up -d
```

**2. Donne-lui le jeton** qui l'autorise à parler au bot :

```bash
.venv/bin/python -c 'import atelier, json; print(json.dumps([dict(id="veilleJetonLocal", name="Veille : jeton local", type="httpHeaderAuth", data=dict(name="X-Veille", value=atelier.jeton()))]))' \
  | docker exec -i veille-n8n sh -c 'cat > /tmp/c.json && n8n import:credentials --input=/tmp/c.json; rm -f /tmp/c.json'
```

**3. Importe et publie le parcours :**

```bash
docker exec -i veille-n8n sh -c 'cat > /tmp/w.json && n8n import:workflow --input=/tmp/w.json; rm -f /tmp/w.json' < n8n/workflow.json
docker exec veille-n8n n8n publish:workflow --id=veilleVideo00001
docker compose -f n8n/docker-compose.yml restart
```

**4. Active-le** dans `reglages.local.json`, puis relance le bot :

```json
{
  "n8n": "http://127.0.0.1:5678/webhook/veille"
}
```

**5. Ouvre** http://localhost:5678, crée ton compte local et partage une vidéo au bot. Après une exécution, double-clique sur un bloc pour voir son contenu.

## Allumer n8n seulement quand il sert

n8n occupe environ 300 Mo, même sans rien faire. Il peut s'allumer à l'arrivée d'un lien et s'éteindre ensuite.

**1.** Ajoute le délai, en minutes sans lien :

```json
{
  "n8n": "http://127.0.0.1:5678/webhook/veille",
  "n8n_arret_min": 15
}
```

**2.** Installe les services, puis relance le bot :

```bash
./services/installer.sh
systemctl --user enable --now veille-n8n.path
systemctl --user restart veille-bot
docker stop veille-n8n
```

Ce qui se passe ensuite :

- pendant que n8n démarre (90 secondes environ sur un portable de 2017), le bot télécharge et analyse déjà la vidéo ;
- les suivants passent tout de suite, tant que le délai n'est pas écoulé ;
- si n8n n'est pas prêt après 5 minutes, le bot traite le lien sans lui.

**Pour garder n8n ouvert** le temps de modifier le parcours, lance `docker restart veille-n8n`. Un n8n démarré à la main n'est jamais éteint automatiquement. Quand tu as fini : `docker stop veille-n8n`.

**Pour qu'il reste toujours allumé** : laisse `n8n_arret_min` à `null`, et mets `restart: unless-stopped` dans `n8n/docker-compose.yml`.

## Modifier le parcours

Dans l'interface, ou par le code : change `n8n/creer_workflow.py`, puis lance

```bash
.venv/bin/python n8n/creer_workflow.py
```

et refais l'étape 3. ⚠️ L'import **remplace** le parcours existant : les changements faits dans l'interface seront perdus.

Le bloc « Essai à la main » lance le parcours sans Telegram, mais les fiches y sont quand même envoyées. Mets d'abord un vrai lien dans le bloc « Lien à traiter ».
