# Installation

## Prérequis système

| Composant | Version minimale | Rôle |
|---|---|---|
| Python | 3.10+ (testé 3.12/3.13) | Runtime principal |
| Docker | 20.10+ | Sandbox d'exécution des scripts |
| SQLite | 3.35+ (inclus dans Python) | Métadonnées et file d'alertes |
| cron | vixie-cron ou équivalent | Planification des scrapes |
| Un compte Discord | — | ChatOps et alertes |
| Un compte NVIDIA NIM | — | Inférence LLM (gratuit) |

Sur Kali/Debian/Ubuntu :
```bash
sudo apt update && sudo apt install -y python3-venv docker.io cron
sudo systemctl enable --now docker cron
sudo usermod -aG docker $USER   # se reconnecter après
```

## 1. Cloner et préparer l'environnement

```bash
cd ~/Documents/coodlab/Steven/spy
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Les dépendances principales (cf. `requirements.txt`) :
- `litellm` — abstraction LLM multi-fournisseurs
- `chromadb` — base vectorielle locale
- `discord.py` — bot Discord
- `python-crontab` — manipulation programmatique du crontab
- `pydantic`, `pyyaml`, `python-dotenv` — configuration

## 2. Construire la sandbox Docker

L'agent exécute **tous** les scripts utilisateur dans ce conteneur — jamais sur l'hôte directement.

```bash
docker build -t steven-sandbox -f Dockerfile.sandbox .
```

L'image `steven-sandbox` embarque Python 3.12 + `feedparser`, `beautifulsoup4`, `httpx`, `requests`, `lxml`. Si un script généré a besoin d'une autre librairie, modifier `Dockerfile.sandbox` et rebuilder (cf. [customization.md#ajouter-des-librairies-dans-la-sandbox](customization.md#ajouter-des-librairies-dans-la-sandbox)).

Pour vérifier :
```bash
docker run --rm steven-sandbox -c "import feedparser; print(feedparser.__version__)"
```

## 3. Configurer Discord

### 3.1 Créer un bot

1. Aller sur https://discord.com/developers/applications → **New Application**.
2. Dans *Bot* : **Add Bot**, copier le **Token** (`DISCORD_BOT_TOKEN`).
3. Activer **Message Content Intent** sous *Privileged Gateway Intents*. **Obligatoire** — sans cela, le bot ne voit aucun texte.
4. Dans *OAuth2 → URL Generator* : cocher `bot`, puis permissions `Send Messages`, `Read Message History`, `Use External Emojis`. Ouvrir l'URL générée pour inviter le bot sur ton serveur.

### 3.2 Récupérer les IDs

Activer le **mode développeur** dans Discord (*Paramètres utilisateur → Avancés → Mode développeur*), puis clic-droit :
- Sur ton compte → **Copier l'ID** → `DISCORD_USER_ID`.
- Sur le channel où STEVEN doit répondre → **Copier l'ID** → `DISCORD_CHANNEL_ID`.

### 3.3 Serveur recommandé
Créer un serveur privé Discord dédié ("Serveur STEVEN"), y inviter uniquement le bot. Un seul channel `#steven` où tout passe : tes demandes, les réponses du bot, les alertes horaires.

## 4. Configurer l'accès LLM

NVIDIA NIM offre un accès gratuit :

1. https://build.nvidia.com → créer un compte.
2. Choisir un modèle (défaut conseillé : `nvidia/llama-3.1-nemotron-70b-instruct` pour le raisonnement, `meta/llama-3.1-70b-instruct` comme alternative).
3. Générer une clé API → `NVIDIA_API_KEY`.

Alternative : n'importe quel fournisseur supporté par LiteLLM (OpenAI, Anthropic, Groq, Ollama local…). Dans ce cas ajuster `LLM_PROVIDER`, `LLM_MODEL`, `LLM_BASE_URL` dans `.env` — voir [configuration.md](configuration.md).

## 5. Remplir `.env`

```bash
cp .env.example .env
$EDITOR .env
```

Minimum requis :
```
NVIDIA_API_KEY=nvapi-...
LLM_MODEL=nvidia/llama-3.1-nemotron-70b-instruct
DISCORD_BOT_TOKEN=MTA...
DISCORD_CHANNEL_ID=1234567890...
DISCORD_USER_ID=9876543210...
```

## 6. Premier démarrage

```bash
.venv/bin/python main.py
```

Logs attendus :
```
steven: Notifiers actifs: ['discord']
discord_notifier: Discord connecté: STEVEN#1234
discord_notifier: Channel d'alertes: #steven
discord_notifier: drain d'alertes démarré (intervalle=5s)
```

Dans Discord, envoie au bot :
> `bonjour`

Il doit répondre en quelques secondes. Si oui, STEVEN est opérationnel.

## 7. Test de bout en bout

Dans Discord :
> `surveille https://hnrss.org/newest toutes les heures et alerte-moi dès qu'il y a un article sur Rust`

Le bot affiche *"STEVEN est en train d'écrire..."* pendant la boucle TDD (10 s à 2 min), puis confirme la création de la source. Vérifie :
```bash
crontab -l | grep steven   # l'entrée doit apparaître
sqlite3 data/steven.db "SELECT id, name, cron_expr FROM sources"
```

Déclenche manuellement pour valider l'alerte :
```bash
.venv/bin/python scheduler/runner.py --source-id=1
```

Dans les 5 secondes, les alertes pertinentes apparaissent dans le channel Discord.

## Emplacements par défaut

```
data/steven.db         SQLite (sources, events, pending_alerts)
data/chroma/           Base vectorielle ChromaDB
logs/cron.log          Sortie des exécutions cron
scripts/               Scripts de scraping validés
tmp_scripts/           Brouillons de la boucle TDD
```

Tous configurables dans `config.yaml` (section `paths`, `memory`, `database`).

## Désinstallation / reset complet

```bash
# Retirer les entrées cron installées par STEVEN
crontab -l | grep -v 'steven:source:' | crontab -
# Purger les données
rm -rf data/ logs/ scripts/* tmp_scripts/*
```

Le code reste intact — il suffit de relancer `main.py` pour repartir à neuf.
