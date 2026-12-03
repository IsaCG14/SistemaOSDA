"""Alta de usuarios: duplicados y rollback de Auth."""
import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import HTTPException

import app.main as backend


class FakeResp:
    def __init__(self, status_code=200, data=None, text=""):
        self.status_code = status_code
        self._data = data if data is not None else {}
        self.text = text or str(self._data)

    def json(self):
        return self._data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}: {self.text}")


class FakeAdminClient:
    def __init__(self, post_resp=None, delete_ok=True):
        self.post_resp = post_resp or FakeResp(200, {"id": "nuevo-id"})
        self.deleted = []
        self.delete_ok = delete_ok

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    async def post(self, url, json=None, headers=None):
        return self.post_resp

    async def put(self, url, json=None):
        return FakeResp(200)

    async def delete(self, url):
        self.deleted.append(url)
        return FakeResp(200 if self.delete_ok else 500)


USUARIO = backend.UsuarioCreate(
    nombre="Nuevo", email="nuevo@corpocentro.gob.ve", password="clave",
    cargo="Analista", oficina_sigla="OTIC", telegram_user_id=12345,
    username="nuevo", role="SECRETARIO", activa=True,
)


class UsuariosDuplicadosTests(unittest.IsolatedAsyncioTestCase):
    async def test_validador_detecta_cada_campo(self):
        c = MagicMock()
        c.get = AsyncMock(return_value=FakeResp(200, [{"id": "otro"}]))
        self.assertIn("email", await backend._validar_duplicado_usuario(c, email="x@y.z"))
        self.assertIn("username", await backend._validar_duplicado_usuario(c, username="dup"))
        self.assertIn("telegram", await backend._validar_duplicado_usuario(c, telegram_user_id=1))

    async def test_validador_ignora_el_mismo_usuario(self):
        c = MagicMock()
        c.get = AsyncMock(return_value=FakeResp(200, [{"id": "mismo-id"}]))
        self.assertIsNone(
            await backend._validar_duplicado_usuario(
                c, email="x@y.z", excluir_id="mismo-id"
            )
        )

    async def test_crear_duplicado_da_409_sin_tocar_auth(self):
        c = MagicMock()
        c.get = AsyncMock(return_value=FakeResp(200, [{"id": "otro"}]))
        admin = backend.AuthenticatedUser(role="ADMIN")
        with patch.object(backend.httpx, "AsyncClient") as cliente:
            with self.assertRaises(HTTPException) as error:
                await backend.crear_usuario(
                    USUARIO, request=SimpleNamespace(headers={}),
                    current_user=admin, client=c,
                )
        self.assertEqual(error.exception.status_code, 409)
        cliente.assert_not_called()

    async def test_fallo_personas_hace_rollback_en_auth(self):
        c = MagicMock()
        c.get = AsyncMock(return_value=FakeResp(200, []))
        auth_client = FakeAdminClient(FakeResp(200, {"id": "nuevo-id"}))
        persona_client = FakeAdminClient(FakeResp(500, {}, "error BD"))
        rollback_client = FakeAdminClient()
        admin = backend.AuthenticatedUser(role="ADMIN")

        with patch.object(backend.httpx, "AsyncClient", side_effect=[
            auth_client, persona_client, rollback_client,
        ]):
            with self.assertRaises(Exception):
                await backend.crear_usuario(
                    USUARIO, request=SimpleNamespace(headers={}),
                    current_user=admin, client=c,
                )
        self.assertTrue(
            any("nuevo-id" in url for url in rollback_client.deleted),
            "debe borrar el usuario de Auth creado",
        )


if __name__ == "__main__":
    unittest.main()
