"""CRUD de tipos de documento: borrado logico (activo=false)."""
import unittest
from unittest.mock import AsyncMock, MagicMock

from fastapi import HTTPException

import app.main as backend


class FakeResponse:
    def __init__(self, data, status_code=200):
        self._data = data
        self.status_code = status_code
        self.text = ""

    def json(self):
        return self._data

    def raise_for_status(self):
        return None


def cliente(get_data=None, patch_data=None, post_data=None):
    c = MagicMock()
    c.get = AsyncMock(return_value=FakeResponse(get_data if get_data is not None else []))
    c.post = AsyncMock(return_value=FakeResponse(post_data or []))
    c.patch = AsyncMock(return_value=FakeResponse(patch_data or []))
    return c


TIPO = backend.TipoDocumentoCreate(
    codigo="MEMO", nombre="Memorándum", prefijo_correlativo="OTIC-MEMO",
    plazo_dias_respuesta=5, requiere_anexos=False,
)


class TiposDocumentoTests(unittest.IsolatedAsyncioTestCase):
    async def test_crear_normaliza_codigo_y_guarda_timestamps(self):
        c = cliente(post_data=[{"codigo": "MEMO", "nombre": "Memorándum"}])
        res = await backend.crear_tipo_documento(TIPO, _admin="ADMIN", client=c)
        payload = c.post.await_args.kwargs["json"]
        self.assertEqual(res.codigo, "MEMO")
        self.assertEqual(payload["codigo"], "MEMO")
        self.assertIn("creado_en", payload)
        self.assertIn("actualizado_en", payload)

    async def test_crear_rechaza_duplicado(self):
        c = cliente(get_data=[{"codigo": "MEMO"}])
        with self.assertRaises(HTTPException) as error:
            await backend.crear_tipo_documento(TIPO, _admin="ADMIN", client=c)
        self.assertEqual(error.exception.status_code, 409)
        c.post.assert_not_awaited()

    async def test_actualizar_no_cambia_la_pk(self):
        c = cliente(patch_data=[{"codigo": "MEMO", "nombre": "Memorándum"}])
        await backend.actualizar_tipo_documento("MEMO", TIPO, _admin="ADMIN", client=c)
        payload = c.patch.await_args.kwargs["json"]
        self.assertNotIn("codigo", payload)
        self.assertIn("actualizado_en", payload)

    async def test_eliminar_es_logico_y_no_hace_delete(self):
        c = cliente(patch_data=[{"codigo": "MEMO"}])
        res = await backend.eliminar_tipo_documento("MEMO", _admin="ADMIN", client=c)
        payload = c.patch.await_args.kwargs["json"]
        self.assertIs(payload["activo"], False)
        self.assertIn("actualizado_en", payload)
        c.delete.assert_not_called()
        self.assertIn("eliminado", res["message"])

    async def test_eliminar_inexistente_da_404(self):
        c = cliente(patch_data=[])
        with self.assertRaises(HTTPException) as error:
            await backend.eliminar_tipo_documento("NOEXISTE", _admin="ADMIN", client=c)
        self.assertEqual(error.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()