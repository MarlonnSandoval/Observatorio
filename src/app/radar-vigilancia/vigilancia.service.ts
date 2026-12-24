import { Injectable } from '@angular/core';
import { HttpClient, HttpErrorResponse, HttpParams } from '@angular/common/http';
import { Observable, of, throwError } from 'rxjs';
import { catchError, map } from 'rxjs/operators';
import { ARTICLES_DATABASE } from './articles-database.data';
import { VIGILANCIA_API_URL, VIGILANCIA_USAR_MOCK } from './vigilancia.config';
import { VIGILANCIA_CAPTACION, VIGILANCIA_DISENO } from './vigilancia.mock';
import {
  AntecedenteOnp, CapturaTerritorio, CATEGORIAS_VIG, DisenoTerritorio, EvidenciaCaptada, FichaCatalogo, NivelFuente,
  PerfilBusqueda, ResultadoBusqueda, ResultadoExterno, SenalHorizonte, AlertaVigilancia, ValoracionHecho
} from './radar-item.model';

/** Parámetros de la búsqueda abierta (paso 3 del asistente). */
export interface ParametrosBusqueda {
  q: string;
  niveles: NivelFuente[];
  hechoId?: string;
  territorio?: string;
  desde?: string;            // yyyy-MM-dd
  hasta?: string;            // yyyy-MM-dd
  limitePorFuente?: number;
}

// Forma de la respuesta actual de GET /api/vigilancia/buscar (main.py)
interface ItemBusquedaApi {
  consulta_utilizada?: string; conector?: string; fecha_recuperacion?: string; puntaje?: number; motivos?: string[];
  id: string;
  titulo: string;
  fuente: string;
  url: string;
  doi: string | null;
  fecha: string | null;
  tipo_fecha: 'PUBLICACION' | 'DETECCION' | 'DESCONOCIDA';
  fragmento: string;
  nivel: NivelFuente;
}
interface RespuestaBusquedaApi {
  total: number;
  items: ItemBusquedaApi[];
  errores_fuentes: { fuente: string; error: string; http: number | null }[];
  avisos: { fuente: string; aviso: string }[];
}

const clonar = <T>(v: T): T => JSON.parse(JSON.stringify(v)) as T;

/**
 * Servicio único del módulo de vigilancia.
 * - Catálogo de fichas: sigue saliendo de ARTICLES_DATABASE (frontend).
 * - Diseño, captación y guardados: mock o backend, según VIGILANCIA_USAR_MOCK.
 * - Búsqueda externa: siempre al backend.
 */
@Injectable({ providedIn: 'root' })
export class VigilanciaService {

  pdrcCatalogo(territorio: string) { return this.http.get<any>(`${VIGILANCIA_API_URL}/pdrc/catalogo`, {params: {territorio}}); }
  pdrcRecuperar(id: string) { return this.http.get<any>(`${VIGILANCIA_API_URL}/pdrc/${id}`); }
  pdrcRegistrar(id: string, territorio: string, horizonte: string) { return this.http.post<any>(`${VIGILANCIA_API_URL}/pdrc/${id}/vincular`, {territorio, horizonte}); }
  pdrcArchivo(file: File) { return this.http.post<any>(`${VIGILANCIA_API_URL}/pdrc/archivo`, file, {params: {nombre: file.name}}); }
  pdrcEnlace(url: string) { return this.http.post<any>(`${VIGILANCIA_API_URL}/pdrc/enlace`, {url}); }
  pdrcBuscar(id: string, q: string) { return this.http.get<any>(`${VIGILANCIA_API_URL}/pdrc/${id}/buscar`, {params: {q}}); }
  constructor(private http: HttpClient) { }

  private ruta(...partes: string[]): string {
    return [VIGILANCIA_API_URL, ...partes.map(p => encodeURIComponent(p))].join('/');
  }

  private nullSi404<T>(e: HttpErrorResponse): Observable<T | null> {
    return e.status === 404 ? of(null) : throwError(() => e);
  }

  /** Convierte un error HTTP en un Error con mensaje legible para mostrar en pantalla. */
  private errorLegible(e: HttpErrorResponse): Observable<never> {
    const detalle = typeof e.error?.detail === 'string' ? e.error.detail : '';
    const mensaje = detalle
      || (e.status === 0 ? 'No hay conexión con el servicio de vigilancia.' : 'Error del servicio (HTTP ' + e.status + ').');
    return throwError(() => new Error(mensaje));
  }

  // ---------------- Catálogo (frontend) ----------------

