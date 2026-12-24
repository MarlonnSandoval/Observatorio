"""Local PDF repository; extracted records are candidates, not validated evidence."""
import hashlib, json, re, unicodedata
from pathlib import Path
from config import RUNTIME_DIR
import fitz

ROOT = RUNTIME_DIR / 'pdrc'
LIMIT = 50 * 1024 * 1024

def norm(s):
    return ''.join(c for c in unicodedata.normalize('NFD', s.lower()) if not unicodedata.combining(c))

def extract(data, name, source=None):
    if len(data)>LIMIT or not data.startswith(b'%PDF-'):
        raise ValueError('PDF invalido o superior a 50 MB')
    key=hashlib.sha256(data).hexdigest()
    folder=ROOT/key
    if (folder/'index.json').exists():
        return summary(load(key))
    pages=[]; records=[]; seen=set()
    with fitz.open(stream=data,filetype='pdf') as doc:
        if doc.is_encrypted or len(doc)>1500: raise ValueError('PDF protegido o superior a 1500 paginas')
        for i,p in enumerate(doc,1):
            t=p.get_text(); pages.append({'pagina':i,'texto':t})
            for m in re.finditer(r'(?im)^\s*Tabla\s+(\d+)\.?\s*\n?([^\n]+)',t):
                title=norm(m[2]); kind=next((k for k in ('tendencias','riesgos','oportunidades') if k in title and 'priorizad' in title),None)
                if 'escenarios' in title and ('listado' in title or 'lista de' in title): kind='escenarios'
                if not kind: continue
                body=re.split(r'(?im)^\s*(?:elaboraci[oó]n|fuente|tabla\s+\d+|figura\s+\d+)\s*[:.]?',t[m.end():],maxsplit=1)[0]
                lines=[x.strip() for x in body.splitlines() if x.strip()]
                for j,line in enumerate(lines):
                    if not line.isdigit() or j+1>=len(lines): continue
                    label=lines[j+1]; score=None
                    if kind!='escenarios' and j+2<len(lines) and re.fullmatch(r'\d+[.,]\d+',lines[j+2]): score=lines[j+2]
                    if len(label)<5 or label.isdigit(): continue
                    ident=(kind,norm(label))
                    if ident in seen: continue
                    seen.add(ident); records.append({'tipo':kind,'titulo':label,'puntaje':score,'pagina':i,'tabla':m[1]})
    obj={'id':key,'nombre':name,'url':source,'paginas':pages,'registros':records,'avisos':['Extraccion preliminar; validar asociaciones y tablas.','Paginas sin texto: '+str(sum(not p['texto'].strip() for p in pages))]}
    folder.mkdir(parents=True,exist_ok=True); (folder/'original.pdf').write_bytes(data)
    tmp=folder/'index.tmp'; tmp.write_text(json.dumps(obj,ensure_ascii=False),encoding='utf8'); tmp.replace(folder/'index.json')
    return summary(obj)

def load(key):
    if not re.fullmatch('[a-f0-9]{64}',key): raise ValueError('Identificador invalido')
    return json.loads((ROOT/key/'index.json').read_text(encoding='utf8'))

def summary(obj):
    records = list(obj['registros'])
    for page in obj['paginas']:
        if re.search(r'(?im)^\s*(?:\d+(?:\.\d+)*\.?\s*)?DISEÑO DE FUTURO DESEADO\s*$', page['texto']):
            records.append({'tipo':'escenarios','titulo':'Futuro deseado','puntaje':None,'pagina':page['pagina'],'tabla':None})
            break
    return {**{k:v for k,v in obj.items() if k!='paginas'},'registros':records,'total_paginas':len(obj['paginas'])}

def search(key,q):
    tokens=set(re.findall(r'\w{3,}',norm(q)))-{'del','las','los','para','una','por','con','que','enfermedades'}
    hits=[]
    for p in load(key)['paginas']:
        lines=p['texto'].splitlines()
        for i,line in enumerate(lines):
            score=sum(w in norm(line) for w in tokens)
            if score: hits.append({'pagina':p['pagina'],'fragmento':' '.join(lines[max(0,i-1):i+5]),'puntaje':score})
    return sorted(hits,key=lambda x:-x['puntaje'])[:20]

# One atomic metadata file per document and territory; existing indexes remain intact.
def register(key, territorio, horizonte):
    from datetime import datetime, timezone
    from tempfile import NamedTemporaryFile
    obj = load(key)
    territorio = territorio.strip()
    if not territorio or len(territorio)>100 or not re.fullmatch(r'20\d{2}-20\d{2}', horizonte):
        raise ValueError('Territorio o periodo invalido (AAAA-AAAA)')
    if int(horizonte[:4]) > int(horizonte[5:]): raise ValueError('Periodo invertido')
    folder = ROOT/key/'territorios'; folder.mkdir(exist_ok=True)
    target = folder/(hashlib.sha256(norm(territorio).encode()).hexdigest()+'.json')
    record = {'id':key,'territorio':territorio,'horizonte':horizonte,'nombre':obj['nombre'],'fecha_registro':datetime.now(timezone.utc).isoformat()}
    with NamedTemporaryFile(mode='w',encoding='utf8',dir=folder,delete=False) as f:
        json.dump(record,f,ensure_ascii=False); tmp=Path(f.name)
    tmp.replace(target)
    return record

def catalog(territorio):
    items=[]
    for path in ROOT.glob('*/territorios/*.json'):
        try:
            record=json.loads(path.read_text(encoding='utf8'))
            if norm(record['territorio'])==norm(territorio.strip()):
                load(record['id']); items.append(record)
        except (ValueError, OSError, KeyError): continue
    return sorted(items,key=lambda x:x['fecha_registro'],reverse=True)
