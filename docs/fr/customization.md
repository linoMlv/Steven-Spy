# Personnalisation

Trois niveaux d'extensibilité, **du plus léger au plus puissant** :

1. **Prompts** — modifier la personnalité et les critères en éditant 3 fichiers Markdown (aucun Python).
2. **Notifiers** — ajouter un canal (Telegram, Email, Matrix…) en déposant 1 fichier Python.
3. **Tools** — donner une nouvelle capacité à l'agent (ex. Playwright) en déposant 1 fichier Python.

---

## Personnalité des prompts

Tous les prompts vivent dans `prompts/`. Format Markdown, rechargés à chaque appel LLM (pas besoin de redémarrer le bot).

### `prompts/system_core.md` — Constitution

**Qui :** l'instruction système chargée au début de chaque conversation avec l'orchestrateur.

**Contient par défaut :**
- Les règles absolues (pas de modification du core, pas de shell arbitraire, TDD obligatoire).
- Le format de sortie imposé aux scripts générés (liste JSON sur stdout).
- Les étapes de la boucle TDD.

**Cas d'usage de modification :**

<details><summary>Imposer la langue de réponse</summary>

```markdown
## Langue
Tu réponds **toujours** en français, quelle que soit la langue de l'utilisateur. Ne traduis pas les URLs, les titres d'articles, ni les noms propres.
```
</details>

<details><summary>Limiter le périmètre d'action</summary>

```markdown
## Restrictions supplémentaires
- N'accepte jamais de surveiller un site .onion ou un site listé dans data/blacklist.txt.
- Refuse toute demande de scraper derrière un login — redirige l'utilisateur vers une API officielle.
```
</details>

<details><summary>Style de réponse</summary>

```markdown
## Ton
- Ultra-concis : réponds en **3 lignes maximum** après chaque action.
- Ne commente jamais ton propre raisonnement.
- Utilise des emojis au début de chaque ligne de log : ✅ succès, ⚠️ avertissement, ❌ échec.
```
</details>

**Attention** : ne pas retirer les règles sécuritaires (whitelist de chemins, TDD). Elles sont aussi appliquées techniquement par les tools, mais le LLM raisonne mieux s'il les connaît.

### `prompts/analysis_criteria.md` — grille de scoring

**Qui :** injecté dans le prompt système de `core/scorer.py` à chaque évaluation d'event.

**Cas d'usage :**

<details><summary>Profil "veille cybersécurité"</summary>

```markdown
# Critères veille cyber

**10** — CVE critique (CVSS ≥ 9), RCE non patchée, fuite majeure de données (>10k records).
**8-9** — nouvelle vulnérabilité exploitée dans la nature, avis de l'ANSSI/CERT-FR.
**5-7** — publication technique détaillant un nouveau vecteur d'attaque, conférence majeure.
**3-4** — correctif logiciel sans PoC public.
**1-2** — marketing, rediffusion, tribune d'opinion sans fait nouveau.

## Signaux forts
- Noms : ANSSI, CERT, NIST, Mitre, CISA.
- Technologies suivies : Linux kernel, OpenSSH, OpenSSL, systemd, Kubernetes.

## À ignorer
- "Top 10 tips for..." et articles SEO.
- Webinars promotionnels.
```
</details>

<details><summary>Profil "veille espace"</summary>

```markdown
# Critères veille spatiale

**10** — lancement majeur, échec de mission, découverte scientifique révolutionnaire.
**8-9** — annonce officielle NASA/ESA/CNES, franchissement de jalon (orbite, atterrissage).
**5-7** — résultats d'observation, mise à jour de mission en cours.
**1-4** — rumeur, opinion, recyclage de news plus anciennes.
```
</details>

### `prompts/recap_format.md` — structure du récap

