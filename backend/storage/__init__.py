from config import RUNTIME_DIR, SEED_DIR

from .json_store import JsonStore, NoEncontrado

_store = JsonStore(SEED_DIR, RUNTIME_DIR)


def get_store() -> JsonStore:
    """Dependencia de FastAPI. Las pruebas la reemplazan por un almacén temporal."""
    return _store


__all__ = ["JsonStore", "NoEncontrado", "get_store"]