  /** Síncrono: se usa para pintar el mapa. */
  tieneCatalogo(territorio: string): boolean {
    const reg = ARTICLES_DATABASE[territorio];
    return !!reg && CATEGORIAS_VIG.some(c => (reg[c]?.articulos?.length ?? 0) > 0);
  }

  /** Fichas existentes del territorio (tendencias, riesgos, oportunidades y escenarios). */
  getFichas(territorio: string): Observable<FichaCatalogo[]> {
    const reg = ARTICLES_DATABASE[territorio];
    const fichas: FichaCatalogo[] = [];
    const vistos = new Set<string>();
    if (reg) {
      for (const categoria of CATEGORIAS_VIG) {
        for (const a of reg[categoria]?.articulos ?? []) {
          const id = a.url.split('/').pop() ?? a.url;
          const clave = categoria + ':' + id;
          if (vistos.has(clave)) { continue; }   // el catálogo mock repite fichas
          vistos.add(clave);
          fichas.push({ id, categoria, titulo: a.titulo, tema: a.tema, resumen: a.resumen, url: a.url, periodo: a.periodo });
        }
      }
    }
    return of(fichas);
  }

  // ---------------- Fase 1 y 2: lectura ----------------

  /** Fase 1: diseño de vigilancia del territorio. null si no existe. */
  getDiseno(territorio: string): Observable<DisenoTerritorio | null> {
    if (VIGILANCIA_USAR_MOCK) {
      const d = VIGILANCIA_DISENO[territorio];
      return of(d ? clonar(d) : null);
    }
    return this.http.get<DisenoTerritorio>(this.ruta(territorio, 'diseno')).pipe(
      catchError((e: HttpErrorResponse) => this.nullSi404<DisenoTerritorio>(e))
    );
  }

  /** Fase 2: material de búsqueda, perfiles, evidencias y señales. null si no existe. */
  getCaptacion(territorio: string): Observable<CapturaTerritorio | null> {
    if (VIGILANCIA_USAR_MOCK) {
      const c = VIGILANCIA_CAPTACION[territorio];
      return of(c ? clonar(c) : null);
    }
    return this.http.get<CapturaTerritorio>(this.ruta(territorio, 'captacion')).pipe(
      catchError((e: HttpErrorResponse) => this.nullSi404<CapturaTerritorio>(e))
    );
  }

  // ---------------- Fase 2: escritura ----------------

  /** Guarda el perfil de búsqueda y los resultados externos que el analista incorporó. */
  guardarPerfil(territorio: string, perfil: PerfilBusqueda, externos: ResultadoExterno[] = []): Observable<PerfilBusqueda> {
    if (VIGILANCIA_USAR_MOCK) { return of(perfil); }
    return this.http.put<PerfilBusqueda>(this.ruta(territorio, 'perfiles', perfil.hechoId), { perfil, externos }).pipe(
      catchError((e: HttpErrorResponse) => this.errorLegible(e))
    );
  }

  guardarEvidencia(territorio: string, evidencia: EvidenciaCaptada): Observable<EvidenciaCaptada> {
    if (VIGILANCIA_USAR_MOCK) { return of(evidencia); }
    return this.http.post<EvidenciaCaptada>(this.ruta(territorio, 'evidencias'), evidencia).pipe(
      catchError((e: HttpErrorResponse) => this.errorLegible(e))
    );
  }

  editarEvidencia(territorio: string, evidencia: EvidenciaCaptada): Observable<EvidenciaCaptada> {
    if (VIGILANCIA_USAR_MOCK) { return of(evidencia); }
    return this.http.put<EvidenciaCaptada>(this.ruta(territorio, 'evidencias', evidencia.id), evidencia).pipe(catchError((e: HttpErrorResponse) => this.errorLegible(e)));
  }
  eliminarEvidencia(territorio: string, id: string): Observable<{id: string}> {
    if (VIGILANCIA_USAR_MOCK) { return of({id}); }
    return this.http.delete<{id: string}>(this.ruta(territorio, 'evidencias', id)).pipe(catchError((e: HttpErrorResponse) => this.errorLegible(e)));
  }

  guardarSenal(territorio: string, senal: SenalHorizonte): Observable<SenalHorizonte> {
    if (VIGILANCIA_USAR_MOCK) { return of(senal); }
    return this.http.post<SenalHorizonte>(this.ruta(territorio, 'senales'), senal).pipe(
      catchError((e: HttpErrorResponse) => this.errorLegible(e))
    );
  }

  /** Actualiza una señal existente (evaluación, estado). */
  actualizarSenal(territorio: string, senal: SenalHorizonte): Observable<SenalHorizonte> {
    if (VIGILANCIA_USAR_MOCK) { return of(senal); }
    return this.http.put<SenalHorizonte>(this.ruta(territorio, 'senales', senal.id), senal).pipe(
      catchError((e: HttpErrorResponse) => this.errorLegible(e))
    );
  }
  

