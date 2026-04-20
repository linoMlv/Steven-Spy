from __future__ import annotations

import asyncio
import json

import discord

from config.settings import get_settings
from core import db
from core.observability import get_logger, metrics
from notifiers.base import BaseNotifier, UserMessageHandler, format_alert

log = get_logger(__name__)

MAX_DISCORD_MSG = 1900


class DiscordNotifier(BaseNotifier):
    """Bot Discord : dialogue ChatOps + drain de la file d'alertes dans le même channel."""

    name = "discord"

    def __init__(self, on_user_message: UserMessageHandler) -> None:
        super().__init__(on_user_message)
        self.settings = get_settings().notifiers
        self._poll_interval = self.settings.alert_poll_interval_seconds
        intents = discord.Intents.default()
        intents.message_content = True
        self.client = discord.Client(intents=intents)
        self._alert_channel: discord.abc.Messageable | None = None
        self._drain_task: asyncio.Task | None = None

        @self.client.event
        async def on_ready() -> None:
            log.info("Discord connecté: %s", self.client.user)
            if self.settings.discord_channel_id:
                try:
                    self._alert_channel = await self.client.fetch_channel(
                        int(self.settings.discord_channel_id)
                    )
                    log.info("Channel d'alertes: #%s", getattr(self._alert_channel, "name", "?"))
                except Exception:
                    log.exception("Impossible de récupérer DISCORD_CHANNEL_ID")
            if self._drain_task is None or self._drain_task.done():
                self._drain_task = asyncio.create_task(self._drain_alerts_forever())

        @self.client.event
        async def on_message(message: discord.Message) -> None:
            if message.author == self.client.user:
                return
            if self.settings.discord_user_id and str(message.author.id) != str(
                self.settings.discord_user_id
            ):
                return
            if self.settings.discord_channel_id and str(message.channel.id) != str(
                self.settings.discord_channel_id
            ):
                return
            async with message.channel.typing():
                try:
                    reply = await self._on_user_message(message.content)
                except Exception as e:
                    log.exception("orchestrator error")
                    reply = f"⚠️ Erreur: {e}"
            if reply:
                await _send_chunked(message.channel, reply)

    def start(self) -> None:
        token = self.settings.discord_token
        if not token:
            raise RuntimeError("DISCORD_BOT_TOKEN manquant dans .env")
        self.client.run(token)

    async def _drain_alerts_forever(self) -> None:
        """Poll SQLite → envoie chaque alerte en attente dans le channel, puis marque sent."""
        log.info("drain d'alertes démarré (intervalle=%ss)", self._poll_interval)
        while not self.client.is_closed():
            try:
                await self._drain_once()
            except Exception:
                log.exception("erreur dans le drain d'alertes")
            await asyncio.sleep(self._poll_interval)

    async def _drain_once(self) -> None:
        if self._alert_channel is None:
            return
        pending = await asyncio.to_thread(db.fetch_pending_alerts, 50)
        metrics.pending_alerts_backlog.set(len(pending))
        for row in pending:
            try:
                event = json.loads(row["event_json"])
            except json.JSONDecodeError:
                log.error("alert_invalid_json", alert_id=row["id"])
                await asyncio.to_thread(db.mark_alert_sent, row["id"])
                continue
            text = event["message"] if event.get("_raw") else format_alert(event)
            try:
                await _send_chunked(self._alert_channel, text)
                await asyncio.to_thread(db.mark_alert_sent, row["id"])
                metrics.alerts_sent.inc()
            except discord.HTTPException:
                log.exception("alert_send_failed", alert_id=row["id"])
                metrics.alerts_send_failures.inc()
                return  # on sort du drain — on réessaiera au prochain tick


async def _send_chunked(channel: discord.abc.Messageable, text: str) -> None:
    for i in range(0, len(text), MAX_DISCORD_MSG):
        await channel.send(text[i : i + MAX_DISCORD_MSG])
