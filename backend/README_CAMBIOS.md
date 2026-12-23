# Backend de vigilancia - mejora de busqueda

Reemplazar la carpeta backend tras guardar una copia de data/runtime. Mantener el frontend corregido. Desde backend ejecutar `pip install -r requirements.txt` y `uvicorn main:app --reload --port 8000` con la misma configuracion CORS que se usaba antes.

- Catalogo inicial editable: data/seed/fuentes_autorizadas.json. Derivado de los dominios existentes, pendiente de aprobacion institucional. No es una lista entregada por el otro proyecto.
- Se recupera la busqueda restringida por sitios (SearXNG si esta disponible, fallback DuckDuckGo HTML) y se conserva la busqueda directa. No se requiere contratar API nueva. Los servicios externos pueden fallar o limitar consultas.
- Se controla el dominio y la ruta de fuentes oficiales. Fuentes abiertas y cientificas no registradas quedan como candidatas de revision manual. No se verifica el contenido completo ni se certifica la evidencia.
- Consultas y candidatos registrados en data/runtime/consultas; no se incorporan automaticamente a captacion. Identificadores Q y DOC disponibles en la respuesta del backend. El frontend actual no muestra estos campos adicionales.
- Endpoints adicionales GET /api/vigilancia/evidencias/fuentes y GET /api/vigilancia/evidencias/consultas/{consulta_id}. Se conserva GET /api/vigilancia/buscar y su contrato anterior.
- No se modifica el agente IA, extraccion documental, clasificacion de escenarios ni persistencia de las otras fases.
- Prueba local: abrir /docs, ejecutar /api/vigilancia/diagnostico-fuentes y luego buscar desde Angular. Revisar avisos, errores_fuentes e items en la respuesta de /buscar. El registro de consultas es local, sin autenticacion adicional: no exponer a internet en esta version.

## Version 1.3
- Crossref y CEPAL: eliminado parametro consulta_id fuera de alcance.
- Catalogo dirigido: nivel internacional correcto; conectores base conservados; grupos de dominios y consulta alternativa.
- OMS: URL candidata nueva y fallback por dominio; GDELT: pausa tras 429 sin reintento inmediato; Google News y RSS siguen disponibles.
- Logging rotativo en data/runtime/vigilancia.log; cabeceras basicas y CORS local. No incluye autenticacion institucional ni PostgreSQL/MCP.
- Instalar requirements.txt y ejecutar uvicorn main:app --reload --port 8000. Conservar runtime local. GDELT_ACTIVO=0 permite desactivar GDELT.
- Verificacion: compilacion Python; no se verificaron conexiones externas ni suite completa (feedparser ausente).

## v1.4
- Variantes de consulta para fuentes abiertas y exploracion temprana, con caso respiratorio HP2.
- Google News por dominios de prensa y centros especializados; enlaces intermediarios requieren revision manual.
- Diagnostico por conector: recuperados, descartes por fecha, pertinencia, procedencia, duplicados y presentados.
- Se conserva el filtro tematico y la compatibilidad Angular. Un candidato temprano no equivale a una señal confirmada.
- Sin cambios de base de datos, IA ni MCP. No se verificaron conexiones externas.
- Conservar data/runtime de la instalacion local al actualizar.

## v1.5 - Fuentes oficiales
- Corrige niveles internacionales del catalogo y agrega gob.pe como dominio general.
- Indice Google News restringido a publicadores institucionales, con enlace intermediario marcado REVISION_MANUAL. No equivale a verificar el documento original.
- Pertinencia oficial alta/media/baja; se excluye baja. Diagnostico de titulos descartados a nivel DEBUG.
- Conserva conectores no oficiales y frontend. Consultas por contexto, no por ID de HP2.
- Pruebas locales de procedencia y pertinencia; sin consultas reales. La prueba heredada test_hp1 presenta una discrepancia de datos seed no modificados.
