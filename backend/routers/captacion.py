"""Fase 2: captación (perfiles de búsqueda, evidencias y señales del horizonte)."""
import uuid

from fastapi import APIRouter, Depends, HTTPException

from metodologia import etiqueta
from config import API_PREFIX
from schemas import CapturaTerritorio, EvidenciaCaptada, GuardarPerfilIn, PerfilBusqueda, SenalHorizonte
from storage import JsonStore, get_store

router = APIRouter(prefix=API_PREFIX, tags=[etiqueta(2)])
SIN_NULOS = {"response_model_exclude_none": True}   # los opcionales ausentes no se envían como null


def _captacion_vacia() -> dict:
    return {"material": [], "perfiles": [], "evidencias": [], "senales": []}


def _nuevo_id(prefijo: str) -> str:
    return f"{prefijo}-{uuid.uuid4().hex[:10]}"


def _exigir_hecho(store: JsonStore, territorio: str, hecho_id: str) -> None:
    """El hecho precursor debe existir en el diseño del territorio."""
    diseno = store.leer(territorio, "diseno")
    if diseno is None:
        raise HTTPException(404, f"{territorio} no tiene diseño de vigilancia")
    if hecho_id not in {h["id"] for h in diseno["hechos"]}:
        raise HTTPException(422, f"El hecho precursor '{hecho_id}' no existe en el diseño de {territorio}")


# ---------------- Lectura ----------------
@router.get("/{territorio}/captacion", response_model=CapturaTerritorio, **SIN_NULOS)
def obtener_captacion(territorio: str, store: JsonStore = Depends(get_store)):
    datos = store.leer(territorio, "captacion")
    if datos is None:
        raise HTTPException(404, f"{territorio} no tiene captación registrada")
    return datos


# ---------------- Perfil de búsqueda ----------------
@router.put("/{territorio}/perfiles/{hecho_id}", response_model=PerfilBusqueda, **SIN_NULOS)
def guardar_perfil(territorio: str, hecho_id: str, cuerpo: GuardarPerfilIn,
                   store: JsonStore = Depends(get_store)):
    perfil = cuerpo.perfil
    if perfil.hechoId != hecho_id:
        raise HTTPException(400, "El hecho del perfil no coincide con el de la ruta")
    _exigir_hecho(store, territorio, hecho_id)
    perfil_d = perfil.model_dump(exclude_none=True)
    externos_d = [e.model_dump(exclude_none=True) for e in cuerpo.externos]

    def aplicar(cap: dict) -> dict:
        material = next((m for m in cap["material"] if m["hechoId"] == hecho_id), None)
        if material is None:
            material = {"hechoId": hecho_id, "referenciasPlan": [], "antecedentesOnp": [], "resultadosExternos": []}
            cap["material"].append(material)
        # Los resultados externos elegidos pasan a formar parte del material del hecho
        existentes = {r["id"] for r in material["resultadosExternos"]}
        material["resultadosExternos"].extend(r for r in externos_d if r["id"] not in existentes)

        # Todo lo que el perfil referencia debe existir en el material
        faltan = (
            {i for i in perfil_d["planIds"]} - {r["id"] for r in material["referenciasPlan"]}
            | {i for i in perfil_d["onpIds"]} - {a["id"] for a in material["antecedentesOnp"]}
            | {i for i in perfil_d["externosIds"]} - {r["id"] for r in material["resultadosExternos"]}
        )
        if faltan:
            raise HTTPException(422, f"El perfil referencia elementos que no existen en el material del hecho: {sorted(faltan)}")

        cap["perfiles"] = [p for p in cap["perfiles"] if p["hechoId"] != hecho_id] + [perfil_d]
        return cap

    store.modificar(territorio, "captacion", aplicar, crear=_captacion_vacia)
    return perfil_d


# ---------------- Evidencias ----------------
@router.post("/{territorio}/evidencias", status_code=201, response_model=EvidenciaCaptada, **SIN_NULOS)
def registrar_evidencia(territorio: str, evidencia: EvidenciaCaptada, store: JsonStore = Depends(get_store)):
    _exigir_hecho(store, territorio, evidencia.hechoId)
    registro = evidencia.model_dump(exclude_none=True)
    registro["id"] = registro["id"] or _nuevo_id("ev")
    if not all(registro[k].strip() for k in ("periodoReferencia", "hallazgo", "fuente")):
        raise HTTPException(400, "Complete periodo, hallazgo y fuente")
    if registro["fuente"].lower().startswith("onp (datos de prueba)"):
        raise HTTPException(400, "Un antecedente no es evidencia nueva")
    def clave(e):
        return tuple(str(e.get(k, "")).strip().casefold() for k in ("hechoId", "periodoReferencia", "fuente", "hallazgo", "valorIndicador"))

    def aplicar(cap: dict) -> dict:
        if any(e["id"] == registro["id"] or clave(e) == clave(registro) for e in cap["evidencias"]):
            raise HTTPException(409, f"Ya existe una evidencia con el id '{registro['id']}'")
        cap["evidencias"].append(registro)
        return cap

    store.modificar(territorio, "captacion", aplicar, crear=_captacion_vacia)
    return registro


