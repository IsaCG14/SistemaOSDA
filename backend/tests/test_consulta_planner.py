"""El planner de /consulta solo produce planes validados y acotados."""
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import HTTPException

from app.core.config import settings
from app.services import consulta_planner as planner

OFICINAS = [
    {"sigla": "OTIC", "nombre": "Oficina de Tecnología de Información y Comunicación", "activa": True},
    {"sigla": "OGH", "nombre": "Oficina de Gestión Humana", "activa": True},
    {"sigla": "OLD", "nombre": "Oficina Inactiva", "activa": False},
]

PLAN_VALIDO = {
    "en_ambito": True,
    "intencion": "ultimo",
    "filtros": {
        "tipo_documento": "memo", "estado": None,
        "oficina": None, "oficina_origen": None, "oficina_destino": None,
        "fecha_desde": "2026-01-01", "fecha_hasta": "2026-01-31",
        "search": None,
    },
    "orden": "fecha_documento.desc",
    "limite": 1,
    "explicacion": "Último MEMO por fecha de documento",
}


class ConsultaPlannerTests(unittest.IsolatedAsyncioTestCase):
    def test_valida_plan_y_convierte_alias(self):
        plan = planner.validar_plan(PLAN_VALIDO, OFICINAS)
        self.assertTrue(plan["en_ambito"])
        self.assertEqual(plan["intencion"], "ultimo")
        self.assertEqual(plan["filtros"]["tipo_documento"], "MEMO")
        self.assertEqual(plan["filtros"]["fecha_desde"], "2026-01-01")
        self.assertEqual(plan["limite"], 1)

    def test_descarta_valores_fuera_de_catalogo(self):
        crudo = {
            "en_ambito": True,
            "intencion": "borrar_todo",
            "filtros": {
                "tipo_documento": "BOGUS", "estado": "en tramite",
                "oficina": "Oficina Inactiva", "oficina_origen": "Tecnologia",
                "fecha_desde": "no-es-fecha", "search": "a,b(c)",
            },
            "orden": "DROP TABLE documentos",
            "limite": 999,
        }
        plan = planner.validar_plan(crudo, OFICINAS)
        self.assertEqual(plan["intencion"], "listar")
        self.assertNotIn("tipo_documento", plan["filtros"])
        self.assertEqual(plan["filtros"]["estado"], "EN_TRAMITE")
        self.assertNotIn("oficina", plan["filtros"])
        self.assertEqual(plan["filtros"]["oficina_origen"], "OTIC")
        self.assertNotIn("fecha_desde", plan["filtros"])
        self.assertEqual(plan["filtros"]["search"], "a b c")
        self.assertEqual(plan["orden"], "fecha_documento.desc")
        self.assertEqual(plan["limite"], 50)

    def test_consulta_fuera_de_ambito_no_genera_filtros(self):
        plan = planner.validar_plan(
            {"en_ambito": False, "explicacion": "No es documental", "filtros": {"search": "clima"}},
            OFICINAS,
        )
        self.assertFalse(plan["en_ambito"])
        self.assertEqual(plan["filtros"], {})

    def test_extrae_json_de_bloque_de_codigo(self):
        objeto = planner._extraer_json('```json\n{"en_ambito": true}\n```')
        self.assertTrue(objeto["en_ambito"])

    async def test_fallback_a_ollama_cuando_nvidia_falla(self):
        with (
            patch.object(settings, "NVIDIA_API_KEY", "clave-de-prueba"),
            patch.object(planner, "_plan_nvidia", new=AsyncMock(side_effect=RuntimeError("sin red"))),
            patch.object(planner, "_plan_ollama", new=AsyncMock(return_value=PLAN_VALIDO)) as ollama,
        ):
            plan = await planner.planificar_consulta("¿cuál es el último memo registrado?", OFICINAS)
        self.assertEqual(plan["proveedor"], "ollama")
        self.assertEqual(plan["filtros"]["tipo_documento"], "MEMO")
        ollama.assert_awaited_once()

    async def test_endpoint_devuelve_503_si_no_hay_ia(self):
        import app.main as backend

        client = MagicMock()
        respuesta = MagicMock(status_code=200)
        respuesta.json.return_value = OFICINAS
        client.get = AsyncMock(return_value=respuesta)

        with patch.object(
            planner, "planificar_consulta",
            new=AsyncMock(side_effect=planner.PlannerError("sin proveedores")),
        ):
            with self.assertRaises(HTTPException) as error:
                await backend.planificar_consulta_endpoint(
                    backend.ConsultaPlanRequest(pregunta="hola"),
                    _user=SimpleNamespace(role="BOT"),
                    client=client,
                )
        self.assertEqual(error.exception.status_code, 503)
    def test_para_ogh_es_destino_no_filtro_or(self):
        crudo = {
            "en_ambito": True, "intencion": "conteo",
            "filtros": {"tipo_documento": "MEMO", "oficina": "OGH"},
            "explicacion": "dirigidos a OGH",
        }
        plan = planner.validar_plan(crudo, OFICINAS, "cuantos memos hay para ogh")
        self.assertEqual(plan["filtros"]["oficina_destino"], "OGH")
        self.assertNotIn("oficina", plan["filtros"])

    def test_en_ogh_es_origen(self):
        crudo = {
            "en_ambito": True, "intencion": "conteo",
            "filtros": {"tipo_documento": "MEMO", "oficina": "OGH"},
        }
        plan = planner.validar_plan(crudo, OFICINAS, "cuantos memos hay en ogh")
        self.assertEqual(plan["filtros"]["oficina_origen"], "OGH")
        self.assertNotIn("oficina", plan["filtros"])

    def test_direccion_explicita_erronea_tambien_se_corregira(self):
        crudo = {
            "en_ambito": True, "intencion": "conteo",
            "filtros": {"oficina_origen": "OGH"},
        }
        plan = planner.validar_plan(crudo, OFICINAS, "memos para la Oficina de Gestión Humana")
        self.assertEqual(plan["filtros"]["oficina_destino"], "OGH")
        self.assertNotIn("oficina_origen", plan["filtros"])

    async def test_planificacion_completa_para_ogh_termina_en_destino(self):
        crudo = {
            "en_ambito": True, "intencion": "conteo",
            "filtros": {"tipo_documento": "MEMO", "oficina": "OGH"},
            "explicacion": "dirigidos a OGH",
        }
        with (
            patch.object(settings, "NVIDIA_API_KEY", "clave-de-prueba"),
            patch.object(planner, "_plan_nvidia", new=AsyncMock(return_value=crudo)),
        ):
            plan = await planner.planificar_consulta("cuantos memos hay para ogh", OFICINAS)
        self.assertEqual(plan["filtros"], {"tipo_documento": "MEMO", "oficina_destino": "OGH"})
    def test_numeros_de_correlativo_se_guardan_y_normalizan(self):
        crudo = {
            "en_ambito": True, "intencion": "buscar",
            "filtros": {"tipo_documento": "INFORME", "oficina_origen": "OTIC", "search": None},
            "numeros_correlativo": ["31", "9", "031"],
        }
        plan = planner.validar_plan(crudo, OFICINAS)
        self.assertEqual(plan["numeros_correlativo"], ["031", "009"])

    def test_varios_numeros_en_search_se_separan(self):
        crudo = {
            "en_ambito": True, "intencion": "buscar",
            "filtros": {"tipo_documento": "INFORME", "search": "031 y 009"},
        }
        plan = planner.validar_plan(crudo, OFICINAS)
        self.assertEqual(plan["numeros_correlativo"], ["031", "009"])
        self.assertNotIn("search", plan["filtros"])

    def test_search_con_texto_no_se_confunde_con_numeros(self):
        plan = planner.validar_plan(
            {"en_ambito": True, "filtros": {"search": "presupuesto 2026"}}, OFICINAS
        )
        self.assertEqual(plan["numeros_correlativo"], [])
        self.assertEqual(plan["filtros"]["search"], "presupuesto 2026")

    async def test_endpoint_numero_correlativo_ancla_al_final(self):
        import app.main as backend
        from fastapi import Response

        respuesta = MagicMock(status_code=200, headers={"content-range": "0-0/1"})
        respuesta.json.return_value = []
        client = MagicMock()
        client.get = AsyncMock(return_value=respuesta)

        await backend.list_documentos(
            request=SimpleNamespace(headers={}),
            response=Response(),
            numero_correlativo="031",
            user_info=(None, "ADMIN"),
            client=client,
        )
        params = client.get.await_args.kwargs["params"]
        self.assertIn(("correlativo", "ilike.*-031"), params)


if __name__ == "__main__":
    unittest.main()
