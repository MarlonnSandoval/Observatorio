/** Configuración del módulo de vigilancia. */
export const VIGILANCIA_API_URL = '/api/vigilancia';   // el proxy de Angular lo redirige al backend

/**
 * true  = diseño, captación y guardados usan los datos de ejemplo (vigilancia.mock.ts) y no persisten.
 * false = todo va al backend. La búsqueda externa (buscarExternos) siempre va al backend.
 */
export const VIGILANCIA_USAR_MOCK: boolean = false;