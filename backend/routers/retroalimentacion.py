from datetime import date
from uuid import uuid4
from typing import Optional
from pydantic import Field
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from config import API_PREFIX
from storage import JsonStore, get_store
from metodologia import etiqueta
router = APIRouter(prefix=API_PREFIX, tags=[etiqueta(4)])
class ExcelRespuesta(BaseModel):
    referencia: str
    nombre: str = Field(max_length=255)
    campos: dict[str, str]

class Retroalimentacion(BaseModel):
    decision: str
    ajuste: Literal['FUENTE','INDICADOR','RETORNO_FASE_1','SIN_AJUSTE']
    detalle: str
    referencia: Optional[str] = None
    excel: Optional[ExcelRespuesta] = None
@router.post('/{territorio}/escenarios/{escenario_id}/retroalimentacion', status_code=201)
def guardar(territorio: str, escenario_id: str, cuerpo: Retroalimentacion, store: JsonStore = Depends(get_store)):
    if escenario_id not in (store.leer(territorio,'diseno') or {}).get('escenarios',{}):
        raise HTTPException(404,'Escenario no encontrado')
    if not cuerpo.decision.strip() or not cuerpo.detalle.strip():
        raise HTTPException(400,'Complete decisión y detalle')
    if cuerpo.referencia:
        registros = [r for clave in ('alertas', 'resultados') for r in (store.leer(territorio, clave) or {}).get('items', [])]
        if not any(r.get('id') == cuerpo.referencia and r.get('escenarioId') == escenario_id for r in registros):
            raise HTTPException(400, 'El resultado no pertenece al escenario seleccionado')
    if cuerpo.excel:
        if not cuerpo.referencia or cuerpo.excel.referencia != cuerpo.referencia:
            raise HTTPException(400, 'Referencia del Excel incompatible')
        permitidos = set('B5 B6 D6 B7 D7 B14 B15 B16 B17 B18 B19 B20 B21 B33 B34 B35 B36 B37 B38 B39 B40 B41 B42 B43 B47 B48 B49 B50 B51 B52 B53 B54 B57 D57 B58 D58 B59 D59'.split())
        requeridos = set('B5 B6 D6 B7 D7 B14 B15 B16 B17 B19 B20 B21 B33 B34 B35 B36 B37 B38 B40 B41 B47 B48 B54'.split())
        campos = cuerpo.excel.campos
        if set(campos) - permitidos or any(len(v) > 10000 for v in campos.values()):
            raise HTTPException(400, 'Campos del formato no válidos')
        if any(not campos.get(c, '').strip() for c in requeridos):
            raise HTTPException(400, 'Complete los campos obligatorios del Excel')
    registro = dict(cuerpo.model_dump(), id=uuid4().hex, escenarioId=escenario_id, fecha=date.today().isoformat(), estado='PENDIENTE_REVISION')
    store.modificar(territorio,'retroalimentacion',lambda d: {'items':d.get('items',[])+[registro]},crear=dict)
    return registro
