"""El guard global solo debe permitir updates del topic documental configurado."""
import importlib.util
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

spec = importlib.util.spec_from_file_location("bot", "/app/__init__.py")
bot = importlib.util.module_from_spec(spec)
sys.modules["bot"] = bot
spec.loader.exec_module(bot)

from telegram.ext import ApplicationHandlerStop
from bot import main


class TopicGuardTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.settings = SimpleNamespace(TELEGRAM_DOCUMENT_TOPIC_ID="3073")
        self.context = MagicMock()

    @staticmethod
    def _update(thread_id):
        update = MagicMock()
        update.effective_message = SimpleNamespace(message_thread_id=thread_id)
        return update

    async def test_message_in_configured_topic_is_allowed(self):
        with patch("bot.core.config.get_settings_instance", return_value=self.settings):
            await main._enforce_topic(self._update(3073), self.context)

    async def test_message_in_main_chat_is_blocked(self):
        with patch("bot.core.config.get_settings_instance", return_value=self.settings):
            with self.assertRaises(ApplicationHandlerStop):
                await main._enforce_topic(self._update(None), self.context)

    async def test_general_topic_is_blocked(self):
        with patch("bot.core.config.get_settings_instance", return_value=self.settings):
            with self.assertRaises(ApplicationHandlerStop):
                await main._enforce_topic(self._update(1), self.context)

    async def test_callback_from_another_topic_is_blocked(self):
        with patch("bot.core.config.get_settings_instance", return_value=self.settings):
            with self.assertRaises(ApplicationHandlerStop):
                await main._enforce_topic(self._update(9999), self.context)

    async def test_no_topic_configured_keeps_compatibility(self):
        settings = SimpleNamespace(TELEGRAM_DOCUMENT_TOPIC_ID="")
        with patch("bot.core.config.get_settings_instance", return_value=settings):
            await main._enforce_topic(self._update(None), self.context)

    async def test_guard_has_its_own_earlier_group_than_commands(self):
        settings = SimpleNamespace(
            TELEGRAM_BOT_TOKEN="123456:AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA",
            TELEGRAM_DOCUMENT_TOPIC_ID="3073",
        )
        with patch("bot.core.config.get_settings_instance", return_value=settings):
            app = await main.setup_application(False)

        def group_of(name):
            for group, handlers in app.handlers.items():
                if any(getattr(h.callback, "__name__", None) == name for h in handlers):
                    return group
            self.fail(f"No se encontró el handler {name}")

        guard_group = group_of("_enforce_topic")
        command_group = group_of("start_command")
        self.assertNotEqual(guard_group, command_group)
        self.assertLess(guard_group, command_group)


if __name__ == "__main__":
    unittest.main()
