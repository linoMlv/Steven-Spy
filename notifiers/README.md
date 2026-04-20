# Créer un notifier personnalisé

Architecture **plug-and-play** : aucun fichier du cœur à modifier.

## Contrat
Hérite de `notifiers.base.BaseNotifier` et respecte :
- Fichier nommé `notifiers/<nom>_notifier.py` (suffixe obligatoire).
- Attribut de classe `name = "<identifiant>"` — c'est le nom utilisé dans `config.yaml`.
- Méthode `start(self)` bloquante (démarre la boucle d'écoute + drain de la file d'alertes).
- Le constructeur reçoit `on_user_message: Callable[[str], Awaitable[str]]` via `super().__init__()`.

## Exemple minimal — Telegram

```python
# notifiers/telegram_notifier.py
import asyncio, json
from telegram.ext import Application, MessageHandler, filters

from config.settings import get_settings
from core import db
from notifiers.base import BaseNotifier, format_alert


class TelegramNotifier(BaseNotifier):
    name = "telegram"

    def __init__(self, on_user_message):
        super().__init__(on_user_message)
        self.token = get_settings().notifiers.telegram_token  # à ajouter dans NotifierSettings
        self.chat_id = get_settings().notifiers.telegram_chat_id

    def start(self):
        app = Application.builder().token(self.token).build()
        app.add_handler(MessageHandler(filters.TEXT, self._on_message))
        asyncio.get_event_loop().create_task(self._drain_forever(app.bot))
        app.run_polling()

    async def _on_message(self, update, context):
        reply = await self._on_user_message(update.message.text)
        if reply:
            await update.message.reply_text(reply)

    async def _drain_forever(self, bot):
        while True:
            for row in await asyncio.to_thread(db.fetch_pending_alerts, 50):
                event = json.loads(row["event_json"])
                text = event["message"] if event.get("_raw") else format_alert(event)
                await bot.send_message(self.chat_id, text)
                await asyncio.to_thread(db.mark_alert_sent, row["id"])
            await asyncio.sleep(5)
```

## Activation
```yaml
# config.yaml
notifiers:
  active_channels:
    - telegram
```

C'est tout. Pas besoin de modifier `_registry.py` — l'auto-discovery détecte la classe au prochain démarrage.

## Écrire un test de non-régression
Ton notifier doit être découvrable :
```python
from notifiers._registry import available_notifiers
assert "telegram" in available_notifiers()
```
