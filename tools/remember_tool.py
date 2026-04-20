from __future__ import annotations

from core import db
from tools._common import ToolError

NAME = "remember"
SCHEMA = {
    "type": "function",
    "function": {
        "name": NAME,
        "description": (
            "Mémorise durablement un fait, une préférence ou une convention de l'utilisateur. "
            "À utiliser quand l'utilisateur dit 'retiens que...', 'pour la prochaine fois...', "
            "'par défaut...', donne une clé API/token, ou énonce une règle personnelle. "
            "Toutes les mémoires sont injectées au début de chaque conversation future."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "content": {
                    "type": "string",
                    "description": "Le fait à retenir, formulé en une phrase claire et autoportante (sera lu hors contexte).",
                }
            },
            "required": ["content"],
        },
    },
}


def run(content: str) -> dict:
    content = (content or "").strip()
    if not content:
        raise ToolError("contenu vide refusé.")
    if len(content) > 2000:
        raise ToolError("mémoire trop longue (>2000 caractères) — résume avant.")
    memory_id = db.add_memory(content)
    return {"id": memory_id, "stored": content}
