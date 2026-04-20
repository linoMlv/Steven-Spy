from __future__ import annotations

import importlib
import inspect
import logging
import pkgutil

import notifiers as _notifiers_pkg
from config.settings import get_settings
from notifiers.base import BaseNotifier, UserMessageHandler

log = logging.getLogger(__name__)


def _discover() -> dict[str, type[BaseNotifier]]:
    """Scanne notifiers/*_notifier.py et indexe les sous-classes de BaseNotifier par leur attribut `name`."""
    found: dict[str, type[BaseNotifier]] = {}
    for mod_info in pkgutil.iter_modules(_notifiers_pkg.__path__):
        mod_name = mod_info.name
        if not mod_name.endswith("_notifier"):
            continue
        try:
            module = importlib.import_module(f"notifiers.{mod_name}")
        except Exception:
            log.exception("échec import notifiers.%s", mod_name)
            continue
        for _, cls in inspect.getmembers(module, inspect.isclass):
            if cls is BaseNotifier or not issubclass(cls, BaseNotifier):
                continue
            if cls.__module__ != module.__name__:
                continue  # ignore les classes ré-exportées
            if inspect.isabstract(cls):
                continue
            key = getattr(cls, "name", None)
            if not key or key == BaseNotifier.name:
                log.warning("%s.%s n'a pas d'attribut `name` valide", mod_name, cls.__name__)
                continue
            if key in found:
                log.warning("Notifier `%s` déjà enregistré, %s.%s ignoré", key, mod_name, cls.__name__)
                continue
            found[key] = cls
    return found


def available_notifiers() -> list[str]:
    return sorted(_discover().keys())


def build_notifiers(on_user_message: UserMessageHandler) -> list[BaseNotifier]:
    registry = _discover()
    result: list[BaseNotifier] = []
    for channel in get_settings().notifiers.active_channels:
        cls = registry.get(channel)
        if cls is None:
            log.warning(
                "Notifier inconnu ignoré: %s (disponibles: %s)",
                channel,
                ", ".join(sorted(registry)) or "aucun",
            )
            continue
        try:
            result.append(cls(on_user_message))
        except Exception:
            log.exception("Impossible d'instancier %s", channel)
    return result
