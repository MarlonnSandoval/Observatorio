"""
Modelos del módulo de vigilancia. Espejo de src/app/vigilancia/radar-item.model.ts:
los nombres de campo se mantienen en camelCase para que el JSON sea idéntico al del frontend.
"""
from typing import Annotated, Dict, List, Literal, Optional

from pydantic import BaseModel, StringConstraints, model_validator

# ---------------- Tipos enumerados ----------------
TipoHecho = Literal["OBSERVABLE", "POTENCIAL"]
TipoUmbral = Literal["NORMATIVO", "HISTORICO", "TENDENCIAL", "EXPERTOS", "EVENTO"]
NivelFuente = Literal["OFICIAL", "CIENTIFICA", "SENAL_TEMPRANA", "ABIERTA"]
MecanismoCaptacion = Literal["AUTOMATIZADA", "SEMIAUTOMATIZADA", "MANUAL"]
DireccionSenal = Literal["CONSISTENTE", "CONTRARIA", "NEUTRA", "INCIERTA"]
OrigenEvidencia = Literal["OFICIAL", "CIENTIFICA", "ABIERTA", "MANUAL"]
Nivel3 = Literal["ALTA", "MEDIA", "BAJA"]
FechaIso = Annotated[str, StringConstraints(pattern=r"^\d{4}-\d{2}-\d{2}$")]   # yyyy-MM-dd


# ---------------- Fase 1: diseño ----------------
class InsumoPlan(BaseModel):
    tipo: str
    informacion: str


class ElementoEscenario(BaseModel):
    elementoId: str
    justificacion: str


class RazonamientoHecho(BaseModel):
    aspecto: str
    cambio: str
    manifestacion: str


class HechoPrecursor(BaseModel):
    id: str
    elementoId: str
    tipo: TipoHecho
    descripcion: str
    origen: str = "PDF_EXTERNO"
    estado: str = "PROPUESTO"
    razonamiento: RazonamientoHecho
    indicador: str
    lineaBase: str
    fuente: str
    periodicidad: str
    tipoUmbral: TipoUmbral
    umbral: str


class DisenoEscenario(BaseModel):
    instrumento: str
    horizonte: str
    origen: str = "PDF_EXTERNO"
    estado: str = "PROPUESTO"
    url: str = ""
    insumos: List[InsumoPlan]
    elementos: List[ElementoEscenario]


class DisenoTerritorio(BaseModel):
    escenarios: Dict[str, DisenoEscenario]
    hechos: List[HechoPrecursor]


# ---------------- Fase 2: búsqueda y captación ----------------
class FuenteBusqueda(BaseModel):
    nombre: str
    nivel: NivelFuente
    principal: bool


class ReferenciaPlan(BaseModel):
    id: str
    tipo: Literal["Fuente", "Base de datos", "Referencia"]
    descripcion: str
    nivel: NivelFuente


class AntecedenteOnp(BaseModel):
    archivo: Optional[str] = None
    pagina: Optional[int] = None
    url: Optional[str] = None
    fecha: Optional[str] = None
    fechaCaptacion: Optional[str] = None
    consulta: Optional[str] = None
    puntaje: Optional[float] = None
    motivos: List[str] = []
    origen: Optional[str] = None
    estado: Optional[str] = None
    id: str
    tipo: Literal["Ficha", "Indicador", "Análisis"]
    titulo: str
    detalle: str


class ResultadoExterno(BaseModel):
    trazabilidad: Optional[dict] = None
    id: str
    titulo: str
    fuente: str
    nivel: NivelFuente
    fecha: str = ""                      # puede ser parcial (yyyy, yyyy-MM) o vacía
    tipoFecha: Optional[Literal["PUBLICACION", "DETECCION", "DESCONOCIDA"]] = None
    fragmento: str = ""
    url: Optional[str] = None
    doi: Optional[str] = None


class MaterialBusqueda(BaseModel):
    hechoId: str
    referenciasPlan: List[ReferenciaPlan]
    antecedentesOnp: List[AntecedenteOnp]
    resultadosExternos: List[ResultadoExterno]


class PerfilBusqueda(BaseModel):
    indicador: Optional[str] = None
    lineaBase: Optional[str] = None
    umbral: Optional[str] = None
    fuente: Optional[str] = None
    hechoId: str
    modalidad: Literal["DIRIGIDA", "EXPLORATORIA"]
    informacionRequerida: str
    planIds: List[str]
    onpIds: List[str]
    externosIds: List[str]
    fuentes: List[FuenteBusqueda]
    acceso: str
    terminos: List[str]
    ecuacion: str
    filtros: str
    mecanismo: MecanismoCaptacion
    frecuencia: str
    pertinencia: str


class EvidenciaCaptada(BaseModel):
    trazabilidad: Optional[dict] = None
    id: str = ""
    hechoId: str
    fechaCaptacion: FechaIso
    periodoReferencia: str
    hallazgo: str
    valorIndicador: Optional[str] = None
    fuente: str
    nivelFuente: NivelFuente
    origen: OrigenEvidencia
    enlace: str = ""
    mecanismo: MecanismoCaptacion
    direccion: DireccionSenal
    confianza: Literal["ALTA", "MEDIA", "BAJA", "POR_DEFINIR"] = "POR_DEFINIR"


class EvaluacionSenal(BaseModel):
    relevancia: Nivel3
    persistencia: Nivel3
    impacto: Nivel3


class SenalHorizonte(BaseModel):
    id: str = ""
    fecha: FechaIso
    titulo: str
    descripcion: Optional[str] = None
    fuente: str
    estado: Literal["NUEVA", "EN_OBSERVACION", "PROPUESTA"]
    evaluacion: Optional[EvaluacionSenal] = None

    @model_validator(mode="after")
    def _evaluar_antes_de_decidir(self):
        # Primero se evalúa técnicamente; recién después se observa o se propone.
        if self.estado in ("EN_OBSERVACION", "PROPUESTA") and self.evaluacion is None:
            raise ValueError("Una señal en observación o propuesta debe tener evaluación")
        return self


class CapturaTerritorio(BaseModel):
    material: List[MaterialBusqueda]
    perfiles: List[PerfilBusqueda]
    evidencias: List[EvidenciaCaptada]
    senales: List[SenalHorizonte]


# ---------------- Cuerpos de entrada ----------------
class GuardarPerfilIn(BaseModel):
    """PUT /perfiles/{hechoId}: el perfil y los resultados externos que el analista incorporó."""
    perfil: PerfilBusqueda
    externos: List[ResultadoExterno] = []

# Fase 3: valoraciones y alertas
EstadoHecho = Literal['PENDIENTE', 'VERDE', 'AMARILLO', 'NARANJA', 'ROJO']

class ValoracionHecho(BaseModel):
    estado: EstadoHecho
    evidenciaIds: List[str]
    justificacion: str
    ruptura: bool
    actualizacion: str
    completa: bool = False
    desactualizada: bool = False

class IndicadoresVigilancia(BaseModel):
    total: int
    valorados: int
    activados: int
    cobertura: float | None
    tasa_activacion: float | None
    intensidad: float | None


class AlertaVigilancia(BaseModel):
    indicadores: IndicadoresVigilancia | None = None
    hechoIds: list[str] | None = None
    id: str = ''
    nivel: EstadoHecho
    situacion: Literal['En vigilancia – evaluación parcial', 'Sin cambio concluyente', 'Aproximación', 'Alejamiento', 'Transformación', 'Materialización']
    corte: str
    interpretacion: str
    accion: Literal['Mantener', 'Verificar', 'Intensificar', 'Escalar para revisión institucional']
    fecha: str = ''
