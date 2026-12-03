"""Contrato de process_document_vision: dict que espera el bot."""
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from app.services import vision_ocr
from app.services.vision_ocr import OCRResult, process_document_vision


def resultado(confianza=0.9, observaciones=None):
    return OCRResult(
        tipo_documento="MEMO", correlativo="OTIC-MEMO-2026-001",
        fecha_documento="2026-11-20", fecha_recepcion="2026-11-21",
        remitente="Ana", destinatario="OGH", asunto="Prueba",
        oficina_origen="OTIC", oficina_destino="OGH", folios=2,
        anexos=["a.pdf"], observaciones=observaciones,
        confianza=confianza, accion_sugerida="APROBAR",
    )


class VisionContractTests(unittest.IsolatedAsyncioTestCase):
    async def test_devuelve_dict_con_datos(self):
        fake = MagicMock()
        fake.process = AsyncMock(return_value=resultado())
        with patch.object(vision_ocr, "get_vision_processor", return_value=fake):
            res = await process_document_vision("/tmp/x.jpg", "image/jpeg")

        self.assertTrue(res["success"])
        self.assertIsNone(res["error"])
        self.assertEqual(res["confidence"], 0.9)
        self.assertEqual(res["data"]["correlativo"], "OTIC-MEMO-2026-001")
        self.assertEqual(res["data"]["tipo_documento"], "MEMO")
        self.assertEqual(res["data"]["oficina_origen"], "OTIC")
        self.assertEqual(res["data"]["anexos"], ["a.pdf"])

    async def test_baja_confianza_marca_error(self):
        fake = MagicMock()
        fake.process = AsyncMock(
            return_value=resultado(confianza=0.0, observaciones="Error en OCR tras reintentos")
        )
        with patch.object(vision_ocr, "get_vision_processor", return_value=fake):
            res = await process_document_vision("/tmp/x.jpg", "image/jpeg")

        self.assertFalse(res["success"])
        self.assertIn("Error", res["error"])

    async def test_fallo_del_proveedor_no_propaga_typeerror(self):
        """El except del proveedor loguea sin kwargs y devuelve fallback."""
        proc = vision_ocr.NVIDIAVisionProcessor(api_key="x", model="m")
        with (
            patch.object(proc, "_encode_file", return_value="abc"),
            patch.object(vision_ocr.httpx, "AsyncClient", side_effect=RuntimeError("boom")),
        ):
            result = await proc.process("/tmp/x.jpg", "image/jpeg")

        self.assertEqual(result.confianza, 0.0)
        self.assertEqual(result.tipo_documento, "OTRO")

    async def test_payload_desactiva_razonamiento(self):
        """NVIDIA: chat_template_kwargs.thinking=false y reasoning_budget=0."""
        capturado = {}

        class FakeResp:
            def raise_for_status(self):
                return None

            def json(self):
                return {"choices": [{"message": {"content": '{"tipo_documento":"MEMO","correlativo":"OTIC-MEMO-2026-001"}'}}]}

        async def fake_post(self, url, json=None, headers=None):
            capturado.update(json or {})
            return FakeResp()

        proc = vision_ocr.NVIDIAVisionProcessor(api_key="x", model="m")
        with (
            patch.object(proc, "_encode_file", return_value="abc"),
            patch.object(vision_ocr.httpx.AsyncClient, "post", new=fake_post),
        ):
            result = await proc.process("/tmp/x.jpg", "image/jpeg")

        self.assertEqual(capturado["chat_template_kwargs"], {"thinking": False})
        self.assertEqual(capturado["reasoning_budget"], 0)
        self.assertEqual(result.tipo_documento, "MEMO")
        self.assertEqual(result.correlativo, "OTIC-MEMO-2026-001")


if __name__ == "__main__":
    unittest.main()