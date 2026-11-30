"""
Cliente async de la API del backend OSDA (SOLO LECTURA).

El bot consulta documentos a Postgres via el backend FastAPI, que ya
soporta: search (sin acentos), tipo_documento, estado, oficinas y
rangos de fecha. El grafo Neo4j queda solo para trazabilidad (/traza).
"""
import calendar
import os
import httpx
import logging
import re
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

BASE_URL = "http://osda-backend:8000/api/documentos"


def backend_headers() -> Dict[str, str]:
    """Credencial de servicio; nunca confundirla con la anon key de Supabase."""
    return {"X-OSDA-Service-Key": os.getenv("OSDA_BOT_SERVICE_KEY", "")}

TIPOS_VALIDOS = [
    "MEMO", "OFICIO", "CIRCULAR", "INFORME", "NOTA",
    "ACTA", "RESOLUCION", "SOLICITUD", "RECIBO", "OTRO",
]

ESTADOS_VALIDOS = [
    "RECIBIDO", "EN_TRAMITE", "RESPONDIDO", "ARCHIVADO",
    "DERIVADO", "RECHAZADO", "EXTRAVIADO",
]


async def consultar_documentos(
    search: Optional[str] = None,
    tipo_documento: Optional[str] = None,
    estado: Optional[str] = None,
    oficina_origen: Optional[str] = None,
    oficina_destino: Optional[str] = None,
    oficina: Optional[str] = None,
    fecha_desde: Optional[str] = None,
    fecha_hasta: Optional[str] = None,
    numero_correlativo: Optional[str] = None,
    limit: int = 10,
    offset: int = 0,
    order: Optional[str] = None,
    return_count: bool = False,
) -> List[Dict[str, Any]] | Tuple[List[Dict[str, Any]], int]:
    """Consultar documentos al backend. Devuelve lista de dicts (puede ser vacia).
    
    Si return_count=True, devuelve una tupla (documentos, total_count).
    """
    # El backend espera order_by/order_dir (no "order"). Mantener el parametro
    # publico "order" por compatibilidad con llamadas existentes del bot.
    order_by, order_dir = "fecha_documento", "desc"
    if order:
        partes = order.rsplit(".", 1)
        if (
            len(partes) == 2
            and partes[0] in ("fecha_documento", "correlativo", "fecha_recepcion", "creado_en")
            and partes[1].lower() in ("asc", "desc")
        ):
            order_by, order_dir = partes[0], partes[1].lower()
    params: Dict[str, Any] = {
        "limit": limit, "offset": offset,
        "order_by": order_by, "order_dir": order_dir,
    }
    if search:
        params["search"] = search
    if tipo_documento:
        params["tipo_doc_codigo"] = tipo_documento
    if estado:
        params["estado"] = estado
    if oficina_origen:
        params["oficina_origen_sigla"] = oficina_origen
    if oficina_destino:
        params["oficina_destino_sigla"] = oficina_destino
    if oficina:
        params["oficina"] = oficina
    if fecha_desde:
        params["fecha_desde"] = fecha_desde
    if fecha_hasta:
        params["fecha_hasta"] = fecha_hasta
    if numero_correlativo:
        params["numero_correlativo"] = numero_correlativo
    try:
        async with httpx.AsyncClient(timeout=15, trust_env=False) as client:
            resp = await client.get(BASE_URL, params=params, headers=backend_headers())
            resp.raise_for_status()
            docs = resp.json()
            if return_count:
                total = int(resp.headers.get("X-Total-Count", "0"))
                return docs, total
            return docs
    except Exception as e:
        logger.error(f"consultar_documentos_failed: {e}")
        raise


async def planificar_consulta(pregunta: str) -> Dict[str, Any]:
    """Pedir al backend un plan validado para una consulta en lenguaje natural.

    El backend usa NVIDIA y, si falla, Ollama. Si ninguno responde devuelve
    503 y el llamador decide si cae a las reglas basicas.
    """
    base_url = os.getenv("BACKEND_URL", "http://osda-backend:8000").rstrip("/")
    url = f"{base_url}/api/consultas/planificar"
    async with httpx.AsyncClient(timeout=50, trust_env=False) as client:
        resp = await client.post(
            url,
            json={"pregunta": pregunta},
            headers=backend_headers(),
        )
        resp.raise_for_status()
        return resp.json()


