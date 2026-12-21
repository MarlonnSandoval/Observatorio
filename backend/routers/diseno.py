"""Fase 1: diseño de vigilancia (por ahora solo lectura; los datos salen del seed)."""
from fastapi import APIRouter, Depends, HTTPException

from metodologia import etiqueta
from config import API_PREFIX
from schemas import DisenoTerritorio
from storage import JsonStore, get_store

router = APIRouter(prefix=API_PREFIX, tags=[etiqueta(1)])


@router.get("/{territorio}/diseno", response_model=DisenoTerritorio, response_model_exclude_none=True)
def obtener_diseno(territorio: str, store: JsonStore = Depends(get_store)):
    datos = store.leer(territorio, "diseno")
    if datos is None:
        raise HTTPException(404, f"{territorio} no tiene diseño de vigilancia")
    return datos
