from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Awaitable, Callable

UserMessageHandler = Callable[[str], Awaitable[str]]


class BaseNotifier(ABC):
    """Un notifier = un canal de communication bidirectionnel.

    Reçoit les messages utilisateur (via on_user_message) et délivre
    à la fois les réponses conversationnelles et les alertes événementielles
    dans le même fil.
    """

    name: str = "base"

    def __init__(self, on_user_message: UserMessageHandler) -> None:
        self._on_user_message = on_user_message

    @abstractmethod
    def start(self) -> None:
        """Démarre la boucle d'écoute et le drain de la file d'alertes (bloquant)."""


def format_alert(event: dict) -> str:
    score = event.get("score", "?")
    title = event.get("title") or "(sans titre)"
    summary = event.get("summary") or ""
    url = event.get("url") or ""
    reason = event.get("reason") or ""
    parts = [f"🚨 **Alerte {score}/10** — {title}"]
    if summary:
        parts.append(summary)
    if reason:
        parts.append(f"_Pertinence : {reason}_")
    if url:
        parts.append(url)
    return "\n".join(parts)
