from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

from config.settings import PROJECT_ROOT, get_settings


class ToolError(Exception):
    """Erreur métier levée par un tool — remontée au LLM comme message d'erreur."""


def allowed_dirs(writable_only: bool = False) -> list[Path]:
    s = get_settings().paths
    dirs = [PROJECT_ROOT / s.tmp_scripts_dir]
    if not writable_only:
        dirs.append(PROJECT_ROOT / s.scripts_dir)
    return dirs


def resolve_safe_path(raw: str, *, writable: bool = False, must_exist: bool = False) -> Path:
    """Résout un chemin et refuse tout ce qui sort de scripts/ ou tmp_scripts/."""
    if not raw or raw.strip() == "":
        raise ToolError("Chemin vide refusé.")
    candidate = (PROJECT_ROOT / raw).resolve() if not Path(raw).is_absolute() else Path(raw).resolve()
    whitelist = [d.resolve() for d in allowed_dirs(writable_only=writable)]
    if not any(
        candidate == d or candidate.is_relative_to(d) for d in whitelist
    ):
        raise ToolError(
            f"Chemin interdit: {raw} — autorisés uniquement: {[str(d) for d in whitelist]}"
        )
    if must_exist and not candidate.exists():
        raise ToolError(f"Chemin inexistant: {raw}")
    return candidate


@dataclass
class SandboxResult:
    exit_code: int
    stdout: str
    stderr: str
    timed_out: bool


def run_in_sandbox(
    script_abs_path: Path, *, timeout: int | None = None, allow_network: bool = False
) -> SandboxResult:
    """Exécute un script .py dans le conteneur Docker isolé."""
    s = get_settings().sandbox
    timeout = timeout or s.timeout_seconds

    tmp_dir = (PROJECT_ROOT / get_settings().paths.tmp_scripts_dir).resolve()
    scripts_dir = (PROJECT_ROOT / get_settings().paths.scripts_dir).resolve()

    if script_abs_path.is_relative_to(tmp_dir):
        mount_src, rel = tmp_dir, script_abs_path.relative_to(tmp_dir)
    elif script_abs_path.is_relative_to(scripts_dir):
        mount_src, rel = scripts_dir, script_abs_path.relative_to(scripts_dir)
    else:
        raise ToolError(f"Script hors zones autorisées: {script_abs_path}")

    cmd = [
        "docker", "run", "--rm",
        f"--network={'bridge' if allow_network else s.network}",
        f"--memory={s.memory_limit}",
        f"--cpus={s.cpus}",
        "-v", f"{mount_src}:/work:ro",
        s.image,
        f"/work/{rel}",
    ]

    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return SandboxResult(proc.returncode, proc.stdout, proc.stderr, False)
    except subprocess.TimeoutExpired as e:
        return SandboxResult(
            -1,
            (e.stdout or b"").decode("utf-8", errors="replace") if isinstance(e.stdout, bytes) else (e.stdout or ""),
            f"Timeout après {timeout}s",
            True,
        )
    except FileNotFoundError:
        raise ToolError("Docker n'est pas installé ou indisponible dans le PATH.")
