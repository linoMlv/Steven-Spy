from __future__ import annotations

import asyncio
import threading

from config.settings import PROJECT_ROOT, get_settings
from core.observability import get_logger, setup_observability

# Observabilité AVANT tout import qui touche DB/LLM — les logs structurés et
# le tracer doivent être prêts avant la première requête.
setup_observability()

from agent.orchestrator import Orchestrator  # noqa: E402
from core import db  # noqa: E402
from notifiers._registry import build_notifiers  # noqa: E402
from scheduler.cron_install import ensure_recap_cron  # noqa: E402

log = get_logger("steven")

_orchestrator = Orchestrator()
_orch_lock = threading.Lock()


async def on_user_message(text: str) -> str:
    def _blocking() -> str:
        with _orch_lock:
            return _orchestrator.handle_user_message(text)

    return await asyncio.to_thread(_blocking)


def main() -> None:
    (PROJECT_ROOT / get_settings().paths.logs_dir).mkdir(parents=True, exist_ok=True)
    db.init_db()
    try:
        if ensure_recap_cron():
            log.info("recap_cron_installed")
    except Exception:
        log.exception("recap_cron_install_failed")
    notifiers = build_notifiers(on_user_message)
    if not notifiers:
        raise SystemExit("Aucun notifier actif — configure notifiers.active_channels.")
    log.info("notifiers_active", notifiers=[n.name for n in notifiers])
    # Pour le MVP : un seul notifier qui lance sa boucle bloquante
    # (dialogue utilisateur + drain de la file pending_alerts).
    notifiers[0].start()


if __name__ == "__main__":
    main()
