from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from config.settings import PROJECT_ROOT, get_settings
from core import db
from core.llm import complete
from notifiers.alerts import dispatch_message

log = logging.getLogger("recap")


def _load_template() -> str:
    p = PROJECT_ROOT / get_settings().paths.prompts_dir / "recap_format.md"
    return p.read_text(encoding="utf-8")


def build_recap(hours: int = 168) -> str:
    since = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
    events = db.pending_recap_events(since)
    if not events:
        return "📭 Aucune nouvelle à récapituler pour cette période."

    events_text = "\n".join(
        f"- [{e['score']}/10] {e['title']} ({e['url']}) — {e['summary']}" for e in events
    )
    template = _load_template()
    messages = [
        {
            "role": "system",
            "content": f"Tu produis un récapitulatif selon ce format:\n\n{template}",
        },
        {
            "role": "user",
            "content": f"Période: {hours}h. Événements collectés:\n{events_text}",
        },
    ]
    resp = complete(messages, context="recap", temperature=0.3, max_tokens=2048)
    return resp["choices"][0]["message"]["content"]


def send_recap(hours: int = 168) -> None:
    dispatch_message(build_recap(hours))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    send_recap()
