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
    async def _ejecutar(self, user_office, **filtros):
        llamadas = []

        async def fake_get(ruta, params=None, **_):
            llamadas.append(list(params or []))
            respuesta = MagicMock()
            respuesta.raise_for_status = MagicMock()
            respuesta.json.return_value = [documento()]
            return respuesta

        cliente = MagicMock()
        cliente.get = fake_get

        with patch.object(backend, "get_user_office", new=AsyncMock(return_value=user_office)):
            resultado = await backend.get_metricas(
                request=SimpleNamespace(headers={}),
                user_office=user_office,
                client=cliente,
                **filtros,
            )

        return resultado, llamadas

    async def test_secretario_aplica_visibilidad_y_oficina_manual(self):
        resultado, llamadas = await self._ejecutar("OTIC", oficina_origen="OTIC")
        params = llamadas[0]
        self.assertIn(
            ("or", "(oficina_origen_sigla.eq.OTIC,oficina_destino_sigla.eq.OTIC)"),
            params,
        )
        self.assertIn(("oficina_origen_sigla", "eq.OTIC"), params)
        self.assertEqual(resultado["total"], 1)

    async def test_admin_no_recibe_filtro_de_visibilidad(self):
        _resultado, llamadas = await self._ejecutar(None, oficina_origen="OTIC")
        params = llamadas[0]
        self.assertNotIn(
            ("or", "(oficina_origen_sigla.eq.OTIC,oficina_destino_sigla.eq.OTIC)"),
            params,
        )
        self.assertIn(("oficina_origen_sigla", "eq.OTIC"), params)

    async def test_secretario_sin_filtro_manual_solo_visibilidad(self):
        _resultado, llamadas = await self._ejecutar("OTIC")
        params = llamadas[0]
        self.assertIn(
            ("or", "(oficina_origen_sigla.eq.OTIC,oficina_destino_sigla.eq.OTIC)"),
            params,
        )
        self.assertNotIn(("oficina_origen_sigla", "eq.OTIC"), params)

    async def test_este_mes_mantiene_ambas_condiciones(self):
        _resultado, llamadas = await self._ejecutar("OTIC", oficina_origen="OTIC")
        params_mes = llamadas[1]
        self.assertIn(
            ("or", "(oficina_origen_sigla.eq.OTIC,oficina_destino_sigla.eq.OTIC)"),
            params_mes,
        )
        self.assertIn(("oficina_origen_sigla", "eq.OTIC"), params_mes)


if __name__ == "__main__":
    unittest.main()