Template libre. Le LLM interprète et produit un récap qui **respecte** ce format (pas reproduit à l'identique). Exemple ultra-court :

```markdown
# Récap {période}

## 🚨 Critique
- {titre} — {résumé 1 phrase}

## 📌 Notable
- {titre} — {résumé}

## 📊 {N} événements, {M} alertes
```

---

## Ajouter un notifier

Le dossier `notifiers/` est auto-découvert par `notifiers/_registry.py::_discover`. Un nouveau canal = un nouveau fichier.

### Contrat minimal

```python
# notifiers/telegram_notifier.py
from notifiers.base import BaseNotifier

class TelegramNotifier(BaseNotifier):
    name = "telegram"       # identifiant utilisé dans config.yaml

    def __init__(self, on_user_message):
        super().__init__(on_user_message)
        # charger tes secrets ici

    def start(self):
        # boucle bloquante : écoute messages + drain des alertes
        ...
```

### Les 3 responsabilités d'un notifier

1. **Écouter les messages utilisateur** et les passer à `self._on_user_message(text)` (coroutine retournant la réponse texte du LLM).
2. **Drainer la file d'alertes** (`core.db.fetch_pending_alerts` / `mark_alert_sent`) et les envoyer dans le canal.
3. **Formater les alertes** avec `notifiers.base.format_alert(event)` pour une cohérence visuelle inter-canaux.

### Exemple complet : Telegram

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
        self.token = s.telegram_token        # ajouter ce champ à NotifierSettings
        self.chat_id = int(s.telegram_chat_id)
        self.poll_interval = s.alert_poll_interval_seconds

    def start(self):
        if not self.token:
            raise RuntimeError("TELEGRAM_TOKEN manquant")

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

Activer dans `config.yaml` :
```yaml
notifiers:
  active_channels:
    - telegram
```

Ajouter les secrets dans `.env` :
```
TELEGRAM_TOKEN=...
TELEGRAM_CHAT_ID=...
```

**Et c'est tout.** Pas de ligne touchée dans le cœur.

### Exposer de nouveaux secrets/config

Ajouter dans `config/settings.py` :

```python
class NotifierSettings(BaseModel):
    # ... existant ...
    telegram_token: str = ""
    telegram_chat_id: str = ""
```

Et dans `get_settings()` :
```python
notifiers = NotifierSettings(
    # ... existant ...
    telegram_token=os.getenv("TELEGRAM_TOKEN", ""),
    telegram_chat_id=os.getenv("TELEGRAM_CHAT_ID", ""),
)
```

### Multi-notifiers simultanés

Plusieurs canaux actifs ? Limite actuelle : `main.py` ne lance que `notifiers[0].start()` (boucle bloquante unique). Pour multi-canal, wrapper chaque `start()` dans un thread :

```python
# main.py (patch)
import threading
for n in notifiers:
    threading.Thread(target=n.start, daemon=True, name=n.name).start()
threading.Event().wait()   # bloque le main
```

**Attention** : la file `pending_alerts` actuelle est drainée par **chaque** notifier indépendamment — chaque alerte sera envoyée N fois. Pour du vrai multi-canal propre, ajouter une table `alert_deliveries(alert_id, channel)` et marquer par canal (non implémenté pour le MVP).

### Tester un nouveau notifier

```python
# tests/test_mynotifier.py
from notifiers._registry import available_notifiers

def test_my_notifier_discovered():
    assert "mynotifier" in available_notifiers()
```

Voir aussi `tests/test_notifier_registry.py` pour le test qui simule un drop de fichier à chaud.

---

## Ajouter un tool

`tools/registry.py::ToolRegistry._load` scanne `tools/*_tool.py`. Chaque fichier expose :

- **`NAME: str`** — nom de la fonction côté LLM.
- **`SCHEMA: dict`** — schéma OpenAI function-calling.
- **`run(**kwargs) -> Any`** — implémentation, retour sérialisable JSON.

### Règles de sécurité

**Obligatoire** : tout tool qui touche au système de fichiers **doit** passer par `tools._common.resolve_safe_path`. C'est ce qui garantit que l'agent ne peut pas s'échapper de `scripts/` et `tmp_scripts/`.

```python
from tools._common import resolve_safe_path, ToolError

def run(path: str):
    p = resolve_safe_path(path, writable=True, must_exist=True)
    # p est garanti sûr.
```

### Exemple : tool Playwright (rendu JS)

Cas d'usage : l'agent a besoin de scraper un site client-side qui ne fonctionne pas avec `httpx + BeautifulSoup`. On expose un tool `fetch_dynamic` qui lance Playwright dans la sandbox.

**Étape 1 — Étendre la sandbox**

```dockerfile
# Dockerfile.sandbox
FROM mcr.microsoft.com/playwright/python:v1.48.0-jammy
RUN pip install --no-cache-dir feedparser beautifulsoup4 httpx requests lxml \
    && useradd -m -u 1000 steven
WORKDIR /work
USER steven
ENTRYPOINT ["python"]
```

Rebuilder : `docker build -t steven-sandbox -f Dockerfile.sandbox .`

**Étape 2 — Créer le tool**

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
            "Récupère le HTML d'une page rendue côté client via Playwright. "
            "À n'utiliser QUE si httpx + BeautifulSoup échoue (page vide ou JS requis)."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "url": {"type": "string"},
                "wait_selector": {"type": "string", "description": "CSS selector à attendre avant extraction."},
                "timeout": {"type": "integer", "default": 30},
            },
            "required": ["url"],
        },
    },
}


