from __future__ import annotations

from config.settings import PROJECT_ROOT, get_settings

NAME = "clear_directory"
SCHEMA = {
    "type": "function",
    "function": {
        "name": NAME,
        "description": "Vide intégralement tmp_scripts/ (repartir sur une base saine).",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
}


def run() -> dict:
    tmp = (PROJECT_ROOT / get_settings().paths.tmp_scripts_dir).resolve()
    removed = 0
    for child in tmp.iterdir():
        if child.name == ".gitkeep":
            continue
        if child.is_file():
            child.unlink()
            removed += 1
    return {"cleared": str(tmp), "files_removed": removed}
