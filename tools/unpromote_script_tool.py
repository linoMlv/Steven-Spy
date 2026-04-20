from __future__ import annotations

from pathlib import Path

from config.settings import PROJECT_ROOT
from core import db
from scheduler.cron_install import remove_source_cron
from tools._common import ToolError

NAME = "unpromote_script"
SCHEMA = {
    "type": "function",
    "function": {
        "name": NAME,
        "description": (
            "Symétrique de promote_script : désactive une source en production. "
            "Retire l'entrée crontab, supprime le fichier dans scripts/, et marque la source "
            "inactive en DB (les events historiques sont conservés). À utiliser quand "
            "l'utilisateur demande d'arrêter une surveillance."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "source_id": {"type": "integer", "description": "ID retourné par promote_script."}
            },
            "required": ["source_id"],
        },
    },
}


def run(source_id: int) -> dict:
    source_id = int(source_id)
    source = db.get_source(source_id)
    if source is None:
        raise ToolError(f"source_id={source_id} introuvable.")

    cron_removed = 0
    try:
        cron_removed = remove_source_cron(source_id)
    except Exception as exc:
        raise ToolError(f"impossible de retirer l'entrée crontab: {exc}")

    script_path = Path(source["script_path"])
    abs_script = (PROJECT_ROOT / script_path).resolve()
    file_removed = False
    if abs_script.exists():
        abs_script.unlink()
        file_removed = True

    db.update_source_active(source_id, False)

    return {
        "source_id": source_id,
        "name": source["name"],
        "cron_entries_removed": cron_removed,
        "file_removed": file_removed,
        "marked_inactive": True,
    }
