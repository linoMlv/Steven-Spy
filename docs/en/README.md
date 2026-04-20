# STEVEN Documentation

**STEVEN** (System for Treatment and Extraction of Vital Event Networks) is an autonomous AI agent that monitors information sources, writes its own scraping scripts using TDD, semantically filters duplicates, and delivers targeted alerts.

## Table of contents

1. **[installation.md](installation.md)** — prerequisites, dependencies, Docker sandbox, first launch.
2. **[configuration.md](configuration.md)** — `config.yaml` and `.env` explained line by line.
3. **[usage.md](usage.md)** — talking to the bot, practical scenarios, natural commands, digests.
4. **[architecture.md](architecture.md)** — technical view: pipeline, TDD loop, alert queue, database.
5. **[customization.md](customization.md)** — customize prompts, add tools, build new notifiers.
6. **[operations.md](operations.md)** — running it: cron, logs, troubleshooting, security, backups.

## Pick by need

- I want to **get started fast** → [installation](installation.md) then [usage](usage.md).
- I want to **change the bot's personality** → [customization.md#prompt-personality](customization.md#prompt-personality).
- I want to **add Telegram** or **another channel** → [customization.md#add-a-notifier](customization.md#add-a-notifier).
- I want to **give the agent a new capability** (e.g. Playwright) → [customization.md#add-a-tool](customization.md#add-a-tool).
- **A cron script isn't pushing anything to Discord** → [operations.md#troubleshooting](operations.md#troubleshooting).

## Glossary

| Term | Meaning in STEVEN |
|---|---|
| **Source** | A monitored URL, paired with a scraping script and a cron expression. |
| **Script** | Python file that extracts data from a source. Two states: `tmp_scripts/` (draft) → `scripts/` (production). |
| **Tool** | Function exposed to the LLM via function calling (e.g. `write_file`, `test_script`). |
| **Notifier** | Bidirectional communication channel (chat + alerts) — Discord by default. |
| **Event** | A news item extracted from a source, rated 1–10 by the LLM. |
| **Alert** | An event whose score exceeds the configured threshold → sent to the notifier. |
| **Recap** | Periodic digest of non-alerted events. |
| **Sandbox** | Isolated Docker container where every user script is executed. |

## Quick reference of key files

```
config.yaml                    → behavior
.env                           → secrets
prompts/system_core.md         → agent constitution
prompts/analysis_criteria.md   → scoring criteria
prompts/recap_format.md        → digest format
main.py                        → bot entrypoint
scheduler/runner.py            → executed by cron
```
