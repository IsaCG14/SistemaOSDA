"""Regresiones: visibilidad y filtros de /api/documentos."""
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from starlette.responses import Response

import app.main as backend
from app.main import delete_documento, list_documentos, update_documento


class FakeResponse:
    def __init__(self, data, status_code=200, headers=None):
        self._data = data
        self.status_code = status_code
        self.headers = headers or {}

    def json(self):
        return self._data

    def raise_for_status(self):
        return None


class DocumentVisibilityTests(unittest.IsolatedAsyncioTestCase):
    async def test_list_excludes_soft_deleted_documents_and_honors_type_alias(self):
        client = MagicMock()
        client.get = AsyncMock(return_value=FakeResponse([], headers={"content-range": "*/0"}))
        response = Response()

        await list_documentos(
            request=MagicMock(),
            response=response,
            tipo_documento="MEMO",
            user_info=(None, "ADMIN"),
            client=client,
        )

        params = client.get.await_args.kwargs["params"]
        self.assertIn(("eliminado_en", "is.null"), params)
        # El frontend envía `tipo_documento`; el backend debe traducirlo.
        self.assertIn(("tipo_doc_codigo", "eq.MEMO"), params)
        self.assertEqual(response.headers.get("x-total-count"), "0")

    async def test_list_applies_both_date_bounds(self):
        client = MagicMock()
        client.get = AsyncMock(return_value=FakeResponse([], headers={"content-range": "*/0"}))

        await list_documentos(
            request=MagicMock(),
            response=Response(),
            fecha_desde="2026-11-01",
            fecha_hasta="2026-11-30",
            user_info=(None, "ADMIN"),
            client=client,
        )

        params = client.get.await_args.kwargs["params"]
        self.assertIn(("fecha_documento", "gte.2026-11-01"), params)
        self.assertIn(("fecha_documento", "lte.2026-11-30"), params)

    async def test_list_combines_office_and_search_with_and(self):
        client = MagicMock()
        client.get = AsyncMock(return_value=FakeResponse([], headers={"content-range": "*/0"}))

        await list_documentos(
            request=MagicMock(),
            response=Response(),
            search="entrega",
            user_info=("OTIC", "SECRETARIO"),
            client=client,
        )

        params = dict(client.get.await_args.kwargs["params"])
        self.assertIn("oficina_origen_sigla.eq.OTIC", params["and"])
        self.assertNotIn("oficina_destino_sigla.eq.OTIC", params["and"])
        self.assertIn("correlativo.ilike.*entrega*", params["and"])

    async def test_secretario_destino_filter_se_aplica(self):
        client = MagicMock()
        client.get = AsyncMock(return_value=FakeResponse([], headers={"content-range": "*/0"}))

        await list_documentos(
            request=MagicMock(),
            response=Response(),
            oficina_destino_sigla="OGH",
            user_info=("OTIC", "SECRETARIO"),
            client=client,
        )

        params = dict(client.get.await_args.kwargs["params"])
        self.assertIn("oficina_origen_sigla.eq.OTIC", params["and"])
        self.assertIn("oficina_destino_sigla.eq.OGH", params["and"])

    async def test_delete_marks_eliminado_en_instead_of_archiving(self):
        client = MagicMock()
        client.get = AsyncMock(return_value=FakeResponse([{
            "estado": "RECIBIDO",
            "oficina_origen_sigla": "OTIC",
            "oficina_destino_sigla": "DG",
            "eliminado_en": None,
        }]))
        client.patch = AsyncMock(return_value=FakeResponse([{"id": "doc-id"}]))

        with patch.object(backend, "graphify_client", None):
            result = await delete_documento(
                "doc-id", request=MagicMock(), user_info=(None, "ADMIN"), client=client,
            )

        self.assertEqual(result["message"], "Documento eliminado")
        data = client.patch.await_args.kwargs["json"]
        self.assertIsNotNone(data["eliminado_en"])
        self.assertNotIn("estado", data)
        client.delete.assert_not_called()

    async def test_update_does_not_send_telegram_user_id_to_postgrest(self):
        doc = backend.DocumentoCreate(
            correlativo="OTIC-PRUEBA-EDICION",
            tipo_doc_codigo="OFICIO",
            oficina_origen_sigla="OTIC",
            oficina_destino_sigla="DG",
            fecha_documento="2026-11-20",
            asunto="Asunto corregido",
            telegram_user_id=1630681340,
        )
        updated = doc.model_dump(exclude={"telegram_user_id"})
        updated.update({
            "id": "doc-id",
            "creado_en": "2026-11-20T12:00:00",
            "actualizado_en": "2026-11-20T12:00:00",
            "anexos": [],
        })
        client = MagicMock()
        client.get = AsyncMock(return_value=FakeResponse([{
            "oficina_origen_sigla": "OTIC",
            "oficina_destino_sigla": "DG",
        }]))
        client.patch = AsyncMock(return_value=FakeResponse([updated]))

        await update_documento(
            "doc-id", data=doc, request=MagicMock(),
            user_info=(None, "ADMIN"), client=client,
        )

        payload = client.patch.await_args.kwargs["json"]
        self.assertNotIn("telegram_user_id", payload)
        self.assertEqual(payload["asunto"], "Asunto corregido")


if __name__ == "__main__":
    unittest.main()
