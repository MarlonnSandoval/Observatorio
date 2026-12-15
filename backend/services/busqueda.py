"""
Búsqueda en fuentes externas (conectores). Antes vivía en main.py.
Aquí no hay FastAPI: el router (routers/busqueda.py) convierte ValueError en HTTP 400.
"""
import asyncio
import os
import re
import hashlib
import logging
from datetime import date, datetime, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode
import unicodedata
from functools import partial
from typing import Callable, List, Optional
from contextvars import ContextVar

import feedparser
import httpx

# ---------------------------------------------------------------------------
# CONFIGURACIÓN
# ---------------------------------------------------------------------------
SEARXNG_URL = os.getenv("SEARXNG_URL", "http://localhost:8080/search")
CONTACT_EMAIL = os.getenv("CONTACT_EMAIL", "")
OPENALEX_API_KEY = os.getenv("OPENALEX_API_KEY", "")
HEADERS = {"User-Agent": "VigilanciaONP/1.1" + (f" (mailto:{CONTACT_EMAIL})" if CONTACT_EMAIL else "")}
LOG = logging.getLogger("vigilancia")
LIMITADOR = asyncio.Semaphore(8)
# Contexto independiente por solicitud (incluidas las tareas concurrentes).
VENTANA = ContextVar("ventana", default=(None, None))
AVISOS = ContextVar("avisos", default=None)
NIVELES_ONP = {"OFICIAL_INTERNACIONAL": "OFICIAL", "SENALES_TEMPRANAS": "SENAL_TEMPRANA"}


# Feeds RSS por nivel (verifica que cada URL siga activa)
FEEDS_ABIERTA = {
    "Andina": "https://andina.pe/agencia/rss",
    "BBC Mundo": "https://feeds.bbci.co.uk/mundo/rss.xml",
    "El Comercio": "https://elcomercio.pe/arcio/rss/",
    "Gestión": "https://gestion.pe/arcio/rss/",
}

FEEDS_SENALES_TEMPRANAS = {
    "IEP": "https://iep.org.pe/feed/",
    "GRADE": "https://www.grade.org.pe/feed/",
    "CIUP": "https://ciup.up.edu.pe/feed/",
    "Brookings": "https://www.brookings.edu/feed/",
}


# ---------------------------------------------------------------------------
# UTILIDADES
# ---------------------------------------------------------------------------
def _norm(texto: str) -> str:
    """Minúsculas y sin tildes (para comparar 'gestión' con 'gestion')."""
    texto = unicodedata.normalize("NFD", (texto or "").lower())
    return "".join(c for c in texto if unicodedata.category(c) != "Mn")


def _texto(v):
    if isinstance(v, list):
        v = " ".join(str(x) for x in v if x)
    return unescape(re.sub(r"<[^>]*>", " ", str(v or ""))).strip()


def _fecha(v):
    """ISO con precisión original; no inventa mes ni día."""
    if not v:
        return None
    v = str(v).strip()
    if re.fullmatch(r"\d{4}(?:-\d{2})?(?:-\d{2})?", v):
        return v
    if re.match(r"\d{8}T", v):
        try:
            return datetime.strptime(v[:8], "%Y%m%d").date().isoformat()
        except ValueError:
            return None
    try:
        return datetime.fromisoformat(v.replace("Z", "+00:00")).date().isoformat()
    except ValueError:
        try:
            return parsedate_to_datetime(v).date().isoformat()
        except (ValueError, TypeError, OverflowError):
            return None


def _url(v):
    try:
        p = urlsplit(str(v or "").strip())
        if p.scheme not in ("http", "https") or not p.hostname:
            return ""
        return urlunsplit((p.scheme.lower(), p.netloc.lower(), p.path or "/",
            urlencode([(k, x) for k, x in parse_qsl(p.query, keep_blank_values=True)
                       if not k.lower().startswith("utm_") and k.lower() not in {"fbclid", "gclid"}]), ""))
    except ValueError:
        return ""


def _doi(v):
    return re.sub(r"^(https?://(dx\.)?doi\.org/|doi:\s*)", "", str(v or "").strip(), flags=re.I).lower() or None


