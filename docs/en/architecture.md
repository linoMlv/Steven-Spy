# Technical architecture

## Overview

```
┌──────────────┐    chatops   ┌─────────────────┐  function  ┌─────────────┐
│     User     │◀────────────▶│   Discord Bot   │──calling──▶│  tools/*    │
└──────────────┘              │    (main.py)    │            │  + sandbox  │
                              │  Orchestrator   │            │   Docker    │
                              └─────────────────┘            └─────────────┘
                                      │ ▲
                                      │ │ drain (5s)
                              ┌───────▼─┴──────┐
                              │    SQLite      │
                              │ pending_alerts │
                              │    events      │
                              │    sources     │
                              └────────────────┘
                                      ▲
                                      │ enqueue
                              ┌───────┴────────┐   docker   ┌─────────────┐
                              │   runner.py    │─────run──▶│  scripts/*  │
                              │  (invoked by   │            │   sandbox   │
                              │     cron)      │            │   Docker    │
                              └────────────────┘            └─────────────┘
                                      │
                                      │ score + dedup
                              ┌───────▼────────┐
                              │    ChromaDB    │
                              │  (vector mem)  │
                              └────────────────┘
```

---

## Components and responsibilities

### `main.py` — long-running process
- Instantiates a single `Orchestrator` (persistent conversation history).
- Starts the active `BaseNotifier`(s). For the MVP, `DiscordNotifier`.
- The Discord notifier opens the gateway connection and runs two concurrent tasks:
  1. `on_message` → route to `Orchestrator.handle_user_message()`.
  2. `_drain_alerts_forever()` → poll `pending_alerts` every 5 s.

### `agent/orchestrator.py` — **stateless** brain
`Orchestrator` class:
- Loads `prompts/system_core.md` as constitution **once** at startup.
- On each `handle_user_message(text)` call:
  1. Builds a fresh `messages = [system, user]` list. The `system` is the constitution concatenated with the **persistent memory** reloaded from SQLite (`db.list_memories()`).
  2. Loops `max_iterations` times on `litellm.completion(...)` until a text response is produced.
  3. Intra-turn tool calls accumulate in the local list (TDD loop) then are discarded on exit.
- **No conversational state is kept between user messages.** Each turn's context is: constitution + memories + 1 message. That's what makes the system predictable and token-frugal, especially on small-context open-source models.

### Persistent memory (`memories` table + `remember`/`forget` tools)
- Stored in SQLite (`memories(id, content, created_at)`).
- Injected into the system prompt on every turn under the `## Persistent memory` section.
- The agent calls `remember(content)` to add, `forget(memory_id)` to remove.
- Meant for: preferences (default cron), conventions, API keys, personal rules.
- **Independent of conversational context** — it's the only state surviving between messages.

### `core/core_agent.py` — ingestion pipeline
Immutable (never touched by the LLM agent). Called by `scheduler/runner.py` on each cron tick.

`CoreAgent.process_item(source_id, raw)`:
1. Extracts `title`, `content`, `url` from the raw dict.
2. `SemanticMemory.is_duplicate(fulltext)` → ChromaDB query k=1, similarity ≥ 0.92 → early return.
3. `score_item(title, content, criteria)` → LLM call via `scorer.py` → `ScoreResult(score, reason, summary)`.
4. `router.route(score)` → `RoutingDecision(alert, store, reason)`.
5. Stores in ChromaDB (embedding) **and** in SQLite `events` (traceability).
6. If `alert` → calls `alert_fn(event)` = `dispatch_alert` → enqueues SQLite `pending_alerts`.

### `core/memory.py` — ChromaDB
- Persistent client on `data/chroma/`.
- Collection `news` with `hnsw:space=cosine`.
- `is_duplicate` computes `1 - distance` as similarity; compares to configured threshold.
- Embeddings: multilingual model (`paraphrase-multilingual-MiniLM-L12-v2` via sentence-transformers), downloaded on first use.

### `core/scorer.py` — LLM evaluation
- System prompt = `prompts/analysis_criteria.md` + `source.criteria` (source-specific).
- Forces strict JSON `{score, reason, summary}` (regex extraction as fallback if the LLM rambles).
- Independent of the notifier → CLI-usable.