  // ---------------- Fase 2: búsqueda abierta (siempre backend) ----------------

  guardarRetroalimentacion(territorio: string, escenario: string, cuerpo: {decision: string; ajuste: string; detalle: string; referencia?: string; excel?: {referencia: string; campos: Record<string, string>; nombre: string}}) {
    return this.http.post(this.ruta(territorio, 'escenarios', escenario, 'retroalimentacion'), cuerpo);
  }

  obtenerProceso(): Observable<{ fases: { numero: number; nombre: string; pasos: { nombre: string }[] }[] }> {
    return this.http.get<{ fases: { numero: number; nombre: string; pasos: { nombre: string }[] }[] }>(this.ruta('proceso'));
  }

  buscarOnp(territorio: string, hechoId: string) {
    return this.http.post<{items: AntecedenteOnp[]; avisos: string[]}>(this.ruta(territorio, 'buscar-onp', hechoId), {}).pipe(catchError((e: HttpErrorResponse) => this.errorLegible(e)));
  }

  buscarExternos(p: ParametrosBusqueda): Observable<ResultadoBusqueda> {
    let params = new HttpParams()
      .set('q', p.q)
      .set('limite_por_fuente', String(p.limitePorFuente ?? 10));
    p.niveles.forEach(n => { params = params.append('niveles', n); });
    if (p.territorio) { params = params.set('territorio', p.territorio); }
    if (p.hechoId) { params = params.set('hecho_id', p.hechoId); }
    if (p.desde) { params = params.set('desde', p.desde); }
    if (p.hasta) { params = params.set('hasta', p.hasta); }

    return this.http.get<RespuestaBusquedaApi>(this.ruta('buscar'), { params }).pipe(
      map(r => ({
        resultados: r.items.map<ResultadoExterno>(it => ({
          id: it.id,
          titulo: it.titulo,
          fuente: it.fuente,
          nivel: it.nivel,
          fecha: it.fecha ?? '',
          tipoFecha: it.tipo_fecha,
          fragmento: it.fragmento,
          url: it.url,
          trazabilidad: { consulta: it.consulta_utilizada, conector: it.conector, fechaCaptacion: it.fecha_recuperacion, puntaje: it.puntaje, motivos: it.motivos, fechaPublicacion: it.fecha, tipoFecha: it.tipo_fecha, fragmento: it.fragmento, url: it.url },
          doi: it.doi
        })),
        avisos: r.avisos.map(a => a.fuente + ': ' + a.aviso),
        errores: r.errores_fuentes.map(e => e.fuente + (e.http ? ' (HTTP ' + e.http + ')' : ' (' + e.error + ')'))
      })),
      catchError((e: HttpErrorResponse) => this.errorLegible(e))
    );
  }

    // ---------------- Fase 3 ----------------

  /** Valoraciones guardadas del territorio, por hecho. {} si no hay ninguna. */
  getValoraciones(territorio: string): Observable<Record<string, ValoracionHecho>> {
    if (VIGILANCIA_USAR_MOCK) { return of({}); }
    return this.http.get<Record<string, ValoracionHecho>>(this.ruta(territorio, 'valoraciones')).pipe(
      catchError((e: HttpErrorResponse) => this.errorLegible(e))
    );
  }

  guardarValoracion(territorio: string, hechoId: string, valoracion: ValoracionHecho): Observable<ValoracionHecho> {
    if (VIGILANCIA_USAR_MOCK) { return of({ ...valoracion, desactualizada: false }); }
    return this.http.put<ValoracionHecho>(this.ruta(territorio, 'valoraciones', hechoId), valoracion).pipe(
      catchError((e: HttpErrorResponse) => this.errorLegible(e))
    );
  }

  /** El servidor valida contra las valoraciones guardadas y asigna el id y la fecha. */
  guardarAlerta(territorio: string, escenarioId: string, borrador: AlertaVigilancia, emitir = true): Observable<AlertaVigilancia> {
    if (VIGILANCIA_USAR_MOCK) {
      return of({ ...borrador, id: 'DEMO-' + escenarioId + '-' + Date.now(), fecha: new Date().toISOString().slice(0, 10) });
    }
    return this.http.post<AlertaVigilancia>(this.ruta(territorio, 'escenarios', escenarioId, emitir ? 'alertas' : 'resultados'), borrador).pipe(
      catchError((e: HttpErrorResponse) => this.errorLegible(e))
    );
  }
}