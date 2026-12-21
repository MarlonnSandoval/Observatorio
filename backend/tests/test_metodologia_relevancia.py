import json
from pathlib import Path
from metodologia import FASES
from services.relevancia import contexto_hecho, construir_consultas, puntuar

def test_fases():
    assert [f['numero'] for f in FASES] == [1,2,3,4]
    assert FASES[1]['nombre'] == 'Búsqueda y captación de información'

def test_hp1():
    base=Path(__file__).resolve().parents[1]/'data'/'seed'
    d=json.loads((base/'callao.diseno.json').read_text())
    c=json.loads((base/'callao.captacion.json').read_text())
    ctx=contexto_hecho(dict(d,territorio='Callao'),c,'HP1')
    assert 'nueva cepa' in construir_consultas(ctx)
    assert puntuar({'titulo':'Nueva cepa'},ctx)[0] > puntuar({'titulo':'Deportes'},ctx)[0]
