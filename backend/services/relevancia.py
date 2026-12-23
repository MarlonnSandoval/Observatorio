"""Contexto y ranking de candidatos, sin dependencias de FastAPI."""
import re
import unicodedata
import json

def _norm(s):
    return ''.join(c for c in unicodedata.normalize('NFD', str(s).lower()) if unicodedata.category(c) != 'Mn')

STOP = set('sobre para desde hasta entre como esta este estos estas donde cuando hecho precursor informacion datos alerta oficial comunicacion nueva nuevo potencial indicador casos fuente definir aumento incremento aparicion'.split())
def tokens(texto):
    return [t for t in re.findall(r'\b[a-z0-9]{3,}\b', _norm(texto)) if t not in STOP]

def contexto_hecho(diseno, captacion, hecho_id):
    h = next((h for h in diseno.get('hechos',[]) if h['id']==hecho_id),None)
    if h is None:
        raise ValueError(f"El hecho precursor '{hecho_id}' no existe en el diseño")
    p = next((p for p in captacion.get('perfiles',[]) if p['hechoId']==hecho_id),{})
    m = next((m for m in captacion.get('material',[]) if m['hechoId']==hecho_id),{})
    texto = ' '.join([h.get('descripcion',''),h.get('razonamiento',{}).get('manifestacion',''),h.get('indicador',''),h.get('umbral',''),json.dumps(m.get('antecedentesOnp',[]),ensure_ascii=False)])
    return dict(terminos=p.get('terminos',[]), vocabulario=set(tokens(' '.join([h.get('descripcion',''), h.get('razonamiento',{}).get('manifestacion',''), h.get('indicador','')]))), descripcion=h.get('descripcion',''), indicador=p.get('indicador') or h.get('indicador',''), territorio=diseno.get('territorio',''), fuentes=sorted(p.get('fuentes',[]),key=lambda f:not f.get('principal')), modalidad=p.get('modalidad','EXPLORATORIA'), ecuacion=p.get('ecuacion',''), incorporados=m.get('resultadosExternos',[]), fuente=h.get('fuente',''))

def construir_consultas(ctx):
    return list(dict.fromkeys(q.strip() for q in [ctx['descripcion']+' '+ctx['territorio'], ' '.join(sorted(ctx['vocabulario'])), *ctx['terminos'],ctx['indicador']+' '+ctx['territorio'],ctx['ecuacion']] if len(q.strip())>=3))

def puntuar(item,ctx):
    texto=_norm(' '.join(str(item.get(k) or '') for k in ('titulo','fragmento','fuente')))
    motivos=[]; puntos=0
    for t in ctx['terminos']:
        if set(tokens(t)) and set(tokens(t)) <= set(tokens(texto)):
            puntos+=10; motivos.append('Término del perfil: '+t)
    coincidencias=sorted(ctx['vocabulario'] & set(re.findall(r'\b\w+\b',texto)))
    if coincidencias:
        puntos+=min(8,len(coincidencias)); motivos.append('Vocabulario: '+', '.join(coincidencias))
    for f in ctx['fuentes']:
        if _norm(f['nombre']) in texto:
            puntos+=5; motivos.append('Fuente del perfil: '+f['nombre'])
    if ctx['territorio'] and _norm(ctx['territorio']) in texto:
        puntos+=3; motivos.append('Coincidencia territorial')
    return puntos,motivos

def pertinente(item, ctx):
    texto = set(tokens(' '.join(str(item.get(k) or '') for k in ('titulo','fragmento'))))
    tematicos = ctx['vocabulario'] - set(tokens(ctx['territorio']))
    return bool(texto & tematicos) and (len(texto & tematicos) >= 2 or any(set(tokens(t)) and set(tokens(t)) <= texto for t in ctx['terminos']))

# Equivalencias acotadas para vigilancia respiratoria, incluso en inglés.
_GRUPOS = [set('respiratorio respiratoria respiratorios respiratorias respiratory irag sari neumonia pneumonia influenza gripe flu bronquiolitis rsv vrs'.split()), set('cepa variante variant strain genomica genomic'.split()), set('hospital hospitalaria hospitalizaciones hospitalization admissions uci icu'.split()), set('transmision transmission contagios brote outbreak'.split())]

def pertinente(item, ctx):
    texto = set(tokens(' '.join(str(item.get(k) or '') for k in ('titulo','fragmento'))))
    tematicos = ctx['vocabulario'] - set(tokens(ctx['territorio'])) - {'graves','eventos','inusitados','enfermedades','atencion','capacidad','presion','medica','sostenida','local'}
    coincidencias = texto & tematicos
    grupos = [g for g in _GRUPOS if g & tematicos and g & texto]
    return bool(grupos or len(coincidencias) >= 2 or any(len(set(tokens(t))) >= 2 and set(tokens(t)) <= texto and set(tokens(t)) & tematicos for t in ctx['terminos']))


def pertinencia_oficial(item, ctx):
    """Topic overlap, excluding territory and generic administrative words."""
    if pertinente(item, ctx):
        return 'ALTA'
    generic = STOP | set('graves eventos inusitados enfermedades atencion capacidad presion medica sostenida local nacional regional informe boletin ministerio peru salud gobierno sistema servicios publico publica'.split())
    topic = (set(ctx.get('vocabulario',())) | set(tokens(ctx.get('indicador',''))) | set(tokens(' '.join(ctx.get('terminos',[]))))) - generic - set(tokens(ctx.get('territorio','')))
    words = set(tokens(' '.join(str(item.get(k) or '') for k in ('titulo','fragmento'))))
    def stem(w):
        return w[:-2] if len(w)>5 and w.endswith('es') else w[:-1] if len(w)>4 and w.endswith('s') else w
    overlap = {stem(w) for w in topic} & {stem(w) for w in words}
    return 'MEDIA' if overlap else 'BAJA'
