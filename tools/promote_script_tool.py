from __future__ import annotations

import shutil
from pathlib import Path

from config.settings import PROJECT_ROOT, get_settings
from core import db
from scheduler.cron_install import install_source_cron
from tools._common import ToolError, resolve_safe_path

NAME = "promote_script"
SCHEMA = {
    "type": "function",
    "function": {
        "name": NAME,
        "description": (
            "Le Saint Graal : déplace un script validé de tmp_scripts/ vers scripts/, "
            "enregistre la source dans SQLite, et installe une entrée crontab. "
            "Toute défaillance d'une étape déclenche un rollback complet."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "tmp_path": {"type": "string", "description": "Ex: 'tmp_scripts/nasa_artemis.py'."},
                "name": {"type": "string", "description": "Nom humain de la source."},
                "url": {"type": "string"},
                "cron_expr": {"type": "string", "description": "Ex: '*/30 * * * *'."},
                "criteria": {"type": "string", "description": "Critères de pertinence spécifiques."},
            },
            "required": ["tmp_path", "name", "url", "cron_expr"],
        },
    },
}


def run(tmp_path: str, name: str, url: str, cron_expr: str, criteria: str = "") -> dict:
    src = resolve_safe_path(tmp_path, writable=True, must_exist=True)

    tmp_dir = (PROJECT_ROOT / get_settings().paths.tmp_scripts_dir).resolve()
    if not src.is_relative_to(tmp_dir):
        raise ToolError("promote_script n'accepte que des chemins depuis tmp_scripts/.")

    scripts_dir = (PROJECT_ROOT / get_settings().paths.scripts_dir).resolve()
    scripts_dir.mkdir(parents=True, exist_ok=True)
    dst = scripts_dir / src.name
    if dst.exists():
        raise ToolError(f"{dst.name} existe déjà dans scripts/. Utilise delete_file d'abord.")

    # Étape 1 : déplacement physique
    shutil.move(str(src), str(dst))

    # Étape 2 : enregistrement DB
    rel_script = str(dst.relative_to(PROJECT_ROOT))
    try:
        source_id = db.add_source(
            name=name, url=url, script_path=rel_script, cron_expr=cron_expr, criteria=criteria
        )
    except Exception as exc:
        _rollback_file(dst, src)
        raise ToolError(f"insertion DB échouée: {exc}")

    # Étape 3 : installation crontab — si elle échoue, on défait DB + fichier.
    try:
        cron_line = install_source_cron(source_id, cron_expr)
    except Exception as exc:
        db.delete_source(source_id)
        _rollback_file(dst, src)
        raise ToolError(
            f"installation crontab échouée ({exc}). Fichier et entrée DB rollback."
        )

    return {"promoted": str(dst), "source_id": source_id, "cron": cron_line}


def _rollback_file(promoted: Path, original: Path) -> None:
    if promoted.exists():
        original.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(promoted), str(original))
