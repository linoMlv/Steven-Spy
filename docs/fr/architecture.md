# Architecture technique

## Vue d'ensemble

```
┌──────────────┐   chatops    ┌─────────────────┐  function  ┌─────────────┐
│   Utilisateur│◀────────────▶│    Discord Bot  │──calling──▶│  tools/*    │
└──────────────┘              │   (main.py)     │            │  + sandbox  │
                              │   Orchestrator  │            │   Docker    │
                              └─────────────────┘            └─────────────┘
                                      │ ▲ 
                                      │ │ drain (5s)                
                              ┌───────▼─┴──────┐                   
                              │  SQLite        │                   
                              │  pending_alerts│                   
                              │  events        │                   
                              │  sources       │                   
                              └────────────────┘                   
                                      ▲                             
                                      │ enqueue                     
                              ┌───────┴────────┐   docker   ┌─────────────┐
                              │  runner.py     │──────run──▶│  scripts/*  │
                              │  (appelé par   │            │   sandbox   │
                              │   cron)        │            │   Docker    │
                              └────────────────┘            └─────────────┘
                                      │                             
                                      │ score + dedup               
                              ┌───────▼────────┐                   
                              │  ChromaDB      │                   
                              │  (vector mem)  │                   
                              └────────────────┘                   
```

---

## Composants et responsabilités

### `main.py` — process long-running
- Instancie un `Orchestrator` unique (historique de conversation persistant).
- Démarre le(s) `BaseNotifier` actif(s). Pour le MVP, `DiscordNotifier`.
- Le notifier Discord ouvre la connexion au gateway et lance deux tâches concurrentes :
  1. `on_message` → route vers `Orchestrator.handle_user_message()`.
  2. `_drain_alerts_forever()` → poll `pending_alerts` toutes les 5 s.

### `agent/orchestrator.py` — cerveau **stateless**
Classe `Orchestrator` :
- Charge `prompts/system_core.md` comme constitution **une fois** au démarrage.
- À chaque appel `handle_user_message(text)` :
  1. Construit une liste `messages = [system, user]` neuve. Le `system` est la concaténation de la constitution + la **mémoire persistante** rechargée depuis SQLite (`db.list_memories()`).
  2. Boucle `max_iterations` fois sur `litellm.completion(...)` jusqu'à obtenir une réponse texte.
  3. Les tool calls intra-tour s'accumulent dans la liste locale (boucle TDD) puis disparaissent à la sortie.
- **Aucun état conversationnel n'est conservé entre les messages utilisateur.** Le contexte de chaque tour fait : constitution + mémoires + 1 message. C'est ce qui rend le système prévisible et économe en tokens, surtout sur des modèles open-source à petit contexte.

### Mémoire persistante (`memories` table + tools `remember`/`forget`)
- Stockée en SQLite (`memories(id, content, created_at)`).
- Injectée dans le system prompt à chaque tour sous la section `## Mémoire persistante`.
- L'agent appelle `remember(content)` pour ajouter, `forget(memory_id)` pour retirer.
- Pensée pour : préférences (cron par défaut), conventions, clés API, règles personnelles.
- **Indépendante du contexte conversationnel** — c'est le seul état qui survit entre les messages.

