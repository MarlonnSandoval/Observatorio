"""Configuración general del backend de vigilancia."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.getenv("VIGILANCIA_DATA_DIR", BASE_DIR / "data"))
SEED_DIR = DATA_DIR / "seed"          # datos de ejemplo (solo lectura, van en el repositorio)
RUNTIME_DIR = DATA_DIR / "runtime"    # lo que se guarda al usar la aplicación (no va en el repositorio)

CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://127.0.0.1:8000,http://localhost:4200,http://127.0.0.1:4200,https://marlonnsandoval.github.io").split(",") if o.strip()]
API_PREFIX = "/api/vigilancia"
VERSION = "1.6"
