from services.evidencias import evaluar
from services.relevancia import pertinencia_oficial

def test_internacionales():
    for host in ['www.who.int','documents.worldbank.org','www.cepal.org','www.oecd.org']:
        assert evaluar({'url':f'https://{host}/documento','nivel':'OFICIAL_INTERNACIONAL'})[0]=='FUENTE_REGISTRADA'

def test_intermediario():
    item=dict(url='https://news.google.com/rss/articles/123',nivel='OFICIAL',enlace_intermediario=True,publicador_url='https://www.gob.pe')
    assert evaluar(item)[0]=='REVISION_MANUAL'
    item['publicador_url']='https://gob.pe.example.com'
    assert evaluar(item)[0]=='FUENTE_NO_AUTORIZADA'

def test_temas():
    for word in ['inflacion','respiratorios','aprendizaje']:
        ctx=dict(vocabulario={word},territorio='Callao',terminos=[],indicador=word)
        assert pertinencia_oficial({'titulo':word},ctx) in ('ALTA','MEDIA')
        assert pertinencia_oficial({'titulo':'Ceremonia en Callao'},ctx)=='BAJA'
