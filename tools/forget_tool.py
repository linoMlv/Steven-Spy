from __future__ import annotations

from core import db
from tools._common import ToolError

NAME = "forget"
SCHEMA = {
    "type": "function",
    "function": {
        "name": NAME,
        "description": (
            "Supprime une mémoire persistante par son ID. Les IDs sont visibles "
            "dans la section 'Mémoire persistante' du contexte."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "memory_id": {"type": "integer", "description": "ID de la mémoire à supprimer."}
            },
            "required": ["memory_id"],
        },
    },
}


def run(memory_id: int) -> dict:
    if not db.delete_memory(int(memory_id)):
        raise ToolError(f"aucune mémoire avec id={memory_id}.")
    return {"deleted": memory_id}
