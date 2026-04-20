from __future__ import annotations

from tools._common import ToolError, resolve_safe_path

NAME = "patch_file"
SCHEMA = {
    "type": "function",
    "function": {
        "name": NAME,
        "description": "Remplace EXACTEMENT old_string par new_string dans un fichier tmp_scripts/. Échoue si non unique.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "old_string": {"type": "string"},
                "new_string": {"type": "string"},
            },
            "required": ["path", "old_string", "new_string"],
        },
    },
}


def run(path: str, old_string: str, new_string: str) -> dict:
    p = resolve_safe_path(path, writable=True, must_exist=True)
    text = p.read_text(encoding="utf-8")
    occurrences = text.count(old_string)
    if occurrences == 0:
        raise ToolError("old_string introuvable — lis le fichier avant de patcher.")
    if occurrences > 1:
        raise ToolError(f"old_string présent {occurrences}× — ajoute du contexte pour le rendre unique.")
    p.write_text(text.replace(old_string, new_string, 1), encoding="utf-8")
    return {"path": str(p), "replaced": 1}
