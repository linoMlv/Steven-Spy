# Configuration

Toute la configuration tient en **deux fichiers** :

- `config.yaml` — comportement et paramètres non sensibles (versionnable).
- `.env` — secrets (jamais commité ; template fourni dans `.env.example`).

Les deux sont fusionnés au démarrage par `config/settings.py` (modèle Pydantic). Les variables d'environnement **écrasent** toujours les valeurs YAML quand les deux existent.

---

## 1. `.env` — secrets et overrides

Créer à partir de `.env.example` :
```bash
cp .env.example .env
```

### LLM (clé API uniquement)

| Variable | Obligatoire | Description |
|---|---|---|
| `NVIDIA_API_KEY` | Oui (pour NVIDIA) | Clé API de build.nvidia.com |

Le provider, le modèle et la `base_url` se configurent dans `config.yaml` (§2). Les variables d'environnement `LLM_PROVIDER`, `LLM_MODEL`, `LLM_BASE_URL` restent acceptées comme override ponctuel.

Pour OpenAI, Anthropic, Groq, etc., LiteLLM lit les clés API standards (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GROQ_API_KEY`, …) directement depuis l'environnement.

### Discord

| Variable | Obligatoire | Description |
|---|---|---|
| `DISCORD_BOT_TOKEN` | Oui | Token bot depuis le portail développeur |
| `DISCORD_CHANNEL_ID` | Oui | ID du channel où le bot répond **et** poste les alertes (un seul fil unifié) |
| `DISCORD_USER_ID` | Recommandé | ID de ton compte — si défini, **seul ce user** peut dialoguer avec STEVEN |

Omettre `DISCORD_USER_ID` ouvre le bot à tous les membres du channel — à utiliser uniquement sur un serveur privé.

_(la sandbox se configure exclusivement dans `config.yaml`, section `sandbox` — voir §2.)_

---

## 2. `config.yaml` — comportement de l'agent

### Section `llm`

```yaml
llm:
  provider: nvidia_nim
  model: nvidia/llama-3.1-nemotron-70b-instruct
  base_url: https://integrate.api.nvidia.com/v1
  temperature: 0.2
  max_tokens: 4096
  max_iterations: 15
```

| Clé | Description |
|---|---|
| `provider`, `model` | Identifiants LiteLLM (`openai`, `anthropic`, `groq`, `ollama`, …). Override possible via `LLM_PROVIDER`/`LLM_MODEL` dans l'environnement. |
| `base_url` | Endpoint OpenAI-compatible. Laisser vide pour utiliser le défaut du provider. Override : `LLM_BASE_URL`. |
| `temperature` | 0.0–1.0. Garder bas (≤ 0.3) pour la fiabilité des scripts générés. |
| `max_tokens` | Tokens max par réponse du LLM (impacte les longs scripts). |
| `max_iterations` | **Garde-fou critique** : le nombre max d'itérations TDD (write/test/patch/…) par conversation. Si atteint, le bot répond "Limite atteinte" et abandonne. Monter à 25-30 pour des sites complexes ; baisser à 10 pour économiser des tokens. |

**Exemples multi-fournisseurs** (à reporter dans `config.yaml`) :

```yaml
# OpenAI
llm: { provider: openai, model: gpt-4o-mini }

# Ollama local
llm: { provider: ollama, model: ollama/qwen2.5-coder:32b, base_url: http://localhost:11434 }

# Groq
llm: { provider: groq, model: groq/llama-3.3-70b-versatile }
```

### Section `memory` (dédoublonnage vectoriel)

```yaml
memory:
  vector_db: chromadb
  persist_dir: data/chroma
  collection: news
  dedup_threshold: 0.92
```

| Clé | Description |
|---|---|
| `persist_dir` | Chemin de la base ChromaDB locale. |
| `collection` | Nom logique (ignorer sauf multi-projets sur la même machine). |
| `dedup_threshold` | **Paramètre sensible**. Similarité cosinus ≥ ce seuil = doublon. Valeurs indicatives : `0.98` = strict (seuls les quasi-copies sont filtrées) ; `0.92` = défaut équilibré ; `0.85` = agressif (peut masquer des mises à jour légitimes). |

### Section `database`

```yaml
database:
  url: sqlite:///data/steven.db
```

URL SQLAlchemy, surchargeable par la variable d'environnement `DATABASE_URL`.

- **SQLite (défaut dev)** : `sqlite:///data/steven.db` — chemin résolu par rapport à la racine du projet.
- **Postgres (prod)** : `postgresql+psycopg://user:password@host:5432/steven` (driver `psycopg[binary]` installé par `requirements.txt`).

Les migrations sont gérées par **Alembic** (`alembic upgrade head`, appelé automatiquement au démarrage par `db.init_db()`). Tables présentes :

- `sources` — une ligne par URL surveillée.
- `events` — historique des items extraits (score, résumé).
- `pending_alerts` — file d'attente des alertes à envoyer (drainée par le bot).
- `memories` — préférences persistantes injectées dans le prompt.
- `llm_usage` — historique des appels LLM (tokens, coût, latence) pour audit coût.
- `alembic_version` — version de migration courante (géré par Alembic).

Pour passer à Postgres : créer la base, mettre à jour `database.url` (ou `DATABASE_URL`), puis `.venv/bin/alembic upgrade head`.

### Section `observability`

```yaml
observability:
  log_format: console   # "console" (dev, lisible) ou "json" (prod, ingestion)
  log_level: INFO
  prometheus_port: 9100 # 0 pour désactiver
  otel_endpoint: ""     # ex. "http://otel-collector:4317" — vide = tracing off
  otel_service_name: steven
```

- **Logs structurés** (`structlog`) : chaque événement est un dict sérialisé. Les clés passées en kwargs (`log.info("event", key=value)`) deviennent des champs indexables.
- **Métriques Prometheus** exposées sur `http://localhost:<prometheus_port>/metrics`. Principales séries : `steven_llm_calls_total`, `steven_llm_cost_usd_total`, `steven_orchestrator_iterations`, `steven_tool_calls_total`, `steven_runner_items_total`, `steven_alerts_sent_total`, `steven_pending_alerts_backlog`.
- **Tracing OpenTelemetry** : désactivé si `otel_endpoint` est vide. Sinon spans émis via gRPC OTLP (Jaeger, Tempo, etc.) pour chaque tour utilisateur, appel LLM et exécution de tool.

Variables d'environnement d'override : `LOG_FORMAT`, `LOG_LEVEL`, `OTEL_EXPORTER_OTLP_ENDPOINT`.

### Section `alerts`

```yaml
alerts:
  threshold: 7
  recap_cron: "0 8 * * 1"
```

| Clé | Description |
|---|---|
| `threshold` | Score minimum (1–10) pour déclencher une alerte immédiate. En dessous → stockage pour recap. |
| `recap_cron` | Expression cron du recap périodique. Défaut : lundi 8h. |

### Section `notifiers`

```yaml
notifiers:
  active_channels:
    - discord
  alert_poll_interval_seconds: 5
```

| Clé | Description |
|---|---|
| `active_channels` | Liste des notifiers à démarrer. Chaque nom doit correspondre à l'attribut `name` d'une classe `BaseNotifier` découvrable dans `notifiers/*_notifier.py`. Voir [customization.md#ajouter-un-notifier](customization.md#ajouter-un-notifier). |
| `alert_poll_interval_seconds` | Fréquence à laquelle le bot vide la file `pending_alerts`. Baisser pour plus de réactivité (min pratique : 1s), monter pour alléger la charge. |

### Section `sandbox`

```yaml
sandbox:
  image: steven-sandbox
  timeout_seconds: 60
  memory_limit: 512m
  cpus: "1.0"
  network: none
```

| Clé | Description |
|---|---|
| `image` | Nom de l'image Docker. |
| `timeout_seconds` | Timeout d'une exécution. Un script dépassant ce délai est tué. |
| `memory_limit` | Format Docker (`512m`, `1g`). Protège contre les fuites mémoire. |
| `cpus` | Limite de CPU en parts (`1.0` = 1 cœur). |
| `network` | `none` (défaut pour les tests hors-réseau) ou `bridge` (réseau activé). **Note** : `test_script` et le runner cron passent `allow_network=true` qui force `bridge` indépendamment de ce défaut. |

### Section `paths`

```yaml
paths:
  scripts_dir: scripts
  tmp_scripts_dir: tmp_scripts
  prompts_dir: prompts
  logs_dir: logs
```

Chemins relatifs à la racine du projet. **Sécurité** : `scripts_dir` et `tmp_scripts_dir` sont la whitelist absolue de l'agent. Tous les tools refusent techniquement d'écrire ailleurs (`tools/_common.py::resolve_safe_path`). Changer ces chemins n'élargit pas la permission — juste déplace la prison.

---

## 3. Valider sa configuration

Après toute modification :
```bash
.venv/bin/python -c "from config.settings import get_settings; import json; print(json.dumps(get_settings().model_dump(), indent=2, default=str))"
```

Affiche la config fusionnée effective, sans secret brut si tu redacts côté terminal.

## 4. Rechargement à chaud

**Non supporté.** `get_settings()` est mémoïsé (`lru_cache`). Après édition de `config.yaml` ou `.env`, redémarrer `main.py`. Les entrées cron déjà installées ne sont pas impactées — seul le comportement du bot l'est.

## 5. Multi-environnements (dev/prod)

Pas de support natif, deux approches :
- Un répertoire par env, chacun avec son propre `.venv`, `data/`, `.env`.
- Surcharger `LLM_MODEL`, `DISCORD_CHANNEL_ID` au lancement :
  ```bash
  LLM_MODEL=gpt-4o-mini DISCORD_CHANNEL_ID=... .venv/bin/python main.py
  ```
