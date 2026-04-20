"""Helpers d'installation/désinstallation d'entrées crontab utilisées par STEVEN.

Centralise toute interaction avec `python-crontab` pour garantir des conventions
de tagging cohérentes (commentaires `steven:source:N`, `steven:recap`).
"""
from __future__ import annotations

import sys
from pathlib import Path

from config.settings import PROJECT_ROOT, get_settings

SOURCE_COMMENT_FMT = "steven:source:{source_id}"
RECAP_COMMENT = "steven:recap"


def _logs_dir() -> Path:
    return PROJECT_ROOT / get_settings().paths.logs_dir


def install_source_cron(source_id: int, cron_expr: str) -> str:
    from crontab import CronTab  # type: ignore

    command = (
        f"cd {PROJECT_ROOT} && {sys.executable} -m scheduler.runner "
        f"--source-id={source_id} >> {_logs_dir()}/cron.log 2>&1"
    )
    cron = CronTab(user=True)
    job = cron.new(command=command, comment=SOURCE_COMMENT_FMT.format(source_id=source_id))
    job.setall(cron_expr)
    cron.write()
    return command


def remove_source_cron(source_id: int) -> int:
    from crontab import CronTab  # type: ignore

    cron = CronTab(user=True)
    removed = cron.remove_all(comment=SOURCE_COMMENT_FMT.format(source_id=source_id))
    cron.write()
    return removed


def ensure_recap_cron() -> bool:
    """Installe l'entrée recap si absente. Idempotent. Renvoie True si une entrée a été créée."""
    from crontab import CronTab  # type: ignore

    cron = CronTab(user=True)
    if any(True for _ in cron.find_comment(RECAP_COMMENT)):
        return False
    s = get_settings()
    command = (
        f"cd {PROJECT_ROOT} && {sys.executable} -m scheduler.recap "
        f">> {_logs_dir()}/recap.log 2>&1"
    )
    job = cron.new(command=command, comment=RECAP_COMMENT)
    job.setall(s.alerts.recap_cron)
    cron.write()
    return True
