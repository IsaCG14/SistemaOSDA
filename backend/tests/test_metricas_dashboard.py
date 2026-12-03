"""Metricas del dashboard: filtros manuales se combinan con visibilidad."""
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import Response

import app.main as backend


def documento(oficina_origen="OTIC", tipo="MEMO", estado="RECIBIDO"):
    return {
        "id": "doc-id", "estado": estado, "fecha_documento": "2026-11-01",
        "oficina_origen_sigla": oficina_origen, "tipo_doc_codigo": tipo,
        "eliminado_en": None,
    }


class MetricasFiltrosTests(unittest.IsolatedAsyncioTestCase):
    async def _ejecutar(self, user_info, **filtros):
        llamadas = []

        async def fake_get(ruta, params=None, **_):
            llamadas.append(list(params or []))
            respuesta = MagicMock()
            respuesta.raise_for_status = MagicMock()
            respuesta.json.return_value = [documento()]
            return respuesta

        cliente = MagicMock()
        cliente.get = fake_get

        resultado = await backend.get_metricas(
            request=SimpleNamespace(headers={}),
            user_info=user_info,
            client=cliente,
            **filtros,
        )

        return resultado, llamadas

    async def test_secretario_aplica_visibilidad_y_oficina_manual(self):
        resultado, llamadas = await self._ejecutar(("OTIC", "SECRETARIO"), oficina_origen="OTIC")
        params = llamadas[0]
        self.assertIn(("oficina_origen_sigla", "eq.OTIC"), params)
        self.assertFalse(any(k == "or" for k, _ in params))
        self.assertEqual(resultado["total"], 1)

    async def test_admin_no_recibe_filtro_de_visibilidad(self):
        _resultado, llamadas = await self._ejecutar((None, "ADMIN"), oficina_origen="OTIC")
        params = llamadas[0]
        self.assertNotIn(
            ("or", "(oficina_origen_sigla.eq.OTIC,oficina_destino_sigla.eq.OTIC)"),
            params,
        )
        self.assertIn(("oficina_origen_sigla", "eq.OTIC"), params)

    async def test_secretario_sin_filtro_manual_solo_visibilidad(self):
        _resultado, llamadas = await self._ejecutar(("OTIC", "SECRETARIO"))
        params = llamadas[0]
        self.assertIn(("oficina_origen_sigla", "eq.OTIC"), params)
        self.assertFalse(any(k == "or" for k, _ in params))

    async def test_este_mes_mantiene_ambas_condiciones(self):
        _resultado, llamadas = await self._ejecutar(("OTIC", "SECRETARIO"), oficina_origen="OTIC")
        params_mes = llamadas[1]
        self.assertIn(("oficina_origen_sigla", "eq.OTIC"), params_mes)
        self.assertFalse(any(k == "or" for k, _ in params_mes))

    async def test_admin_con_oficina_no_aplica_visibilidad(self):
        """Bug: un ADMIN con oficina_sigla no debe llevar filtro de visibilidad."""
        _resultado, llamadas = await self._ejecutar(("OTIC", "ADMIN"), tipo_documento="MEMO")
        params = llamadas[0]
        self.assertNotIn(
            ("or", "(oficina_origen_sigla.eq.OTIC,oficina_destino_sigla.eq.OTIC)"),
            params,
        )
        self.assertIn(("tipo_doc_codigo", "eq.MEMO"), params)

        params_mes = llamadas[1]
        self.assertNotIn(
            ("or", "(oficina_origen_sigla.eq.OTIC,oficina_destino_sigla.eq.OTIC)"),
            params_mes,
        )


    async def test_metricas_con_filtro_de_destino(self):
        _resultado, llamadas = await self._ejecutar(("OTIC", "SECRETARIO"), oficina_destino="OGH")
        self.assertIn(("oficina_destino_sigla", "eq.OGH"), llamadas[0])
        self.assertIn(("oficina_destino_sigla", "eq.OGH"), llamadas[1])

    async def test_pendientes_secretario_filtra_por_su_oficina(self):
        cliente = MagicMock()
        respuesta = MagicMock(status_code=200)
        respuesta.json.return_value = []
        cliente.get = AsyncMock(return_value=respuesta)

        await backend.get_pendientes(
            request=SimpleNamespace(headers={}),
            user_info=("OTIC", "SECRETARIO"),
            client=cliente,
        )
        params = cliente.get.await_args.kwargs["params"]
        self.assertEqual(params["oficina_origen_sigla"], "eq.OTIC")


if __name__ == "__main__":
    unittest.main()