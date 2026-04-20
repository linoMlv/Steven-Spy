from __future__ import annotations

from dataclasses import dataclass

from config.settings import get_settings


@dataclass
class RoutingDecision:
    alert: bool
    store: bool
    reason: str


def route(score: int) -> RoutingDecision:
    threshold = get_settings().alerts.threshold
    if score >= threshold:
        return RoutingDecision(alert=True, store=True, reason=f"score {score} >= seuil {threshold}")
    return RoutingDecision(alert=False, store=True, reason=f"score {score} < seuil {threshold} → recap")
