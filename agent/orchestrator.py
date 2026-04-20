from __future__ import annotations

import json
import time

from config.settings import PROJECT_ROOT, get_settings
from core import db
from core.llm import complete
from core.observability import get_logger, metrics, tracer
from tools._common import ToolError
from tools.registry import ToolRegistry

log = get_logger(__name__)


def _load_system_prompt() -> str:
    p = PROJECT_ROOT / get_settings().paths.prompts_dir / "system_core.md"
    return p.read_text(encoding="utf-8")


def _format_memories() -> str:
    rows = db.list_memories()
    if not rows:
        return "## Mémoire persistante\n_(vide — utilise `remember` pour ajouter des préférences)_"
    lines = [f"[{r['id']}] {r['content']}" for r in rows]
    return "## Mémoire persistante\n" + "\n".join(lines)


class Orchestrator:
    """Boucle LLM ↔ tools, **stateless entre messages utilisateur**.

    Chaque appel à handle_user_message construit un contexte neuf composé de :
    - la constitution (system_core.md),
    - la mémoire persistante SQLite (table `memories`),
    - le message utilisateur courant.

    L'historique des tool calls n'existe QUE le temps du tour courant — il est
    indispensable pour que la boucle TDD garde le fil intra-tour, mais il est
    jeté dès qu'une réponse texte est renvoyée.
    """

    def __init__(self) -> None:
        self.settings = get_settings()
        self.registry = ToolRegistry()
        self.constitution = _load_system_prompt()
        db.init_db()

    def _build_system(self) -> str:
        return f"{self.constitution}\n\n---\n\n{_format_memories()}"

    def handle_user_message(self, user_text: str) -> str:
        # Contexte neuf à chaque appel — la mémoire persistante est rechargée
        # ici pour que les `remember` faits au tour précédent soient visibles.
        messages: list[dict] = [
            {"role": "system", "content": self._build_system()},
            {"role": "user", "content": user_text},
        ]
        max_iter = self.settings.llm.max_iterations
        metrics.user_messages.labels(channel="discord").inc()
        started = time.perf_counter()

        with tracer.start_as_current_span("orchestrator.turn") as span:
            span.set_attribute("orchestrator.max_iter", max_iter)
            for iteration in range(max_iter):
                resp = complete(
                    messages, context="orchestrator", tools=self.registry.schemas
                )
                msg = resp["choices"][0]["message"]
                tool_calls = msg.get("tool_calls") or []
                content = msg.get("content") or ""

                messages.append(
                    {
                        "role": "assistant",
                        "content": content,
                        "tool_calls": tool_calls if tool_calls else None,
                    }
                )

                if not tool_calls:
                    elapsed = time.perf_counter() - started
                    metrics.orchestrator_iterations.observe(iteration + 1)
                    metrics.orchestrator_duration.observe(elapsed)
                    span.set_attribute("orchestrator.iterations", iteration + 1)
                    return content

                for call in tool_calls:
                    fn = call["function"]
                    name = fn["name"]
                    metrics.tool_calls.labels(tool=name).inc()
                    try:
                        args = json.loads(fn.get("arguments") or "{}")
                    except json.JSONDecodeError:
                        args = {}
                    try:
                        with tracer.start_as_current_span(
                            f"tool.{name}", attributes={"tool.name": name}
                        ):
                            result = self.registry.dispatch(name, args)
                        payload = json.dumps(result, ensure_ascii=False, default=str)
                    except ToolError as e:
                        metrics.tool_errors.labels(tool=name).inc()
                        payload = json.dumps({"error": str(e)}, ensure_ascii=False)
                    except Exception as e:  # pragma: no cover
                        metrics.tool_errors.labels(tool=name).inc()
                        log.exception("tool_failed", tool=name, error=str(e))
                        payload = json.dumps(
                            {"error": f"exception: {e}"}, ensure_ascii=False
                        )

                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": call["id"],
                            "name": name,
                            "content": payload,
                        }
                    )

        metrics.orchestrator_iterations.observe(max_iter)
        metrics.orchestrator_duration.observe(time.perf_counter() - started)
        return "⚠️ Limite d'itérations atteinte. Je n'ai pas pu terminer la tâche."
