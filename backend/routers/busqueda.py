"""Búsqueda en fuentes externas. Los conectores están en services/busqueda.py."""
from datetime import date
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Query

from config import API_PREFIX, VERSION
from services import busqueda as servicio

router = APIRouter(prefix=API_PREFIX, tags=["Fase 2 · búsqueda"])


@router.get("/salud")
async def salud():
    # No comprueba servicios externos ni revela credenciales.
    return {"estado": "ok", "version": VERSION, "openalex_clave_configurada": bool(servicio.OPENALEX_API_KEY)}


@router.get("/fuentes")
async def listar_fuentes():
    return servicio.listar_fuentes()


@router.get("/buscar")
async def buscar(
    q: str = Query(..., min_length=3, max_length=300),
    niveles: Optional[List[str]] = Query(default=None),
    limite_por_fuente: int = Query(default=10, ge=1, le=50),
    desde: Optional[date] = Query(default=None),
    hasta: Optional[date] = Query(default=None),
    hecho_id: Optional[str] = Query(default=None, max_length=100),
    incluir_fecha_deteccion: bool = Query(default=False),
):
    try:
        return await servicio.ejecutar_busqueda(
            q, niveles, limite_por_fuente, desde, hasta, hecho_id, incluir_fecha_deteccion
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc))
