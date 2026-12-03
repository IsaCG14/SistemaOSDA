"""Borrado logico por defecto y permanente solo con permanent=true."""
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import HTTPException

import app.main as backend


class FakeResponse:
    def __init__(self, data, status_code=200, text=""):
        self._data = data
        self.status_code = status_code
        self.text = text

    def json(self):
        return self._data

    def raise_for_status(self):
        return None


def cliente(get_data=None, delete_data=None, patch_data=None, delete_status=200, delete_text=""):
    c = MagicMock()
    c.get = AsyncMock(return_value=FakeResponse(get_data if get_data is not None else []))
    c.delete = AsyncMock(return_value=FakeResponse(
        delete_data or [], status_code=delete_status, text=delete_text
    ))
    c.patch = AsyncMock(return_value=FakeResponse(patch_data or []))
    c.post = AsyncMock(return_value=FakeResponse([]))
    return c


class PermanentDeleteTests(unittest.IsolatedAsyncioTestCase):
    async def test_documento_permanente_hace_delete_fisico(self):
        c = cliente(get_data=[{"id": "d1", "oficina_origen_sigla": "OTIC"}], delete_data=[{"id": "d1"}])
        with patch.object(backend, "graphify_client", None):
            res = await backend.delete_documento(
                "d1", request=SimpleNamespace(headers={}), permanent=True,
                user_info=(None, "ADMIN"), client=c,
            )
        self.assertIn("permanentemente", res["message"])
        c.delete.assert_awaited_once()
        c.patch.assert_not_awaited()

    async def test_documento_normal_sigue_siendo_soft(self):
        c = cliente(get_data=[{"id": "d1"}], patch_data=[{"id": "d1"}])
        with patch.object(backend, "graphify_client", None):
            await backend.delete_documento(
                "d1", request=SimpleNamespace(headers={}), user_info=(None, "ADMIN"), client=c,
            )
        self.assertIn("eliminado_en", c.patch.await_args.kwargs["json"])
        c.delete.assert_not_awaited()

    async def test_documento_permanente_requiere_admin(self):
        c = cliente()
        with self.assertRaises(HTTPException) as error:
            await backend.delete_documento(
                "d1", request=SimpleNamespace(headers={}), permanent=True,
                user_info=("OTIC", "SECRETARIO"), client=c,
            )
        self.assertEqual(error.exception.status_code, 403)
        c.delete.assert_not_awaited()

    async def test_tipo_permanente_conflicto_da_409(self):
        c = cliente(delete_status=409, delete_text="violates foreign key constraint")
        with self.assertRaises(HTTPException) as error:
            await backend.eliminar_tipo_documento("MEMO", permanent=True, _admin="ADMIN", client=c)
        self.assertEqual(error.exception.status_code, 409)
        self.assertIn("documentos", error.exception.detail)

    async def test_oficina_normal_desactiva(self):
        c = cliente(patch_data=[{"sigla": "OTIC"}])
        res = await backend.eliminar_oficina("OTIC", _admin="ADMIN", client=c)
        payload = c.patch.await_args.kwargs["json"]
        self.assertIs(payload["activa"], False)
        self.assertIn("actualizada_en", payload)
        c.delete.assert_not_awaited()
        self.assertIn("eliminada", res["message"])

    async def test_crear_documento_duplicado_activo_da_409(self):
        doc = backend.DocumentoCreate(
            correlativo="OTIC-MEMO-200", tipo_doc_codigo="MEMO",
            oficina_origen_sigla="OTIC", oficina_destino_sigla="OGH",
            fecha_documento="2026-01-01",
        )
        user = backend.AuthenticatedUser(role="ADMIN")
        c = cliente(get_data=[{"id": "otro"}])
        with self.assertRaises(HTTPException) as error:
            await backend.create_documento(doc, request=SimpleNamespace(headers={}), user=user, client=c)
        self.assertEqual(error.exception.status_code, 409)
        c.post.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()