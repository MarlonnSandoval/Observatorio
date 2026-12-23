/** Configuración del módulo de vigilancia. */
const ES_LOCAL = ['localhost', '127.0.0.1', '[::1]'].includes(window.location.hostname);

// En local se conserva el proxy de Angular; GitHub Pages usa Render.
export const VIGILANCIA_API_URL = ES_LOCAL
  ? '/api/vigilancia'
  : 'https://radar-vigilancia-backend.onrender.com/api/vigilancia';

/**
 * true  = diseño, captación y guardados usan los datos de ejemplo (vigilancia.mock.ts) y no persisten.
 * false = todo va al backend. La búsqueda externa (buscarExternos) siempre va al backend.
 */
export const VIGILANCIA_USAR_MOCK: boolean = false;