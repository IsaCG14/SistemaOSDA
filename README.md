# SistemaOSDA
Office Secretary Document Agent

## Consultas en lenguaje natural (`/consulta`)

El comando `/consulta <pregunta>` usa un planificador de IA en el backend para
decidir **cómo buscar** en PostgreSQL: intención (`ultimo`, `conteo`, `huecos`,
`buscar`, `listar`), filtros (tipo, estado, oficina, fechas, texto) y orden.
La IA **no genera SQL**: el backend valida todo contra catálogos cerrados y el
bot ejecuta la búsqueda de forma determinista.

```
/consulta cual es el ultimo memo registrado
/consulta cuantos oficios pendientes en OTIC
/consulta documentos de OGH este mes
/consulta busca presupuesto 2026
```

Si la pregunta no es documental, el bot lo indica. Si la IA no responde, entra
automáticamente el modo básico (reglas por palabras clave).

Proveedores: NVIDIA (`CONSULTA_IA_MODEL`, por defecto
`poolside/laguna-xs-2.1`) y como respaldo Ollama (`CONSULTA_IA_MODEL_OLLAMA`,
`gemma4:cloud`). El planner se expone en `POST /api/consultas/planificar`
(requiere JWT o la clave de servicio del bot).