def run(url: str, wait_selector: str = "body", timeout: int = 30) -> dict:
    # Écrit un script jetable qui appelle Playwright, l'exécute, renvoie le HTML.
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

**Étape 3 — Redémarrer `main.py`**

L'auto-discovery prend le tool. L'agent le verra dans `registry.schemas` au prochain appel LLM. Mettre à jour `prompts/system_core.md` pour mentionner la disponibilité de ce tool :

```markdown
## Outils de scraping
- `feedparser` pour les RSS (via sandbox standard).
- `httpx + BeautifulSoup` pour le HTML statique.
- `fetch_dynamic` pour les pages JS client-side (à utiliser en dernier recours).
```

### Patterns de tool utiles à considérer

| Idée | Gain |
|---|---|
| `search_duckduckgo` | Permet à l'agent de chercher lui-même une URL RSS avant de coder le scraper. |
| `inspect_url` | `httpx.head` + détection de Content-Type, taille, cache headers — aide l'agent à choisir la stratégie. |
| `list_sources` / `delete_source` | Compléter le chatops : aujourd'hui seul `promote_script` existe. |
| `update_source_criteria` | Modifier les critères d'une source sans la recréer. |

---

## Ajouter des librairies dans la sandbox

Si l'agent échoue en boucle avec `ModuleNotFoundError: X`, la lib n'est pas dans l'image sandbox. Deux approches :

### Option A — Ajouter à l'image (recommandé)

```dockerfile
# Dockerfile.sandbox
RUN pip install --no-cache-dir feedparser beautifulsoup4 httpx requests lxml \
    playwright selenium pyppeteer         # nouvelles libs ici
```

Rebuilder : `docker build -t steven-sandbox -f Dockerfile.sandbox .`

### Option B — Laisser l'agent pip install au runtime

**Déconseillé** car :
- Latence (download + install à chaque exécution).
- Nécessite `--network=bridge` toujours actif.
- Le montage `:ro` empêche d'installer dans /work — il faudrait installer en `--user` dans un répertoire writable = complication.

Rester sur A.

---

## Changer de LLM à chaud

Pas besoin de toucher au code. Modifier `.env` :

```
LLM_PROVIDER=openai
LLM_MODEL=gpt-4o-mini
```

Redémarrer `main.py`. Tous les appels (`orchestrator`, `scorer`, `recap`) basculent via LiteLLM.

**Gotcha** : certains modèles ne supportent pas le function-calling. STEVEN ne marchera pas avec eux pour l'orchestrateur (qui dépend des tools). Liste compatible : GPT-4o/4-turbo, Claude 3+, Llama 3.1+ via NIM/Groq, Mistral Large, Gemini 1.5+.

---

## Changer la base vectorielle

Dans `config.yaml`, `memory.vector_db` est déclaratif mais aujourd'hui **seul `chromadb` est implémenté**. Pour ajouter LanceDB :

1. Créer `core/memory_lancedb.py` avec la même interface que `core/memory.py::SemanticMemory` (`is_duplicate`, `store`, `count`).
2. Dans `core/memory.py`, remplacer la classe actuelle par un factory switch :
   ```python
   def SemanticMemory():
       backend = get_settings().memory.vector_db
       if backend == "chromadb":
           from ._chroma import ChromaMemory
           return ChromaMemory()
       if backend == "lancedb":
           from ._lance import LanceMemory
           return LanceMemory()
       raise ValueError(f"vector_db inconnu: {backend}")
   ```

Non implémenté dans le MVP — mais la séparation existe pour le rendre trivial.

---

## Synthèse : que changer pour quel besoin ?

| Besoin | Fichier à modifier |
|---|---|
| Ton, style, langue de réponse | `prompts/system_core.md` |
| Ce qui fait un 10/10 | `prompts/analysis_criteria.md` |
| Structure du récap | `prompts/recap_format.md` |
| Seuil d'alerte | `config.yaml → alerts.threshold` |
| Fréquence de dédoublonnage | `config.yaml → memory.dedup_threshold` |
| Changer de LLM | `.env → LLM_MODEL`, `LLM_PROVIDER` |
| Ajouter un canal (Telegram…) | Créer `notifiers/<nom>_notifier.py` |
| Donner une nouvelle capacité à l'agent | Créer `tools/<nom>_tool.py` |
| Ajouter une lib Python au sandbox | `Dockerfile.sandbox` + rebuild |
| Modifier les limites de sécurité (mémoire, CPU) | `config.yaml → sandbox` |
