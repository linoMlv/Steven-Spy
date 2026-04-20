from __future__ import annotations

import importlib
import pkgutil
from typing import Any, Callable

import tools as _tools_pkg


class ToolRegistry:
    def __init__(self) -> None:
        self._handlers: dict[str, Callable[..., Any]] = {}
        self._schemas: list[dict] = []
        self._load()

    def _load(self) -> None:
        for mod_info in pkgutil.iter_modules(_tools_pkg.__path__):
            name = mod_info.name
            if not name.endswith("_tool"):
                continue
            module = importlib.import_module(f"tools.{name}")
            tool_name = getattr(module, "NAME", None)
            schema = getattr(module, "SCHEMA", None)
            runner = getattr(module, "run", None)
            if not (tool_name and schema and runner):
                continue
            self._handlers[tool_name] = runner
            self._schemas.append(schema)

    @property
    def schemas(self) -> list[dict]:
        return self._schemas

    def dispatch(self, name: str, arguments: dict) -> Any:
        if name not in self._handlers:
            raise KeyError(f"Tool inconnu: {name}")
        return self._handlers[name](**(arguments or {}))
