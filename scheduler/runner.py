from __future__ import annotations

import argparse
import json
import sys

from config.settings import PROJECT_ROOT
from core import db
from core.core_agent import CoreAgent
from core.observability import get_logger, metrics, setup_observability, tracer
from notifiers.alerts import dispatch_alert
from tools._common import run_in_sandbox

setup_observability()
log = get_logger("runner")


def execute_source(source_id: int) -> int:
    sid_label = str(source_id)
    with tracer.start_as_current_span(
        "runner.execute_source", attributes={"source.id": source_id}
    ):
        source = db.get_source(source_id)
        if not source:
            log.error("source_not_found", source_id=source_id)
            return 2

        script = PROJECT_ROOT / source["script_path"]
        if not script.exists():
            log.error("script_missing", script=str(script), source_id=source_id)
            metrics.runner_script_failures.labels(source_id=sid_label, kind="missing").inc()
            return 3

        log.info("runner_start", source=source["name"], script=str(script))
        result = run_in_sandbox(script, allow_network=True)

        if result.exit_code != 0:
            log.error(
                "script_failed",
                exit_code=result.exit_code,
                stderr=result.stderr[:500],
                source_id=source_id,
            )
            metrics.runner_script_failures.labels(
                source_id=sid_label, kind="exit_nonzero"
            ).inc()
            return result.exit_code

        try:
            items = json.loads(result.stdout)
        except json.JSONDecodeError:
            log.error("stdout_not_json", stdout=result.stdout[:500])
            metrics.runner_script_failures.labels(source_id=sid_label, kind="bad_json").inc()
            return 4

        if not isinstance(items, list):
            log.error("stdout_not_list")
            metrics.runner_script_failures.labels(source_id=sid_label, kind="bad_shape").inc()
            return 5

        agent = CoreAgent(alert_fn=dispatch_alert)
        stats = {"processed": 0, "alerted": 0, "duplicates": 0}
        for raw in items:
            if not isinstance(raw, dict):
                continue
            r = agent.process_item(source_id, raw)
            stats["processed"] += 1
            metrics.runner_items_processed.labels(source_id=sid_label).inc()
            if r.alerted:
                stats["alerted"] += 1
                metrics.runner_alerts.labels(source_id=sid_label).inc()
            if r.duplicate:
                stats["duplicates"] += 1
                metrics.runner_duplicates.labels(source_id=sid_label).inc()

        log.info("runner_done", source=source["name"], **stats)
        return 0


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-id", type=int, required=True)
    args = parser.parse_args()
    sys.exit(execute_source(args.source_id))


if __name__ == "__main__":
    main()
