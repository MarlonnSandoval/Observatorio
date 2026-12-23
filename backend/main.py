"""
Vigilancia Estratégica ONP · punto de entrada.
Ejecutar desde esta carpeta:  uvicorn main:app --reload --port 8000
Documentación interactiva:    http://localhost:8000/docs
"""
import logging
from logging.handlers import RotatingFileHandler
from config import RUNTIME_DIR
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from config import CORS_ORIGINS, VERSION, API_PREFIX
from metodologia import TITULO, FASES
from routers import busqueda, captacion, diseno, analisis, retroalimentacion
from storage import NoEncontrado

RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
logger = logging.getLogger("vigilancia")
logger.setLevel(logging.INFO)
if not logger.handlers:
    handler = RotatingFileHandler(RUNTIME_DIR / "vigilancia.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(handler)
    logger.addHandler(logging.StreamHandler())
    logger.propagate = False

app = FastAPI(title=TITULO, version=VERSION)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_methods=["GET", "POST", "PUT"],
    allow_headers=["*"],
)


@app.middleware("http")
async def cabeceras_seguridad(request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response

@app.exception_handler(NoEncontrado)
async def _no_encontrado(request: Request, exc: NoEncontrado):
    return JSONResponse(status_code=404, content={"detail": str(exc)})


@app.exception_handler(RequestValidationError)
async def _datos_no_validos(request: Request, exc: RequestValidationError):
    """Un solo texto legible en 'detail' (el frontend lo muestra tal cual)."""
    partes = []
    for e in exc.errors():
        campo = ".".join(str(x) for x in e["loc"] if x not in ("body", "query", "path"))
        partes.append(f"{campo}: {e['msg']}" if campo else str(e["msg"]))
    return JSONResponse(status_code=422, content={"detail": "Datos no válidos · " + "; ".join(partes)})


app.include_router(busqueda.router)
from routers import pdrc
app.include_router(pdrc.router)
app.include_router(diseno.router)
app.include_router(captacion.router)
app.include_router(analisis.router)
app.include_router(retroalimentacion.router)

@app.get(API_PREFIX + "/proceso")
def proceso():
    return {"fases": FASES}