def _aviso(fuente, mensaje):
    avisos = AVISOS.get()
    if avisos is not None:
        avisos.append({"fuente": fuente, "aviso": mensaje})


def _item(titulo, fuente, url, nivel, doi=None, fecha=None, fragmento=None,
          tipo_fecha="PUBLICACION"):
    enlace = _url(url)
    doi = _doi(doi)
    if not doi and urlsplit(enlace).hostname in ("doi.org", "dx.doi.org"):
        doi = _doi(enlace)
    if not enlace and doi:
        enlace = _url("https://doi.org/" + doi)
    clave = doi or enlace or f"{fuente}|{titulo}"
    return {
        "id": "real-" + hashlib.sha256(clave.encode()).hexdigest()[:24],
        "titulo": _texto(titulo) or "Sin título",
        "fuente": _texto(fuente),
        "url": enlace,
        "doi": doi,
        "fecha": _fecha(fecha),
        "tipo_fecha": tipo_fecha if _fecha(fecha) else "DESCONOCIDA",
        "fecha_recuperacion": datetime.now(timezone.utc).isoformat(),
        "fragmento": _texto(fragmento)[:2000],
        "nivel": NIVELES_ONP.get(nivel, nivel),
        "nivel_detalle": nivel,
        "estado": "PENDIENTE_VALIDACION",
    }


def _operadores(q):
    # Traduce operadores españoles en mayúscula, sin modificar frases entre comillas.
    partes = re.split(r'("[^"]*")', q)
    for i in range(0, len(partes), 2):
        partes[i] = re.sub(r"\b(Y|O|NO)\b", lambda m: {"Y":"AND","O":"OR","NO":"NOT"}[m[0]], partes[i])
    return "".join(partes)


def _predicado(q):
    """RSS: AND implícito, AND/OR/NOT explícitos, comillas y paréntesis."""
    tokens = re.findall(r'"[^"]*"|[()]|[^\s()"]+', _operadores(q))
    pos = 0

    def mirar():
        return tokens[pos] if pos < len(tokens) else None

    def tomar():
        nonlocal pos
        t = mirar()
        pos += 1
        return t

    def factor():
        t = tomar()
        if t == "NOT":
            f = factor()
            return lambda texto: not f(texto)
        if t == "(":
            f = disyuncion()
            if tomar() != ")":
                raise ValueError("Paréntesis sin cerrar")
            return f
        if t is None or t in ("AND", "OR", ")"):
            raise ValueError("Expresión incompleta")
        palabra = _norm(t.strip('"'))
        if not palabra:
            raise ValueError("Término vacío")
        return lambda texto: palabra in texto

    def conjuncion():
        f = factor()
        while mirar() not in (None, "OR", ")"):
            if mirar() == "AND":
                tomar()
            g = factor()
            f = (lambda a, b: lambda texto: a(texto) and b(texto))(f, g)
        return f

    def disyuncion():
        f = conjuncion()
        while mirar() == "OR":
            tomar()
            g = conjuncion()
            f = (lambda a, b: lambda texto: a(texto) or b(texto))(f, g)
        return f

    if q.count('"') % 2:
        raise ValueError("Comillas sin cerrar")
    f = disyuncion()
    if pos != len(tokens):
        raise ValueError("Expresión no válida")
    return f


def _fecha_crossref(it):
    partes = (it.get("published") or it.get("issued") or {}).get("date-parts") or [[]]
    p = [x for x in (partes[0] or []) if isinstance(x, int)]
    if not p:
        return None
    return "-".join(f"{x:04d}" if i == 0 else f"{x:02d}" for i, x in enumerate(p[:3]))

def _en_ventana(item, desde, hasta, incluir_fecha_deteccion=False):
    if not desde and not hasta:
        return True
    f = item["fecha"]
    # Una fecha parcial o de detección no acredita fecha de publicación exacta.
    if not f or len(f) != 10 or (item["tipo_fecha"] != "PUBLICACION" and not (incluir_fecha_deteccion and item["tipo_fecha"] == "DETECCION")):
        return False
    try:
        d = date.fromisoformat(f)
    except ValueError:
        return False
    return (not desde or d >= desde) and (not hasta or d <= hasta)


