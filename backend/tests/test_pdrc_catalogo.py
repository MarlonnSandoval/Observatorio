import fitz
from services import pdrc_extractor as ex

def test_catalogo(tmp_path, monkeypatch):
    monkeypatch.setattr(ex, 'ROOT', tmp_path)
    with fitz.open() as pdf:
        pdf.new_page().insert_text((50,50),'Documento de prueba')
        data=pdf.tobytes()
    key=ex.extract(data,'prueba.pdf')['id']
    assert ex.extract(data,'otro.pdf')['id']==key
    ex.register(key,'Callao','2025-2034')
    ex.register(key,'Callao','2025-2034')
    assert len(ex.catalog('callao'))==1
    assert ex.catalog('Lima')==[]
    assert ex.summary(ex.load(key))['total_paginas']==1
