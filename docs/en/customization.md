# Customization

Three levels of extensibility, **from lightest to most powerful**:

1. **Prompts** — modify personality and criteria by editing 3 Markdown files (no Python).
2. **Notifiers** — add a channel (Telegram, Email, Matrix...) by dropping 1 Python file.
3. **Tools** — give the agent a new capability (e.g. Playwright) by dropping 1 Python file.

---

## Prompt personality

All prompts live in `prompts/`. Markdown format, reloaded on every LLM call (no need to restart the bot).

### `prompts/system_core.md` — Constitution

**What:** the system instruction loaded at the start of every conversation with the orchestrator.

**Contains by default:**
- Absolute rules (no core modification, no arbitrary shell, mandatory TDD).
- The required output format for generated scripts (JSON list on stdout).
- The steps of the TDD loop.

**Modification use cases:**

<details><summary>Enforce response language</summary>

```markdown
## Language
You **always** reply in English, regardless of the user's language. Do not translate URLs, article titles, or proper nouns.
```
</details>

<details><summary>Limit scope of action</summary>

```markdown
## Additional restrictions
- Never agree to monitor an .onion site or a site listed in data/blacklist.txt.
- Refuse any request to scrape behind a login — redirect the user to an official API.
```
</details>

<details><summary>Response style</summary>

```markdown
## Tone
- Ultra-concise: reply in **3 lines maximum** after each action.
- Never comment on your own reasoning.
- Use emojis at the start of each log line: ✅ success, ⚠️ warning, ❌ failure.
```
</details>

**Warning**: do not remove the security rules (path whitelist, TDD). They are also technically enforced by the tools, but the LLM reasons better if it knows them.

### `prompts/analysis_criteria.md` — scoring grid

**What:** injected into the `core/scorer.py` system prompt for each event evaluation.

**Use cases:**

<details><summary>"Cybersecurity watch" profile</summary>

```markdown
# Cyber watch criteria

**10** — Critical CVE (CVSS ≥ 9), unpatched RCE, major data leak (>10k records).
**8-9** — New vulnerability exploited in the wild, advisory from CISA/CERT.
**5-7** — Technical publication detailing a new attack vector, major conference.
**3-4** — Software patch without public PoC.
**1-2** — Marketing, re-upload, opinion piece with no new facts.

## Strong signals
- Names: CISA, CERT, NIST, Mitre, ANSSI.
- Tracked technologies: Linux kernel, OpenSSH, OpenSSL, systemd, Kubernetes.

## To ignore
- "Top 10 tips for..." and SEO articles.
- Promotional webinars.
```
</details>

<details><summary>"Space watch" profile</summary>

```markdown
# Space watch criteria

**10** — Major launch, mission failure, groundbreaking scientific discovery.
**8-9** — Official NASA/ESA/CNES announcement, milestone reached (orbit, landing).
**5-7** — Observation results, update on ongoing mission.
**1-4** — Rumor, opinion, recycling of older news.
```
</details>

### `prompts/recap_format.md` — digest structure

Free template. The LLM interprets and produces a digest that **respects** this format (not reproduced identically). Ultra-short example:

```markdown
# Digest {period}

## 🚨 Critical
- {title} — {1-sentence summary}

## 📌 Notable
- {title} — {summary}

## 📊 {N} events, {M} alerts
```

---

## Add a notifier

The `notifiers/` folder is auto-discovered by `notifiers/_registry.py::_discover`. A new channel = a new file.

### Minimal contract

```python
# notifiers/telegram_notifier.py
from notifiers.base import BaseNotifier

class TelegramNotifier(BaseNotifier):
    name = "telegram"       # identifier used in config.yaml

    def __init__(self, on_user_message):
        super().__init__(on_user_message)
        # load your secrets here

    def start(self):
        # blocking loop: listen for messages + drain alerts
        ...
```

### The 3 responsibilities of a notifier

