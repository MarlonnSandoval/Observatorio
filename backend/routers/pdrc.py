from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from urllib.parse import urlsplit, urljoin
from html.parser import HTMLParser
import httpx
from starlette.concurrency import run_in_threadpool
from services import pdrc_extractor as ex
from config import API_PREFIX
router=APIRouter(prefix=API_PREFIX+'/pdrc',tags=['PDRC'])
class Link(BaseModel):
    url:str
class Links(HTMLParser):
    def __init__(self): super().__init__(); self.links=[]
    def handle_starttag(self,tag,attrs):
        if tag=='a': self.links.extend(v for k,v in attrs if k=='href' and v and '.pdf' in v.lower())
def allowed(url):
    p=urlsplit(url)
    return p.scheme=='https' and p.hostname in {'www.gob.pe','gob.pe','cdn.www.gob.pe','cdn.gob.pe'} and not p.username and not p.password and p.port in (None,443)
def fetch(url):
    with httpx.Client(timeout=40,follow_redirects=False,trust_env=False) as c:
        for _ in range(8):
            if not allowed(url): raise ValueError('Solo enlaces HTTPS oficiales gob.pe autorizados; para otros dominios suba el PDF')
            with c.stream('GET',url) as r:
                if r.is_redirect: url=urljoin(url,r.headers['location']); continue
                r.raise_for_status(); data=bytearray()
                for chunk in r.iter_bytes():
                    data.extend(chunk)
                    if len(data)>ex.LIMIT: raise ValueError('Archivo superior a 50 MB')
            if data.startswith(b'%PDF-'): return ex.extract(bytes(data),urlsplit(url).path.split('/')[-1],url)
            parser=Links(); parser.feed(data.decode('utf8',errors='replace'))
            links=list(dict.fromkeys(urljoin(url,x) for x in parser.links if allowed(urljoin(url,x))))
            if len(links)!=1: raise ValueError('No se encontro un PDF unico; use el enlace directo o suba el archivo')
            url=links[0]
    raise ValueError('Demasiadas redirecciones')
@router.post('/enlace')
def enlace(body:Link):
    try: return fetch(body.url)
    except (ValueError,httpx.HTTPError,RuntimeError) as e: raise HTTPException(400,str(e))
@router.post('/archivo')
async def archivo(request:Request,nombre:str='documento.pdf'):
    data=bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data)>ex.LIMIT: raise HTTPException(413,'Archivo superior a 50 MB')
    try: return await run_in_threadpool(ex.extract,bytes(data),nombre)
    except (ValueError,RuntimeError) as e: raise HTTPException(400,str(e))
class Vinculo(BaseModel):
    territorio: str
    horizonte: str

@router.get('/catalogo')
def catalogo(territorio: str):
    return {'items': ex.catalog(territorio)}

@router.post('/{key}/vincular')
def vincular(key: str, body: Vinculo):
    try: return ex.register(key, body.territorio, body.horizonte)
    except FileNotFoundError: raise HTTPException(404, 'Documento no encontrado')
    except ValueError as e: raise HTTPException(400, str(e))

@router.get('/{key}')
def documento(key:str):
    try: return ex.summary(ex.load(key))
    except (ValueError,FileNotFoundError): raise HTTPException(404,'Documento no encontrado')
@router.get('/{key}/buscar')
def buscar(key:str,q:str):
    try: return {'items':ex.search(key,q)}
    except (ValueError,FileNotFoundError): raise HTTPException(404,'Documento no encontrado')
