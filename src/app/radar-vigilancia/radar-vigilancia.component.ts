import * as ExcelJS from 'exceljs';
import { Component, OnInit } from '@angular/core';
import { forkJoin } from 'rxjs';
import {
  CATEGORIAS_VIG, CategoriaVig, CapturaTerritorio, DireccionSenal, DisenoEscenario, DisenoTerritorio,
  ElementoFuturo, EvaluacionSenal, EvidenciaCaptada, FichaCatalogo, FuenteBusqueda,
  HechoPrecursor, MaterialBusqueda, MecanismoCaptacion, NivelAlerta, NivelFuente, OrigenEvidencia,
  PerfilBusqueda, ResultadoExterno, SenalHorizonte, TipoHecho, TipoUmbral, EstadoHecho, ValoracionHecho, AlertaVigilancia, SituacionEscenario
} from './radar-item.model';
import { VigilanciaService } from './vigilancia.service';
import { MAP_REGIONS, MapRegionPath } from './map-regions.data';

export type CategoriaTipo =
  | 'Tendencias'
  | 'Riesgos'
  | 'Oportunidades'
  | 'Escenarios';

interface HeroSlide {
  image: string;
  title: string;
  subtitle?: string;
}

/** Estado del asistente de estrategia de búsqueda (Paso 2, Etapa 1). */
interface AsistenteBusqueda {
  indicador: string; lineaBase: string; umbral: string; fuente: string;
  paso: 1 | 2 | 3 | 4;
  planIds: string[];
  onpIds: string[];
  externosIds: string[];
  terminos: string;
  ecuacion: string;
  filtros: string;
  niveles: NivelFuente[];
  buscado: boolean;
  resultados: ResultadoExterno[];
  buscando: boolean;
  errorBusqueda: string;
  errorGuardado: string;
  avisosBusqueda: string[];
  fuentes: FuenteBusqueda[];
  modalidad: 'DIRIGIDA' | 'EXPLORATORIA';
  informacionRequerida: string;
  acceso: string;
  mecanismo: MecanismoCaptacion;
  frecuencia: string;
  pertinencia: string;
}

@Component({
  selector: 'app-radar-vigilancia',
  templateUrl: './radar-vigilancia.component.html',
  styleUrls: ['./radar-vigilancia.component.css']
})
export class RadarVigilanciaComponent implements OnInit {

