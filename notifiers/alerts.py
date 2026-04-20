from __future__ import annotations

import json

from core import db
from core.observability import get_logger, metrics

log = get_logger(__name__)


def dispatch_alert(event: dict) -> None:
    """Point d'entrée unique pour émettre une alerte (appelé depuis runner cron, recap, etc.).

    Écrit dans la file SQLite `pending_alerts` — le notifier actif (bot Discord)
    drainera la file et postera dans son channel. Découple le producteur (cron,
    éphémère) du consommateur (bot, persistant) sans imposer d'IPC.
    """
    try:
        payload = json.dumps(event, ensure_ascii=False)
    except (TypeError, ValueError):
        log.exception("alert_non_serializable")
        return
    alert_id = db.enqueue_alert(payload)
    metrics.alerts_enqueued.inc()
    log.info("alert_enqueued", alert_id=alert_id)


def dispatch_message(message: str) -> None:
    """Message libre (recap système) — ré-utilise la file d'alertes."""
    dispatch_alert({"_raw": True, "message": message})