1. **Listen to user messages** and pass them to `self._on_user_message(text)` (coroutine returning the LLM's text reply).
2. **Drain the alerts queue** (`core.db.fetch_pending_alerts` / `mark_alert_sent`) and send them to the channel.
3. **Format alerts** with `notifiers.base.format_alert(event)` for visual consistency across channels.

### Complete example: Telegram

```python
# notifiers/telegram_notifier.py
import asyncio
import json
import logging

from telegram import Update
from telegram.ext import Application, MessageHandler, filters, ContextTypes

from config.settings import get_settings
from core import db
from notifiers.base import BaseNotifier, format_alert

log = logging.getLogger(__name__)


class TelegramNotifier(BaseNotifier):
    name = "telegram"

    def __init__(self, on_user_message):
        super().__init__(on_user_message)
        s = get_settings().notifiers
        self.token = s.telegram_token        # add this field to NotifierSettings
        self.chat_id = int(s.telegram_chat_id)
        self.poll_interval = s.alert_poll_interval_seconds

    def start(self):
        if not self.token:
            raise RuntimeError("Missing TELEGRAM_TOKEN")

        app = Application.builder().token(self.token).build()
        app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, self._on_text))

        async def post_init(application):
            asyncio.create_task(self._drain_forever(application.bot))

        app.post_init = post_init
        app.run_polling()

    async def _on_text(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if update.effective_chat.id != self.chat_id:
            return
        reply = await self._on_user_message(update.message.text)
        if reply:
            for i in range(0, len(reply), 4000):
                await update.message.reply_text(reply[i:i+4000])

    async def _drain_forever(self, bot):
        while True:
            try:
                rows = await asyncio.to_thread(db.fetch_pending_alerts, 50)
                for row in rows:
                    event = json.loads(row["event_json"])
                    text = event["message"] if event.get("_raw") else format_alert(event)
                    await bot.send_message(self.chat_id, text)
                    await asyncio.to_thread(db.mark_alert_sent, row["id"])
            except Exception:
                log.exception("telegram drain error")
            await asyncio.sleep(self.poll_interval)
```

Enable in `config.yaml`:
```yaml
notifiers:
  active_channels:
    - telegram
```

Add secrets in `.env`:
```
TELEGRAM_TOKEN=...
TELEGRAM_CHAT_ID=...
```

**And that's it.** Not a single core line touched.

### Exposing new secrets/config

Add to `config/settings.py`:

```python
class NotifierSettings(BaseModel):
    # ... existing ...
    telegram_token: str = ""
    telegram_chat_id: str = ""
```

And in `get_settings()`:
```python
notifiers = NotifierSettings(
    # ... existing ...
    telegram_token=os.getenv("TELEGRAM_TOKEN", ""),
    telegram_chat_id=os.getenv("TELEGRAM_CHAT_ID", ""),
)
```

### Simultaneous multi-notifiers

Multiple active channels? Current limitation: `main.py` only runs `notifiers[0].start()` (single blocking loop). For multi-channel, wrap each `start()` in a thread:

```python
# main.py (patch)
import threading
for n in notifiers:
    threading.Thread(target=n.start, daemon=True, name=n.name).start()
threading.Event().wait()   # blocks main
```

**Warning**: the current `pending_alerts` queue is drained by **each** notifier independently — each alert will be sent N times. For proper multi-channel, add an `alert_deliveries(alert_id, channel)` table and mark per channel (not implemented for the MVP).

### Testing a new notifier

```python
# tests/test_mynotifier.py
from notifiers._registry import available_notifiers

def test_my_notifier_discovered():
    assert "mynotifier" in available_notifiers()
```

Also see `tests/test_notifier_registry.py` for the test that simulates a hot file drop.

---

## Add a tool

`tools/registry.py::ToolRegistry._load` scans `tools/*_tool.py`. Each file exposes:

- **`NAME: str`** — function name on the LLM side.
- **`SCHEMA: dict`** — OpenAI function-calling schema.
- **`run(**kwargs) -> Any`** — implementation, JSON-serializable return.

### Security rules

**Mandatory**: any tool that touches the file system **must** go through `tools._common.resolve_safe_path`. This guarantees that the agent cannot escape `scripts/` and `tmp_scripts/`.

```python
from tools._common import resolve_safe_path, ToolError

def run(path: str):
    p = resolve_safe_path(path, writable=True, must_exist=True)
    # p is guaranteed safe.
```

### Example: Playwright tool (JS rendering)

Use case: the agent needs to scrape a client-side site that doesn't work with `httpx + BeautifulSoup`. We expose a `fetch_dynamic` tool that launches Playwright in the sandbox.

**Step 1 — Extend the sandbox**

```dockerfile
# Dockerfile.sandbox
FROM mcr.microsoft.com/playwright/python:v1.48.0-jammy
RUN pip install --no-cache-dir feedparser beautifulsoup4 httpx requests lxml \
    && useradd -m -u 1000 steven
WORKDIR /work
USER steven
ENTRYPOINT ["python"]
```

Rebuild: `docker build -t steven-sandbox -f Dockerfile.sandbox .`

**Step 2 — Create the tool**

```python
# tools/fetch_dynamic_tool.py
from tools._common import run_in_sandbox, resolve_safe_path
from pathlib import Path

NAME = "fetch_dynamic"
SCHEMA = {
    "type": "function",
    "function": {
        "name": NAME,
        "description": (
            "Fetches the HTML of a client-side rendered page via Playwright. "
            "ONLY use if httpx + BeautifulSoup fails (empty page or JS required)."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "url": {"type": "string"},
                "wait_selector": {"type": "string", "description": "CSS selector to wait for before extraction."},
                "timeout": {"type": "integer", "default": 30},
            },
            "required": ["url"],
        },
    },
}


def run(url: str, wait_selector: str = "body", timeout: int = 30) -> dict:
    # Writes a disposable script that calls Playwright, executes it, returns HTML.
    import shlex, textwrap
    script_body = textwrap.dedent(f"""
        import json
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            b = p.chromium.launch(headless=True)
            page = b.new_page()
            page.goto({url!r}, timeout={timeout*1000})
            page.wait_for_selector({wait_selector!r}, timeout={timeout*1000})
            print(json.dumps({{"html": page.content()[:200_000]}}))
            b.close()
    """).strip()

    from config.settings import PROJECT_ROOT, get_settings
    tmp = PROJECT_ROOT / get_settings().paths.tmp_scripts_dir / "_fetch_dynamic.py"
    tmp.write_text(script_body, encoding="utf-8")

    result = run_in_sandbox(tmp, timeout=timeout + 10, allow_network=True)
    tmp.unlink(missing_ok=True)

    if result.exit_code != 0:
        return {"error": result.stderr[-1000:]}
    import json
    return json.loads(result.stdout)
```

**Step 3 — Restart `main.py`**

The auto-discovery picks up the tool. The agent will see it in `registry.schemas` on the next LLM call. Update `prompts/system_core.md` to mention the availability of this tool:

```markdown
## Scraping tools
- `feedparser` for RSS (via standard sandbox).
- `httpx + BeautifulSoup` for static HTML.
- `fetch_dynamic` for client-side JS pages (use as a last resort).
```

### Useful tool patterns to consider

| Idea | Benefit |
|---|---|
| `search_duckduckgo` | Allows the agent to search for an RSS URL itself before coding the scraper. |
| `inspect_url` | `httpx.head` + detection of Content-Type, size, cache headers — helps the agent pick the strategy. |
| `list_sources` / `delete_source` | Complete chatops: currently only `promote_script` exists. |
| `update_source_criteria` | Modify a source's criteria without recreating it. |

---

## Adding libraries to the sandbox

If the agent repeatedly fails with `ModuleNotFoundError: X`, the lib is not in the sandbox image. Two approaches:

### Option A — Add to the image (recommended)

```dockerfile
# Dockerfile.sandbox
RUN pip install --no-cache-dir feedparser beautifulsoup4 httpx requests lxml \
    playwright selenium pyppeteer         # new libs here
```

Rebuild: `docker build -t steven-sandbox -f Dockerfile.sandbox .`

### Option B — Let the agent pip install at runtime

**Not recommended** because:
- Latency (download + install on each run).
- Requires `--network=bridge` always active.
- The `:ro` mount prevents installing in /work — would need to install with `--user` in a writable directory = complicated.

Stick with A.

---

## Changing LLM on the fly

No need to touch the code. Modify `.env`:

```
LLM_PROVIDER=openai
LLM_MODEL=gpt-4o-mini
```

Restart `main.py`. All calls (`orchestrator`, `scorer`, `recap`) switch via LiteLLM.

**Gotcha**: some models do not support function-calling. STEVEN will not work with them for the orchestrator (which depends on tools). Compatible list: GPT-4o/4-turbo, Claude 3+, Llama 3.1+ via NIM/Groq, Mistral Large, Gemini 1.5+.

---

## Changing the vector database

In `config.yaml`, `memory.vector_db` is declarative but currently **only `chromadb` is implemented**. To add LanceDB:

1. Create `core/memory_lancedb.py` with the same interface as `core/memory.py::SemanticMemory` (`is_duplicate`, `store`, `count`).
2. In `core/memory.py`, replace the current class with a factory switch:
   ```python
   def SemanticMemory():
       backend = get_settings().memory.vector_db
       if backend == "chromadb":
           from ._chroma import ChromaMemory
           return ChromaMemory()
       if backend == "lancedb":
           from ._lance import LanceMemory
           return LanceMemory()
       raise ValueError(f"Unknown vector_db: {backend}")
   ```

Not implemented in the MVP — but the separation exists to make it trivial.

---

## Summary: what to change for what need?

| Need | File to modify |
|---|---|
| Tone, style, reply language | `prompts/system_core.md` |
| What makes a 10/10 | `prompts/analysis_criteria.md` |
| Digest structure | `prompts/recap_format.md` |
| Alert threshold | `config.yaml → alerts.threshold` |
| Deduplication strictness | `config.yaml → memory.dedup_threshold` |
| Change LLM | `.env → LLM_MODEL`, `LLM_PROVIDER` |
| Add a channel (Telegram...) | Create `notifiers/<name>_notifier.py` |
| Give a new capability to the agent | Create `tools/<name>_tool.py` |
| Add a Python lib to the sandbox | `Dockerfile.sandbox` + rebuild |
| Modify security limits (memory, CPU) | `config.yaml → sandbox` |
