"""/consulta usa el plan de la IA; si falla, cae a las reglas básicas."""
import importlib.util
import sys
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

spec = importlib.util.spec_from_file_location("bot", "/app/__init__.py")
bot = importlib.util.module_from_spec(spec)
sys.modules["bot"] = bot
spec.loader.exec_module(bot)

from bot.handlers import telegram_handlers as handlers


PLAN_ULTIMO = {
    "en_ambito": True,
    "intencion": "ultimo",
    "filtros": {"tipo_documento": "MEMO"},
    "orden": "fecha_documento.desc",
    "limite": 1,
    "explicacion": "Último MEMO por fecha",
}


def update_mock():
    update = MagicMock()
    update.message.message_thread_id = 3073
    update.message.reply_text = AsyncMock()
    return update


class ConsultaIATests(unittest.IsolatedAsyncioTestCase):
    async def test_ultimo_devuelve_una_ficha_no_un_listado(self):
        update = update_mock()
        context = MagicMock()
        doc = {
            "correlativo": "OTIC-MEMO-2026-042",
            "fecha_documento": "2026-11-20",
            "asunto": "Informe final",
            "estado": "ARCHIVADO",
        }
        with patch(
            "bot.core.backend_client.consultar_documentos",
            new=AsyncMock(return_value=[doc]),
        ) as consultar:
            await handlers._ejecutar_plan(
                update, context,
                ["cual", "es", "el", "ultimo", "memo", "registrado"],
                PLAN_ULTIMO,
            )

        consultar.assert_awaited_once_with(
            tipo_documento="MEMO", order="fecha_documento.desc", limit=1,
        )
        texto = update.message.reply_text.await_args.args[0]
        self.assertIn("OTIC-MEMO-2026-042", texto)
        self.assertIn("Último MEMO por fecha", texto)

    async def test_consulta_fuera_de_ambito_usa_mensaje_estandar(self):
        update = update_mock()
        context = MagicMock()
        context.args = ["como", "está", "el", "tiempo"]
        with (
            patch.object(handlers, "is_authorized", return_value=True),
            patch(
                "bot.core.backend_client.planificar_consulta",
                new=AsyncMock(return_value={"en_ambito": False, "filtros": {}}),
            ),
        ):
            await handlers.consulta_command(update, context)

        texto = update.message.reply_text.await_args.args[0]
        self.assertIn("Solo consultas relacionadas con documentos", texto)

    async def test_sin_ia_cae_a_reglas_basicas(self):
        update = update_mock()
        context = MagicMock()
        context.args = ["cual", "es", "el", "ultimo", "memo", "registrado"]

        respuesta = MagicMock(status_code=200)
        respuesta.json.return_value = [{"sigla": "OTIC", "nombre": "Tecnología", "activa": True}]
        cliente = MagicMock()
        cliente.get = AsyncMock(return_value=respuesta)
        cm = MagicMock()
        cm.__aenter__ = AsyncMock(return_value=cliente)
        cm.__aexit__ = AsyncMock(return_value=None)

        with (
            patch.object(handlers, "is_authorized", return_value=True),
            patch.object(handlers.httpx, "AsyncClient", return_value=cm),
            patch(
                "bot.core.backend_client.planificar_consulta",
                new=AsyncMock(side_effect=RuntimeError("IA caída")),
            ),
            patch(
                "bot.core.backend_client.consultar_documentos",
                new=AsyncMock(return_value=[]),
            ) as consultar,
        ):
            await handlers.consulta_command(update, context)

        self.assertTrue(consultar.await_args.kwargs.get("tipo_documento") == "MEMO")
        mensajes = [lamada.args[0] for lamada in update.message.reply_text.await_args_list]
        self.assertTrue(any("modo básico" in m for m in mensajes))
    async def test_varios_numeros_muestran_ambos_documentos(self):
        update = update_mock()
        context = MagicMock()
        plan = {
            "en_ambito": True, "intencion": "buscar",
            "filtros": {"tipo_documento": "INFORME", "oficina_origen": "OTIC"},
            "numeros_correlativo": ["031", "009"],
            "explicacion": "Informes 031 y 009 de OTIC",
        }
        doc_031 = {"correlativo": "OTIC-2026-031", "fecha_documento": "2026-06-18", "asunto": "Diagnóstico"}
        doc_009 = {"correlativo": "OTIC-2026-009", "fecha_documento": "2026-03-17", "asunto": "Inventario"}
        with patch(
            "bot.core.backend_client.consultar_documentos",
            new=AsyncMock(side_effect=[[doc_031], [doc_009]]),
        ) as consultar:
            await handlers._ejecutar_plan(
                update, context, ["informe", "031", "y", "009", "de", "otic"], plan
            )

        texto = update.message.reply_text.await_args.args[0]
        self.assertIn("OTIC-2026-031", texto)
        self.assertIn("OTIC-2026-009", texto)
        self.assertEqual(consultar.await_count, 2)
        self.assertEqual(
            [c.kwargs["numero_correlativo"] for c in consultar.await_args_list],
            ["031", "009"],
        )


if __name__ == "__main__":
    unittest.main()
