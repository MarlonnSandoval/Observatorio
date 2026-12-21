from services.catalogo_fuentes import CATALOGO
from services.relevancia import tokens

RESPIRATORIO = {'respiratorio','respiratoria','respiratorios','respiratorias','irag','neumonia','covid','sars','cepa','contagios'}

def estrategia(ctx, q=''):
    palabras = set(tokens(ctx.get('descripcion','')+' '+ctx.get('indicador','')))
    tema = max(CATALOGO, key=lambda t: len(palabras & set(CATALOGO[t][0].split())))
    if not palabras & set(CATALOGO[tema][0].split()):
        tema = 'general'
    nacional, internacional = (CATALOGO[tema][1:] if tema != 'general' else (['gob.pe'], ['un.org']))
    base = ' '.join(dict.fromkeys(tokens(ctx.get('descripcion',''))))
    if tema == 'salud' and palabras & RESPIRATORIO:
        if palabras & {'hospital','hospitalaria','hospitalizaciones','capacidad','atencion'}:
            base = 'hospitalizaciones respiratorias'
            ingles = 'respiratory hospital admissions'
        elif palabras & {'cepa','variante','genomica'}:
            base = 'variante emergente vigilancia genomica'
            ingles = 'emerging respiratory virus variant'
        elif palabras & {'transmision','contagios'}:
            base = 'transmision comunitaria brote respiratorio'
            ingles = 'community transmission respiratory outbreak'
        else:
            base = 'infecciones respiratorias agudas graves'
            ingles = 'severe acute respiratory infection'
    else:
        ingles = base
    base = base or q or ctx.get('indicador','')
    territorio = ctx.get('territorio','')
    return dict(tema=tema, nacional=nacional, internacional=internacional,
                territorial=(base+' '+territorio).strip(), pais=(base+' Peru').strip(), global_=ingles or base, manual=q)
