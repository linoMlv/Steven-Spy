# Usage

STEVEN is driven **entirely in natural language** from Discord. No slash commands, no prefixes, no special syntax — you talk to it like a colleague.

---

## 1. Start the bot

```bash
.venv/bin/python main.py
```

The process stays in the foreground. To detach:

```bash
# Option A: nohup
nohup .venv/bin/python main.py > logs/bot.log 2>&1 &

# Option B: systemd user service (recommended) — see operations.md
```

As long as the bot is running:
- It replies to your messages in the configured channel.
- It drains the `pending_alerts` queue (SQLite) every 5 s and posts accumulated alerts.

If you stop it, alerts **still accumulate** in the queue (cron keeps producing them) and will be delivered on restart.

---

## 2. First messages — sanity check

> **you**: `hello`
>
> **steven**: *Hello. I'm ready to monitor sources for you. Tell me what you'd like to watch.*

The exact wording varies — it's a free-form LLM response. No reply? See [operations.md#the-bot-does-not-reply](operations.md#the-bot-does-not-reply).

---

## 3. Main scenario: add a source

### 3.1 Recommended phrasing

The more precise your request, the fewer TDD iterations needed (= fewer tokens, faster).

**Minimum viable:**
> `watch https://hnrss.org/newest every hour`

**Ideal:**
> `watch the RSS feed https://hnrss.org/newest every 30 minutes. Alert me urgently whenever there's an article about Rust or WebAssembly. Ignore promotional posts.`

The three useful pieces:
1. **URL or source description** (RSS, HTML page, API…).
2. **Frequency** (every X minutes/hours, or a direct cron expression).
3. **Relevance criteria** — keywords, themes, topics to ignore. Stored in `sources.criteria` and re-injected into the scorer prompt on every run.

### 3.2 What the agent does (behind the scenes)

While you see *"STEVEN is typing..."*:

1. Analyzes the URL and picks a strategy (`feedparser` for RSS, `httpx + BeautifulSoup` for HTML, etc.).
2. Writes a script in `tmp_scripts/<slug>.py`.
3. Runs it in the Docker sandbox (`docker run --rm --network=bridge steven-sandbox …`).
4. Reads the output: must be a **JSON list** of items `{title, url, content, published}`.
5. On error → reads `stderr`, patches the offending line, retries. Up to 15 iterations (configurable).
6. Script green → `promote_script`: move to `scripts/`, insert into SQLite, add crontab entry.
7. Text reply to you (one, final).

**Typical duration**: 10–30 seconds for a standard RSS, 1–3 minutes for an HTML site with light JS, failure on heavily protected sites (Cloudflare, etc.) — in that case add Playwright as a tool, see [customization.md#add-a-tool](customization.md#add-a-tool).

### 3.3 Expected reply

> *Monitoring enabled for `https://hnrss.org/newest`.*
> *Script: `scripts/hnrss_newest.py`*
> *Frequency: every 30 min (`*/30 * * * *`)*
> *Source ID: 3*
> *You'll receive an alert for any article mentioning Rust or WebAssembly.*

---

## 4. Receiving alerts

On every cron tick, `runner.py`:
1. Runs the script in the sandbox.
2. For each returned item:
   - **Deduplication** via ChromaDB (similarity ≥ 0.92 = dropped).
   - **Scoring** 1–10 via LLM + `prompts/analysis_criteria.md` + source-specific criteria.
   - If score ≥ threshold (default 7) → row in `pending_alerts`.

The bot drains the queue within 5 s and you see in the channel:

> 🚨 **Alert 9/10** — Rust 1.84 released with major async improvements
> *This release bundles a Tokio-compatible scheduler rewrite...*
> *Relevance: official release, tracked Rust topic*
> https://blog.rust-lang.org/...

Format defined in `notifiers/base.py::format_alert`.

---

## 5. Managing existing sources

STEVEN has no built-in "list/delete" command: you talk to it. Internally it has access to `query_sources`, `query_events`, and `unpromote_script` tools.

> `what sources are you watching?`

The agent calls `query_sources()` and summarizes the list (id, url, cron, criteria).

> `how many 9+ alerts this week?`

The agent calls `query_events(min_score=9, since_hours=168)` and counts.

> `stop watching hnrss`

The agent fetches the `source_id` via `query_sources`, then calls `unpromote_script(source_id)` which:
- removes the crontab entry,
- deletes the file in `scripts/`,
- marks the source inactive in the DB (historical events stay available).

---

## 6. Periodic digest

By default, a digest is generated **every Monday at 8 AM** (`alerts.recap_cron`). It contains:
- Events with score ≥ 7 (alert recap).
- Events 4–6 (useful non-alerted context).
- Overall stats.

To trigger manually:
```bash
.venv/bin/python -m scheduler.recap
```

The digest uses the `prompts/recap_format.md` template — fully customizable (see [customization](customization.md#prompt-personality)).

**Digest cron install**: automatic on first `main.py` launch (idempotent — re-running the bot won't duplicate). The entry is tagged `steven:recap`.

---

## 7. Sample phrasings (tested)

| Intent | Phrase |
|---|---|
| Simple monitoring | `watch https://example.com/blog every hour` |
| With criteria | `watch the NASA RSS and alert me only for Artemis, SpaceX, or a commercial launch` |
| Fine-grained frequency | `watch https://status.example.com every 2 min, immediate alert on any downtime` |
| Multi-source | `watch these 3 blogs: {url1}, {url2}, {url3}, hourly each` → the agent creates 3 scripts |
| Introspection | `how many level-10 alerts this week?` → SQL query via tools |
| Adjustment | `lower NASA to 30 min` → cron update |

---

## 8. Persistent memory (unlimited lifetime)

STEVEN does **not** remember one message to the next — each request starts fresh (constitution + memory + your message). But it can **permanently remember** preferences via two tools:

> *"remember that for all blogs, the default cron is every hour"*

→ calls `remember(...)` and stores the rule in SQLite. Next time you say `watch this blog`, it will apply `0 * * * *` automatically.

Other examples:
- *"remember my API key for service X: `xyz123`"*
- *"by default, ignore .ru sites"*
- *"my 10/10 criteria always include critical CVEs"*

To see/forget:
> *"what do you remember?"* → it lists entries with IDs.
> *"forget entry 4"* → `forget(4)`.

Inspect via SQL:
```bash
sqlite3 data/steven.db "SELECT * FROM memories"
```

## 9. Operational limits

- **No conversational memory**: referring to "what we said earlier" won't work. Rephrase, or ask it to `remember`.
- **Off-topic refusal**: ask for a recipe or a poem → polite refusal and back to mission. Loosen by editing `prompts/system_core.md`.
- **No streaming**: the bot replies once after the full TDD loop.
- **One request at a time**: a `threading.Lock` serializes requests. During a long TDD loop, other messages wait.
- **Dynamic sites**: the sandbox lacks Chromium. Client-side rendered sites → add Playwright (see customization).

---

## 10. Quick user-side diagnostics

| Symptom | Likely cause |
|---|---|
| *"STEVEN is typing..."* for several minutes | TDD loop in progress — normal on complex sites. After 10 min, check logs. |
| Bot replies "iteration limit reached" | Raise `llm.max_iterations` or rephrase more precisely. |
| No alert arrives | See [operations.md#no-alerts-arrive](operations.md#no-alerts-arrive). |
| Bot replies in another language | The LLM mirrors your writing language. Rephrase — or edit `prompts/system_core.md` to enforce a language. |
