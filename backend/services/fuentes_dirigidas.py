"""Conectores candidatos sin servicios locales. Validan formato y procedencia en ejecución."""
from urllib.parse import urlsplit
import httpx
import feedparser

NEWS = 'https://news.google.com/rss/search'
WHO = 'https://www.who.int/rss-feeds/news-english.xml'

async def leer_feed(client, url, params=None):
    from services.busqueda import LIMITADOR
    async with LIMITADOR:
        r = await client.get(url, params=params, timeout=httpx.Timeout(15, connect=5))
        r.raise_for_status()
    feed = feedparser.parse(r.content)
    if not feed.version:
        raise ValueError('Respuesta no RSS/Atom')
    return feed.entries

async def noticias(client, q, limit, *, sitios=(), nivel="ABIERTA", idioma="es"):
    from services.busqueda import _item, _operadores
    # Los enlaces de Google News son intermediarios: nunca clasificarlos como oficiales.
    query = _operadores(q)
    if sitios:
        query += ' (' + ' OR '.join('site:'+s for s in sitios) + ')'
    entries = await leer_feed(client, NEWS, {'q':query,'hl':'en-US' if idioma=='en' else 'es-419','gl':'US' if idioma=='en' else 'PE','ceid':'US:en' if idioma=='en' else 'PE:es-419'})
    return [_item(e.get('title'), e.get('source',{}).get('title','Google News'), e.get('link'), nivel, fecha=e.get('published'), fragmento=e.get('summary')) for e in entries[:limit]]

async def oms(client, q, limit):
    from services.busqueda import _item
    try:
        entries = await leer_feed(client, WHO)
    except (httpx.HTTPError, ValueError):
        from services.busqueda import buscar_searxng, _aviso
        _aviso("OMS RSS", "Feed no disponible; se intenta busqueda por dominio OMS.")
        return await buscar_searxng(client, q, limit, sitios=["who.int"], nivel="OFICIAL_INTERNACIONAL", etiqueta="OMS")
    return [_item(e.get('title'),'OMS',e.get('link'),'OFICIAL_INTERNACIONAL',fecha=e.get('published'),fragmento=e.get('summary')) for e in entries if urlsplit(e.get('link','')).hostname in ('www.who.int','who.int')][:max(limit,50)]

async def portal_gob(client, q, limit, *, entidad):
    from services.busqueda import _item, LIMITADOR
    from html.parser import HTMLParser
    from urllib.parse import urljoin
    class Links(HTMLParser):
        def __init__(self):
            super().__init__(); self.href=None; self.parts=[]; self.links=[]
        def handle_starttag(self, tag, attrs):
            if tag=='a': self.href=dict(attrs).get('href'); self.parts=[]
        def handle_data(self, data):
            if self.href: self.parts.append(data)
        def handle_endtag(self, tag):
            if tag=='a' and self.href:
                self.links.append((self.href,' '.join(self.parts).strip())); self.href=None
    url=f'https://www.gob.pe/institucion/{entidad}/noticias'
    async with LIMITADOR:
        r=await client.get(url,params={'term':q},timeout=httpx.Timeout(15,connect=5)); r.raise_for_status()
    parser=Links(); parser.feed(r.text)
    out=[]; seen=set()
    for href,title in parser.links:
        link=urljoin(url,href); p=urlsplit(link)
        if p.hostname!='www.gob.pe' or not p.path.startswith(f'/institucion/{entidad}/noticias/') or len(title)<20 or link in seen: continue
        seen.add(link); out.append(_item(title,entidad.upper(),link,'OFICIAL'))
    return out[:max(limit,50)]


async def noticias_oficiales(client, q, limit, *, sitios, nivel):
    """Indexed official publishers; intermediary links require manual verification."""
    from services.busqueda import _item, _operadores
    from services.evidencias import coincide
    hosts = list(dict.fromkeys(s.split('/')[0] for s in sitios))
    query = _operadores(q) + ' (' + ' OR '.join('site:'+s for s in hosts) + ')'
    entries = await leer_feed(client, NEWS, {'q':query,'hl':'es-419','gl':'PE','ceid':'PE:es-419'})
    out = []
    for e in entries:
        source = e.get('source') or {}
        publisher = source.get('href','')
        if not any(coincide(publisher,h) for h in hosts):
            continue
        item = _item(e.get('title'), source.get('title'), e.get('link'), nivel, fecha=e.get('published'), fragmento=e.get('summary'))
        item['publicador_url'] = publisher
        item['enlace_intermediario'] = True
        out.append(item)
    return out[:limit]
