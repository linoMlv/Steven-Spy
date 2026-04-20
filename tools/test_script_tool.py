from __future__ import annotations

from tools._common import resolve_safe_path, run_in_sandbox

NAME = "test_script"
SCHEMA = {
    "type": "function",
    "function": {
        "name": NAME,
        "description": (
            "Exécute un script tmp_scripts/ dans la sandbox Docker et renvoie exit_code/stdout/stderr. "
            "Permet optionnellement l'accès réseau (bridge) pour tester la récupération de données."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "allow_network": {"type": "boolean", "default": True},
                "timeout": {"type": "integer", "default": 60},
            },
            "required": ["path"],
        },
    },
}


def run(path: str, allow_network: bool = True, timeout: int = 60) -> dict:
    p = resolve_safe_path(path, writable=False, must_exist=True)
    result = run_in_sandbox(p, timeout=timeout, allow_network=allow_network)
    return {
        "exit_code": result.exit_code,
        "stdout": result.stdout[-4000:],
        "stderr": result.stderr[-4000:],
        "timed_out": result.timed_out,
    }
