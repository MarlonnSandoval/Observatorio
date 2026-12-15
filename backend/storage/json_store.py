"""
Persistencia en archivos JSON, solo para pruebas.

- Lectura: primero data/runtime (lo guardado al usar la aplicación) y, si no existe, data/seed (datos de ejemplo).
- Escritura: siempre en data/runtime, de forma atómica y con candado. Los seeds nunca se modifican.
- Reiniciar los datos de prueba = borrar la carpeta data/runtime.

Limitación: el candado es por proceso. Con varios workers de uvicorn habría que pasar a una base de datos.
"""
import json
import os
import re
import tempfile
import threading
import unicodedata
from pathlib import Path
from typing import Callable, Optional


class NoEncontrado(Exception):
    """El recurso pedido no existe. main.py la convierte en HTTP 404."""


class JsonStore:
    def __init__(self, seed_dir: Path, runtime_dir: Path):
        self.seed_dir = Path(seed_dir)
        self.runtime_dir = Path(runtime_dir)
        self._lock = threading.RLock()

    @staticmethod
    def slug(territorio: str) -> str:
        """'Callao' -> 'callao'. También evita que el nombre se use para salir de la carpeta de datos."""
        t = unicodedata.normalize("NFD", (territorio or "").strip().lower())
        t = "".join(c for c in t if unicodedata.category(c) != "Mn")
        t = re.sub(r"[^a-z0-9]+", "-", t).strip("-")
        if not t:
            raise ValueError("Territorio no válido")
        return t

    def leer(self, territorio: str, clave: str) -> Optional[dict]:
        """Devuelve una copia nueva (leída del disco) o None si no existe."""
        try:
            nombre = self.slug(territorio)
        except ValueError:
            return None
        with self._lock:
            for base in (self.runtime_dir, self.seed_dir):
                ruta = base / f"{nombre}.{clave}.json"
                if ruta.is_file():
                    return json.loads(ruta.read_text(encoding="utf-8"))
        return None

    def modificar(self, territorio: str, clave: str, cambiar: Callable[[dict], dict],
                  crear: Optional[Callable[[], dict]] = None) -> dict:
        """Lee, aplica `cambiar` y guarda. Si `cambiar` lanza una excepción no se escribe nada.
        `crear` da el contenido inicial cuando el archivo aún no existe."""
        with self._lock:
            datos = self.leer(territorio, clave)
            if datos is None:
                if crear is None:
                    raise NoEncontrado(f"No existe '{clave}' para el territorio '{territorio}'")
                datos = crear()
            nuevo = cambiar(datos)
            self._escribir(self.slug(territorio), clave, nuevo)
            return nuevo

    def _escribir(self, nombre: str, clave: str, datos: dict) -> None:
        self.runtime_dir.mkdir(parents=True, exist_ok=True)
        destino = self.runtime_dir / f"{nombre}.{clave}.json"
        fd, tmp = tempfile.mkstemp(dir=self.runtime_dir, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(datos, f, ensure_ascii=False, indent=2)
                f.write("\n")
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, destino)       # reemplazo atómico: nunca queda un JSON a medias
        except BaseException:
            if os.path.exists(tmp):
                os.remove(tmp)
            raise
