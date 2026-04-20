from __future__ import annotations

from tools._common import ToolError, resolve_safe_path

NAME = "delete_file"
SCHEMA = {
    "type": "function",
    "function": {
        "name": NAME,
        "description": "Supprime un fichier dans scripts/ ou tmp_scripts/.",
        "parameters": {
            "type": "object",
            "properties": {"path": {"type": "string"}},
            "required": ["path"],
        },
    },
}


def run(path: str) -> dict:
    p = resolve_safe_path(path, writable=False, must_exist=True)
    if p.is_dir():
        raise ToolError("Utilise clear_directory pour les dossiers.")
    p.unlink()
    return {"path": str(p), "deleted": True}
