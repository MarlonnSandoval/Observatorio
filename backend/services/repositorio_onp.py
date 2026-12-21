"""Recuperación local de fichas reales; nunca registra evidencia nueva."""
import hashlib
import json
import math
from collections import Counter
from pathlib import Path
from datetime import datetime, timezone
from services.relevancia import tokens

RAIZ = Path(__file__).resolve().parents[1] / 'data' / 'fichas_onp'

def buscar(ctx, limite=15):
    documentos = []
    avisos = []
    for ruta in sorted(RAIZ.glob('*.pdf')):
        try:
            import fitz
            meta = ruta.with_suffix('.json')
            m = json.loads(meta.read_text(encoding='utf-8')) if meta.exists() else {}
            with fitz.open(ruta) as pdf:
                for pagina in pdf:
                    texto = pagina.get_text().strip()
                    for i in range(0, len(texto), 1400):
                        fragmento = texto[max(0,i-150):i+1400].strip()
                        if fragmento:
                            documentos.append((ruta, m, pagina.number+1, i, fragmento, Counter(tokens(fragmento))))
        except Exception as exc:
            avisos.append(f'{ruta.name}: {type(exc).__name__}')
    if not documentos:
        return [], avisos + ['No hay fichas PDF con texto recuperable en data/fichas_onp.']
    consulta = set(ctx['vocabulario']) | set(tokens(' '.join(ctx['terminos'])))
    df = Counter(t for *_, c in documentos for t in c if t in consulta)
    promedio = sum(sum(d[-1].values()) for d in documentos)/len(documentos) or 1
    resultados = []
    for ruta,m,pag,i,frag,c in documentos:
        comunes = consulta & c.keys()
        if not comunes: continue
        score = sum(math.log(1+(len(documentos)-df[t]+.5)/(df[t]+.5))*c[t]*2.2/(c[t]+1.2*(.25+.75*sum(c.values())/promedio)) for t in comunes)
        clave = hashlib.sha256(f'{ruta.name}:{pag}:{i}:{frag}'.encode()).hexdigest()[:24]
        resultados.append(dict(id='onp-'+clave,tipo='Ficha',titulo=m.get('titulo',ruta.stem),detalle=frag,archivo=ruta.name,pagina=pag,url=m.get('url',''),fecha=m.get('fecha',''),fechaCaptacion=datetime.now(timezone.utc).isoformat(),consulta=' '.join(sorted(consulta)),puntaje=round(score,4),motivos=sorted(comunes),origen='ONP',estado='ANTECEDENTE'))
    return sorted(resultados,key=lambda x:x['puntaje'],reverse=True)[:limite], avisos
