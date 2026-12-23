"""Registro local por consulta, con escritura atomica y sin modificar captacion."""
import json
import re
import os
import tempfile
from config import RUNTIME_DIR

def guardar(resultado, territorio, hecho_id):
    carpeta = RUNTIME_DIR / 'consultas'
    carpeta.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=carpeta)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(dict(resultado, territorio=territorio, hecho_id=hecho_id), f, ensure_ascii=False)
        os.replace(tmp, carpeta / (resultado['consulta_id'] + '.json'))
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def leer(consulta_id):
    if not re.fullmatch(r'Q-[0-9a-f]{32}', consulta_id): return None
    ruta = RUNTIME_DIR / 'consultas' / (consulta_id + '.json')
    return json.loads(ruta.read_text(encoding='utf-8')) if ruta.is_file() else None
