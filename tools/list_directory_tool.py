from __future__ import annotations

from tools._common import resolve_safe_path

NAME = "list_directory"
SCHEMA = {
    "type": "function",
    "function": {
        "name": NAME,
        "description": "Liste le contenu d'un dossier autorisé (scripts/ ou tmp_scripts/).",
        "parameters": {
            "type": "object",
            "properties": {"path": {"type": "string", "description": "Chemin relatif (ex: 'tmp_scripts')."}},
            "required": ["path"],
        },
    },
}


def run(path: str) -> dict:
    p = resolve_safe_path(path, writable=False, must_exist=True)
    if not p.is_dir():
        return {"error": f"{path} n'est pas un dossier."}
    entries = sorted([f.name + ("/" if f.is_dir() else "") for f in p.iterdir()])
    return {"path": str(p), "entries": entries}