### `core/core_agent.py` — pipeline d'ingestion
Immuable (pas touché par l'agent LLM). Appelé par `scheduler/runner.py` à chaque tick cron.

`CoreAgent.process_item(source_id, raw)` :
1. Extrait `title`, `content`, `url` du dict brut.
2. `SemanticMemory.is_duplicate(fulltext)` → query ChromaDB k=1, similarité ≥ 0.92 → early return.
3. `score_item(title, content, criteria)` → LLM call via `scorer.py` → `ScoreResult(score, reason, summary)`.
4. `router.route(score)` → `RoutingDecision(alert, store, reason)`.
5. Stocke dans ChromaDB (embedding) **et** dans SQLite `events` (traçabilité).
6. Si `alert` → appelle `alert_fn(event)` = `dispatch_alert` → enqueue SQLite `pending_alerts`.

### `core/memory.py` — ChromaDB
- Client persistent sur `data/chroma/`.
- Collection `news` avec `hnsw:space=cosine`.
- `is_duplicate` calcule `1 - distance` comme similarité ; compare au seuil configuré.
- Embeddings : utilise le modèle par défaut de ChromaDB (`all-MiniLM-L6-v2` via sentence-transformers, téléchargé à la première utilisation).

### `core/scorer.py` — évaluation LLM
- Prompt système = `prompts/analysis_criteria.md` + `source.criteria` (spécifique à la source).
- Force un JSON strict `{score, reason, summary}` (regex d'extraction en fallback si le LLM babille).
- Indépendant du notifier → utilisable en CLI.

### `core/router.py`
20 lignes. Compare le score au seuil et renvoie un `RoutingDecision`. Centralise la logique d'alerte/recap pour faciliter les tests.

### `core/db.py` — SQLite
Trois tables :

**`sources`** — une ligne par URL surveillée.
```sql
id, name, url, script_path, cron_expr, criteria, active, created_at
```

**`events`** — archive de chaque item extrait (dédoublonné).
```sql
id, source_id, title, url, content_hash, score, summary, alerted, created_at
```

**`pending_alerts`** — file d'attente producer/consumer.
```sql
id, event_json, created_at, sent_at
```
`sent_at IS NULL` = à envoyer. Le bot UPDATE `sent_at = now()` après livraison.

---

## Le pattern TDD — comment STEVEN code

Le modèle `/tools` expose 8 fonctions Python avec leur schéma JSON (convention function-calling OpenAI). L'auto-discovery dans `tools/registry.py` scanne `tools/*_tool.py` au démarrage.

**Les 8 tools :**

| Tool | Zone | Rôle |
|---|---|---|
| `list_directory` | scripts/, tmp_scripts/ | Audit de l'espace |
| `read_file` | scripts/, tmp_scripts/ | Relecture (pagination) |
| `write_file` | tmp_scripts/ seul | Premier jet d'un script |
| `patch_file` | tmp_scripts/ seul | Search-and-replace unique |
| `delete_file` | scripts/, tmp_scripts/ | Suppression |
| `clear_directory` | tmp_scripts/ seul | Repartir sur une base saine |
| `test_script` | scripts/, tmp_scripts/ | Exécution sandbox + capture stdout/stderr |
| `promote_script` | tmp → scripts + cron | **Douane** : valide, déplace, enregistre |

**Garde-fou critique** — `tools/_common.py::resolve_safe_path` :
1. Normalise le chemin (`Path.resolve()`).
2. Vérifie que c'est `is_relative_to()` d'au moins un des répertoires whitelist.
3. Refuse sinon avec `ToolError`.

Donc `../../etc/passwd`, `/absolute/path`, `scripts/../core/x.py` sont tous rejetés, même si le LLM tente.

---

## La sandbox Docker

`tools/_common.py::run_in_sandbox` construit à chaque exécution :

```
docker run --rm
  --network={none|bridge}
  --memory={config.sandbox.memory_limit}
  --cpus={config.sandbox.cpus}
  -v {tmp_scripts|scripts}:/work:ro      # read-only
  {image}                                # entrypoint=python
  /work/{script}
```

**Isolation garantie** :
- Montage `:ro` → le script ne peut rien écrire dans le dossier hôte.
- `--network=none` par défaut ; activé uniquement quand l'agent le demande explicitement.
- Image sans outils système (pas de `bash`, `curl`, etc. dans le PATH utilisateur).
- User non-root (`steven`, uid 1000) dans le Dockerfile.
- Timeout géré côté Python (`subprocess.run(..., timeout=...)`).

---

## Flux d'une demande utilisateur (chronologique)

```
T+0.0s   "surveille hnrss toutes les heures"
T+0.1s   on_message → asyncio.to_thread → Orchestrator.handle_user_message
T+0.1s   [iter 1] LLM → tool_call: write_file(tmp_scripts/hnrss.py, ...)
T+3.0s   write_file.run → resolve_safe_path → Path.write_text
T+3.0s   [iter 2] LLM → tool_call: test_script(tmp_scripts/hnrss.py, allow_network=true)
T+8.0s   docker run ... → exit_code=0, stdout="[...]"
T+8.0s   [iter 3] LLM → tool_call: promote_script(...)
T+9.0s   shutil.move → db.add_source → CronTab.new → write
T+9.5s   [iter 4] LLM → text "Surveillance activée..."
T+9.5s   Orchestrator return → DiscordNotifier.send
T+10.0s  Utilisateur voit la réponse
```

---

## Flux d'une exécution cron (chronologique)

```
T+0      cron déclenche: runner.py --source-id=3
T+0.1s   db.get_source(3) → {script_path, cron_expr, criteria}
T+0.2s   run_in_sandbox(scripts/hnrss.py, allow_network=True)
T+5.0s   stdout = "[{title, url, ...}, ...]"
T+5.1s   CoreAgent(alert_fn=dispatch_alert)
T+5.2s   pour chaque item:
           - SemanticMemory.is_duplicate → skip ou continue
           - score_item → ScoreResult
           - router.route → (alert, store)
           - memory.store + db.record_event
           - si alert: dispatch_alert → db.enqueue_alert (SQLite)
T+10s    runner.py exit
...
T+N+5s   DiscordNotifier._drain_once (tous les 5s):
           - fetch_pending_alerts()
           - pour chaque: format_alert + channel.send + mark_alert_sent
```

**Découplage** : le runner est un process éphémère (peut crasher), le bot est persistant (drain fiable). La file SQLite est la glu — tolère l'absence du bot.

---

## Plugins et extensibilité

Deux dossiers auto-découverts :

### `tools/` — `tools/registry.py::ToolRegistry._load`
Scanne `tools/*_tool.py`. Chaque module doit exposer :
- `NAME: str` — identifiant function-calling
- `SCHEMA: dict` — schéma JSON OpenAI-style
- `run(...) -> Any` — implémentation

### `notifiers/` — `notifiers/_registry.py::_discover`
Scanne `notifiers/*_notifier.py`. Chaque classe doit :
- Hériter de `BaseNotifier`
- Avoir `name: str` unique
- Implémenter `start(self) -> None`

**Aucune modification du cœur nécessaire** pour ajouter l'un ou l'autre.

---

## Dépendances en graphe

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

Aucun cycle. `core/` ne dépend jamais de `tools/`, `agent/`, `notifiers/` ou `scheduler/`.

---

## Décisions architecturales clés

| Choix | Pourquoi |
|---|---|
| **File SQLite** pour les alertes (pas webhook, pas IPC réseau) | Pas de nouveau secret à configurer, pas de démon additionnel, tolérance au crash du bot, identité unique côté Discord. |
| **Docker** pour la sandbox (pas venv, pas seccomp) | Isolation réseau triviale (`--network=none`), portable, limite mémoire/CPU native. |
| **ChromaDB local** (pas cloud, pas Postgres+pgvector) | Zéro infrastructure, fichiers locaux, démarrage instantané. |
| **LiteLLM** comme abstraction | Changer de fournisseur = changer 2 variables `.env`, sans toucher au code. |
| **Auto-discovery** pour tools et notifiers | Respect du §5 du PROJECT.md : ajouter une capacité = déposer un fichier. |
| **Prompts en Markdown** séparés du code | Un non-dev peut modifier la personnalité sans toucher à Python. |
| **Un seul processus long** (`main.py`) + **processes éphémères cron** | Sépare la responsabilité interactive de la responsabilité planifiée ; échec de l'un n'emporte pas l'autre. |

---

## Contraintes et limites connues

- **ChatOps synchrone** : `Orchestrator` sous lock → une conversation à la fois. Un second message attend la fin de la précédente.
- **Historique non borné** : `self.messages` grandit jusqu'au redémarrage. Après N heures d'usage, les tokens de contexte explosent. TODO : summarisation périodique.
- **Pas de rollback sur `promote_script`** : si le cron est installé mais la DB échoue (ou inversement), état incohérent. TODO : transaction atomique + rollback.
- **Pas de suppression propre d'une source** depuis le chat (voir [usage.md#gérer-les-sources-existantes](usage.md#gérer-les-sources-existantes)).
- **Pas de retry au niveau du drain Discord** sur HTTP 5xx : la ligne reste non-sent, retry au prochain tick (pas perdu, juste retardé).