def _invalidar_valoracion(store, territorio, hecho_id, eliminar=None):
    def aplicar(datos):
        v = datos.get(hecho_id)
        if v:
            v['desactualizada'] = True
            v['completa'] = False
            if eliminar:
                v['evidenciaIds'] = [i for i in v['evidenciaIds'] if i != eliminar]
        return datos
    store.modificar(territorio, 'valoraciones', aplicar, crear=dict)


@router.put('/{territorio}/evidencias/{evidencia_id}', response_model=EvidenciaCaptada, **SIN_NULOS)
def editar_evidencia(territorio: str, evidencia_id: str, evidencia: EvidenciaCaptada, store: JsonStore = Depends(get_store)):
    registro = evidencia.model_dump(exclude_none=True)
    if evidencia.id != evidencia_id or not all(registro[k].strip() for k in ('periodoReferencia', 'hallazgo', 'fuente')):
        raise HTTPException(400, 'Identificador o campos de evidencia inválidos')
    if registro['fuente'].lower().startswith('onp (datos de prueba)'):
        raise HTTPException(400, 'Un antecedente no es evidencia nueva')
    def aplicar(cap):
        for i, e in enumerate(cap['evidencias']):
            if e['id'] == evidencia_id:
                if e['hechoId'] != registro['hechoId']:
                    raise HTTPException(400, 'No se puede cambiar el hecho precursor')
                registro['fechaCaptacion'] = e['fechaCaptacion']
                campos = ('hechoId', 'periodoReferencia', 'fuente', 'hallazgo', 'valorIndicador')
                clave = lambda x: tuple(str(x.get(k) or '').strip().casefold() for k in campos)
                if any(o['id'] != evidencia_id and clave(o) == clave(registro) for o in cap['evidencias']):
                    raise HTTPException(409, 'Evidencia duplicada')
                cap['evidencias'][i] = registro
                return cap
        raise HTTPException(404, 'Evidencia no encontrada')
    store.modificar(territorio, 'captacion', aplicar)
    _invalidar_valoracion(store, territorio, evidencia.hechoId)
    return registro


@router.delete('/{territorio}/evidencias/{evidencia_id}')
def eliminar_evidencia(territorio: str, evidencia_id: str, store: JsonStore = Depends(get_store)):
    eliminado = {}
    def aplicar(cap):
        for e in cap['evidencias']:
            if e['id'] == evidencia_id:
                eliminado.update(e)
                cap['evidencias'] = [o for o in cap['evidencias'] if o['id'] != evidencia_id]
                return cap
        raise HTTPException(404, 'Evidencia no encontrada')
    store.modificar(territorio, 'captacion', aplicar)
    _invalidar_valoracion(store, territorio, eliminado['hechoId'], evidencia_id)
    return {'id': evidencia_id}


# ---------------- Señales del horizonte ----------------
@router.post("/{territorio}/senales", status_code=201, response_model=SenalHorizonte, **SIN_NULOS)
def registrar_senal(territorio: str, senal: SenalHorizonte, store: JsonStore = Depends(get_store)):
    registro = senal.model_dump(exclude_none=True)
    registro["id"] = registro["id"] or _nuevo_id("sh")

    def aplicar(cap: dict) -> dict:
        if any(s["id"] == registro["id"] for s in cap["senales"]):
            raise HTTPException(409, f"Ya existe una señal con el id '{registro['id']}'")
        cap["senales"].append(registro)
        return cap

    store.modificar(territorio, "captacion", aplicar, crear=_captacion_vacia)
    return registro


@router.put("/{territorio}/senales/{senal_id}", response_model=SenalHorizonte, **SIN_NULOS)
def actualizar_senal(territorio: str, senal_id: str, senal: SenalHorizonte, store: JsonStore = Depends(get_store)):
    if senal.id and senal.id != senal_id:
        raise HTTPException(400, "El id de la señal no coincide con el de la ruta")
    registro = senal.model_dump(exclude_none=True)
    registro["id"] = senal_id

    def aplicar(cap: dict) -> dict:
        for i, s in enumerate(cap["senales"]):
            if s["id"] == senal_id:
                cap["senales"][i] = registro
                return cap
        raise HTTPException(404, f"No existe la señal '{senal_id}'")

    store.modificar(territorio, "captacion", aplicar)
    return registro
