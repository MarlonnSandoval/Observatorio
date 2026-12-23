from services.evidencias import coincide, evaluar

def test_procedencia():
    assert coincide('https://www.gob.pe/institucion/minsa/noticias/123', 'gob.pe/institucion/minsa')
    assert not coincide('https://gob.pe.ejemplo.com/institucion/minsa', 'gob.pe')
    assert not coincide('https://www.gob.pe/institucion/minsaotro', 'gob.pe/institucion/minsa')
    assert evaluar({'url':'https://news.google.com/rss/articles/123','nivel':'ABIERTA'})[0] == 'REVISION_MANUAL'
    assert evaluar({'url':'https://diresacallao.gob.pe/boletin.pdf','nivel':'OFICIAL'})[0] == 'FUENTE_REGISTRADA'