async def _get_json(client: httpx.AsyncClient, url: str, params: dict) -> dict:
    async with LIMITADOR:
        resp = await client.get(url, params=params)
        resp.raise_for_status()
    try:
        data = resp.json()
    except ValueError:
        raise RuntimeError("La fuente no devolvió JSON")
    if not isinstance(data, dict):
        raise RuntimeError("Formato JSON inesperado")
    return data

SEARXNG_DISPONIBLE = ContextVar("searxng_disponible", default=None)

async def _verificar_searxng(client: httpx.AsyncClient) -> bool:
    """Comprueba en < 0.8s si SearXNG responde en local."""
    estado = SEARXNG_DISPONIBLE.get()
    if estado is not None:
        return estado
    base = urlsplit(SEARXNG_URL)
    health_url = f"{base.scheme}://{base.netloc}/"
    try:
        resp = await client.get(health_url, timeout=0.8)
        ok = resp.status_code < 500
    except Exception:
        ok = False
    SEARXNG_DISPONIBLE.set(ok)
    if not ok:
        _aviso(
            "SearXNG (local)",
            f"Servicio no activo en {base.netloc}; usando modo fallback de desarrollo."
        )
    return ok
# ---------------------------------------------------------------------------
# CONECTORES GENÉRICOS (reutilizables para varias fuentes)
# ---------------------------------------------------------------------------
async def _fallback_ddg_html(
    client: httpx.AsyncClient, q: str, limit: int,
    *, sitios: List[str], nivel: str
) -> list:
    """Fallback sin API key ni Docker para desarrollo local usando DuckDuckGo HTML."""
    filtro = " OR ".join(f"site:{s}" for s in sitios)
    consulta = f"{_operadores(q)} ({filtro})"
    headers_ddg = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Content-Type": "application/x-www-form-urlencoded",
    }
    try:
        async with LIMITADOR:
            resp = await client.post(
                "https://html.duckduckgo.com/html/",
                data={"q": consulta, "kl": "pe-es"},
                headers=headers_ddg,
                timeout=12.0,
            )
            resp.raise_for_status()
    except Exception as exc:
        LOG.debug("Fallback DDG sin respuesta (%s)", type(exc).__name__)
        return []

    html = resp.text
    # Extrae bloques de resultados (<a class="result__a" href="...">titulo</a> y snippet)
    bloques = re.findall(
        r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>.*?'
        r'(?:<a[^>]+class="result__snippet"[^>]*>(.*?)</a>)?',
        html,
        flags=re.S,
    )

    resultados = []
    for raw_url, raw_titulo, raw_snip in bloques:
        # DuckDuckGo envuelve enlaces en //duckduckgo.com/l/?uddg=<url_codificada>
        if "uddg=" in raw_url:
            from urllib.parse import unquote
            qs = dict(parse_qsl(urlsplit(raw_url).query))
            raw_url = unquote(qs.get("uddg", raw_url))
        elif raw_url.startswith("//"):
            raw_url = "https:" + raw_url

        enlace = _url(raw_url)
        dominio = urlsplit(enlace).hostname or ""

        def permitido(sitio):
            host, _, ruta = sitio.partition("/")
            return (dominio == host or dominio.endswith("." + host)) and (
                not ruta or urlsplit(enlace).path == "/" + ruta or urlsplit(enlace).path.startswith("/" + ruta + "/")
            )

        if not enlace or not any(permitido(s) for s in sitios):
            continue

        resultados.append(_item(
            raw_titulo, dominio, enlace, nivel, fragmento=raw_snip
        ))
        if len(resultados) >= limit:
            break

    return resultados


