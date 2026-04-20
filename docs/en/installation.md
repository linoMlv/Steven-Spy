# Installation

## System requirements

| Component | Minimum version | Role |
|---|---|---|
| Python | 3.10+ (tested 3.12/3.13) | Main runtime |
| Docker | 20.10+ | Script execution sandbox |
| SQLite | 3.35+ (bundled with Python) | Metadata and alert queue |
| cron | vixie-cron or equivalent | Scrape scheduling |
| Discord account | — | ChatOps and alerts |
| NVIDIA NIM account | — | LLM inference (free) |

On Kali/Debian/Ubuntu:
```bash
sudo apt update && sudo apt install -y python3-venv docker.io cron
sudo systemctl enable --now docker cron
sudo usermod -aG docker $USER   # log out/in afterwards
```

## 1. Clone and prepare the environment

```bash
cd ~/Documents/coodlab/Steven/spy
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Main dependencies (see `requirements.txt`):
- `litellm` — multi-provider LLM abstraction
- `chromadb` — local vector database
- `discord.py` — Discord bot
- `python-crontab` — programmatic crontab editing
- `pydantic`, `pyyaml`, `python-dotenv` — configuration

## 2. Build the Docker sandbox

The agent runs **every** user script in this container — never directly on the host.

```bash
docker build -t steven-sandbox -f Dockerfile.sandbox .
```

The `steven-sandbox` image ships Python 3.12 + `feedparser`, `beautifulsoup4`, `httpx`, `requests`, `lxml`. If a generated script needs another library, edit `Dockerfile.sandbox` and rebuild (see [customization.md#adding-libraries-to-the-sandbox](customization.md#adding-libraries-to-the-sandbox)).

Verify:
```bash
docker run --rm steven-sandbox -c "import feedparser; print(feedparser.__version__)"
```

## 3. Set up Discord

### 3.1 Create a bot

1. Go to https://discord.com/developers/applications → **New Application**.
2. Under *Bot*: **Add Bot**, copy the **Token** (`DISCORD_BOT_TOKEN`).
3. Enable **Message Content Intent** under *Privileged Gateway Intents*. **Mandatory** — without it, the bot sees no text.
4. Under *OAuth2 → URL Generator*: check `bot`, then permissions `Send Messages`, `Read Message History`, `Use External Emojis`. Open the generated URL to invite the bot to your server.

### 3.2 Grab the IDs

Enable **Developer Mode** in Discord (*User settings → Advanced → Developer Mode*), then right-click:
- On your account → **Copy ID** → `DISCORD_USER_ID`.
- On the channel where STEVEN should reply → **Copy ID** → `DISCORD_CHANNEL_ID`.

### 3.3 Recommended setup
Create a private Discord server dedicated to STEVEN ("STEVEN Server"), invite only the bot. One channel `#steven` carries everything: your requests, bot replies, hourly alerts.

## 4. LLM access

NVIDIA NIM offers free tier access:

1. https://build.nvidia.com → create an account.
2. Pick a model (recommended default: `nvidia/llama-3.1-nemotron-70b-instruct` for reasoning, `meta/llama-3.1-70b-instruct` as an alternative).
3. Generate an API key → `NVIDIA_API_KEY`.

Alternative: any provider supported by LiteLLM (OpenAI, Anthropic, Groq, local Ollama…). Adjust `LLM_PROVIDER`, `LLM_MODEL`, `LLM_BASE_URL` in `.env` — see [configuration.md](configuration.md).

## 5. Fill in `.env`

```bash
cp .env.example .env
$EDITOR .env
```

Minimum required:
```
NVIDIA_API_KEY=nvapi-...
LLM_MODEL=nvidia/llama-3.1-nemotron-70b-instruct
DISCORD_BOT_TOKEN=MTA...
DISCORD_CHANNEL_ID=1234567890...
DISCORD_USER_ID=9876543210...
```

## 6. First launch

```bash
.venv/bin/python main.py
```

Expected logs:
```
steven: notifiers_active: ['discord']
discord_notifier: Discord connected: STEVEN#1234
discord_notifier: alert channel: #steven
discord_notifier: alert drain started (interval=5s)
```

In Discord, send:
> `hello`

It should reply within a few seconds. If it does, STEVEN is operational.

## 7. End-to-end test

In Discord:
> `watch https://hnrss.org/newest every hour and alert me whenever there's a Rust article`

The bot shows *"STEVEN is typing..."* during the TDD loop (10 s to 2 min), then confirms source creation. Check:
```bash
crontab -l | grep steven   # entry should be present
sqlite3 data/steven.db "SELECT id, name, cron_expr FROM sources"
```

Trigger it manually to validate alerting:
```bash
.venv/bin/python scheduler/runner.py --source-id=1
```

Within 5 seconds, matching alerts appear in the Discord channel.

## Default locations

```
data/steven.db         SQLite (sources, events, pending_alerts)
data/chroma/           ChromaDB vector store
logs/cron.log          Output of cron executions
scripts/               Validated scraping scripts
tmp_scripts/           TDD loop drafts
```

All configurable in `config.yaml` (sections `paths`, `memory`, `database`).

## Uninstall / full reset

```bash
# Remove cron entries installed by STEVEN
crontab -l | grep -v 'steven:source:' | crontab -
# Wipe data
rm -rf data/ logs/ scripts/* tmp_scripts/*
```

The code stays intact — just relaunch `main.py` for a fresh start.