  pdrcModo: 'existente' | 'nuevo' = 'existente';
  pdrcCarga: 'archivo' | 'enlace' = 'archivo';
  pdrcUrl = ''; pdrcQuery = ''; pdrcBusy = false; pdrcError = ''; pdrcDoc: any = null; pdrcHits: any[] = [];
  pdrcRegion = ''; pdrcInstrumento = 'Plan de Desarrollo Regional Concertado (PDRC)'; pdrcHorizonte = '';
  pdrcVinculado = false; pdrcCargandoTerritorio = false;
  pdrcAntecedentes: any[] = []; pdrcAntecedentesBusy = false; pdrcAntecedentesError = '';
  private pdrcSolicitud = 0;
  private normalizarPdrc(t: string): string {
    return t.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z0-9 ]/g, ' ').split(/\s+/).filter(x => x && !['de','del','la','las','el','los'].includes(x)).join(' ');
  }
  pdrcRegistrados: any[] = [];
  pdrcCatalogoError = '';
  cargarCatalogoPdrc(region: string): void {
    this.pdrcRegistrados = []; this.pdrcCatalogoError = '';
    this.catalogo.pdrcCatalogo(region).subscribe({next: r => { if (this.selectedRegion === region) this.pdrcRegistrados = r.items || []; }, error: () => { if (this.selectedRegion === region) this.pdrcCatalogoError = 'No se pudo recuperar el catálogo documental.'; }});
  }
  recuperarPdrc(registro: any): void {
    const region = this.selectedRegion;
    this.pdrcBusy = true; this.pdrcError = '';
    this.catalogo.pdrcRecuperar(registro.id).subscribe({next: r => {
      if (this.selectedRegion !== region) return;
      this.pdrcDoc = r; this.pdrcHorizonte = registro.horizonte; this.pdrcModo = 'nuevo'; this.pdrcBusy = false; this.pdrcVinculado = false;
    }, error: () => { if (this.selectedRegion === region) { this.pdrcBusy = false; this.pdrcError = 'Documento no disponible; vuelve a cargar el PDF.'; } }});
  }
  continuarPdrc(): void {
    if (!this.pdrcDoc || !this.selectedRegion || this.pdrcBusy) return;
    const region = this.selectedRegion;
    this.pdrcBusy = true; this.pdrcError = '';
    this.catalogo.pdrcRegistrar(this.pdrcDoc.id, region, this.pdrcHorizonte.trim()).subscribe({next: () => {
      if (this.selectedRegion !== region) return;
      this.pdrcBusy = false; this.vincularPdrc();
      if (this.pdrcVinculado) this.continuarContexto();
      this.cargarCatalogoPdrc(region);
    }, error: e => { if (this.selectedRegion === region) { this.pdrcBusy = false; this.pdrcError = e.error?.detail || 'No se pudo registrar el instrumento.'; } }});
  }
  vincularPdrc(): void {
    if (!this.pdrcDoc || !this.selectedRegion || this.pdrcCargandoTerritorio || this.pdrcVinculado || !this.pdrcInstrumento.trim() || !this.pdrcHorizonte.trim()) return;
    const doc = this.pdrcDoc;
    const instrumento = `Plan de Desarrollo Regional Concertado (PDRC) ${this.pdrcHorizonte.trim()}`;
    this.pdrcInstrumento = instrumento;
    const horizonte = this.pdrcHorizonte.trim();
    const diseno = this.diseno ?? {escenarios: {}, hechos: []};
    const elementos: {elementoId: string; justificacion: string}[] = [];
    const registros = doc.registros as any[];
    const categorias: Record<string, CategoriaVig> = {tendencias:'Tendencias', riesgos:'Riesgos', oportunidades:'Oportunidades', escenarios:'Escenarios'};
    const referencia = (r: any) => `${doc.nombre} · página PDF ${r.pagina} · tabla ${r.tabla}`;
    const fichaPara = (r: any, i: number): FichaCatalogo => {
      const categoria = categorias[r.tipo];
      const titulo = this.normalizarPdrc(r.titulo);
      const existente = this.fichas.find(f => f.categoria === categoria && (this.normalizarPdrc(f.titulo) === titulo || (this.selectedRegion === 'Callao' && categoria === 'Escenarios' && titulo === 'nueva pandemia' && this.normalizarPdrc(f.titulo) === 'nueva cepa covid 19')));
      if (existente) return existente;
      const ficha: FichaCatalogo = {id: `pdrc-${doc.id}-${i}`, categoria, titulo:r.titulo, resumen:referencia(r), url:doc.url || '', periodo:horizonte};
      this.fichas.push(ficha); return ficha;
    };
    registros.forEach((r,i) => {
      if (!categorias[r.tipo] || r.tipo === 'escenarios') return;
      const f = fichaPara(r,i);
      elementos.push({elementoId:f.id, justificacion:`Candidato del PDRC; validar vínculo con el escenario. ${referencia(r)}`});
    });
    registros.forEach((r,i) => {
      if (r.tipo !== 'escenarios') return;
      const f = fichaPara(r,i);
      const prev = diseno.escenarios[f.id];
      const conocidos = prev?.elementos ?? [];
      diseno.escenarios[f.id] = {instrumento, horizonte, url:doc.url || '', estado:prev?.estado ?? 'PROPUESTO', insumos:[{tipo:'Escenario extraído', informacion:`${r.titulo} · ${referencia(r)}`}], elementos:[...conocidos, ...elementos.filter(e => !conocidos.some(c => c.elementoId === e.elementoId))]};
    });
    this.diseno = diseno;
    this.pdrcRegion = this.selectedRegion;
    this.pdrcVinculado = true;
    this.instrumentoElegido = instrumento;
    this.seleccionarFicha(null);
  }
  recuperarAntecedentesPdrc(hechoId: string): void {
    const solicitud = ++this.pdrcSolicitud;
    this.pdrcAntecedentes = []; this.pdrcAntecedentesError = ''; this.pdrcAntecedentesBusy = false;
    if (!this.pdrcVinculado || this.pdrcRegion !== this.selectedRegion || !this.pdrcDoc || this.getDisenoEscenario(this.fichaVigilada)?.instrumento !== this.pdrcInstrumento.trim()) return;
    const h = this.diseno?.hechos.find(x => x.id === hechoId);
    if (!h) return;
    this.pdrcAntecedentesBusy = true;
    this.catalogo.pdrcBuscar(this.pdrcDoc.id, `${h.descripcion} ${h.indicador}`).subscribe({
      next: r => { if (solicitud !== this.pdrcSolicitud) return; this.pdrcAntecedentes = r.items || []; this.pdrcAntecedentesBusy = false; },
      error: () => { if (solicitud !== this.pdrcSolicitud) return; this.pdrcAntecedentesError = 'No se pudo consultar el PDRC.'; this.pdrcAntecedentesBusy = false; }
    });
  }
  cargarPdrc(event?: Event) {
    if (this.pdrcVinculado) return;
    const file = event ? (event.target as HTMLInputElement).files?.[0] : undefined;
    if (event && !file) return;
    const region = this.selectedRegion;
    this.pdrcBusy = true; this.pdrcError = ''; this.pdrcDoc = null; this.pdrcHits = [];
    (file ? this.catalogo.pdrcArchivo(file) : this.catalogo.pdrcEnlace(this.pdrcUrl)).subscribe({
      next: r => { if (this.selectedRegion !== region) return; this.pdrcDoc = r; this.pdrcBusy = false; const periodo = String(r.nombre || '').match(/(20\d{2})[-_– ]+(20\d{2})/); if (periodo) this.pdrcHorizonte = `${periodo[1]}-${periodo[2]}`; },
      error: e => { if (this.selectedRegion !== region) return; this.pdrcError = e.error?.detail || 'No se pudo procesar el PDF'; this.pdrcBusy = false; }
    });
  }
  consultarPdrc() {
    if (!this.pdrcDoc || !this.pdrcQuery.trim()) return;
    this.catalogo.pdrcBuscar(this.pdrcDoc.id, this.pdrcQuery).subscribe({next: r => this.pdrcHits = r.items, error: e => this.pdrcError = e.error?.detail || 'Error de consulta'});
  }
  readonly mapViewBox = '0 0 220 320';
  readonly regions: MapRegionPath[] = MAP_REGIONS;
  readonly categorias = CATEGORIAS_VIG;
  readonly etapasPaso1 = [
    'Recuperar insumos existentes',
    'Reconstruir la secuencia lógica del escenario',
    'Identificar hechos precursores observables y potenciales'
  ];
  readonly pasosBusqueda = ['Insumos del plan', 'Búsqueda en el ONP', 'Búsqueda abierta', 'Configuración en el ONP'];
  readonly direcciones: DireccionSenal[] = ['CONSISTENTE', 'CONTRARIA', 'NEUTRA', 'INCIERTA'];
  readonly nivelesFuente: NivelFuente[] = ['OFICIAL', 'CIENTIFICA', 'SENAL_TEMPRANA', 'ABIERTA'];

  pasoDiseno = 1;
  instrumentoElegido = '';
  readonly pasosDiseno = ['Recuperar los insumos existentes', 'Reconstruir la secuencia lógica del escenario', 'Identificar hechos precursores observables y potenciales'];
  get instrumentosDisponibles(): string[] {
    return [...new Set(Object.values(this.diseno?.escenarios ?? {}).map(d => d.instrumento).filter(Boolean))];
  }
  get escenariosInstrumento(): FichaCatalogo[] {
    return this.getFichas('Escenarios').filter(f => this.getDisenoEscenario(f)?.instrumento === this.instrumentoElegido);
  }
  continuarContexto(): void {
    if (!this.instrumentosDisponibles.includes(this.instrumentoElegido)) return;
    if (!this.fichaActiva || !this.escenariosInstrumento.includes(this.fichaActiva)) {
      this.seleccionarFicha(this.escenariosInstrumento[0] ?? null);
    }
    this.pasoDiseno = 2;
  }
  selectedRegion: string | null = null;
  errorServicio = '';
  pasoActivo = 0;                                   // 0 = Paso 1, 1 = Paso 2 ...

  constructor(private catalogo: VigilanciaService) { }

  // =====================================================================
  // TERRITORIO Y CATÁLOGO DEL OBSERVATORIO
  // =====================================================================
  fichas: FichaCatalogo[] = [];                     // casos existentes en el Observatorio
  diseno: DisenoTerritorio | null = null;           // diseño de vigilancia (Fase 1)
  captacion: CapturaTerritorio | null = null;       // búsqueda y captación (Fase 2)

  selectRegion(regionName: string): void {
    this.pdrcVinculado = false; this.pdrcRegion = ""; this.pdrcSolicitud++; this.pdrcModo = "existente"; this.pdrcDoc = null; this.pdrcHorizonte = ""; this.pdrcError = ""; this.pdrcUrl = "";
    this.pasoDiseno = 1; this.instrumentoElegido = "";
    this.limpiarAnalisis();
    this.pasoActivo = 0;
    this.selectedRegion = regionName;
    this.pdrcBusy = false; this.cargarCatalogoPdrc(regionName);
    this.errorServicio = '';
    this.fichaVigilada = null; this.hechosVigiladosCache = [];
    this.fichaActiva = null;
    this.fichas = [];
    this.diseno = null;
    this.captacion = null;
    this.valoracionesGuardadas = {};
    this.pdrcCargandoTerritorio = true;
    forkJoin({
      fichas: this.catalogo.getFichas(regionName),
      diseno: this.catalogo.getDiseno(regionName),
      captacion: this.catalogo.getCaptacion(regionName),
      valoraciones: this.catalogo.getValoraciones(regionName)
    }).subscribe({
      next: ({ fichas, diseno, captacion, valoraciones }) => {
        if (this.selectedRegion !== regionName) { return; }
        this.pdrcCargandoTerritorio = false;
        this.fichas = fichas;
        this.diseno = diseno;
        this.pdrcModo = this.instrumentosDisponibles.length ? 'existente' : 'nuevo';
        if (this.instrumentosDisponibles.length === 1) this.instrumentoElegido = this.instrumentosDisponibles[0];
        this.captacion = captacion;
        this.valoracionesGuardadas = valoraciones;
        this.fichaVigilada = null; this.hechosVigiladosCache = [];
        this.asistente = null;
        this.seleccionarCategoria('Escenarios');
      },
      error: () => {
        if (this.selectedRegion !== regionName) { return; }
        this.pdrcCargandoTerritorio = false;
        this.errorServicio = 'No se pudo cargar el diseño de vigilancia de ' + regionName + '. Verifica que el servicio esté activo.';
      }
    });
  }
  onRegionChange(regionName: string | null): void {
    if (regionName) {
      this.selectRegion(regionName);
    } else {
      this.resetearFiltroGlobal();
    }
  }

  resetearFiltroGlobal(): void {
    this.pdrcVinculado = false; this.pdrcRegion = ""; this.pdrcSolicitud++; this.pdrcModo = "existente"; this.pdrcDoc = null; this.pdrcHorizonte = ""; this.pdrcError = ""; this.pdrcUrl = "";
    this.pasoDiseno = 1; this.instrumentoElegido = "";
    this.limpiarAnalisis();
    this.pasoActivo = 0;
    this.selectedRegion = null;
    this.fichas = [];
    this.diseno = null;
    this.captacion = null;
    this.fichaVigilada = null; this.hechosVigiladosCache = [];
    this.fichaActiva = null;
    this.asistente = null;
    this.elementoResaltado = null;
    this.errorServicio = '';
  }

  hasDataForRegion(regionName: string): boolean {
    return this.catalogo.tieneCatalogo(regionName);
  }

  get hasSelection(): boolean {
    return this.selectedRegion !== null;
  }

  get hasData(): boolean {
    return this.fichas.length > 0;
  }

  // =====================================================================
  // PASO 1 · DELIMITACIÓN Y DISEÑO (Fase 1)
  // La unidad de vigilancia es el escenario. Tendencias, riesgos y oportunidades
  // son los elementos que explican por qué se vigila ese escenario.
  // =====================================================================
  categoriaActiva: CategoriaVig = 'Escenarios';
  fichaActiva: FichaCatalogo | null = null;
  elementosSeleccionados: string[] = [];
  hechosSeleccionados: string[] = [];
  idsVigilados: string[] = [];
  criterios: Record<string, string> = {};
  alternarSeleccionElemento(id: string): void {
    this.elementosSeleccionados = this.elementosSeleccionados.includes(id) ? this.elementosSeleccionados.filter(x => x !== id) : [...this.elementosSeleccionados, id];
    this.hechosSeleccionados = this.hechosSeleccionados.filter(x => this.getHechos(this.fichaActiva).some(h => h.id === x && this.elementosSeleccionados.includes(h.elementoId)));
  }
  alternarSeleccionHecho(id: string): void {
    this.hechosSeleccionados = this.hechosSeleccionados.includes(id) ? this.hechosSeleccionados.filter(x => x !== id) : [...this.hechosSeleccionados, id];
  }
  hpElemento = ''; hpDescripcion = ''; hpNecesidad = ''; hpTipo: TipoHecho = 'POTENCIAL';
  mostrarTodosElementos = false;
  agregarHechoManual(): void {
    if (!this.diseno || !this.elementosSeleccionados.includes(this.hpElemento) || !this.hpDescripcion.trim() || !this.hpNecesidad.trim()) return;
    const id = 'HP-M-' + Date.now().toString(36);
    this.diseno.hechos.push({id, elementoId:this.hpElemento, tipo:this.hpTipo, descripcion:this.hpDescripcion.trim(), razonamiento:{aspecto:'Por validar', cambio:'Por validar', manifestacion:this.hpDescripcion.trim()}, indicador:this.hpNecesidad.trim(), lineaBase:'POR_DEFINIR', fuente:'POR_DEFINIR', periodicidad:'POR_DEFINIR', tipoUmbral:'EVENTO', umbral:'POR_DEFINIR'});
    this.criterios[id] = this.hpNecesidad.trim(); this.hechosSeleccionados = [...this.hechosSeleccionados,id];
    this.hpDescripcion = ''; this.hpNecesidad = '';
  }
  actualizarVinculo(f: FichaCatalogo, id: string, texto: string): void {
    const e = this.getDisenoEscenario(f)?.elementos.find(x => x.elementoId === id); if (e) e.justificacion = texto;
  }
  trackElementoDiseno(index: number, e: { ficha: FichaCatalogo }): string { return e.ficha.id; }
  elementosVisibles(f: FichaCatalogo) {
    const todos = this.getElementosEscenario(f);
    if (!this.pdrcVinculado || this.mostrarTodosElementos) return todos;
    return todos.filter(e => !e.justificacion.startsWith('Candidato del PDRC') || this.elementosSeleccionados.includes(e.ficha.id));
  }
  get candidatos(): HechoPrecursor[] { return this.getHechos(this.fichaActiva).filter(h => this.elementosSeleccionados.includes(h.elementoId)); }
  elementoResaltado: string | null = null;
  hechoRazonamiento: string | null = null;
  senalEnRevision: SenalHorizonte | null = null;    // señal devuelta desde el Paso 2

  getFichas(categoria: CategoriaVig): FichaCatalogo[] {
    return this.fichas.filter(f => f.categoria === categoria);
  }

  getCount(categoria: CategoriaVig): number {
    return this.getFichas(categoria).length;
  }

  seleccionarCategoria(categoria: CategoriaVig): void {
    this.categoriaActiva = categoria;
    this.elementoResaltado = null;
    this.hechoRazonamiento = null;
    const lista = this.getFichas(categoria);
    const ficha = lista.find(f => this.tieneDiseno(f)) ?? lista[0];
    if (ficha) this.seleccionarFicha(ficha); else this.fichaActiva = null;
  }

  seleccionarFicha(ficha: FichaCatalogo | null): void {
    this.fichaActiva = ficha;
    this.mostrarTodosElementos = false; this.hpElemento = "";
    this.elementosSeleccionados = []; this.hechosSeleccionados = []; this.criterios = {};
    this.elementoResaltado = null;
    this.hechoRazonamiento = null;
  }

  irAFicha(ficha: FichaCatalogo): void {
    this.categoriaActiva = ficha.categoria;
    this.seleccionarFicha(ficha);
  }

  getDisenoEscenario(ficha: FichaCatalogo | null): DisenoEscenario | undefined {
    return ficha && ficha.categoria === 'Escenarios' ? this.diseno?.escenarios[ficha.id] : undefined;
  }

  getHechos(ficha: FichaCatalogo | null): HechoPrecursor[] {
    if (!this.diseno || !ficha) { return []; }
    if (ficha.categoria === 'Escenarios') {
      const ids = (this.diseno.escenarios[ficha.id]?.elementos ?? []).map(e => e.elementoId);
      return this.diseno.hechos.filter(h => ids.includes(h.elementoId));
    }
    return this.diseno.hechos.filter(h => h.elementoId === ficha.id);
  }

  /** Estado de las 4 etapas del diseño de un escenario. */
  getEtapasCompletas(ficha: FichaCatalogo | null): boolean[] {
    const d = this.getDisenoEscenario(ficha);
    if (!d) { return [false, false, false]; }
    const hs = this.getHechos(ficha);
    return [
      d.insumos.length > 0,
      ficha?.id === this.fichaActiva?.id && this.elementosSeleccionados.length > 0,
      ficha?.id === this.fichaActiva?.id && this.hechosSeleccionados.length > 0
    ];
  }

  getAvance(ficha: FichaCatalogo | null): number {
    return this.getEtapasCompletas(ficha).filter(x => x).length;
  }

  tieneDiseno(ficha: FichaCatalogo): boolean {
    return ficha.categoria === 'Escenarios' ? this.getAvance(ficha) > 0 : this.getHechos(ficha).length > 0;
  }

  getEtiquetaDiseno(ficha: FichaCatalogo): string {
    if (ficha.categoria !== 'Escenarios') {
      return this.getHechos(ficha).length > 0 ? 'Con hechos precursores' : 'Sin hechos';
    }
    const n = this.getAvance(ficha);
    if (n === 3) { return 'Diseño completo'; }
    return n > 0 ? 'Diseño en curso (' + n + '/3)' : 'Sin diseño';
  }

  getClaseDiseno(ficha: FichaCatalogo): string {
    if (ficha.categoria !== 'Escenarios') {
      return this.getHechos(ficha).length > 0 ? 'estado-configurado' : 'sin-diseno';
    }
    const n = this.getAvance(ficha);
    return n === 3 ? 'hecho-observable' : n > 0 ? 'estado-configurado' : 'sin-diseno';
  }

  /** Solo un escenario con las 4 etapas completas puede pasar al Paso 2. */
  get puedeIniciar(): boolean {
    return !!this.fichaActiva && this.fichaActiva.categoria === 'Escenarios' && this.getEtapasCompletas(this.fichaActiva).every(Boolean);
  }

  getElementosEscenario(escenario: FichaCatalogo): { ficha: FichaCatalogo; justificacion: string }[] {
    const defs = this.getDisenoEscenario(escenario)?.elementos ?? [];
    return defs
      .map(d => ({ ficha: this.getElemento(d.elementoId), justificacion: d.justificacion }))
      .filter((x): x is { ficha: FichaCatalogo; justificacion: string } => !!x.ficha);
  }

  getEscenariosDeElemento(elemento: FichaCatalogo): FichaCatalogo[] {
    if (!this.diseno) { return []; }
    return this.getFichas('Escenarios').filter(e =>
      (this.diseno!.escenarios[e.id]?.elementos ?? []).some(d => d.elementoId === elemento.id));
  }

  getElemento(id: string): FichaCatalogo | undefined {
    return this.fichas.find(f => f.categoria !== 'Escenarios' && f.id === id);
  }

  getTituloElemento(id: string): string {
    return this.getElemento(id)?.titulo ?? id;
  }

  // Resalta los hechos derivados de un elemento del escenario (clic de nuevo = quitar)
  alternarElemento(elementoId: string): void {
    this.elementoResaltado = this.elementoResaltado === elementoId ? null : elementoId;
  }

  estaAtenuado(elementoId: string): boolean {
    return !!this.elementoResaltado && this.elementoResaltado !== elementoId;
  }

  alternarRazonamiento(hechoId: string): void {
    this.hechoRazonamiento = this.hechoRazonamiento === hechoId ? null : hechoId;
  }

  getClaseCategoria(categoria: CategoriaVig): string {
    switch (categoria) {
      case 'Tendencias': return 'cat-tendencias';
      case 'Riesgos': return 'cat-riesgos';
      case 'Oportunidades': return 'cat-oportunidades';
      default: return 'cat-escenarios';
    }
  }

  getEtiquetaCategoria(categoria: CategoriaVig): string {
    switch (categoria) {
      case 'Tendencias': return 'Tendencia';
      case 'Riesgos': return 'Riesgo';
      case 'Oportunidades': return 'Oportunidad';
      default: return 'Escenario';
    }
  }

  getClaseTipoHecho(tipo: TipoHecho): string {
    return tipo === 'OBSERVABLE' ? 'hecho-observable' : 'hecho-potencial';
  }

  getEtiquetaUmbral(tipo: TipoUmbral): string {
    switch (tipo) {
      case 'NORMATIVO': return 'Normativo o técnico';
      case 'HISTORICO': return 'Histórico o estadístico';
      case 'TENDENCIAL': return 'Tendencial';
      case 'EXPERTOS': return 'Expertos';
      default: return 'Por ocurrencia de evento';
    }
  }

  // Excel nativo, no CSV renombrado.
  async descargarFicha(): Promise<void> {
    const f = this.fichaActiva;
    if (!f) { return; }
    const d = this.getDisenoEscenario(f);
    const libro = new ExcelJS.Workbook();
    this.agregarHoja(libro, 'Insumos del plan', ['Territorio', 'Escenario', 'Instrumento', 'Horizonte', 'Tipo de insumo', 'Información'],
      (d?.insumos ?? []).map(i => [this.selectedRegion, f.titulo, d?.instrumento, d?.horizonte, i.tipo, i.informacion]));
    this.agregarHoja(libro, 'Diseño', ['Territorio', 'Escenario', 'Elemento de futuro', 'HP', 'Hecho precursor', 'Tipo', 'Procedencia', 'Necesidad de información y criterio preliminar de observación'],
      this.getHechos(f).filter(h => this.hechosSeleccionados.includes(h.id)).map(h => [this.selectedRegion, f.titulo, this.getTituloElemento(h.elementoId), h.id, h.descripcion, h.tipo, this.getTituloElemento(h.elementoId), this.criterios[h.id] || h.indicador]));
    await this.guardarExcel(libro, 'matriz-diseno-vigilancia.xlsx');
  }

  iniciarVigilancia(): void {
    if (!this.puedeIniciar || !this.fichaActiva) { return; }
    this.limpiarAnalisis();
    this.fichaVigilada = this.fichaActiva;
    this.idsVigilados = [...this.hechosSeleccionados];
    this.valoraciones = JSON.parse(JSON.stringify(this.valoracionesGuardadas));

    this.actualizarHechosVigilados();
    this.hechoActivoId = this.hechosVigilados[0]?.id ?? null;
    this.pestanaPaso2 = 'ESTRATEGIA';
    if (this.hechoActivoId) { this.abrirAsistente(this.hechoActivoId); this.recuperarAntecedentesPdrc(this.hechoActivoId); }
    this.pasoCaptacion = 3;
    this.pasoActivo = 1;
  }

  // =====================================================================
  // PASO 2 · BÚSQUEDA Y CAPTACIÓN (Fase 2)
  // Etapa 1: diseñar la estrategia (asistente de 4 pasos) · Etapa 2: captar y registrar evidencia
  // Complementaria: escaneo del horizonte
  // =====================================================================
  fichaVigilada: FichaCatalogo | null = null;       // escenario elegido en el Paso 1
  hechoActivoId: string | null = null;
  pestanaPaso2: 'ESTRATEGIA' | 'EVIDENCIA' = 'ESTRATEGIA';
  asistente: AsistenteBusqueda | null = null;

  pasoCaptacion: 3 | 4 | 5 = 3;
  mostrarModalEvidencia = false;
  errorEvidencia = '';
  nuevaEvidencia = this.evidenciaVacia();
  nuevaSenal = { titulo: '', fuente: '' };
  senalEvaluando: SenalHorizonte | null = null;
  evalDraft: EvaluacionSenal = { relevancia: 'MEDIA', persistencia: 'MEDIA', impacto: 'MEDIA' };

  get puedeIrAPaso2(): boolean {
    return !!this.fichaVigilada;
  }

  private hechosVigiladosCache: HechoPrecursor[] = [];
  get hechosVigilados(): HechoPrecursor[] { return this.hechosVigiladosCache; }
  private actualizarHechosVigilados(): void {
    this.hechosVigiladosCache = this.getHechos(this.fichaVigilada).filter(h => this.idsVigilados.includes(h.id)).map(h => { const p = this.getPerfil(h.id); return p ? { ...h, indicador: p.indicador || h.indicador, lineaBase: p.lineaBase || h.lineaBase, umbral: p.umbral || h.umbral, fuente: p.fuente || h.fuente, periodicidad: p.frecuencia || h.periodicidad } : h; });
  }
  trackByHecho(index: number, hecho: HechoPrecursor): string { return hecho.id; }

  get hechoActivo(): HechoPrecursor | null {
    return this.hechosVigilados.find(h => h.id === this.hechoActivoId) ?? null;
  }

  get totalConfigurados(): number {
    return this.hechosVigilados.filter(h => !!this.getPerfil(h.id)).length;
  }

  get totalEvidencias(): number {
    return this.hechosVigilados.reduce((n, h) => n + this.getEvidencias(h.id).length, 0);
  }

  volverAPaso1(): void {
    this.pasoActivo = 0;
  }

  seleccionarHecho(hechoId: string): void {
    this.hechoActivoId = hechoId;
    this.pestanaPaso2 = this.pasoCaptacion === 5 && this.getPerfil(hechoId) ? 'EVIDENCIA' : 'ESTRATEGIA';
    this.abrirAsistente(hechoId);
    this.recuperarAntecedentesPdrc(hechoId);
  }

  getPerfil(hechoId: string): PerfilBusqueda | undefined {
    return this.captacion?.perfiles.find(p => p.hechoId === hechoId);
  }

  getMaterial(hechoId: string): MaterialBusqueda | undefined {
    return this.captacion?.material.find(m => m.hechoId === hechoId);
  }

  getEvidencias(hechoId: string): EvidenciaCaptada[] {
    return (this.captacion?.evidencias ?? [])
      .filter(e => e.hechoId === hechoId)
      .sort((a, b) => b.fechaCaptacion.localeCompare(a.fechaCaptacion));
  }

  getUltimaCaptacion(hechoId: string): string | null {
    return this.getEvidencias(hechoId)[0]?.fechaCaptacion ?? null;
  }

  getEstadoHecho(hechoId: string): 'SIN_PERFIL' | 'CONFIGURADO' | 'CON_EVIDENCIA' {
    if (this.getEvidencias(hechoId).length > 0) { return 'CON_EVIDENCIA'; }
    return this.getPerfil(hechoId) ? 'CONFIGURADO' : 'SIN_PERFIL';
  }

  getEtiquetaEstadoHecho(hechoId: string): string {
    switch (this.getEstadoHecho(hechoId)) {
      case 'CON_EVIDENCIA': return 'Con evidencia captada';
      case 'CONFIGURADO': return 'Perfil configurado';
      default: return 'Perfil pendiente';
    }
  }

  getClaseEstadoHecho(hechoId: string): string {
    switch (this.getEstadoHecho(hechoId)) {
      case 'CON_EVIDENCIA': return 'estado-evidencia';
      case 'CONFIGURADO': return 'estado-configurado';
      default: return 'sin-diseno';
    }
  }

  getEtiquetaNivel(nivel: NivelFuente): string {
    switch (nivel) {
      case 'OFICIAL': return 'Oficial';
      case 'CIENTIFICA': return 'Científica';
      case 'SENAL_TEMPRANA': return 'Señal temprana';
      default: return 'Abierta';
    }
  }

  getClaseNivel(nivel: NivelFuente): string {
    return 'nivel-' + nivel.toLowerCase().replace('_', '-');
  }

  getEtiquetaMecanismo(m: MecanismoCaptacion): string {
    switch (m) {
      case 'AUTOMATIZADA': return 'Automatizada';
      case 'SEMIAUTOMATIZADA': return 'Semiautomatizada';
      default: return 'Manual';
    }
  }

  getEtiquetaDireccion(d: DireccionSenal): string {
    switch (d) {
      case 'CONSISTENTE': return 'Consistente';
      case 'CONTRARIA': return 'Contraria';
      case 'NEUTRA': return 'Neutra';
      default: return 'Incierta';
    }
  }

  getClaseDireccion(d: DireccionSenal): string {
    return 'dir-' + d.toLowerCase();
  }

  // ---- Etapa 1: asistente de estrategia de búsqueda ----
  abrirAsistente(hechoId: string): void {
    const p = this.getPerfil(hechoId);
    const h = this.hechosVigilados.find(x => x.id === hechoId);
    this.asistente = p ? {
      indicador: h?.indicador || "POR_DEFINIR", lineaBase: h?.lineaBase || "POR_DEFINIR", umbral: h?.umbral || "POR_DEFINIR", fuente: h?.fuente || "POR_DEFINIR",
      paso: 1,
      planIds: [...p.planIds], onpIds: [...p.onpIds], externosIds: [...p.externosIds],
      terminos: p.terminos.join(', '), ecuacion: p.ecuacion, filtros: p.filtros,
      niveles: [...this.nivelesFuente], buscado: p.externosIds.length > 0,
      // lo ya incorporado antes se muestra de nuevo marcado
      resultados: (this.getMaterial(hechoId)?.resultadosExternos ?? []).filter(r => p.externosIds.includes(r.id)),
      buscando: false, errorBusqueda: '', errorGuardado: '', avisosBusqueda: [],
      fuentes: p.fuentes.map(f => ({ ...f })),
      modalidad: p.modalidad, informacionRequerida: p.informacionRequerida, acceso: p.acceso,
      mecanismo: p.mecanismo, frecuencia: p.frecuencia, pertinencia: p.pertinencia
    } : {
      indicador: h?.indicador || "POR_DEFINIR", lineaBase: h?.lineaBase || "POR_DEFINIR", umbral: h?.umbral || "POR_DEFINIR", fuente: h?.fuente || "POR_DEFINIR",
      paso: 1,
      planIds: [], onpIds: [], externosIds: [],
      terminos: h?.descripcion || '', ecuacion: '', filtros: '',
      niveles: [...this.nivelesFuente], buscado: false,
      resultados: [], buscando: false, errorBusqueda: '', errorGuardado: '', avisosBusqueda: [],
      fuentes: [],
      modalidad: 'DIRIGIDA',
      informacionRequerida: h ? 'Datos para actualizar el indicador: ' + h.indicador : '',
      acceso: '', mecanismo: 'MANUAL', frecuencia: h?.periodicidad ?? '', pertinencia: ''
    };
  }

  cerrarAsistente(): void {
    this.asistente = null;
  }

  irAPasoBusqueda(n: number): void {
    if (this.asistente && n < this.asistente.paso) { this.asistente.paso = n as 1 | 2 | 3 | 4; }
  }

  anteriorPaso(): void {
    if (this.asistente && this.asistente.paso > 1) { this.asistente.paso = (this.asistente.paso - 1) as 1 | 2 | 3 | 4; }
  }

  siguientePaso(): void {
    const a = this.asistente;
    if (!a || a.paso >= 4) { return; }
    a.paso = (a.paso + 1) as 1 | 2 | 3 | 4;
    if (a.paso === 4 && this.hechoActivoId) { this.construirFuentes(this.hechoActivoId); }
  }

  alternarSeleccion(lista: 'planIds' | 'onpIds' | 'externosIds', id: string): void {
    const a = this.asistente;
    if (!a) { return; }
    const i = a[lista].indexOf(id);
    if (i >= 0) { a[lista].splice(i, 1); } else { a[lista].push(id); }
  }

  estaSeleccionado(lista: 'planIds' | 'onpIds' | 'externosIds', id: string): boolean {
    return !!this.asistente && this.asistente[lista].includes(id);
  }

  alternarNivel(nivel: NivelFuente): void {
    const a = this.asistente;
    if (!a) { return; }
    const i = a.niveles.indexOf(nivel);
    if (i >= 0) { a.niveles.splice(i, 1); } else { a.niveles.push(nivel); }
  }

  // Búsqueda abierta: consulta los conectores del backend (fuentes oficiales, científicas, señales tempranas y abiertas)
  buscandoOnp = false;
  avisoOnp = '';
  buscarOnp(hechoId: string): void {
    const cap = this.captacion, region = this.selectedRegion;
    if (!cap || !region || this.buscandoOnp) return;
    this.buscandoOnp = true; this.avisoOnp = '';
    this.catalogo.buscarOnp(region, hechoId).subscribe({
      next: r => {
        this.buscandoOnp = false;
        if (this.captacion !== cap) return;
        this.incorporarExternos(cap, hechoId, []);
        const m = cap.material.find(x => x.hechoId === hechoId)!;
        const ids = new Set(m.antecedentesOnp.map(x => x.id));
        m.antecedentesOnp = [...m.antecedentesOnp, ...r.items.filter(x => !ids.has(x.id))];
        this.avisoOnp = [r.items.length + ' fragmentos recuperados.', ...r.avisos].join(' ');
      }, error: (e: Error) => { this.buscandoOnp = false; this.avisoOnp = e.message; }
    });
  }

  buscar(): void {
    const a = this.asistente;
    if (!a || a.buscando) { return; }
    if (!a.ecuacion.trim() && a.terminos.trim()) {
      a.ecuacion = a.terminos.split(',').map(t => t.trim()).filter(t => !!t).map(t => '"' + t + '"').join(' O ');
    }
    const q = a.ecuacion.trim();
    if (q.length < 3) {
      a.errorBusqueda = 'Escribe una ecuación o palabras clave de al menos 3 caracteres.';
      return;
    }
    if (a.niveles.length === 0) {
      a.errorBusqueda = 'Selecciona al menos un tipo de fuente.';
      return;
    }
    a.buscando = true;
    a.errorBusqueda = '';
    a.avisosBusqueda = [];
    this.catalogo.buscarExternos({ q, niveles: [...a.niveles], territorio: this.selectedRegion ?? undefined, hechoId: this.hechoActivoId ?? undefined }).subscribe({
      next: r => {
        a.buscando = false;
        a.buscado = true;
        // se conservan los ya marcados aunque no vuelvan a salir en esta búsqueda
        const nuevos = new Set(r.resultados.map(x => x.id));
        const conservados = a.resultados.filter(x => a.externosIds.includes(x.id) && !nuevos.has(x.id));
        a.resultados = [...conservados, ...r.resultados];
        a.avisosBusqueda = [...r.errores.map(e => 'Sin respuesta de ' + e), ...r.avisos];
      },
      error: (err: Error) => {
        a.buscando = false;
        a.errorBusqueda = err.message;
      }
    });
  }

  getResultadosFiltrados(_hechoId: string): ResultadoExterno[] {
    const a = this.asistente;
    if (!a || !a.buscado) { return []; }
    return a.resultados.filter(r => a.niveles.includes(r.nivel));
  }

  // Muestra la fecha con la precisión que informa la fuente; no inventa mes ni día.
  getFechaResultado(r: ResultadoExterno): string {
    if (!r.fecha) { return 'Sin fecha'; }
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(r.fecha);
    const texto = m ? m[3] + '/' + m[2] + '/' + m[1] : r.fecha;
    return r.tipoFecha === 'DETECCION' ? texto + ' (detección)' : texto;
  }

  // Las fuentes del perfil salen de lo seleccionado en los pasos 1 y 3
  private construirFuentes(hechoId: string): void {
    const a = this.asistente;
    if (!a) { return; }
    const m = this.getMaterial(hechoId);
    const candidatas = [
      ...a.fuentes,
      ...(m?.referenciasPlan ?? []).filter(r => a.planIds.includes(r.id) && r.tipo !== 'Referencia')
        .map(r => ({ nombre: r.descripcion, nivel: r.nivel })),
      ...a.resultados.filter(r => a.externosIds.includes(r.id))
        .map(r => ({ nombre: r.fuente, nivel: r.nivel }))
    ];
    const vistos = new Set<string>();
    const nuevas: FuenteBusqueda[] = [];
    for (const c of candidatas) {
      if (vistos.has(c.nombre)) { continue; }
      vistos.add(c.nombre);
      const previa = a.fuentes.find(f => f.nombre === c.nombre);
      nuevas.push({ nombre: c.nombre, nivel: c.nivel, principal: previa ? previa.principal : false });
    }
    if (nuevas.length > 0 && !nuevas.some(f => f.principal)) {
      (nuevas.find(f => f.nivel === 'OFICIAL') ?? nuevas[0]).principal = true;
    }
    a.fuentes = nuevas;
  }

  marcarPrincipal(fuente: FuenteBusqueda): void {
    this.asistente?.fuentes.forEach(f => f.principal = (f === fuente));
  }

  get puedeConfigurar(): boolean {
    const a = this.asistente;
    return !!a && !!a.fuente.trim() && a.niveles.length > 0 && !!a.informacionRequerida.trim() && !!a.acceso.trim()
      && !!a.ecuacion.trim() && !!a.frecuencia.trim() && !!a.pertinencia.trim();
  }
  guardandoPerfilSimple = false;
  captarSeleccion(): void {
    const a = this.asistente;
    if (!a || !this.hechoActivoId || this.guardandoPerfilSimple) { return; }
    if (a.fuente.trim() && a.fuente !== 'POR_DEFINIR' && !a.fuentes.some(f => f.nombre === a.fuente.trim())) {
      a.fuentes.unshift({ nombre: a.fuente.trim(), nivel: a.niveles[0] || 'OFICIAL', principal: !a.fuentes.length });
    }
    a.ecuacion = a.ecuacion.trim() || a.terminos.trim() || this.hechoActivo?.descripcion || '';
    a.acceso = a.acceso.trim() || 'Consulta de fuentes configuradas';
    a.frecuencia = a.frecuencia.trim() || 'POR_DEFINIR';
    a.pertinencia = a.pertinencia.trim() || 'Relación con el hecho precursor; pendiente de valoración técnica';
    this.configurarEnOnp();
  }
  registrarResultado(r: ResultadoExterno): void {
    this.abrirModalEvidencia();
    this.nuevaEvidencia.trazabilidad = r.trazabilidad;
    this.nuevaEvidencia.fuente = r.fuente;
    this.nuevaEvidencia.nivelFuente = r.nivel;
    this.nuevaEvidencia.enlace = r.url || '';
    this.nuevaEvidencia.periodoReferencia = r.tipoFecha === 'DETECCION' ? '' : (r.fecha || '');
    this.nuevaEvidencia.hallazgo = r.titulo + (r.fragmento ? '\n' + r.fragmento : '');
    this.nuevaEvidencia.origen = r.nivel === 'OFICIAL' ? 'OFICIAL' : r.nivel === 'CIENTIFICA' ? 'CIENTIFICA' : 'ABIERTA';
  }
  registrarInterno(titulo: string, detalle: string): void {
    this.abrirModalEvidencia();
    this.nuevaEvidencia.fuente = 'ONP (datos de prueba)';
    this.nuevaEvidencia.hallazgo = titulo + '\n' + detalle;
    this.nuevaEvidencia.origen = 'MANUAL';
  }
  configurarEnOnp(): void {
    const a = this.asistente;
    const cap = this.captacion;
    const hechoId = this.hechoActivoId;
    if (!a || !cap || !hechoId || !this.puedeConfigurar) { return; }
    const perfil: PerfilBusqueda = {
      hechoId,
      indicador: a.indicador.trim() || "POR_DEFINIR", lineaBase: a.lineaBase.trim() || "POR_DEFINIR", umbral: a.umbral.trim() || "POR_DEFINIR", fuente: a.fuente.trim() || "POR_DEFINIR",
      modalidad: a.modalidad,
      informacionRequerida: a.informacionRequerida.trim(),
      planIds: [...a.planIds], onpIds: [...a.onpIds], externosIds: [...a.externosIds],
      fuentes: a.fuentes.map(f => ({ ...f })),
      acceso: a.acceso.trim(),
      terminos: a.terminos.split(',').map(t => t.trim()).filter(t => !!t),
      ecuacion: a.ecuacion.trim(),
      filtros: a.filtros.trim(),
      mecanismo: a.mecanismo,
      frecuencia: a.frecuencia.trim(),
      pertinencia: a.pertinencia.trim()
    };
    const externos = a.resultados.filter(r => a.externosIds.includes(r.id));
    a.errorGuardado = '';
    this.guardandoPerfilSimple = true;
    this.catalogo.guardarPerfil(this.selectedRegion ?? '', perfil, externos).subscribe({
      next: guardado => {
        this.guardandoPerfilSimple = false;
        cap.perfiles = [...cap.perfiles.filter(p => p.hechoId !== hechoId), guardado];
        this.actualizarHechosVigilados();
        this.incorporarExternos(cap, hechoId, externos);
        if (this.asistente === a) { if (this.pasoCaptacion === 5) this.pestanaPaso2 = 'EVIDENCIA'; else a.errorGuardado = ''; }
      },
      error: (err: Error) => { this.guardandoPerfilSimple = false; a.errorGuardado = err.message; }
    });
  }

  // Los resultados externos elegidos pasan a formar parte del material del hecho
  private incorporarExternos(cap: CapturaTerritorio, hechoId: string, externos: ResultadoExterno[]): void {
    let m: MaterialBusqueda | undefined = cap.material.find(x => x.hechoId === hechoId);
    if (!m) {
      m = { hechoId, referenciasPlan: [], antecedentesOnp: [], resultadosExternos: [] };
      cap.material = [...cap.material, m];
    }
    const existentes = new Set(m.resultadosExternos.map(r => r.id));
    m.resultadosExternos = [...m.resultadosExternos, ...externos.filter(r => !existentes.has(r.id))];
  }

  // ---- Etapa 2: captar y registrar evidencia ----
  contarDireccion(hechoId: string, d: DireccionSenal): number {
    return this.getEvidencias(hechoId).filter(e => e.direccion === d).length;
  }

  contarIndependientes(hechoId: string): number {
    return this.getEvidencias(hechoId).filter(e => e.origen === 'OFICIAL').length;
  }

  private evidenciaVacia() {
    return {
      periodoReferencia: '',
      hallazgo: '',
      valorIndicador: '',
      fuente: '',
      nivelFuente: 'OFICIAL' as NivelFuente,
      origen: 'MANUAL' as OrigenEvidencia,
      confianza: 'POR_DEFINIR' as 'ALTA' | 'MEDIA' | 'BAJA' | 'POR_DEFINIR',
      enlace: '',
      mecanismo: 'MANUAL' as MecanismoCaptacion,
      direccion: 'INCIERTA' as DireccionSenal,
      trazabilidad: undefined as ResultadoExterno['trazabilidad']
    };
  }

  evidenciaEnEdicion: EvidenciaCaptada | null = null;
  operandoEvidencia = false;
  editarEvidencia(e: EvidenciaCaptada): void {
    if (this.operandoEvidencia) return;
    this.evidenciaEnEdicion = e;
    this.nuevaEvidencia = {...this.evidenciaVacia(), ...e, valorIndicador: e.valorIndicador ?? '', confianza: e.confianza ?? 'POR_DEFINIR'};
    this.errorEvidencia = '';
    this.mostrarModalEvidencia = true;
  }
  eliminarEvidencia(e: EvidenciaCaptada): void {
    const cap = this.captacion, region = this.selectedRegion;
    if (!cap || !region || this.operandoEvidencia || !window.confirm('¿Eliminar esta evidencia? La valoración deberá revisarse.')) return;
    this.operandoEvidencia = true;
    this.catalogo.eliminarEvidencia(region, e.id).subscribe({
      next: () => {
        this.operandoEvidencia = false;
        cap.evidencias = cap.evidencias.filter(x => x.id !== e.id);
        if (this.captacion !== cap) return;
        const v = this.getValoracion(e.hechoId);
        v.evidenciaIds = v.evidenciaIds.filter(i => i !== e.id);
        v.desactualizada = true;
        if (this.valoracionesGuardadas[e.hechoId]) this.valoracionesGuardadas[e.hechoId].desactualizada = true;
        this.invalidarAlerta();
      }, error: (err: Error) => { this.operandoEvidencia = false; window.alert(err.message); }
    });
  }
  abrirModalEvidencia(): void {
    this.evidenciaEnEdicion = null;
    this.nuevaEvidencia = this.evidenciaVacia();
    const perfil = this.hechoActivo ? this.getPerfil(this.hechoActivo.id) : undefined;
    const principal = perfil?.fuentes.find(f => f.principal);
    if (perfil) { this.nuevaEvidencia.mecanismo = perfil.mecanismo; }
    if (principal) { this.nuevaEvidencia.fuente = principal.nombre; this.nuevaEvidencia.nivelFuente = principal.nivel; }
    this.errorEvidencia = '';
    this.mostrarModalEvidencia = true;
  }

  cerrarModalEvidencia(): void {
    this.mostrarModalEvidencia = false;
  }

  guardarEvidencia(): void {
    const hecho = this.hechoActivo;
    const cap = this.captacion;
    const e = this.nuevaEvidencia;
    if ((!hecho && !this.evidenciaEnEdicion) || !cap || this.operandoEvidencia) { return; }
    if (!e.periodoReferencia.trim() || !e.hallazgo.trim() || !e.fuente.trim()) {
      this.errorEvidencia = 'Completa el periodo, el hallazgo y la fuente.';
      return;
    }
    const registro: EvidenciaCaptada = {
      id: this.evidenciaEnEdicion?.id ?? ('ev-' + Date.now()),
      hechoId: this.evidenciaEnEdicion?.hechoId ?? hecho!.id,
      fechaCaptacion: this.evidenciaEnEdicion?.fechaCaptacion ?? new Date().toISOString().slice(0, 10),
      periodoReferencia: e.periodoReferencia.trim(),
      hallazgo: e.hallazgo.trim(),
      valorIndicador: e.valorIndicador.trim() || undefined,
      fuente: e.fuente.trim(),
      nivelFuente: e.nivelFuente,
      origen: e.origen,
      confianza: e.confianza,
      enlace: e.enlace.trim(),
      mecanismo: e.mecanismo,
      direccion: e.direccion,
      ...(e.trazabilidad !== undefined ? { trazabilidad: e.trazabilidad } : {})
    };
    const editando = !!this.evidenciaEnEdicion;
    this.operandoEvidencia = true;
    (editando ? this.catalogo.editarEvidencia(this.selectedRegion ?? '', registro) : this.catalogo.guardarEvidencia(this.selectedRegion ?? '', registro)).subscribe({
      next: guardada => {
        this.operandoEvidencia = false;
        cap.evidencias = editando ? cap.evidencias.map(x => x.id === guardada.id ? guardada : x) : [...cap.evidencias, guardada];
        if (this.captacion !== cap) return;
        if (this.valoraciones[registro.hechoId]) { this.valoraciones[registro.hechoId].desactualizada = true; }
        if (this.valoracionesGuardadas[registro.hechoId]) { this.valoracionesGuardadas[registro.hechoId].desactualizada = true; }
        this.invalidarAlerta();
        this.cerrarModalEvidencia();
        this.pestanaPaso2 = 'EVIDENCIA';
      },
      error: (err: Error) => { this.operandoEvidencia = false; this.errorEvidencia = 'No se pudo guardar la evidencia. ' + err.message; }
    });
  }

  // ---- Complementaria: escaneo del horizonte ----
  getSenales(): SenalHorizonte[] {
    return this.captacion?.senales ?? [];
  }

  getEtiquetaEstadoSenal(s: SenalHorizonte): string {
    switch (s.estado) {
      case 'PROPUESTA': return 'Enviada al Paso 1';
      case 'EN_OBSERVACION': return 'En observación';
      default: return 'Nueva';
    }
  }

  agregarSenal(): void {
    const cap = this.captacion;
    if (!cap || !this.nuevaSenal.titulo.trim()) { return; }
    const senal: SenalHorizonte = {
      id: 'sh-' + Date.now(),
      fecha: new Date().toISOString().slice(0, 10),
      titulo: this.nuevaSenal.titulo.trim(),
      fuente: this.nuevaSenal.fuente.trim() || 'Sin especificar',
      estado: 'NUEVA'
    };
    this.catalogo.guardarSenal(this.selectedRegion ?? '', senal).subscribe({
      next: guardada => {
        cap.senales = [...cap.senales, guardada];
        this.nuevaSenal = { titulo: '', fuente: '' };
      },
      error: (err: Error) => { this.errorServicio = 'No se pudo guardar la señal. ' + err.message; }
    });
  }

  // Primero se evalúa técnicamente (relevancia, persistencia, impacto); recién después se decide
  abrirEvaluacion(senal: SenalHorizonte): void {
    this.senalEvaluando = senal;
    this.evalDraft = senal.evaluacion ? { ...senal.evaluacion } : { relevancia: 'MEDIA', persistencia: 'MEDIA', impacto: 'MEDIA' };
  }

  cancelarEvaluacion(): void {
    this.senalEvaluando = null;
  }

  guardarEvaluacion(proponer: boolean): void {
    const s = this.senalEvaluando;
    if (!s) { return; }
    s.evaluacion = { ...this.evalDraft };
    s.estado = proponer ? 'PROPUESTA' : 'EN_OBSERVACION';
    this.senalEvaluando = null;
    this.catalogo.actualizarSenal(this.selectedRegion ?? '', s).subscribe({
      error: (err: Error) => { this.errorServicio = 'No se pudo guardar la evaluación de la señal. ' + err.message; }
    });
    if (proponer) {
      this.senalEnRevision = s;     // se devuelve a la Fase 1 para analizar su vínculo con los escenarios
      this.pasoActivo = 0;
    }
  }

  heroSlides: HeroSlide[] = [
    {
      image: 'assets/img/A3IXVw9IKvScqsYSMQl-o0zv.png',
      title: 'Aumento del acceso seguro a agua y saneamiento en Amazonas',
      subtitle: 'Escenarios del Plan Estratégico de Desarrollo Nacional',
    },
    {
      image: 'assets/img/tbiiZTH0aN88k81XDBQgKllY.png',
      title: 'Aumento de logros educativos en Cajamarca',
      subtitle: 'Escenarios del Perú al 2050',
    },
  ];

  // =====================================================================
  // FASE 3: inteligencia, valoración técnica y comunicación de alertas
  // =====================================================================
  readonly estados: EstadoHecho[] = ['PENDIENTE', 'VERDE', 'AMARILLO', 'NARANJA', 'ROJO'];
  readonly situaciones: SituacionEscenario[] = ['En vigilancia – evaluación parcial', 'Sin cambio concluyente', 'Aproximación', 'Alejamiento', 'Transformación', 'Materialización'];
  readonly acciones = ['Mantener', 'Verificar', 'Intensificar', 'Escalar para revisión institucional'];
  readonly formatoUrl = 'assets/formatos/Formato_retroalimentacion_vigilancia_estrategica_ONP.xlsx';
  valoraciones: Record<string, ValoracionHecho> = {};
  valoracionesGuardadas: Record<string, ValoracionHecho> = {};   // lo último que confirmó el servidor
  mensajeValoracion: Record<string, { texto: string; error: boolean }> = {};
  guardandoValoracion: string | null = null;
  guardandoAlerta = false;
  alerta: AlertaVigilancia | null = null;
  resultado: AlertaVigilancia | null = null;
  borrador = this.nuevoBorrador();
  errorAnalisis = '';
  errorExcel = '';
  exportando = false;
  elementoSeleccionado: ElementoFuturo | null = null;

  private nuevoBorrador(): AlertaVigilancia {
    return { id: '', nivel: 'PENDIENTE', situacion: 'En vigilancia – evaluación parcial', corte: '', interpretacion: '', accion: 'Verificar', fecha: '' };
  }
  private limpiarAnalisis(): void {
    this.valoraciones = {};
    this.borrador = this.nuevoBorrador();
    this.errorAnalisis = '';
    this.errorExcel = '';
    this.invalidarAlerta();
    this.mensajeValoracion = {};
  }
  invalidarAlerta(): void { this.alerta = null; this.resultado = null; this.elementoSeleccionado = null; }
  get puedeIrAPaso3(): boolean { return !!this.fichaVigilada; }
  get puedeIrAPaso4(): boolean { return !!this.fichaVigilada; }
  getValoracion(id: string): ValoracionHecho {
    if (!this.valoraciones[id]) {
      this.valoraciones[id] = { estado: 'PENDIENTE', evidenciaIds: [], justificacion: '', ruptura: false, actualizacion: '' };
    }
    return this.valoraciones[id];
  }
  alternarEvidenciaValorada(id: string, evidenciaId: string, checked: boolean): void {
    const v = this.getValoracion(id);
    v.evidenciaIds = checked ? [...new Set([...v.evidenciaIds, evidenciaId])] : v.evidenciaIds.filter(x => x !== evidenciaId);
    this.invalidarAlerta();
  }
  guardarValoracion(hechoId: string): void {
    if (this.guardandoValoracion) { return; }
    const v = this.getValoracion(hechoId);
    const region = this.selectedRegion;
    if (!region || !this.hechosVigilados.some(h => h.id === hechoId)) { return; }
    this.guardandoValoracion = hechoId;
    delete this.mensajeValoracion[hechoId];
    this.catalogo.guardarValoracion(region, hechoId, JSON.parse(JSON.stringify({estado: v.estado, evidenciaIds: v.evidenciaIds, justificacion: v.justificacion, ruptura: v.ruptura, actualizacion: v.actualizacion}))).subscribe({
      next: guardada => {
        this.guardandoValoracion = null;
        if (this.selectedRegion !== region || this.valoraciones[hechoId] !== v) { return; }
        Object.assign(v, guardada);
        this.valoracionesGuardadas[hechoId] = JSON.parse(JSON.stringify(v));
        this.invalidarAlerta();
        this.mensajeValoracion[hechoId] = {
          texto: this.valoracionCompleta(hechoId) ? 'Valoración guardada.' : 'Borrador guardado. Aún no cuenta como valoración completa.',
          error: false
        };
      },
      error: (err: Error) => {
        this.guardandoValoracion = null;
        this.mensajeValoracion[hechoId] = { texto: err.message, error: true };
      }
    });
  }
  evidenciaValorada(id: string, evidenciaId: string): boolean { return this.getValoracion(id).evidenciaIds.includes(evidenciaId); }
  faltantesValoracion(id: string): string[] {
    const v = this.getValoracion(id);
    const faltan: string[] = [];
    if (v.estado === 'PENDIENTE') faltan.push('estado');

    if (!v.actualizacion.trim()) faltan.push('corte');
    if (!v.justificacion.trim()) faltan.push('justificación técnica');
    const seleccion = this.getEvidencias(id).filter(e => v.evidenciaIds.includes(e.id));
    if (!seleccion.length) faltan.push('evidencia seleccionada');
    else if (!seleccion.some(e => e.confianza && e.confianza !== 'POR_DEFINIR')) faltan.push('definir la confianza de al menos una evidencia seleccionada (editar evidencia)');
    if (v.ruptura && v.estado !== 'ROJO') faltan.push('estado rojo para ruptura confirmada');
    return faltan;
  }
  valoracionCompleta(id: string): boolean {
    const v = this.getValoracion(id);
    return !!this.valoracionesGuardadas[id] && this.valoracionSinCambios(id) && !v.desactualizada && !this.faltantesValoracion(id).length;
  }
  estadoHecho(id: string): EstadoHecho { return this.valoracionCompleta(id) ? this.getValoracion(id).estado : 'PENDIENTE'; }
  get totalValorados(): number { return this.hechosVigilados.filter(h => this.valoracionCompleta(h.id)).length; }
  get totalActivados(): number { return this.hechosVigilados.filter(h => ['AMARILLO', 'NARANJA', 'ROJO'].includes(this.estadoHecho(h.id))).length; }
  get tasaActivacion(): number | null {
    return (this.alerta ?? this.resultado)?.indicadores?.tasa_activacion ?? (this.totalValorados > 0 ? this.totalActivados / this.totalValorados : null);
  }
  get cobertura(): number | null { return (this.alerta ?? this.resultado)?.indicadores?.cobertura ?? (this.hechosVigilados.length ? this.totalValorados / this.hechosVigilados.length : null); }
  get intensidad(): number | null { const puntos: Record<string, number> = {VERDE:0, AMARILLO:1, NARANJA:2, ROJO:3, PENDIENTE:0}; return (this.alerta ?? this.resultado)?.indicadores?.intensidad ?? (this.totalValorados ? this.hechosVigilados.reduce((n,h) => n + puntos[this.estadoHecho(h.id)], 0) / (3 * this.totalValorados) : null); }
  get alertaCritica(): boolean { return this.hechosVigilados.some(h => this.valoracionCompleta(h.id) && (this.getValoracion(h.id).ruptura || this.estadoHecho(h.id) === 'ROJO')); }
  get etiquetaRevision(): string { return this.alertaCritica ? 'Revisión prioritaria por estado rojo o ruptura' : this.tasaActivacion === null ? 'Evaluación pendiente' : this.tasaActivacion > 0.5 || (this.intensidad ?? 0) >= 1/3 ? 'Requiere revisión integrada' : 'Revisar dirección de las señales'; }
  etiquetaEstado(e: NivelAlerta): string {
    return ({ VERDE: 'Verde', AMARILLO: 'Amarillo', AMBAR: 'Amarillo', NARANJA: 'Naranja', ROJO: 'Rojo', PENDIENTE: 'Pendiente' })[e];
  }
  valoracionSinCambios(id: string): boolean {
    const v = this.getValoracion(id), g = this.valoracionesGuardadas[id];
    const campos = (x: ValoracionHecho) => JSON.stringify([x.estado, [...x.evidenciaIds].sort(), x.justificacion, x.ruptura, x.actualizacion]);
    return g ? campos(v) === campos(g) : v.estado === 'PENDIENTE' && !v.evidenciaIds.length && !v.justificacion && !v.actualizacion && !v.ruptura ;
  }
  comunicarAlerta(emitir = true): void {
    this.errorAnalisis = '';
    const b = this.borrador;
    const ficha = this.fichaVigilada;
    if (!ficha || this.guardandoAlerta) { return; }
    const faltan: string[] = [];
    if (!this.totalValorados) faltan.push('al menos una valoración sustentada y guardada');
    if (emitir && b.nivel === 'PENDIENTE') faltan.push('nivel de alerta');
    if (!b.corte.trim()) faltan.push('corte');
    if (!b.interpretacion.trim()) faltan.push('interpretación');
    if (!b.accion) faltan.push('acción');
    if (faltan.length) { this.errorAnalisis = 'Falta: ' + faltan.join(', ') + '.'; return; }
    if (this.totalValorados !== this.hechosVigilados.length) b.situacion = 'En vigilancia – evaluación parcial';
    if (this.hechosVigilados.some(h => !this.valoracionSinCambios(h.id))) {
      this.errorAnalisis = 'Guarda las valoraciones modificadas antes de comunicar la alerta.'; return;
    }
    this.guardandoAlerta = true;
    this.catalogo.guardarAlerta(this.selectedRegion ?? '', ficha.id, { ...b, id: '', fecha: '', hechoIds: [...this.idsVigilados] }, emitir).subscribe({
      next: guardada => {
        this.guardandoAlerta = false;
        if (this.fichaVigilada === ficha) { this.resultado = guardada; if (emitir) this.alerta = guardada; }
      },
      error: (err: Error) => { this.guardandoAlerta = false; this.errorAnalisis = err.message; }
    });
  }
  // =====================================================================
  // FASE 4: se conserva el radar y se vincula con las valoraciones de Fase 3.
  // =====================================================================
  get elementos(): ElementoFuturo[] {
    const hs = this.hechosVigilados;
    const radios: Record<EstadoHecho, number> = { ROJO: 12, NARANJA: 38, AMARILLO: 65, VERDE: 88, PENDIENTE: 98 };
    return hs.map((h, i) => {
      const estado = this.estadoHecho(h.id);
      const v = this.getValoracion(h.id);
      const cat = this.getElemento(h.elementoId)?.categoria;
      return {
        id: h.id, titulo: h.descripcion, descripcion: estado === 'PENDIENTE' ? 'Valoración técnica pendiente.' : v.justificacion,
        tipo: cat === 'Tendencias' ? 'TENDENCIA' : cat === 'Oportunidades' ? 'OPORTUNIDAD' : cat === 'Riesgos' ? 'RIESGO' : 'EVENTO',
        territorio: this.selectedRegion ?? '', sector: this.fichaVigilada?.titulo ?? '', alerta: estado,
        distanciaCentro: radios[estado], anguloGrados: -90 + i * 360 / Math.max(1, hs.length)
      };
    });
  }
  retro = {decision: '', ajuste: 'SIN_AJUSTE', detalle: ''};
  mensajeRetro = '';
  importandoRetro = false;
  retroExcel: { referencia: string; campos: Record<string, string>; nombre: string } | null = null;
  readonly camposRetro = ['B5','B6','D6','B7','D7','B14','B15','B16','B17','B18','B19','B20','B21','B33','B34','B35','B36','B37','B38','B39','B40','B41','B42','B43','B47','B48','B49','B50','B51','B52','B53','B54','B57','D57','B58','D58','B59','D59'];
  async cargarRetroExcel(event: Event): Promise<void> {
    const input = event.target as HTMLInputElement;
    const archivo = input.files?.[0]; input.value = '';
    const f = this.fichaVigilada, al = this.alerta ?? this.resultado, territorio = this.selectedRegion;
    if (!archivo || !f || !al || !territorio || this.importandoRetro) return;
    this.retroExcel = null; this.mensajeRetro = ''; this.importandoRetro = true;
    try {
      if (!archivo.name.toLowerCase().endsWith('.xlsx') || archivo.size > 5 * 1024 * 1024) throw new Error('Seleccione un Excel .xlsx de hasta 5 MB.');
      const libro = new ExcelJS.Workbook(); await libro.xlsx.load(await archivo.arrayBuffer());
      const h = libro.getWorksheet('Fase4_Entidad'), r = libro.getWorksheet('Resultados_CEPLAN');
      if (!h || !r || h.getCell('B8').text !== f.id || h.getCell('D8').text !== al.id || r.getCell('B6').text !== territorio) throw new Error('El formato no corresponde al escenario, territorio y resultado actuales.');
      const campos: Record<string, string> = {};
      for (const c of this.camposRetro) {
        const celda = h.getCell(c);
        if (celda.formula) throw new Error('No se admiten fórmulas en los campos de respuesta: ' + c);
        campos[c] = celda.value instanceof Date ? celda.value.toISOString().slice(0,10) : celda.text.trim();
      }
      const obligatorios = ['B5','B6','D6','B7','D7','B14','B15','B16','B17','B19','B20','B21','B33','B34','B35','B36','B37','B38','B40','B41','B47','B48','B54'];
      const faltan = obligatorios.filter(c => !campos[c]);
      if (faltan.length) throw new Error('Complete las celdas: ' + faltan.join(', '));
      if (this.fichaVigilada !== f || (this.alerta ?? this.resultado) !== al || this.selectedRegion !== territorio) throw new Error('Cambió el contexto de vigilancia.');
      this.retroExcel = { referencia: al.id, campos, nombre: archivo.name };
      this.retro = { decision: campos['B34'], ajuste: 'SIN_AJUSTE', detalle: campos['B48'] };
      this.mensajeRetro = 'Excel leído. Revise la decisión y seleccione el ajuste antes de guardar.';
    } catch (e) { this.mensajeRetro = e instanceof Error ? e.message : 'No se pudo leer el Excel.'; }
    finally { this.importandoRetro = false; }
  }

  guardarRetro(): void {
    if (!this.selectedRegion || !this.fichaVigilada) return;
    const al = this.alerta ?? this.resultado;
    if (this.retroExcel && this.retroExcel.referencia !== al?.id) { this.mensajeRetro = 'El Excel corresponde a otro resultado.'; return; }
    this.catalogo.guardarRetroalimentacion(this.selectedRegion, this.fichaVigilada.id, { ...this.retro, referencia: al?.id, excel: this.retroExcel ?? undefined }).subscribe({
      next: () => { this.retroExcel = null; this.mensajeRetro = 'Retroalimentación registrada'; if (this.retro.ajuste === 'RETORNO_FASE_1') this.pasoActivo = 0; },
      error: (e) => this.mensajeRetro = e.error?.detail || 'No se pudo guardar la retroalimentación'
    });
  }
  fases: { numero: number; nombre: string; pasos: { nombre: string }[] }[] = [];
  tituloFase(n: number): string {
    const f = this.fases.find(x => x.numero === n);
    return f ? `Fase ${n}: ${f.nombre}` : `Fase ${n}`;
  }
  ngOnInit(): void {
    this.catalogo.obtenerProceso().subscribe({ next: r => this.fases = r.fases, error: () => { this.errorServicio = "No se pudo cargar la metodología del ONP"; } });
  }
  getPosicionX(item: ElementoFuturo): number { return 50 + item.distanciaCentro / 100 * 44 * Math.cos(item.anguloGrados * Math.PI / 180); }
  getPosicionY(item: ElementoFuturo): number { return 50 + item.distanciaCentro / 100 * 44 * Math.sin(item.anguloGrados * Math.PI / 180); }
  getClaseAlerta(alerta: NivelAlerta): string {
    return ({ ROJO: 'alerta-roja', AMBAR: 'alerta-amarilla', AMARILLO: 'alerta-amarilla', NARANJA: 'alerta-naranja', VERDE: 'alerta-verde', PENDIENTE: 'alerta-pendiente' })[alerta];
  }
  seleccionarElemento(item: ElementoFuturo): void { this.elementoSeleccionado = item; }
  trackRadar(_index: number, item: ElementoFuturo): string { return item.id; }

  // =====================================================================
  // EXPORTACIONES XLSX
  // =====================================================================
  private agregarHoja(libro: ExcelJS.Workbook, nombre: string, headers: string[], rows: (string | number | null | undefined)[][]): ExcelJS.Worksheet {
    const hoja = libro.addWorksheet(nombre);
    this.agregarTabla(hoja, 1, headers, rows);
    hoja.views = [{ state: 'frozen', ySplit: 1 }];
    hoja.autoFilter = { from: { row: 1, column: 1 }, to: { row: Math.max(1, rows.length + 1), column: headers.length } };
    headers.forEach((h, i) => hoja.getColumn(i + 1).width = Math.min(48, Math.max(16, h.length + 4)));
    return hoja;
  }
  private agregarTabla(hoja: ExcelJS.Worksheet, inicio: number, headers: string[], rows: (string | number | null | undefined)[][]): void {
    const cab = hoja.getRow(inicio);
    headers.forEach((h, i) => { const c = cab.getCell(i + 1); c.value = h; c.font = { bold: true, color: { argb: 'FFFFFFFF' } }; c.fill = { type: 'pattern', pattern: 'solid', fgColor: { argb: 'FF173B63' } }; c.alignment = { wrapText: true, vertical: 'middle' }; });
    cab.height = 32;
    rows.forEach((r, i) => { const fila = hoja.getRow(inicio + i + 1); r.forEach((v, j) => { const c = fila.getCell(j + 1); c.value = v ?? ''; c.alignment = { wrapText: true, vertical: 'top' }; }); fila.height = 60; });
  }
  private async guardarExcel(libro: ExcelJS.Workbook, nombre: string): Promise<void> {
    this.errorExcel = '';
    try {
      const buffer = await libro.xlsx.writeBuffer();
      const blob = new Blob([new Uint8Array(buffer)], { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a'); a.href = url; a.download = nombre; document.body.appendChild(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch { this.errorExcel = 'No se pudo generar el Excel. Intente nuevamente.'; }
  }
  private filasPerfiles(): string[][] {
    return this.hechosVigilados.map(h => { const p = this.getPerfil(h.id); return [h.id, h.descripcion, p?.modalidad ?? 'Pendiente', p?.informacionRequerida ?? '', p?.fuentes.map(f => f.nombre + ' (' + f.nivel + (f.principal ? ', principal' : '') + ')').join('; ') ?? '', p?.acceso ?? '', p?.ecuacion ?? '', p?.filtros ?? '', p?.mecanismo ?? '', p?.frecuencia ?? '', p?.pertinencia ?? '']; });
  }
  private filasEvidencias(): string[][] {
    return this.hechosVigilados.flatMap(h => this.getEvidencias(h.id).map(e => [h.id, e.id, e.fechaCaptacion, e.periodoReferencia, e.hallazgo, e.valorIndicador ?? '', e.fuente, e.enlace, e.nivelFuente, e.origen, e.mecanismo, e.direccion, this.valoracionCompleta(h.id) && this.evidenciaValorada(h.id, e.id) ? 'Seleccionada como sustento técnico' : 'Captada, sin validar']));
  }
  readonly headersPerfil = ['HP', 'Hecho precursor', 'Modalidad', 'Información requerida', 'Fuentes', 'Acceso', 'Ecuación', 'Filtros', 'Mecanismo', 'Frecuencia', 'Pertinencia'];
  readonly headersEvidencia = ['HP', 'ID evidencia', 'Fecha captación', 'Periodo', 'Hallazgo', 'Valor', 'Fuente', 'Enlace', 'Nivel', 'Origen', 'Mecanismo', 'Dirección', 'Estado de revisión'];
  async descargarCaptacion(): Promise<void> {
    if (!this.fichaVigilada) { return; }
    const libro = new ExcelJS.Workbook();
    this.agregarHoja(libro, 'Contexto', ['Territorio', 'Escenario', 'Instrumento', 'Nota'], [[this.selectedRegion, this.fichaVigilada.titulo, this.getDisenoEscenario(this.fichaVigilada)?.instrumento, 'Prototipo con datos de ejemplo']]);
    this.agregarHoja(libro, 'Perfiles', this.headersPerfil, this.filasPerfiles());
    this.agregarHoja(libro, 'Evidencias', this.headersEvidencia, this.filasEvidencias());
    this.agregarHoja(libro, 'Escaneo del horizonte', ['ID', 'Fecha', 'Título', 'Descripción', 'Fuente', 'Estado', 'Relevancia', 'Persistencia', 'Impacto'], this.getSenales().map(s => [s.id, s.fecha, s.titulo, s.descripcion, s.fuente, s.estado, s.evaluacion?.relevancia, s.evaluacion?.persistencia, s.evaluacion?.impacto]));
    await this.guardarExcel(libro, 'matriz-busqueda-captacion.xlsx');
  }
  private agregarIndicadores(libro: ExcelJS.Workbook): void {
    const hoja = this.agregarHoja(libro, 'Indicadores', ['Indicador', 'Valor'], [
      ['Hechos vigilados', this.hechosVigilados.length], ['Hechos evaluables', this.totalValorados],
      ['Hechos activados', this.totalActivados], ['Cobertura', this.cobertura ?? 'N/D'],
      ['Activación', this.tasaActivacion ?? 'N/D'], ['Intensidad', this.intensidad ?? 'N/D']]);
    [5, 6, 7].forEach(r => hoja.getCell('B' + r).numFmt = '0.00%');
  }
  async exportarReporte(): Promise<void> {
    if (!this.fichaVigilada) { return; }
    const libro = new ExcelJS.Workbook();
    this.agregarHoja(libro, 'Radar', ['Escenario', 'HP', 'Hecho precursor', 'Territorio', 'Estado', 'Interpretación', 'Posición radial (visual)'], this.elementos.map(e => [this.fichaVigilada?.titulo, e.id, e.titulo, e.territorio, this.etiquetaEstado(e.alerta), e.descripcion, e.distanciaCentro]));
    this.agregarIndicadores(libro);
    await this.guardarExcel(libro, 'reporte-radar-vigilancia.xlsx');
  }
  async descargarRetroalimentacion(): Promise<void> {
    const alerta = this.alerta ?? this.resultado, f = this.fichaVigilada;
    if (!alerta || !f || this.exportando) { return; }
    this.exportando = true; this.errorExcel = '';
    try {
      // Se parte del archivo institucional, no se renombra otro formato a .xlsx.
      const respuesta = await fetch(this.formatoUrl);
      if (!respuesta.ok) { throw new Error('Formato no disponible'); }
      const libro = new ExcelJS.Workbook();
      await libro.xlsx.load(await respuesta.arrayBuffer());
      const hoja = libro.getWorksheet('Resultados_CEPLAN');
      const entidad = libro.getWorksheet('Fase4_Entidad');
      if (!hoja || !entidad) { throw new Error('Formato incompatible'); }
      if ((this.alerta ?? this.resultado) !== alerta || this.fichaVigilada !== f) { throw new Error('El contexto de vigilancia cambió'); }
      const d = this.getDisenoEscenario(f);
      const hs = this.hechosVigilados;
      const set = (cell: string, value: string | number) => { hoja.getCell(cell).value = value; };
      set('B5', d?.instrumento ?? ''); set('F5', f.titulo); set('B6', this.selectedRegion ?? ''); set('F6', alerta.corte); set('B7', f.id); set('F7', alerta.id);
      // El formato original tiene dos fichas detalladas y cinco filas de matriz.
      // Se reemplazan TODOS los ejemplos; el detalle completo se añade debajo.
      const priorizados = [...hs].sort((a, b) => Number(this.valoracionCompleta(b.id)) - Number(this.valoracionCompleta(a.id)));
      [0, 1].forEach(i => {
        const h = priorizados[i], base = i === 0 ? 11 : 17, cap = i === 0 ? 23 : 29, ev = h ? this.getEvidencias(h.id) : [];
        const v = h ? this.getValoracion(h.id) : null, seleccion = ev.filter(e => v?.evidenciaIds.includes(e.id));
        const perfil = h ? this.getPerfil(h.id) : undefined;
        set('B' + base, h ? this.getTituloElemento(h.elementoId) : ''); set('F' + base, h ? this.getElemento(h.elementoId)?.categoria ?? '' : '');
        set('B' + (base + 1), h ? h.id + ' · ' + h.descripcion : ''); set('F' + (base + 1), h?.tipo ?? ''); set('B' + (base + 2), h?.indicador ?? ''); set('F' + (base + 2), h?.periodicidad ?? ''); set('B' + (base + 3), h?.fuente ?? ''); set('F' + (base + 3), h?.umbral ?? '');
        set('A' + cap, h ? h.id : 'Hecho no disponible'); set('B' + (cap + 1), perfil?.informacionRequerida ?? ''); set('F' + (cap + 1), perfil?.acceso ?? '');
        set('B' + (cap + 2), seleccion[0]?.valorIndicador ?? seleccion[0]?.hallazgo ?? 'Sin evidencia seleccionada'); set('F' + (cap + 2), seleccion[1]?.valorIndicador ?? seleccion[1]?.hallazgo ?? '');
        set('B' + (cap + 3), seleccion[0]?.hallazgo ?? ''); set('F' + (cap + 3), v?.justificacion ?? '');
        set('A' + (cap + 4), 'Fuente principal'); set('E' + (cap + 4), 'Fuente complementaria'); set('B' + (cap + 4), seleccion[0]?.enlace ?? ''); set('F' + (cap + 4), seleccion[1]?.enlace ?? '');
        const r = i === 0 ? 38 : 42;
        set('A' + r, 'Estado ' + (h?.id ?? '')); set('B' + r, h ? this.etiquetaEstado(this.estadoHecho(h.id)) : ''); set('F' + r, alerta.situacion);
        set('B' + (r + 1), v?.justificacion ?? ''); set('F' + (r + 1), alerta.accion); set('B' + (r + 2), h && this.valoracionCompleta(h.id) ? (v?.ruptura ? 'Identificado' : 'No identificado') : 'Pendiente'); set('F' + (r + 2), v?.actualizacion ?? '');
      });
      set('G47', 'Justificación');
      for (let i = 0; i < 5; i++) {
        const h = hs[i], r = 48 + i;
        const v = h ? this.getValoracion(h.id) : null, estado = h ? this.estadoHecho(h.id) : 'PENDIENTE';
        const ev = h ? this.getEvidencias(h.id).filter(e => v?.evidenciaIds.includes(e.id)) : [];
        set('A' + r, h?.id ?? ''); set('B' + r, h?.descripcion ?? ''); set('C' + r, h?.indicador ?? ''); set('D' + r, ev.map(e => e.valorIndicador ?? e.hallazgo).join('; ')); set('E' + r, h ? this.etiquetaEstado(estado) : ''); set('G' + r, v?.justificacion ?? ''); set('H' + r, h ? 'PROTOTIPO · verificar fuente' : '');
        hoja.getCell('F' + r).value = { formula: `IF(A${r}="","",IF(E${r}="Pendiente","Pendiente",IF(OR(E${r}="Amarillo",E${r}="Naranja",E${r}="Rojo"),"Sí","No")))`, result: !h ? '' : estado === 'PENDIENTE' ? 'Pendiente' : estado === 'VERDE' ? 'No' : 'Sí' };
        // No conservar colores de estados ilustrativos de la plantilla.
        hoja.getCell('E' + r).fill = { type: 'pattern', pattern: 'solid', fgColor: { argb: ({ VERDE: 'FFD1FAE5', AMARILLO: 'FFFEF3C7', NARANJA: 'FFFED7AA', ROJO: 'FFFECACA', PENDIENTE: 'FFE2E8F0' })[estado] } };
      }
      // Matriz de resumen limitada al diseño actual (4 HP); detalle ampliable más abajo.
      set('B56', hs.length); set('B57', this.totalActivados); set('E56', 'Total de hechos del escenario seleccionado.'); set('E57', 'Amarillo, naranja o rojo; excluye pendientes.');
      if (this.tasaActivacion === null) { set('B58', 'N/D'); set('B61', 'Evaluación parcial'); }
      else { hoja.getCell('B58').value = this.tasaActivacion; hoja.getCell('B58').numFmt = '0.0%'; set('B61', 'POR_DEFINIR'); }
      set('E58', 'Tasa descriptiva; no es probabilidad. Denominador: hechos evaluables, incluso con cobertura parcial.'); set('B62', alerta.situacion); set('E62', alerta.interpretacion); set('B63', alerta.accion); set('E63', this.etiquetaRevision);
      set('A65', this.alerta ? 'Alerta registrada en el prototipo; difusión institucional pendiente.' : 'Resultados de vigilancia sin alerta emitida.');
      set('A71', (this.alerta ? 'Alerta registrada: ' : 'Resultado sin alerta: ') + this.etiquetaEstado(alerta.nivel) + ' · ' + alerta.fecha + ' · ' + alerta.id);
      this.agregarTabla(hoja, 73, ['HP', 'Elemento de futuro', 'Tipo', 'Hecho precursor', 'Indicador', 'Línea base', 'Fuente', 'Periodicidad', 'Umbral'], hs.map(h => [h.id, this.getTituloElemento(h.elementoId), h.tipo, h.descripcion, h.indicador, h.lineaBase, h.fuente, h.periodicidad, h.umbral]));
      let pos = 75 + hs.length;
      this.agregarTabla(hoja, pos, this.headersPerfil, this.filasPerfiles()); pos += this.filasPerfiles().length + 3;
      this.agregarTabla(hoja, pos, this.headersEvidencia, this.filasEvidencias()); pos += this.filasEvidencias().length + 3;
      this.agregarTabla(hoja, pos, ['HP', 'Estado', 'Evidencia seleccionada (IDs)', 'Justificación', 'Ruptura', 'Corte'], hs.map(h => { const v = this.getValoracion(h.id); return [h.id, this.etiquetaEstado(this.estadoHecho(h.id)), v.evidenciaIds.join('; '), v.justificacion, this.valoracionCompleta(h.id) ? (v.ruptura ? 'Sí' : 'No') : 'Pendiente', v.actualizacion]; }));
      for (let i = 9; i <= 13; i++) { hoja.getColumn(i).width = 28; }
      entidad.getCell('D5').value = d?.instrumento ?? ''; entidad.getCell('B8').value = f.id; entidad.getCell('D8').value = alerta.id;
      // Completar también los campos marcados obligatorios omitidos en la fórmula original.
      const obligatorios = ['B5', 'B6', 'D6', 'B7', 'D7', 'B14', 'B15', 'B16', 'B17', 'B19', 'B20', 'B21', 'B33', 'B34', 'B35', 'B36', 'B37', 'B38', 'B40', 'B41', 'B47', 'B48', 'B54'];
      entidad.getCell('B10').value = { formula: `IF(AND(${obligatorios.map(c => c + '<>""').join(',')}),"LISTO PARA CARGAR","PENDIENTE DE COMPLETAR")`, result: 'PENDIENTE DE COMPLETAR' };
      const carga = libro.getWorksheet('Carga_ONP');
      if (carga) {
        for (let i = 1; i <= 41; i++) {
          const c = carga.getRow(5).getCell(i), val = c.value;
          if (val && typeof val === 'object' && 'formula' in val && typeof val.formula === 'string') {
            c.value = { formula: `IF(${val.formula}="","",${val.formula})`, result: '' };
          }
        }
      }
      const guia = libro.getWorksheet('Guia');
      if (guia) { guia.getCell('D16').value = 'Complete Fase4_Entidad y cargue el mismo archivo en el módulo de vigilancia.'; }
      this.agregarIndicadores(libro);
      libro.calcProperties.fullCalcOnLoad = true;
      await this.guardarExcel(libro, 'Formato_retroalimentacion_vigilancia_estrategica_ONP.xlsx');
    } catch { this.errorExcel = 'No se pudo preparar el formato. Comprueba que el Excel original esté en assets/formatos.'; }
    finally { this.exportando = false; }
  }
}
