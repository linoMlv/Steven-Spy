from __future__ import annotations

from tools._common import resolve_safe_path

NAME = "read_file"
SCHEMA = {
    "type": "function",
    "function": {
        "name": NAME,
        "description": "Lit un fichier depuis scripts/ ou tmp_scripts/ (pagination par lignes).",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "offset": {"type": "integer", "default": 0, "description": "Ligne de départ (0-indexée)."},
                "limit": {"type": "integer", "default": 500, "description": "Nombre max de lignes."},
            },
            "required": ["path"],
        },
    },
}


def run(path: str, offset: int = 0, limit: int = 500) -> dict:
    p = resolve_safe_path(path, writable=False, must_exist=True)
    lines = p.read_text(encoding="utf-8").splitlines()
    chunk = lines[offset : offset + limit]
    numbered = "\n".join(f"{i+offset+1:5d}\t{ln}" for i, ln in enumerate(chunk))
    return {
        "path": str(p),
        "total_lines": len(lines),
        "offset": offset,
        "returned": len(chunk),
        "content": numbered,
    }
