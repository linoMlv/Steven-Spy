from __future__ import annotations

from datetime import datetime, timedelta, timezone

from core import db
from tools._common import ToolError

NAME = "query_events"
SCHEMA = {
    "type": "function",
    "function": {
        "name": NAME,
        "description": (
            "Interroge l'historique des événements collectés (titre, score, résumé, date). "
            "Filtres optionnels combinables. À utiliser pour répondre à des questions du type "
            "'combien d'alertes 10 cette semaine ?', 'qu'a remonté la source X ?'."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "source_id": {"type": "integer", "description": "Filtrer sur une source précise."},
                "min_score": {
                    "type": "integer",
                    "description": "Score minimum (1-10).",
                },
                "since_hours": {
                    "type": "integer",
                    "description": "N'inclure que les événements des N dernières heures.",
                },
                "limit": {
                    "type": "integer",
                    "default": 50,
                    "description": "Nombre max d'événements (≤ 200).",
                },
            },
            "required": [],
        },
    },
}


def run(
    source_id: int | None = None,
    min_score: int | None = None,
    since_hours: int | None = None,
    limit: int = 50,
) -> dict:
    limit = max(1, min(int(limit), 200))
    if min_score is not None and not (1 <= int(min_score) <= 10):
        raise ToolError("min_score doit être entre 1 et 10.")
    since_iso = None
    if since_hours is not None:
        if int(since_hours) <= 0:
            raise ToolError("since_hours doit être > 0.")
        since_iso = (datetime.now(timezone.utc) - timedelta(hours=int(since_hours))).isoformat()

    rows = db.list_events(
        source_id=int(source_id) if source_id is not None else None,
        min_score=int(min_score) if min_score is not None else None,
        since_iso=since_iso,
        limit=limit,
    )
    events = [
        {
            "id": r["id"],
            "source_id": r["source_id"],
            "title": r["title"],
            "url": r["url"],
            "score": r["score"],
            "summary": r["summary"],
            "alerted": bool(r["alerted"]),
            "created_at": r["created_at"],
        }
        for r in rows
    ]
    return {"count": len(events), "events": events}