async def buscar_searxng(
    client: httpx.AsyncClient, q: str, limit: int,
    *, sitios: List[str], nivel: str, etiqueta: str,
) -> list:
    """Búsqueda restringida a dominios concretos usando SearXNG o fallback local."""
    if not await _verificar_searxng(client):
        return await _fallback_ddg_html(client, q, limit, sitios=sitios, nivel=nivel)

    filtro = " OR ".join(f"site:{s}" for s in sitios)
    params = {"q": f"{_operadores(q)} ({filtro})", "format": "json", "language": "es"}
    data = await _get_json(client, SEARXNG_URL, params)

    resultados = []
    for it in data.get("results", []):
        p = urlsplit(_url(it.get("url")))
        dominio = p.hostname or ""
        def permitido(sitio):
            host, _, ruta = sitio.partition("/")
            return (dominio == host or dominio.endswith("." + host)) and (
                not ruta or p.path == "/" + ruta or p.path.startswith("/" + ruta + "/"))
        if not any(permitido(sitio) for sitio in sitios):
            continue
        resultados.append(_item(
            it.get("title"), dominio, it.get("url"), nivel,
            fecha=it.get("publishedDate"), fragmento=it.get("content"),
        ))
        if len(resultados) >= limit:
            break
    return resultados


async def buscar_rss(
    client: httpx.AsyncClient, q: str, limit: int,
    *, feeds: dict, nivel: str,
) -> list:
    """Lee varios RSS en paralelo y filtra por las palabras de la búsqueda."""
    coincide = _predicado(q)

    async def leer(nombre: str, url: str) -> list:
        try:
            async with LIMITADOR:
                resp = await client.get(url, timeout=10.0, follow_redirects=True)
                resp.raise_for_status()
            feed = await asyncio.to_thread(feedparser.parse, resp.content)
            if not feed.version:
                raise RuntimeError("La URL no devolvió un feed RSS/Atom válido")
        except Exception as exc:
            _aviso(nombre, f"RSS no disponible ({type(exc).__name__})")
            return []

        out = []
        for e in feed.entries:
            texto = _norm(_texto(f"{e.get('title', '')} {e.get('summary', '')}"))
            if coincide(texto):
                out.append(_item(
                    e.get("title"), nombre, e.get("link"), nivel,
                    fecha=e.get("published"), fragmento=e.get("summary"),
                ))
                if len(out) >= limit:  # límite POR feed
                    break
        return out

    listas = await asyncio.gather(*(leer(n, u) for n, u in feeds.items()))
    return [x for lista in listas for x in lista]


# ---------------------------------------------------------------------------
# NIVEL: CIENTIFICA  (Crossref, OpenAlex, SciELO, ALICIA-Concytec)
# ---------------------------------------------------------------------------
async def buscar_crossref(client, q, limit) -> list:
    params = {"query": q, "rows": limit, "sort": "relevance"}
    desde, hasta = VENTANA.get()
    filtros = []
    if desde:
        filtros.append(f"from-pub-date:{desde}")
    if hasta:
        filtros.append(f"until-pub-date:{hasta}")
    if filtros:
        params["filter"] = ",".join(filtros)
    if CONTACT_EMAIL:
        params["mailto"] = CONTACT_EMAIL
    data = await _get_json(client, "https://api.crossref.org/works", params)

    out = []
    for it in data.get("message", {}).get("items", []):
        out.append(_item(
            (it.get("title") or [None])[0], it.get("publisher", "Crossref"),
            it.get("URL"), "CIENTIFICA", doi=it.get("DOI"), fecha=_fecha_crossref(it), fragmento=it.get("abstract"),
        ))
    return out


async def buscar_openalex(client, q, limit) -> list:
    params = {"search": q, "per-page": limit}
    if OPENALEX_API_KEY:
        params["api_key"] = OPENALEX_API_KEY
    desde, hasta = VENTANA.get()
    filtros = []
    if desde:
        filtros.append(f"from_publication_date:{desde}")
    if hasta:
        filtros.append(f"to_publication_date:{hasta}")
    if filtros:
        params["filter"] = ",".join(filtros)
    data = await _get_json(client, "https://api.openalex.org/works", params)

    out = []
    for it in data.get("results", []):
        fuente = ((it.get("primary_location") or {}).get("source") or {}).get("display_name", "OpenAlex")
        doi = (it.get("doi") or "").replace("https://doi.org/", "")
        out.append(_item(
            it.get("title"), fuente, it.get("doi") or it.get("id"),
            "CIENTIFICA", doi=doi, fecha=it.get("publication_date") or it.get("publication_year"),
            fragmento=" ".join(w for _, w in sorted((pos, word) for word, positions in (it.get("abstract_inverted_index") or {}).items() for pos in positions)),
        ))
    return out


