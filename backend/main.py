"""
Vigilancia Estratégica ONP · punto de entrada.
Ejecutar desde esta carpeta:  uvicorn main:app --reload --port 8000
Documentación interactiva:    http://localhost:8000/docs
"""
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from config import CORS_ORIGINS, VERSION, API_PREFIX
from metodologia import TITULO, FASES
from routers import busqueda, captacion, diseno, analisis, retroalimentacion
from storage import NoEncontrado

app = FastAPI(title=TITULO, version=VERSION)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_methods=["GET", "POST", "PUT"],
    allow_headers=["*"],
)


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
app.include_router(diseno.router)
app.include_router(captacion.router)
app.include_router(analisis.router)
app.include_router(retroalimentacion.router)

@app.get(API_PREFIX + "/proceso")
def proceso():
    return {"fases": FASES}
