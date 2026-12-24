"""Fase 3: persistencia y validacion tecnica de valoraciones y alertas."""
from datetime import date
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException
from metodologia import etiqueta
from config import API_PREFIX
from schemas import ValoracionHecho, AlertaVigilancia
from storage import JsonStore, get_store
from routers.captacion import _exigir_hecho

router = APIRouter(prefix=API_PREFIX, tags=[etiqueta(3)])

def evidencias(store, territorio, hecho_id):
    return {e['id']: e for e in (store.leer(territorio, 'captacion') or {}).get('evidencias', []) if e['hechoId'] == hecho_id}

def evaluar(v, ev):
    return bool(v['estado'] != 'PENDIENTE' and v['justificacion'].strip() and v['actualizacion'].strip() and (not v['ruptura'] or v['estado'] == 'ROJO') and any(i in ev and ev[i].get('confianza', 'POR_DEFINIR') != 'POR_DEFINIR' for i in v['evidenciaIds']))

@router.get('/{territorio}/valoraciones', response_model=dict[str, ValoracionHecho])
def obtener(territorio: str, store: JsonStore = Depends(get_store)):
    datos = store.leer(territorio, 'valoraciones') or {}
    for hid, v in datos.items():
        ev = evidencias(store, territorio, hid)
        v['desactualizada'] = sorted(ev) != v.get('_evidencias_al_guardar', [])
        v['completa'] = not v['desactualizada'] and evaluar(v, ev)
    return datos

@router.put('/{territorio}/valoraciones/{hecho_id}', response_model=ValoracionHecho)
def guardar(territorio: str, hecho_id: str, cuerpo: ValoracionHecho, store: JsonStore = Depends(get_store)):
    _exigir_hecho(store, territorio, hecho_id)
    ev = evidencias(store, territorio, hecho_id)
    v = cuerpo.model_dump()
    if set(v['evidenciaIds']) - set(ev):
        raise HTTPException(422, 'Hay evidencias que no pertenecen al hecho precursor')
    v['desactualizada'] = False
    v['completa'] = evaluar(v, ev)
    v['_evidencias_al_guardar'] = sorted(ev)
    store.modificar(territorio, 'valoraciones', lambda d: {**d, hecho_id: v}, crear=dict)
    return v

def calcular_indicadores(hs, vs):
    puntos = {'VERDE': 0, 'AMARILLO': 1, 'NARANJA': 2, 'ROJO': 3}
    estados = [vs[h]['estado'] for h in hs if h in vs and vs[h].get('completa') and vs[h]['estado'] in puntos]
    total, valorados = len(hs), len(estados)
    activados = sum(puntos[e] > 0 for e in estados)
    return dict(total=total, valorados=valorados, activados=activados,
                cobertura=valorados / total if total else None,
                tasa_activacion=activados / valorados if valorados else None,
                intensidad=sum(puntos[e] for e in estados) / (3 * valorados) if valorados else None)


def registrar(territorio, escenario_id, cuerpo, store, emitir):
    d = store.leer(territorio, 'diseno') or {}
    escenario = d.get('escenarios', {}).get(escenario_id)
    if escenario is None:
        raise HTTPException(404, 'Escenario no encontrado')
    elementos = {e['elementoId'] for e in escenario['elementos']}
    hs = [h['id'] for h in d['hechos'] if h['elementoId'] in elementos]
    if cuerpo.hechoIds is not None:
        if not cuerpo.hechoIds or not set(cuerpo.hechoIds).issubset(hs):
            raise HTTPException(422, "Selección de hechos inválida")
        hs = [h for h in hs if h in cuerpo.hechoIds]
    vs = obtener(territorio, store)
    completas = [vs[h] for h in hs if h in vs and vs[h]['completa']]
    if not completas or (emitir and cuerpo.nivel == 'PENDIENTE') or not cuerpo.corte.strip() or not cuerpo.interpretacion.strip():
        raise HTTPException(422, 'Completa una valoración sustentada y los campos de la alerta')
    if len(completas) != len(hs) and cuerpo.situacion != 'En vigilancia – evaluación parcial':
        raise HTTPException(422, 'La evaluación del escenario aún es parcial')
    registro = cuerpo.model_dump()
    registro.update(id=('al-' if emitir else 'res-')+uuid4().hex, fecha=date.today().isoformat())
    indicadores = calcular_indicadores(hs, vs)
    registro['indicadores'] = indicadores
    # Preserve the historical percentage scale of the flat snapshot field.
    snapshot = {**registro, 'tasa_activacion': 100 * indicadores['tasa_activacion'] if indicadores['tasa_activacion'] is not None else None, 'total': len(hs), 'valorados': len(completas), 'escenarioId': escenario_id, 'valoraciones': {h: vs[h] for h in hs if h in vs}}
    store.modificar(territorio, 'alertas' if emitir else 'resultados', lambda a: {'items': a.get('items', []) + [snapshot]}, crear=dict)
    return registro

@router.post('/{territorio}/escenarios/{escenario_id}/alertas', response_model=AlertaVigilancia, status_code=201)
def alerta(territorio: str, escenario_id: str, cuerpo: AlertaVigilancia, store: JsonStore = Depends(get_store)):
    return registrar(territorio, escenario_id, cuerpo, store, True)

@router.post('/{territorio}/escenarios/{escenario_id}/resultados', response_model=AlertaVigilancia, status_code=201)
def resultados(territorio: str, escenario_id: str, cuerpo: AlertaVigilancia, store: JsonStore = Depends(get_store)):
    return registrar(territorio, escenario_id, cuerpo, store, False)
