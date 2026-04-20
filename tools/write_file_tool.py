from __future__ import annotations

from tools._common import ToolError, resolve_safe_path

NAME = "write_file"
SCHEMA = {
    "type": "function",
    "function": {
        "name": NAME,
        "description": "Crée ou écrase un fichier dans tmp_scripts/ (uniquement).",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Ex: 'tmp_scripts/nasa_artemis.py'."},
                "content": {"type": "string"},
            },
            "required": ["path", "content"],
        },
    },
}


def run(path: str, content: str) -> dict:
    p = resolve_safe_path(path, writable=True)
    if p.is_dir():
        raise ToolError(f"{path} est un dossier.")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    return {"path": str(p), "bytes": len(content.encode("utf-8"))}
