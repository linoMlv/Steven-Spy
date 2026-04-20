from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Callable

from core import db, router
from core.memory import SemanticMemory
from core.scorer import score_item

log = logging.getLogger(__name__)

AlertFn = Callable[[dict], None]


@dataclass
class ProcessResult:
    stored: bool
    alerted: bool
    duplicate: bool
    score: int | None


class CoreAgent:
    """Pipeline immuable : dedup → score → route → (alerte | recap)."""

    def __init__(self, alert_fn: AlertFn | None = None) -> None:
        self.memory = SemanticMemory()
        self.alert_fn = alert_fn or (lambda _event: None)
        db.init_db()

    def process_item(self, source_id: int, raw: dict) -> ProcessResult:
        title = raw.get("title", "")
        content = raw.get("content") or raw.get("summary") or ""
        url = raw.get("url", "")
        fulltext = f"{title}\n{content}".strip()

        if not fulltext:
            return ProcessResult(stored=False, alerted=False, duplicate=False, score=None)

        if self.memory.is_duplicate(fulltext):
            log.info("doublon source=%s url=%s", source_id, url)
            return ProcessResult(stored=False, alerted=False, duplicate=True, score=None)

        source = db.get_source(source_id)
        criteria = source["criteria"] if source else ""

        score = score_item(title, content, criteria)
        decision = router.route(score.score)

        content_hash = SemanticMemory.hash_text(fulltext)

        if decision.store:
            self.memory.store(
                fulltext,
                metadata={"source_id": source_id, "url": url, "title": title, "score": score.score},
            )
            db.record_event(
                source_id=source_id,
                title=title,
                url=url,
                content_hash=content_hash,
                score=score.score,
                summary=score.summary,
                alerted=decision.alert,
            )

        if decision.alert:
            self.alert_fn(
                {
                    "title": title,
                    "url": url,
                    "score": score.score,
                    "summary": score.summary,
                    "reason": score.reason,
                    "source_id": source_id,
                }
            )

        return ProcessResult(
            stored=decision.store, alerted=decision.alert, duplicate=False, score=score.score
        )
