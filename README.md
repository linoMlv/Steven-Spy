<div align="center">

# 🛰️ STEVEN

**System for Treatment and Extraction of Vital Event Networks**

*Agent IA autonome de veille — qui code ses propres scrapers.*

[![Python 3.13+](https://img.shields.io/badge/python-3.13+-3776ab.svg?logo=python&logoColor=white)](https://www.python.org/)
[![License: Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](LICENSE)
[![Tests](https://img.shields.io/badge/tests-38%20passed-brightgreen.svg)](tests/)
[![Docker](https://img.shields.io/badge/sandbox-docker-2496ed.svg?logo=docker&logoColor=white)](Dockerfile.sandbox)

🌍 **Langue** : **Français** · [English](README_en.md)

</div>

---

## 🌐 Description

STEVEN surveille en continu les sources d'information de votre choix — sites web, flux RSS, APIs — et vous alerte **uniquement** pour ce qui compte vraiment.

Contrairement aux agrégateurs classiques, STEVEN **écrit lui-même** ses scripts de scraping en suivant une boucle TDD supervisée par un LLM : vous lui décrivez une source en langage naturel, il code, teste, corrige, déploie. Ensuite il exécute périodiquement ses scripts, filtre les doublons sémantiquement (ChromaDB), note l'importance de chaque nouvelle selon **vos critères personnels**, et décide — alerte immédiate ou attente du prochain récap.

### Caractéristiques

- 🤖 **Agent LLM autonome** — function calling, mémoire persistante, boucle TDD
- 🐳 **Sandbox Docker** — aucun script généré ne s'exécute sur l'hôte
- 🧠 **Dédoublonnage sémantique** — embeddings multilingues (FR/EN/…) via ChromaDB
- 💬 **ChatOps** — architecture plugin : Discord par défaut, Telegram/Slack en quelques lignes
- 🗄️ **Persistance flexible** — SQLite dev / PostgreSQL prod, migrations Alembic
- 📊 **Observabilité native** — logs structurés (structlog), métriques Prometheus, tracing OpenTelemetry
- 🔐 **Garde-fous stricts** — chemins whitelistés, docker network none, timeouts, rollback transactionnel

---

## ⚡ Quick start

> Objectif : bot Discord en ligne en moins de 10 minutes.

### 1. Prérequis
- Python **3.13+**
- **Docker** (pour la sandbox d'exécution)
- Un token **Discord** ([créer un bot](https://discord.com/developers/applications)) et un ID de channel
- Une clé API LLM compatible OpenAI (par défaut : NVIDIA NIM — gratuit)

### 2. Installation

```bash
git clone <url-du-repo> steven && cd steven
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
docker build -t steven-sandbox -f Dockerfile.sandbox .
```

### 3. Configuration

```bash
cp .env.example .env
# Puis éditer .env et remplir :
#   NVIDIA_API_KEY=...
#   DISCORD_BOT_TOKEN=...
#   DISCORD_CHANNEL_ID=...
#   DISCORD_USER_ID=...   # ton ID, pour restreindre le dialogue
```

### 4. Lancer

```bash
python main.py
```

Le bot apparaît en ligne sur Discord. Écrivez-lui :

> *"Surveille le flux RSS https://hnrss.org/newest et alerte-moi dès qu'on parle de Rust ou de WebAssembly."*

STEVEN va coder, tester, puis promouvoir le scraper. L'entrée crontab est installée automatiquement.

> 💡 Pour aller plus loin (systemd, Postgres, observabilité, customisation) → voir la [documentation complète](docs/fr/).

---

## 📚 Documentation

Toute la documentation détaillée vit dans [`docs/fr/`](docs/fr/).

| Document | Quand le consulter |
|---|---|
| [**docs/fr/README.md**](docs/fr/README.md) | Index + vocabulaire — **démarrer ici** |
| [installation.md](docs/fr/installation.md) | Prérequis système, sandbox, premier démarrage |
| [configuration.md](docs/fr/configuration.md) | `config.yaml` et `.env` expliqués ligne par ligne |
| [usage.md](docs/fr/usage.md) | Dialoguer avec le bot : scénarios, commandes, récaps |
| [architecture.md](docs/fr/architecture.md) | Pipeline interne, TDD loop, producteur/consommateur |
| [customization.md](docs/fr/customization.md) | Prompts, nouveaux tools, nouveaux notifiers |
| [operations.md](docs/fr/operations.md) | Cron, logs, Prometheus, troubleshooting, sauvegarde |

---

## 🤝 Contribuer

Les contributions sont bienvenues — bugs, idées, tools, notifiers, traductions des prompts.

### Workflow

1. Fork + branche : `git checkout -b feat/ma-fonctionnalite`
2. Installer l'environnement dev : `pip install -r requirements.txt`
3. Coder + **ajouter des tests** dans `tests/`
4. Vérifier : `pytest -q`
5. Ouvrir une pull request avec une description claire du « pourquoi »

### Points d'entrée faciles

- **Nouveau notifier** (Telegram, Slack, email…) → suivre [customization.md § Ajouter un notifier](docs/fr/customization.md)
- **Nouveau tool** exposé au LLM → créer `tools/xxx_tool.py` avec les exports `NAME`, `SCHEMA`, `run()` (auto-discovery)
- **Amélioration des prompts** système → `prompts/*.md`

### Conventions

- Python 3.13, typage strict côté signatures publiques
- Commentaires : uniquement quand le **pourquoi** n'est pas évident dans le code
- Messages de commit : impératif, en français ou anglais — cohérent avec l'historique
- Les chemins touchant au disque passent **obligatoirement** par `tools/_common.py:resolve_safe_path`

### Signaler un bug / proposer une fonctionnalité

Ouvrez une issue avec :
- Le comportement attendu vs observé
- Les logs pertinents (`logs/bot.log`, sortie de `docker run …`)
- Votre version de Python, Docker, et OS

---

## 📄 Licence

Ce projet est distribué sous licence **Apache 2.0**. Voir le fichier [LICENSE](LICENSE) pour le texte intégral.

```
Copyright 2026 coodlab

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    http://www.apache.org/licenses/LICENSE-2.0
```