async def buscar_scielo(client, q, limit) -> list:
    params = {
        "q": q,
        "lang": "es",
        "count": limit,
        "from": 1,
        "output": "site",
        "format": "json",
    }
    headers_scielo = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Accept": "application/json, text/plain, */*",
        "Referer": "https://search.scielo.org/",
    }
    async with LIMITADOR:
        resp = await client.get("https://search.scielo.org/", params=params, headers=headers_scielo)
        resp.raise_for_status()
    data = resp.json()
    docs = (data.get("diaServerResponse") or [{}])[0].get("response", {}).get("docs", [])

    out = []
    for it in docs:
        url = it.get("fulltext_html_es") or it.get("ur") or ""
        if isinstance(url, list):
            url = url[0] if url else ""
        titulo = it.get("ti")
        if isinstance(titulo, list):
            titulo = titulo[0] if titulo else ""
        out.append(_item(
            titulo, it.get("ta") or "SciELO",
            url, "CIENTIFICA", doi=it.get("doi"), fecha=it.get("da"), fragmento=it.get("ab"),
        ))
    return out


async def buscar_alicia(client, q, limit) -> list:
    """ALICIA-Concytec (repositorio peruano). Usa la API VuFind del portal."""
    params = {
        "lookfor": q, "type": "AllFields", "limit": limit,
        "field[]": ["id", "title", "urls", "publicationDates"],
    }
    data = await _get_json(client, "https://alicia.concytec.gob.pe/vufind/api/v1/search", params)

    out = []
    for rec in data.get("records", []):
        urls = rec.get("urls") or []
        url = (urls[0].get("url") if isinstance(urls[0], dict) else urls[0]) if urls else f"https://alicia.concytec.gob.pe/vufind/Record/{rec.get('id', '')}"
        fechas = rec.get("publicationDates") or [""]
        out.append(_item(rec.get("title"), "ALICIA-Concytec", url, "CIENTIFICA", fecha=fechas[0], fragmento=rec.get("summary")))
    return out


# ---------------------------------------------------------------------------
# NIVEL: OFICIAL_INTERNACIONAL  (Banco Mundial, ONU, CEPAL, OCDE, FMI)
# ---------------------------------------------------------------------------
async def buscar_banco_mundial(client, q, limit) -> list:
    params = {"format": "json", "qterm": q, "rows": limit}
    data = await _get_json(client, "https://search.worldbank.org/api/v2/wds", params)

    out = []
    for doc_id, it in (data.get("documents") or {}).items():
        if doc_id == "facets" or not isinstance(it, dict):
            continue
        out.append(_item(
            it.get("display_title"), "Banco Mundial", it.get("url") or it.get("pdfurl"),
            "OFICIAL_INTERNACIONAL", fecha=it.get("docdt"), fragmento=it.get("abstracts") or it.get("abstract"),
        ))
    return out


async def buscar_cepal(client, q, limit) -> list:
    params = {"query": q, "size": limit}
    data = await _get_json(client, "https://repositorio.cepal.org/server/api/discover/search/objects", params)
    objetos = (data.get("_embedded", {}).get("searchResult", {})
               .get("_embedded", {}).get("objects", []))

    def meta(md, campo):
        return ((md.get(campo) or [{}])[0]).get("value", "")

    out = []
    for obj in objetos:
        md = obj.get("_embedded", {}).get("indexableObject", {}).get("metadata", {})
        out.append(_item(
            meta(md, "dc.title"), "CEPAL", meta(md, "dc.identifier.uri"),
            "OFICIAL_INTERNACIONAL", fecha=meta(md, "dc.date.issued"), fragmento=meta(md, "dc.description.abstract"),
        ))
    return out


# ---------------------------------------------------------------------------
# REGISTRO DE FUENTES POR NIVEL  <-- aquí agregas/quitas fuentes
# Cada entrada: (nombre_visible, función(client, q, limit))
# ---------------------------------------------------------------------------
FUENTES: dict[str, list[tuple[str, Callable]]] = {
    "OFICIAL": [
        ("INEI/BCRP/MEF/MINSA", partial(
            buscar_searxng, nivel="OFICIAL", etiqueta="Portal oficial",
            sitios=["inei.gob.pe", "bcrp.gob.pe", "mef.gob.pe", "minsa.gob.pe",
                    "gob.pe/inei", "gob.pe/mef", "gob.pe/minsa"])),
        ("Ministerios y gobiernos regionales", partial(
            buscar_searxng, nivel="OFICIAL", etiqueta="gob.pe", sitios=["gob.pe"])),
    ],
    "OFICIAL_INTERNACIONAL": [
        ("Banco Mundial", buscar_banco_mundial),
        ("CEPAL", buscar_cepal),
        ("ONU/OCDE/FMI", partial(
            buscar_searxng, nivel="OFICIAL_INTERNACIONAL", etiqueta="Organismo internacional",
            sitios=["un.org", "oecd.org", "imf.org"])),
    ],
    "CIENTIFICA": [
        ("Crossref", buscar_crossref),
        ("OpenAlex", buscar_openalex),
        ("SciELO", buscar_scielo),
        ("ALICIA-Concytec", buscar_alicia),
    ],
    "SENALES_TEMPRANAS": [
        ("Think tanks (RSS)", partial(buscar_rss, feeds=FEEDS_SENALES_TEMPRANAS, nivel="SENALES_TEMPRANAS")),
        ("Centros de investigación (SearXNG)", partial(
            buscar_searxng, nivel="SENALES_TEMPRANAS", etiqueta="Centro de investigación",
            sitios=["iep.org.pe", "grade.org.pe", "ipe.org.pe", "ciup.up.edu.pe",
                    "gob.pe/ceplan", "brookings.edu"])),
    ],
    "ABIERTA": [
        ("GDELT", None),  # se define abajo (necesita función propia)
        ("Prensa (RSS)", partial(buscar_rss, feeds=FEEDS_ABIERTA, nivel="ABIERTA")),
        ("Reuters (SearXNG)", partial(
            buscar_searxng, nivel="ABIERTA", etiqueta="Reuters", sitios=["reuters.com"])),
    ],
}


async def buscar_gdelt(client, q, limit) -> list:
    # GDELT exige comillas en consultas de varias palabras sin operadores
    consulta = _operadores(q)
    # GDELT usa espacio como conjunción; no encerrar toda una ecuación entre comillas.
    partes = re.split(r'("[^"]*")', consulta)
    for i in range(0, len(partes), 2):
        partes[i] = re.sub(r"\bAND\b", " ", partes[i])
    consulta = "".join(partes)
    params = {"query": consulta, "mode": "ArtList", "maxrecords": limit, "format": "json"}
    data = await _get_json(client, "https://api.gdeltproject.org/api/v2/doc/doc", params)

    return [
        _item(it.get("title"), it.get("domain", "GDELT"), it.get("url"),
              "ABIERTA", fecha=it.get("seendate"), tipo_fecha="DETECCION")
        for it in data.get("articles", [])
    ]


FUENTES["ABIERTA"][0] = ("GDELT", buscar_gdelt)


# ---------------------------------------------------------------------------
# EJECUCIÓN DE LA BÚSQUEDA (la usa routers/busqueda.py)
# ---------------------------------------------------------------------------
def listar_fuentes() -> dict:
    grupos: dict = {}
    for nivel, fuentes in FUENTES.items():
        grupos.setdefault(NIVELES_ONP.get(nivel, nivel), []).extend(n for n, _ in fuentes)
    return grupos


def _resolver_niveles(niveles: Optional[List[str]]) -> List[str]:
    activos: List[str] = []
    if niveles:
        for n in niveles:
            n = _norm(n).strip().replace(" ", "_").upper()
            if n == "OFICIAL":
                activos.extend(["OFICIAL", "OFICIAL_INTERNACIONAL"])
            elif n == "SENAL_TEMPRANA":
                activos.append("SENALES_TEMPRANAS")
            elif n in FUENTES:
                activos.append(n)
            else:
                raise ValueError(f"Nivel no válido: {n}")
    else:
        activos = list(FUENTES)
    return list(dict.fromkeys(activos))


async def ejecutar_busqueda(
    q: str,
    niveles: Optional[List[str]] = None,
    limite_por_fuente: int = 10,
    desde: Optional[date] = None,
    hasta: Optional[date] = None,
    hecho_id: Optional[str] = None,
    incluir_fecha_deteccion: bool = False,
) -> dict:
    """Lanza los conectores en paralelo y devuelve candidatos (nunca evidencia validada).
    Lanza ValueError ante parámetros inválidos."""
    q = (q or "").strip()
    if len(q) < 3:
        raise ValueError("Consulta demasiado corta")
    _predicado(q)  # ValueError si la ecuación no es válida
    if desde and hasta and desde > hasta:
        raise ValueError("La fecha desde debe ser anterior o igual a hasta")
    activos = _resolver_niveles(niveles)

    avisos: list = []
    tok_v = VENTANA.set((desde, hasta))
    tok_a = AVISOS.set(avisos)
    nombres, tareas = [], []
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(20.0, connect=10.0),
                                     headers=HEADERS, follow_redirects=True) as client:
            for nivel in activos:
                for nombre, fn in FUENTES[nivel]:
                    nombres.append(f"{nivel} · {nombre}")
                    tareas.append(asyncio.wait_for(fn(client, q, limite_por_fuente), timeout=25))
            respuestas = await asyncio.gather(*tareas, return_exceptions=True)
    finally:
        VENTANA.reset(tok_v)
        AVISOS.reset(tok_a)

    items, errores, conteo = [], [], {}
    vistos_doi, vistos_url = set(), set()
    sin_fecha = 0
    descartados = 0
    for nombre, res in zip(nombres, respuestas):
        if isinstance(res, Exception):
            # No exponer URLs de solicitudes con claves de API.
            status = res.response.status_code if isinstance(res, httpx.HTTPStatusError) else None
            LOG.warning("Fallo en %s (%s, HTTP %s)", nombre, type(res).__name__, status)
            errores.append({"fuente": nombre, "error": type(res).__name__, "http": status})
            continue
        conteo[nombre] = len(res)
        for it in res:
            if not it["url"] or it["titulo"] == "Sin título":
                descartados += 1
                continue
            if not _en_ventana(it, desde, hasta, incluir_fecha_deteccion):
                sin_fecha += 1
                continue
            doi, url = it["doi"], it["url"]
            if (doi and doi in vistos_doi) or url in vistos_url:
                continue
            if doi:
                vistos_doi.add(doi)
            vistos_url.add(url)
            it["hecho_id"] = hecho_id
            it["conector"] = nombre
            items.append(it)
    if desde or hasta:
        avisos.append({"fuente": "Filtro temporal", "aviso": f"{sin_fecha} resultados fuera del intervalo o sin fecha de publicación exacta; GDELT informa detección, no publicación; su inclusión temporal es opcional."})
    avisos.append({"fuente": "Alcance", "aviso": "La sintaxis booleana depende de cada buscador. RSS aplica AND/OR/NOT; otras fuentes recuperan candidatos según su motor. Los resultados no son evidencia validada."})
    avisos_unicos = []
    vistos_aviso = set()
    for av in avisos:
        clave_aviso = (av.get("fuente"), av.get("aviso"))
        if clave_aviso not in vistos_aviso:
            vistos_aviso.add(clave_aviso)
            avisos_unicos.append(av)
    return {
        "query": q,
        "total": len(items),
        "conteo_por_fuente": conteo,
        "errores_fuentes": errores,
        "avisos": avisos,
        "descartados_sin_enlace_o_titulo": descartados,
        "items": items,
    }
