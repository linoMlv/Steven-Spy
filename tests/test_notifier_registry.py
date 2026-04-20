import sys
import textwrap
from pathlib import Path

import pytest

from config import settings as settings_mod


def test_discord_notifier_autodiscovered():
    pytest.importorskip("discord")
    from notifiers._registry import available_notifiers

    assert "discord" in available_notifiers()


def test_third_party_notifier_dropped_in_folder_is_picked_up(tmp_path, monkeypatch):
    """Simule un dev qui dépose notifiers/telegram_notifier.py sans toucher au cœur."""
    import notifiers as notifiers_pkg

    fake_file = Path(notifiers_pkg.__path__[0]) / "telegram_notifier.py"
    fake_file.write_text(
        textwrap.dedent(
            """
            from notifiers.base import BaseNotifier

            class TelegramNotifier(BaseNotifier):
                name = "telegram"

                def start(self):
                    pass
            """
        ),
        encoding="utf-8",
    )

    # Purge d'éventuels imports cachés.
    sys.modules.pop("notifiers.telegram_notifier", None)

    try:
        from notifiers._registry import available_notifiers, build_notifiers

        assert "telegram" in available_notifiers()

        monkeypatch.setattr(
            settings_mod.get_settings().notifiers,
            "active_channels",
            ["telegram"],
        )

        async def _noop(_): return ""

        instances = build_notifiers(_noop)
        assert [n.name for n in instances] == ["telegram"]
    finally:
        fake_file.unlink(missing_ok=True)
        sys.modules.pop("notifiers.telegram_notifier", None)


def test_unknown_channel_silently_skipped(monkeypatch):
    from notifiers._registry import build_notifiers

    monkeypatch.setattr(
        settings_mod.get_settings().notifiers, "active_channels", ["does_not_exist"]
    )

    async def _noop(_): return ""

    assert build_notifiers(_noop) == []


def test_abstract_base_not_registered():
    from notifiers._registry import available_notifiers

    assert "base" not in available_notifiers()
