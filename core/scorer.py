from __future__ import annotations

import json
import re
from dataclasses import dataclass

from config.settings import PROJECT_ROOT, get_settings
from core.llm import complete


@dataclass
class ScoreResult:
    score: int
    reason: str
    summary: str


SYSTEM_TEMPLATE = """Tu es l'analyste de pertinence de STEVEN.
Note chaque nouvelle de 1 à 10 selon les critères personnels suivants.

### Critères utilisateur
{criteria}

### Consigne de sortie
Réponds STRICTEMENT en JSON:
{{"score": <1-10>, "reason": "<phrase courte>", "summary": "<1-2 phrases>"}}
"""


def _load_criteria() -> str:
    p = PROJECT_ROOT / get_settings().paths.prompts_dir / "analysis_criteria.md"
    if p.exists():
        return p.read_text(encoding="utf-8")
    return "Évaluer l'importance objective pour un utilisateur technique."


def _extract_json(raw: str) -> dict:
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if not match:
        raise ValueError(f"Réponse non-JSON: {raw[:200]}")
    return json.loads(match.group(0))


def score_item(title: str, content: str, source_criteria: str = "") -> ScoreResult:
    criteria = _load_criteria()
    if source_criteria:
        criteria += f"\n\n### Critères spécifiques à cette source\n{source_criteria}"

    messages = [
        {"role": "system", "content": SYSTEM_TEMPLATE.format(criteria=criteria)},
        {"role": "user", "content": f"TITRE: {title}\n\nCONTENU:\n{content[:4000]}"},
    ]
    resp = complete(
        messages,
        context="scorer",
        max_tokens=512,
        response_format={"type": "json_object"},
    )
    raw = resp["choices"][0]["message"]["content"]
    data = _extract_json(raw)
    return ScoreResult(
        score=int(data.get("score", 0)),
        reason=str(data.get("reason", "")),
        summary=str(data.get("summary", "")),
    )
