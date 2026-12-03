"""_reply debe responder siempre en el topic del foro, nunca en topic 1."""
import importlib.util
import sys
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

spec = importlib.util.spec_from_file_location("bot", "/app/__init__.py")
bot = importlib.util.module_from_spec(spec)
sys.modules["bot"] = bot
spec.loader.exec_module(bot)

from bot.handlers import telegram_handlers as handlers


class ReplyTopicTests(unittest.IsolatedAsyncioTestCase):
    async def test_reply_usa_thread_del_mensaje(self):
        update = MagicMock()
        update.message.message_thread_id = 3073
        update.message.reply_text = AsyncMock()
        await handlers._reply(update, "hola")

        self.assertEqual(
            update.message.reply_text.await_args.kwargs.get("message_thread_id"), 3073
        )

    async def test_reply_usa_topic_configurado_si_no_hay_thread(self):
        update = MagicMock()
        update.message.message_thread_id = None
        update.message.reply_text = AsyncMock()
        with patch.object(handlers, "_configured_topic_id", return_value=3073):
            await handlers._reply(update, "hola")

        self.assertEqual(
            update.message.reply_text.await_args.kwargs.get("message_thread_id"), 3073
        )

    async def test_reply_noinyecta_thread_si_no_hay_config(self):
        update = MagicMock()
        update.message.message_thread_id = None
        update.message.reply_text = AsyncMock()
        with patch.object(handlers, "_configured_topic_id", return_value=None):
            await handlers._reply(update, "hola")

        self.assertNotIn("message_thread_id", update.message.reply_text.await_args.kwargs)


if __name__ == "__main__":
    unittest.main()