### `core/router.py`
20 lines. Compares score to threshold, returns a `RoutingDecision`. Centralizes alert/digest logic for easier testing.

### `core/db.py` — SQL (SQLite/Postgres via SQLAlchemy Core)
Main tables:

**`sources`** — one row per monitored URL.
```sql
id, name, url, script_path, cron_expr, criteria, active, created_at
```

**`events`** — archive of every (deduplicated) extracted item.
```sql
id, source_id, title, url, content_hash, score, summary, alerted, created_at
```

**`pending_alerts`** — producer/consumer queue.
```sql
id, event_json, created_at, sent_at
```
`sent_at IS NULL` = to be delivered. The bot UPDATEs `sent_at = now()` after delivery.

**`memories`**, **`llm_usage`**, **`alembic_version`** — see [configuration.md#section-database](configuration.md#section-database).

---

## The TDD pattern — how STEVEN writes code

The `tools/` folder exposes Python functions with a JSON schema (OpenAI function-calling convention). Auto-discovery in `tools/registry.py` scans `tools/*_tool.py` at startup.

**Core tools:**

| Tool | Scope | Role |
|---|---|---|
| `list_directory` | scripts/, tmp_scripts/ | Inspect workspace |
| `read_file` | scripts/, tmp_scripts/ | Re-read (paginated) |
| `write_file` | tmp_scripts/ only | First draft |
| `patch_file` | tmp_scripts/ only | Unique search-and-replace |
| `delete_file` | scripts/, tmp_scripts/ | Removal |
| `clear_directory` | tmp_scripts/ only | Fresh start |
| `test_script` | scripts/, tmp_scripts/ | Sandbox execution + stdout/stderr capture |
| `promote_script` | tmp → scripts + cron | **Customs**: validate, move, register |
| `unpromote_script` | deactivate source | Reverse of `promote_script` |
| `query_sources` / `query_events` | DB reads | Introspection from chat |
| `remember` / `forget` | memories table | Persistent preferences |

**Critical guardrail** — `tools/_common.py::resolve_safe_path`:
1. Normalizes the path (`Path.resolve()`).
2. Checks it is `is_relative_to()` at least one whitelisted directory.
3. Otherwise raises `ToolError`.

So `../../etc/passwd`, `/absolute/path`, `scripts/../core/x.py` are all rejected, even if the LLM tries.

---

## The Docker sandbox

`tools/_common.py::run_in_sandbox` builds this at every execution:

```
docker run --rm
  --network={none|bridge}
  --memory={config.sandbox.memory_limit}
  --cpus={config.sandbox.cpus}
  -v {tmp_scripts|scripts}:/work:ro      # read-only
  {image}                                # entrypoint=python
  /work/{script}
```

**Guaranteed isolation**:
- `:ro` mount → the script cannot write anywhere in the host directory.
- `--network=none` by default; only enabled when the agent explicitly requests it.
- Image without system tools (no `bash`, `curl`, etc. in the user PATH).
- Non-root user (`steven`, uid 1000) in the Dockerfile.
- Timeout handled Python-side (`subprocess.run(..., timeout=...)`).

---

## User request flow (chronological)

```
T+0.0s   "watch hnrss hourly"
T+0.1s   on_message → asyncio.to_thread → Orchestrator.handle_user_message
T+0.1s   [iter 1] LLM → tool_call: write_file(tmp_scripts/hnrss.py, ...)
T+3.0s   write_file.run → resolve_safe_path → Path.write_text
T+3.0s   [iter 2] LLM → tool_call: test_script(tmp_scripts/hnrss.py, allow_network=true)
T+8.0s   docker run ... → exit_code=0, stdout="[...]"
T+8.0s   [iter 3] LLM → tool_call: promote_script(...)
T+9.0s   shutil.move → db.add_source → CronTab.new → write
T+9.5s   [iter 4] LLM → text "Monitoring enabled..."
T+9.5s   Orchestrator return → DiscordNotifier.send
T+10.0s  User sees the reply
```

---

## Cron execution flow (chronological)

```
T+0      cron fires: runner.py --source-id=3
T+0.1s   db.get_source(3) → {script_path, cron_expr, criteria}
T+0.2s   run_in_sandbox(scripts/hnrss.py, allow_network=True)
T+5.0s   stdout = "[{title, url, ...}, ...]"
T+5.1s   CoreAgent(alert_fn=dispatch_alert)
T+5.2s   for each item:
           - SemanticMemory.is_duplicate → skip or continue
           - score_item → ScoreResult
           - router.route → (alert, store)
           - memory.store + db.record_event
           - if alert: dispatch_alert → db.enqueue_alert (SQLite)
T+10s    runner.py exit
...
T+N+5s   DiscordNotifier._drain_once (every 5s):
           - fetch_pending_alerts()
           - for each: format_alert + channel.send + mark_alert_sent
```

**Decoupling**: the runner is an ephemeral process (may crash), the bot is persistent (reliable drain). The SQLite queue is the glue — tolerates bot downtime.

---

## Plugins and extensibility

Two auto-discovered folders:

### `tools/` — `tools/registry.py::ToolRegistry._load`
Scans `tools/*_tool.py`. Each module must expose:
- `NAME: str` — function-calling identifier
- `SCHEMA: dict` — OpenAI-style JSON schema
- `run(...) -> Any` — implementation

### `notifiers/` — `notifiers/_registry.py::_discover`
Scans `notifiers/*_notifier.py`. Each class must:
- Inherit from `BaseNotifier`
- Have a unique `name: str`
- Implement `start(self) -> None`

**No core modification needed** to add either.

---

## Dependency graph

```
main.py
  └── agent/orchestrator.py
        ├── config/settings.py
        ├── tools/registry.py
        │     └── tools/*_tool.py
        │           └── tools/_common.py (safe_path, sandbox)
        └── notifiers/_registry.py
              └── notifiers/*_notifier.py
                    └── notifiers/base.py
                    └── core/db.py (drain)

scheduler/runner.py
  ├── core/core_agent.py
  │     ├── core/memory.py (chromadb)
  │     ├── core/scorer.py (litellm)
  │     ├── core/router.py
  │     └── core/db.py
  ├── tools/_common.py (run_in_sandbox)
  └── notifiers/alerts.py (dispatch_alert → db.enqueue)
```

No cycles. `core/` never depends on `tools/`, `agent/`, `notifiers/`, or `scheduler/`.

---

## Key architectural decisions

| Choice | Why |
|---|---|
| **SQLite queue** for alerts (no webhook, no network IPC) | No new secret to configure, no extra daemon, bot crash-tolerant, single identity on Discord. |
| **Docker** for the sandbox (not venv, not seccomp) | Trivial network isolation (`--network=none`), portable, native memory/CPU limits. |
| **Local ChromaDB** (not cloud, not Postgres+pgvector) | Zero infrastructure, local files, instant start. |
| **LiteLLM** as the LLM abstraction | Provider swap = change 2 `.env` vars, no code touch. |
| **Auto-discovery** for tools and notifiers | Per PROJECT.md §5: adding a capability = dropping a file. |
| **Markdown prompts** separate from code | A non-dev can tweak personality without touching Python. |
| **One long process** (`main.py`) + **ephemeral cron processes** | Separates interactive from scheduled responsibility; one failing does not bring the other down. |
| **Alembic + SQLAlchemy Core** | SQLite in dev, Postgres in prod without rewriting any query. |
| **Native observability** (Prometheus + OTel + structlog) | Production-ready from day one — cost, latency, errors visible. |

---

## Known constraints and limits

- **Synchronous ChatOps**: `Orchestrator` under a lock → one conversation at a time. A second message waits for the first to finish.
- **Unbounded history**: `self.messages` grows until restart. After N hours of use, context tokens explode. TODO: periodic summarization.
- **No rollback on `promote_script`**: if cron is installed but DB fails (or vice versa), inconsistent state. TODO: atomic transaction + rollback. *(Partially fixed — see current rollback implementation in `promote_script_tool`.)*
- **No clean source deletion** from chat (see [usage.md#managing-existing-sources](usage.md#managing-existing-sources)).
- **No Discord drain retry on HTTP 5xx**: the row stays unsent, retry on next tick (not lost, just delayed).
