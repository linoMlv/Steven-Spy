# Configuration

All configuration fits in **two files**:

- `config.yaml` — behavior and non-sensitive parameters (version it).
- `.env` — secrets (never commit; template in `.env.example`).

Both are merged at startup by `config/settings.py` (a Pydantic model). Environment variables **always override** YAML values when both exist.

---

## 1. `.env` — secrets and overrides

Create from `.env.example`:
```bash
cp .env.example .env
```

### LLM (API key only)

| Variable | Required | Description |
|---|---|---|
| `NVIDIA_API_KEY` | Yes (for NVIDIA) | API key from build.nvidia.com |

Provider, model and `base_url` are configured in `config.yaml` (§2). Environment variables `LLM_PROVIDER`, `LLM_MODEL`, `LLM_BASE_URL` are still accepted as ad-hoc overrides.

For OpenAI, Anthropic, Groq, etc., LiteLLM reads the standard API keys (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GROQ_API_KEY`, …) directly from the environment.

### Discord

| Variable | Required | Description |
|---|---|---|
| `DISCORD_BOT_TOKEN` | Yes | Bot token from the developer portal |
| `DISCORD_CHANNEL_ID` | Yes | Channel ID where the bot replies **and** posts alerts (single unified thread) |
| `DISCORD_USER_ID` | Recommended | Your own ID — if set, **only this user** can talk to STEVEN |

Leaving `DISCORD_USER_ID` unset opens the bot to every channel member — only acceptable on a private server.

_(the sandbox is configured exclusively in `config.yaml`, section `sandbox` — see §2.)_

---

## 2. `config.yaml` — agent behavior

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

| Key | Description |
|---|---|
| `provider`, `model` | LiteLLM identifiers (`openai`, `anthropic`, `groq`, `ollama`, …). Override via env `LLM_PROVIDER`/`LLM_MODEL`. |
| `base_url` | OpenAI-compatible endpoint. Leave empty for the provider default. Override: `LLM_BASE_URL`. |
| `temperature` | 0.0–1.0. Keep low (≤ 0.3) for reliable script generation. |
| `max_tokens` | Max tokens per LLM response (affects long scripts). |
| `max_iterations` | **Critical guardrail**: max TDD iterations (write/test/patch/…) per conversation. On reach, the bot replies "iteration limit reached" and gives up. Raise to 25–30 for complex sites; lower to 10 to save tokens. |

**Multi-provider examples** (drop into `config.yaml`):

```yaml
# OpenAI
llm: { provider: openai, model: gpt-4o-mini }

# Local Ollama
llm: { provider: ollama, model: ollama/qwen2.5-coder:32b, base_url: http://localhost:11434 }

# Groq
llm: { provider: groq, model: groq/llama-3.3-70b-versatile }
```

### Section `memory` (vector deduplication)

```yaml
memory:
  vector_db: chromadb
  persist_dir: data/chroma
  collection: news
  dedup_threshold: 0.92
```

| Key | Description |
|---|---|
| `persist_dir` | Local ChromaDB path. |
| `collection` | Logical name (ignore unless multi-project on the same machine). |
| `dedup_threshold` | **Sensitive knob**. Cosine similarity ≥ this threshold = duplicate. Indicative values: `0.98` = strict (only near-copies filtered); `0.92` = balanced default; `0.85` = aggressive (may hide legitimate updates). |

### Section `database`

```yaml
database:
  url: sqlite:///data/steven.db
```

SQLAlchemy URL, overridable via the `DATABASE_URL` environment variable.

- **SQLite (dev default)**: `sqlite:///data/steven.db` — path resolved relative to the project root.
- **Postgres (prod)**: `postgresql+psycopg://user:password@host:5432/steven` (driver `psycopg[binary]` installed by `requirements.txt`).

Migrations are handled by **Alembic** (`alembic upgrade head`, run automatically at startup by `db.init_db()`). Tables:

- `sources` — one row per monitored URL.
- `events` — extracted items history (score, summary).
- `pending_alerts` — queue of alerts to deliver (drained by the bot).
- `memories` — persistent preferences injected into the prompt.
- `llm_usage` — LLM call history (tokens, cost, latency) for cost auditing.
- `alembic_version` — current migration version (managed by Alembic).

To switch to Postgres: create the database, update `database.url` (or `DATABASE_URL`), then `.venv/bin/alembic upgrade head`.

### Section `observability`

```yaml
observability:
  log_format: console   # "console" (dev, human-readable) or "json" (prod, log ingestion)
  log_level: INFO
  prometheus_port: 9100 # 0 disables
  otel_endpoint: ""     # e.g. "http://otel-collector:4317" — empty = tracing off
  otel_service_name: steven
```

- **Structured logs** (`structlog`): each event is a serialized dict. Keys passed as kwargs (`log.info("event", key=value)`) become indexable fields.
- **Prometheus metrics** exposed at `http://localhost:<prometheus_port>/metrics`. Main series: `steven_llm_calls_total`, `steven_llm_cost_usd_total`, `steven_orchestrator_iterations`, `steven_tool_calls_total`, `steven_runner_items_total`, `steven_alerts_sent_total`, `steven_pending_alerts_backlog`.
- **OpenTelemetry tracing**: disabled if `otel_endpoint` is empty. Otherwise spans are emitted via gRPC OTLP (Jaeger, Tempo, etc.) for each user turn, LLM call, and tool execution.

Environment overrides: `LOG_FORMAT`, `LOG_LEVEL`, `OTEL_EXPORTER_OTLP_ENDPOINT`.

### Section `alerts`

```yaml
alerts:
  threshold: 7
  recap_cron: "0 8 * * 1"
```

| Key | Description |
|---|---|
| `threshold` | Minimum score (1–10) to trigger an immediate alert. Below → stored for the digest. |
| `recap_cron` | Cron expression of the periodic digest. Default: Monday 8 AM. |

### Section `notifiers`

```yaml
notifiers:
  active_channels:
    - discord
  alert_poll_interval_seconds: 5
```

| Key | Description |
|---|---|
| `active_channels` | Notifiers to start. Each name must match a `BaseNotifier` subclass's `name` attribute discoverable in `notifiers/*_notifier.py`. See [customization.md#add-a-notifier](customization.md#add-a-notifier). |
| `alert_poll_interval_seconds` | Frequency at which the bot drains `pending_alerts`. Lower for more responsiveness (practical minimum: 1s), raise for less load. |

### Section `sandbox`

```yaml
sandbox:
  image: steven-sandbox
  timeout_seconds: 60
  memory_limit: 512m
  cpus: "1.0"
  network: none
```

| Key | Description |
|---|---|
| `image` | Docker image name. |
| `timeout_seconds` | Single-execution timeout. Scripts exceeding this are killed. |
| `memory_limit` | Docker format (`512m`, `1g`). Guards against memory leaks. |
| `cpus` | CPU allocation (`1.0` = 1 core). |
| `network` | `none` (default for offline tests) or `bridge` (networking enabled). **Note**: `test_script` and the cron runner pass `allow_network=true`, which forces `bridge` regardless of this default. |

### Section `paths`

```yaml
paths:
  scripts_dir: scripts
  tmp_scripts_dir: tmp_scripts
  prompts_dir: prompts
  logs_dir: logs
```

Paths relative to the project root. **Security**: `scripts_dir` and `tmp_scripts_dir` are the agent's absolute whitelist. All tools technically refuse to write elsewhere (`tools/_common.py::resolve_safe_path`). Changing these paths does not widen permissions — it just moves the jail.

---

## 3. Validate your configuration

After any change:
```bash
.venv/bin/python -c "from config.settings import get_settings; import json; print(json.dumps(get_settings().model_dump(), indent=2, default=str))"
```

Prints the effective merged config (redact secrets in your terminal if copying).

## 4. Hot reload

**Not supported.** `get_settings()` is memoized (`lru_cache`). After editing `config.yaml` or `.env`, restart `main.py`. Installed cron entries are unaffected — only the bot's behavior is.

## 5. Multi-environment (dev/prod)

No native support. Two approaches:
- One directory per env, each with its own `.venv`, `data/`, `.env`.
- Override `LLM_MODEL`, `DISCORD_CHANNEL_ID` at launch:
  ```bash
  LLM_MODEL=gpt-4o-mini DISCORD_CHANNEL_ID=... .venv/bin/python main.py
  ```
