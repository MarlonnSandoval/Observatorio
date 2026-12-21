import asyncio
import httpx
from services.fuentes_dirigidas import leer_feed, NEWS, WHO

async def diagnosticar():
    async with httpx.AsyncClient(follow_redirects=True, timeout=httpx.Timeout(12,connect=5)) as client:
        async def prueba(nombre,url,rss=False):
            try:
                if rss: await leer_feed(client,url)
                else:
                    r=await client.get(url); r.raise_for_status()
                return {'fuente':nombre,'estado':'RESPONDE'}
            except httpx.HTTPStatusError as e:
                return {'fuente':nombre,'estado':'ERROR_HTTP','http':e.response.status_code}
            except Exception as e:
                return {'fuente':nombre,'estado':type(e).__name__}
        return await asyncio.gather(prueba('MINSA','https://www.gob.pe/institucion/minsa/noticias'),prueba('CDC Peru','https://www.dge.gob.pe/portalnuevo/'),prueba('OMS RSS',WHO,True),prueba('Google News RSS',NEWS+'?q=salud&hl=es-419&gl=PE&ceid=PE:es-419',True),prueba('Crossref','https://api.crossref.org/works?rows=1'))
