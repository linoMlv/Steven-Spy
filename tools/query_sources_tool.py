from __future__ import annotations

from core import db

NAME = "query_sources"
SCHEMA = {
    "type": "function",
    "function": {
        "name": NAME,
        "description": (
            "Liste les sources de surveillance enregistrées en DB (id, nom, url, cron, critères, état). "
            "À utiliser pour répondre à 'qu'est-ce que tu surveilles ?'."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "include_inactive": {
                    "type": "boolean",
                    "default": False,
                    "description": "Inclure les sources désactivées (unpromote).",
                }
            },
            "required": [],
        },
    },
}


def run(include_inactive: bool = False) -> dict:
    rows = db.list_sources(active_only=not include_inactive)
    sources = [
        {
            "id": r["id"],
            "name": r["name"],
            "url": r["url"],
            "script_path": r["script_path"],
            "cron_expr": r["cron_expr"],
            "criteria": r["criteria"],
            "active": bool(r["active"]),
            "created_at": r["created_at"],
        }
        for r in rows
    ]
    return {"count": len(sources), "sources": sources}