def parsear_fecha(texto: str) -> Optional[Tuple[str, str]]:
    """Parsear fechas en formato venezolano/ISO a un rango (desde, hasta).

    Acepta:
      DD/MM/AAAA o DD-MM-AAAA  -> ese dia exacto
      MM/AAAA  o MM-AAAA       -> todo el mes
      AAAA                       -> todo el anio

    Devuelve ("YYYY-MM-DD", "YYYY-MM-DD") o None si es invalido.
    """
    t = texto.strip()
    if not t:
        return None

    # DD/MM/AAAA o DD-MM-AAAA
    m = re.match(r"^(\d{1,2})[-/](\d{1,2})[-/](\d{4})$", t)
    if m:
        d, mes, a = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if not (1 <= mes <= 12 and 1 <= d <= 31):
            return None
        try:
            ultimo = calendar.monthrange(a, mes)[1]
        except Exception:
            return None
        if d > ultimo:
            return None
        return (f"{a:04d}-{mes:02d}-{d:02d}", f"{a:04d}-{mes:02d}-{d:02d}")

    # MM/AAAA o MM-AAAA
    m = re.match(r"^(\d{1,2})[-/](\d{4})$", t)
    if m:
        mes, a = int(m.group(1)), int(m.group(2))
        if not (1 <= mes <= 12):
            return None
        ultimo = calendar.monthrange(a, mes)[1]
        return (f"{a:04d}-{mes:02d}-01", f"{a:04d}-{mes:02d}-{ultimo:02d}")

    # AAAA
    m = re.match(r"^(\d{4})$", t)
    if m:
        a = int(m.group(1))
        return (f"{a}-01-01", f"{a}-12-31")

    return None


def extraer_tipo(args: List[str]) -> Tuple[Optional[str], List[str]]:
    """Si el ultimo argumento es un tipo valido, separarlo del resto.

    /fecha 08/2026 memos -> ("MEMO", ["08/2026"])
    Devuelve (None, args_intactos) si no hay tipo.
    """
    if args and args[-1].upper() in TIPOS_VALIDOS:
        return args[-1].upper(), args[:-1]
    return None, args


def extraer_secuencia_correlativo(correlativo: str) -> Optional[int]:
    """Extraer el número secuencial de un correlativo.
    
    Formatos soportados:
    - OTIC-2026-003 -> 3
    - OTIC-MEMO-2026-042 -> 42
    - OTIC-2026-0001 -> 1
    
    Returns:
        El número secuencial como int, o None si no coincide.
    """
    if not correlativo:
        return None
    # Buscar el último grupo de dígitos al final
    match = re.search(r'-(\d+)$', correlativo.strip().upper())
    if match:
        return int(match.group(1))
    return None


async def detectar_huecos_correlativo(
    oficina_sigla: str,
    tipo_documento: str,
    client: Optional[httpx.AsyncClient] = None
) -> Dict[str, Any]:
    """Detectar huecos en la numeración de correlativos.
    
    Args:
        oficina_sigla: Sigla de la oficina (ej: OTIC)
        tipo_documento: Tipo de documento (ej: MEMO)
        client: Cliente HTTP opcional (se crea uno si no se pasa)
    
    Returns:
        Dict con: 
        - total_registrados
        - max_secuencia
        - huecos: lista de números faltantes
        - correlativos_registrados: lista de correlativos encontrados
    """
    docs: List[Dict[str, Any]] = []
    offset = 0
    page_size = 200  # el backend limita 'limit' a 200
    while True:
        page = await consultar_documentos(
            tipo_documento=tipo_documento,
            oficina_origen=oficina_sigla,
            limit=page_size,
            offset=offset,
        )
        if isinstance(page, tuple):
            page = page[0]
        docs.extend(page)
        if len(page) < page_size:
            break
        offset += page_size
    
    # Handle both old and new return types
    if isinstance(docs, tuple):
        docs = docs[0]
    
    secuencias = []
    correlativos_encontrados = []
    
    for doc in docs:
        corr = doc.get("correlativo", "")
        seq = extraer_secuencia_correlativo(corr)
        if seq is not None:
            secuencias.append(seq)
            correlativos_encontrados.append(corr)
    
    if not secuencias:
        return {
            "oficina": oficina_sigla,
            "tipo": tipo_documento,
            "total_registrados": 0,
            "max_secuencia": 0,
            "huecos": [],
            "correlativos_registrados": []
        }
    
    max_seq = max(secuencias)
    secuencia_completa = set(range(1, max_seq + 1))
    secuencias_set = set(secuencias)
    huecos = sorted(secuencia_completa - secuencias_set)
    
    return {
        "oficina": oficina_sigla,
        "tipo": tipo_documento,
        "total_registrados": len(secuencias),
        "max_secuencia": max_seq,
        "huecos": huecos,
        "correlativos_registrados": sorted(correlativos_encontrados)
    }
