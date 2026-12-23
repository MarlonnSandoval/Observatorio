"""Control de procedencia y trazabilidad; no equivale a validacion tecnica."""
import json
import re
from pathlib import Path
from urllib.parse import urlsplit
from services.catalogo_fuentes import CATALOGO

RUTA = Path(__file__).resolve().parents[1] / 'data' / 'seed' / 'fuentes_autorizadas.json'

def catalogo():
    return json.loads(RUTA.read_text(encoding='utf-8'))

def coincide(url, sitio):
    try:
        p = urlsplit(url)
        host, _, ruta = sitio.lower().partition('/')
        if p.scheme not in ('http', 'https') or p.username or p.password or not p.hostname:
            return False
        if p.port not in (None, 80, 443):
            return False
        dominio = p.hostname.lower()
        return (dominio == host or dominio.endswith('.'+host)) and (not ruta or p.path.lower() == '/'+ruta or p.path.lower().startswith('/'+ruta+'/'))
    except (ValueError, TypeError):
        return False

def fuentes_tema(tema, nivel):
    return [f['dominio'] for f in catalogo() if f['activo'] and f['nivel'] == nivel and (tema in f['temas'] or 'general' in f['temas'])]

def evaluar(item):
    nivel = item.get('nivel_detalle', item.get('nivel'))
    fuentes = [f for f in catalogo() if coincide(item.get('url',''), f['dominio'])]
    activas = [f for f in fuentes if f['activo']]
    if fuentes and not activas:
        return 'FUENTE_INACTIVA', None
    compatibles = [f for f in activas if f['nivel'] == nivel]
    if compatibles:
        return 'FUENTE_REGISTRADA', compatibles[0]['dominio']
    if nivel in ('OFICIAL', 'OFICIAL_INTERNACIONAL') and item.get('enlace_intermediario') and coincide(item.get('url',''), 'news.google.com'):
        publicador = item.get('publicador_url','')
        if any(f['activo'] and f['nivel']==nivel and coincide(publicador, f['dominio']) for f in catalogo()):
            return 'REVISION_MANUAL', None
    if nivel in ('OFICIAL', 'OFICIAL_INTERNACIONAL'):
        return 'FUENTE_NO_AUTORIZADA', None
    return 'REVISION_MANUAL', None
