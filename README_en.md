<div align="center">

# 🛰️ STEVEN

**System for Treatment and Extraction of Vital Event Networks**

*Autonomous AI monitoring agent — writes its own scrapers.*

[![Python 3.13+](https://img.shields.io/badge/python-3.13+-3776ab.svg?logo=python&logoColor=white)](https://www.python.org/)
[![License: Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](LICENSE)
[![Tests](https://img.shields.io/badge/tests-38%20passed-brightgreen.svg)](tests/)
[![Docker](https://img.shields.io/badge/sandbox-docker-2496ed.svg?logo=docker&logoColor=white)](Dockerfile.sandbox)

🌍 **Language**: [Français](README.md) · **English**

</div>

---

## 🌐 Description

STEVEN continuously monitors the information sources of your choice — websites, RSS feeds, APIs — and alerts you **only** about what truly matters.

Unlike classic aggregators, STEVEN **writes its own** scraping scripts through an LLM-supervised TDD loop: describe a source in natural language, and it codes, tests, fixes and deploys. Then it runs its scripts on a schedule, filters duplicates semantically (ChromaDB), rates each item according to **your personal criteria**, and decides — immediate alert or keep for the next digest.

### Highlights

- 🤖 **Autonomous LLM agent** — function calling, persistent memory, TDD loop
- 🐳 **Docker sandbox** — no generated script ever touches the host
- 🧠 **Semantic deduplication** — multilingual embeddings (EN/FR/…) via ChromaDB
- 💬 **ChatOps** — plugin architecture: Discord by default, Telegram/Slack in a few lines
- 🗄️ **Flexible persistence** — SQLite (dev) / PostgreSQL (prod), Alembic migrations
- 📊 **Built-in observability** — structured logs (structlog), Prometheus metrics, OpenTelemetry tracing
- 🔐 **Strict guardrails** — path whitelisting, `--network=none`, timeouts, transactional rollback

---

## ⚡ Quick start

> Goal: Discord bot online in under 10 minutes.

### 1. Requirements
- Python **3.13+**
- **Docker** (for the execution sandbox)
- A **Discord** bot token ([create one](https://discord.com/developers/applications)) and a channel ID
- An OpenAI-compatible LLM API key (default: NVIDIA NIM — free tier)

### 2. Install

```bash
git clone <repo-url> steven && cd steven
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
docker build -t steven-sandbox -f Dockerfile.sandbox .
```

### 3. Configure

```bash
cp .env.example .env
# Then edit .env and fill in:
#   NVIDIA_API_KEY=...
#   DISCORD_BOT_TOKEN=...
#   DISCORD_CHANNEL_ID=...
#   DISCORD_USER_ID=...   # your ID, to restrict the chat
```

### 4. Run

```bash
python main.py
```

The bot appears online on Discord. Send it:

> *"Monitor the RSS feed https://hnrss.org/newest and alert me whenever Rust or WebAssembly is mentioned."*

STEVEN will code, test, then promote the scraper. The crontab entry is installed automatically.

> 💡 For more (systemd, Postgres, observability, customization) → see the [full documentation](docs/en/).

---

## 📚 Documentation

All detailed docs live in [`docs/en/`](docs/en/).

| Document | When to read it |
|---|---|
| [**docs/en/README.md**](docs/en/README.md) | Index + glossary — **start here** |
| [installation.md](docs/en/installation.md) | System prerequisites, sandbox, first boot |
| [configuration.md](docs/en/configuration.md) | `config.yaml` and `.env` explained line by line |
| [usage.md](docs/en/usage.md) | Talking to the bot: scenarios, commands, digests |
| [architecture.md](docs/en/architecture.md) | Internal pipeline, TDD loop, producer/consumer |
| [customization.md](docs/en/customization.md) | Prompts, new tools, new notifiers |
| [operations.md](docs/en/operations.md) | Cron, logs, Prometheus, troubleshooting, backups |

---

## 🤝 Contributing

Contributions are welcome — bug reports, ideas, tools, notifiers, prompt translations.

### Workflow

1. Fork + branch: `git checkout -b feat/my-feature`
2. Install the dev environment: `pip install -r requirements.txt`
3. Write code + **add tests** in `tests/`
4. Verify: `pytest -q`
5. Open a pull request with a clear "why" in the description

### Easy entry points

- **New notifier** (Telegram, Slack, email…) → follow [customization.md § Add a notifier](docs/en/customization.md)
- **New tool** exposed to the LLM → create `tools/xxx_tool.py` with `NAME`, `SCHEMA`, `run()` exports (auto-discovered)
- **Prompt improvements** → `prompts/*.md`

### Conventions

- Python 3.13, strict typing on public signatures
- Comments: only when the **why** isn't obvious from the code
- Commit messages: imperative, English or French — consistent with history
- Any disk-touching path **must** go through `tools/_common.py:resolve_safe_path`

### Reporting a bug / requesting a feature

Open an issue with:
- Expected vs observed behavior
- Relevant logs (`logs/bot.log`, `docker run …` output)
- Your Python, Docker and OS versions

---

## 📄 License

This project is distributed under the **Apache License 2.0**. See [LICENSE](LICENSE) for the full text.

```
Copyright 2026 coodlab

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    http://www.apache.org/licenses/LICENSE-2.0
```
