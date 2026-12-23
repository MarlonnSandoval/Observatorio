"""Búsqueda en fuentes externas. Los conectores están en services/busqueda.py."""
from datetime import date
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Query, Depends

from metodologia import etiqueta
from config import API_PREFIX, VERSION
from storage import get_store, JsonStore
from services import busqueda as servicio

router = APIRouter(prefix=API_PREFIX, tags=[etiqueta(2)])


@router.get("/salud")
async def salud():
    # No comprueba servicios externos ni revela credenciales.
    return {"estado": "ok", "version": VERSION, "openalex_clave_configurada": bool(servicio.OPENALEX_API_KEY)}


@router.get("/fuentes")
async def listar_fuentes():
    return servicio.listar_fuentes()


@router.get("/buscar")
async def buscar(
    q: Optional[str] = Query(None, min_length=3, max_length=300),
    niveles: Optional[List[str]] = Query(default=None),
    limite_por_fuente: int = Query(default=10, ge=1, le=50),
    desde: Optional[date] = Query(default=None),
    hasta: Optional[date] = Query(default=None),
    hecho_id: Optional[str] = Query(default=None, max_length=100),
    incluir_fecha_deteccion: bool = Query(default=False),
    territorio: Optional[str] = None,
    estricto_fecha: Optional[bool] = None,
    store: JsonStore = Depends(get_store),
):
    try:
        ctx = None
        if hecho_id:
            if not territorio:
                raise ValueError("El territorio es obligatorio con hecho_id")
            from services.relevancia import contexto_hecho
            diseno = store.leer(territorio, "diseno") or {}
            ctx = contexto_hecho({**diseno, "territorio": territorio}, store.leer(territorio, "captacion") or {}, hecho_id)
        resultado = await servicio.ejecutar_busqueda(
            q, niveles, limite_por_fuente, desde, hasta, hecho_id, incluir_fecha_deteccion, ctx, estricto_fecha
        )
        # Registro independiente de la captacion: candidatos, no evidencias aprobadas.
        from services.registro_consultas import guardar
        guardar(resultado, territorio, hecho_id)
        return resultado
    except ValueError as exc:
        raise HTTPException(400, str(exc))

@router.post('/{territorio}/buscar-onp/{hecho_id}')
def buscar_onp(territorio: str, hecho_id: str, store: JsonStore = Depends(get_store)):
    from services.relevancia import contexto_hecho
    from services.repositorio_onp import buscar
    try:
        ctx = contexto_hecho({**(store.leer(territorio, 'diseno') or {}), 'territorio': territorio}, store.leer(territorio, 'captacion') or {}, hecho_id)
        items, avisos = buscar(ctx)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    def aplicar(cap):
        m = next((m for m in cap['material'] if m['hechoId']==hecho_id), None)
        if m is None:
            m = dict(hechoId=hecho_id, referenciasPlan=[], antecedentesOnp=[], resultadosExternos=[])
            cap['material'].append(m)
        ids = {x['id'] for x in m['antecedentesOnp']}
        m['antecedentesOnp'].extend(x for x in items if x['id'] not in ids)
        return cap
    if items:
        store.modificar(territorio, 'captacion', aplicar, crear=lambda: dict(material=[], perfiles=[], evidencias=[], senales=[]))
    return dict(items=items, avisos=avisos)


@router.get("/diagnostico-fuentes")
async def diagnostico_fuentes():
    from services.diagnostico_fuentes import diagnosticar
    return await diagnosticar()

@router.get('/evidencias/fuentes')
def fuentes_registradas():
    from services.evidencias import catalogo
    return catalogo()

@router.get('/evidencias/consultas/{consulta_id}')
def consulta_registrada(consulta_id: str):
    from services.registro_consultas import leer
    resultado = leer(consulta_id)
    if resultado is None:
        raise HTTPException(404, 'Consulta no encontrada')
    return resultado
